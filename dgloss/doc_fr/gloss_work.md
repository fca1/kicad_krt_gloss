# Track Gloss — synthèse de travail exécutable

Ce document traduit la spécification fonctionnelle
[`gloss_rules.md`](gloss_rules.md) en architecture, étapes et responsabilités
techniques. `gloss_rules.md` reste l'autorité : en cas d'écart, ce document doit
être corrigé et non la spécification assouplie.

## Principes d'implémentation

- Considérer KRT comme une bibliothèque et écrire le moins de code possible.
- Le routage reçu, les règles KiCad et les contrôles KRT sont l'autorité de
  l'adaptation actuelle de la spécification générique.
- Ne modifier ni Rust, ni les algorithmes KRT, ni le remplissage amont de la
  grille sans accord explicite.
- Employer les types, la géométrie, le calcul de longueur, la connectivité, les
  règles et les contrôles d'obstacles déjà validés par KRT.
- Travailler à la résolution réelle de la grille KRT. Aucune recherche
  arbitraire au micron et aucune résolution indépendante ne sont introduites.
- Le pas guide les raccourcis et pondère les coudes dans le graphe. Les
  simplifications, entrées CMS et centrages ont leurs propres critères.

## Entrées et reprise en V5.3.0

Le plugin et le CLI appellent `run_final_gloss()`, qui délègue à `run_post_smooth_gloss()`. Aucun lissage préalable n’est imposé. L’[API KRT](gloss_krt_python_api.md) accepte aussi un routage déjà lissé. Résoudre les exclusions sur le cuivre courant et garder les objets hors portée comme obstacles. Les arcs non représentables excluent leur net. Les arcs pris en charge restent fixes pendant la recherche sur segments.

G0 partage le contexte au sein d’une tentative. Après un refus local, rétablir l’état de référence, reconstruire le sous-ensemble puis le certifier. Les références ne sont valides que pour le cuivre et les règles qui les ont produites. Le centrage facultatif intervient en fin de recherche, avant la validation.

### Branches et obstacles

G0 construit l’union des branches des segments sélectionnés à partir de la topologie KRT. Le parcours s’arrête aux pads, extrémités libres et jonctions. Une différence de largeur seule n’interrompt pas la connexion. Le net entier reste présent pour les contrôles. Chaque remplacement met à jour les identités de segments modifiables. Une fusion colinéaire proposée par KRT doit conserver le support du cuivre et la connectivité.

Dans un T à rail colinéaire, la branche peut glisser si le rail ne change pas géométriquement. Sans rail colinéaire, toutes les branches à réécrire doivent être modifiables. La vue des obstacles étrangers suit les changements de net et les mises à jour de la grille. Les modèles affectés par une modification ou une restauration sont invalidés.

## Décomposition des étapes

### G0 — intégration

Partir du cuivre transmis, résoudre la sélection et les protections et conserver une sortie inchangée sans transformation retenue. L’absence de coche dans la boîte interdit le lancement. Une liste de nets vide dans l’API moteur peut au contraire désigner toute la carte.

### G1 — visualisation

L’ancien tracé apparaît en pointillés, le nouveau en trait continu. Les adaptateurs fournissent cette visualisation, facultative en CLI via `--debug-layer`. Une couche User indisponible ne doit pas bloquer le traitement du cuivre. Le moteur reste indépendant de pcbnew.

### G2 — essai d'intégration supprimé

L'élargissement provisoire des pistes a uniquement servi à vérifier les
échanges de données, les obstacles et le retour vers KiCad. Son algorithme et
toute reconstruction particulière de clearance ont été supprimés ; ils ne
doivent pas servir de base au gloss.

### G3 — réduction des chaînes ordinaires

Réduire la longueur net par net, vias fixes, en parcourant les chaînes simples.
Tout segment intérieur peut glisser parallèlement à lui-même : ses deux
extrémités suivent les droites supports de ses segments adjacents. La règle est
définie par les relations entre les trois segments et ne distingue jamais une
direction horizontale, verticale ou diagonale. Les segments extérieurs peuvent
être parallèles, y compris lorsqu'ils sont parcourus en sens opposés ; le
glissement reste une transformation géométrique disponible même si la politique
de raccourcissement ne lui attribue aucun gain.

L'intervalle de glissement est borné par le non-retournement des trois segments,
puis échantillonné au pas de la grille KRT. Une rotation ou une symétrie de la
géométrie doit produire les mêmes candidats transformés, à la quantification de
grille près. Au premier obstacle confirmé par le contrôle exact KRT, la recherche
revient dans le dernier intervalle et l'affine. Le candidat retenu est comparé à
la chaîne existante, contrôlé par KRT puis soumis au contrôle de connectivité
avant application. La construction géométrique ne décide pas si le glissement
est utile : raccourcissement ou transformation future relèvent de la
politique appelante.

La recomposition octolinéaire historique entre deux points fixes (segments dans
trois directions successives) est une famille de chanfreins et non la définition
du glissement de segment.

### G3.1 — vias mobiles locaux

Autoriser les vias satisfaisant les quatre conditions de mobilité et optimiser
leurs deux jambes incidentes sans modifier leurs attributs.

### G3.2 — terminaisons de pads

Optimiser la chaîne terminale jusqu'au point natif fixe du pad. Les contrôles
KRT gèrent directement le statut du pad du même net ; aucun découpage manuel de
la grille autour du pad n'est ajouté.

### G3.3 — T glissants et nœuds

Identifier un rail colinéaire, conserver ce rail et rechercher le meilleur
raccord de branche sur ses positions de grille. Le raccord peut être à 90° sur
le rail. L'option `enable_noncollinear_t_rails`, active par défaut, essaie aussi
chacun des trois segments d'un T sans rail colinéaire comme branche mobile et
nettoie atomiquement le coude parasite éventuellement laissé à l'ancien nœud.

### G3.4 — vias et chaînes complètes

Réemployer le moteur G3.1, en étendant l'évaluation aux deux portions complètes
articulées par le via mobile. La grille Rust KRT sert d'abord de filtre de rejet
strict pour écarter rapidement les raccords manifestement bloqués. Les raccords
qui franchissent ce filtre restent soumis au contrôle géométrique exact KRT :
le filtre ne constitue jamais une validation suffisante.

### G3.5 — coordination complète

Exécuter G3 puis les étapes G3.1 à G3.4 autorisées par la configuration sous un
budget global. G3.5 termine ensuite l'objectif lexicographique sur le nombre de
segments : le moteur G3 est rappelé en mode « longueur égale, moins de
segments », avec les seuls raccords canoniques KRT, puis
`merge_collinear_segments()` de KRT fusionne les alignements stricts sans
déplacer le cuivre.

Une certification finale commune vérifie la connectivité de tous les nets, la
géométrie octolinéaire et l'absence de segment créé par une transformation
géométrique plus court que le pas réel de la grille. Une amélioration géométrique peut être utile même sous le pas. Une
réémission géométriquement conservatrice de KRT n'est pas assimilée à une
création de cuivre. À l'échec, restaurer exactement le résultat KRT.

G3.5 agrège une instance `GlossStats`, conserve le gain du smooth KRT séparé du
gain dgloss et produit une vue cumulée de debug sans dupliquer le cuivre.

### G4 — passes supplémentaires

`passes.run_multinet_passes` alterne l’ordre des nets sur la portée autorisée. Arrêt au premier critère atteint parmi le budget partagé, la limite de passes, l’absence de transformation et le gain marginal. Sans progrès géométrique, un gain au plus égal à 10 % du gain positif précédent arrête par défaut la répétition. Cette règle d’arrêt ne règle aucune distance physique.

### G5 et validation native

G5 contrôle le cuivre proposé, ses contacts, les partitions électriques et les attributs des vias. Le balayage tient compte des intersections en milieu de trajet. `recovery.py` regroupe les changements liés par leurs extrémités, y compris les anciennes et nouvelles positions d’un via. Une erreur interne ne doit pas être interprétée comme un refus géométrique récupérable.

`final_drc.py` compare l’entrée et la proposition avec KiCad. `drc_groups.py` utilise les constats pour classer les essais. `finish_subset.py` repart de la proposition immuable. Le mode exact écarte une tentative dès que G5 imposerait de retirer un autre net. Les variantes indépendantes utilisent des répertoires séparés. Seuls les contrôles externes sont parallélisés. Chaque extension acceptée remplace le dernier état certifié avec son rapport propre. La finition facultative doit garder la version antérieure si sa variante échoue.

## Modules et responsabilités

| Module | Responsabilité |
|---|---|
| `pipeline.py` | Entrée G0, noyau G3.5, certification G5 et repli |
| `branches.py` | Résolution unique des branches élémentaires depuis leurs graines |
| `context.py` | Reconstruction du contexte de grille KRT |
| `krt_clearance.py` | Adaptation mince aux contrôles KRT |
| `algorithm.py` | G3, chaînes ordinaires |
| `via_mobile.py` | G3.1 et G3.4 |
| `pad_terminals.py` | G3.2 |
| `sliding_nodes.py` | G3.3 |
| `config.py` | Options appartenant à dgloss |
| `stats.py` | Statistiques structurées et lignes de log |
| `passes.py` | G4, répétition multinet déterministe de G3.5 |
| `gloss.py` | CLI autonome, sélection et sortie compatibles KRT |
| `kicad_krt_gloss/board_adapter.py` | Adaptateur `pcbnew` entre le PCB vivant et les types KRT |
| `kicad_krt_gloss/gloss_visualization.py` | Couche User libre et rendu final avant/après |

## Validation et traçabilité

Chaque étape donne lieu à une sortie testable, puis à un commit et un tag du
même nom. Les rapports historiques sont classés dans `docs/reports/`. Les
tests ciblés vérifient les transformations, les invariants, la désactivation
des options, le budget et l'absence de second smooth dans l'entrée post-smooth.
