# MOTIO SIMV7

## Wat, waarom, inhoud

**Wat:** de simulator en het volledige ontwerp van de machine (SIMV7). Je opent `index.html` in een browser en ziet de machine tekenen, zonder iets te installeren.

**Waarom hier:** de simulator is de bron van de waarheid voor de mechanica. De maten, de onderdelenlijst en de printbestanden komen hieruit; [Hardware/BoxV3](../../Hardware/BoxV3/README.md) en de Pi-code bouwen erop verder.

| Map of bestand | Wat zit erin? |
|---|---|
| [index.html](index.html), [style.css](style.css) | De webpagina |
| [js/](js/README.md) | De code: berekeningen, patronen, tekenen |
| [exports/](exports/README.md) | Printbestanden (STL), bewerkbare CAD-solids (STEP), snijbestanden (SVG/DXF), onderdelenlijst en controlerapporten |
| [tests/](tests/README.md) | Automatische controles en scripts om de exports te maken |
| [assets/](assets/motor-dimensions.png) | Referentiebeeld met de motormaten |
| [DESIGN.md](DESIGN.md) | Montagematen van het ontwerp |
| [SOURCING.md](SOURCING.md) | Wat je waar koopt |

```mermaid
flowchart LR
    js["js/<br/>code"] --> html["index.html<br/>in de browser"]
    js --> tests["tests/<br/>controleren en exporteren"]
    tests --> exports["exports/<br/>STL, SVG, DXF, BOM"]
    exports --> bouw["bouwen:<br/>printen en lasersnijden"]
```

Officiële opvolger van SIMV6: PLA voor de mechanische maatdelen, 6 mm lasergesneden MDF voor de kast en standaard koopdelen uit de toegestane winkels. Eerdere versies staan op de [archiefbranch](https://github.com/vives-project-xp/Motio/tree/archive/Software/WARD-SIM).

Open [index.html](index.html) in een recente browser. Er is geen installatie of internet nodig. De simulator bevat de bestaande 13 patronen, eigen woorden, 2D/3D-weergave, onderdelenlijst met kooplinks en een aangepaste montagehandleiding van 40 stappen. Bedien met **Power → Home → Play**. Home is een virtuele referentie; de webpagina stuurt zelf geen fysieke motoren aan.

## Bouwen

Voor de gebouwde machine gebruik je de [4 mm MDF-bestanden van Box V3](../../Hardware/BoxV3/README.md) en het [bedieningspaneel](../../Hardware/Bedieningspaneel/README.md). De stappen hieronder beschrijven het standaardontwerp van de simulator met 6 mm MDF.

1. Lees [bestellen en hergebruik](SOURCING.md): drie motoren, drie metalen Ø5-naafjes, vier kogellagers en standaard bouten/moeren/ringen blijven koopdelen.
2. Print eerst de twee passingproeven en daarna de **15 PLA-onderdelen uit 14 STL-bestanden**. Aantallen en instellingen staan in [exports/PRINTING.md](exports/PRINTING.md).
3. Lasersnij **9 MDF-onderdelen**: bovenplaat, bodem, vier wanden, twee ribben en plateau. Gebruik de losse SVG/DXF-bestanden of [het snijplan](exports/MOTIO-V7-laser-layout.svg), schaal 1:1 in mm. Het plan gebruikt 1220 × 762 mm van een plaat 1220 × 2440 mm. Geen kerfcompensatie ingebouwd.
4. Volg de tab **Montagehandleiding** en [de kritieke montagematen](DESIGN.md). Verlijm de kast haaks met houtlijm; houd de bodem afneembaar met tape. Verzink de vier plateauboutgaten pas na het snijden, met de echte schroeven als maat.
5. Stel de pen handmatig op de papierhoogte. Controleer vrijloop met de hand, dan langzaam en zonder penbelasting. Voer de fysieke proeven hieronder uit vóór de eerste volledige tekening.

De hoofdconstructie is 358 × 404 × 112 mm. Krukken: 65 mm; armen: 180 en 160 mm. Papier: Ø210 mm; bruikbare tekencirkel: Ø190 mm. De motoren zitten direct onder het MDF. Houten ribben dragen de bovenplaat; metalen verstevigingsplaatjes, gedraaide scharnierposten, speciale ronde moeren, M20-draad en TPU zijn vervallen.

Alleen de metalen naafjes houden de motoras vast. PLA-krukken worden daar met vier gewone M3-bouten op geschroefd. De M8-scharnierbouten klemmen de binnenringen van echte kogellagers: de armen draaien op de lagers. De holle PLA-penas gaat van onder door de twee penlagers en wordt bovenaan door de penhouder geklemd.

## Wat gecontroleerd is

- Kinematica, bereik, singulariteiten, botsingsenveloppen, montageboringen, draadlengtes en alle 40 montagestappen hebben automatische controles.
- De vaste radiale tekenroute heeft een continue berekende ondergrens van **3,846 mm vrijloop** bij een vereiste 3 mm. Een onafhankelijke controle om de 0,1 mm vindt minimaal **3,978 mm**. Het draaien van motor C maakt de volledige tekencirkel bereikbaar.
- Alle 14 onderdeel-STL's en twee passingproeven zijn gesloten, consistent georiënteerde meshes met één verbonden materiaallichaam. [print-validation.json](exports/print-validation.json) controleert ook de opnieuw ingelezen STL-bestanden.
- Volledige patroonruns op 100 Hz, met pauzeren en hervatten, staan in [pattern-validation.json](exports/pattern-validation.json). De geometrie en belastingsschattingen staan in [design-validation.json](exports/design-validation.json).

Dit is een gecontroleerd ontwerp en een werkende simulator, **geen reeds gebouwde en fysiek beproefde machine**. Controleer op de eerste bouw de lagerpassingen, naafslip, PLA-kruip, vlakheid van het MDF, werkelijke penkracht en motortemperatuur. Meet na 30 minuten bedrijf ook de PLA vlak bij de metalen naaf; **40 °C is hier een gekozen proefgrens**, geen materiaalgarantie. Bij overschrijding eerst stroom/inschakelduur verlagen en opnieuw testen. Houdkoppel alleen bewijst geen loopkoppel. De stijfheidsberekening schat alleen de armen; de volledige constructie moet nog worden gemeten.

## Verschil met de echte machine

| Onderdeel | Losse simulator | Huidige machine |
| --- | --- | --- |
| Kast | Standaardontwerp in 6 mm MDF | Box V3 in 4 mm MDF |
| Microstepping | 1/8: 1.600 pulsen per omwenteling | DRV8825 op 1/8: 1.600 pulsen per omwenteling |
| Motorvoeding in de configuratie | 24 V | 12 V |
| Motorbesturing | Alleen een simulatie | Via de Pi-interface |

De DRV8825-versie van de [Pi-interface](../Pi-Interface/README.md) staat in MotioMenu.py en bevat een eigen bedieningspagina. Die gebruikt 1/8 microstepping en stuurt de drie SLEEP-pinnen GPIO17/24/25 aan. Jullie kopiëren alleen MotioMenu.py naar de Pi: de bedieningspagina, simulatie en drivertest zijn daarin ingebouwd. Deze losse ontwerpsimulator hoeft niet mee en stuurt zelf geen motoren aan.

De huidige MotioMenu.py plant de beweging vooraf en laat de Pi die met een eigen klok afspelen. Wijzigingen in deze losse simulatormap veranderen die ingebouwde versie niet automatisch.

De actuele aansluitingen staan bij [Hardware/Schemas](../../Hardware/Schemas/README.md). Het [bedieningspaneel](../../Hardware/Bedieningspaneel/README.md) hoort bij de gebouwde 4 mm kast. Home is een virtuele referentie; het meet geen echte aspositie.

## Controles opnieuw uitvoeren

Vanuit deze map:

```powershell
node tests/logic.test.js
node tests/construction.test.js
node tests/assembly-connections.test.js
node tests/integration.test.js
node tests/patterns.test.js
node tests/export.js
```

STL's opnieuw maken vereist Python met de pakketten uit `tests/requirements-print.txt`:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r tests/requirements-print.txt
.venv/Scripts/python tests/print-parts.py
```

De meegeleverde exports horen bij de standaardconfiguratie. Aanpassingen in de simulator veranderen bestaande bestanden op schijf niet. Gebruik deze bouwconfiguratie voor de geleverde onderdelen.

Voor elk printbestand staat ook een bewerkbare `.step` in exports. Gebruik [FUSION.md](exports/FUSION.md) om een onderdeel in Fusion te openen en aan te passen. Opnieuw maken: installeer `tests/requirements-cad.txt` en voer `python tests/step-parts.py --compare-stl` uit nadat beide printmanifests en STL's zijn bijgewerkt.
