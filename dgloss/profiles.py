"""Finite octilinear path families with an ordered width profile.

Coordinates are reconstructed on the native nanometre lattice. The search
grid is a minimum new member length, not a snap grid for imported endpoints.
"""

from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
from math import dist, sqrt

from .branches import _pad_stops
from .krt_api import Segment, calculate_route_length
from .physical import ends, key
from .route_geometry import _candidate_segments, _octolinear_points

EPS = 1e-9


def octile(a, b):
    small, large = abs(a[0] - b[0]), abs(a[1] - b[1])
    if small > large:
        small, large = large, small
    return large + (sqrt(2) - 1) * small


def direction(a, b):
    return ((b[0] > a[0]) - (b[0] < a[0]),
            (b[1] > a[1]) - (b[1] < a[1]))


def bends(points):
    dirs = [direction(a, b) for a, b in zip(points, points[1:])]
    return sum(a != b for a, b in zip(dirs, dirs[1:]))


def smooth(points):
    """All new corners, including the two seams, must turn less than 90°."""
    return all(
        (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0
        for a, b, c in zip(points, points[1:], points[2:])
    )


@dataclass(frozen=True)
class Path:
    tracks: tuple
    points: tuple

    def reversed(self):
        return Path(self.tracks[::-1], self.points[::-1])


def paths(context, net, tracks, graph):
    """Simple editable paths, stopping also at *uneditable* incident copper."""
    adj = defaultdict(list)
    movable = set()
    for s in tracks:
        for p in ends(s):
            adj[s.layer, p].append(s)
        if (
            context.segments_editable([s])
            and id(s) not in graph.duplicates
            and not getattr(s, "locked", False)
            and not getattr(s, "graphic", False)
            and not getattr(s, "gloss_arc_fixed", False)
            and _octolinear_points(*ends(s))
            and ends(s)[0] != ends(s)[1]
        ):
            movable.add(id(s))

    def stop(layer, p):
        incident = adj[layer, p]
        return (
            len(incident) != 2
            or (key(p), layer) in graph.stops
            or any(id(s) not in movable for s in incident)
            or _pad_stops(
                context.pcb_data, net, p, layer, max(s.width for s in incident) / 2
            )
        )

    used = set()
    for l, p in sorted(adj):
        if not stop(l, p):
            continue
        for first in adj[l, p]:
            if id(first) not in movable or id(first) in used:
                continue
            s = first
            chain = []
            points = [p]
            while id(s) not in used:
                used.add(id(s))
                chain.append(s)
                a, b = ends(s)
                t = b if a == points[-1] else a
                points.append(t)
                if stop(l, t):
                    break
                s = next(other for other in adj[l, t] if other is not s)
            if points[-1] != p:
                yield Path(tuple(chain), tuple(points))


def connectors(a, b, track):
    seen = set()
    for legs in _candidate_segments(a, b, track.layer, track.width, track.net_id):
        p = (a,) + tuple((round(s.end_x, 6), round(s.end_y, 6)) for s in legs)
        if (
            p[-1] == b
            and p not in seen
            and all(_octolinear_points(u, v) for u, v in zip(p, p[1:]))
        ):
            seen.add(p)
            yield p


def width_budget(old, new, *, allow_widest_growth=False):
    """No increase in cumulative length at or below any source width."""
    levels = {s.width for s in old}
    if allow_widest_growth:
        levels.remove(max(levels))
    for w in levels:
        if (
            sum(dist(*ends(s)) for s in new if s.width <= w)
            > sum(dist(*ends(s)) for s in old if s.width <= w) + 1e-6
        ):
            return False
    return True


def profiles(points, source, step, *, via_leg=False):
    """Try proportional runs and a profile with all slack in widest runs."""
    groups = [
        (w, calculate_route_length(list(g)))
        for w, g in groupby(source, lambda s: s.width)
    ]
    lengths = [dist(a, b) for a, b in zip(points, points[1:])]
    length = sum(lengths)
    if not lengths or min(lengths) < step - EPS or length < len(groups) * step - EPS:
        return
    s = source[0]

    def make(a, b, w):
        return Segment(*a, *b, w, s.layer, s.net_id)

    if len(groups) == 1:
        yield tuple(make(a, b, s.width) for a, b in zip(points, points[1:]))
        return
    total = sum(d for w, d in groups)
    widest = max(w for w, d in groups)
    # Reserve enough room for both ends rounding independently to 1 nm.
    floor = step + 2e-6
    free = length - len(groups) * floor
    wide = sum(d for w, d in groups if w == widest)

    def plans():
        yield [d * length / total for w, d in groups]
        if free >= 0:
            yield [floor + (free * d / wide if w == widest else 0) for w, d in groups]
            weights = [max(0, d - floor) for w, d in groups]
            if sum(weights) > 0:
                yield [floor + free * d / sum(weights) for d in weights]

    seen = set()
    for spans in plans():
        if min(spans) < step - EPS:
            continue
        distances = [0.0]
        for d in spans:
            distances.append(distances[-1] + d)
        new = []
        i = 0
        offset = 0.0
        for a, b, dd in zip(points, points[1:], lengths):
            while i + 1 < len(groups) and distances[i + 1] <= offset + EPS:
                i += 1
            prev = a
            while i + 1 < len(groups) and distances[i + 1] < offset + dd - EPS:
                p = tuple(
                    round(u + (v - u) * (distances[i + 1] - offset) / dd, 6)
                    for u, v in zip(a, b)
                )
                new.append(make(prev, p, groups[i][0]))
                i += 1
                prev = p
            new.append(make(prev, b, groups[i][0]))
            offset += dd
        signature = tuple((ends(t), t.width) for t in new)
        if signature in seen:
            continue
        seen.add(signature)
        if all(
            dist(*ends(t)) >= step - EPS and _octolinear_points(*ends(t)) for t in new
        ) and width_budget(source, new, allow_widest_growth=via_leg):
            yield tuple(new)
