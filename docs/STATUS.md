# État au 22 décembre 2026

## 22 décembre 2026 — V5.9.3

La V5.9.3 corrige le défaut du dialogue. Les 1 223 tests Windows et les essais graphiques Windows et Linux passent. Voir le [bilan de validation](HISTORY/2026-12-22-v593.md).

## 22 décembre 2026 — Contrôle graphique sous Linux

Le paquet V5.9.2 échoue à l’ouverture du dialogue sous Linux. L’import échoue également sur la copie Windows. Voir le [diagnostic et le témoin](HISTORY/2026-12-22-linux-gui592.md).

## 22 décembre 2026 — Installation locale de la V5.9.2

La V5.9.2 remplace la V5.9.0 dans le profil KiCad 10.0. Les 350 fichiers et les préférences ont été vérifiés. Une nouvelle instance isolée de PCB Editor 10.0.8 a enregistré l’action. Les éditeurs déjà ouverts doivent être redémarrés après sauvegarde.

## 22 décembre 2026 — V5.9.2 sur test_rules2

La V5.9.2 intègre E. Les 1 222 tests Windows passent. Les six binaires préparés concordent avec ceux du banc. Le [bilan des tests](HISTORY/2026-12-22-v592.md) précise les limites de reproductibilité. Aucune installation locale ni archive ZIP.

## 22 décembre 2026 — Deuxième recherche de gain sur la V5.9.1

La [campagne sur la V5.9.1](reports/PERFORMANCE_591_2026_12_22.md) est close. La meilleure durée cumulée avec les UUID natifs atteint 827,44 s contre 897,94 s, soit 7,85 % de baisse. Aucun changement de version ou déploiement.

## 22 décembre 2026 — V5.9.1 sur test_rules2

La [V5.9.1](V5.9.md) garde le statut de test. Les 1 218 tests passent sous Windows. Les quatre binaires KRT 0.24.19 ont été vérifiés dans la copie d’installation. La non-régression complète reste ouverte sur Pocat Comms. Aucun déploiement local.

## 22 décembre 2026 — Mesure locale de la V5.9.0

La [candidate locale](reports/PERFORMANCE_590_2026_12_22.md) avec KRT 0.24.19 réduit de 33,16 % le temps cumulé sur 20 cas. Connectivité inchangée partout, cuivre identique sur 18 cas. La comparaison DRC reste défavorable sur Pocat Comms en intra. Aucun déploiement.

## V5.9.0 — publication de test_rules2

Le [guide](V5.9.md), le module de version, les métadonnées et le préparateur
du paquet portent le numéro 5.9.0. La version garde le statut de test.
Le moteur correspond à `0537f91` et KRT à `6267193` (0.24.18).
La [demande et sa correction](HISTORY/2026-12-17-v590.md) portent sur
la version, la documentation, le push et le déploiement Windows.

Vérifier la cible du tag et la branche distante avec `git ls-remote`.
Pour le poste local, rapprocher le commit et les empreintes des fichiers
du manifeste de déploiement conservé avec la sauvegarde. Dans l’éditeur,
l’essai interactif d’Undo et Redo après redémarrage reste à confirmer.
Le point technique ouvert est la variabilité des décisions de validation
sur Pocat Comms. Relever les témoins DRC sur la même proposition sérialisée.

## 17 décembre 2026 — test_rules2

Les [trois optimisations de finition](reports/TEMPS_TEST_RULES2_2026_12_17.md)
passent 378 tests. Sur Arctyx Nano isolée, le temps baisse de 6,3 %.
Sur dix cartes, la variation médiane est de −0,1 %. L’identité stricte
est vérifiée sur 18 sorties sur 20. Sur Pocat Comms, les propositions
sont identiques à entrée commune mais les décisions DRC varient.

Le [correctif Windows](reports/NATIVE_WINDOWS_2026_12_17.md) passe 374 tests,
40 chargements Windows et trois sélections unitaires par système sur copies.
Le contrôle de liaison détecte l’ancien binaire. Linux conserve son extension.

La [passe finale](reports/FUSIONS_TEST_RULES2_2026_12_17.md) supprime les 30
coupures ciblées et 16 autres sur six sorties. Cuivre identique au nanomètre,
1 012 arrivées CMS inchangées, mêmes constats DRC. Le témoin KiCad produit
un arc tangent et conserve les deux arcs adjacents. 316 tests réussis.
Avant reconstruction MSVC, le banc natif sur dix cartes mesurait un surcoût
médian de 6,6 % par paire face à V5.8.0, sous charge.

Les 40 sorties du [banc CMS](reports/TEST_RULES2_2026_12_17.md) sont exploitables.
Sur les deux modes cumulés, 260 arrivées mieux alignées que V5.8.0,
aucune dégradée, 313 coudes de plus. Surcoût médian de 4,7 % sous charge,
avec le moteur Python. Aucun déploiement.

## 16 décembre 2026 — Gloss 5.8.0, centrage entre pastilles

La [reproduction sur copie](HISTORY/2026-12-16-gloss.md) conserve le gain
de 2,306 mm avec centrage actif. Le passage par la commande native est testé
avec wx et en simulation. La validation interactive de l’annulation et du
rétablissement dans KiCad reste à faire après rechargement du plugin.

## 15 décembre 2026 — KRGloss 5.8.0 candidate

La [5.8.0](V5.8.md) est une candidate locale. La 5.7.1 reste installée.
Les tests passent en Rust et Python. Les limites de convergence, les refus
et les variations du DRC sont détaillés dans le [bilan qualité](reports/V580_QUALITE_2026_12_15.md).
Le centrage peut de nouveau allonger une piste pour mieux la répartir.

## 15 décembre 2026 — historique du développement 5.7.0

La [V5.7.0](V5.7.md) est en développement local. Sur copie avec 42 nets,
20 s et 10 %, deux cycles ont économisé 26,1028 mm. Le centrage final a
rallongé le tracé de 0,5907 mm. Le solde est de −25,5121 mm. Une relance
économise encore 0,3437 mm. La convergence absolue n'est donc pas acquise.

## 15 décembre 2026 — KRGloss 5.6.0

Version de test 5.6.0, module Rust livré pour Windows et Linux x86-64. [Guide](V5.6.md) et [mesures de développement](reports/LOT6B_2026_12_15.md).

## 15 décembre 2026 — KRGloss 5.5.0

Version de test `760fe0a` installée sur disque dans le profil privé de KiCad 10.
138 tests ciblés réussis. Les trois cartes sur copies conservent les empreintes
du lot 5 et passent G5 et le DRC externe. Deux contrôles du dialogue installé
ont réussi sur meshbot_v1 après un blocage intermédiaire du banc masqué.
L’éditeur ouvert n’a pas été redémarré. Les trois essais tildagon_top
restants de la grande campagne ont été arrêtés sans résultat.
Voir [la recette et ses limites](HISTORY/2026-12-15-gloss.md).

## 15 décembre 2026 — comparaison de 100 cartes

À 14 h 02, 297 essais terminés sur 300. Les trois contrôles de tildagon_top restent en cours. Les lots 5 passent sur 91 des 99 cartes terminées. Sur les 88 validations communes, le total baisse de 24,6 % face à la 5.4.0 et de 28,2 % face à la 5.3.0.
[Rapport et données](reports/CORPUS100_2026_12_15.md).

## Lots 5A à 5H sur codex/gloss-optimisations-5

1 124 tests réussis, dont les 18 tests de sélection rejoués séparément.
14 cartes sur copies, 124,62 s cumulées dont 74,27 s pour le moteur
avec G5. 24 comparaisons DRC internes. Rejeu avec les mêmes empreintes
sur 14 cartes après une relance externe de meshbot_v1. Comparaison des
811 entrées CMS physiques sur les trois versions. Aucune perte face à
la 5.4.0, une arrivée à 90° au lieu de 45° sur RST1.1 face à la 5.3.0.
[Mesures et limites](reports/LOTS5_2026_12_15.md). KRT et installation inchangés.

## V5.4.0 de test

Les lots 1, 2, 2B, 3B et 4A à 4C sont intégrés. Le témoin mixte
conserve les deux vias de la paire, retire celui de la terminaison
traversante et garde 52 mm. Les 14 cartes comparées passent les
contrôles natif et externe. 1 108 tests réussis. Le gain de temps cumulé
est de 1,1 % et la médiane augmente. [Bilan et limites](reports/V540_2026_12_15.md).
Version de test locale, sans déploiement.

## 15 décembre 2026 — lot 2B

1 058 tests réussis. Sur quatre copies, 5,494 mm et deux coudes économisés
en cumul face au lot 2. Régression sur gb_cart256k. [Détail](reports/VIA_2B_2026_12_15.md).
Aucun changement installé.

## ViaNudger, lot 2 dans les sources

1 051 tests réussis, dont 31 nouveaux. Le [contrôle ciblé](reports/VIA_NUDGER_2026_12_14.md)
sur dix cartes donne neuf paires comparables, 1,067 mm gagnés et trois
coudes ajoutés. Écart de sérigraphie non élucidé sur dawson_trigger.
Aucune installation.

## StepSlider, lot 1 dans les sources

Les 1 020 tests passent, dont 27 nouveaux cas de glissement. La
[campagne comparative](reports/STEP_SLIDER_2026_12_14.md) distingue les
sorties contrôlées des essais sans certificat final. La recherche dépend
du budget et certaines cartes donnent un résultat moins favorable que la
5.3.0. Aucun déploiement, changement de numéro de version ou paquet.

## 14 décembre 2026 — référence 5.3.0 pour KiCad 10

Cette version regroupe le centrage, la récupération après refus de connectivité, les optimisations de validation native et le retour visuel pendant le calcul. Voir le [guide](V5.3.md), les [règles générales](../dgloss/doc_fr/gloss_rules.md) et les [mesures](reports/V530_2026_12_14.md). Les entrées plus anciennes gardent leur portée historique.

- V5.3.0 validée sur une copie isolée avec 993 tests réussis, sans échec attendu. La recette native du dialogue couvre le lancement mononet, le multinet et l’annulation.
- Version de départ déployée 5.2.0 (`acd4102`). Optimisations DRC à `129a9b9`. Cible Windows, PCB Editor 10.0.8, KRT 0.24.18. L’intégration IPC est distincte.
- Sur sept propositions identiques, le temps cumulé de validation passe de 224,07 à 92,86 s. Cuivre identique entre variantes. Aucun constat nouveau ou aggravé, aucune partition de pastilles changée sur ces essais.
- Limites maintenues. La phase de validation reste synchrone. La recherche dépend du temps disponible. Le centrage est optionnel, sur la même couche et limité aux configurations admissibles. Les contrôles peuvent écarter des modifications, y compris toutes les propositions.

## Archives des versions antérieures

## V3.4.4 installée sur KiCad 10 aux côtés de la 0.1.6

Le 14 décembre 2026, la V3.4.4 issue de `25fc6f6` a remplacé la V3.4.3 dans
`%APPDATA%/kicad/10.0/scripting/plugins/kicad_krt_gloss_v33`. Les empreintes
SHA-256 des 315 fichiers correspondent au paquet Windows validé. Le second
contrôle ne relève que 79 fichiers de cache Python supplémentaires. Les 350 fichiers
de la 0.1.6 sont inchangés. La sauvegarde des 386 fichiers de la V3.4.3,
caches compris, se trouve sous
`Documents/KiCad/Sauvegardes/KRT-Gloss-20261214-25fc6f6/V3.4.3`.

Les deux ordres de chargement passent. Depuis le répertoire installé,
le dialogue multinet avec budget de 60 s sur une copie de la carte enregistrée
traite 26 nets en 13,52 s et conserve la signature de cuivre attendue
(`2af73f47…`). Le contrôle DRC externe passe. La boucle wx reste active
35 s supplémentaires sans plantage. L'arrêt forcé du solveur à la deuxième
requête provoque un refus en 3,85 s avec le cuivre initial intact.
Les 18 tests de sélection passent. Les avertissements wx du banc masqué
persistent à la fermeture. La session interactive n'a pas été redémarrée.

La V3.4.3 avait subi deux plantages natifs HiGHS en multinet.
Le [correctif V3.4.4](reports/V344_2026_12_14.md) isole la résolution.
Deux tests pour chaque budget de 20, 60 et 120 s sur le PCB enregistré
donnent 15,656845 mm et 68 coudes gagnés, même signature que la référence
directe. La perte du processus auxiliaire a déclenché un refus sans
modification du cuivre. Les contrôles du paquet reconstruit depuis
`25fc6f6` le confirment. 114 tests ciblés réussis. Suite isolée avec
867 réussites, un échec attendu et six échecs connus. Les essais ont
utilisé le Python de KiCad et des cartes détachées.

## Historique du déploiement V3.4.3

Le 14 décembre 2026, le paquet Windows issu de `8cc419b` et KRT `626719338`
a remplacé la V3.4.2 dans `%APPDATA%/kicad/10.0/scripting/plugins/kicad_krt_gloss_v33`.
Les empreintes SHA-256 des 313 fichiers installés correspondent à la préparation
privée. Les 350 fichiers de la 0.1.6 sont inchangés. La V3.4.2 complète
(318 fichiers, caches inclus) est sauvegardée sous
`Documents/KiCad/Sauvegardes/KRT-Gloss-20261214-8cc419b/V3.4.2`.

Les deux ordres de chargement et le solveur MILP fonctionnent dans des processus
KiCad distincts. Les 18 tests de sélection passent. Sur copies de Bertin,
13 pas deviennent un arc conservé aux deux clics suivants. Les essais successifs
JTAG_TDO3 et JTAG_TMS0 donnent 3,8270 et 2,6627 mm à G5, avec un clic
intermédiaire sans gain et sans fenêtre. Les deux contrôles DRC externes
passent. Les processus masqués signalent les avertissements wx déjà connus
à la fermeture. L'éditeur ouvert sur `interface` est resté intact. Relancer
KiCad après sauvegarde pour charger la nouvelle version dans cet éditeur.

Le [banc V3.4.3](reports/V343_2026_12_14.md) mesure 13,919642 mm et
60 coudes gagnés sur la copie IPC de la carte ouverte. Deux exécutions depuis
la source et une reprise du résultat ont la même empreinte de cuivre.
Les sept comparaisons externes passent. Le temps cumulé augmente de 15,3 %.
Les deux cartes les plus contraintes par le budget présentent des variations
d'empreinte entre exécutions, dont une variation de longueur sur Audio.
96 tests ciblés passent. Suite isolée avec 849 réussites, un échec attendu
et les six échecs connus.

## V3.4.2

Branche locale `codex/V3.4.2`, code `9e119ff`, KRT inchangé à
`626719338`. Développement et comparatifs terminés. La V3.4.2 remplace
la V3.4.1 dans KiCad 10 depuis le 14 décembre 2026. La 0.1.6 est conservée.

- Dossier privé `%APPDATA%/kicad/10.0/scripting/plugins/kicad_krt_gloss_v33`.
  Les empreintes SHA-256 des 308 fichiers installés correspondent à la
  copie de validation, avec le nom Windows du binaire Rust. Les 350 fichiers
  de la 0.1.6 restent identiques. Sauvegarde des 378 fichiers de la V3.4.1
  dans `Documents/KiCad/Sauvegardes/KRT-Gloss-20261214-9e119ff/V3.4.1`.
- Les deux actions installées se chargent ensemble sous le Python de KiCad.
  Sur copies de Bertin, un arc remplace 13 pas et les deux clics suivants
  le conservent sans fenêtre. JTAG_TDO3 puis JTAG_TMS0 gagnent 3,1249 puis
  2,6627 mm. Les deux comparaisons DRC externes passent. Avertissements wx
  connus à la fermeture des processus de test masqués. La session KiCad
  ouverte sur `interface` avec des modifications non enregistrées est restée
  ouverte. Redémarrer KiCad après sauvegarde pour charger la nouvelle version.

- [Bilan V3.4.2](reports/V342_2026_12_13.md) et
  [mesures](reports/data/v342_20261213.json). La somme des médianes de
  cinq cartes passe de 86,85 à 76,14 s, soit 12,3 % de temps gagné.
  Les 15 sorties finales correspondent à la référence et les 30 contrôles
  externes de la comparaison passent. L’objectif de 20 à 31 % reste ouvert.
- Arctyx Nano. 30 passages sur 30 identiques dans la version finale.
  L’injection du seul écart de bibliothèques
  observé reproduit l’ancienne perte des trois bus. La nouvelle protection
  retrouve le résultat majoritaire. Le refus initial de décembre et
  l’origine de la variation des bibliothèques restent indéterminés.
- La suite isolée compte 824 succès, un échec attendu et les six échecs
  antérieurs. Les deux actions se chargent ensemble dans la copie privée.
  Les scénarios masqués sur Bertin et leurs DRC externes passent. Les
  avertissements wx à la fermeture de ces processus restent présents.
- La [demande et les extraits](HISTORY/2026-12-13-gloss.md) proviennent du
  fil accessible. Pas d’export intégral ni d’inventaire exhaustif disponible.

## V3.4.1

Branche locale `codex/V3.4.1`, code `c512b9d` issu de `517cf0b`.
La V3.4.1 ajoute une finition par arcs natifs dans le plugin KiCad 10.
Sur Bertin, quatre arcs remplacent 25 pas. Le gain net est de 21 objets.
Sur Video Latency Probe, les 48 arcs déjà présents sont identiques, UUID
compris. Les deux cartes ont repassé le DRC après un second Gloss global.
Voir le [bilan et les relevés](reports/V34_2026_12_13.md).

564 tests ciblés réussis. En copie isolée, 799 succès, un échec attendu
et six échecs déjà présents en V3.3.2. Ils concernent la partition Rust,
les exports KRT et quatre assertions de présentation ou d’interface.
L’ancien échec du test de séparation des adaptateurs est résolu.
Les finitions partagent désormais la même préparation des copies KiCad.

Le 13 décembre 2026, après l’accord d’installation, la V3.4.1 a remplacé
la V3.3.2 dans `%APPDATA%/kicad/10.0/scripting/plugins/kicad_krt_gloss_v33`.
Les 306 fichiers installés correspondent à la copie testée. Les 76 fichiers
Python de Gloss ont été vérifiés par rapport à `c512b9d` avec les adaptations
de noms privés. L’empreinte de la 0.1.6 est inchangée. Sauvegarde hors des
plugins dans `Documents/KiCad/Sauvegardes/KRT-Gloss-20261213-c512b9d/V3.3.2`.
Les deux actions se chargent ensemble dans le Python de KiCad 10.0.8.
Sur copie de Bertin, 13 segments sont remplacés par un arc à J2. Les deux
clics suivants conservent cet arc sans message et le DRC différentiel accepte
la copie. Avertissement wx connu à la fermeture du processus de test masqué.
Le gestionnaire KiCad déjà ouvert n’a pas été relancé.

Le sous-module KRT et la carte originale sont inchangés. Aucun ZIP ni
publication. Le contrôle par gestionnaires
masqués ne couvre pas l’annulation depuis la fenêtre principale.
La création d’arcs reste désactivée en corridor. Un refus KRT ou KiCad
conserve le dernier résultat certifié du clic. Avant diffusion, étendre les
essais aux autres formes de pads et aux conceptions à longueurs contraintes.
Sur les trois essais V3.4.1 d’Arctyx, le DRC natif a écarté trois nets
une fois. Les trois contrôles complémentaires n’ont pas reproduit ce
repli. L’origine exacte reste ouverte, voir le rapport.

## V3.4.0

Branche `codex/V3.4.0`. 546 tests ciblés réussis. Comparaisons sur copies
avec l’état `e2976b9`, dont Bertin, Arctyx Nano, HiFi DSP, uSMU et Video
Latency Probe. Les quinze comparaisons conservent le même routage et
les mêmes exclusions. Aucun déploiement intermédiaire.

## État antérieur V3.3.2

Branche locale `codex/V3.3.2`, issue de `359ed64`. KRT 0.24.18 inchangé.
Le verrou de carte préexistant dans le sous-module reste hors commit.

## Réalisé et vérifié

- Silence du clic sur une piste sans gain, avec conservation du journal et
  des alertes explicites. Nouvelle sélection traitée avec le dialogue ouvert.
- Optimisations de l’import, des modèles de zones et des essais du DRC.
  [Rapport comparatif et mode de reproduction](reports/V332_2026_12_13.md).
- 535 tests ciblés réussis. En copie isolée, 772 succès, sept échecs et un
  échec attendu. La V3.3.1 avait 765 succès et les mêmes sept échecs.
  Ils portent sur la partition Rust, la frontière des adaptateurs, les
  exports KRT et quatre assertions de présentation ou d’interface.
- Essai sous Python KiCad 10.0.8 sur copie avec la 0.1.6 chargée à côté
  de la V3.3.2. Aucun accès à la carte en cours d’édition.

## Installation locale

Déploiement depuis le commit `8f19b15` dans
`%APPDATA%/kicad/10.0/scripting/plugins/kicad_krt_gloss_v33`.
Les 72 fichiers Python de Gloss correspondent au commit après adaptation
des imports, du chargeur et de la classe privés V33. Le moteur KRT embarqué
est conservé. La V3.3.1 est sauvegardée hors des plugins sous
`Documents/KiCad/Sauvegardes/KRT-Gloss-20261213-8f19b15/V3.3.1`.
Empreinte de la 0.1.6 identique avant et après intervention.

Le scénario Bertin du rapport a été rejoué depuis les deux répertoires
installés. Aucune boîte de message sur les trois actions. DRC externe
accepté. Avertissements wx sur les contrôles et la fermeture du processus
de test sans boucle graphique. KiCad déjà ouvert n’a pas été relancé.
Enregistrer le travail puis relancer KiCad pour charger la nouvelle version.

## Limites et sources

L’annulation dans la fenêtre principale et les cartes hors échantillon
restent non vérifiées. Avant une diffusion, examiner les sept échecs
existants et la divergence historique sur Ember HE signalée dans le
[guide](REPRISE_PROJET.md). Aucun ZIP ou envoi distant prévu.

La [conversation](HISTORY/2026-12-13-gloss.md) est partielle. Pour la
compléter, il manque l’export intégral de ce fil, notamment les réponses
des versions antérieures. La liste exhaustive des autres fils est inconnue.
Voir aussi le [contexte](PROJECT_CONTEXT.md) et les [décisions](DECISIONS.md).
