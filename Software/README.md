# Software

| Map | Waarvoor? |
| --- | --- |
| [Pi-Interface](Pi-Interface/README.md) | Touchscreen-bediening en motorbesturing op de Raspberry Pi 5 |
| [Simulator](Simulator/README.md) | Patronen en het mechanische ontwerp bekijken zonder motoren |
| [TestCode](TestCode/README.md) | Ouder Pi-testprogramma voor losse motortests |

## Welke versie gebruik je?

De DRV8825-versie staat in **Pi-Interface/dev2.py** en gebruikt 1/32 microstepping. De SLEEP-aansturing moet nog worden afgestemd op de drie aparte SLEEP-draden. De [Pi-interface-README](Pi-Interface/README.md) legt dit uit en beschrijft ook de twee oudere bestanden die nog in die map staan.

De losse simulator bevat geen verbinding met de motoren. Zijn standaardinstelling is nog 1/8 microstepping; de bedieningspagina in dev2.py gebruikt 1/32.

De [opstartgids](../Documentation/Pi-opstarten.md) beschrijft het gebruik op de Pi. De [archiefbranch](https://github.com/vives-project-xp/Motio/tree/archive/Software) bevat eerdere simulatoren, de oude Pi-interface en Arduino-code.
