# Indeling van het archief

Geordend op 10 december 2026 vanuit commit `27252a1` (Archiveer oude prototypes en gShield-bestanden). De branch main is hierbij niet aangepast.

## Oude en nieuwe vindplaatsen

| Oude vindplaats | Nieuwe vindplaats |
| --- | --- |
| `Research/concept/v1, v2, v3` | `Hardware/BoxV1, Hardware/BoxV2, Hardware/BoxV3` |
| `Hardware/BestandenBoxV1` | `Hardware/BoxV1/lasersnij/handmatig` |
| `Schemas` | `Hardware/Schemas` |
| `documentation/architecture` | `Hardware/Schemas/Architectuur` |
| `documentation en Documentation` | `Documentation` |
| `Research/gShield v5b` | `Research/gShield-v5b/geschiedenis` |
| `Research/assets` | `assets bij BoxV1, Fusion-tandwiel en Stappenmotoren` |
| `Software/TestCode/TestCode RPI5` | `Software/TestCode/RaspberryPi5/testcode_rpi5.py` |
| `tmp/simv7-tools` | Niet meer meegeleverd; pakketten installeren via requirements |
| `tmp/*.py en tmp/*.js` | Niet meer meegeleverd; oude hulpmiddelen staan nog in commit `31311e8` |
| `tmp/logs en analyseresultaten` | Niet meer meegeleverd; oude resultaten staan nog in commit `31311e8` |
| `output` | `Documentation/assets/historische-uitvoer` |

De simulatorversies onder `Software/WARD-SIM/` houden hun bestaande paden.

## Samengevoegde identieke kopieën

Van 1.682 oorspronkelijke bestanden zijn 14 dubbele kopieën samengevoegd. Voor iedere samenvoeging is eerst de SHA-256 van de inhoud vergeleken. Verschillende documentversies zijn apart behouden onder `geschiedenis/`.

| Bewaard bestand | Oorspronkelijke vindplaatsen van dezelfde inhoud |
| --- | --- |
| [Documentation/assets/architectuur/box1.png](../Documentation/assets/architectuur/box1.png) | `Documentation/assets/architectuur/box1.png`<br>`documentation/assets/architectuur/box1.png` |
| [Documentation/assets/architectuur/stappenmotor.jpg](../Documentation/assets/architectuur/stappenmotor.jpg) | `Documentation/assets/architectuur/stappenmotor.jpg`<br>`documentation/assets/architectuur/stappenmotor.jpg` |
| [Hardware/Schemas/assets/Pi-gShield-pinlayout.png](../Hardware/Schemas/assets/Pi-gShield-pinlayout.png) | `Hardware/Schemas/assets/Pi-gShield-pinlayout.png`<br>`Schemas/Pi-gShield-pinlayout.png` |
| [Hardware/Schemas/assets/gShield.png](../Hardware/Schemas/assets/gShield.png) | `Hardware/Schemas/assets/gShield.png`<br>`Schemas/gShield.png` |
| [Research/BoxV1/Concept-drawer.pdf](../Research/BoxV1/Concept-drawer.pdf) | `Research/BoxV1/Concept-drawer.pdf`<br>`Research/concept/Concept drawer.pdf` |
| [Research/BoxV1/assets/boxV11.jpg](../Research/BoxV1/assets/boxV11.jpg) | `Research/BoxV1/assets/boxV11.jpg`<br>`Research/assets/boxV11.jpg` |
| [Research/BoxV1/assets/boxV12.jpg](../Research/BoxV1/assets/boxV12.jpg) | `Research/BoxV1/assets/boxV12.jpg`<br>`Research/assets/boxV12.jpg` |
| [Research/Fusion-tandwiel/assets/fusion-addins.png](../Research/Fusion-tandwiel/assets/fusion-addins.png) | `Research/Fusion-tandwiel/assets/fusion-addins.png`<br>`Research/assets/image-1.png` |
| [Research/Fusion-tandwiel/assets/fusion-create-spurgear.png](../Research/Fusion-tandwiel/assets/fusion-create-spurgear.png) | `Research/Fusion-tandwiel/assets/fusion-create-spurgear.png`<br>`Research/assets/image-3.png` |
| [Research/Fusion-tandwiel/assets/fusion-spurgear-addin.png](../Research/Fusion-tandwiel/assets/fusion-spurgear-addin.png) | `Research/Fusion-tandwiel/assets/fusion-spurgear-addin.png`<br>`Research/assets/image-2.png` |
| [Research/Fusion-tandwiel/assets/fusion-tandwiel-instellingen.png](../Research/Fusion-tandwiel/assets/fusion-tandwiel-instellingen.png) | `Research/Fusion-tandwiel/assets/fusion-tandwiel-instellingen.png`<br>`Research/assets/image-4.png` |
| [Research/Fusion-tandwiel/assets/fusion-tandwiel-resultaat.png](../Research/Fusion-tandwiel/assets/fusion-tandwiel-resultaat.png) | `Research/Fusion-tandwiel/assets/fusion-tandwiel-resultaat.png`<br>`Research/assets/image-5.png` |
| [Research/Fusion-tandwiel/assets/fusion-utilities.png](../Research/Fusion-tandwiel/assets/fusion-utilities.png) | `Research/Fusion-tandwiel/assets/fusion-utilities.png`<br>`Research/assets/image.png` |
| [Software/TestCode/Arduino/Arduino.ino](../Software/TestCode/Arduino/Arduino.ino) | `Software/TestCode/Arduino/Arduino.ino`<br>`Software/TestCode/TestCodeArduino` |

## Behoud en aanpassingen

Bij de eerste ordening zijn alle oorspronkelijke bestanden ondergebracht in de nieuwe structuur. Daarna is de map met losse ontwikkelhulp op verzoek verwijderd: eenmalige scripts, analyseresultaten en meegekopieerde Python-pakketten worden niet meer meegeleverd. Die inhoud blijft terug te vinden in commit `31311e8`. Ontwerpen, simulatorversies en projectdocumentatie blijven behouden. De oorspronkelijke project-README staat in [Projectoverzicht-historisch.md](Projectoverzicht-historisch.md).

De paden van de twee Fusion-wigkoppelingen in Box V2/V3 en de paneel-afstemmingstest zijn bijgewerkt. Het SIMV7-printscript gebruikt geïnstalleerde pakketten of de optionele omgevingsvariabele `MOTIO_PYTHON_MODULES`. Er zijn geen historische ontwikkel- of exportscripts uitgevoerd om ontwerpen opnieuw te genereren.

Nieuwe lokale tmp- en output-bestanden blijven buiten Git. De vier oude previewbeelden uit output blijven onder Documentation bewaard.
