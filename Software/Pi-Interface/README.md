# Pi-interface

Deze map bevat de bedieningspagina, webserver en motorbesturing voor de Raspberry Pi 5. Alles zit per versie in één Python-bestand.

## Bestanden

| Bestand | Versie |
| --- | --- |
| [dev2.py](dev2.py) | DRV8825, 1/32 microstepping, touchscreen-bediening en kalibratie |
| [dev.py](dev.py) | Oudere touchscreen-versie met 1/16 microstepping |
| [motio.py](motio.py) | Eerste interface met de oudere SIMV5-bediening en 1/16 microstepping |

Voor de nieuwe drivers is **dev2.py** het vertrekpunt. De andere twee bestanden staan nog op main, maar zijn geen DRV8825-versie voor de huidige bedrading.

## Nog af te stemmen: SLEEP

De echte bedrading gebruikt drie aparte SLEEP-pinnen: **GPIO17 voor A, GPIO24 voor B en GPIO25 voor C**. In dev2.py staat momenteel alleen `SLEEP = 17`; de code schakelt dus nog niet alle drie apart in en uit.

**Stem die aansturing af voordat je de huidige bedrading met echte motoren gebruikt.** De [GPIO-tabel](../../Hardware/Schemas/README.md) beschrijft de aansluitingen. Deze documentatie-update verandert de code niet.

## Zonder motoren bekijken

Vanuit deze map:

```bash
python3 dev2.py --demo
```

Op Windows kan dat met `python dev2.py --demo`. De bediening opent in de browser op `http://localhost:8080/`.

## Gebruik op de Pi

Na het afstemmen van de SLEEP-aansturing en het instellen van hardware-PWM:

```bash
python3 dev2.py
```

De drivers en dev2.py gebruiken **1/32 microstepping**: 6.400 pulsen per omwenteling. De browser berekent de motorstanden; Python zet die om naar STEP-pulsen. Home is een handmatig bevestigde referentie en meet de echte aspositie niet.

Installatie, opstartopties en een losse motortest staan in de [opstartgids](../../Documentation/Pi-opstarten.md). De losse [SIMV7-simulator](../Simulator/README.md) is een apart programma en stuurt zelf geen motoren aan.
