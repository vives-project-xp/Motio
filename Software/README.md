# Software

## Wat gaat naar de Pi?

**Alleen [Pi-Interface/MotioMenu.py](Pi-Interface/MotioMenu.py).** Daarin zitten de bediening, simulatie, motorbesturing en drivertest. Je hoeft geen andere projectcode mee te kopiëren.

```bash
python3 MotioMenu.py
```

Start dit in de map waar je MotioMenu.py hebt gezet. Voor een demo zonder GPIO: `python3 MotioMenu.py --demo`. Zie de [Pi-interface](Pi-Interface/README.md) en [opstartgids](../Documentation/Pi-opstarten.md) voor de benodigde systeemsoftware en opties.

## Waarvoor dient de overige code?

| Code | Gebruik | Nodig op de Pi? |
| --- | --- | --- |
| [Pi-Interface/MotioMenu.py](Pi-Interface/MotioMenu.py) | Huidige bediening, geplande bewegingen en DRV8825-tests | Ja |
| [Simulator](Simulator/README.md) | Oudere, werkbare ontwerpsimulatie en mechanische modellen | Nee |
| [Simulator/tests](Simulator/tests/README.md) | Ontwerpcontroles en scripts voor STL, STEP en parametrische CAD | Nee |

De browser in MotioMenu.py plant de beweging vooraf. De Pi speelt de motorstanden daarna met zijn eigen klok af. De huidige code gebruikt 1/8 microstepping (1.600 pulsen per omwenteling; M0 en M1 aan 3,3 V, M2 aan GND) en de drie SLEEP-pinnen GPIO17/24/25.

Wijzigingen aan de losse simulator veranderen de ingebouwde kopie in MotioMenu.py niet automatisch.

De oudere versies dev.py, dev2.py en motio.py en het losse testprogramma in TestCode zijn verwijderd; ze staan nog in de Git-geschiedenis. De drivertest zit nu in MotioMenu.py. Oudere software staat ook in het [archief](https://github.com/vives-project-xp/Motio/tree/archive/Software).
