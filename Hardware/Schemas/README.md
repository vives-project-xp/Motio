# Aansluitingen — Raspberry Pi 5 en DRV8825

Elke motor heeft een eigen DRV8825-driver. Motor A en B bewegen de penarmen; motor C draait het papier. De drivers krijgen 12 V en delen hun massa met de Raspberry Pi.

## GPIO-tabel

GPIO-nummers zijn BCM-nummers. Het getal bij **pin** is de fysieke positie op de 40-pins header.

| DRV8825 | Driver A | Driver B | Driver C |
| --- | --- | --- | --- |
| STEP | GPIO12 · pin 32 | GPIO13 · pin 33 | GPIO18 · pin 12 |
| DIR | GPIO5 · pin 29 | GPIO6 · pin 31 | GPIO23 · pin 16 |
| SLEEP | GPIO17 · pin 11 | GPIO24 · pin 18 | GPIO25 · pin 22 |
| ENABLE | GPIO22 · pin 15 | GPIO22 · pin 15 | GPIO22 · pin 15 |

ENABLE is gezamenlijk: laag schakelt de drivers in. De drie SLEEP-draden zijn apart aangesloten.

De huidige `MotioMenu.py` gebruikt `SLEEP = [17, 24, 25]`. De drie aparte GPIO-pinnen worden door de hoofdcode en de ingebouwde drivertest samen in- en uitgeschakeld. Zie de [Pi-interface](../../Software/Pi-Interface/README.md).

## Overige aansluitingen

Voor alle drie de drivers geldt:

| Aansluiting | Verbinding |
| --- | --- |
| RESET | 3,3 V |
| M0 | 3,3 V |
| M1 | 3,3 V |
| M2 | GND |
| VMOT | +12 V |
| GND | Gemeenschappelijke massa van Pi en motorvoeding |
| A1 / A2 | Eerste motorspoel |
| B1 / B2 | Tweede motorspoel |

M0/M1/M2 geven **1/8 microstepping**. Bij een motor van 1,8° zijn dat 1.600 pulsen per omwenteling. Het aansluitschema gebruikt bij elke driver een condensator van 100 µF tussen VMOT en GND.

**Let op:** de [tekening van het aansluitschema](Architectuur/Aansluitingschema_Pi-Driver-Motor.png) en de aansluit-PDF tonen voor M1 en M2 nog de oude instelling 1/32. Volg voor M0, M1 en M2 de tabel hierboven.

## Meer informatie

- [Overzicht van het systeem](Architectuur/README.md).
- [DRV8825-documentatie](../../Research/DRV8825/README.md) en [aansluit-PDF](../../Research/Datasheets/DRV8825/Motio-DRV8825-aansluitingen-1-32.pdf) (oude 1/32-instelling).
- [Pi opstarten](../../Documentation/Pi-opstarten.md).
- [Oude gShield-schema's in het archief](https://github.com/vives-project-xp/Motio/tree/archive/Hardware/Schemas).
