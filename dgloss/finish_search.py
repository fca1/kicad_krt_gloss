"""Fit complete track spans between electrical anchors, splitting blocked spans."""

import math
from collections import defaultdict
from functools import lru_cache
from .board_views import board_views
from .chain_topology import _simple_chains
from .corridor import stays_in_corridor
from .execution import perf_counter
from .finish_terminals import entries_allow, exit_error, pad_axis, preserves_exit
from .finish_geometry import NM, native, quality, shortest_forms, simplify, length
from .krt_api import point_to_pad_distance, segment_pad_gap
from .route_geometry import _segments_for_points, _touches_other_same_net
from .same_net_index import SameNetSegments
from .topology import ReplacementGuard


def fit_chain(context, chain, net, options, deadline, *, entries_only=False):
    pcb = context.pcb_data
    views = board_views(pcb)
    pads = pcb.pads_by_net.get(net, ())
    points = tuple(map(native, chain.points))
    # Bound recursion by physical bends. Retain the indices of native segments.
    compact = simplify(points)
    if len(set(points)) != len(points) or len(compact) < 2 or (entries_only and len(compact) == 2):
        return
    indices = {point: index for index, point in enumerate(points)}
    stack = [(0, len(compact) - 1)]
    while stack and perf_counter() < deadline:
        lo, hi = stack.pop()
        first, last = indices[compact[lo]], indices[compact[hi]]
        source = chain.segments[first:last]
        if any(getattr(s, "held_by", "") or getattr(s, "sense", "") for s in source):
            continue
        original = compact[lo : hi + 1]
        terminals = tuple(
            pad_axis(pads, p, chain.layer) if options.optimize_pad_approaches else None
            for p in (original[0], original[-1])
        )
        if entries_only and not any(terminals):
            continue
        if entries_only and not any(
            (exit_error(route, terminal) or 0) > 1e-9
            for route, terminal in zip((original, original[::-1]), terminals)
        ):
            continue
        axes = tuple(t[0] if t else None for t in terminals)
        if last - first == 1 and not any(terminals):
            continue
        # Anchor contacts can split chains at width transitions and at pads.
        # Grade the physical turn across that boundary using current neighbours.
        current = views.segments(net)
        removed = {id(s) for s in source}
        outside_segments = [s for s in current if id(s) not in removed]
        ends = {original[0]: [], original[-1]: []}
        for s in outside_segments:
            if s.layer != chain.layer:
                continue
            a, b = native((s.start_x, s.start_y)), native((s.end_x, s.end_y))
            if a in ends:
                ends[a].append(b)
            if b in ends:
                ends[b].append(a)
        left = tuple(ends[original[0]]) if len(ends[original[0]]) == 1 else ()
        right = tuple(ends[original[-1]]) if len(ends[original[-1]]) == 1 else ()

        # A stub wholly inside the terminal pad has no visible tangent.
        for index, adjacent in enumerate((left, right)):
            if terminals[index] and adjacent:
                pad = terminals[index][3]
                if (
                    point_to_pad_distance(adjacent[0][0] / NM, adjacent[0][1] / NM, pad)
                    <= 1e-8
                ):
                    if index == 0:
                        left = ()
                    else:
                        right = ()
        if all(terminals) and terminals[0][3] is terminals[1][3]:
            continue

        clearance = context.clearance_adapter._effective_clearance(net, chain.layer)
        lead_margin = max(clearance, chain.width) * NM

        if not hasattr(context, "footprint_pads"):
            context.footprint_pads = defaultdict(list)
            for net_pads in pcb.pads_by_net.values():
                for pad in net_pads:
                    context.footprint_pads[pad.component_ref].append(pad)
        nearby = []
        for terminal in terminals:
            if not terminal:
                nearby.append(())
                continue
            _, half_long, half_short, pad = terminal
            radius = (half_long + half_short) / NM + 2 * (chain.width + clearance)
            nearby.append(
                tuple(
                    p
                    for p in context.footprint_pads[pad.component_ref]
                    if p.net_id != net
                    and (chain.layer in p.layers or "*.Cu" in p.layers)
                    and point_to_pad_distance(pad.global_x, pad.global_y, p) <= radius
                )
            )

        @lru_cache(maxsize=None)
        def exits(path):
            return exit_error(path, terminals[0]), exit_error(path[::-1], terminals[1])

        @lru_cache(maxsize=None)
        def score(path):
            combined = simplify(left + path + right)
            _, reversals, sharp, bends, distance = quality(combined, (None, None))
            errors = tuple(error for error in exits(path) if error is not None)
            alignment = (sum(error > 1e-9 for error in errors), round(sum(errors), 9))
            # Compare the exposed approach near the pad to neighbouring pads.
            # Once there is a spare trace width, more empty space adds no benefit.
            reserve = chain.width
            for terminal, neighbours, a, b in zip(
                terminals, nearby, (path[0], path[-1]), (path[1], path[-2])
            ):
                if not neighbours:
                    continue
                reach = min(
                    1.0, (terminal[1] + terminal[2] + lead_margin) / math.dist(a, b)
                )
                x, y = a[0] / NM, a[1] / NM
                end_x = x + (b[0] - a[0]) * reach / NM
                end_y = y + (b[1] - a[1]) * reach / NM
                for other in neighbours:
                    gap = segment_pad_gap(x, y, end_x, end_y, other) - chain.width / 2
                    reserve = min(
                        reserve,
                        gap - max(clearance, getattr(other, "local_clearance", 0.0)),
                    )
            return reversals, sharp, alignment, bends, -round(reserve * NM), distance

        baseline = score(original)
        forms = set(shortest_forms(original[0], original[-1]))
        # An axial lead must extend beyond the pad by at least the track width
        # and the required clearance before its first bend.
        allowance = 0
        axial_leads = [[], []]
        for i, terminal in enumerate(terminals):
            if not terminal or baseline[2][0] == 0:
                continue
            axis, half_length, half_width, _pad = terminal
            endpoint, other = (
                (original[0], original[-1]) if i == 0 else (original[-1], original[0])
            )
            # A rotated footprint may have no exactly axial octilinear edge.
            # Use the closest legal direction and grade its actual exit angle.
            unit_step = round(math.atan2(axis[1], axis[0]) / (math.pi / 4))
            direction = (
                round(math.cos(unit_step * math.pi / 4)),
                round(math.sin(unit_step * math.pi / 4)),
            )
            norm = math.hypot(*direction)
            allowance = max(allowance, half_width)
            for margin in (lead_margin, context.coord.grid_step * NM):
                step = math.ceil((half_length + margin) / norm)
                projection = sum(
                    (o - e) * d for e, o, d in zip(endpoint, other, direction)
                )
                if projection == 0:
                    continue
                sign = 1 if projection > 0 else -1
                lead = tuple(x + sign * step * d for x, d in zip(endpoint, direction))
                if lead in axial_leads[i]:
                    continue
                axial_leads[i].append(lead)
                for tail in shortest_forms(lead, other):
                    path = simplify((endpoint,) + tail)
                    forms.add(path if i == 0 else path[::-1])
        # A lead at just one end can force an oblique entry at the other.
        # Join the exposed axial leads directly, retaining both pad centres.
        for first_lead in axial_leads[0]:
            for last_lead in axial_leads[1]:
                if first_lead == last_lead:
                    continue
                for middle in shortest_forms(first_lead, last_lead):
                    forms.add(simplify((original[0],) + middle + (original[-1],)))
        routes = sorted(forms, key=lambda route: (score(route), route))
        for route in routes:
            if not all(
                preserves_exit(a, b) for a, b in zip(exits(original), exits(route))
            ):
                continue
            candidate_score = score(route)
            # When polishing a 0.1.6 reduction, keep its length and its
            # bend count, including turns across the fixed span boundaries.
            if entries_only and (
                candidate_score[2] >= baseline[2]
                or candidate_score[3] > baseline[3]
                or length(route) > length(original) + 0.01
            ):
                continue
            if (
                candidate_score[2] < baseline[2]
                and candidate_score[3] > baseline[3]
                and candidate_score[:2] >= baseline[:2]
                and candidate_score[1] > 0
                and not (all(terminals) and candidate_score[2][0] == 0)
            ):
                continue
            excess = length(route) - length(original)
            if excess > 0.01 and (
                excess > allowance or candidate_score[2] >= baseline[2]
            ):
                continue
            if len(set(route)) != len(route) or quality(route, axes)[1]:
                continue
            same_geometry = route == original
            if candidate_score >= baseline and not (
                same_geometry and len(source) > len(route) - 1
            ):
                continue
            if any(
                math.dist(a, b) < context.coord.grid_step * NM - 0.01
                for a, b in zip(route, route[1:])
            ):
                continue
            coords = [(x / NM, y / NM) for x, y in route]
            new = _segments_for_points(coords, chain.layer, chain.width, net)
            vias = views.vias(net)
            outside = SameNetSegments(outside_segments)
            if _touches_other_same_net(new, outside, vias, (coords[0], coords[-1])):
                continue
            # A same-net pad is still an obstacle away from the terminals.
            if any(
                segment_pad_gap(s.start_x, s.start_y, s.end_x, s.end_y, p)
                <= chain.width / 2
                for p in pads
                if (chain.layer in p.layers or "*.Cu" in p.layers)
                and all(
                    point_to_pad_distance(*end, p) > chain.width / 2
                    for end in (coords[0], coords[-1])
                )
                for s in new
            ):
                continue
            if not context.thermal_contacts.allows(new):
                continue
            with context.clearance_adapter.stable_copper():
                if not context.clearance_adapter.connector_clears(new):
                    continue
                if options.stay_in_corridor and not stays_in_corridor(
                    context, chain.points[first : last + 1], new, deadline
                ):
                    continue
            if not ReplacementGuard(pcb, net, current, vias)(source, new):
                continue
            if not entries_allow(pads, current, outside_segments + new):
                continue
            context.apply_replacement(source, new)
            context.finish_pad_gain += baseline[2][0] - candidate_score[2][0]
            context.finish_extra_mm += max(0.0, excess / NM)
            break
        else:
            if hi - lo > 2:
                mid = (lo + hi) // 2
                stack.extend(((mid, hi), (lo, mid)))


def fit_tracks(context, net, options, deadline, *, entries_only=False):
    for chain in _simple_chains(
        context.pcb_data,
        net,
        context.editable_segment_ids,
        include_single=options.optimize_pad_approaches and not entries_only,
    ):
        if perf_counter() >= deadline:
            return
        fit_chain(context, chain, net, options, deadline, entries_only=entries_only)
