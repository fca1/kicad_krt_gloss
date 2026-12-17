# test_rules2 — Fusions après finition, 17 décembre 2026

**Les 30 coupures ciblées disparaissent.** Sur les trois cartes et les deux
modes, la passe finale retire 46 segments droits au total. La longueur et le
nombre de coudes restent identiques. Une coupure à 0° ne constitue pas un coude.

## Diagnostic

Au commit `0181141`, G3.5 simplifiait les droites avant la finition CMS.
Un raccord oblique devenu axial pouvait prolonger une droite courte conservée
dans la pastille. Aucun contrôle de fusion ne suivait le dernier centrage.
Sur les dix cartes du [banc initial](TEST_RULES2_2026_12_17.md), 30 jonctions
étaient devenues colinéaires par rapport à V5.8.0, tandis que deux autres
avaient disparu. Le solde de 28 ne mesure donc pas le nombre de nouveaux cas.

La recherche d’arcs admettait seulement les identités des segments initiaux.
Un segment remplacé au cours du clic ne pouvait pas participer à l’escalier.
Ce défaut de périmètre est reproductible sur le témoin. Il ne prouve pas
qu’une carte du panel contenait un escalier admissible.

## Règles

- Réunir les droites consécutives colinéaires de même net, couche et largeur
  quand elles couvrent exactement le même cuivre et gardent leurs contacts.
- Remplacer un escalier admissible par un arc tangent et ses deux raccords.
  Les deux directions doivent alterner sur au moins quatre marches intérieures.
  Le tracé sérialisé doit réduire la longueur et les coudes sans perdre ni
  dégrader d’arrivée CMS.
- Les arcs existants restent distincts. Aucune fusion entre arcs.

## Contraintes

Respecter la sélection, les protections, les raccords immédiats des arcs
importés, les ancrages, les obstacles et la connectivité. L’écart de l’arc
reste borné par la demi-largeur et l’ondulation initiale. En mode corridor,
seule la fusion exacte est admise. KRT et le DRC KiCad valident chaque
proposition avant son adoption.

## Stratégie

Après finition CMS et centrage éventuel, reprendre G3.5 sur le cuivre retenu,
puis rechercher les arcs sur le dernier résultat certifié. Réutiliser les
segments produits dans la sélection. Annuler les ajouts intermédiaires
remplacés avant l’unique écriture. Si un contrôle échoue, garder le dernier
résultat certifié. Le solde du budget du clic limite ces deux opérations.

## Six essais sur copies

Référence de mesure `0181141`. I désigne le centrage intra-composant et G la
répartition générale. Les 15 positions physiques se retrouvent dans les deux modes.

| Carte | Mode | Segments avant → après | Coupures ciblées supprimées | Longueur inchangée (mm) | Coudes inchangés |
|---|---|---:|---:|---:|---:|
| Bancouver40 | I | 694 → 691 | 1/1 | 2 552,186900 | 411 |
| Bancouver40 | G | 694 → 691 | 1/1 | 2 552,269724 | 411 |
| Arctyx Nano | I | 804 → 799 | 2/2 | 1 199,219148 | 524 |
| Arctyx Nano | G | 805 → 800 | 2/2 | 1 199,395756 | 525 |
| OM Flexgrid Rigid | I | 807 → 792 | 12/12 | 1 791,480532 | 570 |
| OM Flexgrid Rigid | G | 808 → 793 | 12/12 | 1 792,788813 | 571 |

Chaque paire ciblée est devenue une seule droite de mêmes extrémités.
La comparaison des intervalles sur chaque droite en coordonnées entières
au nanomètre, par net, couche et largeur, confirme l’identité du cuivre.
Vias, connectivité, 1 012 angles d’arrivée CMS et constats DRC sont inchangés.
Aucun arc créé sur ces six cartes de sortie. Le compteur de décalages indique
un de plus par mode sur OM et quelques identifiants de passage changent.
Ces indicateurs dépendent du découpage des segments. Le cuivre est identique.

## Témoin natif KiCad 10.0.8

Un essai séparé appelle la passe finale sur sept droites entre deux pastilles
et deux arcs adjacents sur un autre net. La première fusion réunit les deux
parties du raccord diagonal. La recherche réutilise cette nouvelle droite et
remplace quatre marches par un arc tangent. Il reste deux droites et trois arcs.
Gain de 0,128401 mm, écart maximal de 0,089434 mm pour 0,6 mm de largeur.
Les deux arcs initiaux conservent UUID, début, milieu, fin, couche, net et largeur.
Aucune connexion manquante. Les quatre avertissements de sérigraphie du témoin
sont présents avant et après.

## Conditions et limites

- Même environnement Python que le banc CMS, KRT du banc, `GLOSS_CORE_6B=0`,
  budget de 86 400 s et seuil de gain nul pour étudier la géométrie.
  Le surcoût en temps réel avec accélérateur reste à établir.
- DRC KiCad externe avec remplissage des zones, toutes les erreurs de piste
  et toutes les sévérités. Sur une série préliminaire, KiCad a signalé un
  changement de bibliothèques d’empreintes pendant la récupération DRC de
  Bancouver G. Arrêt après un cycle, +8,934786 mm et quatre arrivées dégradées.
  Les six essais de la version finale ont été relancés, Bancouver G seul
  en premier. Les six ont terminé sans cette erreur. Sa cause reste indéterminée.
- Banc local `kicad_track_gloss_stress/fusions_test_rules2_20261217`, sorties
  `fusion_I1` et `fusion_G1`, témoin `boards/native/fusion_G0`.
  [Liste des tests](../HISTORY/test_rules2.md) et [architecture](../ARCHITECTURE.md).

## Sources consultées

L’instantané RAG `git_kicad_krt_gloss` de `codex/V3.4.4` (`e45ad1b98`)
fournit les antécédents de G3.5 et des arcs dans `docs/reports/G3_5_REPORT.md`,
`docs/HISTORY/2026-12-13-gloss.md` et `tests/test_gloss_v341.py`. Le diagnostic
de la branche repose sur les fichiers locaux `convergence.py`, `guarded_smd.py`,
`dgloss/arc_search.py`, `dgloss/krt_merge.py` et les sorties KiCad comparées.
