"""G3: one-pass, fixed-via route-length reduction on KRT's grid."""

from collections import defaultdict, Counter
from dataclasses import dataclass, replace
import math
from .execution import perf_counter
from .finish_geometry import NM
from .topology import ReplacementGuard
from dgloss.krt_api import calculate_route_length
from dgloss.krt_api import _segment_fits_wide
from .changes import GlossChanges, release_result_custody
from .segment_sliding import slide_interval, slide_segment, slide_length_rate
from .corridor import stays_in_corridor
from .krt_clearance import stable_copper_search
from .board_views import board_views
from .topology import (_connectivity_worse)
from .route_geometry import (_pad_holds_point, _candidate_segments, _segments_for_points,
    _connector_families, _chamfer_candidate_families, _chamfer_candidate_at,
    _touches_other_same_net, _edge_directions)
from .route_geometry import _octolinear_points
from .chain_topology import (_Chain, _simple_chains)


@dataclass(frozen=True)
class _ClearanceDecision:
    """Clearance verdict plus exact certification carried by the candidate."""

    clear: bool
    exact_segment_ids: frozenset = frozenset()

    def __bool__(self):
        return self.clear


def _last_positive_chamfer_index(a, b, layer, width, net_id, grid_step,
                                 order, old_length):
    """Find the least-gain useful position without materializing the family."""
    diagonal_max = min(abs(b[0] - a[0]), abs(b[1] - a[1]))
    # The diagonal must itself span at least a grid step. Starting on
    # a shorter residual would mistake an invalid shape for an obstacle.
    upper = max(0, math.floor(diagonal_max / grid_step - 1 / math.sqrt(2)))
    if upper < 1:
        return 0

    def improves(index):
        candidate = _chamfer_candidate_at(
            a, b, layer, width, net_id, grid_step, index, order)
        return (bool(candidate) and
                calculate_route_length(candidate) < old_length - 1e-12)

    if not improves(1):
        return 0
    if improves(upper):
        return upper
    low, high = 1, upper
    while low + 1 < high:
        middle = (low + high) // 2
        if improves(middle):
            low = middle
        else:
            high = middle
    return low


def _adaptive_chamfer_candidates(context, obstacles, a, b, layer, width,
                                 net_id, old_length, deadline=None):
    """Follow consecutive KRT cells up to the first certified obstruction."""
    orders = (("x", "d", "y"), ("y", "d", "x"))

    def candidate(index, order):
        return _chamfer_candidate_at(
            a, b, layer, width, net_id, context.coord.grid_step, index, order)

    def clears(segments):
        nonlocal obstacles
        if (not segments or any(
                calculate_route_length([segment]) <
                context.coord.grid_step - 1e-9 for segment in segments)):
            return False
        if obstacles is None:
            obstacles = context.foreign_obstacles(net_id)
        if _clears_krt_grid(context, obstacles, segments):
            return True
        return context.clearance_adapter.connector_clears(segments)

    for order in orders:
        if deadline is not None and perf_counter() >= deadline:
            return
        last = _last_positive_chamfer_index(
            a, b, layer, width, net_id, context.coord.grid_step, order,
            old_length)
        if not last:
            continue

        best = None
        for index in range(last, 0, -1):
            if deadline is not None and perf_counter() >= deadline:
                return
            if not clears(candidate(index, order)):
                break
            best = index
        if best is None:
            continue
        yield candidate(best, order)


def _reachable_segment_slides(context, source, outside, net_vias, anchors,
                              deadline=None, max_steps=None):
    """Yield the best locally reachable slide in the shortening direction.

    Geometry is provided by :mod:`segment_sliding`; this function is only G3's
    shortening and reachability policy. The useful direction is walked outward
    from the incumbent and stops at its first sampled same-net or exact-KRT
    obstruction, then refines only that final bracket. This sampled search is
    not a continuous corridor certificate; corridor callers certify separately.
    """
    rate = slide_length_rate(*source)
    if rate is None or abs(rate) < 1e-9:
        return
    interval = slide_interval(
        *source, minimum_length=context.coord.grid_step)
    if interval is None:
        return
    old_length = calculate_route_length(source)
    step = context.coord.grid_step
    span_limit = max(old_length, step)

    for sign in ((-1,) if rate > 0.0 else (1,)):
        bound = interval.maximum if sign > 0 else -interval.minimum
        if math.isinf(bound):
            bound = span_limit
        bound = min(bound, span_limit)
        count = max(0, int((bound + 1e-9) // step))
        if max_steps is not None:
            count = min(max_steps, count)  # Explicit diagnostic caller only.
        best = None
        low, high = 0.0, None

        def probe(distance):
            candidate = slide_segment(
                *source, sign * distance, minimum_length=step)
            if candidate is None:
                return None
            segments = list(candidate.segments)
            if (_touches_other_same_net(segments, outside, net_vias, anchors) or
                    not context.clearance_adapter.connector_clears(segments)):
                return None
            # A sub-grid contact must survive KiCad's nanometre serialization.
            # Keep the exact anchors in memory; check the written coordinates
            # as well, rather than accepting a clearance lost during rounding.
            written = [replace(s, start_x=round(s.start_x, 6),
                               start_y=round(s.start_y, 6),
                               end_x=round(s.end_x, 6), end_y=round(s.end_y, 6))
                       for s in segments]
            if not context.clearance_adapter.connector_clears(written):
                return None
            return segments

        for index in range(1, count + 1):
            if deadline is not None and perf_counter() >= deadline:
                break
            distance = index * step
            segments = probe(distance)
            if segments is None:
                high = distance
                break
            low = distance
            if old_length - calculate_route_length(segments) > step + 1e-12:
                best = segments
        # Do not exceed an explicit diagnostic work cap. The last non-grid
        # geometric bound is otherwise also worth testing before refinement.
        if high is None and max_steps is None and bound > low + 1e-7:
            if deadline is None or perf_counter() < deadline:
                segments = probe(bound)
                if segments is None:
                    high = bound
                elif old_length - calculate_route_length(segments) > step + 1e-12:
                    best = segments
        # Length is affine in the offset until a member reverses. Even the
        # rejected upper endpoint must offer a useful gain for refinement to
        # matter. Keep borderline cases (including tolerated joint gaps and
        # floating-point cancellation) on the original search path.
        gain_margin = 1e-7 * max(1.0, old_length, abs(rate))
        if (high is not None and max_steps is None and
                abs(rate) * high >= step - gain_margin):
            while (high - low) * NM > 1:
                if deadline is not None and perf_counter() >= deadline:
                    break
                middle = (low+high)/2
                segments = probe(middle)
                if segments is None:
                    high = middle
                else:
                    low = middle
                    if old_length - calculate_route_length(segments) > step + 1e-12:
                        best = segments
        if best is not None:
            yield best


def _clears_krt_grid(context, obstacles, segments):
    """Fast G3 predicate using KRT's Rust map and KRT width margins."""
    if not segments:
        return False
    margins = context.config.track_margins_for_width(segments[0].width)
    for seg in segments:
        layer_idx = context.layer_map.get(seg.layer)
        if layer_idx is None or not _segment_fits_wide(
                seg, obstacles, context.coord, layer_idx, margins[layer_idx]):
            return False
    return True


def _candidate_clearance(context, obstacles, segments, source,
                         source_segments=(), *, defer_exact=False):
    """Geometry-first enumeration; a raster rejection is not a collision.

    Deferred callers must certify their chosen candidates with the geometric
    adapter. No family is discarded solely because a grid cell is blocked.
    """
    if not _candidate_geometry_valid(context, segments):
        return _ClearanceDecision(False)
    if defer_exact:
        return _ClearanceDecision(True)
    clear = context.clearance_adapter.connector_clears(segments)
    return _ClearanceDecision(
        clear, frozenset(map(id, segments)) if clear else frozenset())


def _candidate_clears(context, obstacles, segments, source,
                      source_segments=()):
    """Compatibility boolean wrapper around the transported decision."""
    return bool(_candidate_clearance(
        context, obstacles, segments, source, source_segments))


def _candidate_geometry_valid(context, segments):
    """Keep mandatory, cheap geometry guards ahead of clearance policy."""
    return bool(segments) and not any(
        calculate_route_length([segment]) < context.coord.grid_step - 1e-9 or
        not _octolinear_points((segment.start_x, segment.start_y),
                               (segment.end_x, segment.end_y))
        for segment in segments)


def _insert_label(front, cost, parent, step):
    """Prune only interchangeable prefixes with identical continuation rules."""
    distance, bends, records = cost
    for other, _, _ in front:
        if other[0] <= distance + 1e-12 and other[1] <= bends and (
                other[0] < distance - 1e-12 or other[1:] <= (bends, records)):
            return
    front[:] = [label for label in front if not (
        distance <= label[0][0] + 1e-12 and bends <= label[0][1] and
        (distance < label[0][0] - 1e-12 or (bends, records) <= label[0][1:]))]
    front.append((cost, parent, step))


def _shortest_path(edges, points, excluded, prepared=None, *, tradeoff=0., bend_cost=0.):
    """Keep the length/bend Pareto front at each incoming direction."""
    if prepared is None:
        prepared = {}
    n = len(points) - 1
    best = [dict() for _ in range(n + 1)]
    best[0][(None, False)] = [((0., 0, 0), None, None)]
    for i in range(n):
        if not best[i]:
            continue
        if i not in prepared:
            prepared[i] = [(edge, _edge_directions(edge[1], points[i], points[edge[0]]))
                           for edge in sorted(edges[i], key=lambda item: (item[0], item[3]))]
        for (prior, modified), labels in best[i].items():
            for edge, (first, last) in prepared[i]:
                j, candidate, changed, length, edge_id = edge
                if edge_id in excluded:
                    continue
                # Vérifier la jonction elle-même. La disparition d'un angle
                # droit ailleurs ne finance pas un retour à 135° sur ce sommet.
                if (prior is not None and (modified or changed)
                        and prior[0]*first[0] + prior[1]*first[1] <= 0):
                    continue
                turns = len(candidate) - 1 + int(prior is not None and prior != first)
                front = best[j].setdefault((last, changed), [])
                for label in labels:
                    distance, bends, records = label[0]
                    _insert_label(front, (distance + length, bends + turns,
                                          records + len(candidate)), label, (i, edge))
    if not best[n]:
        return []
    choices = [label for front in best[n].values() for label in front]
    shortest = min(label[0][0] for label in choices)
    # Spend only a fraction of this chain's saving. Recompute the bound
    # after each exact KRT rejection, never against a blocked route.
    allowance = 0.
    if tradeoff:
        original = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        allowance = tradeoff * max(0., original - shortest)
    if bend_cost:
        # Use the same grid-based exchange as joint packing. Original
        # edges participate, so a tiny shortcut need not add a zigzag.
        chosen = min(choices, key=lambda label: (
            round(label[0][0] + bend_cost * label[0][1], 12),
            label[0][1], label[0][2]))
    else:
        chosen = min((label for label in choices
                      if label[0][0] <= shortest + allowance + 1e-12),
                     key=lambda label: (label[0][1], round(label[0][0], 12), label[0][2]))
    selected = []
    while chosen[2] is not None:
        selected.append(chosen[2])
        chosen = chosen[1]
    return selected[::-1]


def _split_connectors(a, b, layer, width, net, step, guides=()):
    """Split either shortest support across both ends, retaining exact anchors."""
    for pair in _candidate_segments(a, b, layer, width, net):
        if len(pair) != 2:
            continue
        dx, dy = pair[0].end_x - a[0], pair[0].end_y - a[1]
        span = math.hypot(dx, dy)
        if span < 2 * step or calculate_route_length(pair[1:]) < step:
            continue
        # Translate the middle leg through existing vertices. Both bends
        # slide together and the outer legs keep their total length.
        vx, vy = b[0] - pair[0].end_x, b[1] - pair[0].end_y
        det = dx * vy - dy * vx
        limit = step / span
        weights = dict.fromkeys((.5, limit, 1 - limit))
        if det:
            for x, y in guides:
                weights[((x - a[0]) * vy - (y - a[1]) * vx) / det] = None
        for weight in weights:
            if not limit <= weight <= 1 - limit:
                continue
            p = a[0] + weight*dx, a[1] + weight*dy
            q = b[0] - (1-weight)*dx, b[1] - (1-weight)*dy
            yield _segments_for_points([a, p, q, b], layer, width, net)


@stable_copper_search
def _best_chain_replacement(context, chain, net_id, foreign_obstacles,
                            net_segments, net_vias, deadline=None,
                            objective="shorter", include_canonical=True,
                            stay_in_corridor=False, accept_replacement=None):
    """Shortest valid path through a chain's ordered vertices (DAG dynamic program)."""
    n = len(chain.segments)
    min_gain = context.coord.grid_step
    # A monotone octilinear path cannot beat the octile metric. Bound the
    # whole search before building the same-net index or probing KRT.
    prefix = [0.0]
    for s in chain.segments:
        prefix.append(prefix[-1] + calculate_route_length([s]))
    def lower_bound(a, b):
        x, y = abs(b[0]-a[0]), abs(b[1]-a[1])
        return max(x, y) + (math.sqrt(2) - 1) * min(x, y)

    start, end = chain.points[0], chain.points[-1]
    slack = 1e-6 * max(n, prefix[-1])
    possible = prefix[-1] - lower_bound(start, end)
    compact = (objective == "shorter" and include_canonical and not stay_in_corridor
               and getattr(context, "certify_whole_board", False))
    simplify_optimal = compact and n >= 2 and -1e-9 <= possible <= min_gain + slack
    if objective == "shorter" and possible < min_gain - slack and not simplify_optimal:
        return None
    if objective == "fewer_segments" and n <= 2:
        return None
    span_ids = {id(seg) for seg in chain.segments}
    from .same_net_index import SameNetSegments
    outside = SameNetSegments(seg for seg in net_segments if id(seg) not in span_ids)
    # A direct connector or a split along its two supports is octile-optimal.
    # Keep the general search for blocked or electrically unsafe candidates.
    if (objective == "shorter" and include_canonical and not stay_in_corridor
            and (possible > min_gain + slack or simplify_optimal)):
        from itertools import chain as concatenate
        for candidate in concatenate(
                _candidate_segments(start, end, chain.layer, chain.width, net_id),
                _split_connectors(start, end, chain.layer, chain.width, net_id, min_gain,
                                  chain.points[1:-1] if compact and n > 3 else ())):
            if deadline is not None and perf_counter() >= deadline:
                return None
            if simplify_optimal and (len(candidate) >= n or
                                     calculate_route_length(candidate) > prefix[-1] + 1e-9):
                continue
            if (_candidate_geometry_valid(context, candidate)
                    and not _touches_other_same_net(candidate, outside, net_vias, (start, end))
                    and context.clearance_adapter.connector_clears(candidate)
                    and (not accept_replacement or accept_replacement(chain.segments, candidate))):
                return list(chain.segments), candidate
        if simplify_optimal and n <= 3:
            return None
    edges = defaultdict(list)

    # Keeping an original edge is always a valid option.
    for i, seg in enumerate(chain.segments):
        edges[i].append((i + 1, [seg], False,
                         calculate_route_length([seg]), None))

    next_edge_id = 0
    next_family_id = 0
    family_edges = {}
    edge_families = {}
    edge_candidates = {}
    edge_spans = {}
    edge_source_points = {}

    # Réserver au choix du chemin et à ses contrôles exacts une petite
    # partie du temps restant. Aucune arête seulement préfiltrée ne sort.
    search_end = deadline
    if deadline is not None:
        search_end -= min(.005, max(0., deadline - perf_counter()) / 10)
    for i in range(n - 1):
        if search_end is not None and perf_counter() >= search_end:
            break
        for j in range(i + 2, n + 1):
            if search_end is not None and perf_counter() >= search_end:
                break
            if objective == "fewer_segments" and j == i + 2:
                continue
            old_length = prefix[j] - prefix[i]
            families = []
            if include_canonical:
                families.append(("canonical", _candidate_segments(
                    chain.points[i], chain.points[j], chain.layer,
                    chain.width, net_id)))
                if (objective == "shorter" and (i == 0 or j == n) and j-i >= 3
                        and old_length > lower_bound(chain.points[i], chain.points[j]) + slack):
                    families.append(("split", _split_connectors(
                        chain.points[i], chain.points[j], chain.layer, chain.width,
                        net_id, min_gain)))
            if objective == "shorter" and stay_in_corridor:
                # Try progressively longer connectors when the shortest one
                # cannot be reached. A failed deformation is not a barrier
                # that justifies discarding the remaining candidate family.
                families.extend(("chamfer", family) for family in
                                _chamfer_candidate_families(
                                    chain.points[i], chain.points[j], chain.layer,
                                    chain.width, net_id, context.coord.grid_step))
            if objective == "shorter" and (not compact or
                    old_length > lower_bound(chain.points[i], chain.points[j]) + slack):
                families.append(("chamfer_exact", _adaptive_chamfer_candidates(
                    context, foreign_obstacles, chain.points[i], chain.points[j],
                    chain.layer, chain.width, net_id, old_length, search_end)))
                if j == i + 3:
                    slides = _reachable_segment_slides(
                        context, tuple(chain.segments[i:j]), outside, net_vias,
                        (chain.points[i], chain.points[j]), deadline=search_end)
                    for candidate in slides:
                        families.append(("segment_slide_exact", iter((candidate,))))
            for _source, family in families:
                if search_end is not None and perf_counter() >= search_end:
                    break
                family_id = None
                for candidate in family:
                    if search_end is not None and perf_counter() >= search_end:
                        break
                    new_length = calculate_route_length(candidate)
                    gain = old_length - new_length
                    if objective == "fewer_segments":
                        if (len(candidate) == 1 or abs(gain) > 1e-9 or
                                len(candidate) >= j - i):
                            continue
                    elif gain <= 1e-12 and not (
                            compact and gain >= -1e-9 and len(candidate) < j - i):
                        break
                    if not _candidate_clearance(
                            context, foreign_obstacles, candidate, _source,
                            chain.segments[i:j], defer_exact=True):
                        continue
                    if _touches_other_same_net(
                            candidate, outside, net_vias,
                            (chain.points[i], chain.points[j])):
                        continue
                    edge_id = next_edge_id
                    next_edge_id += 1
                    edges[i].append(
                        (j, candidate, True, new_length, edge_id))
                    # The two shortest forms can have different directions
                    # at BOTH joins. Neither dominates before composition.
                    if family_id is None or (compact and _source in ("canonical", "split")):
                        family_id = next_family_id
                        next_family_id += 1
                        family_edges[family_id] = []
                    family_edges[family_id].append(edge_id)
                    edge_families[edge_id] = family_id
                    edge_candidates[edge_id] = candidate
                    edge_spans[edge_id] = (i, j)
                    if stay_in_corridor:
                        edge_source_points[edge_id] = chain.points[i:j + 1]

    # Exact KRT geometry remains authoritative. When an edge wins, validate its
    # family predecessors in generator order. The first exact-valid candidate
    # becomes that family's sole option, exactly matching the eager policy.
    excluded = set()
    exact_status = {}
    prepared_paths = {}
    attempts = 0
    while True:
        if deadline is not None and perf_counter() >= deadline:
            return None
        attempts += 1
        if attempts == 3 and len(edge_candidates) >= 16:
            # Only pay for a bulk query when the lazy solver keeps hitting
            # obstacles. Do not disturb precedence inside viable families.
            from .batch_clearance import blocked_edges
            blocked = blocked_edges(context.clearance_adapter, edge_candidates)
            for family in family_edges.values():
                if all(key in blocked for key in family):
                    excluded.update(family)
        selected = _shortest_path(edges, chain.points, excluded, prepared_paths,
                                  bend_cost=min_gain if objective == "shorter" else 0.)
        if not selected:
            return None
        changed_selection = False
        for _i, edge in selected:
            edge_id = edge[4]
            if not edge[2]:
                continue
            family = family_edges[edge_families[edge_id]]
            selected_rank = family.index(edge_id)
            first_valid = None
            for preceding_id in family[:selected_rank + 1]:
                if deadline is not None and perf_counter() >= deadline:
                    return None
                if preceding_id not in exact_status:
                    exact_status[preceding_id] = (
                        context.clearance_adapter.connector_clears(
                            edge_candidates[preceding_id]) and
                        (not stay_in_corridor or stays_in_corridor(
                            context, edge_source_points[preceding_id],
                            edge_candidates[preceding_id], deadline)))
                    if exact_status[preceding_id] and accept_replacement:
                        # Certify this shortcut, not only the final DAG winner.
                        # A rejected shortcut leaves the other spans available.
                        span = edge_spans[preceding_id]
                        exact_status[preceding_id] = accept_replacement(
                            chain.segments[span[0]:span[1]],
                            edge_candidates[preceding_id])
                if exact_status[preceding_id]:
                    first_valid = preceding_id
                    break
                excluded.add(preceding_id)
            if first_valid is None:
                changed_selection = True
                continue
            # Eager G3 stops this family at its first exact-valid candidate.
            first_rank = family.index(first_valid)
            excluded.update(family[first_rank + 1:])
            if first_valid != edge_id:
                changed_selection = True
        if not changed_selection:
            removed = [segment for i, edge in selected if edge[2]
                       for segment in chain.segments[i:edge[0]]]
            added = [segment for _i, edge in selected if edge[2]
                     for segment in edge[1]]
            if removed and accept_replacement and not accept_replacement(removed, added):
                # Individually safe shortcuts may together remove two alternate
                # zone contacts. Reject this combination and keep searching.
                changed = [(i, edge) for i, edge in selected if edge[2]]
                i, edge = min(changed, key=lambda item:
                              calculate_route_length(chain.segments[item[0]:item[1][0]])
                              - item[1][3])
                excluded.add(edge[4])
                exact_status[edge[4]] = False
                continue
            break

    removed = []
    added = []
    for i, edge in selected:
        j, candidate, changed, _length, _edge_id = edge
        if changed:
            removed.extend(chain.segments[i:j])
            added.extend(candidate)
    if not removed:
        return None
    old_length = calculate_route_length(removed)
    new_length = calculate_route_length(added)
    gain = old_length - new_length
    if objective == "fewer_segments":
        if abs(gain) > 1e-9 or len(added) >= len(removed):
            return None
    elif gain <= min_gain and not (compact and gain >= -1e-9 and len(added) < len(removed)):
        return None
    return removed, added


def _scheduled_chains(pcb, net, allowed_segment_ids=None):
    from .auto_gloss import revisit_chains
    return revisit_chains(_simple_chains, pcb, net, allowed_segment_ids, Counter())


def shorten_routes(context, results, deadline=None, *, net_ids,
                   objective="shorter", stage="G3",
                   include_canonical=True, stay_in_corridor=False, local_only=False,
                   allow_step_slide=False):
    """Reduce with fixed vias, revisiting changed complete chains locally."""
    changes = GlossChanges()
    strips = []
    added_all = []
    per_net = []
    totals = {"nets_changed": 0, "segments_removed": 0, "step_slides_proposed": 0,
              "early_equal_removed": 0, "early_equal_added": 0,
              "segments_added": 0, "saved_mm": 0.0,
              "algorithm_ms": 0.0, "per_net": per_net}
    end = deadline
    distribute = (end is not None and objective == "shorter" and not local_only
                  and not stay_in_corridor and getattr(context, "certify_whole_board", False))
    if distribute:
        # A local edit of a plane owner can require rebuilding the plane.
        # Visit cheaper nets first, retaining the supplied order for ties.
        zones = Counter(z.net_id for z in context.pcb_data.zones)
        net_ids = sorted(net_ids, key=lambda net: zones[net])
    for index, net_id in enumerate(net_ids):
        if distribute:
            # Share the remaining time, recycling unused slices. Certification
            # stays atomic even when a single probe overshoots its slice.
            now = perf_counter()
            deadline = now + (end - now) / (len(net_ids) - index)
        if deadline is not None and perf_counter() >= deadline:
            break
        started = perf_counter()
        net_segments = board_views(context.pcb_data).segments(net_id)
        net_vias = board_views(context.pcb_data).vias(net_id)
        before_length = calculate_route_length(net_segments, net_vias,
                                               context.pcb_data)
        foreign = None  # Resolved only by an actual adaptive raster probe.

        removed_net = []
        added_net = []
        if objective == "shorter":
            from .width_transitions import transition_replacement
            while deadline is None or perf_counter() < deadline:
                current = board_views(context.pcb_data).segments(net_id)
                replacement = transition_replacement(
                    context, net_id, current, net_vias, deadline)
                if replacement is None:
                    break
                removed, added = replacement
                context.apply_replacement(removed, added)
                removed_net.extend(removed)
                added_net.extend(added)
        for chain in _scheduled_chains(
                context.pcb_data, net_id, context.editable_segment_ids):
            if deadline is not None and perf_counter() >= deadline:
                break
            current = board_views(context.pcb_data).segments(net_id)
            cache = getattr(context, "search_cache", None)
            cache_key = None
            if cache is not None:
                cache_key, reused = cache.token(
                    "tracks", net_id, chain.segments,
                    (objective, include_canonical, stay_in_corridor, local_only, allow_step_slide))
                if reused:
                    continue
            use_local = objective == "shorter" and (stay_in_corridor or local_only)
            if use_local:
                from .local_gloss import local_replacement
                replacement = local_replacement(
                    context, chain, net_id, current, net_vias, deadline)
            else:
                replacement = _best_chain_replacement(
                    context, chain, net_id, foreign, current, net_vias,
                    deadline=deadline, objective=objective,
                    include_canonical=include_canonical,
                    stay_in_corridor=stay_in_corridor,
                    accept_replacement=ReplacementGuard(
                        context.pcb_data, net_id, current, net_vias))
            # Après les raccourcis ordinaires, essayer un déplacement qui
            # n'emprunte aucun sommet existant entre ses deux ancrages.
            slide = (replacement is None and objective == "shorter"
                     and not local_only and len(chain.segments) >= 4
                     and allow_step_slide
                     and (deadline is None or perf_counter() < deadline))
            if slide:
                from .step_slider import step_replacement
                replacement = step_replacement(
                    context, chain, net_id, current, net_vias, deadline, stay_in_corridor)
            if replacement is None:
                # La réserve de validation peut avoir interrompu le graphe
                # avant la fin du budget. Un essai partiel ne vaut pas échec.
                if cache is not None and (deadline is None or perf_counter() < deadline - .005):
                    cache.remember_failure(cache_key, chain.segments)
                continue
            removed, added = replacement
            removed_ids = {id(seg) for seg in removed}
            trial = [seg for seg in current if id(seg) not in removed_ids] + added
            gain = (calculate_route_length(
                        current, net_vias, context.pcb_data) -
                    calculate_route_length(
                        trial, net_vias, context.pcb_data))
            if objective == "fewer_segments":
                if abs(gain) > 1e-9 or len(trial) >= len(current):
                    continue
            elif abs(gain) <= (1e-7 if use_local else 1e-9) and len(added) < len(removed):
                if not use_local:
                    totals["early_equal_removed"] += len(removed)
                    totals["early_equal_added"] += len(added)
            elif gain <= (1e-7 if use_local else context.coord.grid_step):
                # The grid step limits new segment lengths. A smaller saving
                # is still useful if it also simplifies the copper.
                if (gain <= 0 or len(added) >= len(removed) or
                        (not slide and (use_local or not include_canonical or
                         not getattr(context, "certify_whole_board", False)))):
                    continue
            context.apply_replacement(removed, added)
            if slide:
                totals["step_slides_proposed"] += 1
            removed_net.extend(removed)
            added_net.extend(added)

        after_segments = [s for s in context.pcb_data.segments
                          if s.net_id == net_id]
        after_length = calculate_route_length(after_segments, net_vias,
                                              context.pcb_data)
        elapsed_ms = (perf_counter() - started) * 1000.0
        per_net.append({"net_id": net_id, "before_mm": before_length,
                        "after_mm": after_length,
                        "saved_mm": max(0.0, before_length - after_length),
                        "algorithm_ms": elapsed_ms})
        totals["algorithm_ms"] += elapsed_ms
        if not removed_net:
            continue

        # A chain can be edited several times before result custody is emitted.
        # Keep only the stage's input removals and its surviving output copper.
        input_ids = {id(segment) for segment in net_segments}
        final_ids = {id(segment) for segment in after_segments}
        removed_net = [segment for segment in removed_net if id(segment) in input_ids]
        added_net = [segment for segment in added_net if id(segment) in final_ids]
        native_segments, _native_vias = release_result_custody(
            results, removed_net)
        strips.extend(native_segments)
        changes.segments.extend({"old": seg, "stage": stage}
                                for seg in removed_net)
        changes.segments.extend({"new": seg, "stage": stage}
                                for seg in added_net)
        added_all.extend(added_net)
        totals["nets_changed"] += 1
        totals["segments_removed"] += len(removed_net)
        totals["segments_added"] += len(added_net)
        totals["saved_mm"] += before_length - after_length

        # Keep the persistent KRT map authoritative for the following net.
        context.refresh_net_obstacles(net_id)

    totals["saved_mm"] = round(totals["saved_mm"], 4)
    totals["algorithm_ms"] = round(totals["algorithm_ms"], 3)
    return strips, added_all, changes, totals
