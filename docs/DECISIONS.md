# Journal des décisions

## 22 décembre 2026 — V5.9.3

Distribuer le module app_nap.py sur toutes les plateformes et vérifier le chargement de NetSelectionPanel depuis le paquet isolé. Voir le [bilan de validation](HISTORY/2026-12-22-v593.md).

## 22 décembre 2026 — Contrôle graphique sous Linux

La validation graphique de la V5.9.2 reste négative. Inclure app_nap.py et contrôler NetSelectionPanel dans le paquet est une proposition à valider. Voir le [diagnostic et le témoin](HISTORY/2026-12-22-linux-gui592.md).

## 22 décembre 2026 — Installation locale de la V5.9.2

La [demande de déploiement](HISTORY/2026-12-22-deploy592.md) autorise le remplacement de la version installée. Une seule copie reste détectable. La sauvegarde de retour arrière est hors du profil actif. Aucun éditeur utilisateur fermé.

## 22 décembre 2026 — V5.9.2 sur test_rules2

La [demande explicite de publication](HISTORY/2026-12-22-v592.md) remplace la décision précédente pour E uniquement. La V5.9.2 garde le statut de test. La cible de 30 % n’a pas été atteinte. Les résultats à 10,87 % concernent F avec UUID communs et ne s’appliquent pas à cette version.

## 22 décembre 2026 — Deuxième recherche de gain sur la V5.9.1

Ne pas intégrer les variantes de la [campagne sur la V5.9.1](reports/PERFORMANCE_591_2026_12_22.md). Le gain demandé n’est pas atteint et les tracés de Pocat Comms varient entre exécutions. Aucun allègement du DRC.

## 22 décembre 2026 — V5.9.1 sur test_rules2

La [demande de sortie en V5.9.1](HISTORY/2026-12-22-v591.md) lève la réserve de publication sur `test_rules2`. Le statut reste `testing` et le guide signale les trois écarts de distance de Pocat Comms. Aucun relâchement des critères de contrôle.

## 22 décembre 2026 — Mesure locale de la V5.9.0

Mesurer séparément le passage de la V5.9.0 d’origine à la candidate et les modifications de Gloss à KRT 0.24.19 constant. Exclure les rejeux de rapports DRC du chronométrage. Conserver la candidate sur sa branche de travail tant que [les écarts de Pocat Comms](reports/PERFORMANCE_590_2026_12_22.md) empêchent de valider la non-régression complète.

## 17 décembre 2026 — Version V5.9.0

La [correction explicite de l’utilisateur](HISTORY/2026-12-17-v590.md)
fixe V5.9.0. L’indication initiale V5.3.9 est annulée avant tout commit
ou déploiement de cette version. Publier la branche `test_rules2` et
repérer le commit livré par le tag `V5.9.0`. Conserver le nom du dossier
privé KiCad, les préférences et la révision KRT. Le classement de test
est maintenu en raison des limites du [banc](reports/TEMPS_TEST_RULES2_2026_12_17.md).

## 17 décembre 2026 — Temps de finition de test_rules2

Les optimisations ne changent aucun critère de qualité. Une proposition
anticipée est liée à son parent CMS. En cas de refus ou de modification
du parent, elle est abandonnée. Seul le DRC de fichiers identiques avec
les mêmes règles peut être réutilisé. Tout nouveau cuivre est contrôlé.

La fusion se décide sur le net entier car une autre branche peut ancrer
une jonction sur une autre couche. Une absence de proposition à G3.5 est
réutilisable pendant le même clic si les données KRT du net restent identiques.
Les pads sont fixes pendant ce clic. Voir le [banc de contrôle](reports/TEMPS_TEST_RULES2_2026_12_17.md).

## 17 décembre 2026 — Liaison Windows de gloss_core

Construire l’extension Windows pour MSVC avec la bibliothèque d’importation
`python3.lib`. Le compilateur refuse les autres cibles Windows pour éviter
la réintroduction des appels directs hors de portée. Vérifier la liaison
et tester un appel sur piste dans des processus neufs avec accélération
obligatoire. [Diagnostic](reports/NATIVE_WINDOWS_2026_12_17.md).

## 17 décembre 2026 — Simplification finale sur test_rules2

Réunir les droites consécutives à cuivre identique, puis permettre la conversion
d’un escalier admissible en un arc tangent. **Ne jamais fusionner deux arcs.**
Les deux opérations s’appliquent après les raccords et le centrage, dans la
sélection du clic. Chaque refus conserve le dernier cuivre certifié.
[Justification et essais](reports/FUSIONS_TEST_RULES2_2026_12_17.md).

## 17 décembre 2026 — Finition CMS isolée

Sur `test_rules2`, partir de `84c00a2` et modifier uniquement la finition CMS
après convergence. Une arrivée visible mieux alignée peut justifier les coudes
et la longueur de son propre raccord. Conserver les protections des autres
entrées et les contrôles KRT et KiCad. [Bilan](reports/TEST_RULES2_2026_12_17.md).

## 16 décembre 2026 — Gloss 5.8.0, centrage entre pastilles

Les pistes intermédiaires font partie du groupe. Seules deux pastilles
d’une même empreinte peuvent borner ce groupe. Le contrôle KRT reste
obligatoire. Le calcul du score et le déplacement utilisent les mêmes
passages. Le bouton Gloss du dialogue passe par la commande native KiCad
pour que les deux instantanés d’annulation encadrent la modification.

## 15 décembre 2026 — KRGloss 5.8.0 candidate

Conserver 10 % par défaut. Autoriser 0 % pour rechercher de petits gains.
La priorité est la qualité du routage. La règle du premier essai 9cfc4c1
interdisant tout allongement au centrage est annulée. Le centrage facultatif
peut utiliser des raccords plus longs pour équilibrer les espaces. La finition
CMS vérifie l'angle et limite le supplément à la demi-largeur de la pastille
améliorée. Conserver la pondération d'un pas par coude dans le graphe.
Pour le choix des cycles, comparer la géométrie après les reprises DRC
selon les [règles 5.8](../dgloss/doc_fr/gloss_rules.md). Exiger une preuve de connectivité et de remplissage pour les zones.
Conserver les contrôles de masque malgré les variations observées sur un
fichier identique. Voir le [bilan qualité](reports/V580_QUALITE_2026_12_15.md).

## 15 décembre 2026 — historique du développement 5.7.0

Le centrage intermédiaire est maintenu dans chaque cycle pour dégager de
l'espace avant la réduction suivante. Seul le centrage final avec sa validation
est hors budget. Le [seuil historique](reports/G4_LIMITS_2026_09_08.md)
de 10 % devient réglable entre 5 et 40 %. Le gain du dernier cycle validé
reste acquis. Les refus DRC valent pour le clic en cours.

## 15 décembre 2026 — KRGloss 5.6.0

Charger automatiquement le module géométrique du paquet sur Windows et Linux x86-64. Conserver Python comme référence, KRT comme autorité et les contrôles KiCad. Limiter le cache du cuivre à une révision stable.

## 15 décembre 2026 — KRGloss 5.5.0

Retenir les lots 5 et la suppression 3B automatique avec les protections
existantes. Après la comparaison de 100 cartes, privilégier des contrôles
courts sur quelques cartes représentatives. Les témoins habituels sont
meshbot_v1, crazyflie_fpga_deck et rfswitch01. Adapter les cas au changement
et réserver une campagne étendue à une demande explicite.

## 15 décembre 2026 — comparaison de 100 cartes

Conserver les refus et les essais en cours sans imputation. Séparer les comparaisons par paire du socle commun et les gains de temps du moteur de ceux de la validation. Aucun changement de règle produit.
[Rapport et données](reports/CORPUS100_2026_12_15.md).

## 15 décembre 2026 — optimisation et esthétique, lots 5A à 5H

L’utilité d’une modification comprend la rectitude, les décrochements,
les angles et le raccord visible au pad. Ne pas couper ces recherches sur
la seule borne de longueur. La suppression d’un coude et l’amélioration
d’une entrée valent chacune un pas dans le classement conjoint. Le pas est
un choix de pondération à réévaluer sur d’autres cartes. Une nouvelle
jonction dans le graphe ne peut pas faire un retour de 135°.

Maintenir les retraits 3B avec les vias mobiles. Chronométrer cette passe
séparément. Pas de nouvelle option tant que son coût reste faible. Maintenir
l’abandon de 3A. KRT et les certificats obligatoires restent inchangés.

## 15 décembre 2026 — version de test 5.4.0

À gain peu manifeste, conserver le cuivre certifié et limiter le temps
de calcul. Abandon du lot 3A. Intégration de 3B avec le classement 2B.
Quatre refus consécutifs limitent les essais individuels marginaux une
fois un résultat certifié disponible. Ce seuil est un choix de test,
sans effet sur la validation obligatoire. Le regroupement initial est
distinct du décompte individuel pour conserver la récupération par
branche. Ne jamais prolonger la durée d’un certificat KRT au-delà de
la recherche sur cuivre inchangé.

## 15 décembre 2026 — compromis du lot 2B

Exiger un pas utile de gain plus un pas par coude ajouté, exclusivement
dans le repli ViaNudger. Il s’agit d’un choix d’implémentation interne.
Le premier niveau admissible reste prioritaire. Aucune modification du
corridor, des coordonnées d’ancrage, du budget ou de la certification.

## 14 décembre 2026 — ViaNudger, lot 2

- Réserver cette recherche aux vias simples et mobiles après échec des raccordements directs de G3.4. Conserver les deux contacts et les attributs du via.
- Exiger un gain total strictement supérieur au pas utile et respecter le profil cumulé des largeurs. La réduction peut ajouter un coude.
- Ne pousser aucun voisin et ne supprimer aucun via. Garder les réglages existants et le budget partagé.

## 14 décembre 2026 — glissement des décrochements, lot 1

- Conserver la priorité des réductions existantes. Chercher ensuite un glissement sur la même branche homogène, sans déplacement de cuivre voisin ni modification des vias.
- Résoudre les positions à partir des supports octilinéaires en unités natives. Garder le seuil strict du pas utile en réduction et exiger moins de segments à longueur égale.
- Partager le budget et les contrôles de G3. Garder la fonction interne, sans option utilisateur ni changement de KRT. Comparer les cartes réellement enregistrées après validation.

## 14 décembre 2026 — décisions applicables en 5.3.0

- Conserver les protections électriques et le corridor demandé. Déduire les positions des dimensions et règles mesurées. Le centrage peut allonger les pistes et reste explicitement optionnel. Ne pas projeter les pastilles de l’autre face.
- Comparer chaque résultat à sa référence physique. Un défaut préexistant ne compense jamais un autre défaut. Les contacts sur vias et les partitions de zones sont contrôlés même en cas de réintégration partielle.
- Retenir un seul état certifié avec son rapport. Les indices tirés des constats ordonnent les essais. Les variantes indépendantes peuvent passer en parallèle sur copies. Réexaminer toute union de variantes. Les résultats temporaires restent limités à l’appel.
- Préférer les couches complètes, puis les branches liées géométriquement. La récupération d’une seule branche ne doit pas interrompre celle de ses voisines.
- Afficher le sablier dès le lancement dans le dialogue et pendant la validation. Le relâcher pour la progression interactive. Équilibrer chaque prise du curseur, y compris après un refus, et éviter toute boucle générale d’événements pendant une mutation de carte.
- Conserver les préférences dans le profil KiCad actif. Les réglages du dialogue et les valeurs par défaut de l’API sont documentés séparément. Voir [architecture](ARCHITECTURE.md) et [recette](reports/V530_2026_12_14.md).

## 14 décembre 2026 — isolation du solveur de la V3.4.4

- Exécuter SciPy MILP dans un processus Python distinct, réutilisé pendant
  la passe conjointe. Ne transmettre que le modèle numérique et ses limites.
  Garder les contrôles de compatibilité et le cuivre côté Gloss.
- Vérifier le retour du processus avant G5, y compris si la dernière réponse
  paraît correcte. Refuser toute transaction après une terminaison anormale.
  Ne jamais réessayer la résolution dans l'éditeur.
- Rejouer le parcours multinet avec le bouton du dialogue, le thread et la
  progression modale. Tester aussi la perte du processus. Les anciens essais
  directs à 60 s ne couvraient pas ce parcours. Voir les
  [preuves et limites](reports/V344_2026_12_14.md).
- Après accord, remplacer uniquement la V3.4.3 par le paquet Windows
  reconstruit depuis le commit validé. Garder la 0.1.6 et les espaces
  de noms privés. Contrôler aussi les deux scénarios du dialogue depuis
  le dossier installé. Voir les [résultats](STATUS.md).

## 14 décembre 2026 — résolution conjointe V3.4.3

- Comparer chaque fenêtre manuelle aux mêmes extrémités, avec le reste du
  cuivre fixe. Ne pas attribuer à la V3.4.3 les résultats déjà obtenus en V3.4.2.
- Autoriser l'allongement d'une branche de via à sa largeur maximale sous
  contrainte de réduction totale et de respect du profil cumulé des deux côtés.
- Garder les répétitions G4. Calculer ensuite des lots compatibles sur le
  cuivre courant en privilégiant la longueur puis le nombre de coudes.
  Une résolution discrète terminée ne certifie pas l'optimum du PCB.
- Conserver les segments préexistants rendus à l'identique par KRT, même
  inversés. Valider le reste avec les contrôles existants. Aucun assouplissement
  des distances minimales ou de la connectivité.
- Le [rapport](reports/V343_2026_12_14.md) conserve les essais interrompus
  par le budget et les retraits DRC.
- Après accord de déploiement, installer la V3.4.3 dans le seul répertoire
  privé de la V3.4.2. Réutiliser le binaire Rust Windows de même empreinte,
  conserver le chargeur privé et contrôler les deux ordres de chargement avec
  la 0.1.6. Voir les [vérifications](STATUS.md).

## 12 décembre 2026 — V3.3 et V3.3.1

La V3.3 garde les solutions non dominées en longueur et en nombre de coudes.
La V3.3.1 relit la sélection à chaque clic et vérifie le cuivre après
application. Un nouveau clic peut encore améliorer la carte. Ne jamais bloquer
le calcul sur la seule identité de la sélection. Voir le [guide](REPRISE_PROJET.md)
et le commit `359ed64`.

## 13 décembre 2026 — V3.3.2

La [correction demandée](HISTORY/2026-12-13-gloss.md) rétablit le silence
sur un seul net. Dans `359ed64`, la méthode `_unchanged` appelait
`wx.MessageBox` dès que le journal du dialogue était absent. Cela inclut
le deuxième clic sans gain, reproduit par le texte de la capture. Le journal
et le nettoyage du dessin restent actifs. Un échec explicite G5, DRC ou
une exception garde son alerte. L’absence de candidat retenu reste silencieuse.

L’instantané du RAG `git_kicad_krt_gloss`, branche main à `d00651a`,
décrit le parcours direct dans `dgloss/doc_fr/gloss_dsheet.md` lignes 69–81
et la réactivité dans `dgloss/GLOSS_REALTIME_STAGE2.md` lignes 5–29 et 42–95.
Le comportement de référence est celui du code local `359ed64`.

Le profilage a identifié trois coûts évitables. La lecture des mesures
ignore les guides graphiques. L’import natif ignore uniquement les guides
de User.1 si cette couche porte le nom de comparaison de Gloss. Le calcul
de zones passe directement par la carte complète si KRT contrôle la validité
du modèle. Enfin, seule la note de connectivité de départ est réutilisée
entre les essais du même DRC. Aucun résultat de validation candidat ne survit
à un essai. Les objectifs de recherche et les budgets restent inchangés.

Le classement préalable des positions de vias a été essayé puis abandonné.
Il a ralenti les trois cas mesurés. Le [rapport](reports/V332_2026_12_13.md)
détaille les essais, le périmètre de l’équivalence et les limites.

## 13 décembre 2026 — V3.4.0

La [demande](HISTORY/2026-12-13-gloss.md) distingue accélération à résultat
identique et reconstruction des arcs. Conserver deux branches. La variante A
réutilise les états de départ G5, restaure une sélection déjà certifiée
pendant un DRC et évite le proxy Python quand KRT sait actualiser son modèle.
La variante B ajoute la présélection NumPy et transmet des modèles à plusieurs
étapes de G5. Sur Bertin, le coût de G5 a augmenté. La variante C limite ce
transfert aux nouvelles tentatives du même DRC et vérifie l’identité binaire
de la référence avant toute réutilisation pendant la finition SMD.
Les gains de la mesure de distances isolée ne se transposent pas directement
au traitement complet. Aucun seuil de clearance ni délai de recherche modifié.

## 13 décembre 2026 — V3.4.1

Un raccord à extrémités fixes laissait un angle d’environ 16° de chaque côté
du coude de J2. Le raccord tangent préserve les ancrages extérieurs en
réduisant la longueur des deux droites adjacentes. Le calcul du rayon utilise
[SciPy](https://docs.scipy.org/doc/scipy/reference/optimize.minimize_scalar-bounded.html).
Les trois points sont ceux du [format KiCad](https://dev-docs.kicad.org/en/file-formats/sexpr-pcb/index.html).

L’instantané RAG `git_kicad_krt_gloss` de main à `d00651a`,
`kicad_krt_gloss/selection.py` lignes 95–107, excluait le net entier.
Le code local de départ le confirmait aux lignes 78–90. KRT 0.24.18
à `626719338`, `py_router/kicad_parser.py` lignes 3020–3081 et 9211–9233,
conserve l’UUID pour les cordes. S’appuyer sur cette correspondance pour
autoriser les autres portions dans le plugin natif.

Première passe isolée sur Bertin, trois arcs. Un quatrième coude était rejeté
car un via recouvrait déjà une extrémité de la portion conservée. Le contrôle
admet ce contact si le recouvrement reste garanti au point fixe. Les quatre
arcs passent alors les validations. Sur sélection directe, G3 avait remplacé
les 22 segments avant la détection. La réservation du virage visé corrige ce
cas. Les modes sans sélection et avec branche gardent des périmètres distincts.

Le calcul des composantes dans le processus graphique reçoit parfois des
copies superficielles des listes. Autoriser la reprise de G5 si chaque élément
est le même objet dans le même ordre et si les zones et la configuration
restent identiques. Ne jamais partager ces états entre deux clics.

## 13 décembre 2026 — V3.4.2

La [demande](HISTORY/2026-12-13-gloss.md) donne priorité à la répétabilité
d’Arctyx et demande cinq itérations comparées à la V3.4.1.
Décisions prises au vu des [mesures](reports/V342_2026_12_13.md) et du code
local. Le RAG `git_kicad_krt_gloss` sur `main` à `d00651a` décrit les
garde-fous de `dgloss/certification.py` lignes 53–96 et de
`dgloss/krt_merge.py` lignes 54–83. Les mesures et l’intégration native de
la branche de travail sont postérieures à cet instantané.

- A. Archiver les rapports et les propositions dans le banc de tests
  uniquement. Le contrôle 3.4.1 anormal d’Arctyx a perdu ses rapports
  temporaires. La cascade de retraits est reproductible. L’origine du
  premier refus reste inconnue. Aucun contournement du DRC, nouvelle
  tentative jusqu’à acceptation ou traitement par nom de carte.
- B. Mémoriser les chemins de retraits réellement établis par KRT.
  Un graphe statique de dépendances entre deux nets ne suffit pas pour
  décrire les interactions de plusieurs modifications et d’un plan.
  Sur uSMU, retirer 32 et 39 entraîne 18, 30 et 103. La restauration de ces
  cinq exclusions retombait sur un cuivre déjà certifié.
- C. Conserver la copie native certifiée et son rapport pendant le clic.
  Recréer les pistes fabrique de nouveaux UUID. Réutiliser un rapport à
  partir de la seule géométrie serait insuffisant. Pour l’export fichier,
  une dernière tentative refusée pouvait rester dans le fichier intermédiaire
  malgré la restauration en mémoire. Le test de réintégration refusée
  contrôle maintenant les octets effectivement publiés.
- D. Abandonner le filtrage étendu aux validations locales après la
  régression de Video Latency Probe. Les vues isolées y empêchaient le
  partage des modèles entre les appels. La recherche a atteint le budget
  et la géométrie est différente. D2 conserve les vues en certification G5
  et laisse intacte la recherche locale. Contrôle cellule par cellule des
  matrices KRT. Les grandes zones continuent de suivre la voie complète.
- E. Recouvrir les calculs compatibles sans fusionner les décisions. Le
  DRC relatif à chaque état précédent protège les acquis de la finition
  SMD et des arcs. Le gain vient du chevauchement de certains travaux et
  de la réduction des doublons. Les comparaisons entre versions restent
  séquentielles, sans traçage ni fenêtre de KiCad.
- La 0.1.6 et la V3.4.1 installées restent en place. Aucun déploiement
  ni ZIP demandé pour cette étape.

### Suivi Arctyx après l’itération E

La série instrumentée de `13e1fe1` a capturé une différence de 63
avertissements de bibliothèque pour un même fichier. Côté source, cette
hausse a laissé le routage inchangé. Injectée uniquement côté proposition
sur le moteur V3.4.1, elle reproduit la suite de retraits et l’empreinte du
cas historique. Les dates, rapports et limites de l’expérience figurent dans
le [bilan](reports/V342_2026_12_13.md). Le diagnostic du refus historique
ne peut pas être confirmé rétroactivement.

Le correctif `9e119ff` intervient avant toute recherche de sous-ensemble.
Ne jamais ignorer une famille complète d’alertes. Pour un écart de
`lib_footprint_issues` de sévérité avertissement, vérifier les mêmes
fichiers une fois en série. Les autres constats doivent être inchangés sur
chaque carte. Toute incohérence persistante bloque la validation. Les
nouvelles anomalies physiques restent soumises au contrôle différentiel.

## 14 décembre 2026 — Installation de la V3.4.2

[Demande dans le même fil](HISTORY/2026-12-13-gloss.md). Le RAG
`git_kicad_krt_gloss` décrit la recherche de KRT et le chargeur dans
`kicad_krt_gloss/runtime.py`, lignes 14–15 et 72–85. L’installation
effective a été contrôlée localement. Le code de `9e119ff` est inchangé
à `f5df4bd`. Préparation sans ZIP, avec les noms privés de la V3.4.1 et
le binaire Windows déjà validé. La copie de test et la préparation
correspondent après normalisation du nom du binaire. Les empreintes
avant et après sont dans le répertoire de sauvegarde avec la V3.4.1.
Contrôles exécutés avec les dossiers installés sur des copies de Bertin
dans `.build/v342/deploy-20261214`, hors Git. Aucun redémarrage forcé
de la session de travail. [Résultats](STATUS.md).
