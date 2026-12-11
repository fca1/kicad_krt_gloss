"""Continuous shortening of octilinear spans between fixed electrical anchors."""

import math

from .board_views import board_views
from .chain_topology import _simple_chains
from .corridor import stays_in_corridor
from .execution import perf_counter
from .finish_geometry import NM, length, native, quality, simplify
from .finish_terminals import entries_allow, exit_error, pad_axis, preserves_exit
from .krt_clearance import stable_copper_search
from .krt_api import point_to_pad_distance, segment_pad_gap
from .route_geometry import _segments_for_points, _touches_other_same_net
from .same_net_index import SameNetSegments
from .segment_sliding import slide_interval, slide_length_rate, slide_segment
from .topology import ReplacementGuard

# Adjacent supports are separated by 45 degrees. The coefficients below
# are integer lattice steps, including on diagonal supports.
_DIRECTIONS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _families(a, b):
    """For u,v,w in angular order, solve b-a = i*u + j*v + k*w.

    Only j is free. Increasing it replaces two orthogonal legs by their
    bisector, strictly decreasing length up to the first vanishing leg.
    """
    delta = (b[0] - a[0], b[1] - a[1])
    for index, v in enumerate(_DIRECTIONS):
        u, w = _DIRECTIONS[index - 1], _DIRECTIONS[(index + 1) % 8]
        det = _cross(u, w)
        x, y = _cross(delta, w), _cross(u, delta)
        if min(x, y) <= 0:
            continue
        uv, vw = _cross(u, v), _cross(v, w)
        high = min(x // vw, y // uv)
        for first, last, start, end, rate1, rate2 in (
            (u, w, x, y, vw, uv),
            (w, u, y, x, uv, vw),
        ):

            def route(
                j,
                first=first,
                last=last,
                start=start,
                end=end,
                rate1=rate1,
                rate2=rate2,
                det=det,
            ):
                i, k = (start - j * rate1) / det, (end - j * rate2) / det
                p = (a[0] + round(i) * first[0], a[1] + round(i) * first[1])
                q = (b[0] - round(k) * last[0], b[1] - round(k) * last[1])
                return simplify((a, p, q, b))

            yield high, route


def _slides(source, minimum):
    if len(source) != 3:
        return
    rate = slide_length_rate(*source)
    if rate is None or abs(rate) < 1e-9:
        return
    interval = slide_interval(*source, minimum_length=minimum / NM)
    if interval is None:
        return
    bound = interval.maximum if rate < 0 else -interval.minimum
    if not math.isfinite(bound) or bound * abs(rate) * NM <= minimum:
        return

    def route(j):
        slide = slide_segment(*source, math.copysign(j / NM, -rate))
        if slide is None:
            return ()
        segs = slide.segments
        return (native((segs[0].start_x, segs[0].start_y)),) + tuple(
            native((s.end_x, s.end_y)) for s in segs
        )

    yield math.floor(bound * NM), route


@stable_copper_search
def _fit(context, chain, net, deadline, options):
    pcb = context.pcb_data
    views = board_views(pcb)
    current, vias = views.segments(net), views.vias(net)
    pads = pcb.pads_by_net.get(net, ())
    points = tuple(map(native, chain.points))
    if len(set(points)) != len(points):
        return False
    axis = tuple(
        pad_axis(pads, p, chain.layer) if options.optimize_pad_approaches else None
        for p in (points[0], points[-1])
    )
    previous_exits = (exit_error(points, axis[0]), exit_error(points[::-1], axis[1]))
    minimum = context.coord.grid_step * NM
    guard = ReplacementGuard(pcb, net, current, vias)
    # Start from the pad, and use larger spans first within a given window.
    order = range(len(points) - 2)
    if axis[1] and not axis[0]:
        order = reversed(order)
    for i in order:
        for j in range(len(points) - 1, i + 1, -1):
            if perf_counter() >= deadline:
                return False
            source = chain.segments[i:j]
            if any(
                getattr(s, "held_by", "") or getattr(s, "sense", "") for s in source
            ):
                continue
            original = points[i : j + 1]
            old_length = length(original)
            dx, dy = sorted(
                (
                    abs(original[-1][0] - original[0][0]),
                    abs(original[-1][1] - original[0][1]),
                )
            )
            if old_length - (dy + (math.sqrt(2) - 1) * dx) <= minimum:
                continue
            ids = {id(s) for s in source}
            outside = SameNetSegments(s for s in current if id(s) not in ids)
            anchors = (chain.points[i], chain.points[j])
            old_turns = quality(simplify(points[max(i - 1, 0) : j + 2]), (None, None))[
                1:3
            ]
            best_length, best = old_length, None

            def feasible(route):
                nonlocal best_length, best
                if len(route) < 2:
                    return False
                distances = [math.dist(a, b) for a, b in zip(route, route[1:])]
                distance = sum(distances)
                if old_length - distance <= minimum or min(distances) < minimum - 0.01:
                    return False
                if any(
                    min(
                        abs(a[0] - b[0]),
                        abs(a[1] - b[1]),
                        abs(abs(a[0] - b[0]) - abs(a[1] - b[1])),
                    )
                    != 0
                    for a, b in zip(route, route[1:])
                ):
                    return False
                turns = quality(
                    simplify(points[max(i - 1, 0) : i] + route + points[j + 1 : j + 2]),
                    (None, None),
                )[1:3]
                if any(new > old for old, new in zip(old_turns, turns)):
                    return False
                trial = points[:i] + route + points[j + 1 :]
                errors = (exit_error(trial, axis[0]), exit_error(trial[::-1], axis[1]))
                if not all(
                    preserves_exit(a, b) for a, b in zip(previous_exits, errors)
                ):
                    return False
                new = _segments_for_points(
                    [(x / NM, y / NM) for x, y in route], chain.layer, chain.width, net
                )
                if (
                    _touches_other_same_net(new, outside, vias, anchors)
                    or not context.thermal_contacts.allows(new)
                    or not context.clearance_adapter.connector_clears(new)
                ):
                    return False
                for pad in pads:
                    if chain.layer not in pad.layers and "*.Cu" not in pad.layers:
                        continue
                    if any(
                        point_to_pad_distance(*p, pad) <= chain.width / 2
                        for p in anchors
                    ):
                        continue
                    if any(
                        segment_pad_gap(s.start_x, s.start_y, s.end_x, s.end_y, pad)
                        <= chain.width / 2
                        for s in new
                    ):
                        return False
                if options.stay_in_corridor and not stays_in_corridor(
                    context, chain.points[i : j + 1], new, deadline
                ):
                    return False
                if distance < best_length:
                    best_length, best = distance, new
                return True

            for hi, route in (
                *_families(original[0], original[-1]),
                *_slides(source, minimum),
            ):
                if perf_counter() >= deadline:
                    break
                shortest = route(hi)
                if hi <= 0 or not shortest or length(shortest) >= best_length - 0.01:
                    continue
                # Length is affine. Invert it to bound the useful interval.
                lo_length = length(route(0))
                slope = (lo_length - length(shortest)) / hi
                if slope <= 0:
                    continue
                lower = max(0, math.floor((lo_length - old_length + minimum) / slope))
                # Probe dyadic fractions, then refine the first feasible
                # bracket. Feasibility can have disjoint intervals; a failed
                # probe is never used as a certificate of impossibility.
                upper = hi
                for k in range(9):
                    if perf_counter() >= deadline:
                        break
                    probe = hi - ((hi - lower) * k // 8)
                    if feasible(route(probe)):
                        while upper - probe > 2 and perf_counter() < deadline:
                            mid = (probe + upper) // 2
                            if feasible(route(mid)):
                                probe = mid
                            else:
                                upper = mid
                        break
                    upper = probe
            if (
                best
                and guard(source, best)
                and entries_allow(
                    pads, current, [s for s in current if id(s) not in ids] + best
                )
            ):
                return source, best
    return False


def tighten_tracks(context, net, options, deadline):
    """Rediscover only on a changed revision; every accepted move saves a grid step."""
    while perf_counter() < deadline:
        changed = False
        for chain in _simple_chains(
            context.pcb_data, net, context.editable_segment_ids
        ):
            if perf_counter() >= deadline:
                return
            replacement = _fit(context, chain, net, deadline, options)
            if replacement:
                context.apply_replacement(*replacement)
                changed = True
        if not changed:
            return
