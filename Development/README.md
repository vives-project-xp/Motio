# Historische ontwikkelhulp

Deze map bewaart de oude hulpmiddelen uit tmp, apart van de simulatoren en bouwbestanden.

| Map | Inhoud |
| --- | --- |
| [scripts](scripts) | Eenmalige SIMV7-bewerkingsscripts en de patroon-snelheidsanalyse |
| [reports](reports) | Bewaarde logs, snelheidsresultaten en het direct-drive-analyserapport |
| [references](references) | Het bij de analyse bewaarde motorreferentiebeeld |
| [python-packages/simv7-tools](python-packages/simv7-tools) | De destijds bijgehouden Python-pakketten, inclusief versies en licentiebestanden |

De scripts die met update of simv7 beginnen wijzigen simulatorbestanden. Het zijn historische eenmalige hulpmiddelen, geen noodzakelijke opstartstap. Voer ze niet automatisch uit om een simulator te bekijken.

De bewaarde pakketten bevatten Windows-/Python-versiegebonden onderdelen. Voor een nieuwe installatie gebruikt SIMV7 zijn eigen [requirements-print.txt](../Software/WARD-SIM/SIMV7/tests/requirements-print.txt). De bestaande omgevingsvariabele MOTIO_PYTHON_MODULES blijft beschikbaar; het standaardpad van print-parts.py wijst nu naar deze pakketmap.

Nieuwe lokale werkbestanden onder /tmp/ en /output/ worden genegeerd. Alleen de eerder bijgehouden historische exemplaren zijn naar deze archiefstructuur verplaatst.
