# Smooth Gloss KRT

## 22 décembre 2026 — V5.9.3

La V5.9.3 corrige la distribution de KRT 0.24.19 sans modifier son code ni le moteur de calcul de la candidate E. Voir le [bilan de validation](HISTORY/2026-12-22-v593.md).

## 22 décembre 2026 — Contrôle graphique sous Linux

Le démarrage du dialogue requiert app_nap.py via fanout_gui.py sur toutes les plateformes. L’enregistrement seul ne suffit pas pour valider cette dépendance. Voir le [diagnostic et le témoin](HISTORY/2026-12-22-linux-gui592.md).

## 22 décembre 2026 — Installation locale de la V5.9.2

Le [déploiement Windows](HISTORY/2026-12-22-deploy592.md) utilise le tag V5.9.2, commit `4fba615`, avec KRT 0.24.19. Les anciennes installations actives de Smooth Gloss ont été remplacées. Les autres extensions restent indépendantes.

## 22 décembre 2026 — V5.9.2 sur test_rules2

La [V5.9.2](V5.9.md) utilise le moteur E et KRT 0.24.19. Elle réutilise des calculs de géométrie et de zones et anticipe des contrôles DRC sur copies. Le DRC de KiCad conserve la décision finale. Le [rapport comparatif](reports/PERFORMANCE_591_2026_12_22.md) sépare les mesures avec UUID natifs des diagnostics à rapports communs.

## 22 décembre 2026 — Deuxième recherche de gain sur la V5.9.1

La [campagne sur la V5.9.1](reports/PERFORMANCE_591_2026_12_22.md) reprend les dix cartes et les deux centrages du banc V5.9.0. Les contrôles électriques et les écarts géométriques de Pocat Comms sont documentés séparément.

## 22 décembre 2026 — V5.9.1 sur test_rules2

La [V5.9.1](V5.9.md) reprend le moteur de `99e17c9` avec KRT 0.24.19. Les mesures de la candidate de la V5.9.0 s’appliquent à ce moteur. Voir le [bilan détaillé](reports/PERFORMANCE_590_2026_12_22.md).

## 22 décembre 2026 — Mesure locale de la V5.9.0

Sur la branche de mesure, Gloss limite le chargement des bibliothèques standard de KiCad 10.0 sous Windows, anticipe des contrôles DRC indépendants et réutilise des calculs locaux de géométrie. Le [rapport](reports/PERFORMANCE_590_2026_12_22.md) précise les conditions de retour au fonctionnement habituel et les limites des essais.

## V5.9.0 — 17 décembre 2026

La [V5.9.0](V5.9.md) est la version de `test_rules2` issue de V5.8.0.
Elle réunit les arrivées CMS, les fusions après centrage, la liaison MSVC
et les trois optimisations jusqu’à `0537f91`. Les critères de calcul
ne changent pas avec la numérotation. La longueur reste une mesure
objective importante pour simplifier le routage. Un raccord CMS plus
long peut être justifié par une arrivée effectivement mieux orientée.
Voir la [décision de version](DECISIONS.md) et les
[sources disponibles](HISTORY/2026-12-17-v590.md).

## 17 décembre 2026 — test_rules2

La finition CMS filtre les chaînes par leur sortie visible, prépare les
fusions pendant le DRC et tient compte des vérifications de G3.5. Le
[banc de temps](reports/TEMPS_TEST_RULES2_2026_12_17.md) compare ces trois
changements à `22fd09f`, avec le même accélérateur natif.

L’accélérateur Windows utilise désormais la cible MSVC et la bibliothèque
d’importation de Python. La sélection sur une piste a donné le même cuivre
sous Windows et Linux. [Vérifications](reports/NATIVE_WINDOWS_2026_12_17.md).

La branche reprend V5.8.0 et améliore les arrivées CMS. Le [premier bilan](reports/TEST_RULES2_2026_12_17.md)
porte sur dix cartes. Une [seconde étape](reports/FUSIONS_TEST_RULES2_2026_12_17.md)
simplifie le cuivre après les raccords et le centrage, y compris les segments
créés pendant le clic. La longueur reste un critère objectif important.
Une amélioration mesurable du raccord CMS peut justifier son allongement local.

## 16 décembre 2026 — Gloss 5.8.0, centrage entre pastilles

Le centrage ne concerne que les passages entre deux pastilles d’une même
empreinte. Voir [le guide](V5.8.md). Le dialogue reste ouvert pendant les
actions successives. Le dernier comparatif User correspond au dernier
changement de cuivre appliqué.

## 15 décembre 2026 — KRGloss 5.8.0 candidate

La qualité visible prime sur l'économie de cuivre. Le [module de comparaison](../dgloss/route_quality.py)
sert aux passes internes et aux cycles validés. Les marges libres sont
comparées lors des cycles avec centrage actif. Le dernier centrage
conserve sa propre validation géométrique et électrique.

La 5.7.1 (`13c51d5`) compare les composantes connectées pour les témoins
de connexion manquante. La [candidate 5.8](V5.8.md) étend le contrôle aux
zones avec empreinte du remplissage. Le pont KiCad partage les identifiants
des pistes entre les copies de contrôle et l'application pendant un clic.
La limite du calcul est propagée aux contrôles DRC en parallèle.

## 15 décembre 2026 — historique du développement 5.7.0

Le dialogue pilote la [convergence 5.7](V5.7.md) dans
`kicad_krt_gloss/convergence.py`. Le moteur travaille sur des copies,
valide les états intermédiaires avec KiCad et applique une seule transaction.
Pour reproduire la sélection complète du dialogue, ne fournir aucune amorce
de branche. Le banc correspondant est `tools/benchmark_convergence.py`.

## 15 décembre 2026 — KRGloss 5.6.0

Le module facultatif gloss_core accélère quatre contrôles géométriques. La campagne 6B sur une carte donne une médiane moteur de 7,89 s contre 14,48 s. Voir [le guide](V5.6.md).

## 15 décembre 2026 — KRGloss 5.5.0

La version de test locale est la 5.5.0, issue de `760fe0a` et des lots 5A à 5H.
La qualification courante porte sur trois témoins choisis selon le risque.
Voir [la procédure de reprise](REPRISE_PROJET.md) et [le guide](V5.5.md).

## 15 décembre 2026 — comparaison de 100 cartes

Comparer sur les validations communes. Le gain cumulé des lots 5 provient principalement des reprises DRC. L’analyse par branche à longueur égale fait apparaître des différences invisibles dans la longueur totale.
[Rapport et données](reports/CORPUS100_2026_12_15.md).

## 15 décembre 2026 — lots 5A à 5H

Le Gloss doit aussi soigner la rectitude et les entrées sur les pads lorsque
le gain de longueur est faible. Comparer les résultats au cuivre d’entrée
et aux deux versions précédentes. Les témoins géométriques sont mesurés
après sauvegarde. Voir [le rapport](reports/LOTS5_2026_12_15.md).

## 15 décembre 2026 — V5.4.0 de test

Fusion de StepSlider, ViaNudger et 2B avec les seuls retraits vers
pastilles traversantes 3B. Optimisations 4A à 4C détaillées dans
[l’architecture](ARCHITECTURE.md). Les règles de sécurité, le budget
de recherche et les commandes publiques sont conservés. Les mesures
historiques 3A/3B concernent le prototype avant abandon de 3A.

## 15 décembre 2026 — lot 2B

Le classement local de ViaNudger tient compte des coudes aux raccords.
Les lots 3A et 3B restent sur une branche distincte. La campagne
exhaustive du lot 2 a été interrompue sur demande.

## 14 décembre 2026 — lot 2 après StepSlider

ViaNudger complète G3.4 pour les vias mobiles. La recherche admet un
déplacement partiel et un coude par bras. La suppression de vias reste
hors périmètre. Aucun changement de KRT, de version ni de déploiement.

## 14 décembre 2026 — lot 1 après la 5.3.0

StepSlider complète les raccourcis de G3 sur une chaîne homogène de la
branche autorisée. La chaîne réintègre la file de recherche après chaque
remplacement. Les protections, le corridor demandé, G5, la récupération et
le DRC KiCad restent applicables. Aucune poussée multinet, suppression de
via ou nouvelle option. Voir le [comparatif sur copies](reports/STEP_SLIDER_2026_12_14.md).

## 14 décembre 2026 — référence 5.3.0 pour KiCad 10

Cette version regroupe le centrage, la récupération après refus de connectivité, les optimisations de validation native et le retour visuel pendant le calcul. Voir le [guide](V5.3.md), les [règles générales](../dgloss/doc_fr/gloss_rules.md) et les [mesures](reports/V530_2026_12_14.md). Les entrées plus anciennes gardent leur portée historique.

Le besoin est de simplifier le routage existant tout en préservant la connectivité et les règles réelles de la carte. La répartition visuelle entre pistes et pads relève d’un choix de post-traitement. Un allongement peut être accepté à ce titre. Les différences de couche ne justifient pas de projeter les pads de la face opposée.

Le défaut historique G3.5 sur bertin_pcb0 a motivé la protection des plans et la reprise par sous-ensembles. Une piste ou une branche refusée ne doit pas condamner les autres changements certifiables. Les temps longs de tildagon_base proviennent principalement de répétitions du DRC complet. La dernière évolution réduit les essais et rend visibles les phases d’attente restantes. Préserver la distinction entre journal synthétique et traces de diagnostic.

## Contexte antérieur

### 14 décembre 2026 — incident du dialogue V3.4.3

Deux processus KiCad ont rencontré la même violation d'accès pendant
le nettoyage de données locales de threads dans HiGHS. La V3.4.4
(`25fc6f6`) traite cette dépendance hors du processus hôte.
Le test du dialogue à sélection complète devient une référence pour
les régressions. La carte enregistrée diffère de la capture IPC antérieure.
Lire les [mesures V3.4.4](reports/V344_2026_12_14.md) avant de comparer
les longueurs. Le correctif est désormais installé sur KiCad 10.

### 14 décembre 2026 — dépendances entre vias et pistes

La base V3.4.2 possédait déjà les répétitions G4. Sur le connecteur étudié,
la mobilité du via, les transitions de largeur et les supports de chaque
couche doivent être examinés ensemble. Les sélections successives TRST3,
TDI3 puis 1V8_3 ont confirmé expérimentalement cette dépendance.
Les objectifs sont désormais confrontés à des tracés manuels à bornes fixes,
aux résultats réalisables sur carte complète et à la version précédente.
Voir [V3.4.3](reports/V343_2026_12_14.md) et
[l'historique disponible](HISTORY/2026-12-14-gloss.md).

### Installation locale du 14 décembre 2026

KiCad 10 charge désormais la V3.4.4 à côté de la 0.1.6 via le dossier privé
`kicad_krt_gloss_v33`. Conserver la classe `KiCadKrtGlossV33Plugin`,
les imports qualifiés de dgloss et le moteur `_gloss_v33_embedded_krt`.
Voir [l’état et la sauvegarde](STATUS.md).

### Parcours des validations en V3.4.2

Le code `9e119ff` conserve le moteur de recherche, les budgets et le
sous-module KRT 0.24.18. Les changements portent sur la certification des
propositions et l’ordonnancement des contrôles.

1. `dgloss/certification.py` donne toujours à KRT le net complet.
   `zone_windows.local_views` prépare pour chaque petite zone une vue
   `CopperView` isolée des obstacles susceptibles d’atteindre sa grille.
   La boîte couvre les règles de classe, l’espacement des trous, la largeur
   des pistes et vias, l’érosion, le contrôle des étranglements et deux
   cellules de marge. Toutes les couches restent candidates. Une zone
   prioritaire dont le remplissage dépend d’obstacles distants impose la
   carte complète. Le calcul local des pistes conserve son cache habituel.
2. Avant tout retrait, `final_drc._consistent_reports` vérifie la cohérence
   des avertissements de bibliothèque entre les rapports. Une seule
   relecture en série est possible sur les mêmes fichiers. Une variation
   physique pendant ce rejeu ou une divergence persistante bloque la
   validation.
   En cas de refus DRC, `NativeTrials` note les ensembles successifs de nets
   retirés pendant les vérifications KRT. Dans `final_drc.certify`, deux
   chemins qui rejoignent un même ensemble sur la proposition immuable
   partagent le résultat de ce contrôle. Un échec ne vaut que pour ce clic.
   La carte gagnante, son rapport et ses résultats sont restaurés ensemble.
   L’export fichier écrit les octets de cette carte.
3. `pad_trials.scan_pair` anticipe au plus une réintégration de pad pour le
   plugin natif. Les deux CLI travaillent sur des répertoires isolés. KRT et
   les objets pcbnew restent sur le fil appelant. La décision suit toujours
   l’ordre normal. Un retrait initial refusé invalide le calcul anticipé.
4. `kicad_bridge.detached_finish` peut restaurer la copie certifiée du
   résultat précédent pour les finitions. La clé comprend le chemin, la
   taille et la date de modification du CLI, le nom du PCB et les empreintes
   SHA-256 du PCB complet, du projet et des règles. Le pont contrôle aussi
   le delta cuivre. Le rapport de référence n’est relu qu’après vérification
   de la clé. Tout candidat nouveau passe son propre DRC avec remplissage.
5. Le DRC de la finition SMD peut s’exécuter pendant la préparation des
   arcs. Si le résultat SMD est refusé, son plan d’arcs est abandonné.
   Les arcs retenus passent toujours les contrôles KRT, de géométrie
   sérialisée et de DRC face à la source et au dernier état certifié.

Voir les [essais V3.4.2](reports/V342_2026_12_13.md), le
[journal des choix](DECISIONS.md) et les
[échanges disponibles](HISTORY/2026-12-13-gloss.md).

### Parcours des arcs en V3.4.1

1. À l’import natif, `selection.protect_native_arcs` identifie les cordes
   de chaque arc par l’UUID KiCad. Elles et les droites incidentes sont
   protégées. Les autres tronçons du net restent accessibles. Un import
   incomplet conserve l’exclusion du net. La sélection de branche s’arrête
   au raccord avec l’arc. Le mode fichier reste conservateur.
2. `dgloss/arc_search.py` coupe les chaînes aux changements de largeur,
   aux vias, aux contacts de pads, aux embranchements et aux limites du
   périmètre éditable. Sur sélection de branche, les coudes candidats
   désignés sont réservés pendant la recherche rectiligne. En carte entière,
   la finition n’utilise que les droites initiales restées intactes.
3. `dgloss/arc_fit.py` cherche un raccord tangent de rayon variable entre
   deux droites. SciPy minimise l’écart radial maximal sur les sommets et
   l’intérieur des segments. Le balayage doit progresser sans inversion.
   Limites internes de la première version, 4 à 32 pas, virage entre 15°
   et 150°, erreur inférieure à 20 µm, raccord droit restant de 25 µm au
   minimum. Le rayon dépasse la demi-largeur de piste d’au moins 25 µm.
   La détection abandonne le lot au bout d’une seconde. Les validations
   ne sont jamais tronquées. Les seuils restent internes.
4. `checked_bends` vérifie les contacts, les obstacles et la partition
   des terminaux en incluant les nets propriétaires des zones. KRT demeure
   l’autorité. Les segments de calcul viennent de sa fonction de
   linéarisation. `guarded_arcs.py` sépare ces cordes de présentation
   des objets natifs. `kicad_bridge.detached_finish` prépare les trois
   copies avec les mêmes règles pour les finitions SMD et arcs.
5. Après mesure des entrées de pads et du gain sur fichiers, le DRC KiCad
   compare le résultat à la carte d’entrée et à la proposition précédente.
   Un rejet conserve le dernier résultat certifié. `board_adapter.py`
   crée et vérifie aussi les arcs au nanomètre, y compris les doublons.
   `smd_metrics.py` regroupe les cordes de même UUID pour ne compter
   qu’un objet et mesurer ses tangentes.

### Accélérations de la V3.4.0

Après deux recherches infructueuses dans un graphe comportant au moins
16 raccourcis, `dgloss/batch_clearance.py` regroupe les tests contre les
pistes étrangères sur cuivre stable. Seules les familles entièrement bloquées
sont éliminées. Les autres restent soumises aux contrôles complets dans leur
ordre habituel. NumPy et la primitive KRT existante suffisent.

Le calcul G5 initial passe à `NativeTrials` uniquement si les objets d’entrée
et la configuration sont identiques. Les modèles natifs de zones portant
une empreinte restent sous le contrôle de KRT. Dans `final_drc.py`, une
tentative strictement identique peut reprendre le dernier état certifié.
La finition SMD peut réutiliser le rapport de référence du même clic
après contrôle du contenu de la carte, du projet et des règles.

Gloss simplifie les pistes déjà routées dans KiCad 10. Les objectifs de la
[conversation disponible](HISTORY/2026-12-13-gloss.md) sont de gagner du
temps, de réduire la longueur et les coudes et de soigner les entrées de pads.
La V3.3.2 doit reproduire les résultats de la V3.3.1 sans règle par carte.
La 0.1.6 reste utilisable séparément. Pour les étapes antérieures, lire le
[guide de reprise](REPRISE_PROJET.md) et le [journal des décisions](DECISIONS.md).

## Parcours du code au 13 décembre 2026

1. `kicad_krt_gloss/action_plugin.py` pilote le clic et les messages.
   `branch_selection_prototype.py` résout la sélection si le dialogue existe.
   Un net lance directement le calcul. Un segment peut désigner une branche.
   Une branche périmée ne donne jamais accès à tout le net.
2. `kicad_krt_gloss/kicad_bridge.py` importe la carte active par
   `dgloss/krt_api.py`. KRT fournit les règles, les obstacles, les zones et
   les contrôles de connectivité. Ne pas modifier le sous-module.
3. `dgloss.run_final_gloss` propose le cuivre. `dgloss/certification.py`
   vérifie la proposition G5. `zone_models.py` prépare les modèles KRT.
4. `kicad_krt_gloss/final_drc.py` compare le DRC avant et après sur copies.
   `dgloss/finish_subset.py` revalide les sous-ensembles. Chaque série
   commence sur une référence immuable et se termine avant l’application.
   `guarded_smd.py` isole la finition des pads. Une proposition rejetée
   ne doit jamais être annoncée comme appliquée.
5. `board_adapter.py` applique et relit le cuivre. `debug_overlay.py`
   dessine la comparaison. Les pointillés n’ont aucune fonction électrique.
   `dgloss/smd_metrics.py` mesure la géométrie des copies enregistrées.

L’installation V3 utilise un nom de classe, des imports Python et un KRT
privés. Garder cette isolation avec la 0.1.6. Pour les versions, résultats
et limites, consulter [l’état](STATUS.md) et le [rapport](reports/V332_2026_12_13.md).
