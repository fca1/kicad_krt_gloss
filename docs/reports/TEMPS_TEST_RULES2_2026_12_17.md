# Temps réel et identité du cuivre sur test_rules2

Le 17 décembre 2026, sur dix cartes dans les deux modes de centrage,
le temps varie de **−0,08 % en médiane et +0,73 % en cumul** par rapport
à `22fd09f`. Les 20 exécutions de chaque version cumulent respectivement
1 594,39 s et 1 605,99 s. Aucun gain global net ne se dégage.

**18 sorties sur 20 sont strictement identiques.** Sur ces 18 paires,
le temps cumulé baisse de 0,27 %. Les deux autres concernent Pocat Comms.
Aucune paire n’a été remplacée ou retirée du bilan général.

## Arctyx Nano en usage individuel

Après la fin des autres travaux du banc, quatre essais consécutifs
en centrage intra-composant ont donné 22,57 s avant, 21,12 et 21,07 s
après, puis 22,45 s avant. La médiane passe de **22,51 à 21,09 s**
(−6,29 %). Les quatre cuivres sont identiques. Une première série
exploratoire a chevauché le démarrage du banc parallèle. Elle est exclue
de cette mesure isolée. La valeur de 26,96 s relevée précédemment pour
`22fd09f` ne sert pas au calcul du gain de cette série.

Le contrôle sur une entrée commune a ramené le nombre de nets réexaminés
pour la fusion de 95 à 45. Les deux versions ont proposé les mêmes raccords
CMS et les mêmes fusions. Les 12 arrivées améliorées et les 5 jonctions
supprimées sont conservées.

## Pocat Comms

La première proposition G5 indique le même gain de longueur dans les
deux versions. Le premier cycle **après validation native**, avant la
finition CMS, diffère déjà. En intra, le gain passe de 16,9132 à 16,6046 mm.
En général, il passe de 17,2679 à 16,4394 mm. Les nets encore en jeu au
cycle suivant passent respectivement de 61 à 62 et de 64 à 62.

Le DRC a refusé la finition CMS et le dernier centrage de la référence.
Les deux versions ont écarté la fusion finale après le DRC. Les fichiers
sauvegardés diffèrent sur les segments, les vias et les zones. La version
optimisée a 1,70 mm et 3 coudes de plus en intra, 2,22 mm et 5 coudes de
plus en général. Les résultats restent connectés.

Les deux sorties de référence `22fd09f` de Pocat diffèrent aussi des
sorties historiques du **même commit**. Le même phénomène apparaît sur
Ember HE en mode général, où les deux nouvelles exécutions sont identiques.
Ces observations établissent une variabilité entre exécutions.

Pour isoler la finition, les deux algorithmes ont ensuite reçu le même
état en entrée de chaque phase, dans un même processus, avec deux
validations natives indépendantes. Les signatures des propositions CMS
et de fusion sont identiques dans les deux modes. En intra, la fusion
réexamine 18 nets sur 65. En général, elle en réexamine 16 sur 62.

En mode général, la même géométrie CMS a été acceptée pour la référence
et refusée pour la version optimisée lors de ce contrôle. Le contrôle
natif a signalé une liaison manquante sur `P/L_POWER_OBC`. Le sens du
refus est inversé par rapport au banc. Cette comparaison démontre que
la décision DRC peut différer pour le même cuivre proposé. Elle ne
détermine pas l'origine exacte de cette variation. Aucune protection
DRC n’a été relâchée.

## Mesures appariées sous charge

I désigne le centrage intra-composant et G le centrage général.
La variation vaut le temps après divisé par le temps avant, moins un.

| Carte | Mode | Avant (s) | Après (s) | Variation (%) | Cuivre identique |
|---|---|---:|---:|---:|---|
| arctyx_nano | I | 27,64 | 25,35 | -8,28 | oui |
| arctyx_nano | G | 32,95 | 32,69 | -0,78 | oui |
| bancouver40 | I | 80,91 | 80,79 | -0,15 | oui |
| bancouver40 | G | 81,45 | 81,40 | -0,06 | oui |
| eez_aux_ps | I | 39,34 | 39,41 | 0,16 | oui |
| eez_aux_ps | G | 38,22 | 38,11 | -0,27 | oui |
| ember_he | I | 141,19 | 140,78 | -0,29 | oui |
| ember_he | G | 142,10 | 142,11 | 0,01 | oui |
| hifi_dsp_board | I | 61,16 | 61,41 | 0,41 | oui |
| hifi_dsp_board | G | 69,70 | 69,97 | 0,38 | oui |
| ice4pi | I | 172,33 | 172,35 | 0,01 | oui |
| ice4pi | G | 161,07 | 161,02 | -0,03 | oui |
| icev_wireless | I | 30,46 | 30,42 | -0,14 | oui |
| icev_wireless | G | 31,45 | 31,23 | -0,69 | oui |
| nascom_eprom_80bus | I | 61,90 | 61,85 | -0,08 | oui |
| nascom_eprom_80bus | G | 63,68 | 63,62 | -0,09 | oui |
| om_flexgrid_rigid | I | 26,79 | 26,54 | -0,93 | oui |
| om_flexgrid_rigid | G | 27,17 | 26,91 | -0,96 | oui |
| pocat_comms | I | 144,66 | 152,37 | 5,33 | non |
| pocat_comms | G | 160,23 | 167,65 | 4,64 | non |

## Protocole et vérifications

- Même [panel de dix cartes](TEST_RULES2_2026_12_17.md), fichiers PCB et projet vérifiés par SHA-256, même sélection et mêmes options. Grille de 0,1 mm, vias mobiles, répétition active, seuil nul, garde de 24 h. Essais sur copies sous KiCad 10.0.8 Windows, [accélérateur MSVC](NATIVE_WINDOWS_2026_12_17.md) chargé et vérifié pour chaque exécution.
- Jusqu’à trois paires simultanées. Le temps réel inclut la sélection, la recherche, les contrôles natifs et l’application. L’ouverture, l’écriture finale et l’audit externe sont hors chronomètre. Le cumul additionne les temps individuels.
- Comparaison après relecture KiCad au nanomètre des segments, arcs et vias, avec net, couches, largeur, perçage, coordonnées et point milieu des arcs. Seconde comparaison des blocs sérialisés, y compris les empreintes, les zones et le dessin cuivre, indépendamment de l’ordre des objets et de leurs UUID.
- Connectivité et liaisons manquantes conservées sur les 40 sorties. 36 contrôles DRC externes passent directement. Pour les quatre sorties EEZ Aux PS, le rapport reproduit exactement celui d’une sauvegarde KiCad sans Gloss. Le contrôle porte sur les sorties retenues, sans garantie de convergence.
- La [référence historique indexée](https://github.com/fca1/kicad_krt_gloss/blob/e45ad1b98f45847b6416b56c55100ed516554c56/docs/PROJECT_CONTEXT.md#L45-L69) décrit les limites du partage de certificats. Les mesures proviennent du code et des fichiers locaux de `test_rules2`.
