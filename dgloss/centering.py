"""Balance tracks between pads of one footprint or across general copper gaps."""

from collections import defaultdict
from math import dist, sqrt
from typing import NamedTuple

import numpy as np

from .board_views import board_views
from .chain_topology import _simple_chains
from .corridor import stays_in_corridor
from .execution import perf_counter
from .finish_geometry import NM, grows_octilinear, native
from .krt_api import (FP_EPS_MM, _foreign_pad_arrays, _foreign_seg_arrays,
                      calculate_route_length, expand_pad_layers,
                      point_to_segment_distance, via_copper_layers)
from .physical import ends
from .route_geometry import _octolinear_points, _segments_for_points, _touches_other_same_net
from .segment_sliding import slide_segment
from .topology import ReplacementGuard


def _key(net, a, b):
    return int(net), min(a, b), max(a, b)


class _Pad(NamedTuple):
    owner: str
    x: float
    y: float


def _pad_key(pad):
    # KRT disambiguates footprint references on import. Two pads may have
    # the same number, and one custom pad may supply several outline edges.
    ref = getattr(pad, "component_ref", "")
    if (not ref or ref == "?" or
            getattr(pad, "pad_type", "") not in ("smd", "thru_hole")):
        return None
    return _Pad(ref, pad.global_x, pad.global_y)


def _pad_keys(pcb, layer):
    # KRT's vectorized arrays omit the owner. Match by actual layer, net
    # and centre without assuming any particular ordering of the arrays.
    keys = {}
    for net, pads in pcb.pads_by_net.items():
        for pad in pads:
            if getattr(pad, "polygons", None) or layer not in expand_pad_layers(pad.layers, [layer]):
                continue
            position = net, pad.global_x, pad.global_y
            key = _pad_key(pad)
            if keys.setdefault(position, key) != key:
                keys[position] = None  # ambiguous stacked footprints
    return keys


def _walls(context, layer, axis, *, intra_component_only):
    """Project KRT copper onto the channel tangent and its left normal."""
    pcb = context.pcb_data
    u, v = axis
    pads = _foreign_pad_arrays(pcb, layer)
    nets, x, y, hx, hy, r, c, s, _, _, local, custom = pads
    # Support of a rotated rounded rectangle = inner rectangle + corner disk.
    a, b = u*c + v*s, v*c - u*s
    across = abs(b)*(hx-r) + abs(a)*(hy-r) + r
    t, h = u*x + v*y, u*y - v*x
    # A corner is not a wall spanning the whole projected pad. Keep only
    # the stations attaining the extreme normal coordinate. For a circle
    # this is its centre station, for an aligned rectangle its entire face.
    ax = np.where(abs(b)*(hx-r) <= FP_EPS_MM, 0, np.sign(-b))
    ay = np.where(abs(a)*(hy-r) <= FP_EPS_MM, 0, np.sign(a))
    along = abs(a)*(hx-r)*(ax == 0) + abs(b)*(hy-r)*(ay == 0)
    offset = a*ax*(hx-r) + b*ay*(hy-r)
    owners = _pad_keys(pcb, layer) if intra_component_only else {}
    rows = [(int(n), lo, hi, mid, radius, rule, shift, owners.get((n, px, py)), 0)
            for n, lo, hi, mid, radius, rule, shift, px, py in
            zip(nets, t-along, t+along, h, across, local, offset, x, y)]
    for net, pad in custom:
        for ring in pad.polygons:
            if len(ring) < 3:
                continue
            x, y = np.asarray(ring).T
            t, h = u*x + v*y, u*y - v*x
            # A concave outline may have disconnected extremal edges.
            # Give each its own interval instead of bridging the recess.
            for sign in (-1, 1):
                extreme = max(sign*h)
                for i in np.flatnonzero(extreme - sign*h <= FP_EPS_MM):
                    j = (i+1) % len(h)
                    end = t[j] if extreme - sign*h[j] <= FP_EPS_MM else t[i]
                    rows.append((net, min(t[i], end), max(t[i], end),
                                 (min(h)+max(h))/2, (max(h)-min(h))/2,
                                 getattr(pad, "local_clearance", 0.) or 0., 0.,
                                 _pad_key(pad) if intra_component_only else None, sign))
    # KRT includes vias as zero-length capsules on each spanned layer.
    nets, x, y, xx, yy, radii = _foreign_seg_arrays(pcb, layer)
    # Compare supports on the KiCad lattice. The common diagonal divisor
    # cancels, including for a zero-length via capsule.
    dx = np.rint(xx*NM) - np.rint(x*NM)
    dy = np.rint(yy*NM) - np.rint(y*NM)
    parallel = np.flatnonzero(np.sign(u)*dy == np.sign(v)*dx)
    track_rules = context.clearance_adapter.track_clearances or {}
    for i in parallel:
        p, q = (x[i], y[i]), (xx[i], yy[i])
        lo, hi = sorted((u*x[i]+v*y[i], u*xx[i]+v*yy[i]))
        net = int(nets[i])
        rows.append((net, lo, hi, u*y[i]-v*x[i], radii[i],
                     track_rules.get(net, 0.), 0., _key(net, p, q), 0))
    rules = context.clearance_adapter.net_clearances or {}
    return (np.asarray([(n, lo, hi, h, r, max(rule, rules.get(n, 0.)), shift, face)
                        for n, lo, hi, h, r, rule, shift, _, face in rows]).reshape(-1, 8).T,
            [row[7] for row in rows])


def _neighbors(context, group, layer, axis, deadline, *, intra_component_only=True):
    arrays, keys = _walls(context, layer, axis, intra_component_only=intra_component_only)
    nets, lower, upper, centers, radii, rules, shifts, faces = arrays
    u, v = axis
    # Parallel runs of the same net still share the available width.
    # Include fixed runs as blockers. A via has no projected length.
    if intra_component_only:
        tracks = np.array([isinstance(k, tuple) and not isinstance(k, _Pad)
                           and k[1] != k[2] for k in keys], dtype=bool)
    # General spacing retains the original foreign-net and sign tests.
    epsilon = FP_EPS_MM if intra_component_only else 0.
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
        # Both limiting walls must face the run at a common station. The
        # channel width follows the actual copper, independent of track width.
        sign_to_run = -np.sign(delta)
        start = lower + sign_to_run*shifts
        end = upper + sign_to_run*shifts
        eligible = nets != net
        if intra_component_only:
            eligible |= tracks
        near = (eligible & (start < hi) & (end > lo)
                & ((faces == 0) | (faces == sign_to_run)))
        pair = []
        for sign in (-1, 1):
            ids = np.flatnonzero(near & (sign*delta > epsilon))
            if not len(ids):
                break
            least = min(spare[ids])
            if least < -FP_EPS_MM:
                break
            # Repeated pad rows can have identical limiting clearance.
            # Do not let file order select two unrelated, disjoint rows.
            pair.append([(float(spare[i]), keys[i], max(lo, start[i]), min(hi, end[i]))
                         for i in ids[spare[ids] <= least + FP_EPS_MM]])
        if len(pair) != 2:
            continue
        if intra_component_only:
            sides[key] = pair
        else:
            # General spacing accepts any opposing pair at a common station.
            facing = [(l, r) for l in pair[0] for r in pair[1]
                      if max(l[2], r[2]) <= min(l[3], r[3]) + FP_EPS_MM]
            if facing:
                sides[key] = min(facing, key=lambda walls: max(w[2] for w in walls))
    return _pad_channels(sides, deadline) if intra_component_only else sides


def _pad_channels(sides, deadline):
    """Keep only complete pad-to-pad groups for both motion and scoring."""
    accepted = {}
    for first, (lefts, _) in sides.items():
        if first in accepted:
            continue
        for left in lefts:
            origin = left[1]
            if not isinstance(origin, _Pad):
                continue
            # A tied pad row may face a different component. Defer the
            # choice until every member overlaps the same cross-section.
            pending = [(first, left, left[2], left[3], {})]
            while pending and first not in accepted:
                if perf_counter() >= deadline:
                    return accepted
                key, inward, lo, hi, chain = pending.pop()
                for right in sides[key][1]:
                    other = right[1]
                    start, end = max(lo, right[2]), min(hi, right[3])
                    if start > end + FP_EPS_MM:
                        continue
                    if isinstance(other, _Pad):
                        if other.owner == origin.owner and other != origin:
                            accepted.update(chain)
                            accepted[key] = inward, right
                            break
                    elif other in sides and other not in accepted and other not in chain:
                        # A via, locked track or track outside the scope can
                        # block a passage but can never terminate it.
                        for back in sides[other][0]:
                            if back[1] == key:
                                pending.append((other, back, start, end,
                                                {**chain, key: (inward, right)}))
            if first in accepted:
                break
    return accepted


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
            if lo > hi + FP_EPS_MM:
                break
            prior, key = key, right[1]
            if key not in sides:
                target = sum(gaps) / len(gaps)
                offset = 0.
                moves = []
                for item, gap in zip(members, gaps):
                    offset += target - gap
                    # Move only if the nearest representable support improves
                    # the balance. A half-unit tie keeps the existing support.
                    _, a, b = item
                    scale = NM * (sqrt(2) if a[0] != b[0] and a[1] != b[1] else 1)
                    shift = round(offset * scale) / scale
                    if abs(offset - shift) + FP_EPS_MM < abs(offset):
                        moves.append((item, shift))
                if moves:
                    yield moves, lo, hi
                break
            if sides[key][0][1] != prior:
                break


def _preserves_via_contacts(pcb, source, new, vias):
    """Fixed endpoints can land off-centre. Forbid gaining or losing a
    via contact on any of the three legs, even for an already connected net.
    """
    for via in vias:
        if source[1].layer not in via_copper_layers(via, pcb.board_info.copper_layers):
            continue
        def touches(s):
            a, b = ends(s)
            return (point_to_segment_distance(via.x, via.y, *a, *b)
                    <= (via.size + s.width) / 2 + FP_EPS_MM)

        for before, after in zip(source, new):
            if touches(before) != touches(after):
                return False
    return True


def _try_move(context, source, points, offset, options, deadline):
    mid = source[1]
    if points[1] > points[2]:
        offset = -offset
    slide = slide_segment(*source, offset, minimum_length=context.coord.grid_step)
    if not slide:
        return None
    inner = [tuple(x / NM for x in native(p)) for p in ends(slide.segments[1])]
    new = _segments_for_points([points[0], *inner, points[-1]],
                               mid.layer, mid.width, mid.net_id)
    if len(new) != 3 or any(
            dist(*ends(s)) < context.coord.grid_step - FP_EPS_MM
            or not _octolinear_points(*ends(s)) for s in new):
        return None
    # _bundles requires a better balance. Account for extra copper in
    # finish_spacing so the ordinary G5 length bound stays in force elsewhere.
    # Do not let length savings elsewhere hide a longer under-width run.
    # This prefilter never replaces KiCad's independent final comparison.
    rules = getattr(context.config, "rules", None)
    minimum = (getattr(rules, "board_min", None) or {}).get("min_track_width")
    if minimum and mid.width < minimum:
        before = [tuple(map(native, ends(s))) for s in source]
        after = [tuple(map(native, ends(s))) for s in new]
        if grows_octilinear(before, after):
            return None
    views = board_views(context.pcb_data)
    current, vias = views.segments(mid.net_id), views.vias(mid.net_id)
    ids = set(map(id, source))
    outside = [s for s in current if id(s) not in ids]
    if len(current) - len(outside) != 3:
        return None
    if _touches_other_same_net(new, outside, (), (points[0], points[-1])):
        return None
    if not _preserves_via_contacts(context.pcb_data, source, new, vias):
        return None
    with context.clearance_adapter.stable_copper():
        if not context.clearance_adapter.connector_clears(new):
            return None
        if options.stay_in_corridor and not stays_in_corridor(context, points, new, deadline):
            return None
    if not ReplacementGuard(context.pcb_data, mid.net_id, current, vias)(source, new):
        return None
    return new


def finish_spacing(context, options, deadline, metrics, *, layers=None):
    """Keep the per-net extension accounting intact through G5 subset retries."""
    centered = center_tracks(context, options, deadline, layers=layers)
    for net, extra in centered.items():
        gain, old_extra = metrics.get(net, (0, 0.0))
        metrics[net] = gain, old_extra + extra
        context.finish_extra_mm += extra
    return set(centered)


def _groups(context, deadline, only=None):
    groups = defaultdict(dict)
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
                # Normalize the signed octilinear direction, not the
                # floating-point length of this particular segment.
                dx, dy = ((y > x) - (y < x) for x, y in zip(native(a), native(b)))
                if not dx and not dy:
                    continue
                norm = sqrt(dx*dx + dy*dy)
                axis = (dx/norm, dy/norm)
                if only is None or only == (chain.layer, axis):
                    groups[chain.layer, axis][_key(net, a, b)] = source, points
    return groups


def center_tracks(context, options, deadline, *, layers=None):
    extra = defaultdict(float)
    changed_layers = set()
    for (layer, axis), group in _groups(context, deadline).items():
        # A previous slide replaces both leads. Obtain the actual adjacent
        # objects and current anchors before considering their directions.
        if layer in changed_layers:
            group = _groups(context, deadline, (layer, axis)).get((layer, axis))
            if not group:
                continue
        if perf_counter() >= deadline:
            break
        sides = _neighbors(context, group, layer, axis, deadline,
                           intra_component_only=options.intra_component_only)
        for moves, lo, hi in _bundles(sides):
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
                if new:
                    # A moving bend can shorten the run past the two walls.
                    u, v = axis
                    start, end = sorted(u*x + v*y for x, y in ends(new[1]))
                    lo, hi = max(lo, start), min(hi, end)
                if not new or lo > hi + FP_EPS_MM:
                    for old, added in reversed(applied):
                        context.apply_replacement(added, old)
                    break
                context.apply_replacement(source, new)
                applied.append((source, new))
            else:
                changed_layers.add(layer)
                for old, new in applied:
                    if layers is not None:
                        layers.setdefault(old[1].net_id, set()).add(layer)
                    growth = calculate_route_length(new) - calculate_route_length(old)
                    extra[old[1].net_id] += max(0., growth)
    return dict(extra)
