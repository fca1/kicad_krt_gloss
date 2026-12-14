# KRGloss 5.3.0 — KiCad 10

[Guide utilisateur](V5.3.md) · [Règles générales](../dgloss/doc_fr/gloss_rules.md) · [Architecture](ARCHITECTURE.md) · [Recette](reports/V530_2026_12_14.md)

Installer le paquet de la [version 5.3.0](https://github.com/fca1/kicad_krt_gloss/releases/tag/v5.3.0) avec le gestionnaire de plugins de KiCad 10.0.x. Choisir l’installation depuis un fichier et sélectionner le ZIP du plugin. Enregistrer les travaux en cours et redémarrer l’éditeur. Contrôler le numéro de version dans le titre. Éviter les installations locales en double.

Pour reconstruire depuis les sources, récupérer le sous-module KRT à la révision indiquée par Git. Utiliser python package_pcm.py --stage-only pour préparer le contenu sans archive, puis python package_pcm.py pour produire le paquet PCM. Contrôler les binaires, les métadonnées et le SHA-256 avant publication.
