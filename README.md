# Motio

*Makes motion visible.*

Motio is een tekenmachine van VIVES-studenten Elektronica-ICT. Twee motoren bewegen de penarmen; een derde draait het papier. Samen maken ze patronen en tekeningen.

![Motio](Documentation/assets/cycloide-drawing-machine.png)

## Huidige opstelling

- Raspberry Pi 5 met touchscreen.
- Drie SY42STH38-1684A-stappenmotoren, elk met een eigen **DRV8825-driver**.
- Motorvoeding van **12 V** en drivers op **1/32 microstepping**: 6.400 pulsen per omwenteling.
- Box V3 en bedieningspaneel van **4 mm MDF**, met geprinte mechanische onderdelen.

De gShield-opstelling is vervangen en staat in het [archief](https://github.com/vives-project-xp/Motio/tree/archive).

```mermaid
flowchart LR
    Scherm[Touchscreen] --> Pi[Raspberry Pi 5]
    Pi -->|STEP, DIR, ENABLE en SLEEP| Drivers[3 DRV8825-drivers]
    Drivers --> A[Motor A: penarm]
    Drivers --> B[Motor B: penarm]
    Drivers --> C[Motor C: papier]
```

## Waar begin je?

| Je wilt… | Open dit |
| --- | --- |
| De bedrading bekijken | [Aansluitingen en GPIO-tabel](Hardware/Schemas/README.md) |
| De Pi-software gebruiken | [Pi-interface](Software/Pi-Interface/README.md) en [opstartgids](Documentation/Pi-opstarten.md) |
| Zonder motoren een patroon bekijken | [Simulator](Software/Simulator/README.md) |
| De kast of het paneel aanpassen | [Hardware](Hardware/README.md) |
| Onderdelen opzoeken | [Mechanische onderdelenlijst](Hardware/BoxV3/BOM.md) en [datasheets](Research/Datasheets/README.md) |
| De projectvoortgang bekijken | [Scrumverslagen](Documentation/Scrum/README.md) |

## Stand van zaken

Volgens het [laatste scrumverslag van 10 december 2026](Documentation/Scrum/Scrummeeting_12-10.md) zijn de kast gebouwd en de gaatjesprint voor de nieuwe drivers gesoldeerd. Eén driver werkt soepel; de twee overige drivers en de volledige machine moeten nog worden getest.

De DRV8825-versie van de Pi-interface is `dev2.py`. **De SLEEP-aansturing in die code moet nog worden afgestemd op de drie aparte SLEEP-draden.** Zie [Pi-interface](Software/Pi-Interface/README.md).

## Software en ontwerp

De [losse simulator](Software/Simulator/index.html) een verouderde maar werkbare simulatie toont patronen, woorden, een 2D/3D-model en de montagehandleiding. Hij stuurt zelf geen motoren aan. Zijn standaardontwerp gebruikt 6 mm MDF en 1/8 microstepping; de echte uitwerking gebruikt 4 mm MDF en de DRV8825-opstelling 1/32.

De [Pi-interface](Software/Pi-Interface/README.md) bevat een eigen bedieningspagina en de motorbesturing. Gebruik voor het bouwen de bestanden van [Box V3](Hardware/BoxV3/README.md) en het [bedieningspaneel](Hardware/Bedieningspaneel/README.md).

## Projectstructuur

| Map | Inhoud |
| --- | --- |
| [Hardware](Hardware/README.md) | Kast, bedieningspaneel en aansluitschema's |
| [Software](Software/README.md) | Simulator, Pi-interface en Pi-testprogramma |
| [Research](Research/README.md) | Motoren, DRV8825, onderdeelkeuzes en datasheets |
| [Documentation](Documentation/README.md) | Opstartgids, scrumverslagen en afbeeldingen |

## Archief

De [branch archive](https://github.com/vives-project-xp/Motio/tree/archive) bevat eerdere kastontwerpen, simulatorversies en de oude gShield-/Arduino-opstelling. Begin bij de [archief-README](https://github.com/vives-project-xp/Motio/blob/archive/README.md).

- [Box V1](https://github.com/vives-project-xp/Motio/tree/archive/Hardware/BoxV1) en [Box V2](https://github.com/vives-project-xp/Motio/tree/archive/Hardware/BoxV2).
- [Eerdere simulatoren en snapshots](https://github.com/vives-project-xp/Motio/tree/archive/Software/WARD-SIM).
- [gShield-onderzoek](https://github.com/vives-project-xp/Motio/tree/archive/Research/gShield-v5b), [oude schema's](https://github.com/vives-project-xp/Motio/tree/archive/Hardware/Schemas) en [Arduino-testcode](https://github.com/vives-project-xp/Motio/tree/archive/Software/TestCode/Arduino).

## Team

Ward Dereeper, Jarno Bostyn, Kyell De Windt, Cobe Dudal en Tibo Morgan.

VIVES Hogeschool · Bachelor Elektronica-ICT · Project Experience · academiejaar 2026–2027.
