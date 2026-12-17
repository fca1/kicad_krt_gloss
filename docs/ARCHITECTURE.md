# Architecture du moteur Gloss

## 17 décembre 2026 — Appels de Python depuis gloss_core

Sous Windows x86-64, la cible MSVC passe par la table d’importation de
`python3.dll`. Le saut indirect accepte une adresse 64 bits, quelle que soit
la distance entre les modules. La sélection de la bibliothèque et les
contrôles géométriques restent identiques. Linux conserve sa liaison ELF.

## 17 décembre 2026 — Cuivre final sur test_rules2

`convergence.complete` enchaîne la finition CMS, le centrage éventuel et
`final_geometry.finish_geometry` avant l’unique écriture KiCad. La fusion
colinéaire reprend la preuve de couverture réciproque de G3.5. La conversion
en arc analyse ensuite le dernier cuivre certifié, arrondi au nanomètre.
Le plan d’arcs ne peut donc plus être anticipé pendant le DRC des raccords CMS.

`final_geometry.compose` distingue les pistes d’origine des ajouts provisoires.
Remplacer un ajout annule son émission. Seules les pistes d’origine sont
retirées de KiCad. Les cordes d’un nouvel arc servent à la visualisation et
au calcul. KiCad reçoit un seul objet natif par arc créé.

## 15 décembre 2026 — KRGloss 5.6.0

Le chargeur privé dans `dgloss/native_geometry.py` sélectionne la bibliothèque PyO3 livrée dans `gloss_core/bin`. Les index de pads vivent par adaptateur et par couche. Les index des pistes expirent avec `stable_copper()`. Les décisions groupées réutilisent les certificats de la révision. Les contrôles de perçage, de contour et de zones interdites restent exécutés après acceptation géométrique.

## 15 décembre 2026 — recherche sur la branche des lots 5

- 5A. Le préfiltre de proximité délimite les paires piste-via à examiner.
  KRT résout leurs règles de cuivre et mesure les distances. Pour le
  minimum cuivre-perçage, KRT évalue les candidats proches. En reprise
  après un constat natif de perçage, comparer les témoins KRT avec le
  cuivre initial, position et multiplicité comprises. Les cas non lus et
  les règles nommées de perçage restent soumis à KiCad.
- 5B et 5C. Dans un lot de cuivre stable, mutualiser seulement le corps du
  via et son balayage, avec origine, type, destination et dimensions.
  Les bras gardent leurs propres contrôles. Les tableaux de présélection
  conservent les enveloppes des perçages oblongs et décalés, les règles
  des pads et toutes les formes personnalisées. Les tableaux des vias
  sont reconstruits au remplacement de la liste.
- 5D et 5F. La borne octilinéaire concerne le déplacement qui exige déjà
  un gain supérieur au pas. La répétition G4 réutilise les échecs des
  recherches de vias sur carte entière hors corridor et hors nets de
  zones. Les retraits et ajouts de cuivre invalident les dépendances
  géométriques voisines et toutes les recherches du net touché.
- 5E. Réutiliser le dernier assemblage G5 pour la même combinaison.
  Évaluer le gain de pad sur le sous-ensemble réellement proposé.
  Limiter les lancements anticipés de CLI après refus et ne transférer
  aucun certificat DRC vers un autre ensemble.
- 5G et 5H. Dédupliquer les configurations conjointes, intégrer les
  coudes et entrées CMS au coût, préserver la meilleure proposition
  StepSlider déjà contrôlée au délai. Réserver au choix et à la validation
  du chemin au plus 5 ms et 10 % du temps restant. Le budget partagé et
  la certification native finale sont inchangés.

## Version de test 5.4.0

La recherche autour de chaque via utilise un contexte KRT `stable_copper`
limité aux candidats sur le même cuivre. Le contexte est fermé avant
application. Les capsules de perçage exposé utilisent aussi le minimum du
projet. G5 détecte une extrémité de piste conservée qui perd le contact
avec un support retiré. Sur les nets propriétaires de zones, le DRC après
remplissage reste nécessaire pour conclure.

Après la recherche et avant G5, `via_reduction.py` peut reporter la
transition d'un via simple sur une pastille traversante métallisée du
même net. La chaîne sans branche garde sa largeur. Un second via arrête
le parcours. Un retrait produit une ligne `old` sans `new`, marquée
`3B`. Les couches du net restent solidaires en reprise. Si le contrôle
natif écarte toutes les suppressions, un tracé antérieur disponible peut
être revalidé une fois avec ses propres certificats.

Après certification d'un premier sous-ensemble, les reprises groupées
essaient les gains importants en priorité. Une amélioration d'entrée de
pad sur le net, un angle vif, un coude ou un via supprimé, ou une économie
supérieure au pas protègent une tentative. Quatre refus successifs bornent
les essais individuels marginaux, avec remise à zéro après succès. La
recherche groupée initiale a son propre périmètre. La reprise d'un seul
net borne également les essais de branches indépendantes. Les compteurs
de propositions peuvent différer du cuivre conservé.

## 15 décembre 2026 — classement des déplacements de ViaNudger

Dans `via_nudger.py`, chaque niveau de déplacement examine aussi les milieux
des tronçons minimaux. Les chemins avec un seul coude peuvent ainsi remplacer
deux raccords coudés. Le classement ajoute un pas de grille par coude net
supplémentaire à la longueur. La direction du prolongement unique participe
au calcul. À coût égal, minimiser les coudes puis les segments, puis le
déplacement. Au premier succès validé, arrêter ce niveau et conserver ce
candidat. Les autres passes gardent leurs propres critères. Le cache des
positions refusées dans `via_mobile.py` est local au via, aux obstacles
courants et au seul contrôle KRT du corps de via.

## Déplacement partiel des vias après la 5.3.0

Dans `via_mobile.py`, G3.4 conserve les intersections à deux bras droits.
En cas d’échec, `via_nudger.py` prend les deux chaînes de largeur constante
jusqu’aux ancres. Il examine le milieu des ancres, les coudes et les
projections sur les deux chemins octilinéaires les plus courts. Les ancres
servent aussi de directions pour les essais partiels. Après un niveau sans
succès, il divise le déplacement par deux jusqu’au demi-pas ou à l’échéance.
Il compare les solutions du premier niveau admissible, sans garantie d’optimalité.

Chaque bras conserve sa couche et sa largeur et peut comporter un coude.
Les deux bras et le via sont remplacés ensemble. Les nouveaux candidats
exigent le balayage KRT du via. En mode corridor, le certificat commun
emploie les polylignes réelles des bras. Les contrôles G3.4, G5 et natifs
restent applicables. La finition qui rappelle G3.4 sur copie peut aussi
essayer ce repli. Le compteur `via_nudges_proposed` mesure les propositions
des passes principales G3.4 et G4 avant les retraits, hors essais de finition.

## Glissement local des décrochements après la 5.3.0

La passe G3 de `optimization.py`, y compris ses répétitions G4, demande à
`algorithm.shorten_routes` de chercher une solution supplémentaire lorsque
la recherche ordinaire ne remplace pas la chaîne. Le cache distingue cet
appel des reprises locales et des finitions. La chaîne est construite sur
le cuivre modifiable, à largeur et couche constantes, avec les arrêts
habituels aux pads, vias et jonctions. La recherche suit le sens de parcours
depuis le pad quand il n’y en a qu’un et garde l’ordre de la chaîne sinon.

Dans `step_slider.py`, deux supports parallèles de même sens encadrent
un segment de décalage. Le moteur translate une suite de sommets en sens
opposé à ce décalage. Il résout l’intersection des deux derniers supports
en nanomètres entiers. La disparition d’une arête borne le déplacement.
Pour une réduction, la recherche essaie aussi des déplacements partiels
échantillonnés selon le pas utile. Elle ne démontre pas l’optimalité.
À longueur égale, seuls les chemins ayant moins de segments sont admissibles.
Les tronçons communs aux deux extrémités gardent leurs objets d’origine.

La proposition passe par les contrôles KRT, le certificat de corridor si
demandé et `ReplacementGuard`. Le moteur reprend la chaîne affectée puis
applique les contrôles G5 et natifs habituels. Le compteur interne
`step_slides_proposed` inclut les propositions intermédiaires de G3 et G4
avant les reprises et les rejets. Il ne mesure pas le nombre de modifications
finalement conservées. Aucun glissement ne déplace de via ou de piste voisine.

## Chemin de production V5.3.0

1. `settings_dialog.py` ouvre le sablier avant la préparation. `action_plugin.py` suspend son indication pendant `GlossProgressDialog.ShowModal()`, la réactive pour les phases synchrones et la libère dans `finally`. Seule la mise en peinture du bouton est forcée, sans boucle générale de traitement des événements. Le parcours direct sans dialogue garde son propre compteur de curseur.
2. `branch_selection_prototype.py` résout les branches mémorisées à partir des objets natifs. `pipeline.py` reconstruit la portée, garde les protections KRT et partage le délai de recherche. `centering.py` regroupe les segments par couche et direction, vérifie les limites communes et conserve les ancrages.
3. `certification.py`, `topology.py` et `recovery.py` séparent les refus récupérables des erreurs techniques. Le regroupement suit les extrémités, les deux positions d’un via et ses couches. Après retrait d’une transformation, recalculer la connectivité et les contrôles du cuivre retenu. Les zones concernées font partie de la vérification.
4. `board_adapter.py` produit les cartes natives détachées. `final_drc.py` et `drc_witnesses.py` comparent les constats physiques à la référence, y compris les défauts préexistants. KiCad reçoit `--severity-all --all-track-errors --refill-zones`. Les fichiers de projet et de règles accompagnent la carte.
5. `drc_groups.py` classe les changements à partir des nets, couches, extrémités et ouvertures de masque désignés. Une zone peut apparaître à la place de la piste responsable. Cette proximité oriente les essais sans autoriser de cuivre. `finish_subset.py` élimine les variantes qui perdraient un net déjà accepté. Tester ensemble les changements compatibles puis subdiviser en cas de refus. Une branche retrouvée ne vaut pas une couche entière.
6. Seuls les processus CLI travaillent simultanément pour ces essais, au plus deux à la fois pour la reprise groupée, dans des dossiers distincts. KRT et pcbnew restent sur le fil appelant pour construire les variantes. Le cache des rapports est local à l’appel. Sa clé inclut le chemin et les métadonnées du CLI, le nom de carte et les empreintes de la carte, du projet et des règles. Un changement d’entrée pendant une analyse invalide l’essai. Les rapports de deux variantes ne se combinent jamais.
7. Chaque succès conserve ensemble le cuivre, les résultats et le rapport correspondant. Une tentative refusée restaure le dernier état certifié. La finition facultative dispose de ses propres contrôles. Le pont applique uniquement le résultat retenu et vérifie le cuivre natif.

Les sections datées décrivent l’évolution du moteur. Les [règles générales](../dgloss/doc_fr/gloss_rules.md) et la [recette V5.3](reports/V530_2026_12_14.md) fixent la référence actuelle.

Le plugin KiCad charge une carte détachée, configure le moteur et applique
uniquement son résultat certifié. KRT conserve la responsabilité des distances,
obstacles, clearances et graphes électriques. La façade `dgloss/krt_api.py`
résout les symboles une fois ; elle n'ajoute pas de dispatch par candidat.
Pour la V5.3.0 native, `kicad_bridge.py` est la frontière active entre KiCad 10 et les adaptateurs du plugin. Les fichiers `ipc_bridge.py`, `ipc_rules.py` et `ipc_snapshot.py` concernent une autre intégration, décrite dans `docs/IPC.md` du dépôt.

## Responsabilités

| Module | Responsabilité |
| --- | --- |
| `pipeline` | Entrées publiques, transaction Gloss, assemblage des résultats |
| `optimization` | Une passe ordonnée et ses services explicites `PassOperations` |
| `passes` | Arrêt G4 par gain marginal et nombre de passes |
| `transaction` | Résultat, propriété des entrées et restauration complète |
| `certification` | Vérifications de passe et certification finale KRT |
| `corridor`, `reduction_motion` | Construction de déformations continues, sans gonflement artificiel |
| `krt_clearance`, `krt_sweep` | Composition des formes, distances et règles KRT pour les capsules et surfaces balayées |
| `krt_merge` | Proposition KRT sur copie, preuve du support cuivre et garde électrique avant publication |
| `outcome_geometry` | Signatures géométriques et différences visuelles finales |
| `context` | Cuivre modifiable, application des remplacements, invalidations et obstacles |
| `board_views` | Vues par net et requêtes de contact pad indexées par KRT |
| `chain_topology` | Construction et parcours des chaînes, indépendants des stratégies |
| `route_geometry` | Primitives partagées par pistes, pads, vias et jonctions |
| `corner_reduction` | Réductions locales par supports octolinéaires, contact KRT et certificat de surfaces emboîtées |
| `width_transitions` | Absorption locale d'un segment près d'une transition libre, avec largeurs distinctes et mouvement conjoint certifié |
| `topology` | Politique électrique et réutilisation des certificats de référence |
| `algorithm`, `local_gloss`, `via_mobile`, `pad_terminals`, `sliding_nodes` | Recherche et sélection des transformations |
| `kicad_bridge` | Façade KRG vers la carte KiCad native ; délégation de l'import et des règles à KRT |

Les anciens points d'import des helpers restent disponibles dans `algorithm`,
et `pipeline` pour les outils de diagnostic. Les stratégies utilisent
directement les modules partagés lorsque cela évite une dépendance réciproque.

## Frontière native KiCad

L'orchestration, y compris la mémoire EB intégrée, utilise les méthodes publiques
de `KiCadBoardBridge`. Les imports `pcbnew` nécessaires à l'enregistrement du
plugin ne donnent pas accès aux opérations de carte dans l'orchestration.
Les adaptateurs `selection.py`, `board_adapter.py`, `gloss_visualization.py` et
`native_branch_selection.py` implémentent les accès natifs derrière cette façade.
L'adaptateur EB conserve l'index UUID, la capture et le highlight ; il ne change
ni la sélection native, ni les algorithmes KRT. Le test `test_kicad_boundary.py`
contrôle les imports et les accès natifs identifiés sur les modules de production.

## Durée de vie des données

Les préparations de clearance sont dans `clearance_preparation.py`, derrière
`KrtClearanceAdapter`. Pads/règles fixes : arêtes et règles préparées par couche.
Les rectangles des pads polygonaux couvrent tous leurs composants, indépendamment
du centre déclaré du pad. Les capsules KRT des perçages exposés et leurs bornes
sont préparées une fois par adaptateur, pour la durée d'une action. Les trous
oblongs, décentrés ou dépassant leur anneau de cuivre gardent leur géométrie KRT.
Pour les segments, la présélection inclut la demi-largeur réelle, le rayon des
capsules et les clearances applicables, y compris les overrides locaux.
Les bornes sont arrondies vers l'extérieur, avec une marge numérique KRT.
Des bornes ou requêtes non finies, des coordonnées extrêmes ou un contour
inexploitable conservent le calcul complet. Les obstacles retenus passent
toujours par les distances exactes KRT ; seules les décisions au seuil sont
conservées, pas les distances intermédiaires des obstacles écartés. Le helper
des perçages appelé sans demi-largeur continue de fournir la distance complète.

Cuivre mobile : rectangles englobants reconstruits à chaque nouvelle liste de
segments. Les prédicats KRT des vias restent dans les méthodes `_exact`, après
présélection conservatrice cuivre/perçages ; ces chemins de vias conservent
tous les pads.
Les premières distances bloquantes interrompent les contrôles inutiles.
Les références électriques restent en cache uniquement pour les nets inchangés
sans zone ; chaque modification invalide tous les nets possédant une zone.
Les contrôles finaux G5 restent présents, sans réutilisation des grades finaux.

`zone_models` présélectionne les pistes et vias pouvant atteindre la grille
d'une petite zone, avec leurs rayons, les clearances de classes et une marge
de deux cellules arrondie vers l'extérieur. KRT construit ensuite le modèle
complet ; pads, règles, contours et keepouts restent ceux de la carte entière.
Les zones dont la grille couvre au moins un quart du rectangle de la carte
gardent le chemin original pour éviter une présélection peu rentable. Ce seuil
ne change que le coût. En cas d'échec de la présélection, KRT reçoit la carte
entière. Le modèle est publié dans les deux caches KRT existants et suit les
invalidations habituelles.

`same_net_index` fournit un instantané ordonné des segments extérieurs à une
recherche de chaîne, de connecteur de pad ou de réduction locale. Une grille
paresseuse présélectionne leurs axes ; les prédicats de contact et de recouvrement
restent inchangés. La requête inclut une marge supérieure à la tolérance de
colinéarité. Les petits ensembles gardent le parcours intégral ; les grandes
requêtes ou les ensembles avec beaucoup de longs segments utilisent un filtre
vectorisé des rectangles englobants. Les grands segments restent sinon dans
une liste de débordement toujours consultée. Les contacts aux extrémités sont
indexés avec les clés de position KRT exactes. L'ordre initial est conservé.
L'index ne survit pas à la recherche et
n'est jamais partagé entre révisions du cuivre.

Chaque contexte ouvre une nouvelle durée de vie pour les vues et les certificats.
Pendant une action, pads et règles sont fixes ; les pistes et vias sont remplacés
par de nouveaux objets, sans modification en place. Les vues par net suivent les
listes de cuivre et le cache de chaînes conserve les objets qui justifient ses clés.

Les contacts avec les pads utilisent l'index spatial KRT puis la distance exacte
KRT. Leur mémoïsation est bornée à 16 384 requêtes. Les chaînes sont réutilisées
uniquement si leurs segments, vias et périmètre modifiable sont identiques.

`GlossContext.apply_replacement` applique le cuivre déjà validé et notifie les
caches et le périmètre modifiable. La carte d'obstacles sur grille est construite
à la première sonde de chanfrein qui la consulte, depuis le cuivre courant.
Avant cette construction, les notifications de rafraîchissement ne construisent
rien. Ensuite, les cartes sont rafraîchies une fois par net modifié dans chaque
étape. Les étapes purement géométriques ne demandent pas de carte sur grille.
Le cache des distances aux pads, fixes pendant l'action, conserve au
maximum 32 768 entrées pour limiter les évictions entre passes G4.
KRT propose les fusions sur une copie ; seuls
les remplacements prouvés préserver le support cuivre et la connectivité sont
publiés par ce même chemin. L'étiquette `geometry_preserving` exige cette preuve.

Le certificat électrique de référence peut être partagé entre recherches sur
le même état. Toute mutation invalide ce cache, y compris celle d'un autre net
qui pourrait affecter un plan de cuivre. Les certificats des candidats et les
grades finaux G5 sont recalculés. Cette réutilisation n'enlève aucune validation.

Une restauration remet les objets initiaux et leur propriété dans les résultats,
invalide les vues et les références électriques, puis supprime les modèles de
zones du PCB et leurs entrées secondaires KRT lorsqu'elles lui appartiennent.
Les modèles d'un autre instantané ne sont pas supprimés.

Les règles de mouvement, l'ordre des candidats, l'autogloss, les limites G4 et
la transaction Gloss sont conservés.
