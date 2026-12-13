# Instructions du projet

Le projet Smooth Gloss KRT est un projet de référence.

Pour reprendre le projet, lire d'abord [le guide de reprise](docs/REPRISE_PROJET.md),
puis les références pertinentes qu'il indique. Mettre ce guide à jour après
une intégration qui change les règles, l'architecture ou les limites connues.

Analyser avant toute action.

Modifier le code uniquement après « go ».

Créer un ZIP uniquement sur demande explicite.

Après une modification validée, faire un commit dédié sans inclure les autres
modifications existantes du dépôt.

Les tests doivent être rapides et ciblés, sauf demande contraire.

KRT reste l’autorité pour les obstacles, les clearances et les validations.

KRT ne doit pas être modifié.

Seule l’action Gloss est conservée sur cette branche.

Le Gloss doit raisonner sur les relations géométriques entre segments, sans
privilégier horizontal, vertical ou diagonal.

La réduction locale part d’un pad et progresse dans un seul sens.

Toute réduction doit respecter clearance, connectivité et, si activé, le
corridor admissible.

Les options internes ou expérimentales ne doivent pas être exposées sans
validation explicite.

## Mémoire du projet et déploiement

- Avant de créer, modifier ou supprimer du code, des tests, des scripts ou
  une configuration exécutable, décrire les changements et obtenir le « go »
  explicite sur ce périmètre. Une analyse ou une demande documentaire ne
  l’autorise pas. Respecter aussi l’accord préalable pour la documentation.
- Commenter le raisonnement des parties non triviales. Rédiger les documents
  en français. À la fin de chaque tâche autorisée, actualiser les éléments
  pertinents de [contexte](docs/PROJECT_CONTEXT.md), [décisions](docs/DECISIONS.md),
  [état](docs/STATUS.md) et [historique](docs/HISTORY/) depuis les sources
  disponibles. Consigner les corrections et distinguer demandes et réalisations.
- Tester la sélection avec `python -m pytest -q tests/test_gloss_v331.py tests/test_gloss_v332.py`.
  Pour les mesures sur copies, suivre le [protocole](docs/reports/V332_2026_12_13.md).
- Avant chaque déploiement, créer un commit Git ciblé et vérifier que le
  contenu installé provient de ce commit. Ne déployer aucun changement non committé.
