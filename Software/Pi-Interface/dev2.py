# -=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=
#
# MOTIO · touchscreen-bediening (800 x 600) · alles in één bestand · nieuwe interface
#
# Dit ene bestand bevat alles om MOTIO op de Raspberry Pi 5 te laten tekenen:
#   1. MOTORSTURING   GPIO, hardware-PWM en de regeling van de drie assen
#                     (overgenomen uit motio.py).
#   2. SIMULATIE      een samenvatting van de MOTIO-simulator (Simulator/js), die
#                     patronen, Home en veiligheid uitrekent in de browser.
#   3. INTERFACE      de bedieningspagina voor het 800 x 600 touchscreen:
#                     Patronen, Woord, Motoren (elke motor apart testen) en Machine.
#   4. WEBSERVER      toont de pagina en geeft de motorhoeken door aan de motoren.
#
# Opgesplitst: het scherm PLANT (rekent HOME en het hele patroon vooraf uit als tabel van
# motorhoeken) en de Pi SPEELT AF met zijn eigen klok, net als het testprogramma. Zo kan
# een druk scherm de motoren niet meer laten haperen; het scherm volgt wat de Pi doet.
#
# Starten:
#   python3 motio_touch.py            (op de Pi: stuurt de echte motoren aan, zoals motio.py)
#   python3 motio_touch.py --test A --mechanica-los (6400 pulsen voor een losse motor)
#   python3 motio_touch.py --software (langzame GPIO-diagnose, maximaal 200 Hz)
#   python3 motio_touch.py --blad     (kalibratieblad maken om af te drukken, voor Afstellen → meting)
#   python motio_touch.py --demo      (op een laptop, zonder GPIO: er beweegt niets)
#   python3 motio_touch.py --snelheid 2  (tekensnelheid: 1 = origineel, 2 = dubbel, zie SNELHEID)
#   python3 motio_touch.py --drivertest  (alleen het testprogramma; ook via Afsluiten → code 9999)
#   python3 motio_touch.py --diagnose    (elke motor apart een kwart toer + pinnen tonen)
#   Alles wat MOTIO meldt, staat ook in motio_log.txt naast dit bestand.
#
# Bovenaan het scherm toont een badge wat er aangestuurd wordt:
#   groen "MOTOREN"  = echte motoren · geel "DEMO" = niets beweegt · rood = geen verbinding
#
# Afsluiten: knop EXIT rechtsboven en de code invoeren (AFSLUIT_CODE).
#
# -=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=-=

import argparse
import glob
import json
import math
import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# ############################################################
#
#   DEEL 1 · MOTORSTURING
#
# ############################################################

# ============================================================
# GPIO
# ============================================================

# Simulator-as -> motor. A en B zijn de krukken, C draait het papier.
PINNEN = {
    "A": {"step": 12, "dir": 5},    # motor 1 / X  (step = fysieke pin 32)
    "B": {"step": 13, "dir": 6},    # motor 2 / Y  (step = fysieke pin 33)
    "C": {"step": 18, "dir": 23},   # motor 3 / Z  (step = fysieke pin 12)
}

ENABLE = 22   # fysieke pin 15, laag = drivers aan; externe 4,7 kΩ pull-up naar 3,3 V
SLEEP = [17, 24, 25]   # SLP van driver A, B, C elk op een eigen pin (pin 11, 18, 22): hoog = wakker
                       # (alle drie op één pin mag ook: SLEEP = 17)
WAKKER_WACHT = 0.002  # DRV8825: minimaal 2 ms voor de eerste STEP-puls

# Draait een motor de verkeerde kant op? Zet hem hier op True.
OMKEREN = {"A": False, "B": False, "C": False}

# ============================================================
# HARDWARE-PWM
# ============================================================

PWM_CHANNEL = {12: 0, 13: 1, 18: 2}

# Controleer op de Pi met:  pinctrl funcs 18
PWM_ALT = {12: "a0", 13: "a0", 18: "a3"}

# None = automatisch zoeken, anders het nummer van /sys/class/pwm/pwmchipX
PWM_CHIP = None

# ============================================================
# MOTOREN (moet overeenkomen met de simulator)
# ============================================================

STAPHOEK = 1.8        # graden per volle stap (SY42STH38-1684A)
# Instelling op ELKE driver apart (jumpers/schakelaars). Controleer met --test A/B/C:
# draait de as 2 toeren i.p.v. 1, dan staat die driver op de helft (bv. 8 i.p.v. 16).
MICROSTAPPEN = {"A": 32, "B": 32, "C": 32}  # DRV8825: M0=3,3 V, M1=GND, M2=3,3 V

# Hoogste snelheid (toeren/min) en versnelling (toeren/min per seconde) per motor
# zonder trillen, gemeten met het testprogramma. De regeling blijft hier altijd onder,
# en de simulator plant de tekening met 10 % marge binnen deze grenzen.
MOTOR_GRENZEN = {
    "A": {"rpm": 8, "acc": 37},
    "B": {"rpm": 10, "acc": 27},
    "C": {"rpm": 10, "acc": 20},
}


def stappen_per_rad(naam):
    return 360 / STAPHOEK * MICROSTAPPEN[naam] / (2 * math.pi)

REGEL_HZ = 100        # zo vaak per seconde wordt de snelheid bijgesteld
KP = 6.0              # hoe hard een achterstand wordt bijgewerkt (1/s)
MIN_FREQ = 15         # trager dan dit: pulsen uit (stappen/s)
MAX_FREQ = 4000       # nooit sneller dan dit (stappen/s)
MAX_SOFTWARE_FREQ = 200  # alleen expliciete diagnosemodus; geen automatische terugval
DOEL_MARGE = 0.8      # reserve voor de positiecorrectie van de Pi
MAX_ACHTERSTAND = 0.6   # rad (~35°); meer dan dit = fout, machine stopt
WATCHDOG = 0.6        # s zonder geldig bericht tijdens beweging = drivers uit
RIT_WATCHDOG = 3.0    # tijdens een rit speelt de Pi zelf af: pas na 3 s zonder scherm stoppen
RIT_REM = 0.5         # pauze/verder: het ritme van de rit verandert zo snel (per seconde)
BUFFER_TIJD = 0.25    # s: de motoren lopen zoveel achter het scherm aan en rekenen vloeiend tussen
                      # de ontvangen standen; zo overbruggen ze een bericht dat te laat komt
VOORSPEL_TIJD = 0.08  # nooit langer vooruit voorspellen met een oude snelheid
RUST_BAND = 8         # stappen (~0,45° bij 1/32): staat het doel stil, dan wordt een kleinere
                      # fout niet bijgeregeld. Voorkomt tikken/zoemen na het stoppen.

# Tekensnelheid t.o.v. de simulator: 1 = origineel, 2 = twee keer zo snel.
# Toerentallen gaan x SNELHEID, de veiligheidsgrenzen in de simulator schalen mee
# (snelheid x SNELHEID, versnelling x SNELHEID²), zodat dezelfde marges blijven.
# Te hoog: de motoren slaan stappen over (tekening verschuift) of de Pi stopt
# met "kan de simulator niet volgen". Ook in te stellen met --snelheid 2.5
SNELHEID = 1.5       # standaardtempo; op het scherm aan te passen met − / + (binnen MOTOR_GRENZEN)

AFSLUIT_CODE = "1234"  # code voor de knop Afsluiten op het scherm

# Motoren testen (tabblad Motoren): hoogste snelheid en versnelling
TEST_CODES = ["9999"]   # code bij Afsluiten die het testprogramma opent
TEST_MAX_RPM = 30         # toeren per minuut
TEST_VERSNELLING = 20     # toeren per minuut per seconde


def frequentie_limiet():
    return MAX_SOFTWARE_FREQ if ALLEEN_SOFTWARE else MAX_FREQ


def controleer_frequentie(waarde, maximum):
    if not math.isfinite(waarde) or not 0 < waarde <= maximum:
        raise ValueError(f"Pulsfrequentie moet tussen 0 en {maximum} Hz liggen")


# ============================================================
# PULSGENERATOR: HARDWARE-PWM
# ============================================================

def zoek_pwm_chip():
    if PWM_CHIP is not None:
        pad = f"/sys/class/pwm/pwmchip{PWM_CHIP}"
        return pad if os.path.isdir(pad) else None

    for chip in sorted(glob.glob("/sys/class/pwm/pwmchip*")):
        try:
            apparaat = os.path.realpath(os.path.join(chip, "device"))
            with open(os.path.join(chip, "npwm")) as f:
                kanalen = int(f.read())
        except (OSError, ValueError):
            continue
        # PWM0 van de RP1-chip op de Pi 5 (de ventilator gebruikt een andere)
        if "98000.pwm" in apparaat and kanalen >= 3:
            return chip
    return None


def zet_pin_op_pwm(pin):
    try:
        subprocess.run(
            ["pinctrl", "set", str(pin), PWM_ALT[pin]],
            check=True, capture_output=True
        )
        uit = subprocess.run(
            ["pinctrl", "get", str(pin)],
            capture_output=True, text=True
        ).stdout
        return "PWM" in uit
    except (OSError, subprocess.CalledProcessError):
        return False


class HardwareStappen:

    soort = "hardware-PWM"

    def __init__(self, chip, kanaal):
        self.chip = chip
        self.kanaal = kanaal
        self.pad = f"{chip}/pwm{kanaal}"

        if not os.path.isdir(self.pad):
            self._schrijf(f"{chip}/export", kanaal)
            for _ in range(50):
                if os.access(f"{self.pad}/period", os.W_OK):
                    break
                time.sleep(0.02)

        self._schrijf(f"{self.pad}/enable", 0)

        with open(f"{self.pad}/period") as f:
            self.periode_ns = int(f.read())

        # Een vers geëxporteerd kanaal heeft periode 0: zet eerst 100 Hz
        if self.periode_ns <= 0:
            self.periode_ns = 10_000_000
            self._schrijf(f"{self.pad}/period", self.periode_ns)
            self._schrijf(f"{self.pad}/duty_cycle", self.periode_ns // 2)

        self.aan = False
        self.freq = 1e9 / self.periode_ns
        self.teller = 0.0
        self.sinds = time.monotonic()
        self.gezet = 0.0                # wanneer de frequentie het laatst veranderd werd

    def _schrijf(self, pad, waarde):
        with open(pad, "w") as f:
            f.write(str(waarde))

    def _tel(self):
        # PWM telt zelf geen pulsen: schat ze uit frequentie x tijd
        nu = time.monotonic()
        if self.aan:
            self.teller += (nu - self.sinds) * self.freq
        self.sinds = nu

    def verplaatsing(self):
        """Aantal stappen sinds de vorige oproep."""
        self._tel()
        n, self.teller = self.teller, 0.0
        return n

    def zet_snelheid(self, stappen_per_s):
        controleer_frequentie(stappen_per_s, MAX_FREQ)
        nu = time.monotonic()
        # Laat de lopende stappuls eerst afmaken: bij lage snelheid duurt één puls langer dan
        # een regelstap, en elke nieuwe periode laat de PWM opnieuw tellen (= puls kwijt).
        # Kleine wijzigingen wachten dus tot de huidige periode om is; grote gaan meteen.
        if (self.aan and nu - self.gezet < min(0.1, self.periode_ns / 1e9)
                and abs(stappen_per_s - self.freq) < 0.25 * self.freq):
            return
        self.gezet = nu
        self._tel()
        nieuw = int(round(1e9 / stappen_per_s))
        duty = nieuw // 2

        # duty mag nooit groter zijn dan de periode
        if nieuw >= self.periode_ns:
            self._schrijf(f"{self.pad}/period", nieuw)
            self._schrijf(f"{self.pad}/duty_cycle", duty)
        else:
            self._schrijf(f"{self.pad}/duty_cycle", duty)
            self._schrijf(f"{self.pad}/period", nieuw)

        self.periode_ns = nieuw
        self.freq = 1e9 / nieuw

    def start(self):
        if not self.aan:
            self._tel()
            self._schrijf(f"{self.pad}/enable", 1)
            self.aan = True

    def stop(self):
        if self.aan:
            self._tel()
            self._schrijf(f"{self.pad}/enable", 0)
            self.aan = False

    def sluit(self):
        try:
            self.stop()
            self._schrijf(f"{self.chip}/unexport", self.kanaal)
        except OSError:
            pass


# ============================================================
# PULSGENERATOR: SOFTWARE (reserve als PWM niet lukt)
# ============================================================

class SoftwareStappen:

    soort = "software"

    # Telt uitgegeven GPIO-pulsen, geen gemeten motorbeweging.
    # Geen inhaalpulsen: na vertraging begint een nieuwe volledige pulsperiode.

    def __init__(self, pin):
        self.pin = maak_uitgang(pin, False)
        self.half = 0.5 / 100
        self.aan = False
        self.geteld = 0
        self.gemeld = 0
        self.wek = threading.Event()   # stop() maakt de puls-lus meteen wakker
        self.draad = None
        self.fout = None

    def verplaatsing(self):
        if self.fout is not None:
            raise RuntimeError(f"Software-pulsgenerator gestopt: {self.fout}")
        n = self.geteld - self.gemeld
        self.gemeld += n
        return n

    def zet_snelheid(self, stappen_per_s):
        controleer_frequentie(stappen_per_s, MAX_SOFTWARE_FREQ)
        self.half = 0.5 / stappen_per_s

    def _puls(self, half):
        self.pin.on()
        self.geteld += 1
        # Niet door stop() afbreken: elke hoge en lage fase duurt minstens half.
        time.sleep(half)
        self.pin.off()
        time.sleep(half)

    def _lus(self):
        try:
            while self.aan:
                # Dezelfde halve periode voor beide flanken, ook bij snelheidswissels.
                self._puls(self.half)
        except Exception as fout:
            self.fout = fout
        finally:
            self.aan = False
            try:
                self.pin.off()
            except Exception as fout:
                self.fout = fout

    def geef_pulsen(self, aantal):
        """Langzame losse-motortest: tel pulsen, met op- en afbouw van snelheid."""
        if self.aan or self.draad is not None:
            raise RuntimeError("Pulsgenerator is al actief")
        if not isinstance(aantal, int) or aantal <= 0:
            raise ValueError("Aantal pulsen moet een positief geheel getal zijn")
        begin = self.geteld
        deadline = time.monotonic() + 2 * aantal / MAX_SOFTWARE_FREQ + 10
        try:
            for i in range(aantal):
                if time.monotonic() > deadline:
                    raise TimeoutError("Motortest duurde te lang")
                # 100 pulsen/s², symmetrisch optrekken en afremmen.
                freq = min(MAX_SOFTWARE_FREQ, math.sqrt(200 * min(i + 1, aantal - i)))
                self._puls(0.5 / freq)
        finally:
            self.pin.off()
        return self.geteld - begin

    def start(self):
        if self.fout is not None:
            raise RuntimeError(f"Software-pulsgenerator gestopt: {self.fout}")
        if self.aan:
            return
        self.aan = True
        self.wek.clear()
        self.draad = threading.Thread(target=self._lus, daemon=True)
        self.draad.start()

    def stop(self):
        # Wacht tot de puls-lus echt gestopt is: pas dan mag de DIR-pin wisselen,
        # anders wordt een laatste stap in de verkeerde richting geteld.
        self.aan = False
        self.wek.set()
        if self.draad is not None:
            self.draad.join(1.0)
            if self.draad.is_alive():
                raise RuntimeError("Software-pulsgenerator stopt niet")
            self.draad = None
        self.pin.off()

    def sluit(self):
        self.stop()
        self.pin.close()


# ============================================================
# DEMO (laptop zonder GPIO): doet alsof er motoren zijn
# ============================================================

class DemoUitgang:
    def __init__(self, waarde=False):
        self.value = waarde

    def on(self):
        self.value = True

    def off(self):
        self.value = False

    def close(self):
        pass


class DemoStappen(HardwareStappen):

    soort = "demo"

    def __init__(self):
        self.aan = False
        self.freq = 100.0
        self.teller = 0.0
        self.sinds = time.monotonic()

    def zet_snelheid(self, stappen_per_s):
        self._tel()
        self.freq = float(stappen_per_s)

    def start(self):
        self._tel()
        self.aan = True

    def stop(self):
        self._tel()
        self.aan = False

    def sluit(self):
        pass


DEMO = False
ALLEEN_SOFTWARE = False   # --software: langzame diagnose, telt uitgegeven GPIO-pulsen


class Groep:
    """Meerdere pinnen die altijd samen hetzelfde doen (bv. SLP van elke driver apart)."""

    def __init__(self, delen):
        self.delen = delen

    def on(self):
        for d in self.delen:
            d.on()

    def off(self):
        for d in self.delen:
            d.off()

    def close(self):
        for d in self.delen:
            try:
                d.close()
            except Exception:
                pass


def maak_uitgang(pin, waarde):
    if isinstance(pin, (list, tuple)):
        return Groep([maak_uitgang(p, waarde) for p in pin])
    if DEMO:
        return DemoUitgang(waarde)
    from gpiozero import OutputDevice
    return OutputDevice(pin, initial_value=waarde)


def maak_stappen(pin, chip):
    if DEMO:
        return DemoStappen()
    if ALLEEN_SOFTWARE:
        return SoftwareStappen(pin)
    if chip is not None and zet_pin_op_pwm(pin):
        try:
            return HardwareStappen(chip, PWM_CHANNEL[pin])
        except OSError as fout:
            print(f"GPIO {pin}: hardware-PWM mislukt ({fout})")
    raise RuntimeError(f"GPIO {pin}: hardware-PWM ontbreekt of kon niet starten. "
                       "Controleer PWM-configuratie en rechten; --software is alleen diagnose.")


# ============================================================
# AS: volgt de hoek die de simulator doorgeeft
# ============================================================

class As:

    def __init__(self, naam, chip, test=False):
        self.naam = naam
        self.spr = stappen_per_rad(naam)   # stappen per radiaal voor deze driver
        per_toer = self.spr * 2 * math.pi
        self.vmax = MOTOR_GRENZEN[naam]["rpm"] / 60 * per_toer   # stappen/s
        self.amax = MOTOR_GRENZEN[naam]["acc"] / 60 * per_toer   # stappen/s²
        self.stappen = (SoftwareStappen(PINNEN[naam]["step"]) if test else
                        maak_stappen(PINNEN[naam]["step"], chip))
        try:
            self.dir = maak_uitgang(PINNEN[naam]["dir"], False)
        except Exception:
            self.stappen.sluit()
            raise
        # 0 = nog onbekend: de eerste beweging zet de DIR-pin dan altijd juist
        # (anders werd OMKEREN genegeerd tot de eerste richtingswissel).
        self.richting = 0           # +1 of -1 zodra er bewogen wordt
        self.positie = 0.0          # geschatte stand in stappen
        self.doel = 0.0             # gewenste stand in stappen (bij ontvangst)
        self.doel_snelheid = 0.0    # stappen/s volgens de simulator
        self.freq = 0.0             # huidige snelheid met teken
        self.corrigeert = False     # bij stilstand: zijn we een fout aan het wegwerken?
        self.spoor = deque()        # (tijd, stand in stappen) zoals het scherm ze doorgaf

    def synchroniseer(self, hoek):
        """De machine staat fysiek op deze simulatorhoek (bij Power on)."""
        self.verplaatsing_bijwerken()
        self.positie = hoek * self.spr
        self.doel = self.positie
        self.doel_snelheid = 0.0
        self.spoor.clear()
        self.spoor.append((time.monotonic(), self.positie))

    def nieuw_doel(self, hoek, snelheid, tijd=None):
        """Een stand van het scherm, met het tijdstip waarop het scherm hem berekende."""
        tijd = time.monotonic() if tijd is None else tijd
        if self.spoor and tijd <= self.spoor[-1][0]:
            return                              # ouder of gelijk aan het vorige bericht
        self.spoor.append((tijd, hoek * self.spr))
        while len(self.spoor) > 2 and self.spoor[1][0] < tijd - 2.0:
            self.spoor.popleft()                # oude standen weggooien

    def doel_op(self, tt):
        """Stand en snelheid (stappen, stappen/s) op tijdstip tt, vloeiend tussen de berichten."""
        s = self.spoor
        if not s:
            return self.positie, 0.0
        if tt <= s[0][0]:
            return s[0][1], 0.0
        if tt >= s[-1][0]:
            # nog geen nieuwer bericht: heel even doorrijden met de laatste snelheid
            if len(s) < 2:
                return s[-1][1], 0.0
            (t1, p1), (t2, p2) = s[-2], s[-1]
            v = (p2 - p1) / (t2 - t1)
            te_laat = tt - t2
            if te_laat > VOORSPEL_TIJD:
                return p2 + v * VOORSPEL_TIJD, 0.0
            return p2 + v * te_laat, v
        i = len(s) - 1
        while s[i - 1][0] > tt:
            i -= 1
        (t1, p1), (t2, p2) = s[i - 1], s[i]
        v = (p2 - p1) / (t2 - t1)
        return p1 + v * (tt - t1), v

    def verplaatsing_bijwerken(self):
        self.positie += self.richting * self.stappen.verplaatsing()

    def zet_richting(self, richting):
        if richting == self.richting:
            return
        # Verander de DIR-pin pas nadat de pulsen gestopt en de positie bijgewerkt zijn.
        self.stappen.stop()
        self.verplaatsing_bijwerken()
        aan = (richting > 0) != OMKEREN[self.naam]
        self.dir.on() if aan else self.dir.off()
        self.richting = richting
        time.sleep(0.0005)   # DIR moet even stabiel zijn voor de volgende puls

    def regel(self, nu, doel=None, snelheid=0.0):
        """Een regelstap: snelheid = voorwaarts + correctie op de achterstand.

        Zonder doel volgt de motor de berichten van het scherm (met buffer); tijdens een
        rit geeft de afspeler van de Pi het doel en de snelheid rechtstreeks.
        """
        self.verplaatsing_bijwerken()
        if doel is None:
            doel, self.doel_snelheid = self.doel_op(nu - BUFFER_TIJD)
        else:
            self.doel_snelheid = snelheid
        self.doel = doel
        fout = doel - self.positie

        # Stilstaand doel: kleine fouten (geschatte PWM-stappen zijn nooit exact)
        # niet bijregelen. Pas boven RUST_BAND corrigeren, dan tot binnen 1 stap.
        # Zo tikt of zoemt de motor niet heen en weer nadat hij gestopt is.
        if abs(self.doel_snelheid) < 1.0:
            if abs(fout) > RUST_BAND:
                self.corrigeert = True
            elif abs(fout) <= 1:
                self.corrigeert = False
            if not self.corrigeert:
                self.stappen.stop()
                self.freq = 0.0
                return fout / self.spr
        else:
            self.corrigeert = False

        f = self.doel_snelheid + KP * fout

        # Zacht regelen, zoals het testprogramma: nooit sneller dan deze motor aankan,
        # en per regelstap verandert de snelheid hoogstens met zijn versnelling.
        # Zo krijgen de motoren geen schokjes als het scherm even ongelijk rekent.
        limiet = min(self.vmax, frequentie_limiet())
        f = max(-limiet, min(limiet, f))
        stap = self.amax / REGEL_HZ
        f = max(self.freq - stap, min(self.freq + stap, f))
        if abs(f) < MIN_FREQ:
            f = math.copysign(MIN_FREQ, f or fout) if abs(fout) > 1 else 0.0

        if f == 0.0:
            self.stappen.stop()
        else:
            self.zet_richting(1 if f > 0 else -1)
            if abs(abs(f) - abs(self.freq)) > 0.005 * abs(f) or not self.stappen.aan:
                self.stappen.zet_snelheid(abs(f))
            self.stappen.start()
        # de echte PWM-frequentie (een kleine wijziging kan nog even wachten, zie zet_snelheid)
        self.freq = math.copysign(getattr(self.stappen, "freq", abs(f)), f) if f else 0.0
        return fout / self.spr

    def stop(self):
        self.stappen.stop()
        self.verplaatsing_bijwerken()
        self.freq = 0.0
        self.doel = self.positie
        self.doel_snelheid = 0.0
        self.corrigeert = False
        self.spoor.clear()
        self.spoor.append((time.monotonic(), self.positie))

    def sluit(self):
        try:
            self.stappen.sluit()
        finally:
            self.dir.close()


# ============================================================
# MACHINE: regelt de drie assen en de enable
# ============================================================

class Machine:

    def __init__(self, regelen=True, test=False):
        chip = None if DEMO or test or ALLEEN_SOFTWARE else zoek_pwm_chip()
        if DEMO:
            print("DEMO: geen GPIO, motoren worden alleen nagebootst")
        elif chip is None:
            print("Geen hardware-PWM gevonden, controleer config.txt")
        else:
            print(f"Hardware-PWM gevonden: {chip}")

        self.enable = None
        self.sleep = None
        self.assen = {}
        self.slot = threading.Lock()
        self.aan = False
        self.fout = ""
        self.hardware_fout = False
        self.sluitend = False
        self.vasthouden = False
        self.stop_nummer = 0
        self.laatste_bericht = 0.0
        self.loopt = False
        self.draad = None
        self.test_actief = False          # motortest: drivers aan buiten het tekenen
        self._klok = None                 # verschil tussen klok van het scherm en de Pi
        self.rit = None                   # beweging die de Pi zelf afspeelt
        self.test_draad = None
        self.test_as = None
        self._test_stop = threading.Event()
        self._test_zacht = threading.Event()
        try:
            self.enable = maak_uitgang(ENABLE, True)   # hoog = drivers uit
            self.sleep = maak_uitgang(SLEEP, False)
            for naam in PINNEN:
                self.assen[naam] = As(naam, chip, test=test)
        except Exception:
            self.sluit()  # ruim ook een gedeeltelijk gestarte machine op
            raise
        if regelen:
            self.loopt = True
            self.draad = threading.Thread(target=self._regellus, daemon=True)
            self.draad.start()

    def _drivers(self, aan):
        if aan:
            if self.hardware_fout or self.sluitend:
                raise RuntimeError("Motoren geblokkeerd; herstart het programma")
            self.sleep.on()
            time.sleep(WAKKER_WACHT)
            self.enable.off()
            time.sleep(0.000005)  # nENBL stabiel vóór STEP (minimaal 650 ns)
        else:
            self._alles_stop()

    def _alles_stop(self, fout=""):
        self.aan = False
        self.vasthouden = False
        self._test_stop.set()             # een lopende motortest stopt ook
        self.rit = None                   # en een rit ook
        self.test_actief = False
        fouten = []
        # Eerst de gezamenlijke bruggen blokkeren. Een kapotte sysfs/PWM-write
        # mag ENABLE of SLEEP nooit overslaan, en ook de andere assen niet.
        acties = [("ENABLE", self.enable.on)] if self.enable is not None else []
        acties += [(naam, as_.stop) for naam, as_ in self.assen.items()]
        if self.sleep is not None:
            acties.append(("SLEEP", self.sleep.off))
        for naam, actie in acties:
            try:
                actie()
            except Exception as probleem:
                fouten.append(f"{naam}: {probleem}")
        if fouten:
            self.hardware_fout = True
            fout = (fout + " · " if fout else "") + "; ".join(fouten)
        if fout:
            self.fout = fout + (" · herstart het programma" if self.hardware_fout else "")
            print("STOP:", self.fout)

    def noodstop(self):
        with self.slot:
            if self.aan:
                self.vasthouden = True
                self.stop_nummer += 1
                self.rit = None
                try:
                    for as_ in self.assen.values():
                        as_.stop()
                except Exception as fout:
                    # Vasthouden is alleen mogelijk als alle pulsen echt stoppen.
                    self.hardware_fout = True
                    self._alles_stop(f"STOP mislukt: {fout}")
            return self.status()

    def bericht(self, data):
        """Verwerkt een bericht van de browser en geeft de status terug."""
        with self.slot:
            try:
                if self.sluitend:
                    return self.status()
                if not isinstance(data, dict) or type(data.get("aan")) is not bool:
                    raise ValueError("Motorbericht verwacht aan=true of aan=false")
                if self.test_actief:
                    if not data["aan"]:
                        return self.status()      # motortest loopt: drivers aan laten
                    self._alles_stop()            # tekenen begint: motortest eerst afsluiten
                if not data["aan"]:
                    self._alles_stop()
                    if not self.hardware_fout:
                        self.fout = ""
                    return self.status()
                if self.fout:
                    return self.status()  # eerst UIT; bij hardwarefout herstart vereist
                # Oude berichten, inclusief een eerder START, mogen STOP niet opheffen.
                hervat = data.get("hervat")
                if self.vasthouden and (type(hervat) is not int or hervat != self.stop_nummer):
                    return self.status()
                # Valideer ALLE assen voordat een doel of watchdogtijd verandert.
                doelen = {}
                for naam, as_ in self.assen.items():
                    hoek, snelheid = map(float, data["assen"][naam])
                    if not math.isfinite(hoek) or not math.isfinite(snelheid):
                        raise ValueError(f"Motor {naam}: ongeldige hoek of snelheid")
                    if abs(snelheid * as_.spr) > frequentie_limiet() * DOEL_MARGE + 1e-6:
                        raise ValueError(f"Motor {naam}: gevraagde snelheid boven pulsgrens")
                    doelen[naam] = (hoek, snelheid)
                self.laatste_bericht = time.monotonic()
                self.vasthouden = False
                if not self.aan:
                    for naam, as_ in self.assen.items():
                        as_.synchroniseer(doelen[naam][0])
                    self._drivers(True)
                    self.aan = True
                elif data.get("sync"):
                    if any(as_.freq or as_.doel_snelheid for as_ in self.assen.values()):
                        raise ValueError("Afstellen kan alleen bij stilstand")
                    for naam, as_ in self.assen.items():
                        as_.synchroniseer(doelen[naam][0])
                elif self.rit is not None:
                    pass                          # de Pi speelt zelf een rit af
                else:
                    tijd = self._schermtijd(data.get("t"))
                    for naam, as_ in self.assen.items():
                        as_.nieuw_doel(*doelen[naam], tijd)
            except (ValueError, KeyError, TypeError) as fout:
                self._alles_stop(f"Ongeldig motorbericht: {fout}")
            except Exception as fout:
                self.hardware_fout = True
                self._alles_stop(f"Motorsturing mislukt: {fout}")
            return self.status()

    def status(self):
        return {
            "driver": "DRV8825",
            "microstappen": dict(MICROSTAPPEN),
            "max_doel_freq": frequentie_limiet() * DOEL_MARGE,
            "positie_gemeten": False,
            "vasthouden": self.vasthouden,
            "stop_nummer": self.stop_nummer,
            "aan": self.aan,
            "fout": self.fout,
            "motoren": {
                naam: {
                    "soort": a.stappen.soort,
                    "hoek": a.positie / a.spr,
                    "freq": round(a.freq, 1),
                }
                for naam, a in self.assen.items()
            },
            "stappen_per_omw": {n: round(a.spr * 2 * math.pi) for n, a in self.assen.items()},
            "rit": self.rit_status(),
            "test": {
                "actief": self.test_actief,
                "bezig": self.test_draad is not None and self.test_draad.is_alive(),
                "as": self.test_as,
            },
        }

    # ============================================================
    # MOTORTEST: één motor apart laten draaien (alleen als MOTIO UIT staat)
    # ============================================================
    # Gebruikt dezelfde pulsgenerator en DIR-pin als het tekenen. Zolang de test
    # loopt, negeert de machine de "aan=false"-berichten van het scherm, zodat de
    # drivers aan blijven. Tekenen (AAN) of STOP beëindigt de test altijd.

    def test(self, data):
        melding = ""
        with self.slot:
            try:
                if self.sluitend or self.hardware_fout:
                    raise RuntimeError("Motoren geblokkeerd; herstart het programma")
                if self.aan:
                    raise ValueError("Zet MOTIO eerst UIT om de motoren apart te testen")
                if not isinstance(data, dict):
                    raise ValueError("Ongeldig testbericht")
                actie = data.get("actie")
                bezig = self.test_draad is not None and self.test_draad.is_alive()
                if actie == "drivers":
                    if data.get("aan"):
                        self._drivers(True)
                        self.test_actief = True
                    else:
                        self._alles_stop()
                elif actie == "noodstop":
                    self._alles_stop()
                elif actie == "stop":
                    self._test_zacht.set()
                elif actie == "nul":
                    if bezig:
                        raise ValueError("Wacht tot de motor stilstaat")
                    self.assen[data["as"]].positie = 0.0
                elif actie in ("beweeg", "continu"):
                    naam = data["as"]
                    if naam not in self.assen:
                        raise ValueError("Onbekende motor")
                    if bezig:
                        raise ValueError("Er draait al een motor · druk eerst Stop")
                    richting = 1 if float(data["richting"]) > 0 else -1
                    rpm = min(max(float(data.get("rpm", 10)), 1.0), TEST_MAX_RPM)
                    stappen = 0
                    if actie == "beweeg":
                        stappen = int(data["stappen"])
                        if not 0 < stappen <= 10 * self.assen[naam].spr * 2 * math.pi:
                            raise ValueError("Aantal stappen buiten bereik")
                    if not self.test_actief:
                        self._drivers(True)
                        self.test_actief = True
                    self._test_stop.clear()
                    self._test_zacht.clear()
                    self.test_as = naam
                    self.test_draad = threading.Thread(
                        target=self._test_lus, args=(naam, richting, stappen, actie == "continu", rpm),
                        daemon=True)
                    self.test_draad.start()
                else:
                    raise ValueError("Onbekende testactie")
            except (ValueError, KeyError, TypeError) as fout:
                melding = str(fout)
            except Exception as fout:
                self.hardware_fout = True
                self._alles_stop(f"Motortest mislukt: {fout}")
                melding = self.fout
            antwoord = self.status()
        antwoord["melding"] = melding
        return antwoord

    def _test_lus(self, naam, richting, totaal, continu, rpm):
        as_ = self.assen[naam]
        dt = 1 / REGEL_HZ
        per_toer = as_.spr * 2 * math.pi
        doel_v = min(rpm / 60 * per_toer, frequentie_limiet() * DOEL_MARGE)
        a = TEST_VERSNELLING / 60 * per_toer
        v = 0.0
        gedaan = 0.0
        try:
            with self.slot:
                if self._test_stop.is_set():
                    return
                as_.zet_richting(richting)
            while True:
                with self.slot:
                    if self._test_stop.is_set():
                        break
                    n = as_.stappen.verplaatsing()
                    as_.positie += as_.richting * n
                    gedaan += n
                    rest = None if continu else totaal - gedaan
                    if rest is not None and rest <= 0.5:
                        break
                    if self._test_zacht.is_set():
                        v -= a * dt
                        if v < MIN_FREQ:
                            break
                    elif rest is not None and v * v / (2 * a) >= rest:
                        v -= a * dt                       # op tijd afremmen voor het doel
                    else:
                        v = min(doel_v, v + a * dt)
                    v = max(v, MIN_FREQ)
                    if rest is not None:
                        v = min(v, max(MIN_FREQ, rest * REGEL_HZ))   # nooit voorbij het doel
                    as_.stappen.zet_snelheid(v)
                    as_.stappen.start()
                    as_.freq = as_.richting * v
                time.sleep(dt)
        except Exception as fout:
            with self.slot:
                self.hardware_fout = True
                self._alles_stop(f"Motortest mislukt: {fout}")
        finally:
            with self.slot:
                try:
                    as_.stappen.stop()
                    as_.positie += as_.richting * as_.stappen.verplaatsing()
                    as_.positie = float(round(as_.positie))   # hele stappen
                except Exception:
                    pass
                as_.freq = 0.0

    # ============================================================
    # RIT: de Pi speelt zelf een vooraf berekende beweging af
    # ============================================================
    # Het scherm rekent HOME of een volledig patroon vooraf uit als tabel van motorhoeken
    # (rad, om de dt seconden) en stuurt die in één keer. De Pi speelt de tabel af met zijn
    # eigen klok, net zo rustig als het testprogramma: een druk scherm kan de motoren dan
    # niet meer laten haperen. PAUZE remt de klok zacht af, verder trekt hem zacht op.

    def rit_bericht(self, data):
        with self.slot:
            try:
                if not isinstance(data, dict):
                    raise ValueError("Ongeldig ritbericht")
                actie = data.get("actie", "start")
                if actie == "start":
                    self._rit_start(data)
                elif self.rit is None:
                    pass                                    # niets af te spelen
                elif actie == "pauze":
                    self.rit["doel_rate"] = 0.0
                elif actie == "verder":
                    if not self.rit["klaar"]:
                        self.rit["doel_rate"] = 1.0
                elif actie in ("los", "annuleer"):
                    if actie == "annuleer" and self.rit["rate"] > 0 and not self.rit["klaar"]:
                        raise ValueError("Eerst pauzeren")
                    self.rit = None
                    for as_ in self.assen.values():     # verder vanaf de laatste ritstand
                        as_.spoor.clear()
                        as_.spoor.append((time.monotonic(), as_.doel))
                else:
                    raise ValueError("Onbekende ritactie")
                antwoord = {"ok": True}
            except (ValueError, KeyError, TypeError) as fout:
                antwoord = {"ok": False, "fout": str(fout)}
            antwoord["status"] = self.status()
            return antwoord

    def _rit_start(self, data):
        if not self.aan or self.vasthouden or self.fout:
            raise ValueError("Motoren staan niet klaar (eerst AAN, of START na STOP)")
        if self.rit is not None and not self.rit["klaar"]:
            raise ValueError("Er loopt al een beweging")
        tabel, dt = data["tabel"], float(data["dt"])
        if not 0.002 <= dt <= 0.2 or not isinstance(tabel, list) or not 2 <= len(tabel) <= 400000:
            raise ValueError("Ongeldige rit")
        namen = list(self.assen)
        rijen = []
        for rij in tabel:
            if not isinstance(rij, list) or len(rij) != len(namen):
                raise ValueError("Ongeldige ritregel")
            rij = [float(x) for x in rij]
            if not all(math.isfinite(x) for x in rij):
                raise ValueError("Ongeldige hoek in de rit")
            rijen.append(rij)
        for j, naam in enumerate(namen):
            as_ = self.assen[naam]
            # begint de rit waar de motor nu staat?
            if abs(rijen[0][j] * as_.spr - as_.doel) / as_.spr > math.radians(3):
                raise ValueError(f"Motor {naam}: rit begint niet op de huidige stand")
            # kan de motor dit tempo aan?
            snelst = max(abs(rijen[i + 1][j] - rijen[i][j]) for i in range(len(rijen) - 1)) / dt * as_.spr
            if snelst > min(as_.vmax, frequentie_limiet()) * 1.2:
                raise ValueError(f"Motor {naam}: beweging te snel ({snelst / (as_.spr * 2 * math.pi) * 60:.1f} tpm)")
        nu = time.monotonic()
        self.rit = {"id": data.get("id"), "tabel": rijen, "dt": dt, "duur": dt * (len(rijen) - 1),
                    "klok": 0.0, "rate": 1.0, "doel_rate": 1.0, "klaar": False, "vorige": nu}
        self.laatste_bericht = nu

    def _rit_stap(self, nu):
        """Klok van de rit vooruit en de doelen van elke motor (stappen, stappen/s)."""
        r = self.rit
        dt = max(0.0, min(0.1, nu - r["vorige"]))
        r["vorige"] = nu
        if not r["klaar"]:
            oud = r["rate"]
            stap = RIT_REM * dt
            r["rate"] = max(r["doel_rate"], oud - stap) if r["doel_rate"] < oud else min(r["doel_rate"], oud + stap)
            r["klok"] = min(r["duur"], r["klok"] + (oud + r["rate"]) / 2 * dt)
            if r["klok"] >= r["duur"]:
                r["klaar"] = True
        rijen, n = r["tabel"], len(r["tabel"]) - 1
        x = r["klok"] / r["dt"]
        i = min(int(x), n - 1)
        f = x - i
        a, b = rijen[i], rijen[i + 1]
        tempo = 0.0 if r["klaar"] else r["rate"]
        doelen = {}
        for j, (naam, as_) in enumerate(self.assen.items()):
            hoek = a[j] + (b[j] - a[j]) * f
            snelheid = (b[j] - a[j]) / r["dt"] * tempo
            doelen[naam] = (hoek * as_.spr, snelheid * as_.spr)
        return doelen

    def rit_status(self):
        r = self.rit
        if r is None:
            return None
        return {"id": r["id"], "t": r["klok"], "duur": r["duur"], "rate": r["rate"],
                "doel_rate": r["doel_rate"], "klaar": r["klaar"]}

    def _schermtijd(self, t_scherm):
        """Zet de klok van het scherm om naar de klok van de Pi.

        Het verschil tussen beide klokken = de kortste reistijd die we tot nu toe zagen;
        zo telt een bericht dat te laat aankomt toch op het juiste tijdstip mee.
        """
        nu = time.monotonic()
        if not isinstance(t_scherm, (int, float)) or not math.isfinite(t_scherm):
            return nu
        verschil = nu - t_scherm
        if self._klok is None or verschil < self._klok:
            self._klok = verschil
        else:
            self._klok += 0.0005                # langzaam bijsturen als de klokken uiteenlopen
        return min(nu, t_scherm + self._klok)

    def _regellus(self):
        periode = 1 / REGEL_HZ
        try:                                    # hoogste prioriteit voor deze draad, als dat mag
            os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(20))
        except (AttributeError, OSError):
            pass
        volgende = time.monotonic()
        while self.loopt:
            start = time.monotonic()
            with self.slot:
                try:
                    self._regelstap(start)
                except Exception as fout:
                    self.hardware_fout = True
                    self._alles_stop(f"Motorsturing mislukt: {fout}")
            # strak ritme: elke 10 ms, zonder dat vertraging zich opstapelt
            volgende += periode
            wacht = volgende - time.monotonic()
            if wacht < -periode:
                volgende = time.monotonic()
            elif wacht > 0:
                time.sleep(wacht)

    def _regelstap(self, nu):
        if not self.aan or self.vasthouden:
            return
        stil = nu - self.laatste_bericht
        doelen = None
        if self.rit is not None:
            if stil > RIT_WATCHDOG:
                self._alles_stop("Verbinding met de bediening verloren")
                return
            doelen = self._rit_stap(nu)
        else:
            beweegt = any(a.doel_snelheid or a.freq for a in self.assen.values())
            if stil > WATCHDOG and beweegt:
                self._alles_stop("Verbinding met de bediening verloren")
                return
        for naam, as_ in self.assen.items():
            achter = as_.regel(nu, *doelen[naam]) if doelen else as_.regel(nu)
            if abs(achter) > MAX_ACHTERSTAND:
                self._alles_stop(f"Motor {naam}: berekende positie wijkt af "
                                 f"({math.degrees(achter):.0f}°; geen positieterugkoppeling)")
                break

    def sluit(self):
        self.sluitend = True
        self.loopt = False
        with self.slot:
            self._alles_stop()
            for onderdeel in [*self.assen.values(), self.sleep, self.enable]:
                if onderdeel is not None:
                    try:
                        onderdeel.sluit() if isinstance(onderdeel, As) else onderdeel.close()
                    except Exception as fout:
                        print("Afsluiten:", fout)
        if self.draad is not None:
            self.draad.join(1.0)


# ############################################################
#
#   DEEL 2 · SIMULATIE
#
#   >>> DIT IS EEN SAMENVATTING VAN DE SIMULATIE <<<
#
#   Hieronder staat de rekenkern van de MOTIO-simulator (Simulator/js),
#   samengebracht in één blok zodat dit bestand op zichzelf werkt. Alleen
#   de delen die nodig zijn om te tekenen zitten erin: geometrie, kinematica,
#   veiligheidscontroles, patronen, de simulatie zelf en het tekenen van het
#   papier. De 3D-weergave, montagehandleiding en onderdelenlijst niet.
#
#   De simulator blijft de bron van de waarheid. Pas je iets aan in
#   Simulator/js, kopieer het dan ook hierheen.
#
#   Aanpassingen t.o.v. Simulator/js (gemarkeerd met "SAMENVATTING:"),
#   zodat het vlot draait op de Pi:
#     - simulation.js: audit() en workspace() worden niet berekend bij elk
#       patroon. Die zijn alleen voor de validatiepagina (scheelt ~4 s).
#     - simulation.js: HOME rekent in stappen van 0,01 s (zoals tekenen),
#       niet 0,002 s. Het volledige HOME-pad wordt vooraf nog steeds gecontroleerd.
#     - collisionDetection.js: de keten van elk onderdeel wordt één keer
#       bepaald i.p.v. per paar. Zelfde resultaat, ~20 % sneller.
#     - patterns.js: patroon 'eigen' (tabblad Eigen) met safeRPM(): de papier-
#       snelheid wordt begrensd tot 70 % van alle motor- en pengrenzen.
#     - patterns.js: testpatroon 'kruis' (tabblad Machine): 4 rechte lijnen van
#       90 mm, 90° uit elkaar, om de echte machine na te meten.
#
#   Bestanden in deze samenvatting (in laadvolgorde):
#     math.js, machineGeometry.js, kinematics.js, paperTransform.js, singularityAnalysis.js, collisionDetection.js, structuralEstimate.js, motorAnalysis.js, mechanics.js, validation.js, bubbleText.js, patterns.js, simulation.js, renderers.js
#
# ############################################################

SIMULATIE = r'''
// ---------- Simulator/js/math.js ----------
(function () {
'use strict';
const TAU = 2 * Math.PI;
const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
const cross = (a,b) => a.x*b.y-a.y*b.x;
const subtract = (a,b) => ({x:a.x-b.x,y:a.y-b.y});
function pointSegment(p,a,b) {
 const dx=b.x-a.x,dy=b.y-a.y,den=dx*dx+dy*dy;
 const t=den ? Math.max(0,Math.min(1,((p.x-a.x)*dx+(p.y-a.y)*dy)/den)) : 0;
 return distance(p,{x:a.x+t*dx,y:a.y+t*dy});
}
function segmentsDistance(a,b,c,d) {
 const ab=subtract(b,a),cd=subtract(d,c),den=cross(ab,cd);
 if(Math.abs(den)>1e-9) {
  const ca=subtract(c,a),t=cross(ca,cd)/den,u=cross(ca,ab)/den;
  if(t>=0&&t<=1&&u>=0&&u<=1)return 0;
 }
 return Math.min(pointSegment(a,c,d),pointSegment(b,c,d),pointSegment(c,a,b),pointSegment(d,a,b));
}
const gearPitchRadius=(teeth,module)=>teeth*module/2;
const gearCenter=(motorTeeth,outputTeeth,module)=>gearPitchRadius(motorTeeth,module)+gearPitchRadius(outputTeeth,module);
window.MotioMath={TAU,distance,cross,subtract,pointSegment,segmentsDistance,gearPitchRadius,gearCenter};
})();

// ---------- Simulator/js/machineGeometry.js ----------
(function () {
'use strict';
// Length mm, angle rad, time s, force N, mass kg; motor calculations convert to SI.
const DEFAULT_CONFIG=Object.freeze({patternId:'flower5',wordText:'MOTIO',rpmA:.8,rpmB:-.425,rpmC:-1.8,phaseA:49.0031578912355,phaseB:154.84031330144893,phaseC:0,radiusA:65,radiusB:65,lengthA:180,lengthB:160,
 pivotAx:280,pivotAy:180,pivotBx:160,pivotBy:100,paperX:150,paperY:280,paperRadius:105,paperMargin:10,paperThickness:6,paperMass:.45,
 stiffenerThickness:0,hubHeight:5,hubRadius:9.5,hubBoltRadius:6.35,armHardwareMass:.03,crankDensity:1240,loadReserve:1.1,
 motorStepAngle:1.8,motorCurrent:1.68,motorVoltage:2.8,motorHoldingTorque:.36,motorWidth:42.3,motorLength:38,motorShaftDiameter:5,motorMountPitch:31,
 motorSupplyVoltage:12,motorDriveCurrent:1.2,motorStepsPerFullStep:32,motorCurveConditionsConfirmed:0,motorRadialLimit:28,motorRadialReference:20,motorAxialLimit:10,
 rodWidth:24,rodHeight:16,rodWall:3,materialE:1800,density:1240,crankWidth:24,crankHeight:6,rodZA:44,rodZB:65,crankZA:21,crankZB:30,
 baseX:0,baseY:0,baseWidth:358,baseHeight:404,baseThickness:6,bottomThickness:6,boxHeight:112,wallThickness:6,frameBraceX:8,paperZ:23,clearance:3,branch:-1,
 // Direct 1:1 drive: motor and output have the same speed and direction.
 // Keep SIMV7 motion limits. The half-step datasheet curve cannot prove
 // capacity at these low speeds or with the 1/32 driver setting.
 maxRPM:8,maxPaperRPM:16,acceleration:1,paperAcceleration:3,maxPenSpeed:120,maxPenAcceleration:150,
 dragForce:2,verticalForce:2,efficiency:.95,frictionAB:.025,frictionC:.03,rotorInertia:0.0000068,couplingInertia:0.0000005,penMass:.10,
 penDiameter:10,penMinDiameter:6,penMaxDiameter:12,holderRadius:14,jointRadius:20,jointShaftRadius:10,jointBoreRadius:6.5,
 conditionCaution:10,conditionCritical:100,transmissionCaution:.20,transmissionCritical:.05,parallelStop:.10,workspaceStep:10,testResolution:48,positionTolerance:.5,deflectionLimit:.5,reachAngle:-130});
const cache=new WeakMap();
function normalize(input={}) {
 const c={...DEFAULT_CONFIG,...input};
 // Imported SIMV7 configurations keep their motion settings; obsolete gearing
 // parameters cannot introduce a transmission into this direct-drive version.
 for(const k of ['outputTeethA','outputTeethB','outputTeethC','motorTeeth','gearModule','motorDirectionA','motorDirectionB','motorDirectionC','gearInertia','couplingRadius','couplingHeight','spindleBearingLow','spindleBearingHigh'])delete c[k];
 for(const k of Object.keys(DEFAULT_CONFIG))if(!['patternId','wordText'].includes(k)&&!Number.isFinite(c[k]))throw Error('Ongeldige parameter: '+k);
 if(typeof c.wordText!=='string')throw Error('Gebruik 1 tot 8 letters (A–Z).');
 c.wordText=c.wordText.trim().toUpperCase();
 if(!/^[A-Z]{1,8}$/.test(c.wordText))throw Error('Gebruik 1 tot 8 letters (A–Z), zonder spaties of cijfers.');
 if(typeof c.patternId!=='string'||(c.patternId&&window.MotioPatterns&&!window.MotioPatterns.get(c.patternId)))throw Error('Onbekend patroon');
 for(const k of ['radiusA','radiusB','lengthA','lengthB','paperRadius','paperThickness','paperMass','rodWidth','rodHeight','rodWall','materialE','density','efficiency','workspaceStep','baseWidth','baseHeight','baseThickness','boxHeight','wallThickness','penDiameter','bottomThickness','hubHeight','hubRadius','hubBoltRadius','crankDensity','loadReserve','motorStepAngle','motorCurrent','motorVoltage','motorWidth','motorLength','motorShaftDiameter','motorMountPitch','motorStepsPerFullStep','motorRadialLimit','motorRadialReference','motorAxialLimit'])if(c[k]<=0)throw Error(k+' moet positief zijn');
 if(c.stiffenerThickness!==0)throw Error('SIMV7 gebruikt geen metalen verstevigingsplaatjes');
 if(c.hubRadius<=c.hubBoltRadius+1.5||c.hubHeight<5||c.loadReserve<1)throw Error('Naafgeometrie of belastingsreserve ongeldig');
 if(![1,2,4,8,16,32].includes(c.motorStepsPerFullStep))throw Error('Microstepping: kies 1, 2, 4, 8, 16 of 32');
 if(c.boxHeight<=2*c.baseThickness||2*c.wallThickness>=Math.min(c.baseWidth,c.baseHeight))throw Error('Ongeldige box- of wandafmetingen');
 if(c.rodWall*2>=Math.min(c.rodWidth,c.rodHeight))throw Error('Kokerwand sluit de doorsnede');
 if(![-1,1].includes(c.branch)||c.clearance<0||c.efficiency>1)throw Error('Ongeldige branch, vrijloop of efficiëntie');
 if(c.penDiameter<c.penMinDiameter||c.penDiameter>c.penMaxDiameter||c.penMaxDiameter>=c.jointBoreRadius*2)throw Error('Pen past niet in doorlopende boring');
 if(c.paperMargin<0||c.paperMargin>=c.paperRadius)throw Error('Ongeldige papiermarge');

 for(const key of ['A','B','C'])if(c.motorCurves?.[key]) {
  const curve=c.motorCurves[key];
  if(!Array.isArray(curve.points)||curve.points.length<2||!curve.source)throw Error('Motorcurve vereist bron en minstens twee [RPM, Nm]-punten');
  curve.points.forEach((p,i)=>{if(!Array.isArray(p)||p.length!==2||p.some(v=>!Number.isFinite(v)||v<0)||(i&&p[0]<=curve.points[i-1][0]))throw Error('Motorcurve: oplopende RPM en niet-negatief koppel vereist');});
 }
 // A frozen snapshot prevents cached geometry drifting away from its configuration.
 for(const k of ['maxRPM','maxPaperRPM','acceleration','paperAcceleration','maxPenSpeed','maxPenAcceleration','positionTolerance','deflectionLimit'])if(c[k]<=0)throw Error(k+' moet positief zijn');
 for(const k of ['dragForce','verticalForce','penMass','rotorInertia','couplingInertia','frictionAB','frictionC'])if(c[k]<0)throw Error(k+' mag niet negatief zijn');
 if(c.workspaceStep<2||c.workspaceStep>50||c.testResolution<8||c.testResolution>180||!Number.isInteger(c.testResolution))throw Error('Workspace stap 2–50 mm; testresolutie 8–180 geheel');
 if(![0,1].includes(c.motorCurveConditionsConfirmed))throw Error('Drivercondities moeten 0 of 1 zijn');
 if(!(0<c.transmissionCritical&&c.transmissionCritical<c.transmissionCaution&&c.transmissionCaution<1&&c.conditionCaution>1&&c.conditionCritical>c.conditionCaution&&c.parallelStop>0&&c.parallelStop<1))throw Error('Ongeldige singulariteitsgrenzen');
 const freeze=o=>{if(o&&typeof o==='object'){Object.values(o).forEach(freeze);Object.freeze(o);}return o;};
 return freeze(structuredClone(c));
}
function build(c=DEFAULT_CONFIG) {
 if(cache.has(c))return cache.get(c);
 const paper={x:c.paperX,y:c.paperY,radius:c.paperRadius,safeRadius:c.paperRadius-c.paperMargin,z:c.paperZ,thickness:c.paperThickness,width:2*c.paperRadius,height:2*c.paperRadius,margin:c.paperMargin,mass:c.paperMass};
 const motorZ=-c.motorLength/2;
 const g={...c,base:{x:c.baseX,y:c.baseY,width:c.baseWidth,height:c.baseHeight,z:0,thickness:c.baseThickness},box:{height:c.boxHeight,wall:c.wallThickness,bottom:c.baseThickness-c.boxHeight,bottomThickness:c.bottomThickness},paper,driveSign:1,
  motor:{model:'SY42STH38-1684A',width:c.motorWidth,length:c.motorLength,shaftRadius:c.motorShaftDiameter/2,shaftLength:24,shaftMin:23,shaftMax:25,mountingPitch:c.motorMountPitch,mountingHole:'M3',holeDepth:4.5,bossRadius:11,bossHeight:4.5,z:motorZ},
  hub:{radius:c.hubRadius,height:c.hubHeight,boltRadius:c.hubBoltRadius,source:'Pololu 1998',pilotRadius:0,pilotHeight:0,rootRadius:17,bore:c.motorShaftDiameter/2},bearingP:{inner:10,outer:16,height:7},
  pen:{min:c.penMinDiameter,max:c.penMaxDiameter,radius:c.penDiameter/2,holderRadius:c.holderRadius,jointRadius:c.jointRadius,shaftRadius:c.jointShaftRadius,boreRadius:c.jointBoreRadius,clampZ:Math.max(c.rodZA,c.rodZB)+c.rodHeight/2+c.clearance+13,knobRadius:8,knobReach:36},
  material:{name:'PLA · E conservatief 1800 MPa, printproef vereist',E:c.materialE,density:c.density,verified:false},
  hardware:{motorBolt:10,washerM3:.8,hubWasher:.5,hubBolt:10,hubBoltB:14,plateBolt:10,washerM8:1.6,nutM8:8,stiffenerSize:60,stiffenerThickness:c.stiffenerThickness,flangeThickness:c.hubHeight,flangeRadius:c.hubRadius,flangePitch:c.hubBoltRadius}};
 for(const key of ['A','B','C']) {
  const pivot=key==='C'?{x:paper.x,y:paper.y}:{x:c['pivot'+key+'x'],y:c['pivot'+key+'y']};
  const top=key==='C'?paper.z-paper.thickness/2:c['crankZ'+key]-c.crankHeight/2-(key==='B'?4:0);
  g[key]={pivot,motor:{...pivot},crankZ:c['crankZ'+key],rodZ:c['rodZ'+key],hubBottom:top-c.hubHeight,hubTop:top,ratio:1,motorSign:1};
 }
 g.mounting={threadEngagement:g.hardware.motorBolt-c.baseThickness-c.stiffenerThickness-g.hardware.washerM3,shaftAboveDeck:24-c.baseThickness,bossAboveDeck:4.5-c.baseThickness};
 g.tubeArea=c.rodWidth*c.rodHeight-(c.rodWidth-2*c.rodWall)*(c.rodHeight-2*c.rodWall);
 g.tubeI=(c.rodWidth*c.rodHeight**3-(c.rodWidth-2*c.rodWall)*(c.rodHeight-2*c.rodWall)**3)/12;
 g.tubeIxy=(c.rodHeight*c.rodWidth**3-(c.rodHeight-2*c.rodWall)*(c.rodWidth-2*c.rodWall)**3)/12;
 cache.set(c,g);cache.set(g,g);return g;
}
// The same primitive envelopes feed 3D, sections, picking and collision checking.
function bodies(g,pose,detail=true) {
 const all=[],add=(id,bom,group,shape,props)=>all.push({id,bom,group,shape,instance:id,mount:bom,...props});
 const box=(id,bom,group,x,y,z,w,l,h,props={})=>add(id,bom,group,'box',{x,y,z,w,l,h,...props});
 const cyl=(id,bom,group,x,y,z,r,h,inner=0,props={})=>add(id,bom,group,inner?'ring':'cylinder',{x,y,z,r,h,inner,...props});
 const beam=(id,bom,group,a,b,z,w,h,props={})=>add(id,bom,group,'beam',{a,b,z,w,h,...props});
 const pitch=g.motor.mountingPitch/2,b=g.base;
 const motorHoles=()=>[-1,1].flatMap(x=>[-1,1].map(y=>({x:x*pitch,y:y*pitch,r:1.8,h:20})));
 const hubHoles=(angle,h,r=1.7)=>Array.from({length:4},(_,i)=>({x:g.hub.boltRadius*Math.cos(angle+i*Math.PI/2),y:g.hub.boltRadius*Math.sin(angle+i*Math.PI/2),r,h}));
 const bolt=(id,bom,mount,x,y,top,length,washer=0,csk=false,key=null)=>{
  if(!detail&&!id.startsWith('crankFix'))return; // Fixed mounting screws checked by mountingFit.
  const props={mount,instance:id,...(key?{assemblyGroup:'unit'+key}:{})};
  cyl(id+'-stem',bom,'fastener',x,y,top+washer-length/2,1.5,length,0,props);
  cyl(id+'-head',bom,'fastener',x,y,csk?top-.85:top+washer+1.5,csk?2.8:2.75,csk?1.7:3,0,props);
  if(washer)cyl(id+'-washer',bom==='M3-BOLT'?'M3-WASHER':'HUB-WASHER','fastener',x,y,top+washer/2,bom==='M3-BOLT'?4.5:3.5,washer,1.6,{...props,instance:id+'-washer'});
 };
 for(const [id,z] of [['BASE',3]]){
  box(id,'BASE','frame',b.x+b.width/2,b.y+b.height/2,z,b.width,b.height,6);
  all.at(-1).holes=[];
  for(const key of ['A','B','C']){const o=g[key].pivot;all.at(-1).holes.push({x:o.x-b.width/2,y:o.y-b.height/2,r:11.25,h:20},...motorHoles().map(h=>({...h,x:h.x+o.x-b.width/2,y:h.y+o.y-b.height/2})));}
  all.at(-1).slots=[140,240].flatMap(y=>[100,250].map(x=>({x:x-b.width/2,y:y-b.height/2,w:20.2,l:6.2})));
 }
 const wall=g.box.wall,lo=g.box.bottom+g.box.bottomThickness;
 box('box-bottom','BOTTOM','frame',b.width/2,b.height/2,g.box.bottom+g.box.bottomThickness/2,b.width,b.height,g.box.bottomThickness);
 box('box-back','WALL-FB','frame',b.width/2,wall/2,lo/2,b.width,wall,-lo);
 box('box-front','WALL-FB','frame',b.width/2,b.height-wall/2,lo/2,b.width,wall,-lo);
 box('box-left','WALL-LR','frame',wall/2,b.height/2,lo/2,wall,b.height-2*wall,-lo);
 box('box-right','WALL-LR','frame',b.width-wall/2,b.height/2,lo/2,wall,b.height-2*wall,-lo);
 for(const [i,y] of [140,240].entries()){
  const props={instance:'brace'+i};
  box('brace'+i,'RIB','frame',b.width/2,y,-15,b.width-2*wall,6,30,props);
  for(const [j,x] of [100,250].entries())box('braceTab'+i+j,'RIB','frame',x,y,3,20,6,6,props);
 }
 for(const key of ['A','B','C']){
  const d=g[key],o=d.pivot,a=pose?.q?.[key]||0,unit={instance:'motor'+key};
  box('motor'+key,'MOTOR','drive',o.x,o.y,g.motor.z,g.motor.width,g.motor.width,g.motor.length,{...unit,holes:motorHoles().map(h=>({...h,z:g.motor.length/2-g.motor.holeDepth/2,r:1.5,h:g.motor.holeDepth}))});
  cyl('motorShaft'+key,'MOTOR','shaft',o.x,o.y,12,g.motor.shaftRadius,24,0,unit);
  cyl('motorBoss'+key,'MOTOR','shaft',o.x,o.y,2.25,11,4.5,g.motor.shaftRadius,unit);
  for(const x of [-1,1])for(const y of [-1,1])bolt('motorFix'+key+x+','+y,'M3-BOLT','MOTOR-FIX',o.x+x*pitch,o.y+y*pitch,b.thickness,g.hardware.motorBolt,g.hardware.washerM3);
  const hc={instance:'hub'+key,mount:'HUB-'+key,assemblyGroup:'unit'+key};
  cyl('hub'+key,'HUB','drive',o.x,o.y,(d.hubBottom+d.hubTop)/2,g.hub.radius,g.hub.height,g.hub.bore,{...hc,holes:[...hubHoles(a,7,1.5),{axis:'x',angle:a+Math.PI/4,x:6*Math.cos(a+Math.PI/4),y:6*Math.sin(a+Math.PI/4),r:1.5,h:10}]});
  // One supplied radial M3 set screw; the 1.5 mm Allen key reaches it from outside.
  const ang=a+Math.PI/4;
  cyl('hubSet'+key,'HUB-SET','fastener',o.x+6.5*Math.cos(ang),o.y+6.5*Math.sin(ang),(d.hubBottom+d.hubTop)/2,1.5,8,0,{axis:'x',angle:ang,mount:'HUB-LOCK-'+key,assemblyGroup:'unit'+key,approachSign:1,instance:'hubSet'+key});
 }
 const p=g.paper,angle=pose?.q?.C||0;
 cyl('platter','PL','platter',p.x,p.y,p.z,p.radius,p.thickness,0,{assemblyGroup:'unitC',holes:[{x:0,y:0,r:2.8,h:p.thickness+2},...hubHoles(angle,p.thickness+2),...hubHoles(angle,1.72,2.9).map(h=>({...h,z:p.thickness/2-.85}))]});
 for(let i=0;i<4;i++){const a=angle+i*Math.PI/2;bolt('plateFix'+i,'PL-BOLT','PL-FIX',p.x+g.hub.boltRadius*Math.cos(a),p.y+g.hub.boltRadius*Math.sin(a),p.z+p.thickness/2,g.hardware.plateBolt,0,true,'C');}
 cyl('paper','PAPER','paper',p.x,p.y,p.z+p.thickness/2+.1,p.radius,.2);
 if(!pose?.valid)return all;
 for(const key of ['A','B']){
  const d=g[key],e=key==='A'?pose.a:pose.b,a=pose.q[key],uK={x:(e.x-d.pivot.x)/g['radius'+key],y:(e.y-d.pivot.y)/g['radius'+key]},crank={instance:'K-'+key,assemblyGroup:'unit'+key};
  beam('crank'+key,'K-'+key,'moving',{x:d.pivot.x+12*uK.x,y:d.pivot.y+12*uK.y},{x:e.x-5*uK.x,y:e.y-5*uK.y},d.crankZ,g.crankWidth,g.crankHeight,crank);
  cyl('crankHub'+key,'K-'+key,'moving',d.pivot.x,d.pivot.y,d.crankZ,g.hub.rootRadius,g.crankHeight,2.8,{...crank,holes:hubHoles(a,12)});
  if(key==='B')cyl('crankBossB','K-B','moving',d.pivot.x,d.pivot.y,d.hubTop+2,14,4,2.8,{...crank,holes:hubHoles(a,12)});
  cyl('crankEnd'+key,'K-'+key,'moving',e.x,e.y,d.crankZ,12,g.crankHeight,4.2,crank);
  for(let i=0;i<4;i++){const q=a+i*Math.PI/2;bolt('crankFix'+key+i,key==='A'?'HUB-BOLT-A':'HUB-BOLT-B','K-FIX-'+key,d.pivot.x+g.hub.boltRadius*Math.cos(q),d.pivot.y+g.hub.boltRadius*Math.sin(q),d.crankZ+g.crankHeight/2,key==='A'?g.hardware.hubBolt:g.hardware.hubBoltB,.5,false,key);}
  const L=g['length'+key],u={x:(pose.pen.x-e.x)/L,y:(pose.pen.y-e.y)/L},arm={instance:'L-'+key};
  beam('rod'+key,'L-'+key,'moving',{x:e.x+12*u.x,y:e.y+12*u.y},{x:pose.pen.x-(g.pen.jointRadius-2)*u.x,y:pose.pen.y-(g.pen.jointRadius-2)*u.y},d.rodZ,g.rodWidth,g.rodHeight,{...arm,wall:g.rodWall});
  const top=d.crankZ+g.crankHeight/2,seat=d.rodZ-3.5,post={instance:'E-'+key};
  cyl('elbow'+key,'E-'+key,'moving',e.x,e.y,(top+seat-2)/2,7,seat-top-2,4.2,post);
  cyl('elbowNeck'+key,'E-'+key,'moving',e.x,e.y,seat-1,6,2,4.2,post);
  const under=d.crankZ-g.crankHeight/2-g.hardware.washerM8,length=key==='A'?50:60,mount='ELBOW-BOLT-'+key;
  cyl('elbowBolt'+key,key==='A'?'M8-BOLT-A':'M8-BOLT-B','moving',e.x,e.y,under+length/2,4,length,0,{mount,instance:'elbowBolt'+key});
  cyl('elbowHead'+key,key==='A'?'M8-BOLT-A':'M8-BOLT-B','moving',e.x,e.y,under-2.65,7.51,5.3,0,{mount,instance:'elbowBolt'+key,segments:6});
  cyl('elbowWasher'+key+'-1','M8-WASHER','moving',e.x,e.y,under+.8,8,1.6,4.2,{mount});
  const upper=d.rodZ+g.rodHeight/2;
  cyl('elbowSpacer'+key,'E-SPACER','moving',e.x,e.y,d.rodZ+5.75,6,4.5,4.2,{mount:'ELBOW-FIX'});
  cyl('elbowWasher'+key+'1','M8-WASHER','moving',e.x,e.y,upper+.8,8,1.6,4.2,{mount:'ELBOW-FIX'});
  cyl('elbowNut'+key,'M8-NUT','moving',e.x,e.y,upper+1.6+4,7.51,8,4,{mount:'ELBOW-FIX',segments:6});
  for(const [id,pt] of [['E',e],['P',pose.pen]]){
   const big=id==='P',outer=big?16:11.05,bore=big?12.3:7.3;
   cyl('end'+id+key,'L-'+key,'moving',pt.x,pt.y,d.rodZ,big?g.pen.jointRadius:15,g.rodHeight,outer,arm);
   cyl('armShoulder'+id+key,'L-'+key,'moving',pt.x,pt.y,d.rodZ-5.75,outer,4.5,bore,arm);
   cyl('joint'+id+key,big?'6804':'608','joint',pt.x,pt.y,d.rodZ,big?16:11,7,big?10:4,{mount:(big?'6804-':'608-JOINT-')+key});
  }
 }
 const pt=pose.pen,low=g.A.rodZ,high=g.B.rodZ,z=g.pen.clampZ,bottom=low-8.5,top=z-3.5;
 const carrier={instance:'penCarrier'};
 cyl('penSleeve','P','pen',pt.x,pt.y,(bottom+top)/2,9.95,top-bottom,6.5,carrier);
 cyl('penShoulder','P','pen',pt.x,pt.y,low-6,12,5,6.5,carrier);
 cyl('penSpacer','SP-P','pen',pt.x,pt.y,(low+high)/2,12,high-low-7,10.1);
 cyl('penTopSpacer','SP-P-TOP','pen',pt.x,pt.y,(high+3.5+z-11)/2,12,z-11-high-3.5,10.1);
 const holder={instance:'holder',holes:[{x:0,y:0,z:-7,r:10.1,h:8.02},{axis:'x',x:10,y:0,r:2.2,h:12},{axis:'x',x:7,y:0,r:4.4,h:5},{axis:'x',x:12.7,y:0,r:4.15,h:3.6,segments:6}],slots:[{x:12,y:0,z:-7,w:24,l:1,h:8.02}]};
 cyl('holder','PEN','pen',pt.x,pt.y,z,g.pen.holderRadius,22,g.pen.boreRadius,holder);
 for(const sign of [-1,1])box('holderEar'+sign,'PEN','pen',pt.x+15.5,pt.y+sign*3.75,z-7,11,6.5,8,{instance:'holder',holes:[{axis:'x',angle:Math.PI/2,x:1.5,y:0,z:0,r:1.7,h:20},...(sign>0?[{axis:'x',angle:Math.PI/2,x:1.5,y:1.8,r:3.3,h:3,segments:6}]:[])]});
 cyl('holderClampBolt','COLLAR-BOLT','pen',pt.x+17,pt.y,z-7,1.5,20,0,{axis:'x',angle:Math.PI/2});
 cyl('holderClampHead','COLLAR-BOLT','pen',pt.x+17,pt.y-8.5,z-7,2.75,3,0,{axis:'x',angle:Math.PI/2,instance:'holderClampBolt'});
 // Count both screw primitives as one purchased screw.
 all.find(v=>v.id==='holderClampBolt').instance='holderClampBolt';
 cyl('holderClampNut','M3-NUT','pen',pt.x+17,pt.y+5.7,z-7,3.18,2.4,1.5,{axis:'x',angle:Math.PI/2,segments:6});
 cyl('penClampNut','M4-NUT','pen',pt.x+12.3,pt.y,z,4.04,3.2,2,{axis:'x',segments:6});
 const bush={instance:'penBush'};
 cyl('centeringBush','BUSH','pen',pt.x,pt.y,z+4,g.pen.boreRadius,14,g.pen.radius+.15,{...bush,slots:[{x:6,y:0,w:5,l:1}],holes:[{axis:'x',x:5.5,y:0,z:-4,r:4.4,h:8}]});
 cyl('bushFlange','BUSH','pen',pt.x,pt.y,z+11.5,8,1,g.pen.radius+.15,bush);
 const screwStart=g.pen.radius+3;
 cyl('clampScrew','CLAMP-SCREW','pen',pt.x+(screwStart+33)/2,pt.y,z,2,25,0,{axis:'x'});
 box('clampPad','PAD','pen',pt.x+g.pen.radius+1,pt.y,z,2,6,6);
 box('clampKnob','KNOB','pen',pt.x+33,pt.y,z,6,16,16,{holes:[{axis:'x',x:0,y:0,r:2.2,h:10},{axis:'x',x:1.5,y:0,r:4.15,h:3.1,segments:6}]});
 const tip=p.z+p.thickness/2+.2,penTop=z+21;
 cyl('pen','PEN-TOOL','pen',pt.x,pt.y,(tip+penTop)/2,g.pen.radius,penTop-tip);
 return all;
}
// Shared exterior bounds for the isolated component view and compound BOM dimensions.
function bounds(parts){
 const limits=parts.map(b=>{
  const a=b.angle||0,beam=b.shape==='beam';
  return {x:beam?(b.a.x+b.b.x)/2:b.x,y:beam?(b.a.y+b.b.y)/2:b.y,z:b.z,
   w:beam?Math.abs(b.b.x-b.a.x)+b.w:b.axis==='x'?Math.abs(Math.cos(a))*b.h+Math.abs(Math.sin(a))*2*b.r:b.w||2*b.r,
   l:beam?Math.abs(b.b.y-b.a.y)+b.w:b.axis==='x'?Math.abs(Math.sin(a))*b.h+Math.abs(Math.cos(a))*2*b.r:b.l||2*b.r,h:b.axis==='x'?2*b.r:b.h};
 });
 const result={};for(const [axis,size] of [['x','w'],['y','l'],['z','h']]){
  const lo=Math.min(...limits.map(b=>b[axis]-b[size]/2)),hi=Math.max(...limits.map(b=>b[axis]+b[size]/2));result[axis]=(lo+hi)/2;result[size]=hi-lo;
 }return result;
}
// Small polygon cuts for visible drilled passages. No CSG dependency or thread model.
// Planes use n·p <= d; subtracting a convex hole leaves convex drawable fragments.
function clipPolygon(points,plane){
 const out=[],distance=p=>plane.x*p.x+plane.y*p.y+plane.z*p.z-plane.d;
 for(let i=0;i<points.length;i++){
  const a=points[i],b=points[(i+1)%points.length],da=distance(a),db=distance(b),ina=da<=1e-8,inb=db<=1e-8;
  if(ina)out.push(a);
  if(ina!==inb){const t=da/(da-db);out.push({x:a.x+t*(b.x-a.x),y:a.y+t*(b.y-a.y),z:a.z+t*(b.z-a.z)});}
 }
 if(out.length<3)return [];
 const area={x:0,y:0,z:0};
 for(let i=0;i<out.length;i++){const a=out[i],b=out[(i+1)%out.length];area.x+=a.y*b.z-a.z*b.y;area.y+=a.z*b.x-a.x*b.z;area.z+=a.x*b.y-a.y*b.x;}
 return Math.hypot(area.x,area.y,area.z)>1e-7?out:[];
}
function subtractPolygon(points,planes){
 if(points.length<3)return [];
 if(planes.some(n=>points.every(p=>n.x*p.x+n.y*p.y+n.z*p.z>n.d-1e-8)))return [points];
 const pieces=[];let inside=points;
 for(const plane of planes){
  if(inside.length<3)break;
  const outside=clipPolygon(inside,{x:-plane.x,y:-plane.y,z:-plane.z,d:-plane.d});
  if(outside.length>=3)pieces.push(outside);
  inside=clipPolygon(inside,plane);
 }
 return pieces;
}
function prism(center,r,h,axis='z',angle=0,count=24){
 const n=axis==='x'?{x:Math.cos(angle),y:Math.sin(angle),z:0}:{x:0,y:0,z:1};
 const u=axis==='x'?{x:0,y:0,z:1}:{x:1,y:0,z:0},v=axis==='x'?{x:-Math.sin(angle),y:Math.cos(angle),z:0}:{x:0,y:1,z:0};
 const plane=(normal,offset)=>({...normal,d:normal.x*center.x+normal.y*center.y+normal.z*center.z+offset});
 const planes=[plane(n,h/2),plane({x:-n.x,y:-n.y,z:-n.z},h/2)];
 const point=(a,t)=>({x:center.x+n.x*t+r*(u.x*Math.cos(a)+v.x*Math.sin(a)),y:center.y+n.y*t+r*(u.y*Math.cos(a)+v.y*Math.sin(a)),z:center.z+n.z*t+r*(u.z*Math.cos(a)+v.z*Math.sin(a))});
 for(let i=0;i<count;i++){const a=(i+.5)*Math.PI*2/count;planes.push(plane({x:u.x*Math.cos(a)+v.x*Math.sin(a),y:u.y*Math.cos(a)+v.y*Math.sin(a),z:u.z*Math.cos(a)+v.z*Math.sin(a)},r*Math.cos(Math.PI/count)));}
 return {planes,point,count};
}
function surfaces(b){
 const faces=[],push=(points,shade=1)=>{if(points.length>=3)faces.push({points,shade});},lo=b.z-b.h/2,hi=b.z+b.h/2;
 const quad=(a,c,d,e,shade)=>push([a,c,d,e],shade),p=(x,y,z)=>({x,y,z});
 if(b.shape==='box'){
  const x=b.x-b.w/2,X=b.x+b.w/2,y=b.y-b.l/2,Y=b.y+b.l/2;
  quad(p(x,y,lo),p(X,y,lo),p(X,Y,lo),p(x,Y,lo),.55);quad(p(x,y,hi),p(X,y,hi),p(X,Y,hi),p(x,Y,hi));
  quad(p(x,y,lo),p(X,y,lo),p(X,y,hi),p(x,y,hi),.72);quad(p(X,y,lo),p(X,Y,lo),p(X,Y,hi),p(X,y,hi),.82);
  quad(p(X,Y,lo),p(x,Y,lo),p(x,Y,hi),p(X,Y,hi),.64);quad(p(x,Y,lo),p(x,y,lo),p(x,y,hi),p(x,Y,hi),.75);
 }else{
  const count=b.segments||(b.r>100?72:b.r<=7?16:32),arc=b.arc||Math.PI*2;
  if(b.inner){
   for(let i=0;i<count;i++){
    const a=i*arc/count,t=(i+1)*arc/count,pt=(angle,r,z)=>p(b.x+r*Math.cos(angle),b.y+r*Math.sin(angle),z);
    quad(pt(a,b.r,hi),pt(t,b.r,hi),pt(t,b.inner,hi),pt(a,b.inner,hi));
    quad(pt(a,b.r,lo),pt(t,b.r,lo),pt(t,b.inner,lo),pt(a,b.inner,lo),.6);
    quad(pt(a,b.r,lo),pt(t,b.r,lo),pt(t,b.r,hi),pt(a,b.r,hi),.8);
    quad(pt(a,b.inner,lo),pt(t,b.inner,lo),pt(t,b.inner,hi),pt(a,b.inner,hi),.5);
   }
   if(b.arc)for(const a of [0,arc])quad(p(b.x+b.r*Math.cos(a),b.y+b.r*Math.sin(a),lo),p(b.x+b.inner*Math.cos(a),b.y+b.inner*Math.sin(a),lo),p(b.x+b.inner*Math.cos(a),b.y+b.inner*Math.sin(a),hi),p(b.x+b.r*Math.cos(a),b.y+b.r*Math.sin(a),hi),.75);
  }else{
   const cuts=[lo,hi,...(b.flats||[]).flatMap(f=>[b.z+f.z-f.h/2,b.z+f.z+f.h/2])].filter(z=>z>=lo&&z<=hi).sort((a,c)=>a-c);
   for(let band=1;band<cuts.length;band++){
    const z0=cuts[band-1],z1=cuts[band];if(z1-z0<1e-8)continue;
    let profile=Array.from({length:count},(_,i)=>p(b.x+b.r*Math.cos(i*Math.PI*2/count),b.y+b.r*Math.sin(i*Math.PI*2/count),z0));
    for(const flat of b.flats||[])if(Math.abs((z0+z1)/2-b.z-flat.z)<flat.h/2)profile=clipPolygon(profile,{x:Math.cos(flat.angle),y:Math.sin(flat.angle),z:0,d:b.x*Math.cos(flat.angle)+b.y*Math.sin(flat.angle)+b.r-flat.depth});
    const top=profile.map(pt=>({...pt,z:z1}));push(profile,.55);push(top);
    for(let i=0;i<profile.length;i++)quad(profile[i],profile[(i+1)%profile.length],top[(i+1)%profile.length],top[i],.75);
   }
  }
 }
 if(!b.holes?.length&&!b.slots?.length)return faces;
 const holes=(b.holes||[]).map(h=>prism({x:b.x+(h.x||0),y:b.y+(h.y||0),z:b.z+(h.z||0)},h.r,h.h,h.axis,h.angle,h.segments||32));
 const host=b.shape==='box'?[
  {x:1,y:0,z:0,d:b.x+b.w/2},{x:-1,y:0,z:0,d:-b.x+b.w/2},{x:0,y:1,z:0,d:b.y+b.l/2},{x:0,y:-1,z:0,d:-b.y+b.l/2},{x:0,y:0,z:1,d:hi},{x:0,y:0,z:-1,d:-lo}
 ]:prism(b,b.r,b.h,'z',0,b.segments||(b.r>100?72:b.r<=7?16:32)).planes;
 const bore=b.inner?prism(b,b.inner,b.h+2,'z',0,b.segments||(b.r>100?72:b.r<=7?16:32)).planes:null;
 const walls=[];
 for(const [index,hole] of holes.entries()){
  const candidates=Array.from({length:hole.count},(_,i)=>[hole.point(i*Math.PI*2/hole.count,-b.holes[index].h/2),hole.point((i+1)*Math.PI*2/hole.count,-b.holes[index].h/2),hole.point((i+1)*Math.PI*2/hole.count,b.holes[index].h/2),hole.point(i*Math.PI*2/hole.count,b.holes[index].h/2)]);
  for(const sign of [-1,1]){
   const cap=Array.from({length:hole.count},(_,i)=>hole.point(i*Math.PI*2/hole.count,sign*b.holes[index].h/2)),center=cap.reduce((s,v)=>({x:s.x+v.x/hole.count,y:s.y+v.y/hole.count,z:s.z+v.z/hole.count}),{x:0,y:0,z:0});
   if(host.every(n=>n.x*center.x+n.y*center.y+n.z*center.z<n.d-1e-5))candidates.push(cap);
  }
  for(let polygon of candidates){
   for(const plane of host)polygon=clipPolygon(polygon,plane);
   let pieces=bore?subtractPolygon(polygon,bore):[polygon];
   for(const [j,other] of holes.entries())if(j!==index)pieces=pieces.flatMap(f=>subtractPolygon(f,other.planes));
   walls.push(...pieces.filter(f=>f.length>=3).map(points=>({points,shade:.42})));
  }
 }
 let result=faces;
 for(const hole of holes)result=result.flatMap(f=>subtractPolygon(f.points,hole.planes).map(points=>({points,shade:f.shade})));
 let visible=[...result,...walls];
 for(const slot of b.slots||[]){
  const a=slot.angle||0,c=Math.cos(a),s=Math.sin(a),cx=b.x+slot.x,cy=b.y+slot.y;
  const planes=[{x:c,y:s,z:0,d:c*cx+s*cy+slot.w/2},{x:-c,y:-s,z:0,d:-c*cx-s*cy+slot.w/2},{x:-s,y:c,z:0,d:-s*cx+c*cy+slot.l/2},{x:s,y:-c,z:0,d:s*cx-c*cy+slot.l/2}];
  if(slot.h)planes.push({x:0,y:0,z:1,d:b.z+(slot.z||0)+slot.h/2},{x:0,y:0,z:-1,d:-b.z-(slot.z||0)+slot.h/2});
  visible=visible.flatMap(f=>subtractPolygon(f.points,planes).map(points=>({points,shade:f.shade})));
 }
 return visible;
}
function mountingFit(g){
 const issues=[],engagement=g.mounting.threadEngagement;
 if(engagement<3||engagement>g.motor.holeDepth-.3)issues.push('M3-motorbout heeft onvoldoende draad of bodemt in motor');
 if(g.base.thickness!==6||g.box.wall!==6||g.paper.thickness!==6)issues.push('Bouwbestanden vereisen 6 mm dek, 6 mm wanden en 6 mm plateau');
 for(const key of ['A','B','C']){
  const d=g[key],overlap=Math.min(d.hubTop,g.motor.shaftMin)-d.hubBottom;
  if(overlap<5-1e-6)issues.push('Naaf '+key+' zit niet volledig op de minimale motoras');
  if(d.hubBottom-g.base.thickness<2.5)issues.push('Naaf '+key+' te dicht bij bovenplaat');
 }
 if(g.paper.z+g.paper.thickness/2<g.motor.shaftMax+1-1e-6)issues.push('Motoras C raakt papier');
 if(g.B.rodZ-g.A.rodZ<g.rodHeight+g.clearance)issues.push('Armlagen hebben onvoldoende hoogte');
 for(const key of ['A','B']){
  const d=g[key],under=d.crankZ-g.crankHeight/2-1.6,length=key==='A'?50:60,nutTop=d.rodZ+g.rodHeight/2+1.6+8;
  if(under+length-nutTop<2.5)issues.push('M8-bout '+key+' heeft te weinig uitstekende draad voorbij borgmoer');
 }
 return {state:issues.length?'FAIL':'PASS',issues,threadEngagement:engagement,minimumShaft:23,maximumShaft:25};
}
window.MotioGeometry={DEFAULT_CONFIG,normalize,build,bodies,bounds,surfaces,clipPolygon,mountingFit};
})();

// ---------- Simulator/js/kinematics.js ----------
(function () {
'use strict';
const {distance,cross,subtract,TAU}=window.MotioMath;
const clamp=x=>Math.max(-1,Math.min(1,x));
function solve(config,q) {
 const g=window.MotioGeometry.build(config);
 const a={x:g.A.pivot.x+config.radiusA*Math.cos(q.A),y:g.A.pivot.y+config.radiusA*Math.sin(q.A)};
 const b={x:g.B.pivot.x+config.radiusB*Math.cos(q.B),y:g.B.pivot.y+config.radiusB*Math.sin(q.B)};
 const d=distance(a,b),la=config.lengthA,lb=config.lengthB;
 if(!Number.isFinite(d)||d<=1e-9||d>=la+lb||d<=Math.abs(la-lb))return {valid:false,a,b,reason:'Keten kan niet sluiten / parallelle dode stand',branch:g.branch};
 const t=(la*la-lb*lb+d*d)/(2*d),h2=la*la-t*t;
 if(h2<=1e-10)return {valid:false,a,b,reason:'Samenvallende assembly branches',branch:g.branch};
 const h=Math.sqrt(h2)*g.branch,dx=(b.x-a.x)/d,dy=(b.y-a.y)/d;
 const pen={x:a.x+t*dx-h*dy,y:a.y+t*dy+h*dx};
 const ua={x:(pen.x-a.x)/la,y:(pen.y-a.y)/la},ub={x:(pen.x-b.x)/lb,y:(pen.y-b.y)/lb};
 const determinant=cross(ua,ub),dotA=ua.x*(-config.radiusA*Math.sin(q.A))+ua.y*config.radiusA*Math.cos(q.A),dotB=ub.x*(-config.radiusB*Math.sin(q.B))+ub.y*config.radiusB*Math.cos(q.B);
 const J={ax:ub.y*dotA/determinant,ay:-ub.x*dotA/determinant,bx:-ua.y*dotB/determinant,by:ua.x*dotB/determinant};
 return {valid:true,a,b,pen,ua,ub,J,q:{...q},branch:g.branch,workingBranch:{A:Math.sign(dotA),B:Math.sign(dotB)},sin:Math.abs(determinant),gamma:Math.acos(clamp(ua.x*ub.x+ua.y*ub.y))*180/Math.PI,
  armAngleA:Math.atan2(ua.y,ua.x),armAngleB:Math.atan2(ub.y,ub.x),serialA:Math.abs(dotA/config.radiusA),serialB:Math.abs(dotB/config.radiusB),closureMargin:Math.min(la+lb-d,d-Math.abs(la-lb))};
}
function inverse(config,pen,previous=null,lockWorking=false) {
 const g=window.MotioGeometry.build(config),angles={};
 for(const key of ['A','B']) {
  const o=g[key].pivot,r=config['radius'+key],l=config['length'+key],d=distance(o,pen);
  if(!Number.isFinite(d)||d<1e-9||d>r+l+1e-8||d<Math.abs(r-l)-1e-8)return {valid:false,solutions:[],reason:'P buiten annulus '+key};
  const alpha=Math.acos(clamp((r*r+d*d-l*l)/(2*r*d))),phi=Math.atan2(pen.y-o.y,pen.x-o.x);
  angles[key]=[phi-alpha,phi+alpha];
 }
 const solutions=[];
 for(const A of angles.A)for(const B of angles.B) {
  const q={A,B,C:previous?.q?.C||0};
  for(const key of ['A','B'])if(previous?.q)q[key]+=TAU*Math.round((previous.q[key]-q[key])/TAU);
  const pose=solve(config,q);
  if(!pose.valid||distance(pose.pen,pen)>1e-5)continue;
  if(lockWorking&&previous?.workingBranch&&['A','B'].some(k=>previous.workingBranch[k]!==pose.workingBranch[k]))continue;
  if(previous&&pose.branch!==previous.branch)continue;
  solutions.push(pose);
 }
 solutions.sort((a,b)=>previous?.q?(a.q.A-previous.q.A)**2+(a.q.B-previous.q.B)**2-((b.q.A-previous.q.A)**2+(b.q.B-previous.q.B)**2):0);
 return {valid:!!solutions.length,solutions,pose:solutions[0],q:solutions[0]?.q,reason:solutions.length?'':'P vereist andere assembly/working branch'};
}
function branchChange(previous,next) {
 if(!previous?.valid||!next?.valid)return {assembly:false,working:false};
 return {assembly:previous.branch!==next.branch||Math.sign(cross(subtract(previous.b,previous.a),subtract(previous.pen,previous.a)))!==Math.sign(cross(subtract(next.b,next.a),subtract(next.pen,next.a))),working:['A','B'].some(k=>previous.workingBranch[k]*next.workingBranch[k]<0)};
}
window.MotioKinematics={solve,inverse,branchChange};
})();

// ---------- Simulator/js/paperTransform.js ----------
(function () {
'use strict';
// Paper coordinates have their origin at the spindle. +Y down, positive rotation clockwise.
function machineToPaper(p,theta,g){const x=p.x-g.paper.x,y=p.y-g.paper.y,c=Math.cos(theta),s=Math.sin(theta);return {x:c*x+s*y,y:-s*x+c*y};}
function paperToMachine(p,theta,g){const c=Math.cos(theta),s=Math.sin(theta);return {x:g.paper.x+c*p.x-s*p.y,y:g.paper.y+s*p.x+c*p.y};}
function inside(p,g,margin=0){return Number.isFinite(p?.x)&&Number.isFinite(p?.y)&&Math.hypot(p.x,p.y)<=g.paper.radius-margin+1e-9;}
window.MotioPaper={machineToPaper,paperToMachine,inside};
})();

// ---------- Simulator/js/singularityAnalysis.js ----------
(function () {
'use strict';
function analyze(p,g) {
 if(!p.valid)return {state:'CRITICAL',condition:Infinity,quality:0,distanceDeg:0,gain:Infinity,minGain:0};
 const j=p.J,a=j.ax*j.ax+j.ay*j.ay,d=j.bx*j.bx+j.by*j.by,b=j.ax*j.bx+j.ay*j.by;
 const maxEigen=(a+d+Math.hypot(a-d,2*b))/2,det=j.ax*j.by-j.ay*j.bx;
 const max=Math.sqrt(Math.max(0,maxEigen)),min=max>1e-12?Math.abs(det)/max:0,condition=min<1e-9?Infinity:max/min;
 const quality=Math.min(p.sin,p.serialA,p.serialB),distanceDeg=Math.asin(Math.min(1,quality))*180/Math.PI;
 const state=condition>=g.conditionCritical||quality<=g.transmissionCritical?'CRITICAL':condition>=g.conditionCaution||quality<=g.transmissionCaution?'CAUTION':'SAFE';
 return {state,condition,quality,distanceDeg,gain:max,minGain:min,parallel:p.sin,serialA:p.serialA,serialB:p.serialB};
}
window.MotioSingularity={analyze};
})();

// ---------- Simulator/js/collisionDetection.js ----------
(function () {
'use strict';
const {segmentsDistance}=window.MotioMath;
function polygon(b){return [{x:b.x-b.w/2,y:b.y-b.l/2},{x:b.x+b.w/2,y:b.y-b.l/2},{x:b.x+b.w/2,y:b.y+b.l/2},{x:b.x-b.w/2,y:b.y+b.l/2}];}
const inside=(p,b)=>Math.abs(p.x-b.x)<=b.w/2&&Math.abs(p.y-b.y)<=b.l/2;
function capsule(b){return b.shape==='beam'?{a:b.a,b:b.b,r:b.w/2}:{a:b,b:b,r:b.r};}
function planar(a,b) {
 if(a.shape==='box'&&b.shape==='box')return Math.hypot(Math.max(0,Math.abs(a.x-b.x)-(a.w+b.w)/2),Math.max(0,Math.abs(a.y-b.y)-(a.l+b.l)/2))||Math.max(Math.abs(a.x-b.x)-(a.w+b.w)/2,Math.abs(a.y-b.y)-(a.l+b.l)/2);
 if(a.shape==='box'||b.shape==='box') {
  const box=a.shape==='box'?a:b,c=capsule(a.shape==='box'?b:a),poly=polygon(box);
  if(inside(c.a,box)||inside(c.b,box))return -c.r;
  return Math.min(...poly.map((p,i)=>segmentsDistance(c.a,c.b,p,poly[(i+1)%4])))-c.r;
 }
 const x=capsule(a),y=capsule(b);return segmentsDistance(x.a,x.b,y.a,y.b)-x.r-y.r;
}
function gap(a,b){const xy=planar(a,b),z=Math.abs(a.z-b.z)-(a.h+b.h)/2;return xy>0&&z>0?Math.hypot(xy,z):Math.max(xy,z);}
const staticCache=new WeakMap(),staticChecks=new WeakMap();
function analyze(g,pose,motionBounds=null) {
 const minima={arm:Infinity,frame:Infinity,holder:Infinity,platform:Infinity,drive:Infinity,support:Infinity},violations=[];let minimum=Infinity,closest=null;
 // A body displacement bound subtracts the largest possible gap change over a
 // continuous radial-route interval. Static geometry has zero displacement.
 const movement=b=>!motionBounds?0:b.group==='pen'?motionBounds.pen:b.group==='moving'||b.group==='fastener'?motionBounds[chain(b)]||0:0;
 const check=(a,b,category)=>{
  const z=Math.abs(a.z-b.z)-(a.h+b.h)/2;
  // XY motion cannot reduce a fixed Z gap. Skip only when this pair cannot
  // improve either reported minimum or cross the clearance threshold.
  if(z>=g.clearance&&z>=minimum&&z>=minima[category])return;
  // The route moves only in XY; an XY displacement cannot reduce a fixed Z gap.
  const xy=planar(a,b)-movement(a)-movement(b);
  const d=xy>0&&z>0?Math.hypot(xy,z):Math.max(xy,z);
  minima[category]=Math.min(minima[category],d);if(d<minimum){minimum=d;closest=[a.id,b.id];}if(d<g.clearance)violations.push({a:a.id,b:b.id,gap:d,category,state:d<0?'COLLISION':'CLEARANCE'});
 };
 if(!pose.valid)return {minimum:null,minima,violations:[],state:'NOT CALCULATED'};
 let fixed=staticCache.get(g);if(!fixed){fixed=window.MotioGeometry.bodies(g,null,false);staticCache.set(g,fixed);}
 const full=window.MotioGeometry.bodies(g,pose,false).map(b=>b.axis==='x'?{...b,shape:'box',w:b.h,l:2*b.r,h:2*b.r}:b),moving=full.filter(b=>b.group==='moving'||b.group==='fastener'),pen=full.filter(b=>b.group==='pen'&&b.id!=='pen');
 const chain=b=>b.assemblyGroup?.startsWith('unit')?b.assemblyGroup.slice(-1):b.id.match(/(?:elbow\w*|crank\w*|rod|end[EP]|armShoulder[EP])([AB])/)?.[1]||b.id.slice(-1);
 const obstacles=fixed.filter(b=>['frame','support','drive','platter'].includes(b.group));
 for(const a of moving)for(const b of obstacles){
  if(a.assemblyGroup&&a.assemblyGroup===b.assemblyGroup)continue; // Preassembled bolted crank / platter and its own hub.
  // A metal hub and its own crank plate/screws are an intentional bolted joint.
  if(b.bom==='HUB'&&b.id.endsWith(chain(a))&&/^(crank|hub)/.test(a.id))continue;
  check(a,b,b.group==='frame'?'frame':b.group==='platter'?'platform':b.group==='drive'?'drive':'support');
 }
 const chains=moving.map(chain); // SAMENVATTING: keten één keer per onderdeel bepalen
 for(let i=0;i<moving.length;i++)for(let j=i+1;j<moving.length;j++){
  const a=moving[i],b=moving[j];
  // Own elbow/crank/arm interfaces are deliberate joints. Cross-chain pairs are checked.
  if(chains[i]===chains[j])continue;
  check(a,b,'arm');
 }
 for(const a of pen) {
  for(const b of obstacles)check(a,b,'holder');
  for(const b of moving.filter(v=>v.id.startsWith('crank')||v.id.startsWith('elbow')||(['clampKnob','clampScrew','holder'].includes(a.id)&&v.id.startsWith('rod'))))check(a,b,'holder');
 }
 // Static platter-to-tower and under-deck drive-to-frame/support installation checks.
 let installation=staticChecks.get(g);
 if(!installation){
  installation=[];const platter=fixed.find(b=>b.id==='platter');
  for(const b of fixed.filter(b=>/^housing[AB]|^foot[AB]/.test(b.id)))installation.push({a:platter,b,category:'platform',d:gap(platter,b)});
  for(const a of fixed.filter(b=>b.group==='drive'))for(const b of fixed.filter(b=>b.group==='frame'||b.group==='support')) {
   if(a.bom==='HUB'&&((b.id==='stiffener'+a.id.slice(-1))||(a.id.startsWith('hubPilot')&&b.id==='BASE')))continue; // local running clearances verified by mountingFit, not the 3 mm linkage rule
   if(a.id.startsWith('motor')&&b.bom==='BASE')continue; // specified flange/deck contact
   installation.push({a,b,category:'drive',d:gap(a,b)});
  }
  const drives=fixed.filter(b=>b.group==='drive');
  for(let i=0;i<drives.length;i++)for(let j=i+1;j<drives.length;j++) {
   const a=drives[i],b=drives[j];if(a.instance===b.instance)continue;
   installation.push({a,b,category:'drive',d:gap(a,b)});
  }
  staticChecks.set(g,installation);
 }
 for(const {a,b,category,d} of installation){minima[category]=Math.min(minima[category],d);if(d<minimum){minimum=d;closest=[a.id,b.id];}if(d<g.clearance)violations.push({a:a.id,b:b.id,gap:d,category,state:d<0?'COLLISION':'CLEARANCE'});}
 return {minimum,minima,closest,violations,state:violations.some(v=>v.gap<0)?'COLLISION':violations.length?'CAUTION':'CLEAR',model:'Conservatieve 2.5D-enveloppen, inclusief krukboutkoppen en elleboogborgingen. Alleen eigen scharnieren, kruk-naafverbinding en motorflenscontact uitgezonderd. Asdoorvoeren en montagepaden apart gecontroleerd.'};
}
window.MotioCollision={analyze,gap};
})();

// ---------- Simulator/js/structuralEstimate.js ----------
(function () {
'use strict';
function analyze(g,p) {
 if(!p.valid)return {state:'NOT CALCULATED'};
 const armForce=g.dragForce/Math.max(p.sin,1e-12),arms={};
 for(const key of ['A','B']) {
  const L=g['length'+key],mass=g.tubeArea*L*1e-9*g.density;
  // Cantilever surrogate: ALL pen normal force on each arm + uniform own weight.
  const vertical=g.verticalForce*L**3/(3*g.materialE*g.tubeI)+mass*9.80665*L**3/(8*g.materialE*g.tubeI);
  const axial=armForce*L/(g.materialE*g.tubeArea);
  arms[key]={vertical,axial,mass,force:armForce,buckling:Math.PI**2*g.materialE*Math.min(g.tubeI,g.tubeIxy)/L**2};
 }
 // Worst signed rod extensions, propagated through the two unit-length constraints.
 const det=p.ua.x*p.ub.y-p.ua.y*p.ub.x;let errorXY=0;
 for(const sa of [-1,1])for(const sb of [-1,1])errorXY=Math.max(errorXY,Math.hypot((p.ub.y*arms.A.axial*sa-p.ua.y*arms.B.axial*sb)/det,(-p.ub.x*arms.A.axial*sa+p.ua.x*arms.B.axial*sb)/det));
 return {state:'ESTIMATE',material:g.material,printValidated:false,arms,errorXY,verticalEnvelope:Math.max(arms.A.vertical,arms.B.vertical),totalPositionError:null,
  assumptions:'Isotrope PLA-schatting voor een volledig gevulde kokerwand; geen bewijs voor een specifieke print. Laaghechting, kruip, verbindingen, lagerpassingen en asbuiging niet bewezen. Kokerbuiging in Z en axiale rek in XY zijn alleen rekenindicaties.'};
}
window.MotioStructure={analyze};
})();

// ---------- Simulator/js/motorAnalysis.js ----------
(function () {
'use strict';
const {solve}=window.MotioKinematics;
const axes=['A','B'];
// Approximate readings from the supplied SY42STH38-1684A graph, not measured data.
// Graph: PPS, 24 VDC, constant current 1.68 A, HALF STEP (400 pulses/revolution).
const DATASHEET_CURVE=Object.freeze({source:'SY42STH38-1684A.pdf · pull-out curve (afgelezen, circa)',supplyVoltage:24,current:1.68,stepsPerFullStep:2,approximate:true,
 points:Object.freeze([[30,.26],[75,.29],[105,.30],[135,.28],[180,.24],[270,.24],[360,.23],[450,.22],[600,.20],[750,.19]].map(Object.freeze))});
function available(g,key,rpm) {
 const custom=g.motorCurves?.[key],curve=custom||DATASHEET_CURVE;
 const qualified=!!g.motorCurveConditionsConfirmed&&(custom?!!custom.conditionsConfirmed:
  g.motorSupplyVoltage===curve.supplyVoltage&&g.motorDriveCurrent===curve.current&&g.motorStepsPerFullStep===curve.stepsPerFullStep);
 const x=Math.abs(rpm),pts=curve.points;
 if(x<pts[0][0]||x>pts.at(-1)[0])return {torque:null,state:'Niet aangetoond · buiten curvebereik',source:curve.source,qualified:false};
 for(let i=1;i<pts.length;i++)if(x<=pts[i][0])return {torque:pts[i-1][1]+(pts[i][1]-pts[i-1][1])*(x-pts[i-1][0])/(pts[i][0]-pts[i-1][0]),state:qualified?'Curvecondities bevestigd':'Niet aangetoond · drivercondities bevestigen',source:curve.source,qualified,approximate:curve.approximate!==false};
 return {torque:null,state:'Niet aangetoond',qualified:false};
}
function massMatrix(g,p) {
 const j=p.J,vp=[[j.ax/1000,j.bx/1000],[j.ay/1000,j.by/1000]],M=[[0,0],[0,0]];
 for(let i=0;i<2;i++)for(let k=0;k<2;k++)M[i][k]=g.penMass*(vp[0][i]*vp[0][k]+vp[1][i]*vp[1][k]);
 for(let a=0;a<2;a++) {
  const key=axes[a],r=g['radius'+key]/1000,L=g['length'+key]/1000,q=p.q[key],u=key==='A'?p.ua:p.ub;
  const rodMass=g.tubeArea*L*1e-6*g.density,crankMass=g.crankWidth*g.crankHeight*r*1e-6*g.crankDensity;
  const vE=[[a===0?-r*Math.sin(q):0,a===1?-r*Math.sin(q):0],[a===0?r*Math.cos(q):0,a===1?r*Math.cos(q):0]];
  const w=[0,1].map(i=>(u.x*(vp[1][i]-vE[1][i])-u.y*(vp[0][i]-vE[0][i]))/L);
  for(let i=0;i<2;i++)for(let k=0;k<2;k++)M[i][k]+=rodMass*((vp[0][i]+vE[0][i])*(vp[0][k]+vE[0][k])+(vp[1][i]+vE[1][i])*(vp[1][k]+vE[1][k]))/4+rodMass*L*L/12*w[i]*w[k];
  M[a][a]+=crankMass*r*r/3+g.couplingInertia;
 }
 return M;
}
function analyze(g,p,velocity={A:0,B:0,C:0},acceleration={A:0,B:0,C:0}) {
 if(!p.valid)return {state:'NOT CALCULATED'};
 const M=massMatrix(g,p),h=1e-5,dM=[];
 for(const key of axes) {
  const plus=solve(g,{...p.q,[key]:p.q[key]+h}),minus=solve(g,{...p.q,[key]:p.q[key]-h});
  if(!plus.valid||!minus.valid)return {state:'NOT CALCULATED',reason:'Mass-matrix derivative crosses closure boundary'};
  const a=massMatrix(g,plus),b=massMatrix(g,minus);dM.push(a.map((row,i)=>row.map((v,j)=>(v-b[i][j])/(2*h))));
 }
 const result={state:'ESTIMATE',massMatrix:M};
 for(let i=0;i<2;i++) {
  const key=axes[i];let inertia=0,coriolis=0;
  for(let j=0;j<2;j++) {
   inertia+=M[i][j]*acceleration[axes[j]];
   for(let k=0;k<2;k++)coriolis+=.5*(dM[k][i][j]+dM[j][i][k]-dM[i][j][k])*velocity[axes[j]]*velocity[axes[k]];
  }
  const staticLoad=g.dragForce*Math.hypot(p.J[i?'bx':'ax'],p.J[i?'by':'ay'])/1000;
  result[key]=axis(g,key,velocity[key],acceleration[key],staticLoad,Math.abs(inertia+coriolis),g.frictionAB);
 }
 const radius=Math.hypot(p.pen.x-g.paper.x,p.pen.y-g.paper.y)/1000,I=g.paper.mass*(g.paper.radius/1000)**2/2+g.couplingInertia;
 result.C=axis(g,'C',velocity.C,acceleration.C,g.dragForce*radius,I*Math.abs(acceleration.C),g.frictionC);
 result.platterInertia=I;result.spindleAxial=g.paper.mass*9.80665+g.verticalForce;
 result.spindleMoment=g.verticalForce*radius;result.bearingLoads=shaftLoads(g,p);return result;
}
function axis(g,key,w,alpha,staticLoad,dynamic,friction) {
 const ratio=g[key].ratio,rpm=g[key].motorSign*w*60/(2*Math.PI)*ratio,required=(staticLoad+dynamic+friction)/(ratio*g.efficiency)+g.rotorInertia*Math.abs(alpha)*ratio;
 const avail=available(g,key,rpm),torque=avail.torque;
 const fullSteps=360/g.motorStepAngle,pulsesPerRevolution=fullSteps*g.motorStepsPerFullStep;
 return {rpm,ratio,staticLoad,dynamic,friction,required,available:torque,qualified:avail.qualified,curveState:avail.state,curveSource:avail.source,utilisation:torque===null?null:torque>0?required/torque*100:Infinity,safetyFactor:torque===null?null:required>0?torque/required:Infinity,
  fullStepsPerOutputRevolution:fullSteps*ratio,pulsesPerOutputRevolution:pulsesPerRevolution*ratio,pulseRate:Math.abs(rpm)*pulsesPerRevolution/60,outputTorque:staticLoad+dynamic+friction,state:'ESTIMATE'};
}
// Preliminary flange moment envelope, NOT a manufacturer's combined-load rating.
// The quoted 28 N at 20 mm provides a 0.56 Nm comparison moment. Apply forces
// at their real heights; add the transverse moment from eccentric axial load.
function shaftLoads(g,p){
 if(!p.valid)return {state:'NOT CALCULATED',axes:{}};
 const axes={},gravity=9.80665,reference=g.motorRadialReference/1000;
 const make=(key,axial,radial,moment,mass)=>{
  const equivalentRadial=moment/reference,axialDesign=axial*g.loadReserve,radialDesign=equivalentRadial*g.loadReserve;
  axes[key]={mass,axial,radial,moment,equivalentRadial,axialDesign,radialDesign,margin:Math.min(g.motorAxialLimit/axialDesign,g.motorRadialLimit/radialDesign),withinEstimate:axialDesign<=g.motorAxialLimit&&radialDesign<=g.motorRadialLimit};
 };
 for(const key of ['A','B']){
  const L=g['length'+key],r=g['radius'+key]/1000,d=g[key];
  const tube=g.tubeArea*L*1e-9*g.density,eyes=Math.PI*((15**2-11**2)+(g.pen.jointRadius**2-16**2))*g.rodHeight*1e-9*g.density;
  const post=Math.PI*((7**2-4.2**2)*(d.rodZ-3.5-d.crankZ-g.crankHeight/2)+(6**2-4.2**2)*4.5)*1e-9*g.density;
  const hardware=.012+.018+.020+Math.PI*4**2*(key==='A'?50:60)*1e-9*7850+g.armHardwareMass; // two bearings, nuts/bus, extra mass allowance
  const crank=(g.crankWidth*g.crankHeight*g['radius'+key]+Math.PI*17**2*g.crankHeight+(key==='B'?Math.PI*14**2*4:0))*1e-9*g.crankDensity;
  const mass=tube+eyes+post+hardware+g.penMass+crank;
  const axial=g.verticalForce+gravity*mass;
  const radial=(g.dragForce+mass*g.maxPenAcceleration/1000)/Math.max(p.sin,.001);
  const moment=radial*Math.max(reference,d.rodZ/1000)+(g.verticalForce+gravity*(mass-crank))*r+gravity*crank*r/2;
  make(key,axial,radial,moment,mass);
 }
 const radius=Math.hypot(p.pen.x-g.paper.x,p.pen.y-g.paper.y)/1000;
 const axial=g.paper.mass*gravity+g.verticalForce,radial=g.dragForce;
 make('C',axial,radial,radial*Math.max(reference,(g.paper.z+g.paper.thickness/2)/1000)+g.verticalForce*radius+g.paper.mass*gravity*.002,g.paper.mass);
 return {state:Object.values(axes).every(a=>a.withinEstimate)?'WITHIN ESTIMATE':'LIMIT EXCEEDED',axes,reserve:g.loadReserve,assumptions:'Som van buigmomenten / 20 mm, 2 mm plateau-excentriciteit, volledige penlast per arm, beide lager-/postmassa’s, massatoeslag en maximale penversnelling. Geen fabrikantsbewijs voor gecombineerde lasten, levensduur of schokbelasting. Massa, penkracht en slingering fysiek meten.'};
}
window.MotioMotor={analyze,available,massMatrix,DATASHEET_CURVE,shaftLoads};
})();

// ---------- Simulator/js/mechanics.js ----------
(function () {
'use strict';
const {DEFAULT_CONFIG,build}=window.MotioGeometry;
const {solve,inverse}=window.MotioKinematics;
function inspect(config,q) {
 const g=build(config),pose=solve(config,q),issues=[];
 if(!pose.valid)return {...pose,safe:false,issues:[pose.reason],clearance:null};
 const singularity=window.MotioSingularity.analyze(pose,g),collision=window.MotioCollision.analyze(g,pose);
 if(pose.sin<g.parallelStop)issues.push('Parallelle singulariteit: onder geconfigureerde transmissiegrens');
 if(singularity.state==='CRITICAL')issues.push('Singulariteit: onveilige kruk-/armstand');
 if(collision.violations.length)issues.push(...collision.violations.slice(0,3).map(v=>v.a+' / '+v.b+': '+v.gap.toFixed(2)+' mm'));
 const mounting=window.MotioGeometry.mountingFit(g),shaftLoads=window.MotioMotor.shaftLoads(g,pose);
 issues.push(...mounting.issues);
 for(const [key,a] of Object.entries(shaftLoads.axes))if(!a.withinEstimate)issues.push('Geschatte motoraslast '+key+' boven 10 N / 28 N op 20 mm');
 return {...pose,singularity,collision,mounting,shaftLoads,safe:!issues.length,issues,clearance:collision.minimum,force:g.dragForce/pose.sin};
}
window.MotioMechanics={DEFAULT_CONFIG,solve,inverse,inspect,audit:(config,resolution=36)=>window.MotioValidation.audit(config,resolution)};
})();

// ---------- Simulator/js/validation.js ----------
(function () {
'use strict';
const {TAU,distance}=window.MotioMath;
const {build}=window.MotioGeometry;
const {inverse}=window.MotioKinematics;
function workspace(config) {
 const g=build(config),step=g.workspaceStep,cells=[];let reachable=0,comfortable=0;
 for(let x=g.paper.x-g.paper.radius+step/2;x<g.paper.x+g.paper.radius;x+=step)for(let y=g.paper.y-g.paper.radius+step/2;y<g.paper.y+g.paper.radius;y+=step) {
  if(Math.hypot(x-g.paper.x,y-g.paper.y)>g.paper.radius)continue;
  let state='UNREACHABLE',condition=null,clearance=null,best=-1;
  const ik=inverse(config,{x,y});
  if(ik.valid){reachable++;state='CRITICAL';
   for(const p of ik.solutions){const s=window.MotioSingularity.analyze(p,g),c=window.MotioCollision.analyze(g,p),rank=c.minimum<0||s.state==='CRITICAL'?0:c.minimum<g.clearance||s.state==='CAUTION'?1:2;
    if(rank>best){best=rank;state=['CRITICAL','CAUTION','SAFE'][rank];condition=s.condition;clearance=c.minimum;}
   }
   if(state==='SAFE')comfortable++;
  }
  cells.push({x,y,state,condition,clearance});
 }
 return {step,cells,reachable,comfortable,scope:'Discrete cell centres; any working branch within fixed assembly branch. No continuous-path proof.'};
}
// Reachability is radial when paper rotation is independent: a continuous safe
// machine-space route from radius 0 to R, plus unrestricted C rotation, covers
// every point of the paper disk. The small intervals below are proved with
// analytic distance bounds and conservative motion envelopes, not point samples.
function drawingArea(config) {
 const g=build(config),angle=g.reachAngle*Math.PI/180,u={x:Math.cos(angle),y:Math.sin(angle)},R=g.paper.safeRadius;
 const result={count:0,missing:0,singular:0,unsafe:0,step:.5,angles:'360° continu',reachState:'NIET BEWEZEN',singularState:'NIET BEWEZEN',collisionState:'NIET BEWEZEN',minClearanceBound:Infinity,minSinBound:1,minSerialBound:1,maxConditionBound:0,routeAngle:g.reachAngle,routeRadius:R,
  scope:'Continue radiale penroute + onafhankelijke papierrotatie; analytische annulusgrenzen en bewegingsenveloppen over elk interval. Geen bewijs voor alle willekeurige motorstanden.'};
 const point=t=>({x:g.paper.x+t*u.x,y:g.paper.y+t*u.y});
 const home=window.MotioKinematics.solve(config,{A:g.phaseA*Math.PI/180,B:g.phaseB*Math.PI/180,C:g.phaseC*Math.PI/180});
 const centre=inverse(config,point(0),home.valid?home:null,true);
 if(!centre.valid){result.missing=1;result.reachState='FAIL';result.reason='Het papiercentrum is niet bereikbaar op de gekozen bewegingsconfiguratie; papierrotatie verplaatst dit punt niet.';return result;}
 let previous=centre.pose;
 const fail=reason=>{result.reason=reason;return result;};
 // Exact distance range from a pivot to a radial line segment.
 function legBound(key,lo,hi) {
  const o=g[key].pivot,x=g.paper.x-o.x,y=g.paper.y-o.y,dot=x*u.x+y*u.y,at=Math.max(lo,Math.min(hi,-dot));
  const d2=t=>(x+t*u.x)**2+(y+t*u.y)**2,low=d2(at),high=Math.max(d2(lo),d2(hi)),r=g['radius'+key],l=g['length'+key];
  if(low<=(r-l)**2||high>=(r+l)**2)return null;
  const cos=d=>(d-r*r-l*l)/(2*r*l),extreme=Math.max(Math.abs(cos(low)),Math.abs(cos(high)));
  return Math.sqrt(Math.max(0,1-extreme*extreme));
 }
 const intervals=Math.ceil(R/result.step);
 for(let i=0;i<intervals;i++) {
  const lo=R*i/intervals,hi=R*(i+1)/intervals,mid=(lo+hi)/2,delta=(hi-lo)/2;result.count++;
  const serialA=legBound('A',lo,hi),serialB=legBound('B',lo,hi);
  if(serialA===null||serialB===null){result.missing++;return fail('Deze radiale route verlaat een armannulus. Een andere route of aangepaste kruklengte is nodig.');}
  if(Math.min(serialA,serialB)<=g.transmissionCritical){result.singular++;return fail('Seriële singulariteitsmarge van de radiale route is te klein.');}
  const ik=inverse(config,point(mid),previous,true);
  if(!ik.valid){result.missing++;return fail('De radiale route kan niet op dezelfde assembly- en working branch worden gevolgd.');}
  const p=ik.pose;previous=p;
  // From the rod constraint: |dq/ds| <= 1 / (crankRadius * serial).
  // Thus each elbow moves at most delta/serial from the interval midpoint.
  const elbowA=delta/serialA,elbowB=delta/serialB,d=distance(p.a,p.b),la=g.lengthA,lb=g.lengthB;
  const dLo=Math.max(0,d-elbowA-elbowB),dHi=d+elbowA+elbowB;
  if(dLo<=Math.abs(la-lb)||dHi>=la+lb){result.singular++;return fail('Parallelle sluiting niet over het volledige interval bewezen.');}
  const sinAt=v=>Math.sqrt(Math.max(0,1-((la*la+lb*lb-v*v)/(2*la*lb))**2)),sin=Math.min(sinAt(dLo),sinAt(dHi));
  const cos=Math.sqrt(Math.max(0,1-sin*sin)),condition=Math.sqrt((1+cos)/(1-cos))*Math.max(g.radiusA,g.radiusB)/Math.min(g.radiusA*serialA,g.radiusB*serialB);
  result.minSerialBound=Math.min(result.minSerialBound,serialA,serialB);result.minSinBound=Math.min(result.minSinBound,sin);result.maxConditionBound=Math.max(result.maxConditionBound,condition);
  if(sin<=g.parallelStop||sin<=g.transmissionCritical||condition>=g.conditionCritical){result.singular++;return fail('Singulariteitsgrens niet over het volledige route-interval bewezen.');}
  // Rod end trimming also changes with arm direction: |du/ds| <=
  // (1 + 1/serial)/L. Include both configured endpoint trims conservatively.
  const trim=Math.max(12,g.pen.jointRadius-2),motion={A:elbowA+trim/la*(delta+elbowA),B:elbowB+trim/lb*(delta+elbowB),pen:delta};
  const collision=window.MotioCollision.analyze(g,p,motion);
  result.minClearanceBound=Math.min(result.minClearanceBound,collision.minimum);
  if(collision.minimum<g.clearance){result.unsafe++;const actual=window.MotioCollision.analyze(g,p);if(actual.minimum<0)result.collisionState='FAIL';return fail('Geen voldoende vrijloop bewezen: '+collision.closest.join(' / ')+'.');}
 }
 result.start=centre.q;result.end=inverse(config,point(R),previous,true).q;
 result.reachState=result.singularState=result.collisionState='PASS';result.proven=true;
 return result;
}
function audit(config,resolution=36) {
 const g=build(config);let failures=0,critical=0,minSin=1,minClearance=Infinity,minGamma=180,maxGamma=0,minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity,firstIssue='';
 for(let a=0;a<resolution;a++)for(let b=0;b<resolution;b++) {
  const p=window.MotioMechanics.inspect(config,{A:a*TAU/resolution,B:b*TAU/resolution,C:0});
  if(!p.safe){failures++;firstIssue ||= p.issues[0];}if(!p.valid)continue;
  if(p.singularity.state==='CRITICAL')critical++;
  minSin=Math.min(minSin,p.sin);minClearance=Math.min(minClearance,p.clearance);minGamma=Math.min(minGamma,p.gamma);maxGamma=Math.max(maxGamma,p.gamma);
  minX=Math.min(minX,p.pen.x);maxX=Math.max(maxX,p.pen.x);minY=Math.min(minY,p.pen.y);maxY=Math.max(maxY,p.pen.y);
 }
 const d=distance(g.A.pivot,g.B.pivot),r=config.radiusA+config.radiusB,l=config.lengthA,m=config.lengthB,dmin=Math.max(0,d-r),dmax=d+r,closureAll=dmin>Math.abs(l-m)&&dmax<l+m;
 const sinBound=closureAll?Math.min(...[dmin,dmax].map(v=>Math.sqrt(Math.max(0,1-((l*l+m*m-v*v)/(2*l*m))**2)))):0;
 return {samples:resolution**2,failures,critical,firstIssue,minSin,minClearance,minGamma,maxGamma,minX,maxX,minY,maxY,closureAll,sinBound};
}
// Independent phase samples are a sweep; the second stage is a continuous ramp/reversal profile.
class EngineeringTest {
 constructor(config){this.config=config;this.g=build(config);this.resolution=config.testResolution;this.index=0;this.trajectoryIndex=0;this.duration=20;this.dt=.01;this.total=this.resolution**2+Math.round(this.duration/this.dt);this.running=true;this.previous=null;this.q={A:config.phaseA*Math.PI/180,B:config.phaseB*Math.PI/180,C:config.phaseC*Math.PI/180};this.v={A:0,B:0,C:0};this.preview=null;this.report={scope:'Discrete phase sweep + 20 s ramp/reversal stress profile; no continuous global certification',samples:0,invalid:0,collisions:0,critical:0,cautions:0,workingChanges:0,assemblyChanges:0,minClearance:Infinity,minima:{arm:Infinity,frame:Infinity,holder:Infinity,platform:Infinity,drive:Infinity},maxRPM:0,maxSpeed:0,maxAcceleration:0,maxDeflection:0,maxElasticXY:0,maxTorque:{A:0,B:0,C:0},minSafety:{A:Infinity,B:Infinity,C:Infinity},curveMissing:false,missingCurve:{A:false,B:false,C:false},worst:[],complete:false};}
 cancel(){this.running=false;this.report.cancelled=true;}
 step(budget=25) {
  const end=performance.now()+budget;
  while(this.running&&performance.now()<end) {
   let q,v={A:0,B:0,C:0},alpha={A:0,B:0,C:0},continuous=false;
   if(this.index<this.resolution**2){const a=Math.floor(this.index/this.resolution),b=this.index%this.resolution;q={A:a*TAU/this.resolution,B:b*TAU/this.resolution,C:this.index*TAU/(this.resolution**2-1)};this.index++;}
   else {
    if(this.trajectoryIndex>=this.duration/this.dt){this.running=false;this.report.complete=true;break;}
    continuous=true;const t=this.trajectoryIndex*this.dt;q={...this.q};
    for(const key of ['A','B','C']) {
     const max=(key==='C'?this.g.maxPaperRPM:this.g.maxRPM)*TAU/60,acc=key==='C'?this.g.paperAcceleration:this.g.acceleration,target=(t<10?1:-1)*max*(key==='B'?-.83:1);
     v[key]=this.v[key]+Math.max(-acc*this.dt,Math.min(acc*this.dt,target-this.v[key]));alpha[key]=(v[key]-this.v[key])/this.dt;q[key]+=(v[key]+this.v[key])/2*this.dt;
    }
    this.q=q;this.v=v;this.trajectoryIndex++;
   }
   this.sample(q,v,alpha,continuous);
  }
  return this.report;
 }
 sample(q,v,alpha,continuous) {
  const g=this.g,r=this.report,p=window.MotioMechanics.inspect(this.config,q);r.samples++;this.preview={pose:p,q,geometry:g,config:this.config,trace:[]};
  if(!p.valid){r.invalid++;if(continuous)this.previous=null;return;}
  const s=p.singularity,c=p.collision;
  if(s.state==='CRITICAL')r.critical++;if(s.state==='CAUTION')r.cautions++;if(c.minimum<0)r.collisions++;
  if(c.minimum<r.minClearance){r.minClearance=c.minimum;r.closest=c.closest;}
  for(const k of Object.keys(r.minima))r.minima[k]=Math.min(r.minima[k],c.minima[k]);
  if(r.worst.length<12&&(s.state==='CRITICAL'||c.minimum<g.clearance))r.worst.push({q:{...q},machine:p.pen,condition:s.condition,clearance:c.minimum,pair:c.closest});
  const structure=window.MotioStructure.analyze(g,p);r.maxDeflection=Math.max(r.maxDeflection,structure.verticalEnvelope);r.maxElasticXY=Math.max(r.maxElasticXY,structure.errorXY);
  // The phase sweep detects forbidden poses; they cannot be requested drawing
  // loads. Analyse motor duty only where the simulator permits physical drawing.
  if(!continuous||!p.safe||!window.MotioPaper.inside(window.MotioPaper.machineToPaper(p.pen,q.C,g),g,g.paper.margin)){if(continuous)this.previous=null;return;}
  const pv={x:p.J.ax*v.A+p.J.bx*v.B,y:p.J.ay*v.A+p.J.by*v.B},speed=Math.hypot(pv.x,pv.y);
  r.maxSpeed=Math.max(r.maxSpeed,speed);
  if(this.previous){r.maxAcceleration=Math.max(r.maxAcceleration,distance(pv,this.previous.pv)/this.dt);const change=window.MotioKinematics.branchChange(this.previous.pose,p);r.workingChanges+=Number(change.working);r.assemblyChanges+=Number(change.assembly);}
  this.previous={pose:p,pv};
  const motor=window.MotioMotor.analyze(g,p,v,alpha);
  for(const key of ['A','B','C']) {
   r.maxRPM=Math.max(r.maxRPM,Math.abs(v[key]*g[key].ratio*60/TAU));
   if(motor[key]){r.maxTorque[key]=Math.max(r.maxTorque[key],motor[key].required);if(motor[key].safetyFactor===null||!motor[key].qualified){r.curveMissing=true;r.missingCurve[key]=true;}else r.minSafety[key]=Math.min(r.minSafety[key],motor[key].safetyFactor);}else {r.curveMissing=true;r.missingCurve[key]=true;}
  }
 }
 get progress(){return (this.index+this.trajectoryIndex)/this.total;}
}
function rows(sim,test) {
 const g=sim.geometry,a=sim.audit,area=sim.drawingArea,r=test?.report,complete=r?.complete;
 const result=[],add=(name,state,value,evidence)=>result.push({name,state,value,evidence});
 add('Volledige veilige tekencirkel bereikbaar',area.reachState,area.proven?'Ø'+(2*g.paper.safeRadius)+' mm via pen + papierrotatie':area.reason||'Bereik nog niet bewezen',area.scope);
 add('Mechanische botsingen',area.collisionState,area.proven?'Geen op de bewezen tekenroute':area.reason||'Tekenroute nog niet vrijgegeven','Continue envelopcontrole van de radiale route, inclusief lage krukken, naafbouten en plateau. Andere onveilige motorstanden worden tijdens de simulatie geblokkeerd.');
 add('Problematische singulariteiten',area.singularState,area.proven?'Geen op de bewezen tekenroute':area.reason||'Route nog niet bewezen','Zowel seriële als parallelle marges zijn over volledige route-intervallen begrensd; alle willekeurige krukstanden zijn niet vrijgegeven.');
 const overload=complete&&Object.values(r.minSafety).some(v=>Number.isFinite(v)&&v<1),motorState=overload?'FAIL':'NIET BEWEZEN';
 add('Motoren kunnen de beweging aan',motorState,overload?'Gevraagd koppel te hoog':'Driver en belastingen bevestigen','SY42STH38-1684A: afgelezen koppelcurve geldt voor 24 V, 1,68 A, halfstep en 30–750 RPM. Directe aandrijving gebruikt standaard 1/32 microstepping en blijft onder 30 RPM; de halfstepcurve bewijst dit niet. Houdkoppel 0,36 Nm bewijst geen dynamische capaciteit; belasting, wrijving en inertie zijn ontwerpschattingen.');
 const fitFail=area.proven&&area.minClearanceBound<g.clearance;
 add('Belangrijkste mechanische spelingen',fitFail?'FAIL':'NIET BEWEZEN',area.proven?'Modelvrijloop ≥ '+area.minClearanceBound.toFixed(1)+' mm; passing nog testen':'Vrijloop nog niet bewezen','Het model gebruikt '+g.clearance+' mm minimale vrijloop. Lagerpassing, naafklemming, fabricagetoleranties en papierloop moeten aan het prototype worden gecontroleerd.');
 add('Constructiesterkte PLA en MDF','NIET BEWEZEN',g.material.name+' · MDF-platen '+g.base.thickness+'/'+g.box.wall+'/'+g.paper.thickness+' mm (dek/wand/plateau)','Isotrope rekenschatting voor de PLA-kokerarmen: E '+g.materialE+' MPa, ρ '+g.density+' kg/m³. Doorbuiging van MDF, boutdruk en houtverbindingen zijn niet berekend. Printoriëntatie, kruip, passing en de stijfheid van de gemonteerde MDF-box moeten fysiek worden getest; geometrische vrijloop bewijst de constructiesterkte niet.');
 const fit=window.MotioGeometry.mountingFit(g),loads=window.MotioMotor.shaftLoads(g,sim.pose);
 add('Rechtstreekse flensmontage',fit.state,fit.issues.join('; ')||'M3-draad '+fit.threadEngagement.toFixed(1)+' mm; Pololu-naven volledig 5 mm op minimumas 23 mm','Ø22,5-doorvoeren; motorflenzen rechtstreeks tegen MDF; een 6 mm MDF-dek met twee 6 mm MDF-ribben. Montagevolgorde en aslengtes geometrisch gecontroleerd.');
 add('Motoraslasten (voorlopige schatting)',loads.state==='LIMIT EXCEEDED'?'FAIL':'NIET BEWEZEN',Object.entries(loads.axes).map(([k,a])=>k+': ax '+a.axialDesign.toFixed(1)+' N; rad.eq '+a.radialDesign.toFixed(1)+' N').join(' · '),loads.assumptions+' Inclusief '+Math.round((g.loadReserve-1)*100)+'% toeslag. Grenzen 10 N / 28 N. Geldt voor huidige stand; export bevat volledige bewegingscontrole.');
 return result;
}
window.MotioValidation={workspace,drawingArea,audit,EngineeringTest,rows};
})();

// ---------- Simulator/js/bubbleText.js ----------
(function () {
'use strict';
// Small outline alphabet: widths, curve knots and optional inner loops.
// Inner loops are reached and retraced with the pen down, like the connectors.
const letters={
 A:{w:24,p:[[5,0],[1,-3],[4,-15],[10,-29],[14,-29],[20,-15],[23,-3],[20,0],[16,-1],[12,-11],[8,-1]],h:[[[12,-24],[15,-17],[9,-17]]]},
 B:{w:24,p:[[12,0],[3,0],[0,-4],[0,-26],[3,-30],[13,-30],[21,-27],[23,-22],[19,-15],[24,-9],[22,-3]],h:[[[8,-23],[14,-23],[16,-20],[14,-18],[8,-18]],[[8,-12],[15,-12],[17,-9],[15,-6],[8,-6]]]},
 C:{w:24,p:[[12,0],[4,-3],[0,-10],[0,-21],[5,-28],[13,-30],[22,-27],[24,-23],[21,-20],[17,-22],[11,-22],[8,-18],[8,-11],[11,-8],[17,-8],[21,-10],[24,-7],[22,-3]]},
 D:{w:24,p:[[12,0],[3,0],[0,-4],[0,-26],[3,-30],[12,-30],[21,-26],[24,-18],[24,-11],[21,-4]],h:[[[8,-22],[14,-22],[17,-18],[17,-11],[14,-7],[8,-7]]]},
 E:{w:24,p:[[12,0],[4,-2],[0,-8],[0,-22],[3,-28],[9,-30],[19,-30],[23,-27],[21,-23],[11,-22],[10,-18],[18,-17],[20,-14],[18,-11],[10,-10],[11,-6],[21,-6],[24,-3],[21,0]]},
 F:{w:23,p:[[4,0],[0,-4],[0,-26],[3,-30],[19,-30],[23,-27],[21,-23],[9,-22],[8,-18],[17,-18],[21,-15],[18,-11],[8,-11],[8,-3]]},
 G:{w:26,p:[[13,0],[5,-2],[0,-9],[0,-21],[5,-28],[14,-30],[23,-27],[25,-23],[22,-20],[17,-22],[11,-22],[8,-18],[8,-11],[12,-7],[18,-8],[18,-12],[14,-12],[12,-15],[15,-18],[23,-18],[26,-15],[26,-7],[22,-2]]},
 H:{w:24,p:[[4,0],[0,-4],[0,-26],[4,-30],[8,-26],[8,-19],[16,-19],[16,-26],[20,-30],[24,-26],[24,-4],[20,0],[16,-4],[16,-11],[8,-11],[8,-4]]},
 I:{w:10,p:[[5,0],[0,-3],[0,-25],[2,-30],[8,-30],[10,-25],[10,-3]]},
 J:{w:22,p:[[10,0],[3,-2],[0,-7],[1,-12],[5,-14],[8,-10],[11,-8],[14,-11],[14,-26],[18,-30],[22,-26],[22,-10],[19,-3]]},
 K:{w:25,p:[[4,0],[0,-4],[0,-26],[4,-30],[8,-26],[8,-19],[17,-28],[22,-30],[25,-26],[15,-15],[24,-5],[25,-2],[21,0],[17,-2],[8,-12],[8,-4]]},
 L:{w:23,p:[[12,0],[4,0],[0,-4],[0,-26],[4,-30],[8,-26],[8,-8],[19,-8],[23,-4],[20,0]]},
 M:{w:30,p:[[5,0],[0,-3],[0,-27],[4,-30],[8,-29],[15,-17],[22,-29],[26,-30],[30,-27],[30,-3],[25,0],[22,-3],[22,-16],[17,-8],[13,-8],[8,-16],[8,-3]]},
 N:{w:25,p:[[4,0],[0,-4],[0,-26],[4,-30],[8,-28],[17,-13],[17,-26],[21,-30],[25,-26],[25,-4],[21,0],[17,-2],[8,-17],[8,-4]]},
 O:{w:24,p:[[12,0],[4,-2],[0,-9],[0,-22],[4,-29],[12,-31],[20,-29],[24,-22],[24,-9],[20,-2]],h:[[[12,-8],[7,-11],[7,-20],[12,-23],[17,-20],[17,-11]]]},
 P:{w:24,p:[[4,0],[0,-4],[0,-26],[4,-30],[14,-30],[22,-27],[24,-20],[22,-13],[16,-10],[8,-10],[8,-4]],h:[[[8,-23],[14,-23],[17,-20],[14,-17],[8,-17]]]},
 Q:{w:27,p:[[12,0],[4,-2],[0,-9],[0,-22],[4,-29],[12,-31],[20,-29],[24,-22],[24,-10],[21,-5],[26,0],[26,3],[22,4],[17,-1]],h:[[[12,-8],[7,-11],[7,-20],[12,-23],[17,-20],[17,-11]]]},
 R:{w:25,p:[[4,0],[0,-4],[0,-26],[4,-30],[14,-30],[22,-27],[24,-21],[22,-15],[18,-12],[24,-5],[25,-2],[21,0],[17,-2],[10,-11],[8,-11],[8,-4]],h:[[[8,-23],[14,-23],[17,-20],[14,-17],[8,-17]]]},
 S:{w:25,p:[[7,0],[0,-3],[0,-8],[4,-10],[9,-8],[16,-9],[17,-12],[10,-15],[4,-17],[0,-22],[1,-27],[7,-30],[17,-30],[24,-27],[24,-23],[20,-21],[15,-23],[9,-22],[8,-19],[16,-17],[22,-14],[25,-9],[23,-3],[17,0]]},
 T:{w:26,p:[[13,0],[9,-3],[9,-22],[4,-22],[0,-26],[3,-30],[23,-30],[26,-26],[22,-22],[17,-22],[17,-3]]},
 U:{w:24,p:[[12,0],[4,-2],[0,-8],[0,-26],[4,-30],[8,-26],[8,-11],[12,-8],[16,-11],[16,-26],[20,-30],[24,-26],[24,-8],[20,-2]]},
 V:{w:28,p:[[13,0],[8,-2],[0,-22],[0,-27],[4,-29],[8,-26],[13,-12],[18,-26],[22,-29],[26,-27],[26,-22],[18,-2]]},
 W:{w:32,p:[[8,0],[4,-3],[0,-25],[2,-30],[6,-30],[9,-15],[12,-27],[16,-30],[20,-27],[23,-15],[26,-30],[30,-30],[32,-25],[28,-3],[24,0],[20,-2],[16,-15],[12,-2]]},
 X:{w:25,p:[[4,0],[0,-3],[1,-7],[8,-15],[1,-24],[0,-27],[4,-30],[8,-28],[13,-21],[18,-28],[22,-30],[25,-27],[24,-23],[17,-15],[24,-7],[25,-3],[21,0],[17,-2],[13,-9],[8,-2]]},
 Y:{w:26,p:[[13,0],[9,-3],[9,-12],[1,-23],[0,-27],[4,-30],[8,-28],[13,-21],[18,-28],[22,-30],[26,-27],[25,-23],[17,-12],[17,-3]]},
 Z:{w:25,p:[[12,0],[4,0],[0,-4],[2,-9],[13,-22],[4,-22],[0,-26],[4,-30],[21,-30],[25,-26],[23,-21],[12,-8],[21,-8],[25,-4],[21,0]]}
};
const cache=new WeakMap();
function controls(points) {
 const result=[...points];
 for(let i=0;i<points.length-1;i++){
  const a=points[Math.max(0,i-1)],b=points[i],c=points[i+1],d=points[Math.min(points.length-1,i+2)];
  result.push(b.map((v,k)=>v+(c[k]-a[k])/6),c.map((v,k)=>v-(d[k]-b[k])/6));
 }
 return result;
}
function path(g) {
 if(cache.has(g))return cache.get(g);
 const knots=[[-5,2]];let cursor=0;
 for(const char of g.wordText){
  const letter=letters[char],entry=[cursor+letter.p[0][0],letter.p[0][1]],previous=knots.at(-1);
  knots.push([(previous[0]+entry[0])/2,4],...letter.p.map(([x,y])=>[x+cursor,y]),entry);
  for(const hole of letter.h||[]){
   const first=[cursor+hole[0][0],hole[0][1]],bridge=[(entry[0]+first[0])/2,(entry[1]+first[1])/2];
   knots.push(bridge,...hole.map(([x,y])=>[x+cursor,y]),first,bridge,entry);
  }
  cursor+=letter.w+6;
 }
 knots.push([cursor-1,2]);
 // Bézier control bounds cover the whole spline, including rounded overshoot.
 const hull=controls(knots),xs=hull.map(p=>p[0]),left=Math.min(...xs),right=Math.max(...xs),centre=(left+right)/2;
 const scale=Math.min(1.2,145/(right-left)),place=([x,y])=>[(x-centre)*scale,y*scale-18];
 const maxRadius=Math.max(...hull.map(p=>Math.hypot(...place(p)))),fit=Math.min(1,81.7/maxRadius);
 const result=knots.map(p=>place(p).map(v=>v*fit));
 cache.set(g,result);return result;
}
window.MotioBubbleText={path,maxLetters:8};
})();

// ---------- Simulator/js/patterns.js ----------
(function () {
'use strict';
const {TAU}=window.MotioMath;
// All profiles keep the pen on the existing certified radial route. C rotates
// the paper to put the ink in the requested place, including bubble words.
const list=Object.freeze([
 // Profile RPM sets drawing progress, not the instantaneous motor-shaft RPM.
 {id:'circle',name:'Cirkel',detail:'Een gesloten cirkel',min:.68,max:.68,frequency:0,turns:1,rpm:5.6},
 {id:'flower3',name:'Bloem · 3 blaadjes',detail:'Drie brede lussen',min:.12,max:.86,frequency:3,turns:1,rpm:2.4},
 {id:'flower5',name:'Bloem · 5 blaadjes',detail:'Vijf symmetrische lussen',min:.12,max:.86,frequency:5,turns:1,rpm:1.8},
 {id:'flower7',name:'Bloem · 7 blaadjes',detail:'Zeven fijne lussen',min:.24,max:.86,frequency:7,turns:1,rpm:1.4},
 {id:'ripple12',name:'Golfring',detail:'Twaalf golven rond de cirkel',min:.43,max:.71,frequency:12,turns:1,rpm:1.2},
 {id:'rosette52',name:'Rozet · 2 rondes',detail:'Vijf overlappende lussen',min:.24,max:.84,frequency:2.5,turns:2,rpm:3.6},
 {id:'rosette73',name:'Rozet · 3 rondes',detail:'Zeven overlappende lussen',min:.24,max:.84,frequency:7/3,turns:3,rpm:3.6},
 {id:'wovenFlower',name:'Verweven bloem',detail:'73 verschoven lussen · 18 rondes',min:.12,max:.86,frequency:73/18,turns:18,rpm:2.4},
 {id:'openRosette',name:'Open rozet',detail:'17 ruime lussen · 6 rondes',min:.24,max:.76,frequency:17/6,turns:6,rpm:3.6},
 {id:'wovenRosette',name:'Dichte rozet',detail:'61 verweven lussen · 16 rondes',min:.08,max:.86,frequency:61/16,turns:16,rpm:2.4},
 {id:'wovenStar',name:'Sterrozet',detail:'79 overlappende lussen met open kern · 18 rondes',min:.18,max:.86,frequency:79/18,turns:18,rpm:2.4},
 {id:'spiral',name:'Spiraal',detail:'Drie rondes van binnen naar buiten',min:.08,max:.86,turns:3,rpm:4.8},
 {id:'vives',name:'VIVES',detail:'Vloeiende bubbelletters · verbonden · vaste pen',turns:1,rpm:.64}
].map(Object.freeze));
// Rounded outlines joined in one pen-down stroke. The knots stay above the
// paper centre so the polar paper angle remains defined throughout the word.
const word=Object.freeze([
 [-56,-14],[-61,-16],[-69,-36],[-69,-41],[-65,-43],[-61,-40],[-56,-26],[-51,-40],[-47,-43],[-43,-41],[-43,-36],[-51,-16],[-56,-14], // V
 [-44,-11],[-33,-14], // flowing connector
 [-38,-17],[-38,-38],[-36,-43],[-30,-43],[-28,-38],[-28,-17],[-33,-14], // I
 [-22,-11],[-10,-14],
 [-15,-16],[-23,-36],[-23,-41],[-19,-43],[-15,-40],[-10,-26],[-5,-40],[-1,-43],[3,-41],[3,-36],[-5,-16],[-10,-14], // V
 [4,-11],[18,-14],
 [11,-16],[9,-22],[9,-36],[11,-42],[18,-44],[29,-44],[33,-41],[31,-37],[20,-36],[19,-32],[28,-31],[30,-28],[28,-25],[19,-24],[20,-20],[31,-20],[34,-17],[31,-14],[18,-14], // E
 [33,-11],[48,-14],
 [41,-17],[41,-22],[45,-24],[50,-22],[57,-23],[58,-26],[51,-29],[45,-31],[41,-36],[42,-41],[48,-44],[58,-44],[65,-41],[65,-37],[61,-35],[56,-37],[50,-36],[49,-33],[57,-31],[63,-28],[66,-23],[64,-17],[58,-14],[48,-14], // S
 [58,-11],[68,-14] // rounded exit
].map(Object.freeze));
const generated=Object.freeze({id:'word',name:'Eigen woord',detail:'Verbonden bubbelletters',turns:1,rpm:.9});
const isText=p=>p?.id==='vives'||p?.id==='word';
const textPath=(g,p)=>p?.id==='word'?window.MotioBubbleText.path(g):word;
function textPoint(phase,g,p=get(g.patternId)) {
 const knots=textPath(g,p),segments=knots.length-1,at=Math.max(0,Math.min(segments,phase/TAU*segments)),i=Math.min(Math.floor(at),segments-1),t=at-i;
 // Catmull-Rom curves share tangents at each knot: no stop at every corner.
 const a=knots[Math.max(0,i-1)],b=knots[i],c=knots[i+1],d=knots[Math.min(knots.length-1,i+2)],scale=g.paper.safeRadius/95;
 const value=[],derivative=[];
 for(let axis=0;axis<2;axis++){
  const m=(c[axis]-a[axis])/2,n=(d[axis]-b[axis])/2;
  const u=2*b[axis]-2*c[axis]+m+n,v=-3*b[axis]+3*c[axis]-2*m-n;
  value[axis]=((u*t+v)*t+m)*t+b[axis];
  derivative[axis]=(3*u*t*t+2*v*t+m)*segments/TAU;
 }
 return {x:value[0]*scale,y:value[1]*scale,dx:derivative[0]*scale,dy:derivative[1]*scale};
}
// SAMENVATTING: 'eigen' = een eigen ontwerp uit het tabblad Eigen (zelfde soort profiel als de patronen).
let eigen=null;
function setEigen(o){eigen=Object.freeze({id:'eigen',name:'Eigen ontwerp',detail:'Zelf ingesteld',...o});return eigen;}
// SAMENVATTING: testpatroon 'kruis' om de echte machine te controleren. Het papier staat
// stil terwijl de pen een rechte lijn trekt (alleen A/B), daarna draait alleen het papier
// 90°. Resultaat: een + met 4 armen van 90 mm, exact 90° uit elkaar.
const kruis=Object.freeze({id:'kruis',name:'Test · rechte lijnen',detail:'4 lijnen van 90 mm, 90° uit elkaar',armen:4,deel:.75,min:0,max:90/95,turns:1,frequency:8,rpm:2});
// Waar in het kruis zitten we? r = afstand tot het midden (mm), hoek = papierhoek (rad), met afgeleiden naar phase.
function kruisStand(p,phase,g){
 const R=g.paper.safeRadius,span=(p.max-p.min)*R,u=Math.max(0,Math.min(p.armen-1e-9,phase/TAU*p.armen)),k=Math.floor(u),f=u-k,du=p.armen/TAU;
 if(f<p.deel){const s=f/p.deel;return {r:p.min*R+span*(1-Math.cos(TAU*s))/2,dr:span*Math.PI*Math.sin(TAU*s)*du/p.deel,hoek:k*Math.PI/2,dhoek:0};}
 const s=(f-p.deel)/(1-p.deel);
 return {r:p.min*R,dr:0,hoek:k*Math.PI/2+Math.PI/4*(1-Math.cos(Math.PI*s)),dhoek:Math.PI/4*Math.PI*Math.sin(Math.PI*s)*du/(1-p.deel)};
}
const get=id=>id==='word'?generated:id==='eigen'?eigen:id==='kruis'?kruis:list.find(p=>p.id===id);
const motion=p=>p.id==='kruis'?'alleen A/B tekenen een rechte lijn; daarna draait alleen C het papier 90°':isText(p)?'A/B en C volgen verbonden bubbelletters in één vloeiend penpad':p.id==='circle'?'A/B houden de pen op vaste radius; C draait het papier':p.id==='spiral'?'A/B bewegen de pen langzaam naar buiten; C draait het papier':'A/B bewegen heen en weer; C draait het papier';
function radius(p,phase,g) {
 if(p.id==='kruis'){const k=kruisStand(p,phase,g);return {value:k.r,derivative:k.dr};} // SAMENVATTING
 if(isText(p)){const t=textPoint(phase,g,p),value=Math.hypot(t.x,t.y);return {value,derivative:(t.x*t.dx+t.y*t.dy)/value};}
 const R=g.paper.safeRadius,span=(p.max-p.min)*R;
 if(p.id==='spiral')return {value:p.min*R+span*phase/(TAU*p.turns),derivative:span/(TAU*p.turns)};
 return {value:p.min*R+span*(1+Math.cos(p.frequency*phase))/2,derivative:-span*p.frequency*Math.sin(p.frequency*phase)/2};
}
function point(g,r) {const a=g.reachAngle*Math.PI/180;return {x:g.paper.x+r*Math.cos(a),y:g.paper.y+r*Math.sin(a)};}
function textRPM(config,p,g) {
 // Check the actual word once before drawing. Short letters can require faster
 // paper reversals than long words. Include BOTH path curvature and the
 // three-second start/resume ramp in the 70% acceleration budget.
 const count=(textPath(g,p).length-1)*64,a=g.reachAngle*Math.PI/180;
 let previous=null,last=null,limit=Infinity;
 for(let i=0;i<=count;i++){
  const phase=TAU*i/count,next=pose(config,p,phase,previous);
  if(!next.valid)throw Error('Woord niet bereikbaar met deze geometrie.');
  previous=next.pose;
  const v=next.r.derivative,px=Math.cos(a)*v,py=Math.sin(a)*v,J=next.pose.J,det=J.ax*J.by-J.ay*J.bx;
  const w={A:(J.by*px-J.bx*py)/det,B:(J.ax*py-J.ay*px)/det,C:next.paperDerivative,pen:v};
  for(const key of ['A','B','C','pen']){
   const speedLimit=key==='pen'?g.maxPenSpeed:(key==='C'?g.maxPaperRPM:g.maxRPM)*TAU/60;
   const accelerationLimit=key==='pen'?g.maxPenAcceleration:key==='C'?g.paperAcceleration:g.acceleration;
   if(w[key])limit=Math.min(limit,.7*speedLimit/Math.abs(w[key]));
   if(last){
    const derivative=Math.abs(w[key]-last[key])*count/TAU;
    const ramp=Math.max(Math.abs(w[key]),Math.abs(last[key]))/3,budget=.7*accelerationLimit;
    const bound=derivative?2*budget/(ramp+Math.sqrt(ramp*ramp+4*derivative*budget)):ramp?budget/ramp:Infinity;
    limit=Math.min(limit,bound);
   }
  }
  last=w;
 }
 const pace=(textPath(g,p).length-1)/(word.length-1);
 return limit*60/TAU*pace;
}
// SAMENVATTING: hoogste veilige papiersnelheid voor een eigen ontwerp. Zelfde methode als
// textRPM: 70 % van de snelheids- en versnellingsgrenzen van A, B, C en de pen.
function safeRPM(config,p,g) {
 const count=Math.ceil(256*p.turns*Math.max(1,p.frequency||1)),a=g.reachAngle*Math.PI/180,span=TAU*p.turns;
 let previous=null,last=null,limit=Infinity;
 for(let i=0;i<=count;i++){
  const next=pose(config,p,span*i/count,previous);
  if(!next.valid)throw Error('Eigen ontwerp niet bereikbaar met deze geometrie.');
  previous=next.pose;
  const v=next.r.derivative,px=Math.cos(a)*v,py=Math.sin(a)*v,J=next.pose.J,det=J.ax*J.by-J.ay*J.bx;
  const w={A:(J.by*px-J.bx*py)/det,B:(J.ax*py-J.ay*px)/det,C:next.paperDerivative,pen:v};
  for(const key of ['A','B','C','pen']){
   const speedLimit=key==='pen'?g.maxPenSpeed:(key==='C'?g.maxPaperRPM:g.maxRPM)*TAU/60;
   const accelerationLimit=key==='pen'?g.maxPenAcceleration:key==='C'?g.paperAcceleration:g.acceleration;
   if(w[key])limit=Math.min(limit,.7*speedLimit/Math.abs(w[key]));
   if(last){
    const derivative=Math.abs(w[key]-last[key])*count/span;
    const ramp=Math.max(Math.abs(w[key]),Math.abs(last[key]))/3,budget=.7*accelerationLimit;
    const bound=derivative?2*budget/(ramp+Math.sqrt(ramp*ramp+4*derivative*budget)):ramp?budget/ramp:Infinity;
    limit=Math.min(limit,bound);
   }
  }
  last=w;
 }
 return limit*60/TAU;
}
function prepare(config) {
 const p=get(config.patternId);if(!p)return config;
 if(!config.rpmC)throw Error('Een patroon vraagt papierrotatie. Kies Eigen motorinstellingen voor stilstaand papier.');
 const g=window.MotioGeometry.build(config),home=window.MotioKinematics.solve(config,{A:config.phaseA*Math.PI/180,B:config.phaseB*Math.PI/180,C:config.phaseC*Math.PI/180});
 const ik=window.MotioKinematics.inverse(config,point(g,radius(p,0,g).value),home.valid?home:null,true);
 if(!ik.valid)throw Error('Patroon niet bereikbaar met deze geometrie. Herstel bouwgeometrie.');
 const start=isText(p)?textPoint(0,g,p):null;
 const phaseC=start?g.reachAngle-Math.atan2(start.y,start.x)*180/Math.PI:config.phaseC;
 // Elk patroon begrenzen vóór de beweging, inclusief VIVES en standaardrozetten.
 // De vorm blijft gelijk: alleen de profielklok wordt langzamer.
 const grens=isText(p)?textRPM(config,p,g):safeRPM(config,p,g);
 const rpmC=Math.sign(config.rpmC)*Math.min(Math.abs(config.rpmC),grens);
 return window.MotioGeometry.normalize({...config,rpmC,phaseA:ik.q.A*180/Math.PI,phaseB:ik.q.B*180/Math.PI,phaseC});
}
function pose(config,p,phase,previous) {
 const g=window.MotioGeometry.build(config),r=radius(p,phase,g),ik=window.MotioKinematics.inverse(config,point(g,r.value),previous,true);
 if(!ik.valid)return {valid:false,reason:ik.reason};
 let paperDelta=Math.sign(config.rpmC)*phase,paperDerivative=Math.sign(config.rpmC);
 if(p.id==='kruis'){const k=kruisStand(p,phase,g);paperDelta=Math.sign(config.rpmC)*k.hoek;paperDerivative=Math.sign(config.rpmC)*k.dhoek;} // SAMENVATTING
 if(isText(p)){
  const t=textPoint(phase,g,p),start=textPoint(0,g,p);
  paperDelta=Math.atan2(start.y,start.x)-Math.atan2(t.y,t.x);
  paperDerivative=-(t.x*t.dy-t.y*t.dx)/(r.value*r.value);
 }
 const q={...ik.q,C:config.phaseC*Math.PI/180+paperDelta};
 return {valid:true,q,pose:ik.pose,r,paperDelta,paperDerivative};
}
// The ideal reference is computed from the requested machine position and paper
// angle. Live ink is computed independently by forward kinematics in Simulation.
function preview(config,p,samples=360*p.turns) {
 const g=window.MotioGeometry.build(config),points=[];
 if(isText(p)){
  const count=(textPath(g,p).length-1)*16;
  for(let i=0;i<=count;i++){const t=textPoint(TAU*i/count,g,p);points.push({x:t.x,y:t.y});}
  return points;
 }
 if(p.id==='kruis'){ // SAMENVATTING
  for(let i=0;i<=720;i++){const k=kruisStand(p,TAU*i/720,g);points.push(window.MotioPaper.machineToPaper(point(g,k.r),config.phaseC*Math.PI/180+Math.sign(config.rpmC||-1)*k.hoek,g));}
  return points;
 }
 for(let i=0;i<=samples;i++){
  const phase=TAU*p.turns*i/samples,r=radius(p,phase,g).value;
  points.push(window.MotioPaper.machineToPaper(point(g,r),config.phaseC*Math.PI/180+Math.sign(config.rpmC||-1)*phase,g));
 }
 return points;
}
function svg(g,points,name) {
 const R=g.paper.radius,path=points.map((p,i)=>(i?'L':'M')+p.x.toFixed(2)+','+p.y.toFixed(2)).join('');
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[-R-4,-R-4,2*R+8,2*R+8].join(' ')+'" role="img" aria-label="Voorbeeld '+name+'"><circle r="'+R+'" fill="#f4f0e7"/><circle r="'+g.paper.safeRadius+'" fill="none" stroke="#b5a284" stroke-dasharray="3 5"/><path d="'+path+'" fill="none" stroke="#233b50" stroke-width="1.2"/></svg>';
}
function timing(config,p,t) {
 // Keep roughly the same time per curve segment as VIVES for short/long words.
 const pace=p.id==='word'?(textPath(window.MotioGeometry.build(config),p).length-1)/(word.length-1):1;
 const speed=Math.abs(config.rpmC)*TAU/60/pace,limit=TAU*p.turns,ramp=Math.max(3,speed/config.paperAcceleration),duration=limit/speed+ramp;
 if(t>=duration)return {phase:limit,speed:0,duration,complete:true};
 if(t<ramp)return {phase:speed*t*t/(2*ramp),speed:speed*t/ramp,duration};
 if(t<=duration-ramp)return {phase:speed*(t-ramp/2),speed,duration};
 const remaining=duration-t;return {phase:limit-speed*remaining*remaining/(2*ramp),speed:speed*remaining/ramp,duration};
}
window.MotioPatterns={list,get,isText,motion,radius,point,textPoint,prepare,pose,preview,svg,timing,setEigen};
})();

// ---------- Simulator/js/simulation.js ----------
(function () {
'use strict';
const {TAU,distance}=window.MotioMath;
const {DEFAULT_CONFIG,inspect,audit}=window.MotioMechanics;
const approach=(value,target,step)=>value+Math.max(-step,Math.min(step,target-value));
class Simulation {
 constructor(config=DEFAULT_CONFIG) {
  this.powered=false;this.trace=[];this.configure(config);
 }
 configure(config) {
  const next=window.MotioPatterns.prepare(window.MotioGeometry.normalize(config)),geometry=window.MotioGeometry.build(next);
  const pattern=window.MotioPatterns.get(next.patternId),drawingArea=window.MotioValidation.drawingArea(next);
  if(pattern&&!drawingArea.proven)throw Error('Patroonroute niet veilig aangetoond met deze geometrie. Herstel bouwgeometrie of kies eigen motorinstellingen.');
  this.config=next;this.geometry=geometry;this.pattern=pattern;
  this.patternPreview=pattern?window.MotioPatterns.preview(next,pattern):[];
  this.showPreview=this.showPreview??true;
  // SAMENVATTING: audit() en workspace() weggelaten, alleen nodig voor de validatiepagina.
  this.audit=null;this.workspace=null;this.drawingArea=drawingArea;this.reset();
 }
 reset() {
  this.running=false;this.stopping=false;this.afterStopHome=false;this.homing=false;this.homed=false;this.time=0;this.penSpeed=0;this.penAcceleration=0;this.fault='';this.trace=[];this.strokeBreak=true;this.branchEvents=[];this.angularAcceleration={A:0,B:0,C:0};
  this.q={A:this.config.phaseA*Math.PI/180,B:this.config.phaseB*Math.PI/180,C:this.config.phaseC*Math.PI/180};this.velocity={A:0,B:0,C:0};this.penVelocity={x:0,y:0};
  this.patternTime=0;this.patternPhase=0;this.patternClockRate=1;this.patternComplete=false;this.patternCOrigin=this.q.C;
  this.setPose(inspect(this.config,this.q));this.message=this.powered?'Home vereist · pen handmatig op vaste hoogte':'Power on → Home → Play · pen handmatig vastgezet';
 }
 setPose(pose) {
  this.pose=pose;this.linkageValid=pose.valid;this.safe=pose.safe;
  if(pose.valid) {
   this.penWorld=pose.pen;this.penLocal=window.MotioPaper.machineToPaper(pose.pen,this.q.C,this.geometry);
   this.insidePaper=window.MotioPaper.inside(this.penLocal,this.geometry);
   this.insideSafe=window.MotioPaper.inside(this.penLocal,this.geometry,this.geometry.paper.margin);
  } else {this.penWorld=null;this.penLocal=null;this.insidePaper=false;this.insideSafe=false;}
 }
 halt() {this.running=false;this.stopping=false;this.afterStopHome=false;this.homing=false;this.velocity={A:0,B:0,C:0};this.angularAcceleration={A:0,B:0,C:0};this.penVelocity={x:0,y:0};this.penSpeed=0;this.penAcceleration=0;}
 stop() {
  if(this.running){this.stopping=true;this.message='Gecoördineerd afremmen · pen blijft op papier';return;}
  this.halt();this.message='Gestopt · pen blijft op vaste hoogte';
 }
 pause() {this.stop();}
 power() {this.halt();this.powered=!this.powered;this.homed=false;this.fault='';this.message=this.powered?'Home vereist':'Power off';}
 trip(reason) {this.halt();this.homed=false;this.fault=reason;this.message='INTERLOCK · '+reason;}
 // SAMENVATTING: home(doel) rijdt naar een vaste hardware-home (hoeken in rad)
 // in plaats van naar de startstand van het patroon. Daarna is homed=false.
 home(doel=null) {
  const DESIGN=this.geometry;
  if(!this.powered||this.homing)return;
  if(this.running){this.stop();this.afterStopHome=true;return;}
  this.stop();this.fault='';
  if(!this.safe){this.trip(this.pose.issues.join(' · '));return;}
  this.homeStart={...this.q};this.homeTarget={};let duration=2;
  for(const key of ['A','B','C']) {
   const phase=doel?doel[key]:this.config['phase'+key]*Math.PI/180;
   const target=phase+TAU*Math.round((this.q[key]-phase)/TAU),delta=Math.abs(target-this.q[key]);
   this.homeTarget[key]=target;
   duration=Math.max(duration,1.875*delta/((key==='C'?DESIGN.maxPaperRPM:DESIGN.maxRPM)*TAU/60),Math.sqrt(5.78*delta/(key==='C'?DESIGN.paperAcceleration:DESIGN.acceleration)));
  }
  // Validate the coordinated path before any reference motion. Runtime checks also apply.
  for(let i=0;i<=200;i++) {
   const t=i/200,s=t*t*t*(10+t*(-15+6*t)),q={};
   for(const key of ['A','B','C'])q[key]=this.homeStart[key]+(this.homeTarget[key]-this.homeStart[key])*s;
   const pose=inspect(this.config,q);if(!pose.safe){this.trip('Referentiepad onveilig: '+pose.issues[0]);return;}
   if(!window.MotioPaper.inside(window.MotioPaper.machineToPaper(pose.pen,q.C,DESIGN),DESIGN,DESIGN.paper.margin)){
    this.trip('Referentiepad verlaat de veilige tekencirkel');return;
   }
  }
  this.homeDuration=duration;this.homeElapsed=0;this.homed=false;this.homing=true;this.homingFixed=!!doel;this.message=doel?'Naar vaste home':'Naar startpunt van het patroon';
 }
 play() {
  const DESIGN=this.geometry;
  if(!this.powered||!this.homed||this.homing||this.stopping||!this.safe||!this.insideSafe||this.fault||this.patternComplete)return;
  if(Math.abs(this.config.rpmA)>DESIGN.maxRPM||Math.abs(this.config.rpmB)>DESIGN.maxRPM||Math.abs(this.config.rpmC)>DESIGN.maxPaperRPM){this.trip('Toerental buiten prototypebereik');return;}
  this.running=true;this.message=this.pattern?this.pattern.name+' · '+window.MotioPatterns.motion(this.pattern):'Eigen motorinstellingen · gesloten keten bewaakt';
 }
 clearTrace(){this.trace=[];this.strokeBreak=true;}
 get state(){return !this.powered?'POWER OFF':this.fault||!this.safe?'INTERLOCK':this.homing?'HOMING':!this.homed?'NOT HOMED':this.stopping?'BRAKING':this.running?'RUNNING':this.patternComplete?'COMPLETE':this.time?'PAUSED':'HOMED';}
 advance(q,velocity,dt) {
  const DESIGN=this.geometry;
  const candidate=inspect(this.config,q);
  if(!candidate.safe){this.trip(candidate.issues[0]);return false;}
  const local=window.MotioPaper.machineToPaper(candidate.pen,q.C,DESIGN);
  if(!window.MotioPaper.inside(local,DESIGN,DESIGN.paper.margin)){
   this.trip('Grens veilige tekencirkel bereikt (radius '+DESIGN.paper.safeRadius+' mm)');return false;
  }
  const changed=window.MotioKinematics.branchChange(this.pose,candidate);
  if(changed.assembly){this.trip('Assembly branch switching geweigerd');return false;}
  if(changed.working){this.branchEvents.push({time:this.time,q:{...q},kind:'SERIAL WORKING BRANCH CROSSING'});this.trip('Seriële singulariteit: wissel van bewegingsconfiguratie geblokkeerd');return false;}
  const pv={x:candidate.J.ax*velocity.A+candidate.J.bx*velocity.B,y:candidate.J.ay*velocity.A+candidate.J.by*velocity.B};
  const speed=Math.hypot(pv.x,pv.y),acceleration=distance(pv,this.penVelocity)/dt;
  if(speed>DESIGN.maxPenSpeed||acceleration>DESIGN.maxPenAcceleration){this.trip(speed>DESIGN.maxPenSpeed?'Pensnelheid > '+DESIGN.maxPenSpeed+' mm/s':'Penversnelling > '+DESIGN.maxPenAcceleration+' mm/s²');return false;}
  const angularAcceleration=Object.fromEntries(['A','B','C'].map(k=>[k,(velocity[k]-this.velocity[k])/dt]));
  for(const key of ['A','B','C'])if(Math.abs(velocity[key])*60/TAU>(key==='C'?DESIGN.maxPaperRPM:DESIGN.maxRPM)+1e-8||Math.abs(angularAcceleration[key])>(key==='C'?DESIGN.paperAcceleration:DESIGN.acceleration)+1e-6){
   this.trip('Motor '+key+': snelheid of versnelling buiten prototypebereik');return false;
  }
  const drive=DESIGN.motorCurveConditionsConfirmed?window.MotioMotor.analyze(DESIGN,candidate,velocity,angularAcceleration):{};
  for(const key of ['A','B','C'])if(drive[key]?.qualified&&drive[key].safetyFactor<1){
   this.trip('Motor '+key+': berekende last groter dan beschikbaar curvekoppel');return false;
  }
  this.angularAcceleration=angularAcceleration;
  this.q=q;this.velocity=velocity;this.penVelocity=pv;this.penSpeed=speed;this.penAcceleration=acceleration;this.setPose(candidate);this.recordTrace();return true;
 }
 update(dt) {
  if(!Number.isFinite(dt)||dt<=0)return;
  // All caller intervals are subdivided; no large step may jump across a forbidden pose.
  let remaining=dt;
  // SAMENVATTING: ook HOME in stappen van 0,01 s (origineel 0,002 s).
  while(remaining>1e-10&&(this.homing||this.running)){const step=Math.min(this.pattern ? .01 : .002,remaining);this.step(step);remaining-=step;}
 }
 step(dt) {
  const DESIGN=this.geometry;
  if(this.homing) {
   this.homeElapsed=Math.min(this.homeDuration,this.homeElapsed+dt);
   if(this.homeDuration-this.homeElapsed<1e-9)this.homeElapsed=this.homeDuration;
   const t=this.homeElapsed/this.homeDuration,s=t*t*t*(10+t*(-15+6*t)),ds=30*t*t*(1-t)**2/this.homeDuration,q={},velocity={};
   for(const key of ['A','B','C']){q[key]=this.homeStart[key]+(this.homeTarget[key]-this.homeStart[key])*s;velocity[key]=(this.homeTarget[key]-this.homeStart[key])*ds;}
   if(!this.advance(q,velocity,dt))return;
   if(t>=1&&this.homingFixed){this.homing=false;this.homingFixed=false;this.homed=false;this.message='In vaste home';return;} // SAMENVATTING
   if(t>=1){this.homing=false;this.homed=true;this.time=0;this.patternTime=0;this.patternPhase=0;this.patternClockRate=1;this.patternComplete=false;this.patternCOrigin=this.q.C;this.message='Virtuele Home voltooid · sensoren vereist bij echte bouw';}
   return;
  }
  if(!this.running||!this.powered||!this.homed)return;
  if(this.pattern){this.stepPattern(dt);return;}
  const q={},velocity={};
  for(const key of ['A','B','C']) {
   velocity[key]=approach(this.velocity[key],this.stopping?0:this.config['rpm'+key]*TAU/60,(key==='C'?DESIGN.paperAcceleration:DESIGN.acceleration)*dt);
   q[key]=this.q[key]+(this.velocity[key]+velocity[key])/2*dt;
  }
  if(!this.advance(q,velocity,dt))return;
  this.time+=dt;
  if(this.stopping&&Object.values(velocity).every(v=>Math.abs(v)<1e-10)) {
   const goHome=this.afterStopHome;this.halt();this.message='Gestopt op actuele positie · pen blijft op papier';if(goHome)this.home();return;
  }
 }
 stepPattern(dt) {
  // Slow the profile clock to pause on the same curve; resuming introduces no
  // jump in position. The physical pen remains down throughout.
  const rate=approach(this.patternClockRate,this.stopping?0:1,(window.MotioPatterns.isText(this.pattern)?.25:.5)*dt);
  const t=this.patternTime+(this.patternClockRate+rate)*dt/2;
  const profile=window.MotioPatterns.timing(this.config,this.pattern,t);
  const next=window.MotioPatterns.pose(this.config,this.pattern,profile.phase,this.pose);
  if(!next.valid){this.trip('Patroonstand onbereikbaar: '+next.reason);return;}
  next.q.C=this.patternCOrigin+next.paperDelta;
  const angle=this.geometry.reachAngle*Math.PI/180,speed=next.r.derivative*profile.speed*rate;
  const px=Math.cos(angle)*speed,py=Math.sin(angle)*speed,J=next.pose.J,det=J.ax*J.by-J.ay*J.bx;
  const velocity={A:(J.by*px-J.bx*py)/det,B:(J.ax*py-J.ay*px)/det,C:next.paperDerivative*profile.speed*rate};
  if(!this.advance(next.q,velocity,dt))return;
  this.patternTime=t;this.patternPhase=profile.phase;this.patternClockRate=rate;this.time+=dt;
  if(profile.complete){this.recordTrace(true);this.halt();this.patternComplete=true;this.message=this.pattern.name+' voltooid · Reset → Home om opnieuw te tekenen';return;}
  if(this.stopping&&rate===0){const goHome=this.afterStopHome;this.halt();this.message='Gepauzeerd op het patroon · Play hervat';if(goHome)this.home();}
 }
 recordTrace(force=false) {
  if(!this.insideSafe||!this.safe){this.strokeBreak=true;return;}
  const previous=this.trace[this.trace.length-1];
  if(this.strokeBreak||!previous||distance(this.penLocal,previous)>=(force?1e-9:.16)){this.trace.push({...this.penLocal,break:this.strokeBreak});this.strokeBreak=false;}
  if(this.trace.length>150000){this.trace.splice(0,25000);this.trace[0].break=true;}
 }
}
window.MotioSimulation={Simulation};
})();

// ---------- Simulator/js/renderers.js ----------
(function () {
'use strict';

const {TAU}=window.MotioMath;
const colors={A:'#b9a0ff',B:'#64d8a1',C:'#f4c367'};
const n=v=>Number(v).toFixed(2);
const line=(a,b,color,width=2,dash='')=>`<line x1="${n(a.x)}" y1="${n(a.y)}" x2="${n(b.x)}" y2="${n(b.y)}" stroke="${color}" stroke-width="${width}" ${dash?`stroke-dasharray="${dash}"`:''}/>`;
const circle=(p,r,fill,stroke='#a9becd',w=1.5)=>`<circle cx="${n(p.x)}" cy="${n(p.y)}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${w}"/>`;
const text=(str,x,y,color='#b5c7d7',size=11)=>`<text x="${n(x)}" y="${n(y)}" fill="${color}" font-size="${size}" font-family="Consolas,monospace">${str}</text>`;
function tracePath(trace,limit=12000) {
 let s='';
 for(let i=Math.max(0,trace.length-limit);i<trace.length;i++){const p=trace[i];s+=(p.break||i===Math.max(0,trace.length-limit)?'M':'L')+n(p.x)+','+n(p.y);}
 return s;
}
function mechanismSVG(sim,technical=false,mode='assembly') {
 const d=sim.geometry,p=sim.pose,c=sim.config,b=d.base,paper=d.paper;
 const vb=[b.x-25,b.y-25,b.width+50,b.height+90];
 let s='<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+vb.join(' ')+'" role="img"><title>SIMV7 · drie directe aandrijvingen</title>';
 s+='<rect x="'+b.x+'" y="'+b.y+'" width="'+b.width+'" height="'+b.height+'" fill="#b89b6b" stroke="#725a39"/>';
 s+='<rect x="'+(b.x+d.box.wall)+'" y="'+(b.y+d.box.wall)+'" width="'+(b.width-2*d.box.wall)+'" height="'+(b.height-2*d.box.wall)+'" fill="none" stroke="#d8be95" stroke-width=".7"/>';
 const exposed=mode==='drive'||mode==='bearing';
 if(!exposed) {
  s+=circle(paper,paper.radius,'#334650cc','#899eae',2);
  s+='<g transform="translate('+paper.x+' '+paper.y+') rotate('+n(sim.q.C*180/Math.PI)+')">'+circle({x:0,y:0},paper.radius,'#f4f0e7','#a7bccb',.7)+'<circle r="'+paper.safeRadius+'" fill="none" stroke="#b5a284" stroke-width=".7" stroke-dasharray="3 4"/>';
  s+=circle({x:paper.radius-paper.margin/2,y:0},1.5,'#b5a284','none',0);
  if(!technical)s+='<path d="'+tracePath(sim.trace)+'" fill="none" stroke="#263846" stroke-width=".8"/>';
  s+='</g>';
 }
 if(sim.showWorkspace&&sim.workspace) {
  s+='<g opacity=".26" pointer-events="none">';
  for(const cell of sim.workspace.cells){const color={SAFE:'#64d8a1',CAUTION:'#f4c367',CRITICAL:'#ed6778',UNREACHABLE:'#b44455'}[cell.state];s+='<rect x="'+(cell.x-sim.workspace.step/2)+'" y="'+(cell.y-sim.workspace.step/2)+'" width="'+sim.workspace.step+'" height="'+sim.workspace.step+'" fill="'+color+'"/>';}
  s+='</g>';
 }
 for(const key of ['A','B','C']) {
  const a=d[key],m=a.motor,o=a.pivot,color=colors[key];
  const mw=d.motor.width,hole=d.motor.mountingPitch/2,hidden=!exposed;
  s+='<g '+(hidden?'opacity=".45"':'')+'><g data-bom="MOTOR" tabindex="0" role="button" aria-label="Motor '+key+'"><rect x="'+n(m.x-mw/2)+'" y="'+n(m.y-mw/2)+'" width="'+mw+'" height="'+mw+'" fill="'+(hidden?'none':'#263443')+'" stroke="'+color+'" '+(hidden?'stroke-dasharray="3 4"':'')+'/>';
  for(const x of [-hole,hole])for(const y of [-hole,hole])s+=circle({x:m.x+x,y:m.y+y},1.5,hidden?'none':'#0d1621',color,.5);
  s+=text('M-'+key,m.x-mw/2,m.y-mw/2-9,color,12)+'</g>';
  s+='<g data-bom="HUB" tabindex="0" role="button" aria-label="Naaf '+key+'">'+circle(o,d.hub.radius,'none',color,.7)+'</g></g>';
  if(key!=='C')s+=circle(o,4,'#c6d4de',color);
 }
 if(!exposed)for(const key of ['A','B']) {
  const o=d[key].pivot,e=key==='A'?p.a:p.b,color=colors[key];if(!e)continue;
  s+='<g data-bom="K-'+key+'" tabindex="0" role="button">'+line(o,e,'#071019',d.crankWidth+3)+line(o,e,color,d.crankWidth)+'</g>';
  if(p.valid)s+='<g data-bom="L-'+key+'" tabindex="0" role="button">'+line(e,p.pen,'#071019',d.rodWidth+4)+line(e,p.pen,color,d.rodWidth)+line(e,p.pen,'#e4edf4',1)+'</g>';
  s+=circle(o,4,'#c6d4de')+circle(e,11,'#dce5eb',color,2)+circle(e,4,'#273a49');
 }
 if(p.valid&&!exposed){
  s+='<g data-bom="PEN" tabindex="0" role="button">'+circle(p.pen,d.pen.jointRadius,'#273a49','#d9e6ed',2)+circle(p.pen,d.pen.boreRadius,'#09121b')+circle(p.pen,d.pen.radius,'#f4c367');
  s+=line({x:p.pen.x+d.pen.radius,y:p.pen.y},{x:p.pen.x+29,y:p.pen.y},'#a8cbd2',4)+'<rect x="'+(p.pen.x+26)+'" y="'+(p.pen.y-8)+'" width="6" height="16" fill="#62d7dc"/>'+text('Pen',p.pen.x+22,p.pen.y-23,'#62d7dc',11)+'</g>';
 }
 if(technical){
  s+=text('A '+c.lengthA+' / B '+c.lengthB+' mm h.o.h. · krukken '+c.radiusA+' / '+c.radiusB+' mm',b.x+20,b.y+30,'#62d7dc',12);
  s+=text('BOX '+b.width+' × '+b.height+' × '+d.box.height+' mm · plaat '+b.thickness+' mm MDF · plateau Ø'+2*paper.radius,b.x+10,b.y+b.height+26,'#b5c7d7',10);
  s+=text('Papier Ø'+2*paper.radius+' · tekenzone Ø'+2*paper.safeRadius+' · direct 1:1 · microsteps 1/'+d.motorStepsPerFullStep,b.x+10,b.y+b.height+45,'#b5c7d7',10);
 }
 return s+'</svg>';
}
// Real axial section: holes subtract material in the actual cut plane.
function sectionBody(b,focus){
 const offset=b.x-focus.x,w=b.w||2*b.r,h=b.h,lo=-b.z-h/2;
 if(b.shape==='beam'||b.axis==='x')return '';
 const rect=(x,y,w,h)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'"/>';
 const mask='cut-'+b.id;
 let holes=b.inner?rect(offset-b.inner,lo-.01,2*b.inner,h+.02):'';
 for(const c of b.holes||[]){
  if(c.axis==='x')continue;
  const dy=focus.y-b.y-(c.y||0);if(Math.abs(dy)>=c.r)continue;
  const dx=Math.sqrt(c.r*c.r-dy*dy),z=b.z+(c.z||0),H=c.h||h+2;
  holes+=rect(offset+(c.x||0)-dx,-z-H/2,2*dx,H);
 }
 const color=b.bom==='BASE'||b.bom==='PL'?'#c7ac7e':b.bom==='MOTOR'?'#657a8c':b.bom==='HUB'?'#f4c367':b.bom==='REINF'?'#bac9d4':b.group==='pen'?'#77b4c0':'#c9d6df';
 return '<defs><mask id="'+mask+'" maskUnits="userSpaceOnUse" x="-500" y="-500" width="1000" height="1000"><g fill="white">'+rect(offset-w/2,lo,w,h)+'</g><g fill="black">'+holes+'</g></mask></defs><g fill="'+color+'" stroke="#40576a" stroke-width=".35" mask="url(#'+mask+')">'+rect(offset-w/2,lo,w,h)+'</g>';
}
function detailSVG(sim,kind){
 const g=sim.geometry,p=sim.pose,pen=kind==='pen';
 if(pen&&!p.valid)return '<p>Ongeldige ketensluiting</p>';
 const focus=pen?p.pen:g.paper;
 const parts=window.MotioGeometry.bodies(g,p).filter(b=>pen?b.group==='pen'||b.id.startsWith('endP')||b.id.startsWith('jointP')||b.id.startsWith('armShoulderP'):['BASE','stiffenerC','motorC','motorShaftC','motorBossC','hubC','hubPilotC','platter'].includes(b.id));
 let svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+(pen?'-40 -130 210 125':'-120 -55 300 110')+'"><title>SIMV7 · '+(pen?'bovenliggende penklem':'motor C direct onder bovenplaat')+'</title>';
 for(const b of parts)svg+=sectionBody(b.id==='BASE'?{...b,x:focus.x,w:235,holes:b.holes.map(h=>({...h,x:h.x+b.x-focus.x}))}:b,focus);
 svg+=line({x:0,y:pen?-125:-50},{x:0,y:pen?-10:45},'#62d7dc',.35,'2 2');
 const labels=pen?[[g.pen.clampZ,'M4 handklem boven armen'],[g.pen.clampZ-9,'M3-klem om gladde PLA-penas'],[g.B.rodZ,'B · 6804 + bovenste borging'],[(g.A.rodZ+g.B.rodZ)/2,'Holle PLA Ø19,9/13 + binnenringbus'],[g.A.rodZ,'A · 6804 + onderste borging']]:[[32,'Plateau Ø210 × 6; onderzijde z=20'],[22,'Pololu Ø19/5 × 5; 4× M3×10'],[12,'As 24 ±1 vanaf motorflens'],[5.5,'6 mm MDF + twee gelijmde ribben'],[-7,'Flens rechtstreeks tegen z=0'],[-27,'SY42STH38-1684A · 42,3 × 38']];
 for(const [z,label] of labels)svg+=text(label,pen?28:31,-z,pen?'#c2d6e4':'#b5c7d7',pen?4:4.2);
 return svg+'</svg>';
}
function mountingSVG(sim){
 const g=sim.geometry;
 let svg='<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="170mm" viewBox="0 0 390 225"><rect width="390" height="225" fill="#fff"/><g font-family="Arial" fill="#172d3c"><text x="12" y="15" font-size="9">MOTIO SIMV7 · motorflens direct onder MDF · maten mm</text>';
 for(const [i,key] of ['A','B','C'].entries()){
  const x=60+i*125,d=g[key],z0=115;
  svg+='<g transform="translate('+x+' '+z0+')">';
  for(const b of window.MotioGeometry.bodies(g,sim.pose).filter(b=>['motor'+key,'motorBoss'+key,'motorShaft'+key,'stiffener'+key,'hub'+key,'hubPilot'+key].includes(b.id)))svg+=sectionBody(b,d.pivot);
  svg+='<path d="M-42 0 H-11.25 V-6 H-42 Z M11.25 0 H42 V-6 H11.25 Z" fill="#d4bb91" stroke="#172d3c" stroke-width=".4"/>';
  for(const left of [-17,2.8])svg+='<rect x="'+left+'" y="'+(-(key==='C'?g.paper.z+g.paper.thickness/2:d.crankZ+g.crankHeight/2))+'" width="14.2" height="'+(key==='C'?g.paper.thickness:g.crankHeight)+'" fill="#a4bbcb" stroke="#172d3c" stroke-width=".4"/>';
  if(key==='B')svg+='<rect x="-14" y="-27" width="11.2" height="4" fill="#a4bbcb"/><rect x="2.8" y="-27" width="11.2" height="4" fill="#a4bbcb"/>';
  svg+='<g font-size="5"><text x="-42" y="-63">'+key+' · naaf '+d.hubBottom+'…'+d.hubTop+'</text><text x="-42" y="-53">'+(key==='C'?'Plateau': 'Kruk')+' onderkant z='+d.hubTop+'</text><text x="-42" y="-43">Armlaag '+(d.rodZ??'—')+'</text><text x="-42" y="52">Montagevlak z=0</text></g></g>';
 }
 svg+='<g font-size="5.4"><text x="12" y="184">M3×10 − ring 0,8 − MDF 6 → 3,2 mm draad (motor max. 4,5).</text><text x="12" y="195">Motoras min. 23; alle Pololu-naven volledig 5 mm op de as. Papier boven z=26.</text><text x="12" y="206">PLA-krukken; M8-scharnieren; PLA-penas zonder draad. Fysieke passing en warmte testen.</text></g></g></svg>';
 return svg;
}
function sectionSVG(sim,exploded=false){return detailSVG(sim,'spindle',exploded);}
class PaperRenderer {
 constructor(canvas){this.canvas=canvas;this.ctx=canvas.getContext('2d');this.cache=document.createElement('canvas');this.cacheContext=this.cache.getContext('2d');this.lastTrace=null;this.count=0;}
 render(sim) {
  const paper=sim.geometry.paper;const rect=this.canvas.getBoundingClientRect();if(!rect.width||!rect.height)return;
  const dpr=Math.min(window.devicePixelRatio||1,2),ctx=this.ctx;
  if(this.canvas.width!==Math.round(rect.width*dpr)||this.canvas.height!==Math.round(rect.height*dpr)){this.canvas.width=Math.round(rect.width*dpr);this.canvas.height=Math.round(rect.height*dpr);}
  if(this.lastTrace!==sim.trace||sim.trace.length<this.count||this.cache.width!==paper.width*2||this.cache.height!==paper.height*2){this.cache.width=paper.width*2;this.cache.height=paper.height*2;this.cacheContext.clearRect(0,0,this.cache.width,this.cache.height);this.count=0;this.lastTrace=sim.trace;}
  const cc=this.cacheContext;cc.setTransform(2,0,0,2,0,0);cc.strokeStyle='#233b50';cc.lineWidth=.55;cc.beginPath();
  if(this.count>0){const p=sim.trace[this.count-1];cc.moveTo(p.x+paper.width/2,p.y+paper.height/2);}
  for(let i=this.count;i<sim.trace.length;i++){const p=sim.trace[i];if(p.break||i===0)cc.moveTo(p.x+paper.width/2,p.y+paper.height/2);else cc.lineTo(p.x+paper.width/2,p.y+paper.height/2);}
  cc.stroke();this.count=sim.trace.length;
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,rect.width,rect.height);
  const scale=Math.min((rect.width-32)/paper.width,(rect.height-32)/paper.height),ox=(rect.width-paper.width*scale)/2,oy=(rect.height-paper.height*scale)/2;
  ctx.save();ctx.translate(ox,oy);ctx.scale(scale,scale);ctx.beginPath();ctx.arc(paper.radius,paper.radius,paper.radius,0,TAU);ctx.fillStyle='#f4f0e7';ctx.fill();ctx.clip();
  if(sim.showPreview&&sim.patternPreview.length){ctx.beginPath();for(const [i,p] of sim.patternPreview.entries()){if(i===0)ctx.moveTo(p.x+paper.radius,p.y+paper.radius);else ctx.lineTo(p.x+paper.radius,p.y+paper.radius);}ctx.strokeStyle='#c8b48e';ctx.lineWidth=1/scale;ctx.stroke();}
  ctx.drawImage(this.cache,0,0,paper.width,paper.height);ctx.strokeStyle='#b5a284';ctx.lineWidth=1/scale;ctx.setLineDash([3,4]);ctx.beginPath();ctx.arc(paper.radius,paper.radius,paper.safeRadius,0,TAU);ctx.stroke();ctx.setLineDash([]);
  if(sim.penLocal&&sim.insidePaper){ctx.beginPath();ctx.arc(sim.penLocal.x+paper.width/2,sim.penLocal.y+paper.height/2,3/scale,0,TAU);ctx.fillStyle='#44788c';ctx.fill();}
  ctx.restore();
 }
}
window.MotioRenderers={mechanismSVG,sectionSVG,detailSVG,mountingSVG,PaperRenderer,colors};
})();
'''

# ---------- einde van de samenvatting van de simulatie ----------


# ############################################################
#
#   DEEL 3 · INTERFACE (800 x 600 touchscreen)
#
# ############################################################

PAGINA = r"""<!doctype html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=800,height=600,initial-scale=1,user-scalable=no">
<title>MOTIO</title>
<style>
:root{--bg:#0b1016;--vlak:#121a24;--vlak2:#17212c;--rand:#253241;--tekst:#e8eef4;--grijs:#8fa3b6;--dim:#56677a;
 --cyaan:#5fd4dc;--groen:#5ed39a;--geel:#f2c265;--rood:#ee5a5a;--a:#b9a0ff;--b:#64d8a1;--c:#f4c367}
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}
html,body{width:100%;height:100%;overflow:hidden;background:var(--bg);color:var(--tekst);
 font:16px/1.3 system-ui,"Segoe UI",Roboto,"DejaVu Sans",sans-serif;user-select:none;touch-action:manipulation}
body{display:flex;flex-direction:column}
button{font:inherit;color:inherit;background:var(--vlak2);border:2px solid var(--rand);border-radius:12px;cursor:pointer;touch-action:manipulation}
button:active:not(:disabled){transform:scale(.97);filter:brightness(1.3)}
button:disabled{opacity:.35;cursor:default}
button[aria-pressed=true]{border-color:var(--cyaan);color:var(--cyaan)}
svg{display:block;width:100%;height:100%}
[hidden]{display:none!important}

/* ---------- kopbalk ---------- */
header{flex:none;height:50px;display:flex;align-items:center;gap:8px;padding:0 10px}
.merk{font-size:22px;font-weight:800;letter-spacing:5px;color:var(--cyaan);margin-right:auto}
.pil{height:30px;display:inline-flex;align-items:center;gap:7px;padding:0 12px;border-radius:15px;font-size:13px;font-weight:700;
 background:var(--vlak2);border:1px solid var(--rand);color:var(--grijs);white-space:nowrap}
.pil::before{content:'';width:8px;height:8px;border-radius:50%;background:currentColor}
.pil.ok{color:var(--groen);border-color:#2b6a4c;background:#11291f}
.pil.warn{color:var(--geel);border-color:#6d5726;background:#2b2412}
.pil.bad{color:var(--rood);border-color:#6e2c2c;background:#2c1416}
.pil.bezig{color:var(--cyaan);border-color:#286068;background:#0f2a30}
#knop-exit{height:36px;padding:0 12px;font-size:13px;font-weight:700;color:var(--grijs);border-radius:10px}

/* ---------- midden ---------- */
main{flex:1;min-height:0;display:flex;gap:8px;padding:0 8px}
#links{width:418px;flex:none;position:relative;background:var(--vlak);border:1px solid var(--rand);border-radius:16px;overflow:hidden}
#papier{position:absolute;inset:0;width:100%;height:100%;display:block}
#bak{position:absolute;inset:46px 6px 54px}
.papier-kop{position:absolute;left:12px;right:12px;top:10px;display:flex;align-items:baseline;gap:8px;pointer-events:none}
#patroon-naam{font-weight:800;font-size:15px}
#duur{margin-left:auto;font-size:13px;color:var(--grijs);font-variant-numeric:tabular-nums}
#voortgang{position:absolute;left:12px;right:12px;top:34px;height:5px;border-radius:3px;background:var(--rand);overflow:hidden}
#voortgang i{display:block;height:100%;width:0;background:var(--cyaan);transition:width .3s}
.papier-knoppen{position:absolute;right:8px;bottom:8px;display:flex;gap:6px}
.papier-knoppen button{height:40px;padding:0 12px;font-size:13px;font-weight:700;background:rgba(18,26,36,.92)}

#rechts{flex:1;min-width:0;display:flex;flex-direction:column;background:var(--vlak);border:1px solid var(--rand);border-radius:16px;overflow:hidden}
#tabs{flex:none;display:flex;gap:4px;padding:5px;border-bottom:1px solid var(--rand)}
#tabs button{flex:1;height:42px;border:0;border-radius:10px;background:none;font-weight:700;font-size:14px;color:var(--grijs)}
#tabs button[aria-selected=true]{background:#0f2a33;color:var(--cyaan)}
.tab{flex:1;min-height:0;overflow-y:auto;padding:8px}
.tab::-webkit-scrollbar{width:22px}
.tab::-webkit-scrollbar-track{background:var(--vlak)}
.tab::-webkit-scrollbar-thumb{background:#3b5064;border-radius:11px;border:5px solid var(--vlak);min-height:60px}
.label{font-size:12px;font-weight:700;letter-spacing:.6px;color:var(--grijs);text-transform:uppercase;margin:2px 2px 6px}

/* patronen */
.tempo{display:flex;align-items:center;gap:6px;margin-bottom:8px;background:var(--bg);border-radius:12px;padding:5px 5px 5px 12px}
.tempo span{flex:1;color:var(--grijs);font-size:14px}
.tempo button{width:46px;height:40px;font-size:22px;font-weight:800}
#tempo-waarde{min-width:54px;text-align:center;color:var(--cyaan);font-size:18px}
#patronen{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.patroon{height:134px;padding:6px 6px 7px;display:flex;flex-direction:column;gap:2px;position:relative;text-align:left;min-width:0}
.patroon svg{flex:1;min-height:0}
.patroon b{font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.patroon small{font-size:11px;color:var(--grijs);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.patroon[aria-pressed=true]{border-color:var(--cyaan);background:#0f2a33;color:inherit}
.patroon[aria-pressed=true]::after{content:'✓';position:absolute;top:6px;right:6px;width:24px;height:24px;border-radius:50%;
 background:var(--cyaan);color:#05252b;font-weight:900;font-size:14px;display:flex;align-items:center;justify-content:center}

/* woord */
#tab-woord{display:flex;flex-direction:column;gap:6px;overflow:hidden}
.woord-rij{display:flex;gap:6px;flex:none}
#woord-tekst{flex:1;min-width:0;height:48px;display:flex;align-items:center;padding:0 12px;font-size:26px;font-weight:800;
 letter-spacing:4px;background:var(--bg);border:2px solid var(--rand);border-radius:12px}
#woord-tekst:empty::before{content:'Typ een woord';font-size:15px;font-weight:400;letter-spacing:0;color:var(--dim)}
#woord-gebruik{width:100px;font-weight:800;background:#0f2a33;border-color:var(--cyaan);color:var(--cyaan)}
#woord-voorbeeld{flex:1;min-height:40px;background:var(--bg);border-radius:12px;padding:3px}
#toetsen{flex:none;display:grid;grid-template-columns:repeat(9,1fr);gap:4px}
#toetsen button{height:42px;padding:0;font-size:17px;font-weight:700;border-radius:9px}
#toetsen .wis{grid-column:span 1;color:var(--geel)}

/* motoren testen: start het losse testprogramma (code 9999) */
.test-doos{width:470px}
.blok{display:flex;align-items:center;gap:10px;text-align:left;background:#2b2412;border:1px solid #6d5726;color:var(--geel);border-radius:12px;padding:8px 8px 8px 12px;font-size:14px;line-height:1.35}
.blok b{color:#fff}.blok span{flex:1}
#test-uitzetten{height:42px;padding:0 14px;font-weight:800;background:#2b2412;border-color:var(--geel);color:var(--geel)}
#test-bezig{font-size:16px;color:var(--cyaan)}#test-bezig b{color:var(--cyaan)}
#test-start{height:64px;font-size:18px;font-weight:900;background:#123326;border:3px solid var(--groen);color:var(--groen)}
#test-sluit{height:48px;font-weight:700}

/* zelf maken */
#tab-zelf{display:flex;flex-direction:column;gap:8px}
.zelf-info{display:flex;flex-direction:column;gap:2px;padding:2px 4px}
.zelf-info b{font-size:17px}
.zelf-info small{font-size:13px;color:var(--grijs)}
.zelf-rij{display:flex;align-items:center;gap:8px;background:var(--bg);border-radius:12px;padding:6px 6px 6px 12px}
.zelf-rij>span{width:72px;flex:none;font-size:14px;font-weight:700;color:var(--grijs)}
.zelf-rij .keuze,.zelf-rij .teller{flex:1}
.zelf-rij .keuze button{height:46px;font-size:15px}
.teller{display:flex;align-items:center;gap:6px}
.teller button{width:70px;height:46px;font-size:24px;font-weight:800}
.teller b{flex:1;text-align:center;font-size:24px;color:var(--cyaan)}

/* machine */
#tab-machine{display:flex;flex-direction:column;gap:8px}
.kaart{background:var(--bg);border-radius:12px;padding:10px 12px}
#live{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
.motor{background:var(--vlak2);border-radius:10px;padding:8px 10px;font-size:13px;color:var(--grijs);font-variant-numeric:tabular-nums}
.motor strong{display:block;font-size:13px}
.motor b{display:block;font-size:19px;color:var(--tekst)}
.motor.a strong{color:var(--a)}.motor.b strong{color:var(--b)}.motor.c strong{color:var(--c)}
#home-tekst{font-size:13px;line-height:1.45;color:var(--grijs)}
#home-tekst strong{color:var(--tekst)}
#home-staat{display:inline-block;margin-bottom:4px;font-weight:800;font-size:14px}
#home-staat.ok{color:var(--groen)}#home-staat.nee{color:var(--geel)}
.breed{width:100%;height:52px;font-weight:800;font-size:14px;background:#0f2a33;border-color:var(--cyaan);color:var(--cyaan)}
#pen{font-size:12px;color:var(--grijs);text-align:center}

/* ---------- melding en knoppen ---------- */
#bericht{flex:none;height:34px;margin:6px 8px;display:flex;align-items:center;gap:10px;padding:0 12px;border-radius:10px;
 background:var(--vlak);font-size:14px;color:var(--grijs);white-space:nowrap;overflow:hidden}
#bericht i{flex:none;width:20px;height:20px;border-radius:50%;display:flex;align-items:center;justify-content:center;
 font-style:normal;font-weight:900;font-size:13px;background:#0f2a33;color:var(--cyaan)}
#bericht span{overflow:hidden;text-overflow:ellipsis}
#bericht.fout{background:#2c1416;color:#ffc0c0}
#bericht.fout i{background:var(--rood);color:#fff}
#knoppen{flex:none;height:86px;display:flex;gap:8px;padding:0 8px 8px}
#knoppen button{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;
 font-weight:800;font-size:13px;letter-spacing:.6px}
#knoppen b{font-size:24px;line-height:1}
#knop-start{flex:2.2!important;flex-direction:row!important;gap:12px!important;font-size:24px!important;
 background:#123326;border-color:var(--groen)!important;color:var(--groen)}
#knop-start b{font-size:28px}
#noodstop{flex:1.6!important;flex-direction:row!important;gap:10px!important;font-size:22px!important;
 background:#4a1519;border:3px solid var(--rood)!important;color:#fff}
#knoppen button:disabled{opacity:1;background:#0f151c!important;border-color:#1b2530!important;color:#3b4855!important;box-shadow:none;animation:none}
#knoppen .volgende{border-color:var(--cyaan)!important;color:var(--cyaan)!important;background:#0f2e37!important;animation:puls 1.8s ease-in-out infinite}
@keyframes puls{0%,100%{box-shadow:0 0 0 0 rgba(95,212,220,.45)}50%{box-shadow:0 0 0 6px rgba(95,212,220,0)}}

/* ---------- vensters ---------- */
.scherm{position:fixed;inset:0;background:rgba(5,8,12,.94);display:flex;align-items:center;justify-content:center;z-index:5}
.doos{width:420px;display:flex;flex-direction:column;gap:12px;text-align:center;background:var(--vlak);border:1px solid var(--rand);border-radius:18px;padding:20px}
.doos h2{font-size:21px}
.doos p{color:var(--grijs);line-height:1.5;font-size:15px}
.home-doos{width:772px;height:560px;max-width:calc(100% - 16px);max-height:calc(100% - 16px);display:flex;gap:14px;background:var(--vlak);border:1px solid var(--rand);border-radius:18px;padding:14px}
#home-beeld{flex:0 1 430px;min-width:0;display:flex;align-items:center;background:var(--bg);border-radius:14px;padding:6px}
#home-beeld svg{max-height:100%}
.home-tekst{flex:1 1 300px;min-width:0;min-height:0;overflow:hidden;display:flex;flex-direction:column;gap:12px;padding:6px 2px 0}
.home-tekst h2{font-size:22px;line-height:1.15}
.checklist{list-style:none;display:flex;flex-direction:column;gap:10px}
.checklist li{display:flex;gap:10px;align-items:flex-start;font-size:15px;line-height:1.35;color:var(--grijs)}
.checklist li b{color:var(--tekst)}
.checklist i{flex:none;width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-style:normal;font-weight:900;font-size:15px;color:#081015}
.c-pen i{background:var(--cyaan)}.c-rood i{background:var(--rood)}.c-kruk i{background:linear-gradient(135deg,var(--a) 50%,var(--b) 50%)}
.checklist .ka{color:var(--a)}.checklist .kb{color:var(--b)}
.tip{font-size:13px;color:var(--dim);line-height:1.4}
#home-ja{margin-top:auto;height:68px;font-size:18px;font-weight:900;background:#123326;border:3px solid var(--groen);color:var(--groen)}
#home-nee{height:48px;flex:none;font-weight:700}
#home-ja{flex:none}
.doos{max-height:calc(100% - 16px);overflow:auto}
/* lage schermen (bv. 800 x 480 of met browserbalk): alles compacter, knoppen blijven zichtbaar */
@media (max-height:560px){
 .home-doos{padding:10px;gap:10px}
 .home-tekst{gap:8px}
 .home-tekst h2{font-size:18px}
 .checklist{gap:6px}.checklist li{font-size:13px}.checklist i{width:24px;height:24px;font-size:13px}
 .tip{display:none}
 #home-ja{height:56px;font-size:16px}#home-nee{height:42px}
 .doos{padding:14px;gap:8px}#exit-code{height:40px;line-height:40px}#cijfers button{height:42px}#exit-ok{height:46px}
 .test-paneel{inset:6px;padding:10px;gap:6px}
 .keuze button{height:44px}#test-stop{height:54px}.test-voet button{height:40px}
}
.waarschuwing{width:440px}
.waarschuwing .teken{align-self:center;width:56px;height:56px;border-radius:50%;background:var(--geel);color:#2b2412;
 font-size:34px;font-weight:900;display:flex;align-items:center;justify-content:center}
.waarschuwing p b{color:var(--tekst)}
#stop-nee{height:60px;font-size:17px;font-weight:800;background:#123326;border:3px solid var(--groen);color:var(--groen)}
#stop-ja{height:50px;font-weight:800;background:#2b2412;border-color:var(--geel);color:var(--geel)}
#exit-scherm .doos{width:320px}
#exit-code{height:48px;font-size:30px;letter-spacing:10px;background:var(--bg);border-radius:12px;line-height:48px}
#exit-melding{height:18px;color:var(--rood);font-size:13px}
#cijfers{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
#cijfers button{height:52px;font-size:24px;font-weight:700}
#exit-ok{height:52px;font-weight:800;background:#4a1519;border-color:var(--rood)}
</style>
</head>
<body>
<header>
 <div class="merk">MOTIO</div>
 <span id="verbinding" class="pil bad">GEEN VERBINDING</span>
 <span id="status" class="pil">UIT</span>
 <button id="knop-exit">Afsluiten</button>
</header>

<main>
 <section id="links">
  <canvas id="papier"></canvas>
  <div id="bak" hidden></div>
  <div class="papier-kop"><span id="patroon-naam"></span><span id="duur"></span></div>
  <div id="voortgang" hidden><i id="voortgang-balk"></i></div>
  <div class="papier-knoppen">
   <button id="knop-voorbeeld" aria-pressed="true">Voorbeeld</button>
   <button id="knop-bak" aria-pressed="false">Bovenaanzicht</button>
  </div>
 </section>

 <section id="rechts">
  <nav id="tabs">
   <button data-tab="patronen" aria-selected="true">Patronen</button>
   <button data-tab="woord" aria-selected="false">Woord</button>
   <button data-tab="zelf" aria-selected="false">Zelf maken</button>
   <button data-tab="machine" aria-selected="false">Machine</button>
  </nav>

  <div id="tab-patronen" class="tab">
   <div class="tempo"><span>Tempo</span><button id="tempo-min">−</button><b id="tempo-waarde"></b><button id="tempo-plus">+</button></div>
   <div id="patronen"></div>
  </div>

  <div id="tab-woord" class="tab" hidden>
   <div class="woord-rij"><div id="woord-tekst"></div><button id="woord-gebruik">Gebruik</button></div>
   <div id="woord-voorbeeld"></div>
   <div id="toetsen"></div>
  </div>

  <div id="tab-zelf" class="tab" hidden>
   <div class="zelf-info"><b>Maak je eigen patroon</b><small id="zelf-uitleg">Je ziet het meteen op het papier</small></div>
   <div class="zelf-rij"><span>Blaadjes</span>
    <div class="teller"><button id="zelf-min">−</button><b id="zelf-aantal"></b><button id="zelf-plus">+</button></div></div>
   <div class="zelf-rij"><span>Grootte</span><div class="keuze" data-zet="grootte">
    <button data-v="klein">Klein</button><button data-v="middel">Middel</button><button data-v="groot">Groot</button></div></div>
   <div class="zelf-rij"><span>Midden</span><div class="keuze" data-zet="midden">
    <button data-v="open">Open</button><button data-v="dicht">Dicht</button></div></div>
   <div class="zelf-rij"><span>Verweven</span><div class="keuze" data-zet="verweven">
    <button data-v="nee">Nee</button><button data-v="ja">Ja</button></div></div>
  </div>

  <div id="tab-machine" class="tab" hidden>
   <div class="kaart"><div class="label">Motoren</div><div id="live"></div></div>
   <div class="kaart">
    <div class="label">Vaste home</div>
    <span id="home-staat"></span>
    <div id="home-tekst">Pen precies in het <strong>midden van het papier</strong> (cyaan ring), plateau-markering op
     <strong>0°</strong>. Zet de machine <strong>met de hand</strong> in home terwijl ze UIT staat en bevestig bij AAN.
     Staat de pen na HOME niet op de markering, dan zijn er stappen verloren.</div>
   </div>
   <button id="knop-kruis" class="breed">Testpatroon · kruis van 4 lijnen (90 mm)</button>
   <div id="pen"></div>
  </div>
 </section>
</main>

<div id="bericht"><i id="bericht-ikoon">i</i><span id="bericht-tekst"></span></div>

<footer id="knoppen">
 <button id="knop-aan"><b>⏻</b><span>AAN</span></button>
 <button id="knop-start"><b>▶</b><span>START</span></button>
 <button id="knop-pauze"><b>❚❚</b><span>PAUZE</span></button>
 <button id="knop-home"><b>⌂</b><span>HOME</span></button>
 <button id="knop-wis"><b>⌫</b><span>WIS</span></button>
 <button id="noodstop"><b>■</b><span>STOP</span></button>
</footer>

<div id="home-scherm" class="scherm" hidden>
 <div class="home-doos">
  <div id="home-beeld"></div>
  <div class="home-tekst">
   <h2>Zet MOTIO in de startpositie</h2>
   <ol class="checklist">
    <li class="c-pen"><i>1</i><span><b>Pen</b> precies in het <b>midden</b> van het papier</span></li>
    <li class="c-rood"><i>2</i><span><b>Rode markering</b> van het plateau op <b>0°</b></span></li>
    <li class="c-kruk"><i>3</i><span>Krukken <b class="ka">A</b> en <b class="kb">B</b> staan zoals op de tekening</span></li>
   </ol>
   <p class="tip">Zolang MOTIO uit staat, draaien de krukken en het plateau vrij met de hand.</p>
   <button id="home-ja">✓ Staat goed · MOTOREN AAN</button>
   <button id="home-nee">Nog niet</button>
  </div>
 </div>
</div>

<div id="stop-scherm" class="scherm" hidden>
 <div class="doos waarschuwing">
  <div class="teken">!</div>
  <h2>Tekening stoppen?</h2>
  <p>De tekening is nog niet klaar. Ga je nu naar <b>HOME</b>, dan kan je deze tekening <b>niet meer verder zetten</b>.
   START begint daarna opnieuw vanaf het begin.</p>
  <button id="stop-nee">Nee, verder tekenen</button>
  <button id="stop-ja">Ja, stoppen en naar HOME</button>
 </div>
</div>

<div id="test-scherm" class="scherm" hidden>
 <div class="doos test-doos">
  <h2>Motoren testen</h2>
  <div id="test-slot" class="blok"><span id="test-slot-tekst"></span><button id="test-uitzetten">MOTIO uitzetten</button></div>
  <p id="test-uitleg">Dit start het <b>testprogramma</b> voor de motoren. Zolang het open is, geeft MOTIO de motoren vrij.
   Sluit het testprogramma met <b>Afsluiten</b> om hier terug te komen.</p>
  <p id="test-bezig" hidden><b>Het testprogramma wordt geopend…</b><br>Druk daar op <b>Afsluiten</b> om terug te keren naar MOTIO.</p>
  <button id="test-start">▶ Start testprogramma</button>
  <button id="test-sluit">Annuleren</button>
 </div>
</div>

<div id="exit-scherm" class="scherm" hidden>
 <div class="doos">
  <h2>Afsluiten</h2>
  <p>Typ de code</p>
  <div id="exit-code"></div>
  <div id="exit-melding"></div>
  <div id="cijfers"></div>
  <button id="exit-ok">AFSLUITEN</button>
 </div>
</div>

<script>
%SIMULATIE%
</script>
<script>
(function(){
'use strict';
const $=id=>document.getElementById(id);
const AXES=['A','B','C'],TAU=Math.PI*2;
const P=window.MotioPatterns;
const KAL=%KALIBRATIE%;          // maten van de echte machine (motio_kalibratie.json)
let SNELHEID=%SNELHEID%;          // tempo t.o.v. de simulator
const HARDWARE=%PULS_CONFIG%;
const rpm=r=>r*SNELHEID;
// Grenzen voor de simulator: tempo k, maar nooit boven wat elke motor zonder trillen aankan
// (MOTOR_GRENZEN in de Python-code, met 10 % marge voor de regeling).
function snelGrenzen(k){const D=window.MotioGeometry.DEFAULT_CONFIG,G=HARDWARE.grenzen,M=.9,RS=TAU/60;
 const maxRPM=HARDWARE.max_doel_freq*60/Math.max(...Object.values(HARDWARE.stappen_per_omw));
 return {maxRPM:Math.min(D.maxRPM*k,maxRPM,M*Math.min(G.A.rpm,G.B.rpm)),
  maxPaperRPM:Math.min(D.maxPaperRPM*k,maxRPM,M*G.C.rpm),maxPenSpeed:D.maxPenSpeed*k,
  acceleration:Math.min(D.acceleration*k*k,M*Math.min(G.A.acc,G.B.acc)*RS),
  paperAcceleration:Math.min(D.paperAcceleration*k*k,M*G.C.acc*RS),maxPenAcceleration:D.maxPenAcceleration*k*k};}
const SNEL={...snelGrenzen(SNELHEID),...(D=>({rpmA:D.rpmA*SNELHEID,rpmB:D.rpmB*SNELHEID,rpmC:D.rpmC*SNELHEID}))(window.MotioGeometry.DEFAULT_CONFIG)};
let sim;
try{sim=new window.MotioSimulation.Simulation({...window.MotioGeometry.DEFAULT_CONFIG,...KAL,...SNEL});}
catch(e){sim=new window.MotioSimulation.Simulation({...window.MotioGeometry.DEFAULT_CONFIG,...SNEL});}
const paper=new window.MotioRenderers.PaperRenderer($('papier'));
const STATUS={'POWER OFF':'UIT',INTERLOCK:'GESTOPT',HOMING:'NAAR HOME','NOT HOMED':'KLAAR VOOR START',
 BRAKING:'AFREMMEN',RUNNING:'TEKENT',PAUSED:'GEPAUZEERD',HOMED:'OP STARTPUNT',COMPLETE:'KLAAR ✓'};
let pi=null,piFout='',bezig=false,afgesloten=false,geenAntwoordSinds=0,piTijd=0,laatsteZend=0;
let stopBezig=false,stopGeneratie=0,hervatNodig=false;
let woord=sim.config.wordText||'MOTIO';
let tempo=1,starten=0,uitzetten=0;
let rekenTijd=performance.now()/1000;   // wanneer de simulator de huidige stand berekende

// ---------- vaste home: pen in het midden van het papier, plateau op 0° ----------
const D=window.MotioGeometry.DEFAULT_CONFIG;
let HOME_PEN,VASTE_HOME;
function berekenHome(cfg){
 const g=window.MotioGeometry.build(cfg);
 const pen={x:g.paper.x,y:g.paper.y};
 const ik=window.MotioKinematics.inverse(cfg,pen,window.MotioKinematics.solve(cfg,{A:D.phaseA*Math.PI/180,B:D.phaseB*Math.PI/180,C:0}),true);
 if(!ik.valid)return false;
 HOME_PEN=pen;VASTE_HOME={A:ik.q.A,B:ik.q.B,C:0};return true;
}
berekenHome(sim.config);
const hoekVerschil=v=>Math.abs((((v+Math.PI)%TAU)+TAU)%TAU-Math.PI);
const inHome=()=>AXES.every(k=>hoekVerschil(sim.q[k]-VASTE_HOME[k])<1e-3);
function zetInHome(){sim.q={...VASTE_HOME};sim.setPose(window.MotioMechanics.inspect(sim.config,sim.q));}

// ---------- verbinding met de motoren (elke 40 ms) ----------
const motorHoek=k=>sim.geometry[k].motorSign*sim.geometry[k].ratio*sim.q[k];
const motorSnelheid=k=>sim.geometry[k].motorSign*sim.geometry[k].ratio*sim.velocity[k];
function uit(reden){starten=0;uitzetten=0;sim.trip(reden);sim.powered=false;
 sim.message=reden+' · zet de pen met de hand in het midden en druk AAN';}
async function zend(){
 if(bezig||afgesloten||stopBezig)return;
 // tijdens een rit speelt de Pi zelf af: dan maar 5 keer per seconde vragen hoe het gaat,
 // zodat de Pi al zijn aandacht aan de motoren kan geven
 if(rit&&performance.now()-laatsteZend<200)return;
 laatsteZend=performance.now();bezig=true;
 const generatie=stopGeneratie;
 const assen={};for(const k of AXES)assen[k]=[motorHoek(k),motorSnelheid(k)*tempo];
 try{
  const res=await fetch('/api/motoren',{method:'POST',signal:AbortSignal.timeout(1000),headers:{'Content-Type':'application/json'},
   body:JSON.stringify({aan:sim.powered,assen,t:rekenTijd,sync:false,hervat:hervatNodig?pi?.stop_nummer:null})});
  if(generatie!==stopGeneratie)return;
  if(!res.ok)throw Error('HTTP '+res.status);
  const antwoord=await res.json();
  if(generatie!==stopGeneratie)return;
  pi=antwoord;piFout='';geenAntwoordSinds=0;piTijd=performance.now();
  if(!pi.vasthouden)hervatNodig=false;
  if(pi.fout&&sim.powered)uit(pi.fout);
 }catch(e){
  if(generatie!==stopGeneratie)return;
  // één trage of gemiste beurt is geen probleem (het scherm kan even druk zijn met rekenen);
  // pas als de Pi een hele tijd niet antwoordt, is de verbinding echt weg
  const nu=performance.now();if(!geenAntwoordSinds)geenAntwoordSinds=nu;
  if(nu-geenAntwoordSinds<3000)return;          // de Pi bewaakt zelf: stopt als er tijdens een beweging niets komt
  pi=null;piFout='Geen verbinding met de motoren · start het programma op de Pi opnieuw';
  if(sim.powered)uit('Verbinding met de motoren verloren');
 }finally{bezig=false;}
}
setInterval(zend,40);

// ---------- patroon kiezen ----------
function kies(config){
 if(sim.running||sim.homing||sim.stopping)return 'Pauzeer eerst de tekening';
 if(rit)annuleerRit();                          // gepauzeerde rit loslaten
 const q={...sim.q},powered=sim.powered;
 try{sim.configure(config);}catch(e){return e.message;}
 sim.powered=powered;sim.q=q;sim.setPose(window.MotioMechanics.inspect(sim.config,q));
 sim.message=naam()+' staat klaar · druk '+(powered?'START':'AAN en daarna START');
 if(Math.abs(sim.config.rpmC)<Math.abs(config.rpmC)-1e-6)sim.message+=' · tempo begrensd door de motoren';
 tekenPatronen();vorigPapier='';return '';   // papier altijd opnieuw tekenen
}
const naam=()=>sim.pattern?(sim.pattern.id==='word'?sim.config.wordText:sim.pattern.name):'Geen patroon';
function tekenPatronen(){
 const vak=$('patronen');vak.innerHTML='';
 for(const p of P.list){
  const b=document.createElement('button');b.className='patroon';
  b.setAttribute('aria-pressed',String(sim.pattern?.id===p.id));
  b.innerHTML=P.svg(sim.geometry,P.preview(sim.config,p),p.name)+'<b>'+p.name+'</b><small>'+p.detail+'</small>';
  b.onclick=()=>{const fout=kies({...sim.config,patternId:p.id,rpmC:-rpm(p.rpm)});if(fout)sim.message=fout;};
  vak.append(b);
 }
}

// ---------- tempo (alleen vóór of na een tekening) ----------
const toonTempo=()=>{$('tempo-waarde').textContent='× '+String(+SNELHEID.toFixed(2)).replace('.',',');};
function zetTempo(nieuw){
 nieuw=Math.round(Math.min(4,Math.max(.5,nieuw))*4)/4;const oud=SNELHEID;
 if(nieuw===oud)return;
 if(sim.running||sim.homing||sim.stopping){sim.message='Pauzeer of stop eerst de tekening';return;}
 if(sim.time&&!sim.patternComplete){sim.message='Tempo wijzigen kan alleen vóór de tekening (of na WIS)';return;}
 const f=nieuw/oud,c=sim.config;SNELHEID=nieuw;
 const fout=kies({...c,...snelGrenzen(nieuw),rpmA:c.rpmA*f,rpmB:c.rpmB*f,rpmC:c.rpmC*f});
 if(fout){SNELHEID=oud;sim.message='Tempo niet gewijzigd: '+fout;}
 else sim.message='Tempo × '+String(nieuw).replace('.',',')+' · '+naam()+' duurt ≈ '+mmss(duur());
 toonTempo();
}
$('tempo-min').onclick=()=>zetTempo(SNELHEID-.25);
$('tempo-plus').onclick=()=>zetTempo(SNELHEID+.25);
toonTempo();

// ---------- eigen woord ----------
function tekenWoord(){
 $('woord-tekst').textContent=woord;$('woord-gebruik').disabled=!woord;
 $('woord-voorbeeld').innerHTML=woord?P.svg(sim.geometry,P.preview({...sim.config,wordText:woord},P.get('word')),woord):'';
}
for(const t of [...'ABCDEFGHIJKLMNOPQRSTUVWXYZ','⌫']){
 const b=document.createElement('button');b.textContent=t;if(t==='⌫')b.className='wis';
 b.onclick=()=>{woord=t==='⌫'?woord.slice(0,-1):(woord+t).slice(0,8);tekenWoord();};
 $('toetsen').append(b);
}
$('woord-gebruik').onclick=()=>{
 const fout=kies({...sim.config,patternId:'word',wordText:woord,rpmC:-rpm(P.get('word').rpm)});
 if(fout)sim.message=fout;
};

// ---------- motoren testen: het losse testprogramma (Afsluiten → code 9999) ----------
// MOTIO geeft de pinnen vrij, start motio_drivertest.py en neemt de motoren terug zodra
// je het testprogramma sluit. MOTIO moet daarvoor UIT staan.
let serviceGestart=false,serviceWacht=0;
async function startTest(){
 try{
  const res=await fetch('/api/servicetest',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  const a=await res.json();
  if(!a.ok){sim.message=a.fout;toonTest();return;}
  serviceGestart=true;serviceWacht=a.nummer;
  sim.message='Testprogramma gestart · sluit het met Afsluiten om terug te keren';
 }catch(e){sim.message='Geen verbinding met de server';}
 toonTest();
}
$('test-start').onclick=startTest;
$('test-sluit').onclick=()=>{$('test-scherm').hidden=true;};
$('test-uitzetten').onclick=()=>{if(sim.powered){uitzetten=1;starten=0;sim.message='Afremmen, daarna uit…';}};
function toonTest(){
 const loopt=!!pi?.servicetest,vrij=!!pi&&!sim.powered;
 if(serviceGestart&&serviceWacht&&(pi?.serviceklaar||0)>=serviceWacht){   // testprogramma is afgesloten
  serviceGestart=false;serviceWacht=0;$('test-scherm').hidden=true;
  sim.message=pi?.servicemelding||'Testprogramma gesloten · MOTIO heeft de motoren weer';return;
 }
 const bezigNu=loopt||serviceGestart;
 $('test-slot').hidden=vrij||bezigNu;
 $('test-slot-tekst').innerHTML=!pi?'Geen verbinding met de motoren.':'MOTIO staat <b>AAN</b>. Zet MOTIO eerst <b>UIT</b>.';
 $('test-uitzetten').hidden=!pi||!sim.powered;
 $('test-uitleg').hidden=bezigNu;$('test-bezig').hidden=!bezigNu;
 $('test-start').hidden=bezigNu;$('test-start').disabled=!vrij;
 $('test-sluit').hidden=bezigNu;
}

// ---------- zelf een patroon maken: een paar grote keuzes, meteen een voorbeeld ----------
// De pen blijft op de veilige tekenroute (heen en weer tussen binnen en buiten) terwijl
// het papier draait, dus een eigen patroon kan nooit tegen de bak lopen. Het tempo
// wordt bij Gebruik vanzelf begrensd tot wat de motoren veilig aankunnen.
const zelf={aantal:5,grootte:'groot',midden:'open',verweven:'nee'};
const BUITEN={klein:55,middel:75,groot:90};
function zelfProfiel(){
 const R=sim.geometry.paper.safeRadius,buiten=BUITEN[zelf.grootte];
 const binnen=zelf.midden==='open'?buiten*.45:8;
 const rondes=zelf.verweven==='ja'?5:1;
 return {name:'Mijn patroon',detail:zelf.aantal+' blaadjes'+(rondes>1?' · verweven':''),
  min:binnen/R,max:buiten/R,frequency:zelf.aantal+(rondes>1?1/rondes:0),turns:rondes,rpm:3};
}
let zelfTimer=0;
function tekenZelf(toepassen=true){
 $('zelf-aantal').textContent=zelf.aantal;
 for(const g of document.querySelectorAll('#tab-zelf .keuze'))
  for(const b of g.querySelectorAll('button'))b.setAttribute('aria-pressed',String(zelf[g.dataset.zet]===b.dataset.v));
 if(!toepassen)return;
 clearTimeout(zelfTimer);zelfTimer=setTimeout(()=>{   // meteen op het grote papier
  P.setEigen(zelfProfiel());
  const fout=kies({...sim.config,patternId:'eigen',rpmC:-rpm(3)});
  $('zelf-uitleg').textContent=fout?fout:'Staat links op het papier · duurt ≈ '+mmss(duur());
  sim.message=fout||'Mijn patroon staat klaar · druk '+(sim.powered?'START':'AAN en daarna START');
 },120);
}
// Tabblad openen toont je patroon meteen, behalve als er een tekening bezig of gepauzeerd is.
const magZelfTonen=()=>!sim.running&&!sim.homing&&!sim.stopping&&!(sim.time>0&&!sim.patternComplete);
$('zelf-min').onclick=()=>{zelf.aantal=Math.max(2,zelf.aantal-1);tekenZelf();};
$('zelf-plus').onclick=()=>{zelf.aantal=Math.min(12,zelf.aantal+1);tekenZelf();};
for(const g of document.querySelectorAll('#tab-zelf .keuze'))
 for(const b of g.querySelectorAll('button'))b.onclick=()=>{zelf[g.dataset.zet]=b.dataset.v;tekenZelf();};

// ---------- testpatroon ----------
$('knop-kruis').onclick=()=>{
 const fout=kies({...sim.config,patternId:'kruis',rpmC:-rpm(2)});
 sim.message=fout||'Testpatroon klaar: + met 4 lijnen van 90 mm · druk '+(sim.powered?'START':'AAN en daarna START');
};

// ---------- AAN ----------
$('knop-aan').onclick=()=>{
 starten=0;
 if(!sim.powered){if(pi){$('home-beeld').innerHTML=homeSVG(sim);$('home-scherm').hidden=false;}}
 else{uitzetten=1;sim.message='Afremmen, daarna uit…';}
};
$('home-ja').onclick=async()=>{
 $('home-scherm').hidden=true;
 if(sim.powered||!pi)return;
 zetInHome();sim.power();
 sim.message='Motoren aan · kies een patroon en druk START';
};
$('home-nee').onclick=()=>{
 $('home-scherm').hidden=true;
 sim.message='Draai de krukken met de hand tot de pen in het midden staat · druk dan AAN';
};
// HOME midden in een tekening (gepauzeerd of gestopt): eerst waarschuwen, want de tekening gaat verloren.
// ---------- ritten: de Pi speelt de beweging zelf af (zoals het testprogramma) ----------
// Bij START en HOME rekent het scherm de hele beweging vooraf uit: een tabel met de hoek
// van elke motor, om de 20 ms. De Pi speelt die tabel af met zijn eigen klok, dus een druk
// scherm kan de motoren niet meer laten haperen. Het scherm volgt daarna wat de Pi doet.
const RIT_DT=.02;
let rit=null,ritBezig=false,ritId=0,homeNodig=false,uitPauze=false;
const fac=k=>sim.geometry[k].motorSign*sim.geometry[k].ratio;
function qUitTabel(r,t){
 const n=r.tabel.length-1,x=Math.max(0,Math.min(n,t/r.dt)),i=Math.min(Math.floor(x),Math.max(0,n-1)),f=x-i;
 const a=r.tabel[i],b=r.tabel[Math.min(n,i+1)],q={};
 AXES.forEach((k,j)=>{q[k]=(a[j]+(b[j]-a[j])*f)/fac(k);});
 return q;
}
function zetStand(q,spoor){                    // pen tonen waar de motoren nu zijn
 sim.q={...q};sim.velocity={A:0,B:0,C:0};
 const pose=window.MotioKinematics.solve(sim.config,sim.q);
 if(!pose.valid)return;
 pose.safe=true;sim.setPose(pose);
 if(spoor)sim.recordTrace();
}
async function ritPost(data){
 const res=await fetch('/api/rit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 if(!res.ok)throw Error('HTTP '+res.status);
 return res.json();
}
function maakHomeRit(doel){                     // doel: vaste home, of null = startpunt van het patroon
 sim.home(doel);                                // controleert het hele pad vooraf, zoals altijd
 if(!sim.homing)return null;
 const D=sim.homeDuration,n=Math.max(1,Math.ceil(D/RIT_DT)),tabel=[];
 for(let i=0;i<=n;i++){
  const t=i/n,s=t*t*t*(10+t*(-15+6*t));
  tabel.push(AXES.map(k=>+(fac(k)*(sim.homeStart[k]+(sim.homeTarget[k]-sim.homeStart[k])*s)).toFixed(6)));
 }
 return {soort:'home',vast:!!doel,dt:D/n,tabel,duur:D};
}
function maakPatroonRit(){
 const cfg=sim.config,p=sim.pattern,g=sim.geometry,duur=P.timing(cfg,p,0).duration;
 const n=Math.max(1,Math.ceil(duur/RIT_DT)),dt=duur/n,tabel=[],C0=sim.q.C;
 let vorig=sim.pose;
 for(let i=0;i<=n;i++){
  const nx=P.pose(cfg,p,P.timing(cfg,p,i*dt).phase,vorig);
  if(!nx.valid)return {fout:'Patroonstand onbereikbaar: '+nx.reason};
  vorig=nx.pose;
  const q={...nx.q,C:C0+nx.paperDelta};
  if(!window.MotioPaper.inside(window.MotioPaper.machineToPaper(nx.pose.pen,q.C,g),g,g.paper.margin))
   return {fout:'Patroon verlaat de veilige tekencirkel'};
  tabel.push(AXES.map(k=>+(fac(k)*q[k]).toFixed(6)));
 }
 return {soort:'patroon',dt,tabel,duur};
}
async function startRit(r){
 if(!r||r.fout){if(r?.fout)sim.message=r.fout;sim.homing=false;return false;}
 ritBezig=true;r.id=++ritId;
 try{
  const a=await ritPost({id:r.id,dt:r.dt,tabel:r.tabel});
  if(!a.ok){sim.message=a.fout;sim.homing=false;return false;}
  rit=r;return true;
 }catch(e){sim.message='Geen verbinding met de motoren';sim.homing=false;return false;}
 finally{ritBezig=false;}
}
function ritVolgen(){                           // elk beeld: tonen wat de Pi afspeelt
 if(!rit)return;
 const s=pi?.rit;
 if(!s||s.id!==rit.id)return;
 // tussen twee antwoorden van de Pi zelf doorrekenen, zodat de pen vloeiend blijft bewegen
 const t=s.klaar?s.t:Math.min(rit.duur,s.t+s.rate*(performance.now()-piTijd)/1000);
 zetStand(qUitTabel(rit,t),true);
 if(rit.soort==='patroon'){
  sim.patternTime=t;sim.time=Math.max(sim.time,t,.001);
  sim.running=!s.klaar&&(s.rate>0||s.doel_rate>0);
  sim.stopping=sim.running&&s.doel_rate===0;
  if(!sim.running&&!s.klaar)sim.message='Gepauzeerd · START tekent verder';
 }
 if(s.klaar)ritKlaar();
}
async function ritKlaar(){
 const r=rit;rit=null;
 zetStand(qUitTabel(r,r.duur),true);
 try{await ritPost({actie:'los'});}catch(e){}
 if(r.soort==='home'){
  sim.homing=false;sim.homingFixed=false;
  if(r.vast){sim.homed=false;sim.message='In vaste home';}
  else{sim.homed=true;sim.time=0;sim.patternTime=0;sim.patternComplete=false;sim.patternCOrigin=sim.q.C;sim.message='Op het startpunt';}
  if(starten===2)starten=1;
 }else{
  sim.recordTrace(true);sim.halt();sim.patternComplete=true;sim.patternTime=r.duur;
 }
}
async function annuleerRit(){                   // alleen als de rit stilstaat (gepauzeerd)
 if(!rit)return;
 const s=pi?.rit,q=s?qUitTabel(rit,s.t):sim.q;
 rit=null;
 try{await ritPost({actie:'annuleer'});}catch(e){}
 sim.halt();zetStand(q,false);
}

// ---------- hoofdknoppen ----------
const halfKlaar=()=>!!sim.pattern&&sim.time>0&&!sim.patternComplete;
async function naarHome(){
 starten=0;
 if(rit){if(pi?.rit&&pi.rit.rate>0&&!pi.rit.klaar){sim.message='Pauzeer eerst';return;}await annuleerRit();}
 sim.time=0;sim.patternTime=0;                 // de afgebroken tekening telt niet meer
 if(pi?.vasthouden)hervatNodig=true;           // na STOP: de Pi moet ook echt meerijden
 homeNodig=true;sim.message='Naar HOME…';
}
function homeVolgorde(){
 if(!homeNodig||ritBezig||rit)return;
 if(!sim.powered){homeNodig=false;return;}
 if(!pi?.aan||pi.vasthouden)return;            // wacht tot de Pi bevestigt (bv. na STOP)
 homeNodig=false;
 startRit(maakHomeRit(VASTE_HOME));
}
$('knop-home').onclick=()=>{if(halfKlaar())$('stop-scherm').hidden=false;else naarHome();};
$('stop-nee').onclick=()=>{$('stop-scherm').hidden=true;sim.message='Tekening blijft gepauzeerd · druk START om verder te tekenen';};
$('stop-ja').onclick=()=>{$('stop-scherm').hidden=true;naarHome();};
$('knop-pauze').onclick=async()=>{
 starten=0;
 if(rit){sim.message='Zacht afremmen…';try{await ritPost({actie:'pauze'});}catch(e){}}
 else sim.pause();
};
$('knop-wis').onclick=()=>{sim.clearTrace();sim.message='Tekening gewist op het scherm';};
$('noodstop').onclick=async()=>{
 if(!sim.powered)return;
 if(stopBezig)return;
 stopBezig=true;stopGeneratie++;hervatNodig=false;starten=0;uitzetten=0;homeNodig=false;rit=null;
 sim.trip('STOP · motoren houden vast · START gaat opnieuw naar het startpunt');
 try{
  const res=await fetch('/api/stop',{method:'POST',signal:AbortSignal.timeout(300),headers:{'Content-Type':'application/json'},body:'{}'});
  if(!res.ok)throw Error('HTTP '+res.status);
  pi=await res.json();piFout='';
  if(pi.fout||!pi.aan){uit(pi.fout||'Motoren uit');return;}
  const q={};for(const k of AXES)q[k]=pi.motoren[k].hoek/fac(k);
  zetStand(q,false);
 }catch(e){uit('Geen bevestiging van STOP');}
 finally{stopBezig=false;}
};
function uitVolgorde(){
 if(!uitzetten)return;
 if(!sim.powered){uitzetten=0;uitPauze=false;return;}
 if(rit){                                       // eerst zacht stoppen, dan pas uit
  const s=pi?.rit;
  if(!uitPauze){uitPauze=true;ritPost({actie:'pauze'}).catch(()=>{});}
  if(s&&s.rate>0&&!s.klaar)return;
  rit=null;
 }
 if(sim.running&&!sim.stopping)sim.pause();
 if(sim.running||sim.stopping)return;
 uitzetten=0;uitPauze=false;sim.halt();sim.power();
 sim.message='Uit · krukken vrij: zet de pen met de hand in het midden en druk AAN';
}
let klaarGemeld=false;
function naTekening(){
 if(!sim.patternComplete){klaarGemeld=false;return;}
 if(klaarGemeld)return;
 klaarGemeld=true;
 sim.message=naam()+' is klaar ✓ · voor de beste nauwkeurigheid: UIT, pen met de hand in het midden, AAN';
}
$('knop-start').onclick=()=>{
 if(!sim.powered||stopBezig)return;
 if(pi?.vasthouden)hervatNodig=true;
 starten=1;sim.message='Starten…';
};
async function startVolgorde(){
 if(!starten||ritBezig)return;
 if(!sim.powered){starten=0;return;}
 if(!pi?.aan||pi.vasthouden)return;            // wacht op AAN, of op hervatten na STOP
 if(rit){                                       // gepauzeerde tekening: zacht verder
  if(rit.soort==='patroon'&&pi.rit&&pi.rit.doel_rate===0){
   ritBezig=true;
   try{await ritPost({actie:'verder'});sim.message=naam()+' · tekent verder';}catch(e){}
   finally{ritBezig=false;}
   starten=0;
  }
  return;
 }
 if(starten===2)return;                         // wacht tot de Pi op het startpunt staat
 if(sim.homed&&!sim.fault&&!sim.patternComplete){
  const r=maakPatroonRit();
  if(await startRit(r)){
   sim.running=true;sim.stopping=false;sim.time=.001;sim.patternTime=0;
   sim.message=naam()+' · de Pi tekent zelf · '+P.motion(sim.pattern);
  }
  starten=0;return;
 }
 const r=maakHomeRit(null);                     // eerst naar het startpunt van het patroon
 starten=(r&&await startRit(r))?2:0;
}
$('knop-voorbeeld').onclick=()=>{sim.showPreview=!sim.showPreview;vorigPapier='';};
let toonBak=false;
function zetBak(aan){
 toonBak=aan;$('bak').hidden=!aan;$('papier').style.visibility=aan?'hidden':'';
 $('knop-bak').setAttribute('aria-pressed',String(aan));$('knop-voorbeeld').hidden=aan;vorigPapier='';
}
$('knop-bak').onclick=()=>zetBak(!toonBak);
for(const tab of document.querySelectorAll('#tabs button'))tab.onclick=()=>{
 for(const t of document.querySelectorAll('#tabs button')){
  const aan=t===tab;t.setAttribute('aria-selected',String(aan));$('tab-'+t.dataset.tab).hidden=!aan;
 }
 if(tab.dataset.tab==='zelf'&&magZelfTonen())tekenZelf();
 toon();
};

// ---------- bovenaanzicht van de bak ----------
const WEERGAVE_DRAAI=-116.6;
function bakSVG(s){
 const g=s.geometry,K=window.MotioKinematics,home=K.solve(s.config,VASTE_HOME),P0=g.paper,R=P0.radius,pose=s.pose;
 const f=WEERGAVE_DRAAI*Math.PI/180,cf=Math.cos(f),sf=Math.sin(f),fGraden=WEERGAVE_DRAAI;
 const T=p=>({x:cf*(p.x-P0.x)-sf*(p.y-P0.y),y:sf*(p.x-P0.x)+cf*(p.y-P0.y)});
 const n=v=>v.toFixed(1),kleur=window.MotioRenderers.colors,hoek=v=>((v*180/Math.PI)%360+360)%360;
 const lijn=(p,q,k,w,streep)=>'<line x1="'+n(p.x)+'" y1="'+n(p.y)+'" x2="'+n(q.x)+'" y2="'+n(q.y)+'" stroke="'+k+'" stroke-width="'+w+'" stroke-linecap="round"'+(streep?' stroke-dasharray="'+streep+'"':'')+'/>';
 const rond=(p,r,vul,rand,w=2,extra='')=>'<circle cx="'+n(p.x)+'" cy="'+n(p.y)+'" r="'+r+'" fill="'+vul+'" stroke="'+rand+'" stroke-width="'+w+'"'+extra+'/>';
 const tekst=(t,x,y,k,grootte=14)=>'<text x="'+n(x)+'" y="'+n(y)+'" fill="'+k+'" font-size="'+grootte+'" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="700">'+t+'</text>';
 const pA=T(g.A.pivot),pB=T(g.B.pivot);
 const rk=Math.max(s.config.radiusA,s.config.radiusB)+16;
 const bx0=Math.min(-R,pA.x-rk,pB.x-rk)-12,bx1=R+24,by0=Math.min(-R,pA.y-rk,pB.y-rk)-12,by1=Math.max(R,pA.y+rk,pB.y+rk)+12;
 let o='<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[bx0-4,by0-4,bx1-bx0+8,by1-by0+40].map(n).join(' ')+'">';
 o+='<rect x="'+n(bx0)+'" y="'+n(by0)+'" width="'+n(bx1-bx0)+'" height="'+n(by1-by0)+'" rx="10" fill="#b89b6b" stroke="#725a39" stroke-width="3"/>';
 const draaiPapier=s.q.C*180/Math.PI+fGraden;
 let spoor='';const tr=s.trace,van=Math.max(0,tr.length-12000);
 for(let i=van;i<tr.length;i++)spoor+=(tr[i].break||i===van?'M':'L')+n(tr[i].x)+','+n(tr[i].y);
 o+=rond({x:0,y:0},R+4,'#334650','#899eae',2);
 o+='<g transform="rotate('+n(draaiPapier)+')">'+rond({x:0,y:0},R,'#f4f0e7','#a7bccb',1)+
  rond({x:0,y:0},P0.safeRadius,'none','#b5a284',1,' stroke-dasharray="4 5"')+
  '<path d="'+spoor+'" fill="none" stroke="#263846" stroke-width="1"/>'+lijn({x:R-16,y:0},{x:R-1,y:0},'#ef5b5b',4)+'</g>';
 for(const [k,p] of [['A',pA],['B',pB]])
  o+='<rect x="'+n(p.x-21)+'" y="'+n(p.y-21)+'" width="42" height="42" rx="3" fill="#263443" stroke="'+kleur[k]+'" stroke-width="2.5" transform="rotate('+n(fGraden)+' '+n(p.x)+' '+n(p.y)+')"/>';
 if(home.valid){
  for(const [piv,e] of [[g.A.pivot,home.a],[g.B.pivot,home.b]])o+=lijn(T(piv),T(e),'#62d7dc',4,'9 7')+lijn(T(e),T(home.pen),'#62d7dc',4,'9 7');
  o+=rond(T(home.pen),10,'none','#62d7dc',2.5,' stroke-dasharray="4 3"');
 }
 if(pose.valid){
  for(const k of ['A','B']){
   const piv=T(g[k].pivot),e=T(k==='A'?pose.a:pose.b),pen=T(pose.pen);
   o+=lijn(piv,e,'#071019',g.crankWidth+3)+lijn(piv,e,kleur[k],g.crankWidth);
   o+=lijn(e,pen,'#071019',g.rodWidth+4)+lijn(e,pen,kleur[k],g.rodWidth)+lijn(e,pen,'#e4edf4',1);
   o+=rond(piv,5,'#c6d4de',kleur[k])+rond(e,11,'#dce5eb',kleur[k])+rond(e,4,'#273a49','none',0);
  }
  const pen=T(pose.pen);o+=rond(pen,g.pen.jointRadius,'#273a49','#d9e6ed')+rond(pen,g.pen.radius,'#f4c367','none',0);
 }
 for(const [k,p] of [['A',pA],['B',pB]])
  o+='<text x="'+n(p.x)+'" y="'+n(p.y+6)+'" fill="'+kleur[k]+'" stroke="#0a0f15" stroke-width="4" paint-order="stroke" font-size="16" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="800">'+k+'</text>';
 o+=tekst('kruk A '+n(hoek(s.q.A+f))+'° · kruk B '+n(hoek(s.q.B+f))+'° · schijf '+n(hoek(s.q.C+f))+'°',(bx0+bx1)/2,by1+24,'#b5c7d7',14);
 return o+'</svg>';
}

// ---------- startpositie: groot voorbeeld bij AAN ----------
function homeSVG(s){
 const g=s.geometry,home=window.MotioKinematics.solve(s.config,VASTE_HOME),P0=g.paper,R=P0.radius;
 const f=WEERGAVE_DRAAI*Math.PI/180,cf=Math.cos(f),sf=Math.sin(f);
 const T=p=>({x:cf*(p.x-P0.x)-sf*(p.y-P0.y),y:sf*(p.x-P0.x)+cf*(p.y-P0.y)});
 const n=v=>v.toFixed(1),kleur=window.MotioRenderers.colors;
 const lijn=(p,q,k,w,streep)=>'<line x1="'+n(p.x)+'" y1="'+n(p.y)+'" x2="'+n(q.x)+'" y2="'+n(q.y)+'" stroke="'+k+'" stroke-width="'+w+'" stroke-linecap="round"'+(streep?' stroke-dasharray="'+streep+'"':'')+'/>';
 const rond=(p,r,vul,rand,w=2,extra='')=>'<circle cx="'+n(p.x)+'" cy="'+n(p.y)+'" r="'+r+'" fill="'+vul+'" stroke="'+rand+'" stroke-width="'+w+'"'+extra+'/>';
 const label=(t,x,y,k,gr=17)=>'<text x="'+n(x)+'" y="'+n(y)+'" fill="'+k+'" stroke="#0b1016" stroke-width="5" paint-order="stroke" font-size="'+gr+'" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="800">'+t+'</text>';
 const pA=T(g.A.pivot),pB=T(g.B.pivot),rk=Math.max(s.config.radiusA,s.config.radiusB)+16;
 const bx0=Math.min(-R,pA.x-rk,pB.x-rk)-12,bx1=R+24,by0=Math.min(-R,pA.y-rk,pB.y-rk)-12,by1=Math.max(R,pA.y+rk,pB.y+rk)+12;
 let o='<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[bx0-6,by0-6,bx1-bx0+12,by1-by0+12].map(n).join(' ')+'">';
 o+='<rect x="'+n(bx0)+'" y="'+n(by0)+'" width="'+n(bx1-bx0)+'" height="'+n(by1-by0)+'" rx="12" fill="#b89b6b" stroke="#725a39" stroke-width="3"/>';
 // plateau met papier en rode markering op 0°
 o+=rond({x:0,y:0},R+4,'#334650','#899eae',2)+rond({x:0,y:0},R,'#f4f0e7','#a7bccb',1);
 const m={x:Math.cos(f),y:Math.sin(f)};
 o+=lijn({x:(R-24)*m.x,y:(R-24)*m.y},{x:(R+3)*m.x,y:(R+3)*m.y},'#ee5a5a',8);
 o+=label('0°',(R+26)*m.x,(R+26)*m.y+7,'#ee5a5a',20);
 // motoren
 for(const [k,p] of [['A',pA],['B',pB]])
  o+='<rect x="'+n(p.x-21)+'" y="'+n(p.y-21)+'" width="42" height="42" rx="3" fill="#263443" stroke="'+kleur[k]+'" stroke-width="2.5" transform="rotate('+n(WEERGAVE_DRAAI)+' '+n(p.x)+' '+n(p.y)+')"/>';
 if(home.valid){
  for(const k of ['A','B']){
   const piv=T(g[k].pivot),e=T(k==='A'?home.a:home.b),pen=T(home.pen);
   o+=lijn(piv,e,'#071019',g.crankWidth+4)+lijn(piv,e,kleur[k],g.crankWidth);
   o+=lijn(e,pen,'#071019',g.rodWidth+4)+lijn(e,pen,kleur[k],g.rodWidth)+lijn(e,pen,'#e4edf4',1.2);
   o+=rond(piv,6,'#c6d4de',kleur[k])+rond(e,12,'#dce5eb',kleur[k])+rond(e,4,'#273a49','none',0);
  }
  const pen=T(home.pen);
  o+='<circle cx="'+n(pen.x)+'" cy="'+n(pen.y)+'" r="14" fill="none" stroke="#5fd4dc" stroke-width="4">'+
   '<animate attributeName="r" values="14;36;14" dur="1.6s" repeatCount="indefinite"/>'+
   '<animate attributeName="opacity" values="1;0;1" dur="1.6s" repeatCount="indefinite"/></circle>';
  o+=rond(pen,g.pen.jointRadius,'#273a49','#5fd4dc',3)+rond(pen,g.pen.radius,'#5fd4dc','none',0);
  o+=label('PEN',pen.x,pen.y+g.pen.jointRadius+24,'#5fd4dc',18);
 }
 for(const [k,p] of [['A',pA],['B',pB]])o+=label(k,p.x,p.y+7,kleur[k],20);
 return o+'</svg>';
}

// ---------- afsluiten met code ----------
let code='';
const toonCode=()=>{$('exit-code').textContent='•'.repeat(code.length);};
for(const t of ['1','2','3','4','5','6','7','8','9','✕','0','⌫']){
 const b=document.createElement('button');b.textContent=t;
 b.onclick=()=>{
  if(t==='✕'){$('exit-scherm').hidden=true;return;}
  code=t==='⌫'?code.slice(0,-1):(code+t).slice(0,8);$('exit-melding').textContent='';toonCode();
 };
 $('cijfers').append(b);
}
$('knop-exit').onclick=()=>{code='';toonCode();$('exit-melding').textContent='';$('exit-scherm').hidden=false;};
const TEST_CODES=%TESTCODE%;
$('exit-ok').onclick=async()=>{
 if(TEST_CODES.includes(code)){   // testprogramma: meteen openen als MOTIO uit staat
  code='';$('exit-scherm').hidden=true;$('test-scherm').hidden=false;
  if(pi&&!sim.powered)startTest();else toonTest();
  return;
 }
 try{
  const res=await fetch('/api/afsluiten',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({code})});
  if(!(await res.json()).ok){code='';toonCode();$('exit-melding').textContent='Verkeerde code';return;}
  afgesloten=true;
  document.body.innerHTML='<p style="padding:260px 0;text-align:center;font-size:24px">MOTIO is afgesloten · motoren uit</p>';
 }catch(e){$('exit-melding').textContent='Geen verbinding met de server';}
};

// ---------- weergave ----------
function tekenHomeMarkering(s){
 const c=$('papier'),ctx=c.getContext('2d'),r=c.getBoundingClientRect(),pp=s.geometry.paper;
 const schaal=Math.min((r.width-32)/pp.width,(r.height-32)/pp.height),ox=(r.width-pp.width*schaal)/2,oy=(r.height-pp.height*schaal)/2;
 const h=window.MotioPaper.machineToPaper(HOME_PEN,s.q.C,s.geometry);
 const x=ox+(h.x+pp.radius)*schaal,y=oy+(h.y+pp.radius)*schaal;
 ctx.save();ctx.strokeStyle='#5fd4dc';ctx.fillStyle='#5fd4dc';ctx.lineWidth=2;
 ctx.beginPath();ctx.arc(x,y,8,0,TAU);ctx.stroke();
 ctx.font='bold 11px system-ui,sans-serif';ctx.fillText('HOME',x+11,y-8);ctx.restore();
}
const fmt=(v,d=1)=>Number.isFinite(v)?v.toFixed(d).replace('.',','):'—';
const mmss=s=>{s=Math.max(0,Math.round(s));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');};
const vertaal=m=>String(m||'').replace('Play hervat','START hervat').replace('INTERLOCK · ','Gestopt · ').replace('Reset → Home om opnieuw te tekenen','WIS en START om opnieuw te tekenen');
function duur(){try{return sim.pattern?P.timing(sim.config,sim.pattern,0).duration:0;}catch(e){return 0;}}
function toon(){
 const s=sim,thuis=inHome(),t=pi?.test;
 const bezigMet=s.running||s.homing||s.stopping||starten>0||uitzetten>0;
 // status
 const st=$('status');
 st.textContent=pi?.servicetest?'TESTPROGRAMMA':s.homing?(s.homingFixed?'NAAR HOME':'NAAR START'):
  s.powered&&!s.fault&&!s.running&&!s.stopping&&thuis?(s.patternComplete?'KLAAR ✓':'IN HOME'):STATUS[s.state]||s.state;
 st.className='pil '+(s.fault||!s.safe?'bad':s.running?'ok':s.homing||s.stopping||pi?.servicetest?'bezig':s.powered?'ok':'');
 const v=$('verbinding'),soorten=pi?[...new Set(Object.values(pi.motoren).map(m=>m.soort))]:[];
 const demo=soorten.includes('demo');
 v.className='pil '+(!pi?'bad':demo?'warn':'ok');
 v.textContent=!pi?'GEEN VERBINDING':demo?'DEMO · niets beweegt':'MOTOREN · 1/'+(pi.microstappen?.A||'?');
 // knoppen
 $('knop-aan').querySelector('span').textContent=s.powered?'UIT':'AAN';
 $('knop-aan').disabled=(!s.powered&&!pi)||uitzetten>0||!!pi?.servicetest;
 $('knop-start').disabled=!s.powered||bezigMet;
 $('knop-pauze').disabled=!s.running||s.stopping;
 $('knop-home').disabled=!s.powered||bezigMet||thuis;
 $('knop-wis').disabled=!s.trace.length;
 $('noodstop').disabled=!s.powered;
 if(pi?.servicetest&&$('test-scherm').hidden){$('test-scherm').hidden=false;serviceGestart=true;serviceWacht=(pi.serviceklaar||0)+1;}
 $('knop-aan').classList.toggle('volgende',!s.powered&&!!pi&&!pi.servicetest);
 $('knop-start').classList.toggle('volgende',s.powered&&!bezigMet&&!s.patternComplete&&!s.fault);
 // melding
 const fout=!!piFout||!!s.fault;
 $('bericht').className=fout?'fout':'';
 $('bericht-ikoon').textContent=fout?'!':'i';
 $('bericht-tekst').textContent=piFout||vertaal(s.message)+(tempo<.9&&(s.running||s.homing)?' · rekent aan '+Math.round(tempo*100)+' %':'');
 // papier
 const totaal=duur(),gestart=!!s.pattern&&(s.running||s.stopping||s.time>0||s.patternComplete);
 const f=s.patternComplete?1:gestart&&totaal?Math.min(1,s.patternTime/totaal):0;
 $('patroon-naam').textContent=toonBak?'Bovenaanzicht':naam();
 $('duur').textContent=toonBak||!s.pattern?'':s.patternComplete?'klaar ✓':gestart?Math.round(f*100)+' % · nog '+mmss(totaal-s.patternTime):'duurt ≈ '+mmss(totaal);
 $('voortgang').hidden=!gestart||toonBak;$('voortgang-balk').style.width=(f*100)+'%';
 $('knop-voorbeeld').setAttribute('aria-pressed',String(!!s.showPreview));
 const doek=$('papier');
 const sleutel=[s.trace.length,s.q.A,s.q.B,s.q.C,s.showPreview,s.pattern?.id,s.config.wordText,doek.clientWidth,doek.clientHeight].join();
 if(toonBak)$('bak').innerHTML=bakSVG(s);
 else if(sleutel!==vorigPapier){paper.render(s);tekenHomeMarkering(s);vorigPapier=sleutel;}
 // tabbladen
 if(!$('test-scherm').hidden)toonTest();
 if(!$('tab-machine').hidden){
  $('live').innerHTML=AXES.map(k=>{
   const hoek=((motorHoek(k)*180/Math.PI)%360+360)%360,m=pi?.motoren?.[k];
   const r=m?m.freq/HARDWARE.stappen_per_omw[k]*60:0;   // echte snelheid op de Pi
   return '<div class="motor '+k.toLowerCase()+'"><strong>Motor '+k+'</strong><b>'+fmt(hoek)+'°</b>'+fmt(r,2)+' tpm</div>';
  }).join('');
  $('home-staat').textContent=thuis?'✓ Machine staat in home':'Machine staat niet in home';
  $('home-staat').className=thuis?'ok':'nee';
  $('pen').textContent=s.penLocal?'Pen op papier: X '+fmt(s.penLocal.x)+' · Y '+fmt(s.penLocal.y)+' mm':'';
 }
}

// ---------- animatielus ----------
const STAP=.01,BUDGET=25;
let vorige=performance.now(),acc=0,laatst=0,vorigPapier='',gemeten=1;
function frame(nu){
 const dt=Math.min(Math.max(0,(nu-vorige)/1000),.1);vorige=nu;
 startVolgorde();homeVolgorde();uitVolgorde();naTekening();
 if(rit){ritVolgen();acc=0;tempo=1;gemeten=1;}  // de Pi speelt af: het scherm volgt alleen
 else if(sim.running||sim.homing){
  acc+=dt;let gedaan=0;const einde=performance.now()+BUDGET;
  while(acc>=STAP&&(sim.running||sim.homing)&&performance.now()<einde){sim.update(STAP);acc-=STAP;gedaan+=STAP;}
  acc=Math.min(acc,STAP*2);
  if(dt>0)gemeten+=(gedaan/dt-gemeten)*.05;
  tempo=Math.min(1,gemeten);
 }else{acc=0;tempo=1;gemeten=1;}
 // de motoren krijgen het tijdstip waarop deze stand berekend werd, niet het tijdstip van versturen
 rekenTijd=nu/1000-acc;
 if(nu-laatst>=100){toon();laatst=nu;}
 if(!afgesloten)requestAnimationFrame(frame);
}
zetInHome();
sim.message='Zet de pen met de hand in het midden van het papier en druk AAN';
tekenPatronen();tekenWoord();tekenZelf(false);requestAnimationFrame(frame);
})();
</script>
</body>
</html>
"""


def maak_pagina():
    return (PAGINA.replace("%SIMULATIE%", SIMULATIE)
            .replace("%KALIBRATIE%", json.dumps(laad_kalibratie()))
            .replace("%KALPUNTEN%", json.dumps(KAL_PUNTEN))
            .replace("%PULS_CONFIG%", json.dumps({
                "max_doel_freq": frequentie_limiet() * DOEL_MARGE,
                "stappen_per_omw": {n: round(stappen_per_rad(n) * 2 * math.pi) for n in PINNEN},
                "grenzen": MOTOR_GRENZEN,
            }))
            .replace("%SNELHEID%", json.dumps(SNELHEID))
            .replace("%TESTCODE%", json.dumps(TEST_CODES))
            .encode("utf-8"))


# ============================================================
# AFSTELLEN: echte maten van de machine (tabblad Afstellen)
# ============================================================

# Bewaard naast dit bestand, zodat de maten een herstart overleven.
KALIBRATIE_BESTAND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "motio_kalibratie.json")
# Standaardmaten uit de simulator (mm). Afwijken mag tot 20 mm.
KAL_STANDAARD = {"radiusA": 65, "radiusB": 65, "lengthA": 180, "lengthB": 160,
                 "paperX": 150, "paperY": 280}


def schoon_kalibratie(data):
    uit = {}
    if not isinstance(data, dict):
        return uit
    for k, std in KAL_STANDAARD.items():
        v = data.get(k)
        if isinstance(v, (int, float)) and math.isfinite(v) and abs(v - std) <= 20:
            uit[k] = round(float(v), 1)
    return uit


def laad_kalibratie():
    try:
        with open(KALIBRATIE_BESTAND, encoding="utf-8") as f:
            return schoon_kalibratie(json.load(f))
    except (OSError, ValueError):
        return {}


def bewaar_kalibratie(data):
    maten = schoon_kalibratie(data)
    with open(KALIBRATIE_BESTAND, "w", encoding="utf-8") as f:
        json.dump(maten, f, indent=1)
    return maten


# Meetpunten (afstand tot het midden in mm, hoek in graden; x rechts, y omlaag).
# Allemaal bereikbaar terwijl het papier stilstaat, in deze volgorde na elkaar
# (gecontroleerd met de simulator).
KAL_PUNTEN = [(35, 315), (55, 0), (35, 45), (35, 135), (55, 180), (35, 225), (75, 240), (55, 270)]
KALIBRATIEBLAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "motio_kalibratieblad.svg")


def kalibratieblad_svg():
    """Kalibratieblad op ware grootte (1 eenheid = 1 mm): raster, midden, 0°-lijn, meetpunten."""
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="235mm" '
         'viewBox="-100 -100 200 235" font-family="Arial,sans-serif">',
         '<rect x="-100" y="-100" width="200" height="235" fill="#fff"/>',
         '<defs><clipPath id="zone"><circle r="95"/></clipPath></defs><g clip-path="url(#zone)">']
    for v in range(-95, 96, 5):
        kleur, dik = ("#6f7f8e", 0.3) if v % 10 == 0 else ("#bcc6cf", 0.12)
        s.append(f'<line x1="{v}" y1="-95" x2="{v}" y2="95" stroke="{kleur}" stroke-width="{dik}"/>'
                 f'<line x1="-95" y1="{v}" x2="95" y2="{v}" stroke="{kleur}" stroke-width="{dik}"/>')
    s.append('</g><circle r="95" fill="none" stroke="#222" stroke-width="0.4"/>')
    # 0°-lijn: deze legt je op de markering van het plateau
    s.append('<line x1="0" y1="0" x2="95" y2="0" stroke="#c00" stroke-width="0.6"/>'
             '<text x="62" y="-2" font-size="4" fill="#c00" font-weight="bold">0° →</text>')
    s.append('<line x1="-6" y1="0" x2="6" y2="0" stroke="#000" stroke-width="0.4"/>'
             '<line x1="0" y1="-6" x2="0" y2="6" stroke="#000" stroke-width="0.4"/>')
    for v in range(-80, 81, 20):
        if v:
            s.append(f'<text x="{v}" y="4.5" font-size="3" text-anchor="middle" fill="#555">{v}</text>'
                     f'<text x="-2" y="{v + 1}" font-size="3" text-anchor="end" fill="#555">{v}</text>')
    for i, (r, a) in enumerate(KAL_PUNTEN, 1):
        x, y = r * math.cos(math.radians(a)), r * math.sin(math.radians(a))
        s.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.5" fill="none" stroke="#0a7" stroke-width="0.45"/>'
                 f'<text x="{x + 3.2:.2f}" y="{y - 3:.2f}" font-size="4.5" fill="#0a7" font-weight="bold">{i}</text>')
    s.append('<line x1="-50" y1="104" x2="50" y2="104" stroke="#000" stroke-width="0.6"/>'
             '<line x1="-50" y1="101" x2="-50" y2="107" stroke="#000" stroke-width="0.4"/>'
             '<line x1="50" y1="101" x2="50" y2="107" stroke="#000" stroke-width="0.4"/>'
             '<text x="0" y="111" font-size="3.6" text-anchor="middle">100 mm · meet deze lijn na: '
             'klopt ze niet, druk dan af op 100 % / ware grootte</text>'
             '<text x="0" y="118" font-size="3.6" text-anchor="middle">MOTIO kalibratieblad · '
             'hokje = 5 mm · x naar rechts, y naar beneden, zoals op het scherm</text>'
             '<text x="0" y="125" font-size="3.6" text-anchor="middle">Midden (+) op de as van het plateau, '
             'rode 0°-lijn op de markering · pen in het midden · AAN · Afstellen → Start meting</text>')
    s.append('</svg>')
    return "\n".join(s)


# ############################################################
#
#   DEEL 4 · WEBSERVER
#
# ############################################################

machine = None
server = None
browser = None


# ============================================================
# MOTOREN TESTEN: het losse testprogramma (Afsluiten → code TEST_CODE)
# ============================================================
# MOTIO geeft alle pinnen en PWM-kanalen vrij, start het testprogramma (DRIVERTEST, zit
# onderaan in dit bestand) en neemt de motoren terug zodra het testprogramma gesloten is.
service = {"proc": None, "melding": "", "klaar": 0, "url": None, "browser_dicht": False}   # klaar = aantal afgeronde testen
service_slot = threading.Lock()


def service_bezig():
    p = service["proc"]
    return p is not None and p.poll() is None


def geef_gpio_vrij():
    """Sluit de verbinding met de GPIO-chip, zodat een ander programma de pinnen kan nemen.

    gpiozero zet een gesloten pin op de Pi 5 alleen terug als ingang en houdt hem bezet tot
    het programma stopt. Pas als de pin-factory zelf gesloten wordt, zijn alle pinnen vrij.
    De volgende Machine() maakt vanzelf een nieuwe pin-factory aan.
    """
    if DEMO:
        return
    try:
        from gpiozero import Device
        if Device.pin_factory is not None:
            Device.pin_factory.close()
            Device.pin_factory = None
    except Exception as fout:
        print("GPIO vrijgeven mislukt:", fout)


def start_servicetest():
    global machine, browser
    with service_slot:
        if service_bezig():
            return {"ok": True, "nummer": service["klaar"] + 1}
        if machine.aan:
            return {"ok": False, "fout": "Zet MOTIO eerst UIT"}
        machine.sluit()                       # pinnen en PWM vrijgeven
        geef_gpio_vrij()                      # gpiozero laat ze anders bezet ("GPIO busy")
        # Chromium in kioskmodus laat geen venster boven zich toe: sluit het zolang
        # het testprogramma open is, daarna gaat het vanzelf weer open.
        if browser is not None and browser.poll() is None:
            threading.Thread(target=_sluit_browser, daemon=True).start()
        args = [sys.executable, os.path.abspath(__file__), "--drivertest", "--boven"] + (["--sim"] if DEMO else [])
        service["melding"] = ""
        service["proc"] = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print("Testprogramma gestart:", " ".join(args))
        threading.Thread(target=_wacht_op_servicetest, args=(service["proc"],), daemon=True).start()
        return {"ok": True, "nummer": service["klaar"] + 1}


def _sluit_browser():
    global browser
    time.sleep(0.4)                           # eerst het antwoord nog naar de pagina sturen
    try:
        browser.terminate()
        browser.wait(timeout=5)
    except Exception:
        pass
    # chromium-browser kan een opstartscript zijn: sluit ook het echte venster met het MOTIO-adres
    if service["url"]:
        subprocess.run(["pkill", "-f", service["url"]], capture_output=True)
    service["browser_dicht"] = True


def _wacht_op_servicetest(proc):
    global machine, browser
    begin = time.monotonic()
    uitvoer, _ = proc.communicate()
    if uitvoer:
        print(uitvoer.strip())
    if time.monotonic() - begin < 4 and uitvoer and uitvoer.strip():
        regels = uitvoer.strip().splitlines()
        service["melding"] = "Testprogramma stopte meteen: " + next((r for r in regels if "mislukt" in r.lower()), regels[-1])
    try:
        nieuw = Machine()                     # motoren terug overnemen
        machine = nieuw
        print("Testprogramma gesloten · MOTIO heeft de motoren weer")
    except Exception as fout:
        machine.fout = f"Motoren niet terug gestart: {fout} · herstart het programma"
        machine.hardware_fout = True
        print("Motoren niet terug gestart:", fout)
    service["klaar"] += 1
    if service["browser_dicht"] and service["url"]:
        service["browser_dicht"] = False
        browser = open_browser(service["url"])   # MOTIO-scherm terug openen




def afsluiten():
    """EXIT-knop: motoren uit, browser dicht, server stoppen."""
    with machine.slot:
        machine.sluitend = True
        machine._alles_stop()
    time.sleep(0.5)   # het antwoord moet eerst nog bij de browser raken
    print("Afsluiten via de EXIT-knop")
    if service_bezig():
        service["proc"].terminate()
    if browser is not None:
        browser.terminate()
    server.shutdown()


class Bediening(BaseHTTPRequestHandler):

    def log_message(self, *_args):
        pass   # geen regel per verzoek in de terminal

    def _stuur(self, inhoud, soort):
        self.send_response(200)
        self.send_header("Content-Type", soort)
        self.send_header("Content-Length", str(len(inhoud)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(inhoud)

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            self._stuur(maak_pagina(), "text/html; charset=utf-8")
        elif self.path.split("?")[0] == "/kalibratieblad.svg":
            self._stuur(kalibratieblad_svg().encode("utf-8"), "image/svg+xml")
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            lengte = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(lengte))
            if self.path == "/api/motoren":
                antwoord = machine.bericht(data)
            elif self.path == "/api/stop":
                antwoord = machine.noodstop()
            elif self.path == "/api/test":
                antwoord = machine.test(data)
            elif self.path == "/api/rit":
                antwoord = machine.rit_bericht(data)
            elif self.path == "/api/servicetest":
                antwoord = start_servicetest()
            elif self.path == "/api/kalibratie":
                try:
                    antwoord = {"ok": True, "maten": bewaar_kalibratie(data)}
                except OSError as fout:
                    antwoord = {"ok": False, "fout": str(fout)}
            elif self.path == "/api/afsluiten":
                ok = str(data.get("code")) == AFSLUIT_CODE
                antwoord = {"ok": ok}
                if ok:
                    threading.Thread(target=afsluiten, daemon=True).start()
            else:
                self.send_error(404)
                return
            if "motoren" in antwoord:
                antwoord["servicetest"] = service_bezig()
                antwoord["servicemelding"] = service["melding"]
                antwoord["serviceklaar"] = service["klaar"]
            self._stuur(json.dumps(antwoord).encode(), "application/json")
        except (ValueError, KeyError, TypeError) as fout:
            self.send_error(400, str(fout))


# ============================================================
# VOORRANG VOOR DE MOTOREN
# ============================================================
# De Pi 5 heeft 4 processorkernen. MOTIO (en dus de motorregeling) krijgt er één voor
# zich alleen; Chromium draait op de andere kernen met een lagere prioriteit. Zo kan
# het scherm de motorregeling nooit ophouden, net als bij het testprogramma.
MOTOR_KERN = None


def geef_motoren_voorrang():
    global MOTOR_KERN
    try:
        kernen = os.sched_getaffinity(0)
        if len(kernen) >= 2:
            MOTOR_KERN = max(kernen)
            os.sched_setaffinity(0, {MOTOR_KERN})
            print(f"Voorrang: motorregeling op eigen processorkern {MOTOR_KERN}")
    except (AttributeError, OSError) as fout:
        print("Eigen processorkern niet gelukt:", fout)
    try:
        os.nice(-5)                               # lukt alleen met extra rechten; anders gewoon verder
    except OSError:
        pass


def _browser_op_achtergrond():
    """Draait in het nieuwe Chromium-proces vlak voor het start: andere kernen, lagere prioriteit."""
    try:
        if MOTOR_KERN is not None:
            andere = set(range(os.cpu_count() or 1)) - {MOTOR_KERN}
            if andere:
                os.sched_setaffinity(0, andere)
    except (AttributeError, OSError):
        pass
    try:
        os.nice(10)
    except OSError:
        pass


def open_browser(url):
    """Opent Chromium schermvullend (kiosk) op het touchscreen van de Pi."""
    if os.name != "nt" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        print(f"Geen scherm gevonden (SSH?). Open zelf: {url}")
        return None
    for naam in ("chromium-browser", "chromium"):
        try:
            return subprocess.Popen(
                [naam, "--kiosk", "--noerrdialogs", "--disable-infobars",
                 "--password-store=basic", url],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                preexec_fn=_browser_op_achtergrond)   # scherm op de andere kernen, lagere prioriteit
        except OSError:
            continue
    print(f"Chromium niet gevonden. Open zelf: {url}")
    return None


def test_omwenteling(naam):
    """6400 getelde GPIO-pulsen voor een motor met losgekoppelde mechanica.

    De gezamenlijke ENABLE bekrachtigt alle drie de motoren. Alleen de
    gekozen as krijgt pulsen. Dit meet geen werkelijk afgelegde motorhoek.
    """
    m = Machine(regelen=False, test=True)
    try:
        a = m.assen[naam]
        stappen = round(a.spr * 2 * math.pi)
        print(f"Losse motor {naam}: {stappen} GPIO-pulsen, maximaal {MAX_SOFTWARE_FREQ} Hz, met snelheidsopbouw.")
        print("Van bovenaf rechtsom verwacht; controleer richting en één volledige omwenteling visueel.")
        a.zet_richting(1)
        m._drivers(True)
        m.aan = True
        geteld = a.stappen.geef_pulsen(stappen)
        if geteld != stappen:
            raise RuntimeError(f"Motortest mislukt: {geteld} van {stappen} pulsen uitgegeven")
        print(f"Klaar: {geteld} GPIO-pulsen uitgegeven; controleer de echte asstand.")
    finally:
        m.sluit()


# ============================================================
# DIAGNOSE:  python3 motio_touch.py --diagnose
# ============================================================
# Laat elke motor apart een kwart toer draaien (rustig, zonder het scherm) en toont per
# pin wat er ingesteld is. Zo zie je meteen welke motor of welke draad niet meewerkt.
# Doe dit met de krukken eraf: motor A kan met de mechaniek eraan niet ver draaien.

def diagnose():
    def pinctrl(pin):
        try:
            return subprocess.run(["pinctrl", "get", str(pin)], capture_output=True, text=True).stdout.strip()
        except OSError:
            return "pinctrl niet gevonden"
    lijst = lambda x: x if isinstance(x, (list, tuple)) else [x]
    print("=== MOTIO diagnose ===")
    print("Bestand:", os.path.abspath(__file__))
    print("ENABLE (laag = aan):", ENABLE, "   SLEEP (hoog = wakker):", SLEEP)
    print("Microstappen:", MICROSTAPPEN)
    chip = zoek_pwm_chip()
    print("PWM-chip:", chip or "NIET GEVONDEN · controleer de PWM-overlay in /boot/firmware/config.txt")
    if chip is None:
        return
    m = Machine(regelen=False)
    try:
        for naam, pp in PINNEN.items():
            print(f"Motor {naam}: STEP {pinctrl(pp['step'])}")
            print(f"          DIR  {pinctrl(pp['dir'])}")
        m._drivers(True)
        for pin in lijst(ENABLE) + lijst(SLEEP):
            print("Drivers aan:", pinctrl(pin))
        for naam, as_ in m.assen.items():
            stappen = round(as_.spr * 2 * math.pi / 4)
            print(f"\n>>> Motor {naam}: kwart toer ({stappen} stappen) rechtsom, rustig…", flush=True)
            as_.zet_richting(1)
            as_.stappen.zet_snelheid(400)
            as_.stappen.start()
            time.sleep(stappen / 400)
            as_.stappen.stop()
            try:
                antwoord = input(f"    Draaide motor {naam} een kwart toer? (j/n): ").strip().lower()
            except EOFError:
                antwoord = "?"
            if antwoord.startswith("n"):
                print(f"    → Motor {naam} draait niet. Controleer bij driver {naam}: SLP-draad, "
                      f"STEP-draad (GPIO{PINNEN[naam]['step']}), VMOT 12 V, Vref en de spoeldraden.")
        print("\nKlaar. Stuur deze tekst door als er een motor niet draaide.")
    finally:
        m.sluit()


class Logboek:
    """Schrijft alles wat MOTIO print ook naar motio_log.txt (naast dit bestand)."""

    def __init__(self, stroom, pad, kop=False):
        self.stroom = stroom
        try:
            self.bestand = open(pad, "a", encoding="utf-8", buffering=1)
            if kop:
                self.bestand.write(f"\n===== MOTIO gestart {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
        except OSError:
            self.bestand = None

    def write(self, tekst):
        self.stroom.write(tekst)
        if self.bestand:
            try:
                self.bestand.write(tekst)
            except OSError:
                pass

    def flush(self):
        self.stroom.flush()


def stop_signaal(_nummer, _frame):
    raise KeyboardInterrupt


def main():
    global DEMO, ALLEEN_SOFTWARE, SNELHEID, machine, server, browser
    if "--drivertest" in sys.argv:            # het ingebouwde testprogramma (code 9999)
        start_drivertest()
        return
    if "--diagnose" in sys.argv:              # elke motor apart een kwart toer
        diagnose()
        return
    # alles wat MOTIO meldt, ook in motio_log.txt (handig als MOTIO automatisch start)
    log = os.path.join(os.path.dirname(os.path.abspath(__file__)), "motio_log.txt")
    sys.stdout = Logboek(sys.stdout, log, kop=True)
    sys.stderr = Logboek(sys.stderr, log)
    p = argparse.ArgumentParser(description="MOTIO touchscreen-bediening")
    p.add_argument("--poort", type=int, default=8080)
    p.add_argument("--host", default="127.0.0.1",
                   help="0.0.0.0 = ook bedienen vanaf een ander toestel")
    p.add_argument("--demo", action="store_true",
                   help="zonder GPIO, om de interface op een laptop te testen")
    p.add_argument("--test", choices=["A", "B", "C"],
                   help="geef één omwenteling aan pulsen aan een losse motor; vereist --mechanica-los")
    p.add_argument("--mechanica-los", action="store_true",
                   help="bevestig dat de mechanica losgekoppeld is voor --test")
    p.add_argument("--geen-browser", action="store_true",
                   help="Chromium niet automatisch openen")
    p.add_argument("--software", action="store_true",
                   help="langzame GPIO-diagnose (maximaal 200 Hz), zonder inhaalpulsen")
    p.add_argument("--blad", action="store_true",
                   help="maak het kalibratieblad (SVG) om af te drukken op ware grootte")
    p.add_argument("--snelheid", type=float, default=SNELHEID,
                   help="tekensnelheid t.o.v. de simulator (1 = origineel, 2 = dubbel)")
    args = p.parse_args()
    if args.test and not args.mechanica_los:
        p.error("--test vereist --mechanica-los: koppel eerst de mechanica los")
    if not 0.25 <= args.snelheid <= 4:
        p.error("--snelheid moet tussen 0.25 en 4 liggen")
    SNELHEID = args.snelheid
    DEMO = args.demo
    ALLEEN_SOFTWARE = args.software

    if args.blad:
        with open(KALIBRATIEBLAD, "w", encoding="utf-8") as f:
            f.write(kalibratieblad_svg())
        print(f"Kalibratieblad gemaakt: {KALIBRATIEBLAD}")
        print("Druk af op 100 % (ware grootte) en controleer de lijn van 100 mm.")
        return

    # Zonder --demo sturen we de echte motoren aan via gpiozero (zoals motio.py).
    if not DEMO:
        try:
            import gpiozero  # noqa: F401
        except ImportError:
            print("gpiozero niet gevonden: dit is geen Raspberry Pi (of gpiozero ontbreekt).")
            print("Op de Pi:      sudo apt install python3-gpiozero")
            print("Op een laptop: python motio_touch.py --demo")
            return

    # SIGTERM (bijvoorbeeld systemd stop) doorloopt dezelfde opruiming als Ctrl+C.
    signal.signal(signal.SIGTERM, stop_signaal)
    # De motortest gebruikt de machine rechtstreeks en start daarom geen webserver.
    if args.test:
        try:
            test_omwenteling(args.test)
        except (RuntimeError, OSError, TimeoutError) as fout:
            p.exit(1, f"Motortest mislukt: {fout}\n")
        return

    try:
        server = ThreadingHTTPServer((args.host, args.poort), Bediening)
    except OSError:
        print(f"Poort {args.poort} is bezet. Draait MOTIO al? Of kies --poort 8081")
        return
    try:
        geef_motoren_voorrang()
        machine = Machine()
        print("Motoren:", ", ".join(f"{n} = {a.stappen.soort}" for n, a in machine.assen.items()))
        url = f"http://localhost:{args.poort}/"
        service["url"] = url
        print(f"MOTIO bediening: {url}   (stoppen: Ctrl+C)")
        if not args.geen_browser:
            browser = open_browser(url)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if service_bezig():
            service["proc"].terminate()
        if machine is not None:
            machine.sluit()
        print("Motoren uit")


# ############################################################
#
#   DEEL 5 · TESTPROGRAMMA (Afsluiten → code 9999)
#
#   Het losse testprogramma motio_drivertest.py, ongewijzigd ingebouwd.
#   MOTIO start het met:  python3 motio_touch.py --drivertest --boven
#   Je kunt het ook zelf starten:  python3 motio_touch.py --drivertest
#
# ############################################################

DRIVERTEST = r'''#!/usr/bin/env python3
"""
MOTIO · drivertest voor de nieuwe DRV8825-drivers (Raspberry Pi 5, touchscreen).

Gebruikt dezelfde bedrading en dezelfde hardware-PWM als dev2.py / motio.py:
  motor A: STEP GPIO12 (pin 32), DIR GPIO5  (pin 29)
  motor B: STEP GPIO13 (pin 33), DIR GPIO6  (pin 31)
  motor C: STEP GPIO18 (pin 12), DIR GPIO23 (pin 16)
  ENABLE GPIO22 (pin 15, laag = aan)
  SLEEP  elke driver apart: A GPIO17 (pin 11), B GPIO24 (pin 18), C GPIO25 (pin 22); hoog = wakker

Starten:              python3 motio_drivertest.py
In een venster:       python3 motio_drivertest.py --window
Zonder motoren:       python3 motio_drivertest.py --sim

Stop eerst dev2.py / motio.py: twee programma's kunnen de pinnen niet tegelijk gebruiken.
Afsluiten: knop "Afsluiten" of Esc.
"""
import argparse
import glob
import os
import subprocess
import threading
import time

# ---------------------------------------------------------------------------
# Instellingen (zelfde als dev2.py)
# ---------------------------------------------------------------------------
PINNEN = {
    "A": {"step": 12, "dir": 5},
    "B": {"step": 13, "dir": 6},
    "C": {"step": 18, "dir": 23},
}
ENABLE = 22               # één pin voor alle drivers; of een lijst, bv. [22, 27, 26]
SLEEP = [17, 24, 25]      # SLP van driver A, B, C elk op een eigen pin (pin 11, 18, 22)
WAKKER_WACHT = 0.002

PWM_CHANNEL = {12: 0, 13: 1, 18: 2}
PWM_ALT = {12: "a0", 13: "a0", 18: "a3"}
PWM_CHIP = None            # None = automatisch zoeken

VOLLE_STAPPEN = 200        # 1,8° per stap
MICROSTAPPEN = {"A": 32, "B": 32, "C": 32}   # jumpers op de driver: M0=3,3V M1=GND M2=3,3V
OMKEREN = {"A": False, "B": False, "C": False}

REGEL_HZ = 100
MIN_FREQ = 20              # stappen/s
MAX_FREQ = 4000            # stappen/s (zelfde grens als dev2.py)


# ---------------------------------------------------------------------------
# Hardware-PWM (overgenomen uit dev2.py)
# ---------------------------------------------------------------------------
def zoek_pwm_chip():
    if PWM_CHIP is not None:
        pad = f"/sys/class/pwm/pwmchip{PWM_CHIP}"
        return pad if os.path.isdir(pad) else None
    for chip in sorted(glob.glob("/sys/class/pwm/pwmchip*")):
        try:
            apparaat = os.path.realpath(os.path.join(chip, "device"))
            with open(os.path.join(chip, "npwm")) as f:
                kanalen = int(f.read())
        except (OSError, ValueError):
            continue
        if "98000.pwm" in apparaat and kanalen >= 3:
            return chip
    return None


def zet_pin_op_pwm(pin):
    try:
        subprocess.run(["pinctrl", "set", str(pin), PWM_ALT[pin]],
                       check=True, capture_output=True)
        uit = subprocess.run(["pinctrl", "get", str(pin)],
                             capture_output=True, text=True).stdout
        return "PWM" in uit
    except (OSError, subprocess.CalledProcessError):
        return False


class HardwarePWM:
    """Stappulsen uit de PWM van de Pi: geen haperingen door Python."""

    def __init__(self, chip, kanaal):
        self.chip = chip
        self.kanaal = kanaal
        self.pad = f"{chip}/pwm{kanaal}"
        if not os.path.isdir(self.pad):
            self._schrijf(f"{chip}/export", kanaal)
            for _ in range(50):
                if os.access(f"{self.pad}/period", os.W_OK):
                    break
                time.sleep(0.02)
        self._schrijf(f"{self.pad}/enable", 0)
        with open(f"{self.pad}/period") as f:
            self.periode_ns = int(f.read())
        if self.periode_ns <= 0:
            self.periode_ns = 10_000_000
            self._schrijf(f"{self.pad}/period", self.periode_ns)
            self._schrijf(f"{self.pad}/duty_cycle", self.periode_ns // 2)
        self.aan = False
        self.freq = 1e9 / self.periode_ns
        self.teller = 0.0
        self.sinds = time.monotonic()

    def _schrijf(self, pad, waarde):
        with open(pad, "w") as f:
            f.write(str(waarde))

    def _tel(self):
        nu = time.monotonic()
        if self.aan:
            self.teller += (nu - self.sinds) * self.freq
        self.sinds = nu

    def verplaatsing(self):
        self._tel()
        n, self.teller = self.teller, 0.0
        return n

    def zet_snelheid(self, f):
        self._tel()
        nieuw = int(round(1e9 / f))
        if nieuw >= self.periode_ns:
            self._schrijf(f"{self.pad}/period", nieuw)
            self._schrijf(f"{self.pad}/duty_cycle", nieuw // 2)
        else:
            self._schrijf(f"{self.pad}/duty_cycle", nieuw // 2)
            self._schrijf(f"{self.pad}/period", nieuw)
        self.periode_ns = nieuw
        self.freq = 1e9 / nieuw

    def start(self):
        if not self.aan:
            self._tel()
            self._schrijf(f"{self.pad}/enable", 1)
            self.aan = True

    def stop(self):
        if self.aan:
            self._tel()
            self._schrijf(f"{self.pad}/enable", 0)
            self.aan = False

    def sluit(self):
        try:
            self.stop()
            self._schrijf(f"{self.chip}/unexport", self.kanaal)
        except OSError:
            pass


class SimPWM(HardwarePWM):
    def __init__(self):
        self.aan = False
        self.freq = 100.0
        self.teller = 0.0
        self.sinds = time.monotonic()

    def zet_snelheid(self, f):
        self._tel()
        self.freq = float(f)

    def start(self):
        self._tel()
        self.aan = True

    def stop(self):
        self._tel()
        self.aan = False

    def sluit(self):
        pass


class SimPin:
    def __init__(self, waarde=False):
        self.value = int(waarde)

    def on(self):
        self.value = 1

    def off(self):
        self.value = 0

    def close(self):
        pass


def maak_uitgang(pin, sim, waarde=False):
    if isinstance(pin, (list, tuple)):
        return Groep([maak_uitgang(p, sim, waarde) for p in pin])
    if sim:
        return SimPin(waarde)
    from gpiozero import OutputDevice
    return OutputDevice(pin, initial_value=waarde)


class Groep:
    """Meerdere pinnen die altijd samen hetzelfde doen (bv. SLP van elke driver apart)."""
    def __init__(self, delen):
        self.delen = delen

    def on(self):
        for d in self.delen:
            d.on()

    def off(self):
        for d in self.delen:
            d.off()

    def close(self):
        for d in self.delen:
            try:
                d.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Eén as
# ---------------------------------------------------------------------------
class As:
    def __init__(self, naam, machine, chip, sim):
        self.naam = naam
        self.m = machine
        self.spr = VOLLE_STAPPEN * MICROSTAPPEN[naam]   # stappen per omwenteling
        step = PINNEN[naam]["step"]
        if sim:
            self.pwm = SimPWM()
        else:
            if chip is None or not zet_pin_op_pwm(step):
                raise RuntimeError(f"GPIO{step}: hardware-PWM niet beschikbaar. "
                                   "Controleer de PWM-overlay in /boot/firmware/config.txt.")
            self.pwm = HardwarePWM(chip, PWM_CHANNEL[step])
        self.dir = maak_uitgang(PINNEN[naam]["dir"], sim)
        self.lock = threading.Lock()
        self.positie = 0.0     # stappen
        self.v = 0.0           # stappen/s met teken
        self.bezig = False
        self.modus = "Stil"
        self._zacht = threading.Event()
        self._hard = threading.Event()
        self._draad = None

    def start(self, richting, totaal, continu, modus):
        if self.bezig:
            return f"Motor {self.naam} draait al – eerst stoppen"
        if not self.m.drivers_aan:
            self.m.zet_drivers(True)
        self._zacht.clear()
        self._hard.clear()
        self.bezig = True
        self.modus = modus
        self._draad = threading.Thread(target=self._lus,
                                       args=(richting, totaal, continu), daemon=True)
        self._draad.start()
        return ""

    def zacht_stop(self):
        self._zacht.set()

    def hard_stop(self):
        self._hard.set()
        if self._draad:
            self._draad.join(timeout=1)
        self.pwm.stop()

    def _lus(self, richting, totaal, continu):
        dt = 1 / REGEL_HZ
        gedaan = 0.0
        v = 0.0
        try:
            hoog = (richting > 0) != OMKEREN[self.naam]
            self.dir.on() if hoog else self.dir.off()
            time.sleep(0.001)
            while not self._hard.is_set():
                stap = self.pwm.verplaatsing()
                gedaan += stap
                with self.lock:
                    self.positie += richting * stap
                rest = None if continu else totaal - gedaan
                if rest is not None and rest <= 0.5:
                    break
                doel = min(self.m.rpm / 60 * self.spr, MAX_FREQ)
                a = self.m.accel / 60 * self.spr
                if a <= 0:
                    if self._zacht.is_set():
                        break
                    v = doel
                elif self._zacht.is_set():
                    v -= a * dt
                    if v < MIN_FREQ:
                        break
                elif rest is not None and v * v / (2 * a) >= rest:
                    v = v - a * dt              # afremmen voor het doel
                elif v < doel:
                    v = min(doel, v + a * dt)
                else:
                    v = max(doel, v - a * dt)
                v = max(v, MIN_FREQ)
                if rest is not None:
                    v = min(v, max(MIN_FREQ, rest * REGEL_HZ))  # niet voorbij het doel
                self.pwm.zet_snelheid(v)
                self.pwm.start()
                with self.lock:
                    self.v = richting * v
                self._hard.wait(dt)
        except Exception as fout:
            self.m.melding = f"Motor {self.naam}: {fout}"
        finally:
            self.pwm.stop()
            stap = self.pwm.verplaatsing()
            with self.lock:
                self.positie += richting * stap
                self.v = 0.0
            self.bezig = False
            self.modus = "Stil"

    def status(self):
        with self.lock:
            pos, v = self.positie, self.v
        return {"graden": pos / self.spr * 360, "toer": pos / self.spr,
                "stappen": round(pos), "rpm": v / self.spr * 60,
                "bezig": self.bezig, "modus": self.modus}

    def nul(self):
        with self.lock:
            self.positie = 0.0

    def sluit(self):
        self.hard_stop()
        self.pwm.sluit()
        self.dir.close()


# ---------------------------------------------------------------------------
# Machine: drie assen + gedeelde ENABLE/SLEEP
# ---------------------------------------------------------------------------
class Machine:
    def __init__(self, sim=False):
        self.sim = sim
        self.rpm = 10.0
        self.accel = 20.0      # tpm per seconde
        self.drivers_aan = False
        self.melding = ""
        chip = None if sim else zoek_pwm_chip()
        if not sim and chip is None:
            raise RuntimeError("Geen hardware-PWM gevonden (98000.pwm). "
                               "Controleer de PWM-overlay in /boot/firmware/config.txt.")
        self.enable = maak_uitgang(ENABLE, sim, True)    # hoog = drivers uit
        self.sleep = maak_uitgang(SLEEP, sim, False)     # laag = slapen
        self.assen = {}
        try:
            for naam in PINNEN:
                self.assen[naam] = As(naam, self, chip, sim)
        except Exception:
            self.sluit()
            raise

    def zet_drivers(self, aan):
        if aan:
            self.sleep.on()
            time.sleep(WAKKER_WACHT)
            self.enable.off()
            self.drivers_aan = True
            return "Drivers aan · motoren houden vast"
        for a in self.assen.values():
            a.hard_stop()
        self.enable.on()
        self.sleep.off()
        self.drivers_aan = False
        return "Drivers uit · assen draaien vrij"

    def noodstop(self):
        self.zet_drivers(False)
        return "NOODSTOP · alle pulsen gestopt, drivers uit"

    def sluit(self):
        for a in self.assen.values():
            try:
                a.sluit()
            except Exception:
                pass
        for p in (self.enable, self.sleep):
            if p is not None:
                try:
                    p.on() if p is self.enable else p.off()
                    p.close()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# Touchscreen
# ---------------------------------------------------------------------------
BG, CARD, FG, MUTED = "#0a0f15", "#121b26", "#e4edf4", "#94a8ba"
BLUE, GREEN, RED, GREY, CYAN = "#2f6fdf", "#1f9d55", "#d63a3a", "#2a3644", "#62d7dc"
AS_KLEUR = {"A": "#b9a0ff", "B": "#64d8a1", "C": "#f4c367"}


class App:
    def __init__(self, root, m, volledig=True, boven=False):
        import tkinter as tk
        self.tk, self.root, self.m = tk, root, m
        self.gekozen = "A"
        root.title("MOTIO drivertest")
        root.configure(bg=BG)
        if volledig:
            root.attributes("-fullscreen", True)
        else:
            root.geometry("800x600")
        if boven:   # gestart vanuit MOTIO: boven het MOTIO-scherm blijven
            root.attributes("-topmost", True)
            root.after(300, lambda: (root.lift(), root.focus_force()))
        root.bind("<Escape>", lambda e: self.stop_app())
        root.protocol("WM_DELETE_WINDOW", self.stop_app)

        h = root.winfo_screenheight() if volledig else 600
        s = max(11, h // 40)
        self.f = ("DejaVu Sans", s)
        self.fb = ("DejaVu Sans", s, "bold")
        self.fbig = ("DejaVu Sans", int(s * 1.6), "bold")
        self.fsmall = ("DejaVu Sans", int(s * 0.8))
        self.pad = max(4, s // 3)

        root.grid_columnconfigure(0, weight=1)
        root.grid_columnconfigure(1, weight=1)
        root.grid_rowconfigure(1, weight=1)
        self._assen()
        self._links()
        self._rechts()
        self.msg = tk.StringVar()
        tk.Label(root, textvariable=self.msg, bg=BG, fg=MUTED, font=self.fsmall,
                 anchor="w").grid(row=2, column=0, columnspan=2, sticky="ew",
                                  padx=self.pad * 2, pady=(0, self.pad))
        self._msg_tijd = 0
        self.zeg("Kies een motor (A, B of C) en druk op een beweging"
                 + ("  ·  SIMULATIE" if m.sim else ""))
        self.ververs()

    # -- hulpjes --
    def kaart(self, ouder, titel, rij, kol=0):
        fr = self.tk.Frame(ouder, bg=CARD, padx=self.pad * 2, pady=self.pad)
        fr.grid(row=rij, column=kol, sticky="nsew", padx=self.pad, pady=self.pad)
        if titel:
            self.tk.Label(fr, text=titel.upper(), bg=CARD, fg=MUTED,
                          font=self.fsmall).pack(anchor="w")
        return fr

    def knop(self, ouder, tekst, actie, bg=GREY, font=None, fg=FG):
        return self.tk.Button(ouder, text=tekst, command=actie, bg=bg, fg=fg,
                              activebackground=bg, activeforeground=fg,
                              font=font or self.fb, relief="flat", bd=0,
                              highlightthickness=0, padx=self.pad, pady=self.pad * 2)

    def zeg(self, tekst):
        if tekst:
            self.msg.set(tekst)
            self._msg_tijd = time.time()

    @property
    def as_(self):
        return self.m.assen[self.gekozen]

    # -- bovenaan: drie motoren --
    def _assen(self):
        tk = self.tk
        balk = tk.Frame(self.root, bg=BG)
        balk.grid(row=0, column=0, columnspan=2, sticky="ew", padx=self.pad)
        self.tegels = {}
        for i, naam in enumerate(PINNEN):
            balk.grid_columnconfigure(i, weight=1)
            fr = tk.Frame(balk, bg=CARD, padx=self.pad * 2, pady=self.pad,
                          highlightthickness=3, highlightbackground=CARD)
            fr.grid(row=0, column=i, sticky="nsew", padx=self.pad, pady=self.pad)
            kop = tk.Label(fr, text=f"MOTOR {naam}", bg=CARD, fg=AS_KLEUR[naam], font=self.fb)
            hoek = tk.Label(fr, bg=CARD, fg=FG, font=self.fbig)
            info = tk.Label(fr, bg=CARD, fg=MUTED, font=self.fsmall)
            for w in (kop, hoek, info):
                w.pack(anchor="w")
            for w in (fr, kop, hoek, info):
                w.bind("<Button-1>", lambda e, n=naam: self.kies(n))
            self.tegels[naam] = (fr, hoek, info)

    def kies(self, naam):
        self.gekozen = naam
        self.zeg(f"Motor {naam} gekozen")

    # -- links: snelheid en drivers --
    def _links(self):
        tk = self.tk
        kol = tk.Frame(self.root, bg=BG)
        kol.grid(row=1, column=0, sticky="nsew")
        kol.grid_columnconfigure(0, weight=1)
        sp = self.kaart(kol, "Snelheid (toeren/min)", 0)
        self._schuif(sp, 1, MAX_FREQ * 60 // (VOLLE_STAPPEN * max(MICROSTAPPEN.values())),
                     self.m.rpm, lambda v: setattr(self.m, "rpm", v), 1)
        ac = self.kaart(kol, "Acceleratie (tpm per s, 0 = geen)", 1)
        self._schuif(ac, 0, 100, self.m.accel, lambda v: setattr(self.m, "accel", v), 5)

        dr = self.kaart(kol, "Drivers (ENABLE + SLEEP, alle drie)", 2)
        rij = tk.Frame(dr, bg=CARD)
        rij.pack(fill="x", pady=(self.pad, 0))
        rij.grid_columnconfigure(0, weight=1)
        rij.grid_columnconfigure(1, weight=1)
        self.drv_knop = self.knop(rij, "Drivers aan", self.wissel_drivers)
        self.drv_knop.grid(row=0, column=0, sticky="ew", padx=(0, self.pad))
        self.knop(rij, "Positie op 0", self.nul).grid(row=0, column=1, sticky="ew")
        self.drv_tekst = tk.Label(dr, bg=CARD, fg=MUTED, font=self.fsmall, anchor="w")
        self.drv_tekst.pack(anchor="w", pady=(self.pad, 0))

    def _schuif(self, ouder, lo, hi, waarde, actie, stap):
        tk = self.tk
        rij = tk.Frame(ouder, bg=CARD)
        rij.pack(fill="x")
        rij.grid_columnconfigure(1, weight=1)
        sc = tk.Scale(rij, from_=lo, to=hi, orient="horizontal", resolution=1,
                      font=self.fb, bg=CARD, fg=FG, troughcolor=GREY,
                      activebackground=BLUE, highlightthickness=0, bd=0,
                      sliderrelief="flat", width=self.pad * 5,
                      sliderlength=self.pad * 8, command=lambda v: actie(float(v)))
        sc.set(waarde)

        def duw(d):
            sc.set(min(hi, max(lo, sc.get() + d)))
        self.knop(rij, "−", lambda: duw(-stap), font=self.fbig).grid(row=0, column=0, sticky="ns")
        sc.grid(row=0, column=1, sticky="ew", padx=self.pad)
        self.knop(rij, "+", lambda: duw(stap), font=self.fbig).grid(row=0, column=2, sticky="ns")

    # -- rechts: bewegen --
    def _rechts(self):
        tk = self.tk
        kol = tk.Frame(self.root, bg=BG)
        kol.grid(row=1, column=1, sticky="nsew")
        kol.grid_columnconfigure(0, weight=1)
        kol.grid_rowconfigure(2, weight=1)

        self.mv_titel = self.kaart(kol, "", 0)
        self.mv_label = tk.Label(self.mv_titel, bg=CARD, fg=MUTED, font=self.fsmall)
        self.mv_label.pack(anchor="w")
        rooster = tk.Frame(self.mv_titel, bg=CARD)
        rooster.pack(fill="x", pady=(self.pad, 0))
        bewegingen = [[("◀ 1 toer", -1), ("◀ 90°", -0.25), ("◀ 1 stap", "-s")],
                      [("1 stap ▶", "s"), ("90° ▶", 0.25), ("1 toer ▶", 1)]]
        for r, lijn in enumerate(bewegingen):
            for c, (tekst, x) in enumerate(lijn):
                rooster.grid_columnconfigure(c, weight=1)
                self.knop(rooster, tekst, lambda x=x: self.beweeg(x), bg=BLUE).grid(
                    row=r, column=c, sticky="ew", padx=2, pady=2)

        cn = self.kaart(kol, "Continu draaien", 1)
        rij = tk.Frame(cn, bg=CARD)
        rij.pack(fill="x", pady=(self.pad, 0))
        for c in range(3):
            rij.grid_columnconfigure(c, weight=1)
        self.knop(rij, "⟲ Links", lambda: self.continu(-1), bg=GREEN).grid(row=0, column=0, sticky="ew", padx=2)
        self.knop(rij, "Stop", self.stop).grid(row=0, column=1, sticky="ew", padx=2)
        self.knop(rij, "Rechts ⟳", lambda: self.continu(1), bg=GREEN).grid(row=0, column=2, sticky="ew", padx=2)

        onder = tk.Frame(kol, bg=BG)
        onder.grid(row=2, column=0, sticky="nsew", padx=self.pad, pady=self.pad)
        onder.grid_columnconfigure(0, weight=3)
        onder.grid_columnconfigure(1, weight=1)
        onder.grid_rowconfigure(0, weight=1)
        self.knop(onder, "NOODSTOP", lambda: self.zeg(self.m.noodstop()),
                  bg=RED, font=self.fbig).grid(row=0, column=0, sticky="nsew", padx=(0, self.pad))
        self.knop(onder, "Afsluiten", self.stop_app, font=self.f).grid(row=0, column=1, sticky="nsew")

    # -- acties --
    def beweeg(self, x):
        a = self.as_
        if x in ("s", "-s"):
            richting, stappen = (1 if x == "s" else -1), 1
        else:
            richting, stappen = (1 if x > 0 else -1), round(abs(x) * a.spr)
        tekst = "rechtsom" if richting > 0 else "linksom"
        self.zeg(a.start(richting, stappen, False, tekst) or f"Motor {a.naam} {tekst}…")

    def continu(self, richting):
        a = self.as_
        self.zeg(a.start(richting, 0, True, "continu " + ("rechts" if richting > 0 else "links"))
                 or f"Motor {a.naam} draait continu")

    def stop(self):
        for a in self.m.assen.values():
            a.zacht_stop()
        self.zeg("Afremmen…")

    def nul(self):
        self.as_.nul()
        self.zeg(f"Motor {self.gekozen}: positie op 0")

    def wissel_drivers(self):
        self.zeg(self.m.zet_drivers(not self.m.drivers_aan))

    def ververs(self):
        for naam, (fr, hoek, info) in self.tegels.items():
            st = self.m.assen[naam].status()
            hoek.config(text=f"{st['graden']:.1f}°")
            info.config(text=f"{st['rpm']:.1f} tpm · {st['stappen']} st"
                        + (" · " + st["modus"] if st["bezig"] else ""))
            fr.config(highlightbackground=AS_KLEUR[naam] if naam == self.gekozen else CARD)
        a = self.as_
        self.mv_label.config(text=f"VERPLAATSEN · MOTOR {a.naam} (1/{MICROSTAPPEN[a.naam]}, "
                                  f"{a.spr} stappen per toer)", fg=AS_KLEUR[a.naam])
        aan = self.m.drivers_aan
        self.drv_knop.config(text="Drivers uit" if aan else "Drivers aan",
                             bg=GREEN if aan else GREY)
        self.drv_tekst.config(text="Aan: motoren houden vast en worden warm" if aan
                              else "Uit: krukken en plateau draaien vrij")
        if self.m.melding:
            self.zeg(self.m.melding)
            self.m.melding = ""
        elif time.time() - self._msg_tijd > 5:
            self.msg.set("Klaar" + ("  ·  SIMULATIE" if self.m.sim else ""))
        self.root.after(100, self.ververs)

    def stop_app(self):
        self.m.sluit()
        self.root.destroy()


def main():
    ap = argparse.ArgumentParser(description="MOTIO drivertest")
    ap.add_argument("--sim", action="store_true", help="zonder GPIO")
    ap.add_argument("--window", action="store_true", help="venster i.p.v. volledig scherm")
    ap.add_argument("--boven", action="store_true", help="altijd boven andere vensters (vanuit MOTIO)")
    args = ap.parse_args()
    try:
        m = Machine(sim=args.sim)
    except Exception as fout:
        print("Starten mislukt:", fout)
        print("Draait dev2.py of motio.py nog? Stop die eerst.")
        return
    import tkinter as tk
    root = tk.Tk()
    App(root, m, volledig=not args.window, boven=args.boven)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        m.sluit()


if __name__ == "__main__":
    main()
'''


def start_drivertest():
    """Voert het ingebouwde testprogramma uit, alsof het een apart bestand is."""
    sys.argv = ["motio_drivertest"] + [a for a in sys.argv[1:] if a != "--drivertest"]
    exec(compile(DRIVERTEST, "motio_drivertest.py", "exec"), {"__name__": "__main__"})



if __name__ == "__main__":
    main()
    