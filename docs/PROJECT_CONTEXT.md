# Smooth Gloss KRT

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
