# Printonderdelen bewerken in Autodesk Fusion

Bij elk van de **17 STL-bestanden** staat nu een gelijknamig **`.step`-bestand**: de 14 oorspronkelijke onderdelen, de PEN2-vervanger en de twee passingproeven. Elk bestand bevat één CAD-solid in millimeters, in dezelfde oriëntatie als de printversie, met de onderzijde op z=0.

De STEP-bestanden zijn opgebouwd uit de brongeometrie in de printmanifests. Ronde gaten en buitenvlakken zijn echte cilindervlakken; moervakken blijven zeshoekig. Ook de gesloten luchtkamers in de armen zijn behouden.

## Openen en aanpassen

1. Kies in Fusion **File → Open → Open from my computer** en open bijvoorbeeld `MOTIO-V7-PEN2.step`. Gebruik voor CAD-bewerking het STEP-bestand; de STL blijft beschikbaar voor de slicer.
2. Bewerk het solid in de **Design / Solid**-omgeving. Met **Modify → Press Pull (Q)** kun je vlakken en cilindervlakken aanpassen. Je kunt ook nieuwe schetsen, uitsparingen, extrusies en afrondingen toevoegen.
3. Sla je bewerkte versie op als een eigen Fusion-ontwerp. Voor een lokaal Fusion-bestand kies je **File → Export → Autodesk Fusion Archive (`.f3d`)**. Geef dit een eigen naam zodat het bij opnieuw genereren behouden blijft.
4. Exporteer na de aanpassing opnieuw een STL voor het printen, in millimeters.

STEP bevat **geen oorspronkelijke Fusion-schetsen, maatconstraints of feature-tijdlijn**. Je bewerkt de geïmporteerde solid rechtstreeks. **Capture Design History** kan je nieuwe bewerkingen vastleggen, maar reconstrueert de oorspronkelijke schetsen niet. Als Fusion directe wijzigingen blokkeert, gebruik dan de directe modelleermodus of bewerk de geïmporteerde Base Feature.

De bestanden zijn automatisch met OpenCascade opnieuw ingelezen en gecontroleerd, niet handmatig in Fusion getest. Resultaten staan in [step-validation.json](step-validation.json): één geldige solid per bestand, behoud van afmetingen en volume na STEP-export, en vergelijking met de bestaande STL. Kleine verschillen met de STL komen door de 96-hoekige benadering van ronde vlakken in de mesh; STEP gebruikt exacte cirkels.

## Parametrisch bewerken (Fusion en SolidCraft)

Wil je een maat aanpassen en het onderdeel laten meegroeien, gebruik dan de parametrische versies in plaats van STEP. Fusion en SolidCraft zijn verschillende programma's met elk een eigen formaat. Daarom is er per programma een eigen bestand, beide gemaakt uit hetzelfde recept:

| Programma | Bestand | Openen |
|---|---|---|
| SolidCraft | `solidcraft/<code>_<naam>.sc`, bv. `P_penas.sc` | Gewoon openen. De tijdlijn en parameters zitten erin |
| Autodesk Fusion | `fusion/<code>_<naam>/<code>_<naam>.py`, bv. `fusion/P_penas/P_penas.py` | **Utilities → Add-Ins → Scripts and Add-Ins → + → Script or add-in from my computer**, kies de map en klik **Run**. Het script maakt een nieuw ontwerp en bouwt het onderdeel op. Bewaar het daarna als Fusion-ontwerp |

Elk onderdeel is opgebouwd zoals in de simulator: elk blok (ring, balk, oor …) is een eigen body, met daarin zijn boring, gaten, moervakken en sleuven weggesneden. Daarna worden de blokken samengevoegd en in printligging gedraaid (stap **Printligging**).

Maten pas je aan via **Modify → Change Parameters** (Fusion) of het parametervenster (SolidCraft). Elke parameter heeft een Nederlandse naam en een korte uitleg in de kolom *Comment*. Zo werken de namen:

- **Ronde gaten en buitenmaten zijn diameters** (`_d`), **moervakken een sleutelwijdte** (`_sw`, de maat tussen twee vlakke kanten), en verder `_hoogte`, `_diepte`, `_breedte`, `_lengte`, `_wand`.
- **Gelijke gaten delen één parameter.** De vier naafboutgaten van een kruk zijn samen `naafbout_gat_d`; bij PEN2 veranderen kraag en penhouder samen.

De belangrijkste namen bij PEN en PEN2:

| Parameter | Wat is het? |
|---|---|
| `penas_boring_d`, `penas_boring_diepte` | De boring waarin de holle penas (onderdeel P) steekt: de asklem |
| `pengat_d` | Het gat waar de pen zelf door gaat |
| `klemsleuf_breedte` | De spleet die de asklem laat veren |
| `asklem_bout_gat_d`, `asklem_moer_sw` | Bout en moer die de asklem dichttrekken (in de klemoren) |
| `klemschroef_gat_d`, `penklem_moer_sw` | Schroef en moer die de pen vastklemmen (M4 bij PEN en PEN2, M3 bij PEN3) |
| `drukblok_kamer_d` | De kamer voor het drukblok (PAD) |
| `asklem_kraag_d`, `penhouder_d` | Buitendiameter van de kraag (alleen PEN2) en van de penhouder |

In de tijdlijn heten de stappen naar hun onderdeel, bijvoorbeeld *penhouder penas boring* of *klemoor_moer m3 moer*.

Let op:
- **Posities liggen vast.** Alleen afmetingen (stralen, hoogtes, breedtes, wanddiktes) zijn parameters. Een gat blijft op dezelfde plek staan als je de ring hoger maakt.
- **Printligging na een wijziging.** De laatste stap draait en verschuift het onderdeel met een vaste waarde. Na een flinke wijziging ligt de onderkant misschien niet meer precies op z=0. Leg het onderdeel dan in de slicer op zijn vlak.
- De SolidCraft-bestanden zijn automatisch opnieuw opgebouwd en vergeleken met de STEP-bestanden: zelfde volume, afmetingen en ligging, alle schetsen volledig bepaald, en een maat veranderen bouwt het onderdeel zonder fouten opnieuw op. Zie [parametric-validation.json](parametric-validation.json).
- De **Fusion-scripts zijn niet in Fusion zelf getest**, alleen nagelopen met een nagebootste Fusion-omgeving. Meldt Fusion een fout, dan toont het script de foutmelding.
- De passingproeven (`fit-coupon`, `shaft-coupon`) hebben geen parametrische versie. Daarvoor blijft de STEP.
- PEN3 en KNOB2 hebben geen STEP. Hun `.sc` wordt vergeleken met de STL uit `print-revisions-validation.json` (op 1% volume en 0,05 mm). Ontbreekt dat rapport, dan meldt `cad-parts.py` dat er niets te vergelijken valt.

Opnieuw maken, vanuit `Software/Simulator` (vereist SolidCraft met `solidcraft-cli` op het PATH, of de omgevingsvariabele `MOTIO_SOLIDCRAFT_CLI`):

```powershell
python tests/cad-parts.py               # alle onderdelen
python tests/cad-parts.py --pen2-only   # enkel PEN2
python tests/cad-parts.py --revisions-only   # enkel PEN3 en KNOB2
python tests/cad-parts.py --skip-solidcraft   # enkel de Fusion-scripts
```

Opnieuw maken overschrijft `solidcraft/` en `fusion/`. Sla je eigen bewerkte versie dus onder een andere naam op.

## Opnieuw genereren

Vanuit `Software/Simulator`, in een Python-omgeving met [requirements-cad.txt](../tests/requirements-cad.txt):

```powershell
python -m pip install -r tests/requirements-cad.txt
python tests/step-parts.py --compare-stl
```

Het script leest `print-manifest.json` en `print-pen2-manifest.json`. Na wijzigingen aan de simulator maak je eerst die manifests en de STL's opnieuw; zie [tests](../tests/README.md). De passingproeven gebruiken dezelfde maten als `print-parts.py`.

Voor alleen PEN2:

```powershell
node tests/export.js --pen2-only
python tests/print-parts.py --pen2-only
python tests/step-parts.py --pen2-only --compare-stl
```

Die laatste opdracht maakt `MOTIO-V7-PEN2.step` en `step-pen2-validation.json`. De andere STEP-bestanden blijven behouden. Bij een volledige export wordt `step-validation.json` voor alle onderdelen vernieuwd.

Wijzigingen die je zelf in Fusion doet, gaan niet terug naar de simulator of de manifests. Bewaar je aangepaste Fusion-ontwerp dus apart. Opnieuw genereren overschrijft de bijgeleverde STEP-bestanden.

## Autodesk-uitleg

- [Ontwerpen en STEP-bestanden openen](https://help.autodesk.com/cloudhelp/ENU/Fusion-Designs/files/ASM-OPEN-FUSION-DESIGN.htm)
- [Direct modelleren van geïmporteerde CAD-modellen](https://www.autodesk.com/learn/ondemand/tutorial/direct-modeling-imported-3d-cad-models?contextId=AP-DIRECT-MODELING-IMPORTED-3D-CAD-MODELS)
- [Waarom geïmporteerde bestanden geen oorspronkelijke tijdlijn bevatten](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Imported-files-do-not-contain-timeline-features-in-Fusion-360.html)
