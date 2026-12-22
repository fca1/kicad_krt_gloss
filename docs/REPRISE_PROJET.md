# Reprise du projet — KiCad KRT Gloss V5.9.3

## 22 décembre 2026 — V5.9.3

La [V5.9.3](V5.9.md) inclut app_nap.py. Garder les imports privés lors de la préparation Windows. Voir le [bilan de validation](HISTORY/2026-12-22-v593.md).

## 22 décembre 2026 — Contrôle graphique sous Linux

La V5.9.2 publiée omet app_nap.py. Le clic sans sélection échoue sous Linux. La copie de test Windows reproduit la même erreur d’import. Voir le [diagnostic et le témoin](HISTORY/2026-12-22-linux-gui592.md).

## 22 décembre 2026 — Installation locale de la V5.9.2

Sous Windows, le dossier historique `kicad_krt_gloss_v33` contient la V5.9.2. Conserver les imports privés et le nom de classe local. Voir le [contrôle dans PCB Editor](HISTORY/2026-12-22-deploy592.md).

## 22 décembre 2026 — V5.9.2 sur test_rules2

La [V5.9.2](V5.9.md) intègre la candidate E de la [campagne sur dix cartes](reports/PERFORMANCE_591_2026_12_22.md). Le gain mesuré avec les UUID natifs est de 7,85 %. Consulter les [contrôles de publication](HISTORY/2026-12-22-v592.md) et les réserves sur Pocat Comms et Ember HE.

## 22 décembre 2026 — Deuxième recherche de gain sur la V5.9.1

La [campagne sur la V5.9.1](reports/PERFORMANCE_591_2026_12_22.md) n’a pas atteint les 30 % supplémentaires demandés. Le moteur de référence reste celui de la V5.9.1 publiée. Les variantes C à F restent hors du produit.

## 22 décembre 2026 — V5.9.1 sur test_rules2

Lire le [guide V5.9.1](V5.9.md), le [rapport des 20 essais](reports/PERFORMANCE_590_2026_12_22.md) et l’[historique](HISTORY/2026-12-22-v591.md). Le moteur est celui de `99e17c9`. La limite sur Pocat Comms demeure. La publication Git et l’installation dans KiCad sont distinctes.

## 22 décembre 2026 — Mesure locale de la V5.9.0

La branche locale `codex/gloss-590-perf` part de `601b2dd` et utilise KRT 0.24.19. Lire le [rapport de performance](reports/PERFORMANCE_590_2026_12_22.md) avant toute reprise. Le point ouvert concerne trois écarts de clearance sur Pocat Comms en intra. La version installée reste inchangée.

## 17 décembre 2026 — Branche test_rules2

Lire le [guide V5.9.0](V5.9.md), l’[état](STATUS.md) et
l’[historique de publication](HISTORY/2026-12-17-v590.md).
La version reprend les calculs de `0537f91`. Le numéro de la base
`84c00a2` est V5.8.0. Pour les contrôles de livraison, suivre la section
« Livraison locale KiCad 10 » ci-dessous. Sur Pocat Comms, consigner les
décisions DRC en plus des signatures des propositions.

Pour le [banc des trois optimisations](reports/TEMPS_TEST_RULES2_2026_12_17.md),
la référence est `22fd09f`. Comparer les empreintes des cartes sauvegardées
et distinguer les essais indépendants des comparaisons sur un état commun.

Pour Windows, suivre la [compilation MSVC et le contrôle de liaison](reports/NATIVE_WINDOWS_2026_12_17.md).
Le binaire GNU précédent pouvait arrêter KiCad dès la première sélection.
Vérifier l’empreinte du binaire installé.

La [passe finale](reports/FUSIONS_TEST_RULES2_2026_12_17.md) travaille après
les raccords CMS et le dernier centrage. Elle réunit les droites colinéaires,
puis cherche les escaliers convertibles en arcs tangents. Les arcs existants
restent distincts et fixes. Conserver cet ordre dans `convergence.complete`.

Lire le [bilan CMS](reports/TEST_RULES2_2026_12_17.md). Le plafond de demi-largeur
et le veto sur les coudes de la [V5.8.0](V5.8.md) ne s’appliquent plus à la
finition CMS après convergence. La simplification initiale conserve ses critères.
Les durées du premier banc CMS ont été mesurées en géométrie Python.
Le comparatif natif du 17 décembre précède la reconstruction MSVC.

## 16 décembre 2026 — Gloss 5.8.0, centrage entre pastilles

Sur `codex/gloss-optimisations-5`, suivre [la règle du 16 décembre](V5.8.md)
et [les essais ciblés](HISTORY/2026-12-16-gloss.md). Les mesures du 15 décembre
précèdent la restriction du centrage. Après redémarrage, vérifier Undo et Redo
dans l’éditeur sur une copie de carte, depuis le dialogue et la barre d’outils.

## 15 décembre 2026 — KRGloss 5.8.0 candidate

Lire le [guide 5.8](V5.8.md) et le [bilan qualité sur dix cartes](reports/V580_QUALITE_2026_12_15.md).
Ne pas reprendre l’interdiction d’allongement du premier essai 9cfc4c1.
Comparer aussi les coudes, les décrochements, les sorties et les marges libres.
La 5.7.1 reste installée. Vérifier les deux modes de géométrie, les nets avec
zones et les deux seuils 0 et 10 %. Distinguer une nouvelle connexion manquante
d'un changement de témoin et garder les refus DRC inexpliqués.

## 15 décembre 2026 — historique du développement 5.7.0

Lire le [guide 5.7](V5.7.md). Le banc sur copie passe par l'action native
sans fenêtre de progression. Le budget inclut la validation, à l'exception
du dernier centrage et de ses contrôles. Vérifier le gain résiduel à la relance
et les cas où aucun cycle ne termine le DRC dans le temps imparti.

## 15 décembre 2026 — KRGloss 5.6.0

Voir le [guide 5.6](V5.6.md), les [mesures 6A](reports/LOT6A_2026_12_15.md) et le [portage 6B](reports/LOT6B_2026_12_15.md). Tester le chargement effectif des binaires avec GLOSS_CORE_6B=1 et le repli avec 0. Les réglages du dialogue restent inchangés.

## 15 décembre 2026 — lots 5A à 5H retenus pour la V5.5.0

Voir [le guide](V5.5.md). Pour les contrôles courants sur copies, retenir
`set11/meshbot_v1` (quatre retraits 3B), `set22/crazyflie_fpga_deck`
(reprise DRC, angles des pads et microsegments) et `set17/rfswitch01`
(arcs et vias). Adapter la sélection au changement traité. Réserver les
grandes campagnes à une demande explicite. Le dialogue et KRT restent inchangés.

## 15 décembre 2026 — comparaison de 100 cartes

La campagne sur copies est figée avant la fin des trois contrôles de tildagon_top. Les mesures locales sont dans `.build/c100`. Le mode `--snapshot` du rapport distingue les résultats absents. Aucune modification du moteur.
[Rapport et données](reports/CORPUS100_2026_12_15.md).

## 15 décembre 2026 — suite expérimentale de la 5.4.0

Sur `codex/gloss-optimisations-5`, lire [le rapport des lots 5](reports/LOTS5_2026_12_15.md),
[l’architecture](ARCHITECTURE.md) et les [règles](../dgloss/doc_fr/gloss_rules.md).
Le comparateur `tools/compare_gloss.py` relit les sorties du banc. Le module
`dgloss/via_holes.py` utilise KRT sans le modifier. Les tests de non-régression
supplémentaires sont dans `tests/test_gloss_optimisations.py`. Pas de changement
de version, de paquet, d’installation ou de publication.

## 15 décembre 2026 — intégration sélective

Branche `codex/V5.4.0-test`, issue de `70ff4ec` et de la branche vias
`5db23c6`. Conserver StepSlider, ViaNudger, 2B et le seul retrait 3B.
La suppression des paires est abandonnée. Lire le [guide](V5.4.md),
les [règles](../dgloss/doc_fr/gloss_rules.md) et l’[architecture](ARCHITECTURE.md).
Les essais du témoin `tests/fixtures/lot3_pair_pth.kicad_pcb` doivent
conserver la paire et supprimer seulement le via du net PTH. Vérifier la
présence de `retry_gain.py` dans le paquet. La V5.3.0 reste la référence
installée. Aucune publication. Voir la [qualification de la 5.4.0](reports/V540_2026_12_15.md).
Le code testé et préparé est `fdefd74`. Le lot 4C borne uniquement les
reprises marginales. Les objectifs de vitesse initiaux ne sont pas atteints.

## 15 décembre 2026 — ViaNudger, lot 2B

Base `b616fea`. Lire les [résultats ciblés](reports/VIA_2B_2026_12_15.md)
et les [tests](../tests/test_via_nudger.py). Le lot de suppression de vias
est développé indépendamment sur `codex/lot3-vias`. Aucun déploiement.

## Travail après la 5.3.0 — ViaNudger, lot 2

Lire [l’architecture](ARCHITECTURE.md), les [tests](../tests/test_via_nudger.py)
et le [contrôle sur copies](reports/VIA_NUDGER_2026_12_14.md). La référence
de comparaison est le lot 1 à `9c99263`. Distinguer les propositions
intermédiaires du cuivre enregistré et certifié.

## Travail après la 5.3.0 — StepSlider, lot 1

Voir le [fonctionnement du glissement](ARCHITECTURE.md) et les [tests ciblés](../tests/test_step_slider.py).
Le code source ajoute une recherche interne à G3. La référence installée
reste indépendante de ce travail. Reproduire les mesures sur copies avec
`tools/benchmark_pareto.py`, en comparant au commit `0ce1431`.

## Référence active du 14 décembre 2026

Branche `codex/V3.4.4`, nom historique. Partir de la révision Git réelle, du numéro dans `version.py` et du profil chargé. Les entrées chronologiques antérieures décrivent les versions de leur date.

1. Lire [AGENTS.md](../AGENTS.md), les [règles générales](../dgloss/doc_fr/gloss_rules.md), le [mode d’emploi](V5.3.md) et les [décisions](DECISIONS.md).
2. Pour une régression, relever le projet, les règles, les options du profil, les branches réellement sélectionnées et la proposition G5. Isoler la recherche, la certification native et l’application. Reproduire sur copie. Le budget peut changer la géométrie proposée entre deux essais.
3. Vérifier `dgloss/recovery.py`, `finish_subset.py`, `kicad_krt_gloss/final_drc.py` et `drc_groups.py` pour la reprise des refus. Pour le sablier, suivre `settings_dialog.py` et `action_plugin.py`. La fenêtre de progression n’est plus appelée.
4. Exécuter `python -B -m pytest -p no:cacheprovider -q` avec le binaire Rust correspondant à KRT 0.24.18. Comparer les variantes sur un même cuivre de départ puis relire les sorties dans KiCad, remplir les zones et comparer les groupes de pads par UUID. Voir la [recette 5.3](reports/V530_2026_12_14.md).

## Livraison locale KiCad 10

- Utiliser un commit ciblé et la révision KRT qu’il référence. Préparer avec `package_pcm.py` en mode `--stage-only` sans ZIP. Contrôler la présence de `drc_groups.py`, des ressources, du runtime privé et du binaire Windows compatible. La préparation locale peut réutiliser le binaire précédemment vérifié de la même révision.
- Le profil Windows utilise `%APPDATA%/kicad/10.0/scripting/plugins/kicad_krt_gloss_v33`. Le paquet local qualifie les imports dgloss avec ce nom, isole le chargeur et le préfixe KRT, et enregistre `KiCadKrtGlossV33Plugin`. Un simple changement du nom du dossier ne réalise pas ces adaptations.
- Sauvegarder la version remplacée hors des chemins de découverte. Comparer les empreintes des fichiers installés au paquet issu du commit, hors caches Python. Ne pas modifier le profil de préférences ni fermer un éditeur contenant des travaux non enregistrés.
- Redémarrer l’éditeur après sauvegarde. Vérifier le titre, le lancement mononet, le sablier multinet, Undo et Redo, le DRC et le retour du curseur. Pour revenir en arrière, fermer l’éditeur après sauvegarde, mettre le paquet courant de côté et rétablir la sauvegarde complète au même chemin. Redémarrer et vérifier la version.

## Historique des reprises précédentes

## 14 décembre 2026 — correction du plantage multinet V3.4.4

Branche `codex/V3.4.4`, code `25fc6f6`, installé sur KiCad 10 après accord.
La V3.4.4 remplace la V3.4.3 et conserve la 0.1.6. Voir les [contrôles
après déploiement](STATUS.md) et le [rapport V3.4.4](reports/V344_2026_12_14.md).

- Garder HiGHS dans le processus auxiliaire. L'éditeur peut désigner
  son propre exécutable comme interpréteur Python.
- Contrôler la présence des deux modules MILP dans le paquet. Exécuter
  le banc du dialogue sur une copie de la carte enregistrée et de son
  projet. Conserver les essais avec interruption forcée et observation.
- Comparer les signatures après application. Le banc direct ne reproduit
  pas le cycle de vie du thread de la boîte de progression.

## 14 décembre 2026 — V3.4.3 installée sur KiCad 10

Branche `codex/V3.4.3`, code `8cc419b`. Lire les
[mesures et commandes de reproduction](reports/V343_2026_12_14.md).
KRT reste à 0.24.18. La V3.4.3 remplace la V3.4.2 dans le dossier privé
`kicad_krt_gloss_v33`. La 0.1.6 reste en place. Voir les [contrôles après
installation](STATUS.md) et la [sauvegarde](HISTORY/2026-12-14-gloss.md).

- Partir de la topologie de branche et des contacts physiques réels. Préserver
  les doublons, les profils de largeur, les ancrages et les limites de sélection.
- La passe conjointe intervient après G4 et la finition des pistes, avant G5.
  Distinguer une répétition G4, un lot résolu par SciPy et un nouveau clic.
  La fermeture des dépendances partage le délai de recherche du moteur.
- Contrôler les fenêtres manuelles isolées, les sélections successives, la carte
  complète et le deuxième clic. Comparer les signatures de cuivre et les retraits
  G5/DRC en plus des gains. Consulter `joint.incomplete` avant toute conclusion
  sur la stabilité. Audio est sensible au budget, même à géométrie initiale fixe.
- Les limites de temps décrites dans les entrées historiques se vérifient dans
  `dgloss/pipeline.py` et `dgloss/passes.py`. Le moteur courant partage la même
  échéance pour les recherches G3, G4 et conjointe. G5 et le DRC suivent.

## 13 décembre 2026 — V3.4.2

Branche `codex/V3.4.2`, code `9e119ff`, issue de `ed731cf`.
Voir les [validations](PROJECT_CONTEXT.md), les
[mesures](reports/V342_2026_12_13.md) et les [limites](STATUS.md).
Le 14 décembre 2026, la V3.4.2 a remplacé la V3.4.1 dans KiCad 10.
La 0.1.6 a été conservée. L’utilisation conjointe
requiert les noms privés documentés dans le rapport.

- Exécuter `python -B -m pytest -q tests/test_gloss_v342.py tests/test_kicad_boundary.py tests/test_package_staging.py`.
- Pour un incident DRC, activer `GLOSS_BENCH_TRACE=1` dans le processus du
  banc uniquement. Conserver les rapports avant et après du premier refus.
- Contrôler les matrices des zones sur copies avant tout changement de KRT.
  Distinguer les contrôles G5 des appels de connectivité locale. La variante
  D a ralenti ces derniers en les privant de leur cache.
- Garder le repli sur la carte déjà contrôlée et la comparaison externe
  sur le fichier appliqué. Un gain de temps ne justifie aucune variation
  de routage ou de règle.

## 13 décembre 2026 — V3.4.1

Branche `codex/V3.4.1` issue de `517cf0b`. La finition native reconstruit
des arcs tangents après le Gloss et les entrées de pads. Le graphe interne
utilise les cordes KRT, le cuivre écrit utilise des objets PCB_ARC. Reprendre
par [l’architecture](PROJECT_CONTEXT.md) et [l’état des essais](STATUS.md).
L’option de corridor désactive la création d’arcs.
La V3.4.1 est installée dans KiCad 10 à la place de la V3.3.2. Conserver
le dossier privé `kicad_krt_gloss_v33` pour la coexistence avec la 0.1.6.

## 13 décembre 2026 — V3.4.0

Branche `codex/V3.4.0` issue de la V3.3.2 à `e2976b9`. La géométrie
de référence est celle de cette branche avec KRT 0.24.18. Comparer les
signatures de routage, les exclusions et les DRC externes avant les temps.
Les répertoires de résultats sont privés et restent hors de Git.
Voir le [contexte](PROJECT_CONTEXT.md) et les [décisions](DECISIONS.md).

## 13 décembre 2026 — V3.3.2 dans KiCad 10

Branche `codex/V3.3.2` issue de `359ed64`. Sur un net, le traitement
reste silencieux même si aucune proposition n’est retenue. Le journal,
le nettoyage du dessin et les alertes d’erreur restent actifs. La V3.3.2
évite le chaînage des pointillés de comparaison, la préparation redondante
de zones et le recalcul de la connectivité initiale entre essais du DRC.
Les validations des candidats restent indépendantes.

Lire [l’état](STATUS.md), [le parcours du code](PROJECT_CONTEXT.md),
[les décisions](DECISIONS.md) et [les mesures](reports/V332_2026_12_13.md).
Les sections suivantes décrivent les versions historiques.

## 12 décembre 2026 — V3.3.1 dans KiCad 10

Branche locale `codex/V3.3.1` issue de `codex/V3.3` (`1dc7230`). L’installation locale de la V3.3.1 reprend le dossier et les imports privés de la V3.3, sauvegardée hors des répertoires de plugins. La 0.1.6 reste séparée. Ne pas remplacer ces deux installations par deux copies portant les mêmes noms de modules Python.

Fenêtre ouverte, un clic sur la barre d’outils avec une nouvelle sélection remplace la sélection mémorisée. Un net déclenche le calcul, plusieurs nets mettent la liste à jour et sans sélection la fenêtre revient au premier plan. Le bouton interne continue de traiter la liste cochée. Toutes les pistes de tous les nets éligibles sans restriction de branche passent par la validation globale. Une branche partielle ou périmée ne donne jamais implicitement accès au net entier.

Sur la V3.3, le clic avec fenêtre ouverte ne faisait que la relever. Les 44 nets cochés étaient ensuite convertis en 504 segments de départ, désactivant le traitement global. Trois essais successifs ont échoué sur la connectivité de GND avec une géométrie inchangée. Le journal de refus restait masqué et l’ancien dessin visible. L’instantané RAG de `main` (`d00651a`, `kicad_krt_gloss/action_plugin.py` lignes 40–115 et `branch_selection_prototype.py` lignes 217–287) documente la logique historique. Le diagnostic a été reproduit avec le code de la V3.3 installée.

La V3.3.1 distingue la proposition G5 du cuivre appliqué. Elle vérifie les segments droits et les vias relus après application, y compris les doublons, et efface le dessin Gloss précédent en cas de refus ou d’absence de changement. Une modification ultérieure reste possible après un premier passage réussi.

Essai sous Python KiCad 10.0.8 sur une copie de la carte enregistrée, avec fenêtres masquées et appels aux gestionnaires de clic. Deux pistes successives puis cinq traitements globaux ont donné 2 702,2105 → 2 699,0856 → 2 696,4228 → 2 688,9413 → 2 687,7321 → 2 681,9709 mm. Les deux derniers essais n’ont conservé aucun changement supplémentaire et les 15 dessins initiaux sont restés seuls. Le DRC différentiel indépendant a accepté la copie finale. Ce test ne couvre pas la gestion de l’annulation par la fenêtre principale de KiCad.

527 tests ciblés réussis, dont 11 nouveaux. Sur copies isolées, mêmes sept échecs de suite complète avant et après correction, avec 754 puis 765 succès et un échec attendu. Ils concernent la partition Rust, les frontières des adaptateurs, les exports KRT et quatre assertions de présentation ou d’interface.

## 12 décembre 2026 — V3.3

Branche locale `codex/V3.3` issue de `codex/V3.2` au commit `4c4c669`. La recherche garde les chemins non dominés en longueur et en nombre de coudes. Hors corridor en carte entière, la sélection peut consacrer jusqu’à 2 % du gain de longueur de la chaîne à sa simplification. Les raccords de pads tiennent compte de la piste conservée. Le repli après échec des deux moitiés recherche un sous-ensemble revalidé par KRT et KiCad.

Seize nouvelles cartes, trois essais par version. La V3.3 valide 41 essais sur 48 contre 32 et retire 4,5 % de coudes supplémentaires sur les dix cartes toujours acceptées. Le temps sous charge augmente. Vérifier la copie sauvegardée, notamment sur Ember HE où les contrôles interne et externe ont divergé. Voir le [bilan V3.3 et les limites](reports/V33_2026_12_12.md) et le [programme de reproduction](../tools/benchmark_pareto.py). KRT et le plugin installé restent inchangés.

## 12 décembre 2026 — V3.2

La branche locale `codex/V3.2` part de `codex/V3.1` conservée à `65a0304`. À longueur identique, la recherche privilégie les raccords comportant moins de changements de direction. En carte entière hors corridor, elle partage le temps entre les nets, ordonne les recherches selon le nombre de zones et admet les simplifications qui économisent moins d’un pas de grille. KRT et les validations restent inchangés.

Sur douze nouvelles cartes, neuf sorties acceptées dans les deux versions. Le gain de 108 coudes provient presque entièrement d’Agri. Hors mise au point, 606 coudes retirés contre 608. Garder V3.1 comme référence et distinguer les trois rejets communs des gains mesurés. Voir le [bilan V3.2 et les limites](reports/V32_2026_12_12.md).

## 12 décembre 2026 — V3.1

Branche locale `codex/V3.1` issue de V3 (`a45ad45`), même KRT `626719338`. La recherche teste directement les chemins octilinéaires minimaux, reprend les nets modifiés par G4 et cible la finition sur les sorties SMD mesurables encore obliques. G5 peut isoler une modification qui affecte une zone avant de revalider le sous-ensemble. Conserver les deux comparaisons DRC de finition.

Sur huit cartes, huit résultats acceptés contre trois avec la 0.1.6. Sur les trois réussites communes, le temps cumulé baisse de 17 % mais la réduction de longueur et de coudes reste inférieure. Voir le [protocole, les résultats et les limites](reports/V31_2026_12_12.md). Le plugin installé reste inchangé.

## 12 décembre 2026 — V3 et KRT 0.24.18

Sur `codex/V3`, le moteur 0.1.6 enrichi et la finition native utilisent KRT `626719338` et le binaire Rust 0.24.18. Une entrée SMD décentrée est mesurable si un seul segment sort du cuivre du pad sur cette couche. Les comparaisons historiques limitées au centre ont donc un périmètre différent. Voir la [recette V3 et ses limites](reports/V3_KRT_02418.md).

## 12 décembre 2026 — Action native V1 enrichie + finition SMD

Dans KiCad 10.0.8, lancer **KiCad KRT Gloss - V1 + SMD**. La sélection existante détermine les branches ou les nets traités. La finition repart du cuivre retenu après le DRC de la V1 enrichie, aux coordonnées natives de KiCad. Elle doit améliorer au moins une entrée SMD et conserver la longueur, les coudes et les entrées déjà obtenus. Le plugin applique le résultat une seule fois à la carte ouverte. En cas de rejet de la finition, il applique la V1 validée. Voir le [bilan sur les huit cartes et le chronométrage](reports/PLUGIN_SMD_2026_12_12.md).

# Reprendre Track Gloss V2

La branche `v2` cible le plugin natif KiCad 10.0.x. Le nouveau moteur utilise les entrées publiques dans `dgloss/finish_engine.py`. Le paquet préparé a été testé avec KiCad 10.0.8. Voir la [recette V2, ses mesures et ses limites](reports/V2_KICAD10.md). Les sections suivantes retracent le développement antérieur.

La [campagne DRC sur huit cartes](reports/V2_DRC_EIGHT.md) porte la certification native de 5/8 à 8/8 sur le corpus complémentaire. Elle documente la comparaison des témoins, le retrait causal de cuivre et les temps mesurés.

La [campagne thermique sur seize cartes](reports/V2_THERMAL_SIXTEEN.md) décrit le contrôle des contacts de zone pendant la recherche. Reaction Wheel passe de sept comparaisons DRC à une. Les quinze sorties publiées passent une seconde vérification native.

# Reprendre Smooth Gloss KRT — branche gloss_only

## 26 novembre 2026 — KRT 0.24.2

La version de développement 0.1.6 utilise le tag KRT 0.24.2. Le parcours IPC, le remplissage des zones, le DRC et le cache après édition ont été vérifiés sur des copies dans KiCad 10.99-6738. Voir les [résultats et les temps IPC et moteur](reports/KRT_0242_KICAD_6738.md).

## Contrôle rapide du bord rectangulaire — KiCad 6738

Le plugin installé inclut les correctifs de topologie de c1043f5 et le contrôle rapide des segments sur un contour KRT rectangulaire unique, aligné aux axes et sans découpe. Le rectangle intérieur est convexe. Lorsque les deux extrémités y tiennent avec une marge supplémentaire de 1 nm au-delà du seuil du prédicat, tout le segment satisfait la distance requise. Les cas proches du seuil, les autres contours et le contrôle final des vias utilisent les prédicats KRT existants.

Six tours par net et par version, ordre alterné, mêmes branches et même KRT 0.24.1, temps moteur hors IPC. Médianes sur /A : 131,55 → 121,85 ms (−7,4 %). Sur /B : 260,15 → 210,90 ms (−18,9 %). Les exports IPC avant/après optimisation ont des géométries identiques au nanomètre et des rapports DRC équivalents, avec leurs défauts existants. G5, cuivre hors portée et restauration par Undo vérifiés. 134 tests ciblés passent. Installation locale retestée sur les deux nets, sauvegarde dans .build/rect6738/backup. [Mesures individuelles et comparaisons DRC](reports/data/rect6738.json).

## Correction de portée et profilage sur 6738

La sélection utilise les coordonnées au nanomètre et les parcours de chaînes distinguent les couches. Voir les [tests de connectivité, DRC et mesures des bords](reports/TOPOLOGIE_PROFIL_6738.md).

## 19 novembre 2026 — KRT 0.24.1 et KiCad 10.99-6738

Plugin installé, parcours IPC depuis la barre d’outils et DRC validés. Lire le [rapport de migration et la revue algorithmique](reports/KRT_0241_KICAD_6738.md) pour les résultats, la régression temporelle mesurée et les pistes proposées.

## 21 octobre 2026 — barre d'outils, zones et DRC validés

La recette complémentaire du plugin installé `8572919` passe sur KiCad
`10.99.0-5583-g6a6fb7561d`. Le clic réel dans la barre d'outils lance le
dialogue via le Python de KiCad. Sur une copie synthétique, Gloss réduit
trois pistes à une (34,1421 → 30 mm), G5 valide, puis remplit les deux zones
initialement vides. Le DRC du cuivre réellement appliqué, sans remplissage
supplémentaire, signale zéro violation et zéro connexion manquante, comme
avant Gloss ; un remplissage CLI indépendant confirme le résultat.

Limite confirmée : le remplissage des zones crée une transaction native
distincte sur cette nightly. Il faut **deux Undo** : le premier annule le
remplissage, le second restaure exactement le cuivre. Les recettes antérieures
avec un seul Undo utilisaient une carte sans zone à remplir.

La fermeture révèle aussi un défaut préexistant : Close masque le dialogue
non modal sans le détruire, laissant sa boucle wx et ses processus Python
actifs. Les processus de test ont été arrêtés après vérification de leur
filiation ; ce défaut de cycle de vie est documenté, non corrigé ici.

La fixture reproductible, les rapports DRC et un comparateur avec 18 tests
ciblés sont conservés. Aucun code de production ni fichier KRT modifié ;
la carte source est intacte. Lire la [recette et ses limites de couverture](reports/IPC_TOOLBAR_ZONES_DRC_2026_10_21.md)
avant de réutiliser les outils d'acceptation.

## 21 octobre 2026 — compatibilité 5583 corrigée et installation validée

La cible actuelle est `10.99.0-5583-g6a6fb7561d`. Le pont privé adresse
explicitement le projet pour lire les classes et normalise son séparateur
terminal, sans modifier le document ni kicad-python 0.8.0. Le refus de lecture
observé pendant les optimisations est résolu ; aucun contrôle de règle retiré.

La recette a aussi révélé que `clone()` du SDK efface l'UUID des vias : un
accusé favorable ne prouvait pas leur déplacement réel. Les copies de mise
à jour conservent maintenant l'identité et les accusés vérifient les UUID.
La géométrie réellement appliquée est comparée au résultat KRT, puis Undo
restaure intégralement cuivre et dessins. Les anciennes affirmations de
déplacement réel de via du 19 octobre étaient insuffisamment vérifiées.

151 tests ciblés passent. Le dialogue réel, mémoire EB, Gloss, pistes/via,
rejet de résultat périmé, corridor sans changement et dessins IPC passent
sur la copie jetable. Installation mise à jour (304 fichiers vérifiés) et
retestée avec son Python KiCad 3.13. KRT 0.23.1 reste intact ; les quatre
optimisations sont incluses. Aucun ZIP. Lire le
[diagnostic, preuves et limites](reports/IPC_5583_2026_10_21.md).
Le clic de barre d'outils, les zones et le DRC ont été validés ensuite dans
la recette complémentaire ci-dessus ; G5 ne remplace pas un DRC KiCad complet.

## 21 octobre 2026 — quatre optimisations de performance

Le cycle initial IPC partage un seul instantané, purgé avant la boucle du
dialogue ; les actions ultérieures importent à nouveau. La normalisation des
poses assemble des fragments. Les pads polygonaux et perçages fixes reçoivent
une présélection conservatrice avant les distances KRT inchangées.
KRT reste intact en 0.23.1 ; aucun cache supplémentaire de cuivre mobile ni
optimisation de topologie n'est ajouté.

36 exécutions PACK0, dix configurations avec/sans corridor : géométrie exacte
et statistiques hors temps identiques, G5 valide partout. Azukar gagne 14,3 %
sans corridor en médiane de trois essais ; le cumul PACK0 gagne 6,1 % sans
corridor et 3,7 % avec corridor. 404 tests ciblés passent, avec un xfail connu
et un test de présentation préexistant exclu. Lire le
[rapport et ses limites](reports/GLOSS_IPC_PERFORMANCE_2026_10_21.md).

État historique à la fin de cette étape : la nightly `10.99.0-5583-g6a6fb7561d`
refusait la lecture des classes par kicad-python 0.8 avec
`the requested project  is not open`, avant comme après les optimisations.
La conversion conservait les 31 pads mais l'import complet, l'application
et le déploiement restaient bloqués. La compatibilité et le déploiement sont
désormais traités dans l'étape ci-dessus ; conserver ce constat comme origine
du diagnostic. Aucun contrôle de règles n'a été supprimé pour contourner le refus.

## 19 octobre 2026 — IPC, développement 0.1.5

La cible courante est l'action externe IPC pour KiCad 10.99/11, validée sur
10.99.0-2520-g89476220a8. L'utilisateur a autorisé la migration sans surlignage
des branches. Les sélections et la mémoire de branches restent disponibles.
Lire [architecture et limites IPC](IPC.md) et le
[rapport de validation](reports/IPC_KRT_2026_10_19.md) avant de poursuivre.

KRT reste intact, mis à jour vers la dernière release vérifiée **0.23.1**,
commit `295f9ee197517e8323726853361eb137cc08ba9e`, avec les binaires officiels.
Les accès à la carte ouverte passent par `ipc_bridge.py`; `kicad_bridge.py`
reste la référence historique SWIG. Le chargeur privé interdit les imports
pcbnew dans le processus IPC. Ne pas rétablir de repli SWIG silencieux.

Les règles minimales et classes sont lues en direct. Le fichier `.kicad_dru`
reste nécessaire pour les filtres de couches que l'IPC ne représente pas ;
ses propriétés représentées sont comparées aux règles actives. Enregistrer
les règles avant Gloss. Les transformations d'empreinte non unitaires sont
refusées. G5 demeure obligatoire ; ce n'est pas un DRC KiCad complet.

93 tests ciblés passent. Sur une copie jetable, branches /A et via /B sont
appliqués puis annulés en une opération : UUID et propriétés restaurés,
cuivre hors net inchangé, fichier source inchangé. Le dialogue externe s'ouvre
sans charger pcbnew. Aucun ZIP ni publication n'a été demandé ou créé.
Installation locale dans `Documents/KiCad/10.99/plugins/com.github.fca1.kicadkrtgloss` ;
redémarrer l'éditeur avec le serveur API activé. KiCad a créé son environnement
Python 3.13 ; les dépendances y sont installées et l'entrée installée a aussi
été testée avec cet interpréteur. Le clic dans la barre d'outils n'est pas
couvert par cette recette de lancement direct.
Les sections suivantes décrivent les versions historiques.

## 14 octobre 2026 — Faux refus EB sur sélection totale

Le parcours des branches arrête désormais une jonction si l'un des deux
segments touche un pad sur sa couche, avec sa demi-largeur. Auparavant,
seul le segment d'arrivée était testé : une transition de largeur près d'un
pad (ou un pad sur l'autre couche d'un via) rendait la branche dépendante
du sens de parcours. Une carte inchangée pouvait être refusée avec
`branch topology changed`, empêchant aussi la promotion en net entier.

Les protections contre les références périmées et les mappings incomplets
restent actives. 32 tests ciblés passent ; la sélection totale, la relecture
et la sélection partielle passent aussi en Python KiCad natif, dans le dépôt
et dans le plugin installé. La revue et les limites de la suite complète
sont consignées dans le [rapport](reports/EB_PAD_SCOPE_2026_10_14.md).
Le fichier corrigé est installé localement ; rouvrir l'éditeur PCB pour le
charger. Aucune recette sur la carte utilisateur ni DRC complet n'est impliqué.

## État du 12 octobre 2026

La comparaison `cube_pcb1_complete1.brd` / Fusion a conduit à trois corrections
ciblées : transitions de largeur libres sur trois segments (`width_transitions`),
reconnaissance d'un départ simple dont plusieurs extrémités touchent le même pad
et recherche de préfixes depuis ce pad, puis affinement du dernier intervalle
de glissement. Les glissements affinés vérifient aussi les coordonnées arrondies
au nanomètre afin de conserver la clearance après écriture KiCad.
Voir [diagnostic et validation](reports/GLOSS_FUSION_2026_10_12.md).

Sur `complete1` réimporté, à vias fixes et sans G4 : 8,4176 mm gagnés contre
2,6267 mm avant correction ; 655 segments contre 662. G5 valide, puis relecture
du fichier produit : 93 nouveaux segments contrôlés, aucune régression de
clearance ni de partition électrique. Le mode corridor gagne 4,0446 mm contre
0,8870 mm. 272 tests ciblés passent. Ces essais ne remplacent pas un DRC complet
et n'impliquent ni installation du plugin ni nouvelle campagne PACK0.

Les recherches sont maintenant filtrées par des bornes de gain conservatrices
(affinement de glissement et connecteurs de pad). Le graphe d'une chaîne prépare
ses directions une seule fois, réutilisées lors des rejets KRT successifs.
Sur `complete1`, géométrie strictement identique dans les trois modes testés ;
médianes mesurées : 5,46 → 3,88 s à vias fixes, 5,78 → 3,38 s à vias mobiles,
corridor pratiquement inchangé à 2,3 s. 321 tests ciblés passent.
Voir [mesures, preuves et limites](reports/GLOSS_PERFORMANCE_2026_10_12.md).

La grille KRT est désormais construite seulement à sa première utilisation,
depuis le cuivre courant ; les étapes purement exactes ne la préparent plus.
Le cache des distances aux pads conserve 32 768 entrées pour les passes G4.
Face à `44c6c16`, complete1 avec une passe G4 gagne 23,2 % sans corridor et
38,5 % avec corridor (trois essais). PACK0 conserve exactement ses résultats
dans les deux modes, G5 valide partout ; son temps cumulé baisse de 4,3 % et
16,9 % respectivement. Le seuil de 20 % n'est donc pas atteint sur tout le
corpus. 336 tests ciblés passent. Voir le
[bilan détaillé](reports/GLOSS_LAZY_OBSTACLES_2026_10_12.md).

Les petites zones reçoivent maintenant une présélection conservatrice du cuivre
avant leur construction par KRT. Les recherches de chaînes, de connecteurs de
pads et de réductions locales indexent leurs voisins du même net, avec maintien
de l'ordre et des prédicats existants. Face à `8121a1d`, azukar_fpga gagne
45,8 % sans corridor et 51,3 % avec corridor dans la série finale. Le cumul PACK0
baisse de 19,3 % et 25,8 % ; chart_plotter_hat avec corridor montre toutefois
une petite hausse de 1,5 % en médiane de trois essais. Ne pas promettre 20 %
sur chaque carte ni une absence universelle de régression temporelle.
Les 13 configurations conservent exactement leur géométrie et les statistiques
hors chronométrage, G5 valide ; 361 tests ciblés passent. Les sorties complete1
relues conservent clearance et connectivité. Voir les
[mesures et contrats des présélections](reports/GLOSS_SPATIAL_FILTERS_2026_10_12.md).

Une [nouvelle passe d'audit](reports/GLOSS_FOLLOWUP_AUDIT_2026_10_12.md) de
`4bd0eb8` reconfirme les 361 tests et les résultats des grandes cartes. Cinq
nouvelles paires sur chart_plotter_hat avec corridor ne reproduisent pas une
hausse temporelle stable : médianes 3,707 → 3,691 s. Un prototype externe de
présélection des pads polygonaux gagne 5,9 % en médiane sur azukar_fpga, avec
30 889 décisions de clearance comparées et identiques. Le prototype de
réutilisation des tableaux de cuivre ne montre pas de gain. Ces prototypes
ne sont pas intégrés ; les pads polygonaux puis les perçages fixes restent les
priorités proposées. Aucune nouvelle baisse globale de plus de 20 % n'est prouvée.

Cette branche conserve uniquement l’action Gloss. Les points d’entrée publics
sont `run_final_gloss` et `run_post_smooth_gloss`. Le moteur de placement dans
les passages, ses prototypes, réglages, commandes et visualisations ont été
retirés, ainsi que les tests et documents dédiés. Les anciennes implémentations
restent accessibles dans l’historique Git et sur la branche d’origine.

Le dialogue propose General, Gloss, Log et About, avec Gloss et Close en bas.
General conserve la liste des nets, Add/Replace/Clear, les filtres, le highlight
et la mémoire des branches élémentaires. Ces contrôles utilisent désormais
les noms `scope_*`. Le statut de sélection est affiché dans General.
Les captures de l’ancien dialogue ne décrivent plus cette branche.

KRT reste au commit `95776286`, version 0.23.0 ; aucune source KRT modifiée.
La version du package reste 0.1.4. Ne pas confondre le binaire local non suivi
`KRT/rust_router/grid_router.pyd` avec les binaires officiels téléchargés lors
de la préparation PCM. Voir [le bilan KRT](reports/KRT_UPDATE_2026_10_12.md).

La version 0.1.4 issue de `d1897cb` est maintenant déployée localement pour
les essais manuels dans
`C:/Users/frant/Documents/KiCad/10.0/3rdparty/plugins/com_github_fca1_kicadkrtgloss`.
Les 274 fichiers du paquet sont vérifiés et le chargement natif utilise le
binaire officiel Windows KRT 0.23.0. Le test natif de plusieurs branches passe,
G5 valide et carte source intacte. L'ancienne installation est sauvegardée dans
`C:/Users/frant/Documents/KiCad/plugin-backups/kicadkrtgloss-before-d1897cb-20261012-140731`.
Le registre PCM conserve son historique 0.1.3 : ce remplacement est manuel.
Les prototypes de la dernière passe restent exclus du moteur installé.
Voir [la trace de déploiement](reports/GLOSS_DEPLOYMENT_2026_10_12.md).

## Ordre de lecture

1. [AGENTS.md](../AGENTS.md) : autorisations et règles de collaboration.
2. [Spécification Gloss](../dgloss/doc_fr/gloss_rules.md), puis son
   [explication](../dgloss/doc_fr/gloss_explain.md).
3. [Architecture](ARCHITECTURE.md), [API KRT](KRT_API.md) et [PACK0](PACK0.md)
   selon la modification envisagée.

Les rapports datés conservés décrivent des expériences historiques, parfois
sur les deux anciennes actions. Ils ne définissent pas l’API de cette branche.
Leur présence ne prouve ni une intégration ni une validation actuelle.

## Contrats à préserver

KRT est l’autorité pour les obstacles, distances, clearances et validations
électriques. `dgloss/krt_api.py` isole ses imports ; `kicad_bridge.py` isole les
accès natifs KiCad. Les stratégies géométriques restent invariantes par rotation
et réflexion, sans privilège horizontal, vertical ou diagonal.

Le Gloss réduit et simplifie le cuivre existant. Les protections, exclusions,
largeurs, couches, connectivité et périmètre modifiable restent applicables.
La réduction locale progresse depuis un pad dans un seul sens. Elle peut créer
un coude si cela réduit la longueur ; l’autogloss réexamine les chaînes complètes.

`Stay in corridor` est désactivé par défaut. S’il est activé, tout mouvement
exige une déformation continue admissible, pas seulement une arrivée libre.
Les balayages utilisent la largeur physique des pistes et les capsules des vias.
Un refus de certificat ne prouve pas l’impossibilité de tous les contournements.

Un via mobile et ses segments incidents sont traités ensemble. L’arrêt sur un
pad exige l’absorption effective jusqu’au pad terminal sur la couche concernée,
avec la demi-largeur du segment. Aucun verrou permanent n’est écrit sur la carte.

Une transition de largeur sans pad, via ni ramification peut absorber le segment
voisin s'il partage l'une des deux largeurs. Les deux supports extérieurs et
leurs largeurs sont conservés ; la proposition exige une réduction utile,
une certification de mouvement continu aux deux largeurs et la garde électrique.
Cette famille conservatrice reste certifiée même avec le corridor désactivé.

G4 partage le délai de recherche. Le dialogue autorise 1 à 10 passes supplémentaires, une par défaut. La répétition s’arrête aussi sans transformation ou lorsque le gain devient marginal selon `passes.py`. G5, DRC et application peuvent prolonger la durée totale.

Le CLI traite exclusivement des nets entiers : ne pas exposer de réglage EB,
branches ou graines, ni le nombre de passes G4. `--stay-in-corridor` reste public.
Le README public reste en anglais, court et consacré au plugin.

## Sélection et application native

Add/Replace mémorise les branches par net ; seuls les nets cochés sont traités.
Sans mémoire, le net est entier. Une couverture exacte et vérifiée de tout le
net devient une portée entière. Des références périmées imposent une nouvelle
importation, sans élargissement silencieux. Chaque action repart de la carte
courante. Le clic prévisualise la portée ; la coche définit la portée d’action.

Le highlight utilise les UUID et `SetBrightened`/`ClearBrightened` derrière
`native_branch_selection.py`. Aucun timer ni clic simulé dans le dialogue.
General garde ses deux colonnes, la liste remplit son conteneur et EB reste
compacte (50 DIP). La fenêtre est détachée et fermée avec l’éditeur.

Les remplacements passent par `GlossContext.apply_replacement`. Les caches
suivent le cuivre précis ; les références électriques sont réutilisables seulement
pour les nets inchangés sans zone. Toute mutation invalide les références des
nets avec zones. Restaurer le cuivre exige aussi d’invalider les données dérivées.
G5 reste recalculé et obligatoire. Les fusions KRT exigent la preuve du support
cuivre et de la connectivité avant application.

## Limites connues

- Le croisement perpendiculaire d’un balayage de via est corrigé depuis la V5.2. Les tests incluent les deux sens et les croisements obliques. Aucun échec attendu dans la suite 5.3.0.
- G5 et le DRC natif sont distincts et nécessaires. La campagne de référence concerne Windows, KiCad 10.0.8, PACK0, Interface et bertin_pcb0. Elle ne qualifie ni Linux, ni macOS, ni IPC.

- KiCad 10 peut marquer la carte modifiée après une simple ouverture d’ActionPlugin,
  même sans changement effectif ; ne pas masquer cet état par Undo ou sauvegarde.
- Une extension Rust Windows chargée est verrouillée : réutiliser le binaire si
  son SHA-256 correspond, sans copie basée sur le seul horodatage.
- Les fichiers de cartes locaux évoluent : enregistrer leur empreinte pour les
  essais et ne jamais sauvegarder les PCB sources pendant une validation.

## Validation et livraison

Le parcours de livraison courant figure en tête du guide. La [procédure communautaire](COMMUNITY_RELEASE.md) et les [notes 0.1.4](RELEASE_NOTES_0.1.4.md) sont historiques. Vérifier les versions des outils de publication avant toute utilisation.

Après un « go », limiter les modifications au périmètre autorisé, lancer des tests
rapides et ciblés, actualiser ce guide puis faire un commit dédié. Préserver les
modifications et fichiers non suivis préexistants. Aucun ZIP sans demande explicite.

Bootstrap de tests :

```powershell
python -c "from kicad_krt_gloss.runtime import configure_krt_runtime; configure_krt_runtime(); import dgloss, pytest; raise SystemExit(pytest.main(['tests/test_architecture.py']))"
```

Le Python natif constaté est `D:/kicad/bin/python.exe`. Le contrôle
`tools/check_branch_memory_native.py CARTE --scope multiple` exerce le dialogue,
les imports, le highlight, la portée EB et le Gloss sur une carte détachée.
`python package_pcm.py --stage-only --output-dir CHEMIN_NEUF` prépare les fichiers
installables sans ZIP et télécharge les binaires officiels de la version KRT.
Le test de staging utilise des binaires factices et ne prouve pas leur exécution.

### Archive du nettoyage antérieur à la V5

Validation du nettoyage : 164 tests ciblés réussis (moteur, architecture,
frontière native, sélection/EB, corridor, overlay, documentation et staging).
Deux essais natifs détachés réussis sur `/A` : plusieurs EB et portée entière,
G5 valide, cuivre hors portée et fichier source préservés. Les quatre onglets
restants et les polices des champs de calcul sont contrôlés. Des avertissements
wxWidgets de parentage et de fermeture restent émis ; pas de qualification
visuelle dans l’éditeur ni de nouvelle campagne de performance. Aucun ZIP créé.


## 12 octobre 2026 — Isolation de Gloss et du plugin KRT

La copie embarquée est désormais importée sous `_gloss_embedded_krt`, sans
ajouter ses chemins au sys.path global ni remplacer les modules du plugin KRT
standard. Le packager inclut le Cargo.toml original, auparavant oublié.
46 tests ciblés et les deux ordres de lancement en Python natif passent,
avec Gloss sur une carte détachée, G5 valide et fichier source préservé.
KRT reste intact ; aucune publication ni ZIP. Un redémarrage complet de KiCad
est nécessaire après installation. Voir [diagnostic et recette](reports/KRT_GLOSS_IMPORTS_2026_10_12.md).

Correction 2e24417 installée localement et contrôlée dans les deux ordres ;
sauvegarde et empreintes dans le rapport ci-dessus. Redémarrage utilisateur attendu.

## 12 octobre 2026 — Publication 0.1.4

Après le « go » explicite pour créer le ZIP et publier, la
[préversion GitHub 0.1.4](https://github.com/fca1/kicad_krt_gloss/releases/tag/v0.1.4)
est publiée depuis `b5c7d3cdda5c08fc42c908ca7b251a002b7b5b68`, tag `v0.1.4`.
Elle inclut l'isolation KRT. Pièces jointes : `KiCadKrtGloss-0.1.4.zip`,
`metadata.json` externe PCM et `SHA256SUMS.txt`.

Archive publique téléchargée à nouveau et vérifiée : 10 414 835 octets,
SHA-256 `f1db3fa91aa3c0f98c182b10a3d3515866e39e526a484c489b2f4d615449c878`.
Le kit local retenu est `dist/publication-0.1.4-b5c7d3c-final` ; le premier
dossier sans suffixe `-final` est incomplet, arrêté faute de `jsonschema`.
La dépendance a été installée dans `.build/release-tools-venv`, sans modifier
le code. Les notes générées ont été remplacées par les notes revues, complétées
avec l'isolation KRT et des liens vers la révision source publiée.

Contrôles : six tests ciblés packaging/isolation réussis avec le bootstrap
documenté, schéma PCM v2, intégrité ZIP, liens README et quatre binaires.
Le paquet extrait passe aussi les deux ordres de coexistence en Python KiCad
natif. Ces derniers contrôles n'exercent pas de carte ; les recettes sur carte
restent celles du rapport de coexistence. Recette interactive et DRC complet
restent non consignés ; aucune validation Linux/macOS ni soumission au catalogue
PCM officiel n'est impliquée. Redémarrer complètement KiCad après mise à jour.
La recette complémentaire sur huit cartes et les contraintes géométriques de sortie de pad et de déplacement des vias sont consignées dans [le rapport V2](reports/V2_KICAD10.md). Cinq de ces huit cartes obtiennent une sortie validée par le DRC natif de KiCad 10.0.8.

La [recette du 11 décembre sur les branches sélectionnées et les entrées SMD](reports/V2_FINITION_2026_12_11.md) compare la 0.1.6, la V2 installée et le correctif. La V2 recherche des entrées axiales ou plus proches de l’axe, y compris sur une branche d’un segment. Elle contrôle la sortie visible après les segments cachés dans le pad. La passe de raccourcissement utilise les glissements, les préfixes de pads et les chaînes de vias étudiés précédemment. Pour une carte entière dont le certificat global échoue, elle peut retenir un sous-ensemble recertifié des nets. Les nets écartés sont consignés dans les statistiques G5 et DRC. Le tableau par branche reste la référence pour décider si le correctif peut remplacer la 0.1.6.

Sur la branche `codex/0.1.6-smd`, le point d’entrée public réutilise le moteur du tag `v0.1.6`. Les transformations protègent la partie visible des entrées SMD et la passe finale recherche une amélioration sans rallonger le tronçon ni ajouter de coude. La recherche G4 partage le budget initial. Une proposition de branche qui modifie la connectivité d’une zone peut être réessayée dans le temps restant avec contrôle de cette zone. Voir le [bilan sur JTAG_TDO3, les branches des huit cartes et le DRC natif](reports/V016_SMD_2026_12_11.md) pour les gains conservés et les régressions restantes.
