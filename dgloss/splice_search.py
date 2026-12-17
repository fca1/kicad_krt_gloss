"""Search whole-chain replacements built by splicing octilinear subpaths."""

import math
from itertools import chain as sequence

from .board_views import board_views
from .chain_topology import _simple_chains
from .corridor import stays_in_corridor
from .execution import perf_counter
from .finish_refine import turns
from .finish_geometry import (NM, descending_lattice, length, native, path_grows,
                              quality, shortest_forms, simplify)
from .finish_terminals import entries_allow, exit_error, pad_axis, preserves_exit, visible_entries
from .krt_api import SpatialIndex, point_to_pad_distance, segment_pad_gap
from .route_geometry import (
    _octolinear_points,
    _segments_for_points,
    _touches_other_same_net,
)
from .same_net_index import SameNetSegments
from .topology import ReplacementGuard


def expanded_pad(pad, radius):
    """Use KRT's rotated and polygon-aware bounds, with 1 nm extra slack."""
    dx, dy = SpatialIndex._pad_half_extents(pad)
    dx += radius + 1e-6
    dy += radius + 1e-6
    return (pad.global_x - dx, pad.global_x + dx,
            pad.global_y - dy, pad.global_y + dy, pad)


def touches_pad(segment, bounds):
    x, y, u, v = segment.start_x, segment.start_y, segment.end_x, segment.end_y
    left, right = sorted((x, u))
    top, bottom = sorted((y, v))
    return any(lo <= right and hi >= left and upper <= bottom and lower >= top
               and segment_pad_gap(x, y, u, v, pad) <= segment.width / 2
               for lo, hi, upper, lower, pad in bounds)


def terminal_paths(start, end, terminal, margin):
    """Leave a pad on its closest octilinear axis before joining the other end."""
    if terminal is None:
        return
    axis, radius, _, _ = terminal
    angle = round(math.atan2(axis[1], axis[0]) / (math.pi / 4)) * math.pi / 4
    dx, dy = round(math.cos(angle)), round(math.sin(angle))
    step = math.ceil((radius + margin) / math.hypot(dx, dy))
    for sign in (-1, 1):
        lead = start[0] + sign * step * dx, start[1] + sign * step * dy
        for tail in shortest_forms(lead, end):
            yield simplify((start,) + tail)


def corner_cuts(path, pitch, deadline):
    """Walk both perpendicular supports at the routing pitch."""
    for i in range(1, len(path) - 1):
        a, b, c = path[i - 1 : i + 2]
        ux, uy = a[0] - b[0], a[1] - b[1]
        vx, vy = c[0] - b[0], c[1] - b[1]
        if ux * vx + uy * vy != 0:
            continue
        u, v = max(abs(ux), abs(uy)), max(abs(vx), abs(vy))
        if (
            not u
            or not v
            or any(x % n for x, n in ((ux, u), (uy, u), (vx, v), (vy, v)))
        ):
            continue
        support = math.hypot(ux // u, uy // u)
        # A complete trim can merge with the adjacent leg. Partial trims
        # must preserve both leads and a diagonal of at least one grid step.
        low = math.ceil(pitch / (support * math.sqrt(2)))
        high = min(u, v) - math.ceil(pitch / support)
        for step in sequence((min(u, v),), descending_lattice(low, high, pitch / support)):
            if perf_counter() >= deadline:
                return
            near = b[0] + ux // u * step, b[1] + uy // u * step
            far = b[0] + vx // v * step, b[1] + vy // v * step
            yield simplify(path[:i] + (near, far) + path[i + 1 :])


def splice_paths(path, terminals, margin, pitch, deadline):
    # Evaluate overlapping windows as well as the entire chain. Keeping the
    # untouched prefix and suffix provides escape points around obstacles.
    margins = (margin, pitch)
    yield from corner_cuts(path, pitch, deadline)
    size = len(path)
    for first in range(size - 1):
        for last in range(size - 1, first, -1):
            if perf_counter() >= deadline:
                return
            a, b = path[first], path[last]
            choices = shortest_forms(a, b) if last > first + 1 else []
            if first == 0:
                for lead_margin in margins:
                    choices.extend(terminal_paths(a, b, terminals[0], lead_margin))
            if last == size - 1:
                for lead_margin in margins:
                    choices.extend(
                        route[::-1]
                        for route in terminal_paths(b, a, terminals[1], lead_margin)
                    )
            for route in choices:
                yield simplify(path[:first] + route + path[last + 1 :])


def improve_chain(context, net, chain, options, deadline, *, smd_only=False, polish=False,
                  targets=None, entries=None):
    pcb = context.pcb_data
    path = simplify(tuple(map(native, chain.points)))
    # La finition CMS peut reprendre une diagonale droite après convergence.
    # La passe de simplification conserve les critères de la V5.8.0.
    if polish and len(path) == 2:
        return
    if (
        len(path) < 2
        or len(set(path)) != len(path)
        or any(
            getattr(s, "held_by", "") or getattr(s, "sense", "") for s in chain.segments
        )
    ):
        return
    pads = pcb.pads_by_net.get(net, ())
    terminals = tuple(
        pad_axis(pads, p, chain.layer) if options.optimize_pad_approaches else None
        for p in (path[0], path[-1])
    )

    def errors(route):
        return exit_error(route, terminals[0]), exit_error(route[::-1], terminals[1])

    original_errors = errors(path)
    if targets is not None and not any(
        t and (id(t[3]), chain.layer) in targets for t in terminals
    ):
        return
    if smd_only and not any(e is not None and e > 1e-9 for e in original_errors):
        return
    original_quality = quality(path, (None, None))
    original_length = length(path)
    if polish:
        if (not path_grows(shortest_forms(path[0], path[-1])[0], path)
                and len(path) <= 3 and not any(e and e > 1e-9 for e in original_errors)):
            return
    margin = (
        max(
            context.clearance_adapter._effective_clearance(net, chain.layer),
            chain.width,
        )
        * NM
    )
    ranked = []
    min_edge = round(context.coord.grid_step * NM)
    seen = {path}
    for route in splice_paths(path, terminals, margin, context.coord.grid_step * NM, deadline):
        if perf_counter() >= deadline:
            return
        if route in seen:
            continue
        seen.add(route)
        if len(set(route)) != len(route):
            continue
        if any(math.dist(a, b) < min_edge for a, b in zip(route, route[1:])):
            continue
        candidate_errors = errors(route)
        if not all(
            preserves_exit(a, b) for a, b in zip(original_errors, candidate_errors)
        ):
            continue
        angle_gain = sum(
            a - b
            for a, b in zip(original_errors, candidate_errors)
            if a is not None and b is not None
        )
        if smd_only and angle_gain <= 1e-9:
            continue
        _, reverse, sharp, bends, distance = quality(route, (None, None))
        _, old_reverse, old_sharp, old_bends, old_distance = original_quality
        if polish and bends > old_bends:
            continue
        if reverse > old_reverse or sharp > old_sharp:
            continue
        if not smd_only:
            allowance = max((t[2] for t, a, b in zip(terminals, original_errors, candidate_errors)
                             if t and a is not None and b is not None and a > b + 1e-9), default=0)
            if path_grows(path, route) and (
                    not allowance or length(route) - original_length > allowance):
                continue
            if bends > old_bends and sharp >= old_sharp and (angle_gain <= 1e-9 or sharp > 0):
                continue
        if (
            round(angle_gain, 9),
            old_distance - distance,
            old_bends - bends,
            old_sharp - sharp,
        ) <= (0, 0, 0, 0):
            continue
        ranked.append((-round(angle_gain, 9), sharp, bends, distance, route))
    if not ranked:
        return
    views = board_views(pcb)
    current, vias = views.segments(net), views.vias(net)
    removed = {id(s) for s in chain.segments}
    outside = [s for s in current if id(s) not in removed]
    neighbours = SameNetSegments(outside)
    guard = ReplacementGuard(pcb, net, current, vias)
    anchors = (chain.points[0], chain.points[-1])
    other_pads = [
        expanded_pad(p, chain.width / 2)
        for p in pads
        if (chain.layer in p.layers or "*.Cu" in p.layers)
        and all(point_to_pad_distance(*end, p) > chain.width / 2 for end in anchors)
    ]
    for _, _, _, _, route in sorted(ranked):
        if perf_counter() >= deadline:
            return
        coords = [(x / NM, y / NM) for x, y in route]
        if not all(_octolinear_points(a, b) for a, b in zip(coords, coords[1:])):
            continue
        new = _segments_for_points(coords, chain.layer, chain.width, net)
        if _touches_other_same_net(new, neighbours, vias, anchors) or any(
            touches_pad(s, other_pads) for s in new
        ):
            continue
        if not context.thermal_contacts.allows(new):
            continue
        with context.clearance_adapter.stable_copper():
            if not context.clearance_adapter.connector_clears(new):
                continue
            if options.stay_in_corridor and not stays_in_corridor(
                context, chain.points, new, deadline
            ):
                continue
        if smd_only or polish:
            old_sharp, old_bends = turns(current, vias, pads)
            new_sharp, new_bends = turns(outside + new, vias, pads)
            if new_sharp > old_sharp or (polish and new_bends > old_bends):
                continue
        after = None
        if targets is not None:
            # Seule une arrivée visible de cette chaîne justifie le raccord.
            # Une amélioration ailleurs sur le même net ne suffit pas.
            after = visible_entries(outside + new, pads)
            ends = ((id(t[3]), chain.layer) for t in terminals if t)
            if not any(key in targets and key in after and after[key] < targets[key] - 1e-9
                       for key in ends):
                continue
        if not guard(chain.segments, new) or not entries_allow(
            pads, current, outside + new, before=entries, after=after
        ):
            continue
        context.apply_replacement(chain.segments, new)
        context.finish_extra_mm += max(0.0, length(route) - original_length) / NM
        context.finish_pad_gain += sum(
            a is not None and a > 1e-9 and b is not None and b <= 1e-9
            for a, b in zip(original_errors, errors(route))
        )
        return


def search_tracks(context, net, options, deadline, *, smd_only=False, polish=False):
    if smd_only and (not options.optimize_pad_approaches
                     or not context.pcb_data.pads_by_net.get(net)):
        return
    chains = _simple_chains(
        context.pcb_data,
        net,
        context.editable_segment_ids,
        include_single=options.optimize_pad_approaches and not polish,
    )
    revision = targets = entries = None
    for chain in chains:
        if perf_counter() >= deadline:
            return
        if smd_only and revision is not context.pcb_data.segments:
            revision = context.pcb_data.segments
            owners = {}
            entries = visible_entries(board_views(context.pcb_data).segments(net),
                                      context.pcb_data.pads_by_net[net], owners=owners)
            targets = {key: error for key, error in entries.items() if error > 1e-9}
            if not targets:
                return
            crossing_ids = {id(owners[key]) for key in targets}
        # A retained crossing keeps its error or becomes ambiguous. Neither
        # can improve a unique target. Rebuild on every copper replacement.
        if smd_only and not any(id(s) in crossing_ids for s in chain.segments):
            continue
        improve_chain(context, net, chain, options, deadline, smd_only=smd_only,
                      polish=polish, targets=targets, entries=entries)
