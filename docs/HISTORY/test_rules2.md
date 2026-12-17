# test_rules2 — 17 décembre 2026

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
