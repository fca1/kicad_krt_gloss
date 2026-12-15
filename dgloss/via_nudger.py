"""Repli G3.4 : déplacer un via avec ses deux raccordements, sans poussée."""

from itertools import product
from math import dist

from .execution import perf_counter
from .krt_api import point_to_segment_distance, via_copper_layers
from .physical import ends
from .profiles import bends, connectors, octile, smooth, width_budget
from .reduction_motion import path
from .route_geometry import _segments_for_points


def _targets(origin, a, b, template):
    """Sommets et projections sur les deux trajets octilinéaires minimaux."""
    targets = [a, b, tuple((x + y) / 2 for x, y in zip(a, b))]
    for line in connectors(a, b, template):
        targets.extend(line[1:-1])
        for p, q in zip(line, line[1:]):
            # Un milieu de tronçon peut remplacer deux coudes par un seul
            # sans quitter la famille des trajets de longueur minimale.
            targets.append(tuple((x + y) / 2 for x, y in zip(p, q)))
            dx, dy = q[0] - p[0], q[1] - p[1]
            t = ((origin[0] - p[0]) * dx + (origin[1] - p[1]) * dy) / (dx*dx + dy*dy)
            if 0 < t < 1:
                targets.append((p[0] + t * dx, p[1] + t * dy))
    return tuple(dict.fromkeys(targets))


def _simple(via, tracks, layers):
    """Exclure les contacts supplémentaires, même au milieu d'une piste."""
    touched = []
    center = via.x, via.y
    for s in tracks:
        if s.layer not in layers:
            continue
        a, b = ends(s)
        if point_to_segment_distance(*center, *a, *b) <= (via.size + s.width)/2 + 1e-9:
            if center not in (a, b):
                return False
            touched.append(s.layer)
    return len(touched) == len(set(touched)) == 2


def _rank(lines, prefixes, before, limit, step, origin, pos):
    # Compter les changements de direction, y compris au raccord conservé.
    # Une subdivision colinéaire ne finance jamais un coude supplémentaire.
    after = sum(bends(prefix + line) for prefix, line in zip(prefixes, lines))
    length = sum(dist(a, b) for line in lines for a, b in zip(line, line[1:]))
    cost = length + max(0, after - before) * step
    if limit - cost <= step + 1e-12:
        return None
    return (round(cost, 12), after, sum(map(len, lines)), dist(pos, origin), pos)


def nudges(context, via, chains, anchors, tracks, limit, deadline, accepted):
    """Réduire le déplacement par moitié si toutes les cibles sont refusées."""
    step = context.coord.grid_step
    a, b = anchors
    origin = via.x, via.y
    if (step <= 0 or getattr(via, "free", False) or limit - octile(a, b) <= step + 1e-12
            or any(getattr(s, flag, False) for chain in chains for s in chain
                   for flag in ("held_by", "sense", "locked", "graphic", "gloss_arc_fixed"))):
        return
    layers = via_copper_layers(via, context.pcb_data.board_info.copper_layers)
    if not _simple(via, tracks, layers):
        return
    # Les ancres de degré deux ont un seul prolongement hors de la fenêtre.
    inside = {id(s) for chain in chains for s in chain}
    prefixes = []
    before = 0
    for anchor, chain in zip(anchors, chains):
        line = path(chain, anchor, origin)
        if not line:
            return
        adjacent = [s for s in tracks if id(s) not in inside
                    and s.layer == chain[0].layer and anchor in ends(s)]
        prefix = ()
        if len(adjacent) == 1:
            u, v = ends(adjacent[0])
            prefix = (v if u == anchor else u,)
        prefixes.append(prefix)
        before += bends(prefix + tuple(line))
    targets = _targets(origin, a, b, chains[0][0])
    seen = {origin, a, b}
    fraction = 1.
    while True:
        pending = False
        ranked = []
        for target in targets:
            if deadline is not None and perf_counter() >= deadline:
                return
            pos = tuple(round(x + fraction * (y - x), 6) for x, y in zip(origin, target))
            # Une fraction négligeable ne justifie pas une recherche au nanomètre.
            if dist(origin, pos) < step / 2:
                continue
            pending = True
            if pos in seen:
                continue
            seen.add(pos)
            if limit - octile(a, pos) - octile(b, pos) <= step + 1e-12:
                continue
            options = []
            for anchor, chain in zip(anchors, chains):
                s = chain[0]
                options.append([
                    line
                    for line in connectors(anchor, pos, s)
                    if smooth(line) and all(dist(p, q) >= step - 1e-9
                                            for p, q in zip(line, line[1:]))
                ])
            for lines in product(*options):
                rank = _rank(lines, prefixes, before, limit, step, origin, pos)
                if rank is not None:
                    ranked.append((rank, lines))
        # La première solution validée est la meilleure de ce niveau.
        # Éviter les contrôles KRT et les certificats des solutions dominées.
        for rank, lines in sorted(ranked):
            if deadline is not None and perf_counter() >= deadline:
                return
            yield rank[-1], tuple(
                _segments_for_points(line, s.layer, s.width, s.net_id)
                for line, s in zip(lines, (chains[0][0], chains[1][0])))
            if accepted():
                return
        if not pending:
            return
        fraction /= 2


def allows_nudge(context, chains, anchors, outside, old, moved, candidate, motion, deadline):
    """Check actual contacts, width distribution and joint movement of both arms."""
    layers = via_copper_layers(old, context.pcb_data.board_info.copper_layers)
    if (not width_budget(chains[0] + chains[1], candidate)
            or not _simple(moved, outside + candidate, layers)):
        return False

    paths = []
    for chain, anchor in zip(chains, anchors):
        layer = chain[0].layer
        arm = [s for s in candidate if s.layer == layer]
        # The new arm is ordered from the fixed anchor to the via.
        for sibling in outside:
            if sibling.layer != layer or anchor not in ends(sibling):
                continue
            a, b = ends(sibling)
            if not smooth((b if anchor == a else a, anchor, ends(arm[0])[1])):
                return False
        if motion is not None:
            # The straight-leg certificate would miss the moving elbows.
            paths.append((path(chain, anchor, (old.x, old.y)),
                          path(arm, anchor, (moved.x, moved.y)), chain[0]))
    if motion is None:
        return context.clearance_adapter.via_sweep_clears(old, moved)
    motion.stats["via_checks"] += 1
    return motion.certify(context, paths, old, moved, deadline)
