# exports

Deze bestanden horen bij het ontwerp en de losse simulator. Ze hoeven niet mee naar de Pi: de gebruikte bediening en simulatie zitten al in [MotioMenu.py](../../Pi-Interface/README.md).

## Wat is dit?
Alles wat de simulator **uitvoert** voor de echte wereld: 3D-printbestanden, lasersnijbestanden, de onderdelenlijst, tekeningen en controlerapporten.

## Waarom staat het in git?
Zo kan iemand zonder Node.js of Python de onderdelen direct printen en snijden. Deze bestanden worden **gegenereerd**: pas ze niet met de hand aan, maar pas de simulator aan en genereer opnieuw (zie [tests](../tests/README.md)).

## Inhoud
| Soort | Bestanden | Gebruik |
|---|---|---|
| 3D-printen | `*.stl` (14 onderdelen + 2 passingproeven + PEN2-vervanger) | Printen in PLA. Aantallen en instellingen: [PRINTING.md](PRINTING.md) |
| Bewerken in Fusion | `*.step` (dezelfde 17 modellen) | Eén CAD-solid per bestand met exacte ronde vlakken. Openen en aanpassen: [FUSION.md](FUSION.md). Geen oorspronkelijke Fusion-tijdlijn |
| Parametrisch bewerken | `fusion/<code>_<naam>/<code>_<naam>.py`, `solidcraft/<code>_<naam>.sc` (bv. `P_penas.sc`) | De printonderdelen (ook PEN2, PEN3 en KNOB2) met tijdlijn en benoemde maten, apart voor Fusion en SolidCraft. Zie [FUSION.md](FUSION.md#parametrisch-bewerken-fusion-en-solidcraft) |
| Lasersnijden | `*-bottom`, `-front-back`, `-platter`, `-rib`, `-side`, `-top-plate` als `.svg` en `.dxf` | Snijden in MDF. `MOTIO-V7-laser-layout.svg` is het snijplan op een plaat |
| Tekeningen | `*-mechanical`, `-mounting`, `-section`, `-pen-detail` (`.svg`) | Uitleg bij montage |
| Onderdelenlijst | `MOTIO-V7-BOM.csv` | Wat je moet kopen of maken |
| Controlerapporten | `design-validation.json`, `pattern-validation.json`, `print-validation.json`, `print-pen2-validation.json`, `step-validation.json`, `parametric-validation.json` | Ontwerp-, mesh- en STEP-controles; fysieke klemming apart testen |
| Manifests | `laser-manifest.json`, `print-manifest.json`, `print-pen2-manifest.json` | Machineleesbare lijst van de onderdelen |
| Voorbeeldbeelden | `*-preview.png` | Snel bekijken zonder bestanden te openen |

## Hoe ontstaan ze?
```mermaid
flowchart LR
    sim["Simulator<br/>(js/)"] --> gen["tests/export.js<br/>tests/print-parts.py"]
    gen --> stl["STL<br/>3D-printen"]
    sim --> cad["tests/step-parts.py<br/>via printmanifests"]
    cad --> step["STEP<br/>bewerken in Fusion"]
    sim --> para["tests/cad-parts.py<br/>via printmanifests"]
    para --> param["Fusion-script / .sc<br/>parametrisch bewerken"]
    gen --> svg["SVG / DXF<br/>lasersnijden"]
    gen --> json["JSON / CSV<br/>controle en lijsten"]
```

## Let op
De kast van [BoxV3](../../../Hardware/BoxV3/README.md) is 4 mm MDF en gebruikt **niet** de MDF-bestanden hier (die zijn voor 6 mm). Van deze map gebruikt Box V3 enkel de **STL-bestanden** (de PLA-onderdelen).
