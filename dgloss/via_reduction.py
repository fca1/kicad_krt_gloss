"""Suppress simple layer excursions on the optimized board (3A / 3B)."""

from collections import defaultdict
from math import dist

from .board_views import board_views
from .changes import GlossChanges, release_result_custody
from .execution import perf_counter
from .finish_terminals import entries_allow
from .krt_api import (calculate_route_length as length, point_to_pad_distance,
                      point_to_segment_distance, segment_pad_gap, check_segment_overlap)
from .pad_terminals import _pad_on_layer
from .physical import ends
from .profiles import connectors, smooth
from .route_geometry import _segments_for_points, _touches_other_same_net, _octolinear_points
from .rules import via_below_board_minimum
from .topology import (check_local_connectivity, reference_connectivity,
                       _connectivity_worse, terminal_partition)


def _protected(item):
    return any(getattr(item, flag, False) for flag in
               ("locked", "free", "graphic", "gloss_arc_fixed", "held_by", "sense"))


def _other(s, point):
    a, b = ends(s)
    return b if point == a else a


def _plated(pad, layers):
    return (pad.pad_type == "thru_hole" and pad.drill > 0 and not _protected(pad)
            and all(_pad_on_layer(pad, layer) for layer in layers))


def _windows(ctx, tracks, vias, pads, deadline):
    # A via must be the unique owner of two exact tips. Test physical contacts
    # separately before acceptance, including tracks that run through a node.
    adj = defaultdict(list)
    centers = defaultdict(list)
    for s in tracks:
        for p in ends(s):
            adj[p].append(s)
    for via in vias:
        centers[via.x, via.y].append(via)
    mobile = {}
    for p, group in centers.items():
        v = group[0]
        if (len(group) != 1 or len(adj[p]) != 2 or adj[p][0].layer == adj[p][1].layer
                or _protected(v) or v.via_type != "through" or via_below_board_minimum(ctx.config, v)
                or not ctx.segments_editable(adj[p]) or any(_protected(s) for s in adj[p])):
            continue
        mobile[p] = v

    for p, v in mobile.items():
        for arm, middle in (adj[p], adj[p][::-1]):
            if perf_counter() >= deadline:
                return
            a = _other(arm, p)
            chain = [arm]
            at = p
            seen = {a, p}
            while middle.width == arm.width and not _protected(middle):
                if perf_counter() >= deadline or not ctx.segments_editable([middle]):
                    break
                chain.append(middle)
                at = _other(middle, at)
                if at in seen:
                    break
                seen.add(at)
                if at in centers:
                    if at in mobile and p < at:
                        last = next(s for s in adj[at] if s is not middle)
                        if last.layer == arm.layer and last.width == arm.width:
                            yield chain + [last], [v, mobile[at]], a, _other(last, at)
                    break
                # A PTH must be the actual terminal of the excursion. A nearby
                # drill, NPTH or SMD cannot take over a layer change.
                if any((pad.global_x, pad.global_y) == at and
                       _plated(pad, (middle.layer, arm.layer)) for pad in pads):
                    yield chain, [v], a, at
                    break
                following = [s for s in adj[at] if s.layer == middle.layer and s is not middle]
                if len(following) != 1:
                    break
                middle = following[0]


def _pads_ok(tracks, pads, anchors):
    for s in tracks:
        a, b = ends(s)
        for pad in pads:
            if not _pad_on_layer(pad, s.layer):
                continue
            if segment_pad_gap(*a, *b, pad) <= s.width / 2 + 1e-9:
                center = pad.global_x, pad.global_y
                if center not in anchors or center not in (a, b):
                    return False
    return True


def _conflict(legs, outside, vias, anchors):
    if _touches_other_same_net(legs, outside, vias, anchors):
        return True
    # The centre lines may miss one another while the actual copper touches.
    # Shared tips have already been checked for retracing by the guard above.
    return any(s.layer == t.layer and not set(ends(s)).intersection(ends(t))
               and check_segment_overlap(s, t, 0., 0.)[0]
               for s in legs for t in outside)


def _replacement(ctx, net, tracks, vias, pads, old, removed, a, b, deadline):
    if (a == b or any(not _octolinear_points(*ends(s)) or ends(s)[0] == ends(s)[1]
                     for s in old) or not _pads_ok(old, pads, (a, b))):
        return
    ids = {id(o) for o in old + removed}
    if len(ids) != len(old) + len(removed):
        return
    outside = [s for s in tracks if id(s) not in ids]
    remaining = [v for v in vias if id(v) not in ids]
    for v in removed:
        center = v.x, v.y
        if (any(point_to_pad_distance(*center, pad) <= v.size / 2 for pad in pads)
                or any(dist(center, (u.x, u.y)) <= (v.size + u.size)/2
                       for u in vias if u is not v)
                or any(center not in ends(s) and point_to_segment_distance(
                    *center, *ends(s)[0], *ends(s)[1]) <= (v.size + s.width)/2 + 1e-9
                       for s in tracks)):
            return
    # Do not silently drop a physical cross-contact along the old path.
    if _conflict(old, outside, remaining, (a, b)):
        return
    step = ctx.coord.grid_step
    source = old[0]
    for line in connectors(a, b, source):
        if perf_counter() >= deadline:
            return
        if not smooth(line) or any(dist(x, y) < step - 1e-9 for x, y in zip(line, line[1:])):
            continue
        new = _segments_for_points(line, source.layer, source.width, net)
        gain = length(old) - length(new)
        if gain <= step + 1e-12 and not (abs(gain) <= 1e-9 and len(new) < len(old)):
            continue
        if any(not smooth((_other(s, tip), tip, inner))
               for tip, inner in ((a, line[1]), (b, line[-2])) for s in outside
               if s.layer == source.layer and tip in ends(s)):
            continue
        if (not _pads_ok(new, pads, (a, b))
                or _conflict(new, outside, remaining, (a, b))
                or not ctx.clearance_adapter.connector_clears(new)
                or not ctx.thermal_contacts.allows(new)
                or not entries_allow(pads, tracks, outside + new)):
            continue
        before = reference_connectivity(ctx.pcb_data, net, tracks, vias)
        after = check_local_connectivity(net, outside + new, remaining, pads, [],
                                         pcb_data=ctx.pcb_data)
        if (not _connectivity_worse(before, after)
                and terminal_partition(before) == terminal_partition(after)):
            return new


def reduce_vias(ctx, results, options, nets, deadline):
    changes = GlossChanges()
    # A planar sweep cannot certify transfer between layers. Leave it intact
    # in corridor mode, and do not touch stitching or plane-owner copper.
    if (not options.move_vias or options.stay_in_corridor or getattr(ctx, "zone_guard", None)
            or perf_counter() >= deadline):
        return changes
    pcb = ctx.pcb_data
    owners = {z.net_id for z in pcb.zones}
    for net in nets:
        if perf_counter() >= deadline:
            break
        if net in owners or not net or net not in ctx.net_ids:
            continue
        pads = pcb.pads_by_net.get(net, ())
        if len(pads) < 2:
            continue
        while perf_counter() < deadline:
            views = board_views(pcb)
            vias = list(views.vias(net))
            if not vias:
                break
            tracks = list(views.segments(net))
            for old, removed, a, b in _windows(ctx, tracks, vias, pads, deadline):
                if perf_counter() >= deadline:
                    break
                new = _replacement(ctx, net, tracks, vias, pads, old, removed, a, b, deadline)
                if not new or perf_counter() >= deadline:
                    continue
                stage = "3A" if len(removed) == 2 else "3B"
                delta = GlossChanges([dict(old=s, stage=stage) for s in old] +
                                     [dict(new=s, stage=stage) for s in new],
                                     [dict(old=v, stage=stage) for v in removed])
                release_result_custody(results, old, removed)
                ctx.apply_replacement(old, new, removed, [])
                ctx.refresh_net_obstacles(net)
                results.append(dict(new_segments=new, new_vias=[], cleanup="via_" + stage,
                                    track_gloss_changes=delta.as_dict()))
                changes.segments.extend(delta.segments)
                changes.vias.extend(delta.vias)
                break  # Rebuild the graph after each atomic rewrite.
            else:
                break
        if perf_counter() >= deadline:
            break
    return changes
