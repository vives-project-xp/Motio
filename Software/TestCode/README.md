# Oud los testprogramma

[RaspberryPi5](RaspberryPi5/README.md) bevat het eerdere vensterprogramma om motoren handmatig te laten draaien. Het wordt niet door dev2.py geladen en hoeft niet mee naar de Pi.

**De huidige drivertest zit al in dev2.py.** Open die via Afsluiten → code 9999, of start na het sluiten van MOTIO:

```bash
python3 dev2.py --drivertest
```

Het oudere testprogramma hier stuurt geen SLEEP-pinnen aan. Voor de huidige DRV8825-opstelling gebruik je de [Pi-interface](../Pi-Interface/README.md).

De vroegere [Arduino-/gShield-testcode](https://github.com/vives-project-xp/Motio/tree/archive/Software/TestCode/Arduino) staat in het archief.
