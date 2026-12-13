# Smooth Gloss KRT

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
