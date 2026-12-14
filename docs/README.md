# Documentation layout

## KiCad 10 — version 5.3.0

- [Mode d’emploi, réglages et messages](V5.3.md)
- [Règles générales](../dgloss/doc_fr/gloss_rules.md) et [fiche d’emploi](../dgloss/doc_fr/gloss_dsheet.md)
- [État](STATUS.md), [contexte](PROJECT_CONTEXT.md), [décisions](DECISIONS.md) et [historique](HISTORY/2026-12-14-gloss.md)
- [Mesures comparées et recette](reports/V530_2026_12_14.md)

Les documents datés et les procédures 0.1.x décrivent leurs versions respectives. Pour installer ou reprendre la version native actuelle, suivre le guide de reprise.

- [Guide de reprise du projet](REPRISE_PROJET.md) : état intégré, règles,
  subtilités, pistes non intégrées et limites de validation.
- [Architecture](ARCHITECTURE.md) : responsabilités des modules et caches.
- [Deployment and publication](COMMUNITY_RELEASE.md): staging, local installation,
  acceptance, rollback and publication kit preparation.
- [0.1.4 release notes](RELEASE_NOTES_0.1.4.md): changes, evidence and limitations.

- [PACK0](PACK0.md) defines the project's five reference boards for runtime
  measurements and regression checks; [PACK0.json](PACK0.json) records their hashes.

The repository keeps only its user-facing `README.md` at the root.

- `dgloss/doc_fr/` contains the French gloss specification, implementation
  notes, data sheet and public Python API documentation.
- `dgloss/doc_en/` contains the matching English translations of those
  first-level documents. Nested documentation is not translated automatically.
- `docs/reports/` contains historical milestone and validation reports.
- `docs/` contains project-wide attribution and release documents.
- `KRT/` is an external submodule and follows its own documentation layout.

New milestone or test reports whose names contain `_REPORT` must be stored in
`docs/reports/`. Do not add another Markdown file at the repository root.
