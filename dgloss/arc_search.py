"""Candidate discovery and KRT checks for the native arc finishing pass."""

from collections import defaultdict
from copy import copy
from time import perf_counter

from .arc_fit import directions, fit, MIN_STEPS, PAIR
from .branches import _pad_stops, elementary_branch_segment_ids
from .certification import _certify_g5_copper, _g5_grade
from .changes import GlossChanges
from .context import build_gloss_context, resolve_gloss_scope
from .route_geometry import _touches_other_same_net


def _chains(board, allowed):
    """Orient maximal paths. Both sides of a stop retain their outer endpoint."""
    nodes = defaultdict(list)
    vias = {complex(v.x, v.y) for v in board.vias}
    for s in board.segments:
        a, b = complex(s.start_x, s.start_y), complex(s.end_x, s.end_y)
        nodes[a, s.layer].append((s, b))
        nodes[b, s.layer].append((s, a))
    joints = set()
    for (p, layer), links in nodes.items():
        if p in vias or len(links) != 2:
            continue
        (a, _), (b, _) = links
        if id(a) not in allowed or id(b) not in allowed:
            continue
        if a.net_id != b.net_id or a.width != b.width:
            continue
        if not _pad_stops(board, a.net_id, (p.real, p.imag), layer, a.width / 2):
            joints.add((p, layer))
    visited = set()
    for node in sorted(nodes, key=lambda x: (x[1], x[0].real, x[0].imag)):
        if node in joints:
            continue
        for edge, point in nodes[node]:
            if id(edge) in visited or id(edge) not in allowed:
                continue
            points, edges = [node[0]], []
            while id(edge) not in visited:
                visited.add(id(edge))
                edges.append(edge)
                points.append(point)
                end = point, edge.layer
                if end not in joints:
                    break
                continuation = next((pair for pair in nodes[end] if pair[0] is not edge), None)
                if continuation is None:
                    break
                edge, point = continuation
            if len(edges) >= MIN_STEPS + 2 and points[0] != points[-1]:
                yield points, edges


def candidates(board, initial, net_ids, excluded_net_ids, seeds, deadline,
               protect_diff_pairs=True, *, generated=(), layers=None):
    nets, _, _ = resolve_gloss_scope(initial, net_ids, excluded_net_ids, protect_diff_pairs)
    scope = set(nets)
    # Les remplacements héritent de la sélection, jamais les autres branches
    # du même net. Les cordes d'un arc importé ne sont pas des pistes droites.
    editable = (elementary_branch_segment_ids(initial, seeds)[0] if seeds
                else set(map(id, initial.segments)))
    if seeds and not editable:
        return []
    editable = editable.union(map(id, generated))
    allowed = {id(s) for s in board.segments if id(s) in editable and s.net_id in scope
               and (not layers or s.layer in layers)
               and not getattr(s, "graphic", False) and not getattr(s, "locked", False)
               and not getattr(s, "held_by", "") and not getattr(s, "sense", "")
               and not getattr(s, "gloss_arc_fixed", False)}
    bends = []
    for points, edges in _chains(board, allowed):
        axes = list(directions(points))
        # Last possible endpoint for each alternating run, in linear time.
        ends = list(range(PAIR, len(edges) + PAIR))
        for index in reversed(range(len(edges) - PAIR)):
            if axes[index] == axes[index + PAIR]:
                ends[index] = ends[index + 1]
        for start in range(len(edges) - MIN_STEPS - 1):
            stop = ends[start] - (ends[start] - start) % PAIR
            for end in range(stop, start + MIN_STEPS + 1, -PAIR):
                if perf_counter() >= deadline:
                    return sorted(bends, key=lambda b: (-len(b.removed), b.error, b.arc.start))
                bend = fit(points[start:end + 1], edges[start:end])
                if bend:
                    bends.append(bend)
                    break
    return sorted(bends, key=lambda b: (-len(b.removed), b.error, b.arc.start))


def _detached(board):
    trial = copy(board)
    trial._plane_fill_models = {}
    trial._foreign_seg_arr_cache = trial._gloss_views = None
    trial._gloss_reference_grades = {}
    return trial


def reserve_selected_bends(data, *, net_ids, excluded_net_ids, seed_segments,
                           deadline=float("inf"), protect_diff_pairs=True):
    """Keep a selected stair-step intact until the native finishing pass.

    On a short selection G3 can consume the whole bend before it is fitted.
    Reserve only the spans explicitly hit by the selection, on this import.
    The remaining copper is still editable and all validations still apply.
    """
    selected = {id(s) for s in seed_segments}
    bends = candidates(data, data, net_ids, excluded_net_ids, seed_segments,
                       deadline=deadline, protect_diff_pairs=protect_diff_pairs)
    reserved = set()
    for bend in bends:
        ids = {id(s) for s in bend.removed}
        if ids & selected and not ids & reserved:
            reserved.update(ids)
    data.gloss_reserved_bends = reserved


def checked_bends(board, config, bends):
    """Check interactions jointly on detached KRT copper, including zone owners."""
    if not bends:
        return []
    trial = _detached(board)
    context = build_gloss_context(trial, config, {b.arc.net_id for b in bends})
    used, chosen, changes = set(), [], []
    for bend in bends:
        ids = {id(s) for s in bend.removed}
        if ids & used:
            continue
        net = bend.arc.net_id
        chords = bend.arc.chords()
        if len(chords) < 2:
            continue
        first, last = bend.leads
        added = [first, *chords, last]
        others = [s for s in trial.segments if s.net_id == net and id(s) not in ids]
        anchors = [(first.start_x, first.start_y), (last.end_x, last.end_y)]
        # A nearby via may already touch the end of the unchanged stub.
        # Only that physical contact is guaranteed to survive the trim.
        vias = [v for v in trial.vias if v.net_id == net and not any(
            abs(complex(v.x - x, v.y - y)) < (v.size + first.width) / 2 - 1e-6
            for x, y in anchors)]
        if any(_touches_other_same_net(path, others, vias, anchors)
               for path in (bend.removed, added)):
            continue
        with context.clearance_adapter.stable_copper():
            if not context.clearance_adapter.connector_clears(added):
                continue
        context.apply_replacement(list(bend.removed), added, [], [])
        changes.extend(dict(old=s) for s in bend.removed)
        changes.extend(dict(new=s) for s in added)
        chosen.append(bend)
        used.update(ids)
    if chosen:
        original = _detached(board)
        affected = {b.arc.net_id for b in chosen} | {z.net_id for z in board.zones if z.net_id}
        before = {n: _g5_grade(original, n) for n in affected}
        with context.clearance_adapter.stable_copper():
            _certify_g5_copper(context, before, GlossChanges(changes, []), grade=_g5_grade)
    return chosen
