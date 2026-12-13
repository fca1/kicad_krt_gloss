# Journal des décisions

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
