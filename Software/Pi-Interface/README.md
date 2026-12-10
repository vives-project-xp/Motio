# Pi-interface — alleen dev2.py op de Pi

**Jullie laden en starten alleen [dev2.py](dev2.py).** Het bestand bevat de webserver, de volledige bedieningspagina, de simulatie, de motorbesturing en het drivertestprogramma. Er hoeven geen andere projectbestanden mee naar de Pi.

## Starten

Open op de Pi een terminal in de map met dev2.py:

```bash
python3 dev2.py
```

De browser opent de bediening op `http://localhost:8080/`. Zonder motoren bekijken kan met `python3 dev2.py --demo`; op Windows gebruik je `python` in plaats van `python3`.

Op de Pi zijn Python 3, gpiozero, pinctrl, Chromium en tkinter nodig. Node.js, CAD-software en de losse simulatormap zijn niet nodig om de machine te bedienen.

## Hoe werkt deze versie?

1. De browser plant HOME en het volledige patroon vooraf als een tabel met motorhoeken.
2. De Pi speelt die tabel af met zijn eigen klok en maakt de STEP-pulsen.
3. Het scherm volgt de voortgang van de Pi. Pauzeren remt de afspeelsnelheid af; hervatten bouwt die weer op.

De huidige tabbladen zijn **Patronen, Woord, Zelf maken en Machine**. De beginstand wordt bij AAN met de hand bevestigd; de code meet geen echte aspositie.

## Drivers en tests

De drie DRV8825-drivers staan op **1/32 microstepping**: 6.400 pulsen per omwenteling. De SLEEP-pinnen **GPIO17, GPIO24 en GPIO25** worden nu allemaal door dev2.py aangestuurd. Ze zitten op aparte GPIO's en worden samen in- en uitgeschakeld. Zie de [GPIO-tabel](../../Hardware/Schemas/README.md).

Het ingebouwde testprogramma open je via **Afsluiten → code 9999**, terwijl MOTIO uit staat. Het kan ook rechtstreeks:

```bash
python3 dev2.py --drivertest
```

Stop daarvoor eerst een andere draaiende instantie. Voor het testvenster zonder GPIO gebruik je `python3 dev2.py --drivertest --sim`.

De [opstartgids](../../Documentation/Pi-opstarten.md) beschrijft ook de losse motortest, diagnose en opstartopties. Afsluiten van de gewone bediening kan met Ctrl+C of **Afsluiten → code 1234**.

## Bestanden die het programma zelf gebruikt

| Bestand naast dev2.py | Gebruik |
| --- | --- |
| `motio_log.txt` | Log van de gewone bediening; wordt automatisch aangemaakt |
| `motio_kalibratie.json` | Opgeslagen maten, als die zijn bewaard; zonder dit bestand worden standaardmaten gebruikt |
| `motio_kalibratieblad.svg` | Kalibratieblad dat je met `--blad` kunt maken |

Deze bestanden zijn geen extra programma's. Bewaar een bestaande kalibratie bij het vervangen van dev2.py. De namen motio_touch.py en motio_drivertest.py in enkele comments betekenen niet dat je die bestanden apart moet kopiëren.

## Andere code in deze map

[dev.py](dev.py) en [motio.py](motio.py) zijn oudere zelfstandige versies met 1/16 microstepping. Dev2.py importeert of start ze niet. Ze hoeven niet naar de Pi.

Tekenen en de ingebouwde drivertest gebruiken dezelfde `As`-regeling, PWM-code en GPIO- en microstepinstellingen bovenaan dev2.py. Alleen de handmatige testgrenzen zijn apart instelbaar. De drivertest bevat geen tweede motorimplementatie.

Lage snelheden worden continu uitgevoerd: de vroegere omschakeling tussen stilstand en minimaal 15 stappen/s is verwijderd. De versnelling volgt de werkelijk verstreken tijd en een richtingswissel remt eerst af tot nul. PWM gebruikt een vaste STEP-puls van 10 µs en schrijft alleen een gewijzigde periode.

De snelheidsschuif in de drivertest begint bij **0,01 rpm**. Met **0,05 rpm** test je ongeveer 5,3 microstappen/s, vergelijkbaar met een langzaam bewegende as tijdens tekenen. De getoonde positie blijft een schatting; er is geen encoderfeedback.

Regressiecontroles zonder GPIO:

```bash
python -B -m unittest discover -s Software/Pi-Interface/tests -v
```

Voer dit uit vanaf de projectmap. Alleen dev2.py hoeft mee naar de Pi; de tests zijn daar niet nodig.
