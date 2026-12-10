# KiCad 10.0.8 — certification différentielle sur huit cartes

Campagne locale du 10 décembre 2026. La V2 de référence est `5c094e3`. La comparaison historique de la sérigraphie utilise aussi `4f75fc9`. Les huit cartes viennent des jeux de stress KRT 22, 23, 24, 26 et 27. Pour chaque version, la commande est `python gloss.py ENTREE SORTIE --grid-step 0.1 --budget-seconds 20 --json-out MESURES`, avec les réglages par défaut pour les autres options. Les processus sont distincts et les versions alternent en première position. Une mesure par version et par carte. Les temps commencent après import et préparation des règles. Ils incluent le moteur de gloss, G5, la préparation des copies, le DRC natif avec remplissage des zones et la décision finale. Pour une sortie refusée, le temps s'arrête au refus. Un deuxième appel indépendant au DRC natif compare ensuite chaque fichier écrit à sa source et se situe hors chronométrage.

| Carte | Sortie précédente | Total précédent (s) | Total révisé (s) | Moteur révisé (s) | DRC et préparation (s) | Nets améliorés retenus |
|---|---|---:|---:|---:|---:|---:|
| Crazyflie FPGA Deck | validée | 5,66 | 5,62 | 1,04 | 4,56 | 16 |
| ESP32-S3 M.2 | refusée | 5,94 | 6,05 | 0,69 | 5,33 | 18 |
| Framos CSI | validée | 2,51 | 2,48 | 0,63 | 1,82 | 17 |
| GMSL Deserializer | validée | 11,27 | 10,48 | 7,64 | 2,82 | 58 |
| ICT Baseboard | validée | 5,11 | 5,14 | 2,45 | 2,66 | 67 |
| MGH80 Z80 SBC | validée | 6,49 | 6,46 | 4,26 | 2,15 | 58 |
| PoCat Comms | refusée | 2,61 | 2,58 | 0,85 | 1,71 | 21 |
| Reaction Wheel FOC | refusée | 4,06 | 12,54 | 0,61 | 11,91 | 12 |

Bilan des publications validées : 5/8 puis 8/8. Temps cumulés : 43,65 puis 51,34 s, dont 18,22 puis 18,18 s de moteur. Les huit sorties révisées conservent 267 nets améliorés. Les huit fichiers source ont conservé leur SHA-256. [Mesures individuelles, journaux de décision et empreintes](data/v2_native_drc_eight.json).

## ESP32-S3 M.2

Le rejeu reproduit les trois différences de `4f75fc9` sur les pads 15, 19 et 23 de U3, puis les huit de `5c094e3` sur les pads 15–18, 21, 24, 27 et 28. Les deux ensembles ont le pad 15 en commun. Le DRC de référence et les DRC des candidats comptent chacun 196 constats de type `silk_overlap` sur le rejeu de `5c094e3`. Pour le même texte « ESP32 S3 » et le même pad 27, le rapport donne successivement 0,1025 et 0,0525 mm, sous le même seuil de 0,1500 mm. Le texte, le pad et son empreinte sont identiques dans les fichiers. L'ancien comparateur intégrait le champ numérique de la description dans l'identité de chaque constat. Le mécanisme interne de KiCad qui détermine la distance rapportée n'a pas été établi.

Le premier candidat présente aussi une infraction réelle de 0,1773 mm pour 0,2000 mm requis entre la piste `/SPICLK_N` et le via `/FLASH_QSPI_DO`. Restaurer le cuivre de `/SPICLK_N` supprime cette infraction. Le deuxième contrôle sur le fichier écrit retrouve huit variations numériques de sérigraphie et confirme, paire par paire, les huit équivalences.

## PoCat Comms

La référence compte neuf connexions manquantes et le candidat également. Pour `P/L_POWER_OBC`, une extrémité reste la piste de 3,185 mm sur B.Cu. KiCad décrit l'autre par la piste de 0,010 mm sur In2.Cu ou par le via à (85,340 ; 61,497) mm. L'API native rattache ces deux objets au même îlot de neuf objets dans les deux copies. Les identifiants des témoins, des pads et des vias examinés permettent de distinguer les deux îlots. Le deuxième DRC sur la sortie écrite reproduit ce changement de représentant. Les neuf ouvertures préexistantes restent signalées.

## Reaction Wheel FOC

Le candidat ajoute un quatrième constat de thermique insuffisant. Il concerne le pad GND `C11.2`, où KiCad trouve une branche pour deux requises sur F.Cu. Le retrait des modifications GND laisse le constat intact. L'expérience contrôlée qui restaure uniquement `+3.3V` le supprime et conserve douze nets améliorés. La diagonale modifiée de `+3.3V` passe à 1,153 mm du centre du pad, contre au moins 1,875 mm pour les anciennes pistes modifiées de ce net. Ces distances centre-à-axe localisent le changement ; la preuve fonctionnelle est le remplissage et le DRC après retrait isolé.

## Règles de certification

La comparaison stricte s'applique d'abord. Une variation de distance de sérigraphie exige une correspondance univoque en multiplicité pour la même paire d'objets fixes, avec les mêmes identifiants, positions, gravité, règle et seuil. Le contenu complet de chaque enregistrement propriétaire, empreinte comprise, doit être identique. Pour une connexion manquante, l'équivalence exige des objets témoins fixes et les mêmes deux îlots prouvés par KiCad sur les deux cartes. Cette preuve est limitée aux nets dépourvus de zone. Faute de preuve, le constat reste à résoudre.

Si retirer les modifications des nets cités par KiCad échoue, l'algorithme teste des moitiés complémentaires de l'ensemble des nets modifiés, en repartant de la proposition originale. Il réduit un ensemble de retraits certifié jusqu'à isoler une cause ou jusqu'à ce qu'aucune moitié ne suffise. Chaque proposition retenue passe le DRC complet. La profondeur est logarithmique ; cette recherche ne garantit pas de conserver le maximum de nets lorsque plusieurs causes interagissent. Les journaux distinguent à chaque essai les différences brutes, les équivalences démontrées et les constats non résolus. Sur Reaction Wheel, sept comparaisons expliquent la durée totale de 12,54 s.
