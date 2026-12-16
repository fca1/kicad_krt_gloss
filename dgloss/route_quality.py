"""Compare visible copper on a common board, independently of saved length."""
from collections import defaultdict
from copy import copy
from dataclasses import dataclass, field
from math import dist

from .physical import ends


@dataclass
class Quality:
    sharp: int = 0
    bends: int = 0
    jogs: int = 0
    micro: int = 0
    vias: int = 0
    entries: dict = field(default_factory=dict)
    gaps: dict = field(default_factory=dict)


def spacing(data, config, nets, *, intra_component_only=True):
    """Score only the passages eligible under the selected centering policy."""
    from .centering import _groups, _neighbors
    from .context import build_gloss_context
    ctx = build_gloss_context(copy(data), config, nets)
    result = {}
    for (layer, axis), group in _groups(ctx, float("inf")).items():
        sides = _neighbors(ctx, group, layer, axis, float("inf"),
                           intra_component_only=intra_component_only)
        for key, (left, right) in sides.items():
            _, points = group[key]
            anchors = tuple(sorted((points[0], points[-1])))
            item = key[0], layer, axis, anchors
            # Ambiguous parallel paths cannot be paired across snapshots.
            result[item] = None if item in result else abs(left[0] - right[0])
    return {k: v for k, v in result.items() if v is not None}


def measure(data, step, *, config=None, nets=None, intra_component_only=True):
    """Count ordinary two-leg joints only. Pad and via centres end a run."""
    from .finish_terminals import visible_entries
    vias = getattr(data, "vias", ())
    result = Quality(vias=len(vias))
    stops = {(v.net_id, (round(v.x, 6), round(v.y, 6))) for v in vias}
    graph = defaultdict(list)
    tracks = defaultdict(list)
    for s in data.segments:
        if getattr(s, "graphic", False):
            continue
        a, b = (tuple(round(v, 6) for v in p) for p in ends(s))
        if a == b:
            continue
        tracks[s.net_id].append(s)
        if getattr(s, "gloss_arc_fixed", False):
            stops.update(((s.net_id, a), (s.net_id, b)))
            continue
        graph[s.net_id, s.layer, a].append(b)
        graph[s.net_id, s.layer, b].append(a)
        result.micro += dist(a, b) < step - 1e-9
    for net, pads in getattr(data, "pads_by_net", {}).items():
        if net not in tracks:
            continue
        for pad in pads:
            stops.add((net, (round(pad.global_x, 6), round(pad.global_y, 6))))
        result.entries.update(visible_entries(tracks[net], pads))

    turns = {}
    for (net, layer, p), pair in graph.items():
        if len(pair) != 2 or (net, p) in stops:
            continue
        a, b = pair
        scale = dist(a, p) * dist(b, p)
        cosine = sum((x-z)*(y-z) for x, y, z in zip(a, b, p)) / scale
        if cosine <= -0.999999:
            continue
        result.bends += 1
        result.sharp += cosine >= -1e-6
        turns[net, layer, p] = pair
    for (net, layer, p), pair in turns.items():
        for q in pair:
            other = turns.get((net, layer, q))
            if p >= q or not other:
                continue
            a = pair[1] if pair[0] == q else pair[0]
            b = other[1] if other[0] == p else other[0]
            dot = sum((x-y)*(z-w) for x, y, z, w in zip(p, a, b, q))
            result.jogs += dot > .999999 * dist(a, p) * dist(q, b)
    if config is not None:
        result.gaps = spacing(data, config, nets, intra_component_only=intra_component_only)
    return result


def compare(before, after):
    """Positive means cleaner. Only compare identifiable entries and channels."""
    def improved(left, right, tolerance):
        return sum(int(left[k] > right[k] + tolerance) -
                   int(right[k] > left[k] + tolerance) for k in left.keys() & right.keys())

    return dict(sharp=before.sharp - after.sharp, bends=before.bends - after.bends,
                jogs=before.jogs - after.jogs, micro=before.micro - after.micro,
                vias=before.vias - after.vias,
                entries=improved(before.entries, after.entries, 1e-6),
                balanced=improved(before.gaps, after.gaps, 2e-6))


def preference(delta):
    """Protect sharp corners first, then count improvements, then balance."""
    return (delta["sharp"], sum(delta[k] for k in
            ("bends", "jogs", "micro", "vias", "entries")), delta["balanced"])
