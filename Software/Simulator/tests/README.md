# tests

Deze bestanden horen bij het ontwerp en de losse simulator. Ze hoeven niet mee naar de Pi: de gebruikte bediening en simulatie zitten al in [MotioMenu.py](../../Pi-Interface/README.md).

## Wat is dit?
Automatische controles voor de simulator en hulpscripts om de exportbestanden opnieuw te maken.

## Waarom?
De tests controleren de berekeningen van het ontwerp, zoals vrijloop, bereik en singulariteiten. Ze vervangen geen fysieke test van de machine. Draai ze dus altijd na een aanpassing in [js](../js/README.md).

## Controles (Node.js)
Vanuit de map `Software/Simulator`:

```powershell
node tests/logic.test.js
node tests/construction.test.js
node tests/assembly-connections.test.js
node tests/integration.test.js
node tests/patterns.test.js
```

| Test | Wat controleert het? |
|---|---|
| `logic.test.js` | Rekenlogica van de modules: kinematica, controles, patronen, simulatie |
| `construction.test.js` | Onderdelen en boorgaten uit de onderdelenlijst en de fabricage |
| `assembly-connections.test.js` | Dat de montagestappen en de verbindingen tussen onderdelen kloppen |
| `integration.test.js` | De pagina `index.html` met alle scripts samen, in een nagebootste browser |
| `patterns.test.js` | De patronen en hun verloop in de simulatie |
| `browser.test.js` | Optioneel: een echte browser-test (Playwright, eerst `serve.js` starten) |

## Exportbestanden opnieuw maken
| Script | Wat maakt het? |
|---|---|
| `export.js` | Schrijft de SVG-, DXF-, JSON- en manifestbestanden naar [exports](../exports/README.md) |
| `render-preview.js` | Maakt de voorbeeldafbeeldingen (PNG) in exports |
| `print-parts.py` | Maakt de STL-bestanden voor 3D-printen. Vereist Python en `requirements-print.txt` |
| `step-parts.py` | Maakt 17 bewerkbare CAD-solids als STEP, uit beide printmanifests plus de passingproeven. Vereist Python en `requirements-cad.txt`. Leest elke STEP opnieuw in en controleert de solid |
| `cad-parts.py` | Maakt per printonderdeel een parametrisch Fusion-script en een SolidCraft-ontwerp (`.sc`) met tijdlijn en benoemde maten. Code in [cad/](cad/). Vereist `solidcraft-cli` (of `--skip-solidcraft`). Bouwt elke `.sc` opnieuw en vergelijkt met `step-validation.json` |
| `serve.js` | Kleine lokale webserver om de simulator te bekijken |

Voor alleen de herziene PEN2-asklem: `node tests/export.js --pen2-only`, daarna `python tests/print-parts.py --pen2-only`. Dit maakt een aparte STL, manifest en meshcontrole zonder de oorspronkelijke V7-bestanden te overschrijven. Zie [printinstructies](../exports/PRINTING.md#pen2--herziene-asklem).

Voor de herziene PEN3 (M3-penklem aan de overkant, ingekapselde moeren) en KNOB2: `node tests/export.js --revisions`, daarna `python tests/print-parts.py --revisions`. Dat schrijft `print-revisions-manifest.json`, de STL's en `print-revisions-validation.json`, met de pauzehoogtes voor de moeren. Zie [printinstructies](../exports/PRINTING.md#pen3-en-knob2--m3-penklem-aan-de-overkant-ingekapselde-moeren).

Voor de Fusion-bestanden, nadat manifests en STL's zijn bijgewerkt:

```powershell
python -m pip install -r tests/requirements-cad.txt
python tests/step-parts.py --compare-stl
```

Dit maakt één `.step` per STL en `step-validation.json`. `--compare-stl` controleert ook afmetingen (maximaal 0,05 mm verschil) en volume (maximaal 1% verschil) ten opzichte van de bestaande 96-segment-STL's. Zonder die optie zijn STL-bestanden niet nodig. Voor alleen PEN2 voeg je `--pen2-only` toe; het controlerapport heet dan `step-pen2-validation.json`. De brongeometrie blijft in de simulator en de printmanifests; STEP bevat geen oorspronkelijke Fusion-schetsgeschiedenis. Zie [FUSION.md](../exports/FUSION.md).

Gebruik een Python-omgeving met de pakketten uit `requirements-cad.txt`. Met `MOTIO_CAD_MODULES` kun je ook een eigen pakketmap kiezen.

```mermaid
flowchart LR
    js["js/<br/>simulator-code"] --> export["export.js<br/>print-parts.py"]
    export --> out["exports/<br/>SVG, DXF, STL, JSON"]
    js --> tests["*.test.js<br/>controleren"]
```

## Let op
Installeer voor de STL-export de pakketten uit `requirements-print.txt` in een virtuele omgeving; zie de [simulator-README](../README.md#controles-opnieuw-uitvoeren). Met `MOTIO_PYTHON_MODULES` kun je een eigen pakketmap kiezen. Benodigde Python-pakketten worden niet meegeleverd in de repository of het archief.
