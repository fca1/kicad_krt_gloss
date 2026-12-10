# Protection des contacts thermiques pendant le gloss — KiCad 10.0.8

## Reaction Wheel FOC

Le candidat de la V2 `8fca2f0` déplaçait une piste de 0,30 mm de `+3.3V` dans le contact thermique de `C11.2`, sur F.Cu. KiCad trouvait une branche pour deux requises après remplissage. La piste retirée passait à 0,3005 mm du cuivre local protégé, pour un espacement requis de 0,3000 mm. L’axe de la diagonale proposée pénétrait dans ce cuivre. Le moteur révisé écarte ce candidat lors du calcul et peut conserver les autres améliorations du même net.

![Superposition des deux tracés de +3.3V au remplissage de référence de C11.2](V2_THERMAL_C11.png)

Les deux vues utilisent le **même remplissage GND de référence** et la même échelle. La piste orange de gauche est le candidat refusé au DRC. Celle de droite provient de la sortie certifiée. La superposition de gauche montre donc le recouvrement qui provoque le retrait de cuivre au remplissage suivant.

## Contrainte géométrique

Pour chaque paire pad-zone que KRT identifie comme connectée par thermique, le moteur découpe le **cuivre déjà rempli** dans une fenêtre autour du pad. La fenêtre est la boîte englobante du pad, étendue de l’intervalle thermique de la zone et d’une largeur minimale de cuivre de zone. Seules les portions de cuivre connexes qui touchent la boîte du pad sont retenues. Les trous du remplissage sont conservés. Une piste ou un via étranger doit respecter la clearance de ce cuivre sur chaque couche concernée. La décision utilise la distance du segment ou du centre du via au polygone et la demi-largeur de l’objet. Les dimensions viennent de la carte. La tolérance de comparaison est d’un nanomètre.

Les polygones locaux sont construits une fois par contexte de recherche. Un index de leurs boîtes englobantes évite de calculer une distance détaillée pour les objets éloignés. Le filtre s’applique aux propositions de tracés, de jonctions et de vias avant acceptation. Il ne lance aucun remplissage ni DRC par candidat. Le contrôle final de KiCad conserve ses propres règles, remplit les zones et vérifie les sorties.

Le calcul CLI lit les polygones de zone enregistrés dans le fichier source. Le plugin détache les contours et les trous du PCB ouvert avant de démarrer le travail en arrière-plan. Sur une copie détachée de Reaction Wheel avec l’API native de KiCad 10.0.8, les deux chemins trouvent 46 portions de contact. Le parcours du plugin conserve 13 nets améliorés et réussit dès sa première comparaison DRC.

La contrainte est conservatrice. Elle protège tout le cuivre de contact identifié, y compris si plusieurs branches permettraient encore de satisfaire le minimum demandé. La boîte d’un pad peut aussi inclure du cuivre au voisinage d’un angle arrondi. Un remplissage manquant ou périmé, une règle personnalisée ou un intervalle thermique surchargé au pad peuvent limiter la prédiction. Le DRC natif garde l’autorité sur ces situations. Le calcul ne garantit pas la conservation de chaque îlot après un changement distant.

KiCad utilise le remplissage et la géométrie des branches pour évaluer la connexion. Le vérificateur natif examine notamment le contour du pad à mi-intervalle thermique et les îlots auxquels aboutissent les branches. [Manuel KiCad 10, propriétés de connexion du pad](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html#creating-and-editing-footprints) · [Remplisseur KiCad 10.0.8](https://github.com/KiCad/kicad-source-mirror/blob/10.0.8/pcbnew/zone_filler.cpp) · [Contrôle natif des connexions de zone](https://github.com/KiCad/kicad-source-mirror/blob/10.0.8/pcbnew/drc/drc_test_provider_zone_connections.cpp)

## Protocole

Seize sources distinctes. Les huit cartes historiques reprennent la campagne précédente. Les huit nouvelles ont été choisies avant mesure parmi les cartes KRT routées disponibles, quatre moyennes et quatre complexes. Chaque version reçoit les mêmes fichiers de projet et de règles, une grille de 0,1 mm, le budget de 20 s pour la recherche, les vias mobiles, une passe supplémentaire autorisée, tous les nets routés admissibles et le corridor désactivé. La commande est `python gloss.py ENTREE SORTIE --grid-step 0.1 --budget-seconds 20 --json-out MESURES`.

Le temps total va de l’appel au moteur à la validation ou au refus de publication, hors import initial. Le temps moteur inclut la construction des contraintes et G5. Le DRC natif est exécuté avec remplissage des zones. Une comparaison initiale appelle KiCad pour la source et pour la proposition. Chaque nouvel essai appelle KiCad sur une autre proposition. Les deux versions sont mesurées en processus séparés, un passage chronométré par carte et par version finale. Les petits écarts de temps n’établissent pas une accélération reproductible.

La qualité est mesurée sur les fichiers écrits et relus. Un coude correspond à un changement de direction en un sommet de degré deux sur une couche, hors centre de pad ou de via. Les angles d’au moins 90° sont aussi comptés séparément. Pour les pads SMD allongés, la mesure suit les segments cachés dans le pad jusqu’à la première sortie visible, sur les terminaisons univoques comparables. Un gain de longueur ou de coudes est mesuré depuis la carte d’entrée. La publication refusée est exclue des mesures de qualité et reste incluse dans les temps.

## Huit cartes de référence

| Carte | Difficulté KRT | Temps total avant → après (s) | Comparaisons DRC | Coudes retirés | Longueur retirée (mm) |
|---|---|---:|---:|---:|---:|
| ESP32-S3 M.2 | Moyenne | 6,08 → 6,09 | 2 → 2 | 30 → 30 | 1,14 → 1,14 |
| Reaction Wheel FOC | Moyenne | 12,74 → 2,39 | 7 → 1 | 18 → 15 | 10,27 → 11,68 |
| PoCat Comms | Moyenne | 2,85 → 2,90 | 1 → 1 | 30 → 30 | 2,75 → 2,75 |
| Framos CSI | Moyenne | 2,46 → 2,50 | 1 → 1 | 77 → 77 | 10,80 → 10,80 |
| Crazyflie FPGA Deck | Complexe | 5,72 → 5,68 | 2 → 2 | 12 → 12 | 4,57 → 4,57 |
| MGH80 Z80 SBC | Complexe | 6,40 → 6,00 | 1 → 1 | 210 → 200 | 98,18 → 92,81 |
| ICT Baseboard | Complexe | 5,20 → 5,32 | 1 → 1 | 86 → 86 | 49,35 → 49,35 |
| GMSL Deserializer | Complexe | 11,88 → 12,47 | 1 → 1 | 95 → 95 | 18,26 → 18,26 |

Huit fichiers certifiés dans les deux versions. Temps cumulé de 53,33 à 43,36 s. Le temps moteur passe de 19,56 à 20,03 s. Les comparaisons DRC passent de 16 à 10. Les gains de gloss passent de 558 à 545 coudes retirés et de 195,31 à 191,35 mm de cuivre retiré. Les deux versions suppriment 19 coudes d’au moins 90°, redressent 20 sorties SMD et conservent toutes les sorties initialement axiales parmi 995 sorties comparables.

## Huit cartes supplémentaires

| Carte | Difficulté KRT | Temps total avant → après (s) | Comparaisons DRC | Coudes retirés | Longueur retirée (mm) |
|---|---|---:|---:|---:|---:|
| Active Scope Probe 2 GHz | Moyenne | 8,38 → 8,61 | 3 → 3 | Refus DRC | — |
| Storm Tracker | Moyenne | 7,40 → 6,99 | 1 → 1 | 22 → 22 | 0,07 → 0,07 |
| IR Irradiance Probe | Moyenne | 2,43 → 2,52 | 1 → 1 | 8 → 9 | 1,36 → 1,36 |
| Jetson AGX CSI Adapter | Moyenne | 9,99 → 8,15 | 2 → 2 | 20 → 20 | 8,26 → 8,26 |
| Agricultural Smart Switch | Complexe | 50,30 → 63,83 | 2 → 2 | 248 → 248 | 82,62 → 82,62 |
| USB-C Power Adapter | Complexe | 3,32 → 3,48 | 1 → 1 | 31 → 31 | 3,78 → 3,78 |
| Job ICT Bottom | Complexe | 3,89 → 3,99 | 1 → 1 | 41 → 32 | 16,08 → 11,89 |
| Video Latency Probe | Complexe | 9,97 → 9,21 | 1 → 1 | 58 → 58 | 5,19 → 5,19 |

Sept fichiers certifiés dans les deux versions. Temps cumulé de 95,68 à 106,79 s, avec douze comparaisons DRC par version. Le temps moteur passe de 44,89 à 51,90 s. Sur les sept publications, les gains passent de 428 à 420 coudes retirés et de 117,36 à 113,17 mm. Les deux versions suppriment sept coudes d’au moins 90°, redressent 18 sorties SMD et conservent les sorties initialement axiales parmi 1 068 sorties comparables. Sur Active Scope Probe, les deux publications sont refusées pour des constats différentiels de pont de vernis épargne entre nets. La qualité d’une sortie certifiée ne peut pas être mesurée pour cette carte.

## Interprétation

Reaction Wheel passe de sept comparaisons à une, de 12,74 à 2,39 s et de douze à treize nets améliorés. La nouvelle géométrie gagne 11,68 mm contre 10,27 mm auparavant et retire quinze coudes contre dix-huit. IR Irradiance gagne un coude à longueur retirée identique. Les pertes de simplification les plus marquées sont sur MGH80 (dix coudes et 5,37 mm de gain en moins) et Job ICT Bottom (neuf coudes et 4,19 mm de gain en moins).

La seconde série expose aussi la sensibilité du temps à Agricultural Smart Switch. La sortie a exactement les mêmes enregistrements de pistes et de vias qu’auparavant, après neutralisation des UUID. Sur le passage de publication chronométré, elle prend 63,83 s contre 50,30 s. Les temps détaillés du moteur et les secondes vérifications sont conservés dans les données de campagne.

Un rejeu de diagnostic sur Agricultural Smart Switch, hors publication et en inversant l’ordre des versions, mesure 35,57 s pour le moteur précédent et 37,03 s pour le moteur révisé. Dans ce dernier, la construction du modèle thermique prend 0,111 s et l’ensemble des tests de candidats 0,010 s. Le temps de recherche complet est respectivement de 15,78 et 15,83 s. Le surcoût direct mesuré du modèle ne suffit donc pas à expliquer les 13,53 s d’écart du premier passage de publication.

Sur l’ensemble, quinze fichiers sur seize sont publiés puis vérifiés par un deuxième DRC différentiel indépendant, sans retrait supplémentaire. Les seize empreintes source ont été contrôlées. [Données par carte, empreintes et décisions DRC](data/v2_thermal_sixteen.json).
