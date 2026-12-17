# test_rules2 — 17 décembre 2026

La [publication V5.9.0](2026-12-17-v590.md) reprend les trois étapes
ci-dessous. Les mentions d’absence de déploiement décrivent les étapes
expérimentales au moment où elles ont été réalisées.

## Optimisation 3 — Fusions après G3.5

Le calcul final ignore les nets sans proposition à G3.5 dont les entrées KRT
sont inchangées. Un déplacement de via, un changement de sélection ou de
segment, même sur une autre couche, réactive le net entier. Les fusions
proposées, acceptées ou refusées, restent à vérifier.
[Mesures sur dix cartes](../reports/TEMPS_TEST_RULES2_2026_12_17.md).

## Optimisation 2 — Filtrage des raccords CMS

Une sortie visible unique ne peut s'améliorer que si son segment est remplacé.
La recherche CMS identifie ces segments à chaque changement du cuivre et
écarte les autres chaînes avant génération. Elle vérifie le gain angulaire
avant de noter le trajet et réutilise les mesures sur le même état du net.

## Optimisation 1 — Préparation des fusions pendant le DRC CMS

Le calcul KRT anticipé appartient au seul résultat CMS qui l’a produit.
Un refus ou un nouveau centrage l’invalide. La validation native de la fusion
reste obligatoire. Le graphe KRT du cuivre fusionné est partagé entre les
deux contrôles successifs et le résultat du centrage conserve son certificat.
Sur Arctyx Nano en intra, premier essai isolé en 21,77 s avec la même
empreinte des pistes et vias que `22fd09f`.

## Troisième étape — Chargement de l’accélérateur Windows

Après le plantage signalé sur une sélection unitaire, le rapport de KiCad
a permis de situer la faute dans l’initialisation de PyO3. Le changement de
liaison conserve la géométrie du moteur. Le [rapport](../reports/NATIVE_WINDOWS_2026_12_17.md)
documente les tests sur la même branche de piste sous Windows et Linux.

## Deuxième étape — Simplification finale

G3.5 précédait les derniers raccords CMS. La recherche d’arcs écartait les
segments produits pendant le clic. Les deux opérations lisent désormais le
cuivre après centrage. Les arcs importés et leurs raccords restent fixes.
La [vérification sur six sorties et un témoin KiCad](../reports/FUSIONS_TEST_RULES2_2026_12_17.md)
complète les tests de la première étape avec `test_final_geometry.py`,
`test_geometric_search.py`, `test_gloss_v340.py`, `test_gloss_v341.py`,
`test_gloss_v342.py` et `test_package_staging.py`. Les 316 tests passent
avec le même moteur Python. Aucun changement de KRT ni déploiement.

## Première étape — Arrivées CMS

La demande porte sur les seules arrivées CMS, sur une branche neuve issue
de V5.8.0. Aucun déploiement, aucune modification de KRT ou de test_rules.

Le cas ciblé a d’abord échoué avec zéro arrivée alignée. La finition écartait
les droites, plafonnait la longueur ajoutée et refusait la hausse du nombre
de coudes lors de la recherche et de la relecture KiCad. La branche juge
l’angle visible du raccord concerné. Le contrôle final exige toujours un gain
mesurable, sans perte ni dégradation d’arrivée.

Les 227 tests ont été exécutés avec la géométrie Python et le KRT du banc.
Le sous-module seul ne contenait pas le binaire Windows requis. La tentative
d’import de l’accélérateur facultatif a échoué avant les mesures. Les deux
versions utilisent le même environnement de test hors éditeur.

Le [rapport](../reports/TEST_RULES2_2026_12_17.md) distingue les 40 essais
du panel, les six répétitions et le diagnostic des finitions sur le même
cuivre. Les répétitions ne remplacent aucun résultat de la série principale.

Fichiers des tests ciblés

```text
tests/test_finish_v2.py
tests/test_finish_thermals.py
tests/test_gloss_v331.py
tests/test_gloss_v332.py
tests/test_track_centering.py
tests/test_global_convergence.py
tests/test_gloss_optimisations.py
tests/test_gloss_v31.py
tests/test_gloss_v32.py
tests/test_gloss_v33.py
tests/test_joint_gloss.py
tests/test_spatial_clearance_filters.py
```
