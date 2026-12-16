# Motio op de Raspberry Pi 5

## 1. Alleen MotioMenu.py kopiëren

Jullie gebruiken **Software/Pi-Interface/MotioMenu.py**. Kopieer alleen dat bestand naar een map op de Pi, bijvoorbeeld `/home/motio`. De bediening, simulatie, motorbesturing en drivertest zitten er allemaal in.

De bestanden dev.py, dev2.py, motio.py, de losse simulator en de CAD-scripts hoeven niet mee. Ook motio_drivertest.py is geen apart bestand: dat testprogramma zit in MotioMenu.py.

Op de Pi zijn Python 3, gpiozero, pinctrl, Chromium en tkinter nodig. Als gpiozero of tkinter ontbreekt:

```bash
sudo apt install python3-gpiozero python3-tk
```

## 2. Starten

Open een terminal in de map met MotioMenu.py:

```bash
python3 MotioMenu.py
```

Chromium opent de bediening schermvullend op `http://localhost:8080/`. Start je via SSH, dan opent er geen browser en toont de terminal het adres. Voor een demo zonder GPIO:

```bash
python3 MotioMenu.py --demo
```

Op Windows gebruik je `python` in plaats van `python3`. Open het adres daar zelf in een browser als dat niet automatisch gebeurt.

## 3. Bedrading en PWM

MotioMenu.py rekent met **1/8 microstepping**: 1.600 pulsen per omwenteling. Stel dat op elke DRV8825-driver zo in:

| M0 | M1 | M2 |
| --- | --- | --- |
| 3,3 V | 3,3 V | GND |

**Let op:** de drivers van de machine staan op 1/8, maar de tekening van het aansluitschema en de aansluit-PDF tonen nog de oude instelling 1/32 (M1 aan GND, M2 aan 3,3 V). Volg voor M0, M1 en M2 de tabel hierboven. Controleer een nieuw aangesloten driver met de motortest in [deel 6](#6-losse-motortest-en-diagnose).

De motorvoeding is 12 V. De drie SLEEP-pinnen **GPIO17, GPIO24 en GPIO25** worden samen in- en uitgeschakeld.

Gebruik de [GPIO-tabel](../Hardware/Schemas/README.md#gpio-tabel) voor de STEP-, DIR-, SLEEP- en ENABLE-pinnen.

Voor de STEP-pinnen GPIO12, GPIO13 en GPIO18 gebruikt het programma PWM-kanalen 0, 1 en 2 van de RP1-controller. Controleer op de Pi:

```bash
pinctrl funcs 12
pinctrl funcs 13
pinctrl funcs 18
ls /sys/class/pwm/
```

Deze opdrachten tonen de beschikbare functies; ze schakelen PWM niet in. De PWM-overlay moet aan staan in `/boot/firmware/config.txt` en de PWM-controller moet beschrijfbaar zijn. MotioMenu.py zet de drie pinnen daarna zelf op PWM. MotioMenu.py valt niet automatisch terug op softwarepulsen. `--software` is alleen voor langzame diagnose, tot 200 Hz.

## 4. Bedienen

1. Kies in het hoofdmenu **Patroon**, **Woord** (maximaal 8 letters) of **Zelf maken**. Maak je keuze en druk op **Volgende →**.
2. Zet de machine klaar zoals op het scherm:
   - leg een nieuw blad papier;
   - zet de pen in het midden van het papier;
   - draai de rode streep van de schijf naar 0°;
   - zet armen A en B zoals op de tekening.
3. Druk op **✓ Staat goed START TEKENEN**. De motoren gaan nu aan en de pen gaat eerst naar het startpunt. Blijf van de machine af.
4. Tijdens het tekenen onderbreekt **PAUZE** de beweging en gaat **VERDER** door. **STOP** stopt de tekening; die kan je daarna niet meer voortzetten. Tijdens een pauze vraagt STOP eerst om bevestiging.
5. Bij **Klaar!** gaan de motoren na ongeveer 1,5 seconde vanzelf uit. Til de pen op, neem je tekening weg en druk op **Hoofdmenu**.

Zet de machine voor elke tekening opnieuw klaar, ook na STOP. De code meet geen echte aspositie en gaat ervan uit dat de beginstand klopt.

**⚙ Testkruis** in het hoofdmenu tekent een kruis met vier lijnen van 90 mm om de machine na te meten. **Bovenaanzicht** toont tijdens het tekenen de armen, de schijf en de motorsnelheden.

Rechtsboven verschijnt alleen een melding als er iets bijzonders is: **DEMO** (er beweegt niets) of **GEEN VERBINDING**.

Het tempo staat vast op **4** en is niet op het scherm aan te passen. Trager starten kan met `--snelheid`. De planning blijft binnen de ingestelde motorgrenzen: A 8 tpm, B 10 tpm en C 10 tpm.

## 5. Het ingebouwde drivertestprogramma

Ga naar het hoofdmenu en kies **Afsluiten → code 9999**. Het programma geeft de GPIO-pinnen vrij, sluit de browser en opent het testvenster. Sluit je dat venster, dan komt de gewone bediening terug.

Rechtstreeks starten kan ook. Sluit dan eerst de gewone bediening, zodat één programma de pinnen gebruikt:

```bash
python3 MotioMenu.py --drivertest
```

Zonder GPIO bekijken:

```bash
python3 MotioMenu.py --drivertest --sim
```

Dit is het actuele testprogramma. Het oudere losse testprogramma in Software/TestCode is verwijderd.

## 6. Losse motortest en diagnose

Koppel voor een losse omwentelingstest eerst de mechanica los:

```bash
python3 MotioMenu.py --test A --mechanica-los
```

Vervang A door B of C. Het programma geeft 1.600 pulsen: precies één omwenteling bij 1/8 microstepping. Controleer dat visueel. Draait de as maar een kwart toer, dan staat die driver op 1/32. De gedeelde ENABLE kan ook de andere motoren bekrachtigen.

Voor bedrading en PWM bestaat ook:

```bash
python3 MotioMenu.py --diagnose
```

**Deze diagnose beweegt de motoren:** achtereenvolgens een kwart toer, met een vraag na elke motor. Haal vooraf de krukken eraf; met de mechaniek eraan kan motor A niet ver draaien.

## 7. Opties en lokale bestanden

| Optie | Gebruik |
| --- | --- |
| `--demo` | Gewone bediening zonder GPIO |
| `--geen-browser` | De browser zelf openen |
| `--poort 8081` | Een andere serverpoort gebruiken |
| `--host 0.0.0.0` | Ook bedienen vanaf een ander toestel in het netwerk |
| `--software` | Langzame GPIO-diagnose tot 200 Hz |
| `--blad` | Een kalibratieblad als SVG maken |
| `--snelheid 2` | Een ander tempo kiezen, van 0,25 tot 4; standaard is 4 |
| `--drivertest` | Alleen het ingebouwde testvenster openen |
| `--test A --mechanica-los` | Eén losse motor een omwenteling laten draaien |
| `--diagnose` | Pinnen tonen en elke motor een kwart toer laten draaien |

Bij de gewone bediening wordt naast MotioMenu.py automatisch **motio_log.txt** aangemaakt. Bekijk de laatste meldingen met `tail -n 50 motio_log.txt`.

Een bestaande **motio_kalibratie.json** bevat de echte maten van de machine. MotioMenu.py leest dit bestand, maar maakt of wijzigt het niet. Laat dat bestand staan als je MotioMenu.py vervangt; zonder dit bestand worden standaardmaten gebruikt. Met `--blad` kun je **motio_kalibratieblad.svg** maken. Er hoeven geen andere bronbestanden mee naar de Pi.

## 8. Afsluiten en automatisch starten

Afsluiten kan met **Ctrl+C** in de terminal of in het hoofdmenu met **Afsluiten → code 1234**. Het losse drivertestvenster sluit je met zijn eigen knop Afsluiten of Esc.

Als de Pi automatisch opstart, moet het bestaande startcommando naar MotioMenu.py wijzen, bijvoorbeeld `python3 /home/motio/MotioMenu.py`. Controleer dit zo nodig met:

```bash
nano ~/.config/autostart/motio.desktop
```

Start geen oudere motio.py, dev.py of dev2.py naast de huidige bediening.
