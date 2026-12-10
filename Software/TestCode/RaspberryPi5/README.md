# Oud Pi-testprogramma

[testcode_rpi5.py](testcode_rpi5.py) toont een venster met knoppen voor snelheid, richting, starten en stoppen. Het probeert hardware-PWM en kan terugvallen op softwarepulsen.

Dit programma gebruikt dezelfde STEP-, DIR- en ENABLE-pinnen, maar **stuurt geen SLEEP-pinnen aan**. Het is daarom geen compleet testprogramma voor de huidige DRV8825-bedrading.

Gebruik voor de nieuwe opstelling de instructies bij [Pi-Interface](../../Pi-Interface/README.md) en de [opstartgids](../../../Documentation/Pi-opstarten.md). De aansluitingen staan in de [GPIO-tabel](../../../Hardware/Schemas/README.md).
