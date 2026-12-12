# Finition SMD dans le plugin KiCad 10.0.8

Recette du 12 décembre 2026 sur les huit cartes de la campagne initiale. Chaque ligne compare la V1 enrichie seule à la même action avec finition. Les gains sont mesurés sur le cuivre enregistré par KiCad.

| Carte | Entrées améliorées | Dont axiales | Longueur gagnée (mm) | Coudes supprimés | V1 (s) | V1 + SMD (s) |
|---|---:|---:|---:|---:|---:|---:|
| esp32s3_m2_som | 2 | 2 | 0,0000 | 0 | 12,28 | 19,03 |
| reaction_wheel_foc | 0 | 0 | 0,0000 | 0 | 6,03 | 6,53 |
| pocat_comms | 1 | 0 | 0,0000 | 0 | 26,82 | 31,72 |
| framos_csi_adapter | 0 | 0 | 0,0000 | 0 | 23,51 | 26,08 |
| crazyflie_fpga_deck | 1 | 1 | 0,0000 | 0 | 17,72 | 23,70 |
| mgh80_z80_sbc | 0 | 0 | 0,0000 | 0 | 24,79 | 24,61 |
| ict_baseboard | 9 | 9 | 0,0000 | 0 | 27,05 | 37,99 |
| gmsl_deserializer | 5 | 2 | 9,6233 | 26 | 27,97 | 43,47 |
| **Total** | 18 | 14 | 9,6233 | 26 | 166,18 | 213,12 |

Surcoût mesuré sur les huit cartes : 46,94 s (+28,2 %). Une exécution chronométrée par variante et par carte, séquentiellement, dans un ordre alterné. La mesure commence à l’entrée du traitement de l’action, carte déjà ouverte, et inclut lecture du cuivre, recherche, DRC et application. L’affichage de la boîte de dialogue et le rafraîchissement graphique sont exclus.

## Contrôles

Les huit cartes complètes ont été chargées dans le moteur natif de KiCad avec leurs règles de projet. La référence géométrique de chaque carte est la sortie V1 effectivement retenue après DRC. La longueur totale de piste et les coudes sont comparés sur les cartes sérialisées. L’angle SMD est celui du premier segment sortant de la pastille, par rapport à son grand axe. Le contrôle porte sur les entrées mesurables des pastilles SMD rectangulaires, rectangulaires arrondies ou ovales de dimensions inégales. Aucune entrée mesurée n’a disparu ni empiré.

Les huit sorties passent un DRC différentiel indépendant par rapport à la carte native initiale, avec remplissage des zones. Lorsqu’une finition est retenue, le plugin vérifie aussi son DRC par rapport à la V1. La carte FRAMOS conserve sa V1 après rejet du candidat par le contrôle géométrique. Reaction Wheel et MGH80 conservent leur V1 faute de candidat certifié.

L’entrée de menu installée **KiCad KRT Gloss - V1 + SMD** a été déclenchée dans le véritable éditeur sur une copie de Bertin. Sur la branche sélectionnée de JTAG_TDO3, la V1 économise 3,1249 mm et la finition conserve ce résultat. Un essai natif sur cette branche vérifie également la conservation des identifiants des pistes hors sélection.

109 tests ciblés réussis. Quatre échecs de tests de présentation, de dialogue et de source CLI sont également reproductibles sur la référence ed5c5c6.

La documentation IPC indexée (collection git_kicad_krt_gloss, main d00651a, docs/IPC.md) a servi de référence historique. Les résultats ci-dessus proviennent du plugin natif installé et de KiCad 10.0.8.

## Comparaison directe de la 0.1.6 initiale et de la V2 intégrée

Les seize traitements portent sur les huit cartes entières. Chaque variante repart de la même source vérifiée par SHA-256, avec les fichiers projet et règles associés. Le moteur initial est celui du paquet publié 0.1.6 (d00651a). La nouvelle V2 est l’action intégrée 90261fb. Chaque moteur tourne dans un processus distinct, sous KiCad 10.0.8 et KRT 0.24.2. L’entrée native, les règles, la sélection de tous les nets routés, la grille de 0,1 mm, le budget de recherche de 20 s, les vias mobiles, le corridor désactivé et la passe G4 supplémentaire sont communs. Chaque moteur conserve sa gestion historique du budget et ses contrôles internes.

Le temps mural commence carte ouverte, avant l’import du cuivre, et comprend moteur, contrôles internes, application, sauvegarde et DRC différentiel indépendant sur la sortie. Les cartes sont traitées successivement, en alternant la variante qui commence. Un seul passage chronométré par variante et carte. Le chargement initial, le démarrage du processus, le recomptage des métriques et l’affichage sont exclus. Le supplément de DRC indépendant est inclus dans les deux colonnes de temps de cette campagne.

Le DRC final compare la sortie à un instantané natif de la source avec les mêmes règles et le remplissage des zones. Pour les gains retenus, une proposition refusée laisse la source comme référence (gain nul) et son temps reste compté. Les valeurs brutes ci-dessous permettent aussi d’examiner la géométrie effectivement proposée par chaque moteur.

| Résultats sur huit cartes | Longueur retirée (mm) | Coudes retirés | PAD améliorés | PAD dégradés | Devenus axiaux | Entrées devenues non mesurables | Temps total (s) | Sorties acceptées |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.1.6, propositions brutes | 748,80 | 852 | 15 | 67 | 2 | 5 | 154,36 | 2/8 |
| 0.1.6, gains retenus | 294,84 | 307 | 9 | 39 | 1 | 0 | 154,36 | 2/8 |
| V2 intégrée, propositions brutes | 653,75 | 636 | 45 | 0 | 19 | 0 | 212,80 | 8/8 |
| V2 intégrée, gains retenus | 653,75 | 636 | 45 | 0 | 19 | 0 | 212,80 | 8/8 |

La V2 livre des modifications acceptées sur les huit cartes. La 0.1.6 en livre sur Framos et ICT, où elle retire davantage de longueur et de coudes, avec 39 angles PAD dégradés au total. Cinq autres propositions échouent au DRC externe. Sur GMSL, la 0.1.6 abandonne pendant G3.5 après détection d’une régression de connectivité sur le net 4. Le DRC externe accepte la carte source conservée.

### Détail des propositions avant décision du DRC

Chaque cellule donne la 0.1.6 puis la nouvelle V2. Les angles mesurables sont évalués sur le premier segment sortant des pastilles SMD allongées, selon la même méthode dans les deux cas.

| Carte | Longueur retirée (mm) | Coudes retirés | PAD améliorés | PAD dégradés | Temps DRC compris (s) | Décision sur les modifications |
|---|---:|---:|---:|---:|---:|---|
| esp32s3_m2_som | 26,22 / 15,15 | 55 / 42 | 1 / 7 | 15 / 0 | 8,34 / 21,86 | refusé / accepté |
| reaction_wheel_foc | 39,08 / 27,10 | 41 / 37 | 2 / 2 | 5 / 0 | 5,16 / 7,83 | refusé / accepté |
| pocat_comms | 18,07 / 13,31 | 38 / 37 | 1 / 3 | 4 / 0 | 6,27 / 32,81 | refusé / accepté |
| framos_csi_adapter | 33,83 / 25,64 | 124 / 35 | 1 / 0 | 2 / 0 | 48,73 / 27,51 | accepté / accepté |
| crazyflie_fpga_deck | 33,53 / 17,94 | 52 / 30 | 2 / 5 | 4 / 0 | 10,36 / 24,66 | refusé / accepté |
| mgh80_z80_sbc | 337,06 / 290,08 | 359 / 216 | 0 / 0 | 0 / 0 | 37,87 / 26,66 | refusé / accepté |
| ict_baseboard | 261,01 / 249,20 | 183 / 165 | 8 / 20 | 37 / 0 | 21,36 / 30,94 | accepté / accepté |
| gmsl_deserializer | 0,00 / 15,33 | 0 / 74 | 0 / 8 | 0 / 0 | 16,28 / 40,53 | refusé / accepté |

### Motifs des refus

- esp32s3_m2_som, 0.1.6 — KiCad DRC rejected 1 new or changed findings: Clearance violation (rule 'Pad to Track clearance)' clearance 0.2000 mm; actual 0.1500 mm).
- reaction_wheel_foc, 0.1.6 — KiCad DRC rejected 6 new or changed findings: Thermal relief connection to zone incomplete (layer F.Cu; zone min spoke count 2; actual 1).
- pocat_comms, 0.1.6 — KiCad DRC rejected 2 new or changed findings: Missing connection between items.
- crazyflie_fpga_deck, 0.1.6 — KiCad DRC rejected 13 new or changed findings: Hole clearance violation (board setup constraints hole clearance 0.2000 mm; actual 0.1500 mm).
- mgh80_z80_sbc, 0.1.6 — KiCad DRC rejected 1 new or changed findings: Via is not connected or connected on only one layer.
- gmsl_deserializer, 0.1.6 — arrêt interne en G3.5, régression de connectivité sur le net 4, aucun changement appliqué.

Les [mesures des seize sorties](data/paired_016_native_20261212.json) consignent les empreintes, les longueurs et les coudes avant/après, les angles modifiés, les entrées perdues, les temps de traitement et de DRC externe et le verdict. La distinction entre validation interne et DRC natif est documentée dans la [revue KRT consultée dans le RAG, lignes 60 à 69](../../dgloss/GLOSS_KRT_RULES_REVIEW.md#L60), main d00651a.
