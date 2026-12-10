# Motio op de Raspberry Pi 5

## 1. Alleen dev2.py kopiëren

Jullie gebruiken **Software/Pi-Interface/dev2.py**. Kopieer alleen dat bestand naar een map op de Pi, bijvoorbeeld `/home/motio`. De bediening, simulatie, motorbesturing en drivertest zitten er allemaal in.

De bestanden dev.py, motio.py, de losse simulator en de CAD-scripts hoeven niet mee. De namen motio_touch.py en motio_drivertest.py in enkele comments zijn geen extra vereiste bestanden.

Op de Pi zijn Python 3, gpiozero, pinctrl, Chromium en tkinter nodig. Als gpiozero of tkinter ontbreekt:

```bash
sudo apt install python3-gpiozero python3-tk
```

## 2. Starten

Open een terminal in de map met dev2.py:

```bash
python3 dev2.py
```

De browser opent de bediening op `http://localhost:8080/`. Voor een demo zonder GPIO:

```bash
python3 dev2.py --demo
```

Op Windows gebruik je `python` in plaats van `python3`.

## 3. Bedrading en PWM

De drie DRV8825-drivers staan op **1/32 microstepping**: 6.400 pulsen per omwenteling. De motorvoeding is 12 V. De huidige dev2.py gebruikt de drie SLEEP-pinnen **GPIO17, GPIO24 en GPIO25** en schakelt ze samen in en uit. De oude SLEEP-waarschuwing is dus opgelost.

Gebruik de [GPIO-tabel](../Hardware/Schemas/README.md#gpio-tabel) voor alle fysieke pinnen en aansluitingen.

Voor de STEP-pinnen GPIO12, GPIO13 en GPIO18 gebruikt het programma PWM-kanalen 0, 1 en 2 van de RP1-controller. Controleer op de Pi:

```bash
pinctrl funcs 12
pinctrl funcs 13
pinctrl funcs 18
ls /sys/class/pwm/
```

Deze opdrachten tonen de beschikbare functies; ze schakelen PWM niet in. De Pi-configuratie moet voor alle drie de pinnen kloppen en de PWM-controller moet beschrijfbaar zijn. Dev2.py valt niet automatisch terug op softwarepulsen. `--software` is alleen voor langzame diagnose, tot 200 Hz.

## 4. Bedienen

1. Zet de machine terwijl ze UIT staat met de hand in de getoonde beginstand: pen in het midden en papiermarkering op 0°.
2. Druk op **AAN** en bevestig die beginstand.
3. Kies **Patronen**, **Woord** of **Zelf maken** en druk op **START**.
4. Gebruik **PAUZE** om te onderbreken. **HOME** brengt de machine naar de vaste beginstand; **STOP** stopt de beweging.

Het tabblad **Machine** toont de motorstanden en een testpatroon. De browser plant HOME en het patroon vooraf als een tabel met motorhoeken. De Pi speelt die beweging met zijn eigen klok af; het scherm volgt de voortgang. De code meet geen echte aspositie.

Het standaardtempo is **1,5** en kan met − en + worden aangepast. De planning houdt rekening met de ingestelde motorgrenzen: A 8 tpm, B 10 tpm en C 10 tpm.

## 5. Het ingebouwde drivertestprogramma

Zet MOTIO UIT en kies **Afsluiten → code 9999**. Het programma geeft de GPIO-pinnen tijdelijk vrij, opent het ingebouwde testvenster en neemt de motoren na het sluiten weer over.

Rechtstreeks starten kan ook. Sluit dan eerst de gewone bediening, zodat één programma de pinnen gebruikt:

```bash
python3 dev2.py --drivertest
```

Zonder GPIO bekijken:

```bash
python3 dev2.py --drivertest --sim
```

Dit is het actuele testprogramma. Het oudere bestand in Software/TestCode is niet nodig op de Pi.

## 6. Losse motortest en diagnose

Koppel voor een losse omwentelingstest eerst de mechanica los:

```bash
python3 dev2.py --test A --mechanica-los
```

Vervang A door B of C. Het programma geeft 6.400 pulsen; controleer de werkelijke omwenteling visueel. De gedeelde ENABLE kan ook de andere motoren bekrachtigen.

Voor bedrading en PWM bestaat ook:

```bash
python3 dev2.py --diagnose
```

**Deze diagnose beweegt de motoren:** achtereenvolgens een kwart toer, met een vraag na elke motor. Zorg vooraf dat die beweging vrij kan gebeuren.

## 7. Opties en lokale bestanden

| Optie | Gebruik |
| --- | --- |
| `--demo` | Gewone bediening zonder GPIO |
| `--geen-browser` | De browser zelf openen |
| `--poort 8081` | Een andere serverpoort gebruiken |
| `--software` | Langzame GPIO-diagnose tot 200 Hz |
| `--blad` | Een kalibratieblad als SVG maken |
| `--snelheid 2` | Een ander tempo vragen; standaard is 1,5 |
| `--drivertest` | Alleen het ingebouwde testvenster openen |
| `--diagnose` | Pinnen tonen en elke motor een kwart toer laten draaien |

Bij de gewone bediening wordt naast dev2.py automatisch **motio_log.txt** aangemaakt. Bekijk de laatste meldingen met `tail -n 50 motio_log.txt`.

Een bestaande **motio_kalibratie.json** bewaart ingestelde maten. Laat dat bestand staan als je dev2.py vervangt; zonder dit bestand worden standaardmaten gebruikt. Met `--blad` kun je **motio_kalibratieblad.svg** maken. Er hoeven geen andere bronbestanden mee naar de Pi.

## 8. Afsluiten en automatisch starten

Afsluiten kan met **Ctrl+C** of **Afsluiten → code 1234**. Het losse drivertestvenster sluit je met zijn eigen knop Afsluiten of Esc.

Als de Pi automatisch opstart, moet het bestaande startcommando naar dev2.py wijzen, bijvoorbeeld `python3 /home/motio/dev2.py`. Controleer dit zo nodig met:

```bash
nano ~/.config/autostart/motio.desktop
```

Start geen oudere motio.py of dev.py naast de huidige bediening. De volledige uitleg van de bestanden staat in de [Pi-interface-README](../Software/Pi-Interface/README.md).
