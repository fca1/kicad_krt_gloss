# StepSlider, lot 1 — comparaison avec KRGloss 5.3.0

Sur **252 paires validées**, la version avec StepSlider économise au total
**275,565 mm et 750 coudes** par rapport à la 5.3.0. Le gain représente
0,030 % de la longueur finale de référence. Le gain médian par entrée est
nul. Le gain cumulé ne prédit donc pas celui d’une carte particulière.

[Tableau par carte](data/step_slider_20261214.csv) · [Mesures, empreintes et contrôles](data/step_slider_20261214.json)

## Cuivre enregistré, budget de recherche de 20 s

| Mesure sur les mêmes 252 entrées | 5.3.0 | Lot 1 | Écart du lot 1 |
|---|---:|---:|---:|
| Longueur native, mm | 924 672,955 | 924 397,391 | −275,565 |
| Pistes droites et arcs | 366 246 | 365 495 | −751 |
| Coudes | 242 880 | 242 130 | −750 |
| Angles vifs | 4 858 | 4 834 | −24 |
| Entrées de pads comparables dégradées | 0 | 0 | 0 |
| Temps moteur médian, s | 14,57 | 15,22 | +0,65 |
| Temps total médian hors DRC externe, s | 34,64 | 32,50 | −2,14 |

Les écarts sont calculés avant arrondi. Le tableau CSV exprime les gains
dans l’autre sens, référence moins lot 1. Un gain positif indique donc
du cuivre ou des coudes économisés. Le pas de comparaison de la longueur
est de 0,00001 mm. On compte 98 cartes plus courtes, 111 à longueur égale
et 43 plus longues. Sur 103 cartes, toute la signature du routage est
identique, en ignorant l’ordre des objets et les UUID. Les coudes diminuent
sur 59 entrées, augmentent sur 36 et restent stables sur 157.

## Effet des limites de recherche

| Sélection de paires | Entrées | Plus courtes | Plus longues | Gain, mm | Coudes retirés |
|---|---:|---:|---:|---:|---:|
| Au moins un glissement proposé | 117 | 80 | 30 | 324,107 | 559 |
| Aucun glissement proposé | 135 | 18 | 13 | −48,543 | 191 |
| Deux moteurs sous 20 s | 142 | 35 | 10 | 151,202 | 33 |
| Deux moteurs sous 20 s et glissement proposé | 49 | 34 | 10 | 145,256 | 26 |

Les deux dernières lignes recoupent les précédentes. Les 291 glissements
comptés sont des propositions G3/G4. Une reprise ou une finition peut
les modifier ou les retirer. Sur les 117 entrées concernées, le gain
médian est de 0,803 mm. Le temps de recherche partagé entre nets, la charge
de la machine et la récupération après refus influent sur les autres étapes.
Une proposition absente peut aussi avoir consommé du temps de recherche.
Sur 90 paires le lot 1 a signalé un budget épuisé. Le temps moteur inclut
la certification G5 et peut dépasser 20 s sans expiration de la recherche.
La charge parallèle variable ne permet pas de conclure à une accélération
du traitement total ni d’attribuer tous les écarts à la seule géométrie.

## Contrôles sur copies avec 120 s de recherche

Onze cas choisis pour comprendre les gains, les écarts défavorables et les
effets du délai. Tous les couples passent le contrôle externe à 120 s.
Ces essais restent séparés de la campagne principale.

| Carte | Gain à 120 s, mm | Coudes retirés |
|---|---:|---:|
| job_ict_bottom | 59,559 | 1 |
| cgmatt__nano_eeprom_programmer | 22,280 | 6 |
| magic_keys | 13,476 | −1 |
| teacup_carrier | 11,269 | 0 |
| allwinner_h3_ddr3 | 1,238 | −1 |
| byobc_6502_debugger | 0 | 0 |
| byobc_6502_debugger_modified | 0 | 0 |
| nixie_synthron | 0 | 0 |
| upsy_desky | −1,175 | −1 |
| f3_nvme_backplane | −5,801 | −4 |
| z80_devboard_rp2040 | −7,152 | −24 |

Sur `byobc_6502_debugger_modified`, la différence de −74,180 mm à 20 s
disparaît à 120 s. Les deux sorties ont alors la même signature.
`teacup_carrier` passe de −24,369 à +11,269 mm. Les deux recherches
atteignent encore le délai à 120 s sur `z80_devboard_rp2040`.
Sur `upsy_desky`, l’écart se concentre sur le net +5V.
Sur `f3_nvme_backplane`, la première comparaison DRC à 120 s relève
quatre constats de distance au perçage dans le lot 1 contre trois dans la
référence. La reprise du lot 1 écarte aussi le net 51. Les deux sorties
finales passent le DRC différentiel.

## Couverture et refus de la première tentative

| État | 5.3.0 | Lot 1 |
|---|---:|---:|
| Validé | 253 | 258 |
| Limite externe du banc atteinte | 36 | 29 |
| Refus DRC natif | 15 | 19 |
| Refus DRC externe | 3 | 3 |
| DRC instable ou contexte des bibliothèques modifié | 4 | 2 |
| Sans routage mesurable | 9 | 9 |
| Arrêt natif avant enregistrement du témoin | 2 | 2 |
| Erreur moteur | 1 | 1 |
| **Total** | **323** | **323** |

71 entrées n’ont pas deux résultats certifiés. Les 6 succès propres au lot 1
correspondent à quatre dépassements de délai et deux contrôles instables
de la référence. Le seul succès propre à la 5.3.0 est `allwinner_h3_ddr3`.
Deux nouvelles lectures du lot 1 y retrouvent les mêmes 125 groupes de
pastilles et 44 connexions manquantes avant et après remplissage, avec un
constat non réconcilié sur VCC-DRAM. Le contrôle à 120 s produit un cuivre
différent et ne valide pas rétroactivement celui de 20 s.

Les deux autres refus externes du lot 1 ont aussi été relus après remplissage.
Sur `wisweep_driver`, les 142 groupes de pastilles et les 101 connexions
manquantes restent stables. Deux relectures donnent respectivement un et
trois constats non réconciliés. Sur `newae__sonata_one`, le témoin présente
déjà un signalement de croisement entre MB8 et MB9. La piste de longueur
nulle de MB8 conserve son UUID, mais le segment signalé de MB9 passe de
1,8579 à 1,4131 mm. Les 646 groupes de pastilles sont conservés. Le DRC
différentiel n’a pas établi l’équivalence physique de ces deux constats.
Ces relectures ne suffisent pas à attribuer un défaut à StepSlider.

Les deux versions ont quitté le processus avec le code 0xC0000005 sur
`mikoto` et `RP2350_FPGA_eensy` avant la sauvegarde du témoin.
Sur `spartan6_6layer`, les deux moteurs signalent la même comparaison
invalide entre une valeur absente et un entier. Les causes de ces trois
échecs restent indéterminées. Aucune sortie non certifiée ne contribue
aux mesures. Les reprises de diagnostic ne remplacent pas la première
tentative.

## Méthode et reproduction

Référence Git `0ce1431`, Python de KiCad 10.0.8 sous Windows, même KRT
0.24.18 à `626719338` et extension Rust de SHA-256
`9afc53854c0e8d89c03cd1548e5790d69b5f7e9418d14f7ec71779ce83506839`.
Le lot 1 ajoute `step_slider.py` et modifie uniquement `algorithm.py` et
`optimization.py` dans le moteur. Les changements IPC présents dans le
répertoire de travail sont absents des deux instantanés.

Le corpus comprend les 323 fichiers directement sous
`kicad_track_gloss_stress/sources/set*/*.kicad_pcb`, variantes comprises.
Les 27 fichiers plus profonds sont exclus. On compte 319 empreintes PCB
distinctes et 320 ensembles PCB/projet/règles distincts. Deux doublons
complets dans les paires validées donnent un gain de longueur nul.

Rejouer le [banc natif](../../tools/benchmark_pareto.py) pour chaque racine
sur une copie neuve. Conserver les fichiers voisins de projet et de règles.

```powershell
& D:/kicad/bin/python.exe -B tools/benchmark_pareto.py $carte $sortie --root $racine
```

Portée globale, grille 0,1 mm, vias mobiles, une répétition G4, corridor et
centrage désactivés. Chaque processus charge sa copie, calcule la proposition,
vérifie G5, passe par la validation native et les finitions, puis enregistre
le cuivre. Le DRC externe compare à nouveau les fichiers enregistrés avec
remplissage des zones. La validation différentielle admet les défauts
préexistants réconciliés. Elle ne signifie pas que la carte est exempte de défauts.

Le banc de campagne ajoute au relevé du lot 1 le compteur
`outcome.stats["step_slides_proposed"]` et les mesures de budget. Il lance
des processus distincts en parallèle avec une limite externe de 420 s par
processus, attente de démarrage comprise. Les deux séries ne sont pas
synchronisées. Les mesures de la première implémentation ont été écartées
après optimisation de l’ordre des contrôles. Sur une chaîne de 23 segments,
le profilage d’un appel passe de 2,565 à 0,572 s pour les mêmes 916 propositions
testées. Cette mesure locale unique ne s’extrapole pas à l’ensemble du corpus.

La suite Python passe intégralement, soit 1 020 tests dont 27 dans
[test_step_slider.py](../../tests/test_step_slider.py). Aucune installation
dans KiCad et aucune modification du sous-module KRT.
