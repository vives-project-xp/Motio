# CLAUDE.md – Motio

## Architectuur
- `Software/Simulator/` – webgebaseerde simulator van de tekenmachine. Startpunt `index.html`, code in `js/`.
- `Software/Simulator/tests/` – Node-tests (`*.test.js`) en exportscripts naar `exports/`.
- `Software/Simulator/tests/cad/` – parametrisch bouwrecept per printonderdeel (uit de printmanifests), met schrijvers voor Fusion (script) en SolidCraft (`.sc`). Gebruikt door `tests/cad-parts.py`.
- `Software/Simulator/exports/` – gegenereerde STL, STEP, SVG/DXF, manifests, Fusion-scripts en SolidCraft-ontwerpen.
- `Software/Pi-Interface/`, `Software/TestCode/` – software voor de Raspberry Pi en losse testcode.
- `Hardware/`, `Documentation/`, `Research/` – hardware-ontwerp, documentatie en onderzoek.

## Starten, bouwen, testen (vanuit `Software/Simulator`)
- Simulator: `node tests/serve.js`, daarna de pagina openen.
- Tests: `node tests/logic.test.js` (en de andere `*.test.js`), zie `tests/README.md`.
- CAD-recept: `cd tests; python -m unittest discover -s cad -t .`
- Parametrische CAD-export: `python tests/cad-parts.py` (vereist `solidcraft-cli`).
