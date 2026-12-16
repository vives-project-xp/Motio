# Motio

*Makes motion visible.*

Motio is een tekenmachine van VIVES-studenten Elektronica-ICT. Twee motoren bewegen de penarmen; een derde draait het papier. Samen maken ze patronen en tekeningen.

![Motio](Documentation/assets/cycloide-drawing-machine.png)

## Huidige opstelling

- Raspberry Pi 5 met touchscreen.
- Drie SY42STH38-1684A-stappenmotoren, elk met een eigen **DRV8825-driver**.
- Motorvoeding van **12 V** en drivers op **1/8 microstepping**: 1.600 pulsen per omwenteling.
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
| Alleen MotioMenu.py op de Pi zetten en starten | [Pi-interface](Software/Pi-Interface/README.md) en [opstartgids](Documentation/Pi-opstarten.md) |
| Zonder motoren een patroon bekijken | [Simulator](Software/Simulator/README.md) |
| De kast of het paneel aanpassen | [Hardware](Hardware/README.md) |
| Onderdelen opzoeken | [Mechanische onderdelenlijst](Hardware/BoxV3/BOM.md) en [datasheets](Research/Datasheets/README.md) |
| De projectvoortgang bekijken | [Scrumverslagen](Documentation/Scrum/README.md) |

## Stand van zaken

Volgens het [laatste scrumverslag van 10 december 2026](Documentation/Scrum/Scrummeeting_12-10.md) zijn de kast gebouwd en de gaatjesprint voor de nieuwe drivers gesoldeerd. Eén driver werkt soepel; de twee overige drivers en de volledige machine moeten nog worden getest.

De huidige Pi-software is **MotioMenu.py**. De drie SLEEP-pinnen GPIO17/24/25 zijn nu opgenomen in de code. Voor gebruik op de Pi kopiëren jullie alleen dit bestand; de bedieningspagina, simulatie en drivertest zitten erin. Zie [Pi-interface](Software/Pi-Interface/README.md).

## Software en ontwerp

De [losse simulator](Software/Simulator/index.html) is een oudere, werkbare ontwerpsimulatie met patronen, een 2D/3D-model en montagehandleiding. Hij hoeft niet mee naar de Pi. Zijn standaardontwerp gebruikt 6 mm MDF; de echte machine gebruikt 4 mm MDF. Beide gebruiken 1/8 microstepping.

In **MotioMenu.py** plant de browser HOME en het patroon vooraf. De Pi speelt de motorstanden met zijn eigen klok af; het scherm volgt de voortgang. De drivertest open je via **Afsluiten → code 9999**.

Gebruik voor het bouwen de bestanden van [Box V3](Hardware/BoxV3/README.md) en het [bedieningspaneel](Hardware/Bedieningspaneel/README.md). De ontwerp- en CAD-code blijft daarvoor nuttig, maar is niet nodig om MotioMenu.py te starten.

## Projectstructuur

| Map | Inhoud |
| --- | --- |
| [Hardware](Hardware/README.md) | Kast, bedieningspaneel en aansluitschema's |
| [Software](Software/README.md) | Simulator en Pi-interface met ingebouwde drivertest |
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

## Poster

<img src="./Documentation/assets/eind_poster_motio2.png" height="auto" width="380">
