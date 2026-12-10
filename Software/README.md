# Software

## Wat gaat naar de Pi?

**Alleen [Pi-Interface/dev2.py](Pi-Interface/dev2.py).** Daarin zitten de bediening, simulatie, motorbesturing en drivertest. Je hoeft geen andere projectcode mee te kopiëren.

```bash
python3 dev2.py
```

Start dit in de map waar je dev2.py hebt gezet. Voor een demo zonder GPIO: `python3 dev2.py --demo`. Zie de [Pi-interface](Pi-Interface/README.md) en [opstartgids](../Documentation/Pi-opstarten.md) voor de benodigde systeemsoftware en opties.

## Waarvoor dient de overige code?

| Code | Gebruik | Nodig op de Pi? |
| --- | --- | --- |
| [Pi-Interface/dev2.py](Pi-Interface/README.md) | Huidige bediening, geplande bewegingen en DRV8825-tests | Ja |
| [Pi-Interface/dev.py](Pi-Interface/dev.py) en [motio.py](Pi-Interface/motio.py) | Oudere zelfstandige bedieningsversies | Nee |
| [TestCode](TestCode/README.md) | Oud los Pi-testprogramma | Nee; de actuele drivertest zit in dev2.py |
| [Simulator](Simulator/README.md) | Oudere, werkbare ontwerpsimulatie en mechanische modellen | Nee |
| [Simulator/tests](Simulator/tests/README.md) | Ontwerpcontroles en scripts voor STL, STEP en parametrische CAD | Nee |

De browser in dev2.py plant de beweging vooraf. De Pi speelt de motorstanden daarna met zijn eigen klok af. De huidige code gebruikt 1/32 microstepping en de drie SLEEP-pinnen GPIO17/24/25.

Wijzigingen aan de losse simulator veranderen de ingebouwde kopie in dev2.py niet automatisch. Oudere software staat ook in het [archief](https://github.com/vives-project-xp/Motio/tree/archive/Software).
