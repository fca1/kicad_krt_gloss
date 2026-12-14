"""Balance spare clearance in bounded channels after geometry optimization."""

from collections import defaultdict
from math import dist, sqrt

import numpy as np

from .board_views import board_views
from .chain_topology import _simple_chains
from .corridor import stays_in_corridor
from .execution import perf_counter
from .krt_api import _foreign_pad_arrays, _foreign_seg_arrays, calculate_route_length
from .physical import ends
from .route_geometry import _octolinear_points, _segments_for_points, _touches_other_same_net
from .segment_sliding import slide_segment
from .topology import ReplacementGuard


def _key(net, a, b):
    return int(net), min(a, b), max(a, b)


def _walls(context, layer, axis):
    """Project KRT copper onto the channel tangent and its left normal."""
    pcb = context.pcb_data
    u, v = axis
    pads = _foreign_pad_arrays(pcb, layer)
    nets, x, y, hx, hy, r, c, s, _, _, local, custom = pads
    # Support of a rotated rounded rectangle = inner rectangle + corner disk.
    a, b = abs(u*c + v*s), abs(v*c - u*s)
    along = a*(hx-r) + b*(hy-r) + r
    across = b*(hx-r) + a*(hy-r) + r
    t, h = u*x + v*y, u*y - v*x
    rows = [(int(n), lo, hi, mid, radius, rule, None)
            for n, lo, hi, mid, radius, rule in
            zip(nets, t-along, t+along, h, across, local)]
    for net, pad in custom:
        for ring in pad.polygons:
            if len(ring) < 3:
                continue
            x, y = np.asarray(ring).T
            t, h = u*x + v*y, u*y - v*x
            rows.append((net, min(t), max(t), (min(h)+max(h))/2,
                         (max(h)-min(h))/2, getattr(pad, "local_clearance", 0.) or 0., None))
    # KRT includes vias as zero-length capsules on each spanned layer.
    nets, x, y, xx, yy, radii = _foreign_seg_arrays(pcb, layer)
    parallel = np.flatnonzero(abs(u*(yy-y) - v*(xx-x)) < 1e-7)
    track_rules = context.clearance_adapter.track_clearances or {}
    for i in parallel:
        p, q = (x[i], y[i]), (xx[i], yy[i])
        lo, hi = sorted((u*x[i]+v*y[i], u*xx[i]+v*yy[i]))
        net = int(nets[i])
        rows.append((net, lo, hi, u*y[i]-v*x[i], radii[i],
                     track_rules.get(net, 0.), _key(net, p, q)))
    rules = context.clearance_adapter.net_clearances or {}
    return (np.asarray([(n, lo, hi, h, r, max(rule, rules.get(n, 0.)))
                        for n, lo, hi, h, r, rule, _ in rows]).reshape(-1, 6).T,
            [row[-1] for row in rows])


def _neighbors(context, group, layer, axis, deadline):
    (nets, start, end, centers, radii, rules), keys = _walls(context, layer, axis)
    u, v = axis
    sides = {}
    for key, (source, _) in group.items():
        if perf_counter() >= deadline:
            break
        net, a, b = key
        half = source[1].width / 2
        base = context.clearance_adapter._effective_clearance(net, layer)
        lo, hi = (u*x + v*y for x, y in (a, b))
        delta = centers - (u*a[1] - v*a[0])
        clearance = np.maximum(base, rules)
        spare = abs(delta) - radii - half - clearance
        # A nearby obstacle on one side alone must not attract an open run.
        # Require a common longitudinal station, including via centres.
        near = ((nets != net) & (start < hi) & (end > lo)
                & (spare <= 2*(2*half + clearance)))
        pair = []
        for sign in (-1, 1):
            ids = np.flatnonzero(near & (sign*delta > 0))
            if not len(ids):
                break
            i = ids[np.argmin(spare[ids])]
            pair.append((spare[i], keys[i], max(lo, start[i]), min(hi, end[i])))
        if len(pair) == 2 and min(p[0] for p in pair) >= -1e-6:
            sides[key] = pair
    return sides


def _bundles(sides):
    """Follow reciprocal neighbours and share the n+1 residual gaps."""
    for first, (left, _) in sides.items():
        if left[1] in sides:
            continue
        members, gaps = [], [left[0]]
        lo, hi = left[2:]
        key = first
        while key in sides:
            right = sides[key][1]
            members.append(key)
            gaps.append(right[0])
            lo, hi = max(lo, right[2]), min(hi, right[3])
            if lo > hi:
                break
            prior, key = key, right[1]
            if key not in sides:
                target = sum(gaps) / len(gaps)
                offset = 0.
                moves = []
                for item, gap in zip(members, gaps):
                    offset += target - gap
                    if abs(offset) > 1e-6:
                        moves.append((item, offset))
                if moves:
                    yield moves
                break
            if sides[key][0][1] != prior:
                break


def _try_move(context, source, points, offset, options, deadline):
    mid = source[1]
    if points[1] > points[2]:
        offset = -offset
    # Snap the support, not each endpoint independently. A diagonal's
    # intercept advances by one nanometre per 1/sqrt(2) nm of normal motion.
    scale = 1e6 * (sqrt(2) if mid.start_x != mid.end_x and mid.start_y != mid.end_y else 1)
    slide = slide_segment(*source, round(offset*scale)/scale,
                          minimum_length=context.coord.grid_step)
    if not slide:
        return None
    inner = [tuple(round(x, 6) for x in p) for p in ends(slide.segments[1])]
    new = _segments_for_points([points[0], *inner, points[-1]],
                               mid.layer, mid.width, mid.net_id)
    if len(new) != 3 or any(
            dist(*ends(s)) < context.coord.grid_step - 1e-9
            or not _octolinear_points(*ends(s)) for s in new):
        return None
    views = board_views(context.pcb_data)
    current, vias = views.segments(mid.net_id), views.vias(mid.net_id)
    ids = set(map(id, source))
    outside = [s for s in current if id(s) not in ids]
    if len(current) - len(outside) != 3:
        return None
    if _touches_other_same_net(new, outside, vias, (points[0], points[-1])):
        return None
    with context.clearance_adapter.stable_copper():
        if not context.clearance_adapter.connector_clears(new):
            return None
        if options.stay_in_corridor and not stays_in_corridor(context, points, new, deadline):
            return None
    if not ReplacementGuard(context.pcb_data, mid.net_id, current, vias)(source, new):
        return None
    return new


def finish_spacing(context, options, deadline, metrics):
    """Keep the per-net extension accounting intact through G5 subset retries."""
    centered = center_tracks(context, options, deadline)
    for net, extra in centered.items():
        gain, old_extra = metrics.get(net, (0, 0.0))
        metrics[net] = gain, old_extra + extra
        context.finish_extra_mm += extra
    return set(centered)


def center_tracks(context, options, deadline):
    groups = defaultdict(dict)
    extra = defaultdict(float)
    for net in context.net_ids:
        if perf_counter() >= deadline:
            return {}
        for chain in _simple_chains(context.pcb_data, net, context.editable_segment_ids):
            for i in range(len(chain.segments)-2):
                source = chain.segments[i:i+3]
                if any(getattr(s, "held_by", "") or getattr(s, "sense", "")
                       or getattr(s, "gloss_arc_fixed", False) for s in source):
                    continue
                points = chain.points[i:i+4]
                a, b = sorted(points[1:3])
                if not all(_octolinear_points(*ends(s)) for s in source):
                    continue
                length = dist(a, b)
                if length <= 0 or length < 2*chain.width:
                    continue
                axis = tuple(round((y-x)/length, 12) for x, y in zip(a, b))
                groups[chain.layer, axis][_key(net, a, b)] = source, points

    for (layer, axis), group in groups.items():
        if perf_counter() >= deadline:
            break
        sides = _neighbors(context, group, layer, axis, deadline)
        for moves in _bundles(sides):
            if perf_counter() >= deadline:
                return dict(extra)
            # Free space from the outside in. Undo the whole bundle when
            # even one member cannot follow without breaking an anchor.
            applied = []
            ordered = [m for m in moves if m[1] < 0]
            ordered.extend(m for m in reversed(moves) if m[1] > 0)
            for key, offset in ordered:
                source, points = group[key]
                new = (_try_move(context, source, points, offset, options, deadline)
                       if perf_counter() < deadline else None)
                if not new:
                    for old, added in reversed(applied):
                        context.apply_replacement(added, old)
                    break
                context.apply_replacement(source, new)
                applied.append((source, new))
            else:
                for old, new in applied:
                    growth = calculate_route_length(new) - calculate_route_length(old)
                    extra[old[1].net_id] += max(0., growth)
    return dict(extra)
