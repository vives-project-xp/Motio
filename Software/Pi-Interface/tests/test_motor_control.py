"""Motorregeling zonder GPIO: python -m unittest discover -s Software/Pi-Interface/tests -v."""

import math
from pathlib import Path
import runpy
import tempfile
import threading
import time
import types
import unittest


DEV2 = Path(__file__).resolve().parents[1] / "dev2.py"


class Klok:
    def __init__(self):
        self.nu = 0.0

    def monotonic(self):
        return self.nu

    def sleep(self, duur):
        self.nu += duur


class Gebeurtenis:
    def __init__(self, klok, vanaf=math.inf, timeout=30):
        self.klok, self.vanaf, self.timeout = klok, vanaf, timeout

    def is_set(self):
        if self.klok.nu > self.timeout:
            raise TimeoutError("Testbeweging komt niet tot stilstand")
        return self.klok.nu >= self.vanaf

    def wait(self, duur):
        self.klok.sleep(duur)
        return self.is_set()


class MotorRegelingTest(unittest.TestCase):
    def setUp(self):
        # run_path geeft een kopie terug; functies behouden hun oorspronkelijke globals.
        geladen = runpy.run_path(str(DEV2))
        self.motor = geladen["As"].regel.__globals__
        self.klok = Klok()
        self.motor["time"] = self.klok
        self.motor["DEMO"] = True
        klok = self.klok
        basis = self.motor["HardwareStappen"]

        class PWM(basis):
            def __init__(self):
                self.pad = "pwm0"
                self.aan = False
                self.freq = 100.0
                self.periode_ns = 10_000_000
                self.teller = 0.0
                self.sinds = klok.nu
                self.writes = []

            def _schrijf(self, pad, waarde):
                self.writes.append((klok.nu, pad.rsplit("/", 1)[-1], waarde))

            @property
            def starts(self):
                return sum(naam == "enable" and waarde == 1 for _, naam, waarde in self.writes)

            @property
            def stops(self):
                return sum(naam == "enable" and waarde == 0 for _, naam, waarde in self.writes)

        self.PWM = PWM
        self.motor["maak_stappen"] = lambda pin, chip: PWM()

    def as_(self, naam="A"):
        as_ = self.motor["As"](naam, None)
        as_.synchroniseer(0.0)
        return as_

    def test_langzaam_blijft_continu_in_beide_richtingen(self):
        for naam in "ABC":
            for snelheid in (0.1, 0.5, 1, 5, 10, 106.6667, -0.5, -5, -10):
                with self.subTest(as_=naam, snelheid=snelheid):
                    self.klok.nu = 0.0
                    as_ = self.as_(naam)
                    for i in range(1, 1001):
                        self.klok.nu = i / 100
                        as_.regel(self.klok.nu, snelheid * self.klok.nu, snelheid)
                    self.assertEqual(as_.stappen.starts, 1)
                    self.assertEqual(as_.stappen.stops, 0)
                    self.assertLess(abs(as_.freq - snelheid), 0.1)
                    self.assertLess(abs(as_.doel - as_.positie), 1)

    def test_pwm_schrijft_alleen_gewijzigde_periode(self):
        pwm = self.PWM()
        pwm.zet_snelheid(10)
        pwm.start()
        for _ in range(50):
            self.klok.sleep(0.01)
            pwm.zet_snelheid(10)
            pwm.start()
        self.assertEqual([(n, v) for _, n, v in pwm.writes],
                         [("period", 100_000_000), ("enable", 1)])
        pwm.zet_snelheid(10.01)  # Ook een kleine wijziging direct doorgeven.
        self.assertAlmostEqual(pwm.freq, 10.01, places=6)
        self.assertEqual(pwm.starts, 1)
        self.assertEqual(pwm.stops, 0)

    def test_pwm_initialisatie_met_bestaande_duty(self):
        with tempfile.TemporaryDirectory() as map_:
            kanaal = Path(map_) / "pwm0"
            kanaal.mkdir()
            for naam, inhoud in (("period", "100000000"), ("duty_cycle", "50000000"), ("enable", "1")):
                (kanaal / naam).write_text(inhoud)
            pwm = self.motor["HardwareStappen"](map_, 0)
            self.assertEqual((kanaal / "duty_cycle").read_text(), "10000")
            self.assertEqual((kanaal / "enable").read_text(), "0")
            pwm.zet_snelheid(5)
            self.assertEqual((kanaal / "period").read_text(), "200000000")
            self.assertEqual((kanaal / "duty_cycle").read_text(), "10000")

    def test_softwarediagnose_stopt_ook_tijdens_een_lange_pulsperiode(self):
        gestart = threading.Event()

        class Pin:
            value = False

            def on(self):
                self.value = True
                gestart.set()

            def off(self):
                self.value = False

        pin = Pin()
        self.motor["time"] = time
        self.motor["maak_uitgang"] = lambda *args: pin
        pulsen = self.motor["SoftwareStappen"](12)
        pulsen.zet_snelheid(0.1)  # Een periode van tien seconden.
        try:
            pulsen.start()
            self.assertTrue(gestart.wait(1))
            pulsen.stop()
            self.assertIsNone(pulsen.draad)
            self.assertFalse(pin.value)
        finally:
            pulsen.stop()

    def test_versnelling_gebruikt_echte_tijd_en_richting_wisselt_via_nul(self):
        as_ = self.as_()
        as_.amax = 100
        vorig = 0.0
        richtingen = []
        origineel = as_.zet_richting

        def richting(waarde):
            if waarde != as_.richting:
                self.assertFalse(as_.stappen.aan)
                richtingen.append(waarde)
            origineel(waarde)

        as_.zet_richting = richting
        nul_gezien = False
        vorige_tijd = None
        for i in range(150):
            dt = (0.005, 0.01, 0.017)[i % 3]
            self.klok.sleep(dt)
            gevraagd = 50 if i < 75 else -50
            regel_tijd = self.klok.nu
            as_.stuur_snelheid(gevraagd, regel_tijd)
            grens = 1 if vorige_tijd is None else as_.amax * (regel_tijd - vorige_tijd)
            vorige_tijd = regel_tijd
            self.assertLessEqual(abs(as_.freq - vorig), grens + 1e-5)
            if i >= 75 and as_.freq == 0:
                nul_gezien = True
            if vorig * as_.freq < 0:
                self.fail("Directe richtingswissel zonder stilstand")
            vorig = as_.freq
        self.assertTrue(nul_gezien)
        self.assertEqual(richtingen, [1, -1])

    def test_stilstaand_doel_remt_af_en_blijft_stil(self):
        as_ = self.as_()
        for i in range(1, 101):
            self.klok.nu = i / 100
            as_.regel(self.klok.nu, 10 * self.klok.nu, 10)
        doel = as_.positie
        for i in range(101, 501):
            self.klok.nu = i / 100
            as_.regel(self.klok.nu, doel, 0)
        self.assertEqual(as_.stappen.starts, 1)
        self.assertEqual(as_.stappen.stops, 1)
        self.assertEqual(as_.freq, 0)

    def test_schattingsfout_keert_een_langzame_baan_niet_om(self):
        as_ = self.as_()
        as_.positie = 2.0  # Een geschatte voorsprong, geen encoderwaarneming.
        for i in range(1, 101):
            self.klok.nu = i / 100
            as_.regel(self.klok.nu, 0.1 * self.klok.nu, 0.1)
            self.assertGreaterEqual(as_.freq, 0.08 - 1e-8)
            self.assertLessEqual(as_.freq, 0.12 + 1e-8)
        self.assertEqual(as_.stappen.starts, 1)
        self.assertEqual(as_.stappen.stops, 0)

    def test_finite_bewegingen_en_zacht_stoppen(self):
        for stappen, richting, rpm, accel in ((1, 1, 0.01, 20), (1, -1, 10, 20),
                                               (1600, 1, 10, 20), (6400, -1, 10, 20),
                                               (100, 1, 1, 0)):
            with self.subTest(stappen=stappen, richting=richting, rpm=rpm, accel=accel):
                self.klok.nu = 0.0
                as_ = self.as_()
                as_.vmax = self.motor["MAX_FREQ"]
                self.motor["test_beweging"](as_, richting, stappen, False, lambda: rpm,
                                              lambda: accel, Gebeurtenis(self.klok),
                                              Gebeurtenis(self.klok), threading.Lock())
                as_.verplaatsing_bijwerken()
                self.assertLessEqual(abs(as_.positie - richting * stappen), 0.5)
                self.assertEqual(as_.freq, 0)
        self.klok.nu = 0.0
        as_ = self.as_()
        self.motor["test_beweging"](as_, 1, 0, True, lambda: 5, lambda: 20,
                                      Gebeurtenis(self.klok), Gebeurtenis(self.klok, vanaf=2),
                                      threading.Lock())
        self.assertGreater(self.klok.nu, 2)
        self.assertLess(self.klok.nu, 3)
        self.assertEqual(as_.freq, 0)

    def test_drivertest_gebruikt_dezelfde_regelaar_en_langzame_pwm(self):
        test = {"__name__": "testbediening", "MOTOR": self.motor}
        exec(compile(self.motor["DRIVERTEST"], "drivertest", "exec"), test)
        for rpm in (0.01, 0.046875, 0.09375):  # ca. 1, 5 en 10 stappen/s
            with self.subTest(rpm=rpm):
                self.klok.nu = 0.0
                machine = types.SimpleNamespace(rpm=rpm, accel=20, melding="")
                as_ = test["As"]("B", machine, None, True)
                self.assertIsInstance(as_.motor, self.motor["As"])
                self.assertIsInstance(as_.motor.stappen, self.motor["HardwareStappen"])
                as_._hard = Gebeurtenis(self.klok, vanaf=10)
                as_._lus(1, 0, True)
                self.assertEqual(as_.motor.stappen.starts, 1)
                self.assertEqual(as_.motor.stappen.stops, 1)  # Alleen bij afsluiten.
                self.assertEqual(machine.melding, "")

    def test_drivertest_schakelt_alles_uit_bij_een_pwm_fout(self):
        test = {"__name__": "testbediening", "MOTOR": self.motor}
        exec(compile(self.motor["DRIVERTEST"], "drivertest", "exec"), test)
        machine = test["Machine"](sim=True)
        machine.zet_drivers(True)
        for as_ in machine.assen.values():
            as_.motor.stuur_snelheid(10, self.klok.nu)

        def mislukt():
            raise OSError("PWM-write mislukt")

        machine.assen["A"].hard_stop = mislukt
        machine.zet_drivers(False)
        self.assertFalse(machine.drivers_aan)
        self.assertTrue(machine.enable.value)
        self.assertTrue(all(not pin.value for pin in machine.sleep.delen))
        self.assertFalse(machine.assen["B"].motor.stappen.aan)
        self.assertFalse(machine.assen["C"].motor.stappen.aan)
        self.assertTrue(machine.hardware_fout)
        machine.zet_drivers(True)
        self.assertFalse(machine.drivers_aan)


if __name__ == "__main__":
    unittest.main()
