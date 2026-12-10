# Motio op de Raspberry Pi 5

Deze gids hoort bij de DRV8825-versie **Software/Pi-Interface/dev2.py**.

## 1. Eerst afstemmen: SLEEP

De machine gebruikt drie aparte SLEEP-draden: GPIO17 voor A, GPIO24 voor B en GPIO25 voor C. De huidige dev2.py gebruikt nog één gezamenlijke SLEEP op GPIO17. **Die code moet eerst op de bedrading worden afgestemd voordat je de echte motoren met deze versie gebruikt.** Tot dan kun je de bediening met `--demo` bekijken.

De volledige [GPIO-tabel](../Hardware/Schemas/README.md) is het overzicht voor de bedrading. De [Pi-interface-README](../Software/Pi-Interface/README.md) beschrijft de bestanden en versies.

## 2. Wat heb je nodig?

- Raspberry Pi 5 met Raspberry Pi OS, bureaublad en scherm.
- Python 3, gpiozero, pinctrl en Chromium.
- Drie DRV8825-drivers met 12 V motorvoeding en een gedeelde massa met de Pi.
- De drivers ingesteld op 1/32 microstepping: 6.400 pulsen per omwenteling voor de gebruikte motoren.
- Hardware-PWM voor de drie STEP-pinnen.

Ontbreekt gpiozero, dan kun je het op de Pi installeren met:

```bash
sudo apt install python3-gpiozero
```

## 3. De bediening zonder motoren bekijken

Open een terminal in `Software/Pi-Interface` en start:

```bash
python3 dev2.py --demo
```

Op Windows gebruik je `python dev2.py --demo`. De webserver toont de bediening op `http://localhost:8080/` en probeert zelf de browser te openen.

## 4. Bedrading

Motor A en B bewegen de penarmen; motor C draait het papier. STEP en DIR zijn per motor apart. ENABLE is gezamenlijk op GPIO22. SLEEP is per driver apart aangesloten.

Gebruik de [aansluittabel](../Hardware/Schemas/README.md#gpio-tabel) voor alle fysieke pinnen, 3,3 V, massa en motorvoeding. De SLEEP-code moet met die tabel overeenkomen.

## 5. Hardware-PWM controleren

Dev2.py gebruikt PWM-kanalen 0, 1 en 2 voor GPIO12, GPIO13 en GPIO18. De code zoekt op de Pi 5 naar de RP1-PWM-controller met minstens drie kanalen. Die controller moet beschikbaar en beschrijfbaar zijn voor de gebruiker die het programma start.

Controleer op de Pi:

```bash
pinctrl funcs 12
pinctrl funcs 13
pinctrl funcs 18
ls /sys/class/pwm/
```

Deze opdrachten tonen de pinfuncties en beschikbare PWM-controllers; ze schakelen PWM niet in. De Pi-configuratie moet voor alle drie de STEP-pinnen kloppen. Een configuratie voor alleen GPIO12 en GPIO13 is niet voldoende voor motor C.

Dev2.py valt bij een PWM-probleem niet automatisch terug op softwarepulsen. De optie `--software` is alleen bedoeld voor langzame diagnose, tot 200 Hz.

## 6. Starten met echte motoren

Gebruik dit pas nadat de SLEEP-aansturing en PWM-configuratie overeenkomen met de bedrading. Start vanuit de map met dev2.py:

```bash
python3 dev2.py
```

Open zo nodig zelf `http://localhost:8080/`. Bevestig de fysieke beginstand volgens de bediening voordat je tekent. Home meet geen echte aspositie: er is geen automatische positiemeting.

Na het afstemmen van de SLEEP-aansturing kun je een losse motor testen. Koppel daarvoor eerst de mechanica los:

```bash
python3 dev2.py --test A --mechanica-los
```

Vervang A door B of C voor een andere motor. De test geeft 6.400 pulsen; controleer de werkelijke omwenteling visueel. De gedeelde ENABLE kan ook de andere motoren bekrachtigen.

## 7. Opties en afsluiten

| Optie | Gebruik |
| --- | --- |
| `--demo` | Bediening bekijken zonder GPIO |
| `--geen-browser` | De browser zelf openen |
| `--poort 8081` | Een andere serverpoort gebruiken |
| `--software` | Langzame GPIO-diagnose tot 200 Hz |
| `--blad` | Een kalibratieblad als SVG maken |
| `--snelheid 2` | Dubbele tekensnelheid vragen |

Afsluiten kan met **Ctrl+C** of met **EXIT** in de bediening en code **1234**. Een hogere gevraagde snelheid blijft begrensd door de motorinstellingen in de code.

Bij automatisch opstarten moet het startcommando naar de juiste versie wijzen, bijvoorbeeld `python3 /home/motio/dev2.py` als je het bestand daar hebt gezet. Controleer het bestaande autostartbestand met `nano ~/.config/autostart/motio.desktop`. Laat het niet naar een oudere motio.py wijzen als je dev2.py wilt gebruiken.

## 8. Problemen oplossen

| Probleem | Controleer |
| --- | --- |
| B of C wordt niet wakker | De aparte SLEEP-draden en de nog af te stemmen code |
| Hardware-PWM werkt niet | Alle drie de STEP-pinnen, de RP1-PWM-controller en schrijfrechten |
| Geen motorbeweging | Voeding, gedeelde massa, ENABLE, SLEEP en microstepping |
| Verkeerde draairichting | De instelling OMKEREN per motor |
| Poort 8080 bezet | Sluit een eerdere instantie of gebruik `--poort 8081` |
| Geen browservenster | Open de getoonde URL zelf |

De oudere bestanden dev.py en motio.py hebben andere instellingen. Gebruik hun opstartopties niet als handleiding voor de huidige DRV8825-versie.
