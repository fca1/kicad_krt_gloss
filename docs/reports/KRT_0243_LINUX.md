# KRGloss avec KRT 0.24.3 sous Linux

La dépendance passe de KRT 0.24.2 (`ebc832aba`) à [KRT 0.24.3](https://github.com/drandyhaas/KiCadRoutingTools/releases/tag/v0.24.3) (`ecf659cb2ef255bb6d93e079eac89224492da40b`). Le moteur amont et le code du plugin ne sont pas modifiés ; le projet reste en développement 0.1.6.

## Parité et performance

- Suite ciblée identique sur les deux versions : **154 tests réussis, 1 ignoré**. Elle couvre notamment l'API KRT, l'isolation du runtime, le paquet, les contrats IPC, les vias et les régressions géométriques.
- Sur la fixture publique `tests/fixtures/ipc_zones`, net `/A`, grille 0,1 mm : **34,1421 → 30,0000 mm**, G5 valide et cuivre identique, à l'UUID nouvellement généré près. Le DRC natif Linux **KiCad 10.0.8**, avec remplissage des zones et toutes sévérités, donne **0 violation, 0 connexion manquante** sur les deux sorties. Le fichier d'entrée est inchangé.
- Neuf passages en mode aperçu par version, en alternant l'ordre, sous Python 3.13 : médiane de `wall_ms` autour de `run_final_gloss` **16,30 → 16,89 ms** ; plages **15,81–18,95** et **16,27–22,21 ms**. Ce microcas ne montre pas d'accélération. Il ne couvre ni l'IPC ni les cartes denses.

## Limites de validation

La comparaison utilise le CLI et non la barre d'outils en IPC. La [recette Windows 10.99-6738 avec KRT 0.24.2](KRT_0242_KICAD_6738.md) reste le point de comparaison : y rejouer `ipc_zones`, `/A` branches et `/B` via pour comparer la géométrie, le delta DRC, Undo et les temps IPC et moteur séparément.
