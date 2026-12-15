"""Comparaison hors chronométrage du cuivre relu, par branche et par pad."""
from collections import Counter, defaultdict
from math import dist
from statistics import median

from dgloss.krt_api import parse_kicad_pcb
from dgloss.smd_metrics import _arc_spans, compare, measure


def point(x, y):
    return round(x * 1e6), round(y * 1e6)


def direction(a, b):
    from math import gcd
    x, y = b[0] - a[0], b[1] - a[1]
    d = gcd(x, y)
    return x // d, y // d


def simplify(line):
    out = []
    for p in line:
        if len(out) > 1 and direction(*out[-2:]) == direction(out[-1], p):
            out.pop()
        out.append(p)
    return tuple(out)


def features(path, step=.1):
    pcb = parse_kicad_pcb(str(path), guide_layer="")
    arcs = _arc_spans(pcb.segments)
    graph = defaultdict(lambda: defaultdict(list))
    stops = defaultdict(set)
    vias = {(v.net_id, point(v.x, v.y)) for v in pcb.vias}
    for net, xy in vias:
        stops[net].add(xy)
    for net, pads in pcb.pads_by_net.items():
        stops[net].update(point(p.global_x, p.global_y) for p in pads)
    for s in pcb.segments:
        if s.graphic:
            continue
        a, b = point(s.start_x, s.start_y), point(s.end_x, s.end_y)
        if id(s) in arcs:
            stops[s.net_id].update((a, b))
        elif a != b:
            adj = graph[s.net_id, s.layer]
            adj[a].append(b)
            adj[b].append(a)
    paths = defaultdict(list)
    counts, lengths = Counter(), []
    for (net, layer), adj in graph.items():
        ends = {p for p in adj if len(adj[p]) != 2 or p in stops[net]}
        for start in sorted(ends):
            for nxt in adj[start]:
                chain = [start, nxt]
                while chain[-1] not in ends:
                    a, b = adj[chain[-1]]
                    chain.append(b if a == chain[-2] else a)
                if start >= chain[-1]:
                    continue
                line = simplify(chain)
                name = getattr(pcb.nets.get(net), 'name', '') or str(net)
                paths[name, layer, start, line[-1]].append(line)
                sizes = [dist(a, b)/1e6 for a, b in zip(line, line[1:])]
                lengths.extend(sizes)
                dirs = [direction(a, b) for a, b in zip(line, line[1:])]
                counts['straight'] += len(line) == 2
                counts['micro'] += sum(s < step - 1e-9 for s in sizes)
                # Deux portions parallèles de même sens séparées par une traverse.
                counts['jogs'] += sum(a == b for a, b in zip(dirs, dirs[2:]))
                for xy, size in ((start, sizes[0]), (line[-1], sizes[-1])):
                    if (net, xy) in vias:
                        counts['via_arms'] += 1
                        counts['short_via_arms'] += size < step - 1e-9
                        counts['direct_via_arms'] += len(line) == 2
    counts.update(branches=sum(map(len, paths.values())), runs=len(lengths))
    counts['longest_run_mm'] = round(max(lengths, default=0.), 6)
    counts['median_run_mm'] = round(median(lengths), 6) if lengths else 0
    return dict(counts), paths


def alignments(old, new):
    # Deux sommets fixes séparés par un détour sont maintenant sur un même
    # tronçon. Les alignements internes sont indépendants du nombre de pads.
    indices = {p:i for i,p in enumerate(old)}
    return sum(a in indices and b in indices and indices[b] > indices[a]+1
               for a, b in zip(new, new[1:]))


def compare_routes(before, after, step=.1):
    a, left = before
    b, right = after
    changes = Counter()
    details = []
    for key in sorted(left.keys() & right.keys()):
        if len(left[key]) != 1 or len(right[key]) != 1:
            continue
        changes['paired'] += 1
        x, y = left[key][0], right[key][0]
        if x == y:
            continue
        def count(line):
            vectors = [direction(u, v) for u, v in zip(line, line[1:])]
            return dict(straight=int(len(line) == 2),
                        micro=sum(dist(u, v) < step*1e6 - .001 for u, v in zip(line, line[1:])),
                        jogs=sum(p == q for p, q in zip(vectors, vectors[2:])),
                        bends=len(line)-2)
        old, new = count(x), count(y)
        delta = {k: new[k]-old[k] for k in old if new[k] != old[k]}
        restored, lost = alignments(x, y), alignments(y, x)
        if restored or lost:
            changes["alignments_restored"] += restored
            changes["alignments_lost"] += lost
        if restored != lost:
            delta["alignment"] = restored - lost
        for field, value in delta.items():
            if field == "alignment":
                continue
            changes[field + ('_added' if value > 0 else '_removed')] += abs(value)
        if delta:
            details.append(dict(net=key[0], layer=key[1], before_nm=x, after_nm=y, delta=delta))
    changes['unpaired_before'] = a['branches'] - changes['paired']
    changes['unpaired_after'] = b['branches'] - changes['paired']
    return dict(before=a, after=b, changes=dict(changes), details=details)


def compare_files(before, after):
    return dict(pads=compare(measure(before), measure(after)),
                routes=compare_routes(features(before), features(after)))
