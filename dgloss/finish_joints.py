"""Fit a shared junction at intersections of the incident octilinear supports."""

from collections import defaultdict
from copy import copy
from itertools import combinations
import math

from .rules import via_below_board_minimum
from .board_views import board_views
from .execution import perf_counter
from .finish_geometry import native, NM
from .finish_terminals import entries_allow, exit_error, pad_axis, preserves_exit
from .finish_paste import PasteDomain
from .krt_api import point_to_pad_distance, point_to_segment_distance, segment_pad_gap
from .reduction_motion import MotionCertificate
from .route_geometry import _segments_for_points, _touches_other_same_net
from .topology import (
    reference_connectivity,
    check_local_connectivity,
    _connectivity_worse,
)

DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def sub(a, b):
    return a[0] - b[0], a[1] - b[1]


def intersections(a, b):
    for u in DIRECTIONS:
        for v in DIRECTIONS:
            denominator = cross(u, v)
            if denominator:
                n = cross(sub(b, a), v)
                if n % denominator == 0:
                    t = n // denominator
                    yield a[0] + u[0] * t, a[1] + u[1] * t


def fit_joints(context, net, options, deadline, history):
    pcb = context.pcb_data
    views = board_views(pcb)
    groups = defaultdict(list)
    for s in views.segments(net):
        a, b = native((s.start_x, s.start_y)), native((s.end_x, s.end_y))
        groups[a].append((s, b))
        groups[b].append((s, a))
    vias_at = defaultdict(list)
    for via in views.vias(net):
        vias_at[native((via.x, via.y))].append(via)
    consumed = set()
    for origin, legs in groups.items():
        if perf_counter() >= deadline:
            return
        if len(legs) not in (2, 3):
            continue
        tracks, anchors = zip(*legs)
        if any(
            id(s) in consumed
            or s.graphic
            or s.locked
            or getattr(s, "held_by", "")
            or getattr(s, "sense", "")
            for s in tracks
        ) or not context.segments_editable(tracks):
            continue
        layers = {s.layer for s in tracks}
        at = vias_at.get(origin, ())
        via = at[0] if len(at) == 1 else None
        if at:
            if (
                len(at) != 1
                or not options.move_vias
                or getattr(via, "held_by", "")
                or via.locked
                or via_below_board_minimum(context.config, via)
                or len(legs) != 2
                or len(layers) != 2
            ):
                continue
        elif len(layers) != 1:
            continue
        elif len(legs) == 2 and tracks[0].width == tracks[1].width:
            continue
        elif len(legs) == 3 and not options.move_junctions:
            continue
        rail = None
        if len(legs) == 3:
            for a, b in combinations(anchors, 2):
                if not cross(sub(a, origin), sub(b, origin)) and math.dist(a, b) >= max(
                    math.dist(origin, a), math.dist(origin, b)
                ):
                    rail = a, b
                    break
            if rail is None:
                continue
        old = origin[0] / NM, origin[1] / NM
        pads = pcb.pads_by_net.get(net, ())
        if any(
            point_to_pad_distance(*old, p) <= max(s.width for s in tracks) / 2
            for p in pads
        ):
            continue
        ids = {id(s) for s in tracks}
        outside = [s for s in views.segments(net) if id(s) not in ids]
        if any(
            s.layer in layers
            and point_to_segment_distance(*old, s.start_x, s.start_y, s.end_x, s.end_y)
            <= s.width / 2 + (via.size / 2 if via else 0)
            for s in outside
        ):
            continue
        terminals = [
            pad_axis(pads, anchor, track.layer) if options.optimize_pad_approaches else None
            for track, anchor in legs
        ]
        prior_exits = [exit_error((a, origin), t) for a, t in zip(anchors, terminals)]
        old_length = sum(math.dist(a, origin) for a in anchors)
        positions = set(intersections(anchors[0], anchors[1]))

        def wire(p):
            return sum(math.dist(p, a) for a in anchors)

        for pos in sorted(positions, key=lambda p: (wire(p), math.dist(p, origin), p)):
            if perf_counter() >= deadline:
                return
            if wire(pos) >= old_length - context.coord.grid_step * NM:
                break
            if rail and (
                cross(sub(pos, rail[0]), sub(rail[1], rail[0]))
                or any(not min(x, y) <= z <= max(x, y) for x, y, z in zip(*rail, pos))
            ):
                continue
            if any(
                (
                    not any(cross(sub(a, pos), d) == 0 for d in DIRECTIONS)
                    or math.dist(a, pos) < context.coord.grid_step * NM
                )
                for a in anchors
                if not (via and a == pos)
            ):
                continue
            # Compare the turn at each fixed neighbouring track, including its
            # direction beyond the fit. A via move must not create a new elbow.
            worse_turn = False
            for track, anchor in legs:
                if via and anchor == pos:
                    continue
                for adjacent, far in groups.get(anchor, ()):
                    if adjacent is track or adjacent.layer != track.layer:
                        continue
                    incoming = sub(anchor, far)
                    old_dot = sum(x * y for x, y in zip(incoming, sub(origin, anchor)))
                    new_dot = sum(x * y for x, y in zip(incoming, sub(pos, anchor)))
                    if (old_dot > 0 and new_dot <= 0) or (old_dot == 0 and new_dot < 0):
                        worse_turn = True
                        break
            if worse_turn:
                continue
            if not all(
                (via is not None and a == pos)
                or preserves_exit(error, exit_error((a, pos), terminal))
                for a, terminal, error in zip(anchors, terminals, prior_exits)
            ):
                continue
            target = pos[0] / NM, pos[1] / NM
            moved = None
            if via:
                moved = copy(via)
                moved.x, moved.y = target
                if not hasattr(context, "paste_domain"):
                    context.paste_domain = PasteDomain(pcb)
                if not context.paste_domain.allows(moved):
                    continue
                if not context.clearance_adapter.via_clears(moved, ignored_via=via):
                    continue
                if any(
                    point_to_segment_distance(
                        *target, s.start_x, s.start_y, s.end_x, s.end_y
                    )
                    <= (via.size + s.width) / 2
                    for s in outside
                    if not any(
                        anchor == pos
                        and track.layer == s.layer
                        and pos
                        in (native((s.start_x, s.start_y)), native((s.end_x, s.end_y)))
                        for track, anchor in legs
                    )
                ):
                    continue
            paths = []
            added = []
            for s, a in legs:
                end = a[0] / NM, a[1] / NM
                paths.append(([end, old], [end, target], s))
                added.extend(_segments_for_points((end, target), s.layer, s.width, net))
            other_vias = [v for v in views.vias(net) if v is not via]
            if any(
                _touches_other_same_net(
                    [s], outside, other_vias, [(s.start_x, s.start_y)]
                )
                for s in added
            ):
                continue
            if any(
                segment_pad_gap(s.start_x, s.start_y, s.end_x, s.end_y, p)
                <= s.width / 2
                for s in added
                for p in pads
                if (s.layer in p.layers or "*.Cu" in p.layers)
                and point_to_pad_distance(s.start_x, s.start_y, p) > s.width / 2
            ):
                continue
            if not entries_allow(pads, views.segments(net), outside + added):
                continue
            if not context.thermal_contacts.allows(added, moved):
                continue
            if added and not context.clearance_adapter.connector_clears(added):
                continue
            if options.stay_in_corridor and not MotionCertificate().certify(
                context, paths, via, moved, deadline
            ):
                continue
            before = reference_connectivity(
                pcb, net, views.segments(net), views.vias(net)
            )
            after = check_local_connectivity(
                net,
                outside + added,
                other_vias + ([moved] if via else []),
                pads,
                [],
                pcb_data=pcb,
            )
            if _connectivity_worse(before, after):
                continue
            context.apply_replacement(
                tracks, added, [via] if via else [], [moved] if via else []
            )
            if via:
                history.vias.append(dict(old=via, new=moved, stage="V2"))
            consumed.update(ids)
            break
