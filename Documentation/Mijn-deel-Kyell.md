# Mijn deel in Motio – Kyell De Windt

Motio is een tekenmachine: twee motoren bewegen de penarmen en een derde draait het papier. We bouwen ze met vijf: Ward, Jarno, Kyell, Cobe en Tibo. Mijn werk zit vooral in de **behuizing**, de **printonderdelen** en de **afwerking en documentatie**.

| Onderdeel | Wat ik deed | Waar |
| --- | --- | --- |
| Kast (Box V3) | Panelen ontwerpen, generator voor de lasersnijder, Fusion-model | [Hardware/BoxV3](../Hardware/BoxV3/README.md) |
| Bedieningspaneel | Schuine wig voor touchscreen en Pi | [Hardware/Bedieningspaneel](../Hardware/Bedieningspaneel/README.md) |
| Printonderdelen | Penhouder verbeteren, bewerkbare CAD-bestanden | [exports](../Software/Simulator/exports/README.md) |
| Repository | Mappen herschikken, README per map, dubbele code samenvoegen | hele project |
| Voorstelling | PowerPoint, poster (QR-code), socialmediapost, gravures | [gravure](../Hardware/BoxV3/lasersnij/gravure) |

## Van software naar fysieke box

```mermaid
flowchart TD
    Ontwerp["Mechanisch ontwerp<br/>DESIGN.md"]

    subgraph Kast
        KMaten["config.py"] --> KGen["main.py<br/>+ box_design/"]
        KGen --> KUit["1_doos_met_motorgaten.svg/.dxf<br/>2_plateau.svg/.dxf"]
    end

    subgraph Paneel["Bedieningspaneel"]
        PMaten["paneel_maten.py"] --> PGen["genereer.py"]
        PGen --> PUit["bedieningspaneel.svg/.dxf"]
    end

    subgraph Delen["Printonderdelen"]
        JS["fabrication.js"] --> Export["export.js<br/>+ print-parts.py"]
        Export --> STL["MOTIO-V7-*.stl"]
    end

    Ontwerp --> KMaten
    Ontwerp --> JS
    KUit --> Laser["Lasersnijden<br/>4 mm MDF"]
    PUit --> Laser
    STL --> Print["3D-printen in PLA"]
    Laser --> Montage["Monteren<br/>BOM.md"]
    Print --> Montage
    Montage --> Test["Bedraden en testen"]
    Test -- "past niet of werkt niet" --> Ontwerp
```

1. **Ontwerp:** de simulator legt vast waar de motoren staan en hoe lang de armen zijn.
2. **Maten:** die maten staan als getallen in de code.
3. **Berekenen:** de generator maakt er platte panelen van, met tanden en sleuven die in elkaar passen.
4. **Controleren:** past iets niet, dan passen we de maten aan voor we hout snijden.
5. **Snijden:** de lasersnijder volgt de lijnen uit de SVG- of DXF-bestanden.
6. **Printen:** armen, krukken, bussen en penhouder komen uit de 3D-printer.
7. **Monteren en testen:** wat niet klopt, passen we aan in de software en maken we opnieuw.

### De bestanden per stap

| Stap | Bestand | Wat doet het? |
| --- | --- | --- |
| Ontwerp | [DESIGN.md](../Software/Simulator/DESIGN.md) | Maten en montagevolgorde van het mechanisme |
| Maten kast | [config.py](../Hardware/BoxV3/lasersnij/generator/config.py) | Alle maten van de kast |
| Genereren kast | [main.py](../Hardware/BoxV3/lasersnij/generator/main.py), [box_design/](../Hardware/BoxV3/box_design/README.md) | Berekent panelen en vingerverbindingen |
| Snijden kast | [1_doos_met_motorgaten.svg](../Hardware/BoxV3/lasersnij/1_doos_met_motorgaten.svg), [2_plateau.svg](../Hardware/BoxV3/lasersnij/2_plateau.svg) | Kastpanelen en draaiplateau (ook als `.dxf`) |
| Controle | [montage_bovenaanzicht.svg](../Hardware/BoxV3/lasersnij/montage_bovenaanzicht.svg) | Zicht op het deksel, **niet snijden** |
| Gravure | [gravure/](../Hardware/BoxV3/lasersnij/gravure) | Teksten en figuren voor de buitenkant |
| Maten paneel | [paneel_maten.py](../Hardware/Bedieningspaneel/paneel_maten.py) | Alle maten van de wig |
| Genereren paneel | [genereer.py](../Hardware/Bedieningspaneel/genereer.py) | Maakt de snijbestanden van de wig |
| Snijden paneel | [bedieningspaneel.svg](../Hardware/Bedieningspaneel/uitvoer/bedieningspaneel.svg) | Alle onderdelen van de wig (ook als `.dxf`) |
| Vorm printdelen | [fabrication.js](../Software/Simulator/js/fabrication.js) | Beschrijft elk printonderdeel |
| Printbestanden maken | [export.js](../Software/Simulator/tests/export.js), [print-parts.py](../Software/Simulator/tests/print-parts.py) | Maken de STL-bestanden |
| Printen | [exports/](../Software/Simulator/exports/README.md), [PRINTING.md](../Software/Simulator/exports/PRINTING.md) | STL-bestanden, aantallen en instellingen |
| Aankopen | [BOM.md](../Hardware/BoxV3/BOM.md) | Onderdelenlijst |
| Bedraden | [Aansluitschema](../Hardware/Schemas/README.md) | Motoren, drivers en Pi |

De STL-bestanden van **PEN3** en **KNOB2** staan niet in `exports/`. Maak ze eerst vanuit `Software/Simulator` met `node tests/export.js --revisions` en daarna `python tests/print-parts.py --revisions`.

## 1. De kast (Box V3)

De kast is van **4 mm MDF**, met de drie motoren onder het deksel. Het mechanisme (motorafstanden, armen, plateau) komt uit de simulator van Ward; ik heb er de kast rond gemaakt.

**Generator in plaats van tekenen.** De maten veranderden meermaals. Daarom berekent Python-code de panelen en vingerverbindingen: je past een maat aan in `config.py` en maakt alle SVG- en DXF-bestanden opnieuw. Past een motor of het plateau niet, dan stopt de generator met een melding.

**Eén keer beschreven.** De lasersnijgenerator en het Fusion-script gebruiken dezelfde code voor de kast ([box_design](../Hardware/BoxV3/box_design/README.md)). Eerder stond die code twee keer in het project.

```mermaid
flowchart LR
    Maten[Maten in config.py] --> Kast[box_design: panelen en vingers]
    Kast --> Laser[Lasersnijbestanden]
    Kast --> Fusion[3D-model in Fusion]
```

**Kleiner gemaakt.** Door het hele mechanisme 56,3° te draaien gaat het deksel van 358 × 408 mm (V2) naar ongeveer 343 × 304 mm. De panelen gebruiken samen ongeveer 24% minder MDF. De tekening verandert niet, omdat alle onderdelen samen draaien.

## 2. Het bedieningspaneel

Een gesloten wig op 45° voor het 7"-touchscreen en de Raspberry Pi.

- Het glas ligt **gelijk met de bovenplaat**, op een vulring.
- De wig hangt met een **T-haak** per zijkant in de voorwand: erdoor steken en een kwartslag draaien.
- De kabels lopen door een sleuf naar de kast.
- Tests controleren dat paneel en kast op elkaar aansluiten.

## 3. Printonderdelen

**Penhouder.** De eerste houder klemde mogelijk onvoldoende op de penas. De herziene versies:

- **PEN2:** nauwere asboring (20,0 in plaats van 20,2 mm) en een klem die makkelijker meegeeft.
- **PEN3:** penklem aan de overkant van de asklem, klemsleuf over de volle hoogte en twee ingekapselde M3-moeren (tijdens een printpauze ingestoken). Met bijhorende handknop KNOB2.

**Bewerkbare CAD-bestanden.** Een STL kun je moeilijk aanpassen. Daarom maakt een script van 17 onderdelen een Fusion-script en een SolidCraft-ontwerp, met tijdlijn en benoemde maten. Beide komen uit hetzelfde recept, dus een onderdeel wordt maar één keer beschreven ([uitleg](../Software/Simulator/exports/FUSION.md)).

### Van maat tot CAD-bestand

```mermaid
flowchart TD
    Geo["js/machineGeometry.js<br/>hoofdmaten en vormen"] --> Fab["js/fabrication.js<br/>printonderdelen, PEN2, PEN3, KNOB2"]
    Fab --> Export["tests/export.js"]
    Export --> Manifest["exports/print-*manifest.json<br/>alle maten uitgerekend"]

    Manifest --> PrintPy["tests/print-parts.py"]
    PrintPy --> STL["STL-bestanden"]
    Manifest --> StepPy["tests/step-parts.py"]
    StepPy --> STEP["STEP-bestanden"]

    Manifest --> CadPy["tests/cad-parts.py"]
    CadPy --> Recept["tests/cad/<br/>recept per onderdeel"]
    Recept --> Fusion["exports/fusion/*.py"]
    Recept --> SC["exports/solidcraft/*.sc"]

    STEP -. vergelijken .-> SC
    STL -. "vergelijken (zonder STEP)" .-> SC
    STL --> Print["3D-printen"]
```

Een maat pas je bovenaan aan, in de JavaScript. De bestanden daaronder worden opnieuw gegenereerd.

## 4. Repository en documentatie

- Het project herschikt in `Hardware/`, `Software/`, `Research/` en `Documentation/`.
- In elke map een README gezet en de links hersteld.
- Dubbele kastcode samengevoegd en losse documenten gebundeld.

## 5. Voorstelling en afwerking

- Samen met Jarno de socialmediapost gemaakt.
- Aan de poster (QR-code) en de PowerPoint gewerkt.
- Gravurebestanden gemaakt voor de buitenkant (Motio, VIVES en onze namen).
- Geholpen met lasersnijden en 3D-printen, en met Ward uitgezocht hoe het papier op de draaischijf vast kan.

## Wat nog getest moet worden

- **PEN3** is nagekeken op het model, maar nog niet fysiek getest.
- De **Fusion-scripts** (kast en printonderdelen) zijn nog niet in Fusion zelf uitgevoerd.
- De lasersnijbestanden hebben **geen kerfcompensatie** (correctie voor de breedte van de laserstraal).
- Het deksel van 4 mm heeft geen ribben: de **doorbuiging** moet op de gebouwde kast gecontroleerd worden.

## Zelf uitvoeren

| Wat | Vanuit map | Commando |
| --- | --- | --- |
| Lasersnijbestanden kast | `Hardware/BoxV3/lasersnij/generator` | `python main.py ..` |
| Bedieningspaneel | `Hardware/Bedieningspaneel` | `python genereer.py` |
| Tests kast en paneel | een van beide mappen hierboven | `python -m unittest` |
| CAD-bestanden printonderdelen | `Software/Simulator` | `python tests/cad-parts.py` (SolidCraft nodig) |
