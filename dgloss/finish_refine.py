"""Use the studied anchored-span and two-layer via searches behind V2 finish checks."""

from collections import defaultdict
from copy import copy
from math import hypot

from .algorithm import shorten_routes
from .board_views import board_views
from .context import build_gloss_context
from .execution import perf_counter
from .finish_geometry import native
from .finish_paste import PasteDomain
from .finish_terminals import entries_allow
from .krt_api import calculate_route_length
from .pad_terminals import optimize_pad_terminals
from .reduction_motion import MotionCertificate
from .via_mobile import refine_mobile_vias


def turns(segments, vias, pads):
    ends = defaultdict(list)
    for segment in segments:
        if segment.graphic:
            continue
        a = native((segment.start_x, segment.start_y))
        b = native((segment.end_x, segment.end_y))
        if a != b:
            ends[segment.layer, a].append((b[0] - a[0], b[1] - a[1]))
            ends[segment.layer, b].append((a[0] - b[0], a[1] - b[1]))
    stops = {native((v.x, v.y)) for v in vias}
    stops.update(native((p.global_x, p.global_y)) for p in pads)
    sharp = bends = 0
    for (_, point), legs in ends.items():
        if point in stops or len(legs) != 2:
            continue
        u, v = legs
        cosine = (u[0] * v[0] + u[1] * v[1]) / (hypot(*u) * hypot(*v))
        sharp += cosine >= -1e-6
        bends += cosine > -0.9999999
    return sharp, bends


def refine_spans(context, net, options, deadline, history):
    if perf_counter() >= deadline:
        return
    pcb = context.pcb_data
    before = board_views(pcb).segments(net)
    eligible = [
        s
        for s in before
        if not s.graphic
        and not s.locked
        and context.segments_editable([s])
        and not getattr(s, "held_by", "")
        and not getattr(s, "sense", "")
    ]
    if len(eligible) < 2:
        return
    trial = copy(pcb)
    trial._plane_fill_models = {}
    trial._foreign_seg_arr_cache = None
    work = build_gloss_context(
        trial, context.config, [net], editable_segment_ids={id(s) for s in eligible}
    )
    if options.stay_in_corridor:
        work._reduction_motion = MotionCertificate()
    params = dict(deadline=deadline, net_ids=[net])
    shorten_routes(work, [], stay_in_corridor=options.stay_in_corridor, **params)
    if options.optimize_pad_approaches and perf_counter() < deadline:
        optimize_pad_terminals(
            work, [], stay_in_corridor=options.stay_in_corridor, **params
        )
    moves = []
    if options.move_vias and perf_counter() < deadline:
        _, _, changes, _ = refine_mobile_vias(work, [], **params)
        moves = changes.vias
    if trial.segments is pcb.segments:
        return
    after = board_views(trial).segments(net)
    pads = pcb.pads_by_net.get(net, ())
    if (
        calculate_route_length(before) - calculate_route_length(after)
        < context.coord.grid_step
    ):
        return
    old_vias, new_vias = board_views(pcb).vias(net), board_views(trial).vias(net)
    old_turns, new_turns = turns(before, old_vias, pads), turns(after, new_vias, pads)
    if any(b > a for a, b in zip(old_turns, new_turns)) or not entries_allow(
        pads, before, after
    ):
        return
    old_ids, new_ids = {id(s) for s in before}, {id(s) for s in after}
    added = [s for s in after if id(s) not in old_ids]
    removed = [s for s in before if id(s) not in new_ids]
    if not context.segments_editable(removed) or not context.thermal_contacts.allows(
        added
    ):
        return
    if moves:
        if not hasattr(context, "paste_domain"):
            context.paste_domain = PasteDomain(pcb)
        if any(
            not context.paste_domain.allows(row["new"])
            or not context.thermal_contacts.allows((), row["new"])
            for row in moves
        ):
            return
    old_ids, new_ids = {id(v) for v in old_vias}, {id(v) for v in new_vias}
    context.apply_replacement(
        removed,
        added,
        [v for v in old_vias if id(v) not in new_ids],
        [v for v in new_vias if id(v) not in old_ids],
    )
    history.vias.extend(moves)
