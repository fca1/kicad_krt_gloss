# test_rules2 — Chargement de gloss_core sous Windows, 17 décembre 2026

## Diagnostic

Le rapport KiCad du 17 décembre à 08 h 42 min 14 s
(`15bc2724-4cf1-4f90-978a-6cc540d5c33c.dmp`) montre une violation d’accès
en exécution pendant `PyInit_gloss_core`. La pile revient à l’offset
`0x4ad11` de l’ancien binaire Windows, juste après un appel relatif à
`PyModule_Create2`. La table d’export de Python 3.11 situe la cible à
`0x7ffce489d6f0`. L’exécution a visé `0x7ffbe489d6f0`, exactement 4 Gio plus bas.

La liaison GNU utilisait une correction directe de l’appel à l’exécution
(`__fu1020_PyModule_Create2`). Le déplacement de 3 483 970 015 octets excède
la limite signée de 2 147 483 647. Selon le placement des bibliothèques,
un essai pouvait réussir puis KiCad s’arrêter à un autre démarrage.
Le défaut précède le calcul sur la piste. La piste exacte du signalement
n’est pas connue. Le rapport Python de 03 h 42 montrait déjà cette signature.

## Correction et reproduction

Le [module Rust](../../gloss_core/src/lib.rs) exige désormais la cible MSVC
sous Windows. Le code géométrique est inchangé. Le binaire livré appelle
le relais local à l’offset `0x37c5a`, qui lit l’adresse 64 bits de Python
dans la table d’importation à l’offset `0x403c8`. Aucune hypothèse de
proximité avec Python. Le module Linux reste inchangé.

Prévoir les outils Visual Studio x64, le SDK Windows, la bibliothèque standard
Rust pour la cible MSVC et un CPython x64 doté de `libs/python3.lib`.
La construction locale utilise Rust 1.97.1, PyO3 0.23.5, CPython 3.13 pour
la compilation et l’ABI stable de Python 3.9 ou ultérieur. Sur ce poste,
le compilateur hôte GNU cible MSVC avec la bibliothèque standard MSVC
extraite hors dépôt et vérifiée contre le manifeste Rust. Les commandes
suivantes supposent la cible Rust déjà installée.

```powershell
$env:PYO3_PYTHON = (Get-Command python.exe).Source
$env:CARGO_TARGET_DIR = "$PWD/.build/native"
cargo build --target x86_64-pc-windows-msvc --locked --release --manifest-path gloss_core/Cargo.toml
if ($LASTEXITCODE) { throw "Échec de compilation" }
Copy-Item -LiteralPath "$env:CARGO_TARGET_DIR/x86_64-pc-windows-msvc/release/gloss_core.dll" -Destination gloss_core/bin/gloss_core-windows-x86_64.pyd
```

| Plateforme | SHA-256 du module livré |
|---|---|
| Windows | `54b809471de5d61dea342ee526811722b7d42def6d2c072d1b8e6c52cd6afaa6` |
| Linux | `1669a57e81c3dfab96f478485629ab08228d1c9f8f4332b4c397214ec7a46d36` |

## Contrôles sur copies

- [Contrôle de liaison](../../tests/test_gloss_core_windows.py) avec GNU
  objdump. L’ancien binaire échoue et le nouveau passe. La compilation
  Windows GNU échoue comme prévu. 374 tests ciblés réussis sous Windows
  avec `GLOSS_CORE_6B=1` et KRT 0.24.18 du paquet.
- 40 chargements réussis dans des processus Python KiCad neufs. Ces
  processus n’ont pas reproduit l’écartement de plus de 2 Gio du rapport.
  Le contrôle du code machine vérifie séparément le changement de liaison.
- [Sélection native](../../tools/check_native_track.py) sur trois copies par
  plateforme de la même carte Arctyx Nano. Sélection d’un seul segment de
  `/BUS6`, UUID `6d040cea-1898-4721-8b9c-267fb18cc125`. Action `Run()`
  hors éditeur, enregistrement de l’action intercepté et rafraîchissement
  graphique neutralisé. Accélérateur imposé, centrage intra-composant et
  branches élémentaires activés, grille de 0,1 mm.
- Les six essais donnent le même cuivre, 0,427731 mm retiré, 322 pastilles,
  97 groupes et aucune liaison manquante. Les autres nets conservent leurs
  géométries. Empreinte de la géométrie des pistes et vias en mémoire
  `09133cef3a0225bc53356d9bfb277a19ac3e8c839cb23f74e6d902d7f4204013`.
- DRC externe avec remplissage des zones et toutes les sévérités sur les
  fichiers sauvegardés. Chaque sortie conserve les constats de sa source
  sur le même système. Quatre erreurs d’isolation et quatre de distance
  aux perçages préexistent. Les avertissements de bibliothèque diffèrent
  selon l’environnement.

| Environnement | Sélections validées | Temps du calcul hors interface |
|---|---:|---|
| Windows, KiCad 10.0.8 | 3/3 | 6,40 s, 5,57 s, 5,66 s |
| Linux x86-64, Ubuntu 26.04, KiCad 10.0.9 | 3/3 | 10,91 s, 10,85 s, 11,27 s |

Ces temps concernent deux machines différentes. Le test Linux s’exécute
sur le VPS dans l’environnement isolé du banc. Le déploiement vise le
profil KiCad Windows local.

La [source historique du RAG](https://github.com/fca1/kicad_krt_gloss/blob/e45ad1b98f45847b6416b56c55100ed516554c56/tests/test_package_staging.py#L7-L23)
(`codex/V3.4.4`, `e45ad1b98`) décrit la préparation sans ZIP et précède
l’accélérateur. Le diagnostic utilise les rapports du poste, les binaires
locaux et la [construction initiale](LOT6B_2026_12_15.md).
