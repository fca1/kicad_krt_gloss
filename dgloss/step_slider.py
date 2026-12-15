"""Glissement d'un décrochement sur une portion homogène d'une branche."""

import math

from .corridor import stays_in_corridor
from .execution import perf_counter
from .finish_geometry import NM, length, native, path_grows, quality, simplify
from .krt_api import segment_pad_gap, point_to_segment_distance, segments_intersect
from .krt_clearance import stable_copper_search
from .route_geometry import _pad_holds_point, _segments_for_points, _touches_other_same_net
from .same_net_index import SameNetSegments
from .topology import ReplacementGuard


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _supports(points):
    """Directions primitives et amplitudes entières sur la grille native."""
    for a, b in zip(points, points[1:]):
        x, y = b[0] - a[0], b[1] - a[1]
        n = max(abs(x), abs(y))
        if not n or min(abs(x), abs(y)) not in (0, n):
            return
        yield (x // n, y // n), n


def _families(points, deadline):
    supports = list(_supports(points))
    if len(supports) != len(points) - 1:
        return
    for i in range(1, len(supports) - 1):
        u, height = supports[i]
        lead = supports[i - 1][0]
        if lead != supports[i + 1][0] or not _cross(lead, u):
            continue
        for j in range(i + 2, len(supports)):
            if deadline is not None and perf_counter() >= deadline:
                return
            v, span = supports[j - 1]
            w, tail = supports[j]
            det = _cross(v, w)
            if not det or not _cross(v, u):
                continue
            # On translate les sommets intérieurs de -t*u. À la jonction
            # d'arrivée, t*u = a*v + b*w. Les longueurs des trois arêtes
            # variables deviennent hauteur-t, portée+a et sortie+b.
            # Un déterminant de 2 peut imposer un déplacement de deux nm.
            a, b = _cross(u, w), _cross(v, u)
            divisor = math.gcd(det, a, b)
            stride = abs(det) // divisor
            a, b = a * stride // det, b * stride // det
            limit = height // stride
            if a < 0:
                limit = min(limit, span // -a)
            if b < 0:
                limit = min(limit, tail // -b)
            if limit:
                yield i, j, (u[0] * stride, u[1] * stride), (w[0] * b, w[1] * b), limit


def _slide(points, i, j, shift, end_shift, distance):
    def moved(p, delta):
        return p[0] - distance * delta[0], p[1] - distance * delta[1]

    return simplify(points[:i + 1] + tuple(moved(p, shift) for p in points[i + 1:j])
                    + (moved(points[j], end_shift),) + points[j + 1:])


def _probes(limit, shift, minimum, gain):
    yield limit
    if gain > minimum:
        # Le premier contact peut bloquer la disparition totale. Le pas
        # utile borne l'échantillonnage, jamais les coordonnées des ancrages.
        pitch = max(1, math.floor(minimum / math.hypot(*shift)))
        lower = math.floor(limit * minimum / gain) + 1
        yield from range(limit - pitch, lower, -pitch)
        if lower < limit:
            yield lower


def _window(points, route):
    """Conserver les objets KiCad inchangés aux deux extrémités."""
    lo = 0
    while lo + 1 < len(route) and points[lo + 1] == route[lo + 1]:
        lo += 1
    end = len(points) - 1
    stop = len(route) - 1
    while stop > lo and points[end - 1] == route[stop - 1]:
        end -= 1
        stop -= 1
    return lo, end, route[lo:stop + 1]


def _self_contact(points, width):
    for i, (a, b) in enumerate(zip(points, points[1:])):
        for c, d in zip(points[i + 2:], points[i + 3:]):
            if segments_intersect(*a, *b, *c, *d) or any(
                point_to_segment_distance(*p, *q, *r) <= width
                for p, q, r in ((a, c, d), (b, c, d), (c, a, b), (d, a, b))
            ):
                return True
    return False


@stable_copper_search
def step_replacement(context, chain, net, current, vias, deadline, corridor):
    """Proposer une transformation sans toucher au cuivre ni aux autres nets."""
    source = list(chain.segments)
    if not context.segments_editable(source) or any(getattr(s, key, False) for s in source
           for key in ("held_by", "sense", "locked", "graphic")):
        return None
    pads = context.pcb_data.pads_by_net.get(net, ())
    path = list(chain.points)

    def at_pad(p):
        return any(_pad_holds_point(pad, p, chain.layer, chain.width / 2) for pad in pads)

    if not at_pad(path[0]) and at_pad(path[-1]):
        path.reverse()
        source.reverse()
    points = tuple(map(native, path))
    if len(set(points)) != len(points) or simplify(points) != points:
        return None
    minimum = context.coord.grid_step * NM
    best = None
    guard = None
    for i, j, shift, end_shift, limit in _families(points, deadline):
        if guard is None:
            guard = ReplacementGuard(context.pcb_data, net, current, vias)
            original = length(points)
            sharp = quality(points, (None, None))[2]
        full = _slide(points, i, j, shift, end_shift, limit)
        for t in _probes(limit, shift, minimum, original - length(full)):
            if deadline is not None and perf_counter() >= deadline:
                return best[1:] if best else None
            route = full if t == limit else _slide(points, i, j, shift, end_shift, t)
            gain = original - length(route)
            if gain <= minimum and not (len(route) < len(points)
                    and not path_grows(points, route)):
                break
            # Une ligne redevenue droite reste prioritaire sous le pas.
            rank = (-(gain + (len(points)-len(route))*minimum), len(route))
            if best and rank >= best[0]:
                break
            lo, end, window = _window(points, route)
            if len(set(route)) != len(route) or any(
                math.dist(a, b) < minimum for a, b in zip(window, window[1:])
            ):
                continue
            _, reversals, corners, _, _ = quality(route, (None, None))
            if reversals or corners > sharp:
                continue
            coords = [(x / NM, y / NM) for x, y in window]
            new = _segments_for_points(coords, chain.layer, chain.width, net)
            # KRT mémorise les segments déjà testés sur le cuivre stable.
            # Écarter les trajets bloqués avant de reconstruire l'index
            # du net et de comparer chaque paire de segments et de pastilles.
            if not context.clearance_adapter.connector_clears(new):
                continue
            removed = source[lo:end]
            ids = {id(s) for s in removed}
            outside = SameNetSegments(s for s in current if id(s) not in ids)
            anchors = (path[lo], path[end])
            if (_self_contact(coords, chain.width)
                    or _touches_other_same_net(new, outside, vias, anchors)):
                continue
            if any(segment_pad_gap(*a, *b, pad) <= chain.width / 2
                   for pad in pads if chain.layer in pad.layers or "*.Cu" in pad.layers
                   for a, b in zip(coords, coords[1:])
                   if not any(p in (a, b) and _pad_holds_point(pad, p, chain.layer, chain.width / 2)
                              for p in anchors)):
                continue
            if ((not corridor or stays_in_corridor(context, path[lo:end + 1], new, deadline))
                    and guard(removed, new)):
                best = rank, removed, new
                break
    return best[1:] if best else None
