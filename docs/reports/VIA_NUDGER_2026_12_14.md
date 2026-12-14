# ViaNudger — contrôle ciblé du lot 2

Sur neuf paires validées, la longueur passe de 6 686,078 à 6 685,011 mm.
Le gain de **1,067 mm** s’accompagne de trois coudes supplémentaires
(1 076 → 1 079) et de trois objets supplémentaires (2 455 → 2 458).
Le nombre d’angles vifs reste à dix. Aucune entrée CMS comparable
dégradée n’a été mesurée. Le nombre de vias est conservé sur chaque carte.

| Carte | Gain face au lot 1 en mm | Propositions G3.4 avec G4 |
|---|---:|---:|
| set17/rfswitch01 | 0,90481 | 1 |
| set12/odmr_adf_board | 0,16216 | 3 |
| Sept signatures de routage inchangées | 0 | 0 |

La finition CMS d’odmr_adf_board a été refusée. Le résultat conservé passe
le contrôle externe. Les quatre propositions précèdent les contrôles
finaux et ne prouvent pas que quatre déplacements ont été conservés.

## Méthode et limites

Référence [lot 1 à 9c99263](data/step_slider_20261214.json), série de 20 s.
Parmi les résultats acceptés avec un temps moteur inférieur à six secondes,
retenir les dix fichiers ayant le plus d’occurrences de via. Comparer les
empreintes des entrées PCB, projet et règles présentes à la référence.
Avec KiCad 10 et `tools/benchmark_pareto.py`, exécuter sur copies de la carte
entière, pas 0,1 mm, vias mobiles, une répétition G4, corridor et centrage
désactivés. Le banc local relève aussi `via_nudges_proposed` après le moteur.
Quatre processus au maximum. Mesurer après G5, validation native, finition,
application, sauvegarde et DRC différentiel externe avec remplissage.
Voir les [mesures par carte](data/via_nudger_20261214.json).

Sur set24/dawson_trigger, le DRC externe a refusé un écart de sérigraphie
de 0,050 mm pour 0,150 mm requis. La reprise isolée passe avec une autre
signature de routage. Cause indéterminée. Les deux essais sont exclus
des totaux. Aucun assouplissement du DRC.

La sélection privilégie les cartes rapides avec de nombreux vias, y compris
des vias non mobiles. Elle ne représente pas les 323 entrées du corpus.
Les temps de référence ont été recueillis séparément. Aucune conclusion
sur la vitesse. Les tests synthétiques couvrent aussi le corridor activé.
