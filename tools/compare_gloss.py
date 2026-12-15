"""Comparer deux campagnes du banc sur les mêmes copies. Rapport JSON et HTML."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import sys


def draw(a, b):
    # Même cadrage pour les deux versions de la branche.
    xs, ys = zip(*(a+b))
    x, y = min(xs), min(ys)
    w, h = max(xs)-x, max(ys)-y
    unit = max(w/360, h/130, 1)
    def frame(points, color):
        line = " ".join(f"{10+(u-x)/unit:.3f},{10+(v-y)/unit:.3f}" for u,v in points)
        return (f'<svg viewBox="0 0 {20+w/unit} {20+h/unit}" width="390" height="155">'
                f'<polyline points="{line}" fill="none" stroke="{color}" '
                'stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/></svg>')
    return frame(a, "#83551c")+frame(b, "#006658")


def report(before, after, dest, labels=None):
    if __package__:
        from .gloss_quality import compare_files
    else:
        from gloss_quality import compare_files
    left, right = labels or (before.name, after.name)
    rows = {}
    totals = Counter()
    parts = ['<!doctype html><html lang="fr"><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">'
             '<title>Comparaison Gloss</title>',
             '<style>body{font:16px system-ui;margin:2em auto;max-width:920px;color:#18323a}'
             'svg{background:#f5f7f7;margin:.4em;max-width:45%}summary{cursor:pointer;padding:1em}'
             'article{border-top:1px solid #ccc;padding:12px}</style>',
             '<h1>Comparaison des routages</h1>',
             f'<p>À gauche {html.escape(left)} · À droite {html.escape(right)}</p>',
             '<p>Axes des pistes à la même échelle dans chaque paire. Les largeurs et '
             'le cuivre voisin ne sont pas représentés. Seules les branches identifiables '
             'par deux ancrages fixes sont dessinées.</p>']
    for path in sorted(after.rglob("result.json")):
        name = path.parent.relative_to(after)
        original = before / name
        l, r = (json.loads(p.read_bytes()) for p in (original/"result.json", path))
        if not (l['accepted'] and r['accepted'] and l["sha256"] == r["sha256"]):
            raise ValueError(f"Comparaison impossible pour {name}")
        q = compare_files(original/"candidate.kicad_pcb", path.parent/"candidate.kicad_pcb")
        for data, side in [(l, 'source'), (r, 'output')]:
            if q['pads'][side]['sha256'] != data['geometry']['output']['sha256']:
                raise ValueError(f"Empreinte de sortie incorrecte pour {name}")
        rows[name.as_posix()] = q
        pads, routes = q['pads'], q['routes']
        totals.update(routes['changes'])
        totals.update({k:pads[k] for k in ('comparable','improved','degraded','axial_gained')})
        totals.update(lost=len(pads['lost']), added=len(pads['added']))
        opened = " open" if routes["details"] or pads["angles"] else ""
        parts.append(f'<details{opened}><summary>{html.escape(str(name))} · {len(routes["details"])} '
                     f'branches modifiées · {pads["degraded"]} entrées dégradées</summary>')
        parts.append('<p>'+str(routes['changes']['paired'])+' branches appariées. '
                     +str(routes['changes']['unpaired_before'])+' avant et '
                     +str(routes['changes']['unpaired_after'])+' après sans appariement.</p>')
        parts.append('<p>'+ ' · '.join(
            f"{title} {routes['before'].get(k,0)} → {routes['after'].get(k,0)}"
            for k, title in [('straight','Branches droites'),('micro','Microsegments'),
                             ('jogs','Décrochements'),('direct_via_arms','Bras de via directs'),
                             ('short_via_arms','Bras de via courts'),
                             ('median_run_mm','Portion droite médiane (mm)')])+'</p>')
        for k, (a,b) in pads["angles"].items():
            parts.append(f'<p>{html.escape(k)} · {a:g}° → {b:g}°</p>')
        for row in sorted(routes['details'], key=lambda x:-x['delta'].get('bends',0)):
            desc = ', '.join(f"{label} {row['delta'][key]:+d}" for key,label in
                      [('bends','coudes'),('jogs','décrochements'),('micro','microsegments'),
                       ('straight','rectilignes'),('alignment','alignements')] if key in row['delta'])
            parts.append(f'<article>{html.escape(row["net"])} · {html.escape(row["layer"])} '
                         f'· {desc}<br>'+draw(row["before_nm"],row["after_nm"])+'</article>')
        parts.append('</details>')
    if not rows:
        raise ValueError("Campagne vide")
    parts.insert(5, f'<p><b>{totals["paired"]:,} branches appariées</b> · '
        f'{totals["comparable"]} entrées CMS comparées · '
        f'{totals["improved"]} améliorées · {totals["degraded"]} dégradées</p>')
    for ext in (".html",".json"):
        if dest.with_suffix(ext).exists():
            raise FileExistsError(dest.with_suffix(ext))
    dest.with_suffix('.html').write_text("\n".join(parts), encoding='utf-8')
    dest.with_suffix('.json').write_text(json.dumps(dict(totals=totals, boards=rows),
        ensure_ascii=False, indent=2), encoding='utf-8')
    print(len(rows), dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('before','after','output'):
        parser.add_argument(name, type=Path)
    parser.add_argument("--labels", nargs=2, metavar=("AVANT","APRES"))
    args = parser.parse_args()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from kicad_krt_gloss.runtime import configure_krt_runtime
    configure_krt_runtime()
    report(args.before,args.after,args.output,args.labels)
