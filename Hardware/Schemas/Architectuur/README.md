# Architectuur

Het touchscreen toont de bediening. De Raspberry Pi 5 berekent de aansturing en geeft STEP-, DIR-, ENABLE- en SLEEP-signalen aan drie DRV8825-drivers. Elke driver stuurt één motor aan.

```mermaid
flowchart LR
    UI[Touchscreen en Pi-interface] --> Pi[Raspberry Pi 5]
    Pi --> A[DRV8825 A]
    Pi --> B[DRV8825 B]
    Pi --> C[DRV8825 C]
    A --> MA[Motor A: penarm]
    B --> MB[Motor B: penarm]
    C --> MC[Motor C: papier]
    V[12 V motorvoeding] --> A
    V --> B
    V --> C
```

De actuele pinindeling staat in de [GPIO-tabel](../README.md#gpio-tabel).

[Architectuur.drawio](Architectuur.drawio) bevat nog de oudere gShield-tekening en is niet bijgewerkt naar DRV8825. De eerdere exports en schema's staan in het [archief](https://github.com/vives-project-xp/Motio/tree/archive/Hardware/Schemas/Architectuur).
