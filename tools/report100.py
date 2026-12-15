"""Publier les mesures vérifiées, sans les projets, fichiers PCB ni journaux KiCad."""
from pathlib import Path
from statistics import median
from math import ceil, dist
from itertools import combinations
import csv
import sys
import json

from bench100 import BASE, ENGINES, SRC, digest
from audit100 import OUT, load

DEST = Path('docs/reports/data/corpus100_20261215')
VERSIONS = ['source', *ENGINES]
PAIRS = list(combinations(VERSIONS, 2))
TIMES = ['engine', 'total', 'native_ms', 'comparisons', 'reimport', 'external']
STATS = ['search_ms', 'g5_algorithm_ms', 'refine_via_algorithm_ms', 'via_reduction_ms']
GEOM = ('mm vias objects arcs bends sharp entries axial branches straight runs jogs micro '
        'via_arms short_via_arms direct_via_arms median_run_mm longest_run_mm pads groups missing').split()
COUNTS = ('comparable improved axial_gained degraded lost added paired unpaired_before '
          'unpaired_after straight_added straight_removed alignments_restored alignments_lost '
          'bends_removed bends_added jogs_removed jogs_added micro_removed micro_added equal_better equal_worse equal_mixed').split()


def valid(row, k):
    if k == 'source':
        return 'source' in row['metrics']
    t = row['trials'][k]
    return t['accepted'] and t['pads_ok']


def near(row, k):
    return row['trials'].get(k, {}).get('stats', {}).get('search_ms', 0) >= 19900


def count(pair, key):
    value = pair.get(key, 0)
    return len(value) if isinstance(value, list) else value


def stats(rows):
    # Intersections explicites, aucun temps imputé aux sorties refusées.
    common = [r for r in rows if all(valid(r, k) for k in VERSIONS)]
    out = dict(n=len(rows), retained=len(common), versions={}, pairs={})
    if not common:
        return out
    for k in VERSIONS:
        m = [r['metrics'][k] for r in common]
        v = out['versions'][k] = {q: sum(x.get(q, 0) for x in m) for q in GEOM
                                  if q not in ('longest_run_mm', 'median_run_mm')}
        v['median_run_mm'] = median(x['median_run_mm'] for x in m)
        v['longest_run_mm'] = max(x['longest_run_mm'] for x in m)
        if k == 'source':
            continue
        t = [r['trials'][k] for r in common]
        for q in TIMES + STATS:
            values = [x.get(q, x['stats'].get(q)) for x in t]
            if None not in values:
                v[q] = sum(values)
        v.update(near=sum(near(r, k) for r in common),
                 median=median(x['total'] for x in t),
                 p95=sorted(x['total'] for x in t)[ceil(.95 * len(t))-1],
                 rejected_g5=sum(len(x['excluded']['g5_rejected_nets']) for x in t),
                 rejected_native=sum(len(x['excluded']['native_drc_rejected_nets']) for x in t))
    for a, b in PAIRS:
        name = a + '_' + b
        p = out['pairs'][name] = {
            k: sum(count(r['pairs'][name], k) for r in common) for k in COUNTS}
        p['identical'] = sum(r['metrics'][a]['copper'] == r['metrics'][b]['copper'] for r in common)
        if a != 'source':
            ratios = [r['trials'][b]['total']/r['trials'][a]['total'] for r in common]
            p.update(faster=sum(x < 1 for x in ratios), median_ratio=median(ratios),
                     faster_5=sum(x <= .95 for x in ratios), slower_5=sum(x >= 1.05 for x in ratios))
        for q in GEOM:
            delta = [round(r['metrics'][b].get(q, 0)-r['metrics'][a].get(q, 0), 6) for r in common]
            p[q + '_up'] = sum(d > 0 for d in delta)
            p[q + '_down'] = sum(d < 0 for d in delta)
    return out


def datasets(rows):
    yield 'all', rows
    yield 'regular', [r for r in rows if r['id'] != '042']
    yield 'control', [r for r in rows if r['control']]
    yield 'other', [r for r in rows if not r['control']]
    for label, flag in [('near', True), ('below', False)]:
        yield label, [r for r in rows if any(near(r, k) for k in ENGINES) == flag]
    low = 0
    for high in (200, 500, 900, 1500, 2500, 4000, 6000):
        yield str(high), [r for r in rows if low < r['seg'] <= high]
        low = high


def length_changes(pair):
    # L'unité des polylignes est le nanomètre. Comparer les longueurs
    # avant de les arrondir, sans privilégier une direction de routage.
    def length(points):
        return sum(dist(a, b) for a, b in zip(points, points[1:]))

    pair.update(equal_better=0, equal_worse=0, equal_mixed=0)
    for branch in pair['details']:
        delta = round(length(branch['after_nm']) - length(branch['before_nm']))
        branch['delta_nm'] = delta
        if not delta:
            signs = {v > 0 if k in ('straight', 'alignment') else v < 0
                     for k, v in branch['delta'].items()}
            key = 'mixed' if len(signs) != 1 else 'better' if True in signs else 'worse'
            pair['equal_' + key] += 1


def export(rows, dest):
    for row in rows:
        for pair in row['pairs'].values():
            length_changes(pair)
    labels = dict(source='Source', v530='5.3.0', v540='5.4.0', lots5='Lots 5')
    with dest.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow(['carte', 'témoin', 'couches', 'version', 'étape', 'validé',
                         *TIMES, *STATS, *GEOM, *['source_' + k for k in COUNTS], 'erreur'])
        for r in rows:
            for k in VERSIONS:
                t = r['trials'].get(k, {})
                m = r['metrics'].get(k)
                p = r['pairs'].get('source_' + k)
                values = [t.get(x) for x in TIMES] + [t.get('stats', {}).get(x) for x in STATS]
                values.extend(m.get(x, 0) if m else None for x in GEOM)
                values.extend(count(p, x) if p else None for x in COUNTS)
                writer.writerow([r['name'], int(r['control']), r['cu'], labels[k],
                                 t.get('stage', ''), int(valid(r, k)),
                                 *[str(round(v, 6)).replace('.', ',') if isinstance(v, float)
                                   else v for v in values], t.get('error', '')])
    with dest.with_name(dest.stem + '_paires.csv').open(
            'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f, delimiter=';')
        writer.writerow(['carte', 'A', 'B', 'validé', 'même cuivre',
                         *['delta_' + q for q in GEOM], *COUNTS])
        for r in rows:
            for a, b in PAIRS:
                usable = valid(r, a) and valid(r, b)
                values = [r['name'], labels[a], labels[b], int(usable)]
                if usable:
                    x, y = r['metrics'][a], r['metrics'][b]
                    values.append(int(x['copper'] == y['copper']))
                    values.extend(str(round(y.get(k, 0) - x.get(k, 0), 6)).replace('.', ',')
                                  for k in GEOM)
                    values.extend(count(r['pairs'][a + '_' + b], k) for k in COUNTS)
                else:
                    values.extend([''] * (1 + len(GEOM) + len(COUNTS)))
                writer.writerow(values)
    layout = Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    note = ('<p>Clôture à 14 h 02 · 297 essais terminés sur 300 · '
            'tildagon_top en cours et exclue des cumuls.</p>'
            if any(r['trials']['lots5']['stage'] == 'pending' for r in rows) else '')
    layout = layout.replace('__STATUS__', note)
    data = json.dumps(rows, separators=(',', ':'), ensure_ascii=False).replace('<', r'\u003c')
    dest.with_suffix('.html').write_text(layout.replace('__BOARDS__', data), encoding='utf-8')
    summary = {k: stats(group) for k, group in datasets(rows)}
    # Les polylignes restent consultables dans le fichier HTML autonome.
    for r in rows:
        for p in r['pairs'].values():
            p['illustrations'] = len(p.pop('details'))
    obj = dict(engines=ENGINES, manifest=digest(BASE/'selection.json'), summaries=summary, boards=rows)
    dest.with_suffix('.json').write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n',
                                        encoding='utf-8')


if __name__ == '__main__':
    rows = [load(p) for p in sorted(OUT.glob('*.json'))]
    selection = load(BASE / 'selection.json')
    if '--snapshot' in sys.argv and not any(r['id'] == '042' for r in rows):
        # Conserver la carte encore en validation, sans inventer de mesure.
        entry = next(r for r in selection if r['id'] == '042')
        trials = {k: dict(accepted=False, stage='pending',
                          error='DRC en cours à la clôture du 15 décembre à 14 h 02')
                  for k in ENGINES}
        rows.append(dict(**entry, trials=trials, metrics={}, pairs={}))
        rows.sort(key=lambda r: r['id'])
    assert len(rows) == len(selection) == 100
    for r, entry in zip(rows, selection):
        assert all(r[k] == v for k, v in entry.items())
        for s, sha in entry['sha'].items():
            assert digest(SRC / (entry['name'] + s)) == sha
    export(rows, DEST)
