# Track Gloss V2 pour KiCad 10

Recette du 10 décembre 2026 avec KiCad 10.0.8 Windows, le plugin natif 2.0.0 et le binaire Windows officiel de KRT 0.24.2. La branche de départ du dépôt autonome est `main`, commit `d00651a`. Le moteur V2 produit ses propres propositions. Le dialogue, les objets KRT, les contrôles de clearance, les certificats de corridor et les contrôles de connectivité proviennent de l’intégration existante.

## Finition observée

Sur Chart Plotter HAT, la diagonale du net reliant R2 à U5 arrivait directement dans le pad 1 de R2. La V2 place cette diagonale entre les deux approches rectilignes. Les deux pads gardent leur point de connexion. Sur ce net, la somme des longueurs est identique. Un coude supplémentaire permet de desservir les deux pads dans leur axe.

![Comparaison géométrique de la connexion R2–U5](V2_CHART_R2.png)

Le classement examine les retours, les angles brusques, les entrées de pads, les changements de direction, la marge au voisinage des pads de la même empreinte et la longueur. La direction d’une entrée devient significative sur la portion visible à l’extérieur du cuivre du pad. Une amélioration d’entrée peut consommer un supplément de longueur plafonné par la demi-petite dimension du pad concerné. Dans le cas de deux terminaisons, le plafond du tronçon utilise la plus grande des deux demi-petites dimensions. Ce choix est propre à la V2.

Les positions proviennent des extrémités, des dimensions de pads et des intersections de directions octolinéaires. Une portion entière bloquée peut être divisée à un coude existant. Cette famille bornée et le budget de recherche limitent les améliorations accessibles. L’optimum global de la carte demeure inconnu.

## Résultats sur les cinq cartes PACK0

Grille 0,1 mm, budget de recherche 20 s, vias mobiles, une passe supplémentaire autorisée et corridor désactivé. Mesure unique par carte avec le moteur du paquet préparé. Le temps total va de l’appel au moteur à la publication du fichier, hors import initial. Le DRC inclut la préparation des copies, le remplissage et, si nécessaire, le retrait de nets dont une modification introduit un constat nouveau ou modifié.

| Carte | Nets visités / admissibles | Segments en moins | Cuivre gagné | Recherche | Certification KRT finale | DRC et préparation | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Micro DMM | 29 / 29 | 6 | 0,82 mm | 0,12 s | 0,09 s | 1,53 s | 1,75 s |
| Chart Plotter HAT | 63 / 63 | 38 | 14,27 mm | 0,53 s | 0,52 s | 2,29 s | 3,36 s |
| Environment Sensor | 52 / 52 | 74 | 9,13 mm | 3,34 s | 0,53 s | 2,63 s | 6,52 s |
| Azukar FPGA | 100 / 142 | 27 | 8,03 mm | 20,18 s | 5,83 s | 2,26 s | 28,31 s |
| Tildagon Base | 164 / 164 | 217 | 12,48 mm | 10,72 s | 1,72 s | 12,02 s | 24,49 s |

La recherche contrôle le budget entre opérations. Un contrôle géométrique en cours peut franchir l’échéance. Sur Azukar, 42 nets admissibles restent inexplorés. La validation finale continue après l’échéance. Ces mesures décrivent cette machine et ce passage.

Chaque fichier publié a subi un second DRC indépendant avec `kicad-cli pcb drc --refill-zones --all-track-errors --severity-all --format json`. La comparaison conserve les positions, descriptions, sévérités et multiplicités, en ignorant les UUID des objets remplacés. Aucune des cinq cartes n’ajoute de constat. Elles conservent leurs défauts initiaux. Les cinq cartes source correspondent aux SHA-256 du manifeste. [Manifeste](../PACK0.json) · [Mesures, constats et empreintes des fichiers](data/v2_pack0_kicad10.json).

## Dialogue et périmètre de validation

97 tests ciblés passent. Cinq essais du paquet préparé avec le Python et le dialogue wx de KiCad 10.0.8 passent sur une carte détachée. Ils couvrent une branche, plusieurs branches, le net entier, les branches désactivées et la promotion d’une sélection complète. Ils vérifient également Ajouter / Remplacer / Effacer, le filtre, le surlignage, les colonnes, l’overlay et la conservation des objets hors sélection. Un clic sur la barre d’outils dans un éditeur utilisateur ouvert ne fait pas partie de cette recette.

Le paquet de cette recette se trouve dans `dist/v2-kicad10/unpacked/plugins`. Les comparaisons avant/après, les fichiers de carte publiés et les journaux de la campagne locale se trouvent dans `.build/v2-pack0`. La commande de préparation est `python package_pcm.py --stage-only --output-dir DESTINATION` avec une destination neuve.

## Campagne du 10 décembre 2026 sur les contraintes de finition

La condition d’admissibilité est vérifiée séparément à chaque extrémité de tronçon ou de branche de jonction reconnue comme pad SMD allongé, lorsque l’option d’approche est active. La mesure est le sinus de l’angle aigu entre le grand axe du pad et le premier segment sortant de son cuivre. Aucun mouvement accepté ne peut augmenter cette mesure à une extrémité évaluée (tolérance numérique de 1e-9). Un segment entièrement intérieur au pad ne fournit pas de tangente visible. Les positions proposées restent celles de la famille octolinéaire bornée décrite plus haut.

Les positions de vias mobiles sont filtrées par les ouvertures de pâte sur les faces atteintes par le via. Le moteur indexe les boîtes englobantes fixes, puis utilise la pénétration et la protection effective de KRT. Un recouvrement supérieur au seuil numérique KRT de 1 nm exige que le remplissage et le capotage soient déclarés. Cette contrainte physique s’applique indépendamment du net de l’ouverture.

Comparaison au moteur de `4f75fc9`. Quatre cartes KRT moyennes et quatre complexes. Même configuration que PACK0, tous les nets routés admissibles, temps moteur G5 inclus, hors chargement et DRC KiCad. Une exécution chronométrée par carte et version. L’audit indépendant suit les connexions univoques depuis le centre des pads, y compris les segments cachés dans leur cuivre.

| Carte du corpus KRT | Sorties comparables | Sorties redressées | Coudes retirés avant → après | Temps moteur avant → après (s) |
|---|---:|---:|---:|---:|
| set22/esp32s3_m2_som | 134 | 1 | 34 → 31 | 0.741 → 0.711 |
| set22/reaction_wheel_foc | 94 | 1 | 18 → 16 | 0.662 → 0.635 |
| set24/pocat_comms | 94 | 0 | 35 → 30 | 0.861 → 0.856 |
| set26/framos_csi_adapter | 50 | 0 | 77 → 77 | 0.63 → 0.646 |
| set22/crazyflie_fpga_deck | 131 | 3 | 23 → 23 | 1.03 → 1.054 |
| set23/mgh80_z80_sbc | 0 | 0 | 210 → 210 | 3.726 → 3.712 |
| set26/ict_baseboard | 331 | 15 | 105 → 86 | 2.463 → 2.142 |
| set27/gmsl_deserializer | 161 | 1 | 96 → 95 | 9.488 → 7.843 |

Les huit résultats passent G5. Parmi les 995 sorties comparables, aucune sortie initialement axiale ne perd son alignement. La MGH80 ne contribue pas à la mesure des sorties SMD. Les deux nouveaux vias sous pâte précédemment observés sur Crazyflie disparaissent, vias mobiles activés. Les huit cartes sources ont conservé leur empreinte.

Lors du passage distinct par la commande de publication, KiCad 10.0.8 valide Framos, Crazyflie, MGH80, ICT et GMSL après vérification différentielle et retrait éventuel des nets refusés. Trois sorties sont refusées. Le rejeu de la V2 précédente refuse les mêmes cartes. PoCat présente une connexion manquante, Reaction Wheel un thermique incomplet. Pour ESP32, le dernier contrôle rapporte huit constats nouveaux ou modifiés contre trois lors du rejeu précédent, avec une clearance de sérigraphie parmi les constats. Le décompte peut varier entre exécutions. Aucune conclusion de fabrication ne peut être tirée pour ces trois sorties. La campagne mesure les propositions du moteur et la certification des sorties séparément.
