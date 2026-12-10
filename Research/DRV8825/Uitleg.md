# Basis werking

## Wat is DRV8825 driver
De DRV8825 is een stappenmotor-driver (stepper motor controller IC) van Texas Instruments. Het wordt gebruikt om een bipolaire stappenmotor aan te sturen met een microcontroller als een Arduino, ESP32 of Raspberry Pi.

Belangrijkste kenmerken:

Stuurt één bipolaire stappenmotor aan.
Ondersteunt microstepping (kleinere stapjes dan een volledige stap), waardoor de motor vloeiender draait.
Heeft slechts twee stuursignalen nodig:
STEP: elke puls = één stap (of microstap)
DIR: bepaalt de draairichting
Bevat ingebouwde beveiligingen zoals stroombegrenzing en thermische beveiliging.

<img src="assets/FotoDRV88251.jpg" height="auto" width="380">

## Wat doet de DRV8825?
- Stuurt tot 1 stappenmotoren aan.

- Zet stappen- en richtingssignalen van een Arduino om naar de vermogenssignalen die een stappenmotor nodig heeft.

- Werkt met een voedingsspanning van 8,2 V tot 45 V voor de motoren.

- Kan tot 2,5 A leveren.

- Ondersteunt 1/32 microstepping, waardoor motoren vloeiender bewegen.

## Wat bevat het bord
**DRV8825-chip**
De eigenlijke motor-driver IC die het sturen regelt.

**Potentiometer (VREF-trimmer)**
Dit kan de motorstroom instellen.

**Vermogensweerstanden**<br>
Controleerd de ontwikkeling van warmte.<br>

**Lage weerstand.**<br>
Worden gebruikt door de DRV8818 om de motorstroom te meten en te regelen.<br>

**Weerstanden**<br>
Pull-downweerstanden voor de besturingssignalen.<br>

**Pinnen voor de logica**
Dit zijn pinnen voorzien om de driver aan te sturen.

**M0, M1, M2**
Deze pinnen kunnen gebruikt worden om de stapgrote in te stellen.

**Voedingsaansluitingen**
Maakt het mogelijk om de voeding te voorzien en aan te sluiten.

**Ontkoppelcondensatoren**
Deze condensatoren zorgen voor stabiele voeding.

Het bevat twee H-brug-drivers en logica voor microstappen om een stappenmotor te besturen. Hierdoor kan de motor in twee richtingen draaien.

Het regelt ook de motorstroom (stroomregeling met PWM), zodat de motor niet te veel stroom trekt.

### Belangrijkste gegevens

8,2 V tot 45 V en 2,5 A met stroomregeling en 1/32 microstappen.

Logische voedingsspanning van 2,5 V tot 5,25 V.

28 pinnen (9,70 × 4,40 mm).

Microstepping full step, 1/2, 1/4, 1/8, 1/16 en 1/32 stap.

Bescherming tegen, overstroom, oververhitting, onderspanning en kortsluiting.

## Wat is onze toepassing voor de gShield v5b driver
Wij gebruiken de gShield v5b driver als driver voor drie motoren te sturen met een Raspberry PI 5. We hebben vergeleken met de pinnen die gebruikt werden bij de Arduino en zo enkel de noodzakelijke pinnen voor de Raspberry PI 5 overgehouden. We hebben Python gebruikt inplaats van Arduino om de motoren aan te sturen.

Bronnen:
<br> https://www.alldatasheet.com/datasheet-pdf/view/432263/TI/DRV8825.html

## Technische gegevens

| Eigenschap          | Waarde                                  |
| ------------------- | --------------------------------------- |
| Product             | gShield v5b (grblShield)                |
| Type                | Bipolaire stappenmotor-driver           |
| Motorvoedingsspanning  | VM	8,2 V – 45 V                  |
|Logische voedingsspannin | 2,5 V – 5,25 V|
|Aanbevolen stroom zonder extra	|± 1,5 A|
|Aantal motoren	|1 bipolaire stappenmotor|
|Microstepping	|Full, 1/2, 1/4, 1/8, 1/16, 1/32|
|Uitgangen	|A1, A2, B1, B2|
|Bescherming tegen overstroom	|Ja|
|Bescherming tegen oververhitting	|Ja|
|Reset	|Ja|
|Sleep-modus	|Ja|
|Stroomregeling	|Instelbaar via VREF-potmeter|
|Toepassingen	|3D-printers, CNC-machines, robots, automatische positionering|
