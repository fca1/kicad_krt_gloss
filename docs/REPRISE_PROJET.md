# KRGloss 5.6.0 · KiCad 10

[Guide utilisateur](V5.6.md) · [Règles](../dgloss/doc_fr/gloss_rules.md) · [Architecture](ARCHITECTURE.md) · [Recette](reports/V560_2026_12_15.md)

Récupérer le sous-module KRT à la révision indiquée par Git. Utiliser `python package_pcm.py --stage-only` pour préparer le contenu sans archive. Copier le contenu de `dist/unpacked/plugins` dans un seul dossier de plugin KiCad. Conserver les sous-dossiers KRT, dgloss et gloss_core ensemble. Sauvegarder la version remplacée hors des répertoires de découverte. Enregistrer les cartes et redémarrer KiCad.

Pour reconstruire le noyau sur la plateforme cible, exécuter `cargo build --release --locked --manifest-path gloss_core/Cargo.toml`. Sous Linux x86-64, le fichier produit est `gloss_core/target/release/libgloss_core.so`. Sous Windows x86-64, il s’agit de `gloss_core/target/release/gloss_core.dll`. Copier la bibliothèque sous le nom de plateforme indiqué dans le guide, puis refaire les tests avant de préparer le paquet.

Vérifier le numéro de version, la compatibilité des binaires et la connectivité sur une copie. Les rapports 6A et 6B décrivent les mesures de développement. Une installation depuis les sources ne publie aucune archive PCM.
