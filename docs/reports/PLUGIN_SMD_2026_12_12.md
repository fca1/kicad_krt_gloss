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
