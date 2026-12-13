# État au 13 décembre 2026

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

Prochaine étape après commit, contrôler les sources du plugin privé et
le chargement des deux actions depuis les répertoires KiCad 10.

## Limites et sources

L’annulation dans la fenêtre principale et les cartes hors échantillon
restent non vérifiées. Avant une diffusion, examiner les sept échecs
existants et la divergence historique sur Ember HE signalée dans le
[guide](REPRISE_PROJET.md). Aucun ZIP ou envoi distant prévu.

La [conversation](HISTORY/2026-12-13-gloss.md) est partielle. Pour la
compléter, il manque l’export intégral de ce fil, notamment les réponses
des versions antérieures. La liste exhaustive des autres fils est inconnue.
Voir aussi le [contexte](PROJECT_CONTEXT.md) et les [décisions](DECISIONS.md).
