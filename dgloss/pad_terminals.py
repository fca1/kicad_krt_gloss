"""G3.2: simplify simple terminal chains up to the pad's native centre."""

from collections import defaultdict
import math
from .execution import perf_counter

from .topology import ReplacementGuard
from .board_views import board_views
from .chain_topology import _via_anchors
from .krt_clearance import stable_copper_search
from .same_net_index import SameNetSegments
from dgloss.krt_api import point_to_pad_distance
from dgloss.krt_api import calculate_route_length
from dgloss.krt_api import pos_key, FP_EPS_MM, SpatialIndex

from .algorithm import (_candidate_clearance)
from .route_geometry import (_connector_families, _edge_directions, _right_angle, _touches_other_same_net)
from .changes import GlossChanges, release_result_custody
from .corridor import stays_in_corridor


def _pad_on_layer(pad, layer):
    return layer in (pad.layers or []) or "*.Cu" in (pad.layers or [])


def _endpoint_in_pad(segment, pad):
    if not _pad_on_layer(pad, segment.layer):
        return []
    points = []
    for point in ((segment.start_x, segment.start_y),
                  (segment.end_x, segment.end_y)):
        if point_to_pad_distance(point[0], point[1], pad) <= \
                segment.width / 2.0 + 1e-6:
            points.append(point)
    return points


def _walk_terminal_chain(pcb_data, net_id, pad):
    """Return one conservative same-layer/width chain leaving ``pad``."""
    net_segments = [segment for segment in board_views(pcb_data).segments(net_id)
                    if segment.net_id == net_id and
                    not getattr(segment, "graphic", False)]
    contacts = []
    rx, ry = SpatialIndex._pad_half_extents(pad)
    for segment in net_segments:
        margin = segment.width / 2 + 2e-6
        if (min(abs(segment.start_x - pad.global_x), abs(segment.end_x - pad.global_x)) > rx + margin
                or min(abs(segment.start_y - pad.global_y), abs(segment.end_y - pad.global_y)) > ry + margin):
            continue
        for point in _endpoint_in_pad(segment, pad):
            contacts.append((segment, point))
    if not contacts:
        return None
    # Count independent entries, not endpoints: a short terminal segment can
    # lie entirely inside the pad and share its next joint with the exit leg.
    total_incidence = defaultdict(int)
    for segment in net_segments:
        total_incidence[segment.layer, pos_key(segment.start_x, segment.start_y)] += 1
        total_incidence[segment.layer, pos_key(segment.end_x, segment.end_y)] += 1
    contact_keys = {(id(segment), pos_key(*point))
                    for segment, point in contacts}
    terminals = [(segment, point) for segment, point in contacts
                 if total_incidence[segment.layer, pos_key(*point)] == 1]
    if len(terminals) != 1:
        return None
    first, terminal = terminals[0]
    if getattr(first, "locked", False):
        return None

    layer, width = first.layer, first.width
    group = [segment for segment in net_segments
             if segment.layer == layer and
             segment.width == width and
             not getattr(segment, "locked", False)]
    adjacency = defaultdict(list)
    actual = {}
    for segment in group:
        for point in ((segment.start_x, segment.start_y),
                      (segment.end_x, segment.end_y)):
            key = pos_key(*point)
            adjacency[key].append(segment)
            actual[(id(segment), key)] = point

    via_keys = _via_anchors(pcb_data, board_views(pcb_data).vias(net_id), {layer})
    if any((layer, key) in via_keys for _, key in contact_keys):
        return None
    other_pads = [other for other in pcb_data.pads_by_net.get(net_id, [])
                  if other is not pad]

    chain = []
    points = [terminal]
    current = pos_key(*terminal)
    segment = first
    used = set()
    prefix_contacts = set()
    in_pad_prefix = True
    while True:
        used.add(id(segment))
        chain.append(segment)
        a = pos_key(segment.start_x, segment.start_y)
        b = pos_key(segment.end_x, segment.end_y)
        other_key = b if a == current else a
        other_point = actual[(id(segment), other_key)]
        endpoints_in_pad = {pos_key(*p) for p in _endpoint_in_pad(segment, pad)}
        if in_pad_prefix:
            prefix_contacts.update((id(segment), key) for key in endpoints_in_pad)
            in_pad_prefix = other_key in endpoints_in_pad
        points.append(other_point)
        current = other_key
        if (total_incidence[layer, current] != 2 or (layer, current) in via_keys or
                any(_pad_on_layer(other, layer) and
                    point_to_pad_distance(other_point[0], other_point[1], other)
                    <= width / 2.0 + 1e-6 for other in other_pads)):
            break
        following = [candidate for candidate in adjacency[current]
                     if id(candidate) not in used]
        if len(following) != 1:
            break
        if math.dist(actual[(id(following[0]), current)], other_point) > FP_EPS_MM:
            break  # Keep the real endpoint; never bridge a rounded graph gap.
        segment = following[0]
    if prefix_contacts != contact_keys:
        return None  # Branch, separate entry, lock, or a later return to the pad.
    return chain, points


def _new_boundary_right_angle(candidate, anchor, outside):
    if not candidate:
        return False
    start = candidate[0].start_x, candidate[0].start_y
    _first, direction = _edge_directions(candidate, start, anchor)
    anchor_key = pos_key(*anchor)
    neighbours = (outside.at_endpoint(candidate[-1].layer, anchor_key)
                  if isinstance(outside, SameNetSegments) else outside)
    for sibling in neighbours:
        if sibling.layer != candidate[-1].layer:
            continue
        if anchor_key == pos_key(sibling.start_x, sibling.start_y):
            vector = (sibling.end_x - sibling.start_x,
                      sibling.end_y - sibling.start_y)
        elif anchor_key == pos_key(sibling.end_x, sibling.end_y):
            vector = (sibling.start_x - sibling.end_x,
                      sibling.start_y - sibling.end_y)
        else:
            continue
        sibling_direction = tuple(
            0 if abs(value) <= 1e-9 else (1 if value > 0 else -1)
            for value in vector)
        if _right_angle(direction, sibling_direction):
            return True
    return False


@stable_copper_search
def _best_pad_connector(context, pad, chain, points, outside, net_vias, foreign,
                  deadline=None, stay_in_corridor=False, accept_replacement=None):
    """Certify each family's first valid contender before enumerating more.

    Families are monotone in length. Stop a family once it cannot beat the
    certified incumbent, and retain that incumbent on a budget interruption.
    """
    centre, anchor = (pad.global_x, pad.global_y), points[-1]
    old_length = calculate_route_length(chain)
    # Every family uses octolinear legs: its length is at least this metric
    # between the fixed endpoints. Preserve near-threshold searches to allow
    # for the geometry tolerances and floating-point cancellation.
    dx, dy = abs(anchor[0] - centre[0]), abs(anchor[1] - centre[1])
    lower_bound = max(dx, dy) + (math.sqrt(2.0) - 1.0) * min(dx, dy)
    gain_margin = 1e-7 * max(1.0, old_length, lower_bound)
    compact = (not stay_in_corridor and len(chain) > 1 and
               getattr(context, "certify_whole_board", False))
    threshold = 0. if compact else context.coord.grid_step
    if old_length - lower_bound < threshold - gain_margin:
        return None
    outside = SameNetSegments(outside)
    best, score = None, None
    for source, family in _connector_families(centre, anchor, chain[0], context.coord.grid_step):
        for candidate in family:
            if deadline is not None and perf_counter() >= deadline:
                return best
            length = calculate_route_length(candidate)
            candidate_score = length, len(candidate)
            if score is not None and candidate_score >= score:
                break
            if old_length - length <= context.coord.grid_step + 1e-12:
                if not compact or length > old_length + 1e-9 or len(candidate) > len(chain):
                    break
                if len(candidate) == len(chain):
                    # A prefix can become collinear with its fixed suffix.
                    # Accept equal record counts only for a real bend reduction.
                    from .finish_refine import turns
                    pads = context.pcb_data.pads_by_net.get(chain[0].net_id, ())
                    if (turns(outside + tuple(candidate), net_vias, pads)[1] >=
                            turns(outside + tuple(chain), net_vias, pads)[1]):
                        continue
            if not _candidate_clearance(context, foreign, candidate, source, chain, defer_exact=True):
                continue
            if (_touches_other_same_net(candidate, outside, net_vias, (centre, anchor)) or
                    _new_boundary_right_angle(candidate, anchor, outside)):
                continue
            if not context.clearance_adapter.connector_clears(candidate):
                continue
            if stay_in_corridor and not stays_in_corridor(context, points, candidate, deadline):
                continue
            if accept_replacement is not None and not accept_replacement(chain, candidate):
                continue
            best, score = candidate, candidate_score
            break
    return best



def optimize_pad_terminals(context, results, deadline=None, *, net_ids,
                           stay_in_corridor=False):
    """One deterministic G3.2 pass; pads stay fixed and terminate the walk."""
    started = perf_counter()
    changes = GlossChanges()
    strips = []
    added_all = []
    saved_mm = 0.0
    changed_net_ids = set()
    pads_changed = 0
    for net_id in net_ids:
        if deadline is not None and perf_counter() >= deadline:
            break
        foreign = None  # Pad candidates use exact geometry, not the raster.
        net_changed = False
        processed = set()

        for pad in context.pcb_data.pads_by_net.get(net_id, []):
            if deadline is not None and perf_counter() >= deadline:
                break
            walked = _walk_terminal_chain(context.pcb_data, net_id, pad)
            if walked is None:
                continue
            chain, points = walked
            if not chain or any(id(segment) in processed for segment in chain):
                continue
            if not context.segments_editable(chain):
                continue
            removed_ids = {id(segment) for segment in chain}
            current = board_views(context.pcb_data).segments(net_id)
            outside = [segment for segment in current
                       if id(segment) not in removed_ids]
            net_vias = board_views(context.pcb_data).vias(net_id)
            cache = getattr(context, "search_cache", None)
            cache_key = None
            if cache is not None:
                cache_key, reused = cache.token(
                    "pads", net_id, chain, (id(pad), stay_in_corridor))
                if reused:
                    continue
            candidate = _best_pad_connector(
                context, pad, chain, points, outside, net_vias, foreign,
                deadline=deadline, stay_in_corridor=stay_in_corridor,
                accept_replacement=ReplacementGuard(
                    context.pcb_data, net_id, current, net_vias))
            if candidate is None:
                # A blocked connector to the far anchor does not rule out a
                # shorter pad-side prefix. Progress from the pad in one direction,
                # retaining the untouched suffix as both obstacle and anchor.
                for count in range(2, len(chain)):
                    if deadline is not None and perf_counter() >= deadline:
                        break
                    prefix = chain[:count]
                    candidate = _best_pad_connector(
                        context, pad, prefix, points[:count + 1],
                        outside + chain[count:], net_vias, foreign,
                        deadline=deadline, stay_in_corridor=stay_in_corridor,
                        accept_replacement=ReplacementGuard(
                            context.pcb_data, net_id, current, net_vias))
                    if candidate is not None:
                        chain = prefix
                        removed_ids = {id(segment) for segment in chain}
                        break
            if candidate is None:
                if cache is not None and (deadline is None or perf_counter() < deadline):
                    cache.remember_failure(cache_key, chain)
                continue

            native_segments, _native_vias = release_result_custody(
                results, chain)
            strips.extend(native_segments)
            context.apply_replacement(chain, candidate)
            processed.update(removed_ids)
            changes.segments.extend({"old": segment, "stage": "G3.2"}
                                    for segment in chain)
            changes.segments.extend({"new": segment, "stage": "G3.2"}
                                    for segment in candidate)
            added_all.extend(candidate)
            saved_mm += calculate_route_length(chain) - \
                calculate_route_length(candidate)
            changed_net_ids.add(net_id)
            pads_changed += 1
            net_changed = True

        if net_changed:
            context.refresh_net_obstacles(net_id)

    stats = {"pads_changed": pads_changed,
             "net_ids_changed": changed_net_ids,
             "saved_mm": round(saved_mm, 4),
             "algorithm_ms": round((perf_counter() - started) * 1000.0, 3)}
    return strips, added_all, changes, stats
