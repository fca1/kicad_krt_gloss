# Interface Gloss / KRT

La V5.3.0 native repose sur KRT 0.24.18, révision `626719338b7e6ef401f19aed9d91685761d5b319`. Initialiser `configure_krt_runtime()` avant les imports du moteur. Utiliser les types privés KRT de la même instance et ne pas mélanger les classes du routeur chargé séparément. Le binaire chargé depuis le cache privé est identifié par son contenu. Les tests exercent les deux ordres d’import.

Voir le [contrat Python](../dgloss/doc_fr/gloss_krt_python_api.md) et la [frontière native](ARCHITECTURE.md). Le document [IPC](IPC.md) concerne une intégration distincte. Les références datées ci-dessous décrivent les interfaces antérieures.

Les imports KRT du moteur `dgloss`, de la CLI `gloss.py` et du plugin
passent par `dgloss/krt_api.py`. KRT reste inchangé et conserve l'autorité
pour la géométrie, les obstacles, les clearances et les validations.

La table `_EXPORTS` relie les noms utilisés par Gloss aux modules et symboles
KRT. La résolution est différée jusqu'au premier import du symbole, puis
mémorisée. Les fonctions et classes sont celles de KRT : aucun appel de
délégation, copie ou conversion supplémentaire dans les boucles de calcul.
Les dépendances facultatives de placement et d'interface graphique ne sont
chargées que lorsqu'elles sont demandées.

Si KRT renomme ou déplace une fonction, adapter cette table. Si sa signature
change, ajouter ici une fonction d'adaptation explicite conservant le contrat
attendu par Gloss. Redémarrer le processus après une évolution de KRT : les
références déjà importées ne sont pas remplacées à chaud.

Cette façade centralise les imports, mais ne crée pas un modèle de données
indépendant de KRT. Une modification de ses objets peut donc nécessiter une
adaptation plus large. Les deux adaptateurs spécialisés existants conservent
leurs responsabilités : `krt_clearance.py` compose les validations KRT et
`zone_models.py` adapte les caches de zones, dont certains détails sont privés.
Ce dernier accède au module de zones via la façade.

La revue corridor du 8 septembre ajoute `krt_sweep` (composition continue des
formes et primitives KRT, sans échantillonnage des pads) et `krt_merge`
(propositions de fusion sur copie, contrôlées avant publication). Les tolérances
de calcul utilisent `FP_EPS_MM`, pas une fraction de grille ni une largeur de
contrôle. Les modèles et règles KRT restent inchangés.

Le démarrage de KRT et la vérification de ses dépendances restent dans
`kicad_krt_gloss/runtime.py`, avant l'utilisation de l'API. Les outils de test
et de benchmark peuvent importer KRT directement pour servir de référence.
Le module est inclus par la copie du répertoire `dgloss` lors du packaging.

Validation du 7 septembre 2026 : 78 tests ciblés réussis, couvrant la frontière
d'import, la résolution différée, l'identité des objets, les microsegments,
le corridor, les glissements, le prototype de déplacement, les règles Gloss,
les transactions et les frontières du plugin. Démarrage CLI vérifié
avec `python gloss.py --help`. Pas de nouvelle mesure de performance sur carte
ni de test interactif dans KiCad pour cette modification.


## Isolation au 12 octobre 2026

Après configure_krt_runtime, la façade résout les modules dans
`_gloss_embedded_krt`. Le chargeur propre au plugin redirige les imports plats
des sources KRT sans les modifier, avec des chemins privés. Ainsi le moteur
Gloss et le plugin standard gardent des classes, modules et états séparés.
Le chargement de dépendances tierces reste normal ; aucun remplacement global
de builtins.__import__, aucun retrait de modules standard. Les imports de test
qui construisent des objets pour Gloss doivent passer par sa façade.
