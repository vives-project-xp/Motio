# Pi-interface — alleen MotioMenu.py op de Pi

**Jullie laden en starten alleen [MotioMenu.py](MotioMenu.py).** Het bestand bevat de webserver, de volledige bedieningspagina, de simulatie, de motorbesturing en het drivertestprogramma. Er hoeven geen andere projectbestanden mee naar de Pi.

## Starten

Open op de Pi een terminal in de map met MotioMenu.py:

```bash
python3 MotioMenu.py
```

Chromium opent de bediening op `http://localhost:8080/`. Zonder motoren bekijken kan met `python3 MotioMenu.py --demo`; op Windows gebruik je `python` in plaats van `python3`.

Op de Pi zijn Python 3, gpiozero, pinctrl, Chromium en tkinter nodig. Node.js, CAD-software en de losse simulatormap zijn niet nodig om de machine te bedienen.

## Hoe werkt deze versie?

1. Je kiest in het hoofdmenu **Patroon**, **Woord** of **Zelf maken** en zet de machine klaar zoals op het scherm.
2. De browser plant HOME en het volledige patroon vooraf als een tabel met motorhoeken.
3. De Pi speelt die tabel af met zijn eigen klok en maakt de STEP-pulsen.
4. Het scherm volgt de voortgang van de Pi. Pauzeren remt de afspeelsnelheid af; verdergaan bouwt die weer op.

De code meet geen echte aspositie. Zet de machine daarom voor elke tekening met de hand in de beginstand. De [opstartgids](../../Documentation/Pi-opstarten.md#4-bedienen) beschrijft de bediening stap voor stap.

## Drivers en drivertest

De drie DRV8825-drivers staan op **1/8 microstepping**: 1.600 pulsen per omwenteling, met M0 en M1 aan 3,3 V en M2 aan GND. De SLEEP-pinnen **GPIO17, GPIO24 en GPIO25** zitten op aparte GPIO's en worden samen in- en uitgeschakeld. Zie de [GPIO-tabel](../../Hardware/Schemas/README.md).

Het ingebouwde testprogramma open je in het hoofdmenu via **Afsluiten → code 9999**. Het kan ook rechtstreeks:

```bash
python3 MotioMenu.py --drivertest
```

Stop daarvoor eerst een andere draaiende instantie. Voor het testvenster zonder GPIO gebruik je `python3 MotioMenu.py --drivertest --sim`.

De drivertest heeft eigen instellingen en een eigen motorregeling, verderop in MotioMenu.py. Wijzig je pinnen of microstepping, pas ze dan op **beide plaatsen** aan. De snelheidsschuif begint bij 1 toer per minuut. De getoonde positie is een schatting; er is geen encoderfeedback.

De [opstartgids](../../Documentation/Pi-opstarten.md) beschrijft ook de losse motortest, diagnose en opstartopties. Afsluiten van de gewone bediening kan met Ctrl+C of **Afsluiten → code 1234**.

## Bestanden die het programma zelf gebruikt

| Bestand naast MotioMenu.py | Gebruik |
| --- | --- |
| `motio_log.txt` | Log van de gewone bediening; wordt automatisch aangemaakt |
| `motio_kalibratie.json` | De echte maten van de machine; wordt alleen gelezen. Zonder dit bestand worden standaardmaten gebruikt |
| `motio_kalibratieblad.svg` | Kalibratieblad dat je met `--blad` kunt maken |

Deze bestanden zijn geen extra programma's. Bewaar een bestaande kalibratie bij het vervangen van MotioMenu.py.

## Oudere versies

MotioMenu.py vervangt dev.py, dev2.py en motio.py. Die bestanden zijn verwijderd en staan nog in de Git-geschiedenis.
