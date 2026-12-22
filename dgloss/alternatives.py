"""Generate and validate finite same-layer and via alternatives before packing."""

from collections import defaultdict
from dataclasses import dataclass, replace
from math import dist

from .rules import via_below_board_minimum
from .board_views import board_views
from .execution import perf_counter
from .finish_paste import PasteDomain
from .finish_terminals import preserves_exit, visible_entries
from .krt_api import calculate_route_length as length, point_to_segment_distance
from .physical import contacts, ends, key, preserves_contact
from .profiles import bends, connectors, octile, paths, profiles, smooth, width_budget
from .route_geometry import _touches_other_same_net, _octolinear_points
from .via_mobile import _candidate_positions, _creates_boundary_right_angle


@dataclass(frozen=True)
class Edit:
    old: tuple
    new: tuple
    turns: int
    anchors: tuple
    via: object = None
    moved: object = None
    improved_entries: int = 0

    @property
    def net(self):
        return self.old[0].net_id

    @property
    def gain(self):
        return length(self.old) - length(self.new)

    def resources(self):
        # Shared boundary vertices would make two local bend counts non-additive.
        for s in self.old:
            for p in ends(s):
                yield (s.net_id, s.layer, p)
        if self.via:
            yield id(self.via)


def straight_choices(path, step, deadline, adapter=None):
    c, p = path.tracks, path.points
    prefix = [0.0]
    for s in c:
        prefix.append(prefix[-1] + dist(*ends(s)))
    for i in range(len(c) - 1):
        for j in range(i + 2, len(p)):
            if perf_counter() >= deadline:
                return
            a, b = p[i], p[j]
            slack = prefix[j] - prefix[i] - octile(a, b)
            if slack < -1e-8 or a == b:
                continue
            local = p[max(0, i - 1) : j + 2]
            before = bends(local)
            if not before:
                continue
            for line in connectors(a, b, c[i]):
                after = p[max(0, i - 1) : i] + line + p[j + 1 : j + 2]
                drop = before - bends(after)
                if drop < 0 or (drop == 0 and slack < 1e-6) or not smooth(after):
                    continue
                if adapter and not narrow_support_clears(adapter, line, c[i:j]):
                    continue
                for new in profiles(line, c[i:j], step):
                    yield Edit(c[i:j], new, drop, (a, b))


def narrow_support_clears(adapter, points, source):
    """The minimum-width capsule is contained in every legal profile."""
    from .krt_api import Segment

    widths = {s.width for s in source}
    if len(widths) == 1:
        return True
    s = source[0]
    return all(
        adapter.segment_clears(Segment(*p, *q, min(widths), s.layer, s.net_id))
        for p, q in zip(points, points[1:])
    )


def via_choices(context, via, left, right, deadline, adapter=None):
    """Consider every prefix on BOTH layers, even at a width boundary."""
    step = context.coord.grid_step
    c, p = left.tracks, left.points
    d, r = right.tracks, right.points
    for i in range(1, len(p)):
        for j in range(1, len(r)):
            if perf_counter() >= deadline:
                return
            a, b = p[i], r[j]
            old = c[:i] + d[:j]
            limit = length(old)
            if limit - octile(a, b) < 1e-6:
                continue
            before = bends(p[: i + 2]) + bends(r[: j + 2])
            for point in _candidate_positions(context, a, b, (via.x, via.y)):
                pos = tuple(round(x, 6) for x in point)
                if pos == (via.x, via.y) or limit - dist(pos, a) - dist(pos, b) < 1e-6:
                    continue
                if not _octolinear_points(a, pos) or not _octolinear_points(b, pos):
                    continue
                u = (pos,) + p[i : i + 2]
                v = (pos,) + r[j : j + 2]
                drop = before - bends(u) - bends(v)
                if drop < 0 or not smooth(u) or not smooth(v):
                    continue
                if adapter and (
                    not narrow_support_clears(adapter, (pos, a), c[:i])
                    or not narrow_support_clears(adapter, (pos, b), d[:j])
                ):
                    continue
                second = tuple(profiles((pos, b), d[:j], step, via_leg=True))
                if not second:
                    continue
                for x in profiles((pos, a), c[:i], step, via_leg=True):
                    for y in second:
                        if not width_budget(old, x + y):
                            continue
                        yield Edit(
                            old,
                            x + y,
                            drop,
                            (a, b),
                            via,
                            replace(via, x=pos[0], y=pos[1], uuid=""),
                        )


def candidates(context, nets, move_vias, deadline, stats):
    board = context.pcb_data
    views = board_views(board)
    paste = PasteDomain(board) if move_vias else None
    coincident = 0
    for n in nets:
        if perf_counter() >= deadline:
            return
        tracks = views.segments(n)
        vias = views.vias(n)
        if not tracks:
            continue
        graph = contacts(board, n, tracks, vias)
        coincident += len(graph.duplicates)
        stats["coincident_objects"] = max(stats["coincident_objects"], coincident)
        pads = board.pads_by_net.get(n, ())
        prior = visible_entries(tracks, pads)
        by_via = defaultdict(list)
        members = list(paths(context, n, tracks, graph))

        def proposals():
            for path in members:
                if perf_counter() >= deadline:
                    return
                if move_vias:
                    for side in (path, path.reversed()):
                        node = key(side.points[0]), side.tracks[0].layer
                        if node in graph.links:
                            via = graph.links[node][2]
                            if (not getattr(via, "locked", False)
                                    and not getattr(via, "free", False)
                                    and not via_below_board_minimum(context.config, via)):
                                by_via[id(via)].append(side)
                yield from straight_choices(
                    path, context.coord.grid_step, deadline, context.clearance_adapter
                )
            for via in vias:
                if perf_counter() >= deadline:
                    return
                sides = by_via[id(via)]
                if (
                    len(sides) == 2
                    and sides[0].tracks[0].layer != sides[1].tracks[0].layer
                ):
                    yield from via_choices(
                        context, via, *sides, deadline, context.clearance_adapter
                    )
                    from .via_supports import rails, slides

                    yield from rails(context, via, *sides, deadline)
                    yield from rails(context, via, *sides[::-1], deadline)
                    yield from slides(context, via, *sides, deadline)
                    yield from slides(context, via, *sides[::-1], deadline)

        seen = set()
        via_checks = {}
        boundaries = {}
        for edit in proposals():
            if perf_counter() >= deadline:
                return
            stats["layouts"] += 1
            if edit.gain < -1e-9 or (edit.via and not width_budget(edit.old, edit.new)):
                continue
            # Une même fenêtre peut être générée par les deux orientations
            # des supports. Ne fusionner que des objets physiquement identiques.
            signature = (tuple(id(s) for s in edit.old), edit.anchors, edit.turns,
                         id(edit.via), (edit.moved.x, edit.moved.y) if edit.moved else None,
                         tuple((s.layer, s.width, ends(s)) for s in edit.new))
            if signature in seen:
                stats["duplicates"] += 1
                continue
            seen.add(signature)
            if not context.clearance_adapter.connector_clears(edit.new):
                continue
            if edit.via:
                tag = (id(edit.via), edit.moved.x, edit.moved.y)
                if tag not in via_checks:
                    via_checks[tag] = paste.allows(
                        edit.moved
                    ) and context.clearance_adapter.via_clears(
                        edit.moved, ignored_via=edit.via
                    )
                if not via_checks[tag]:
                    continue
            if not context.thermal_contacts.allows(edit.new, edit.moved):
                continue
            # Tracks stay fixed for this enumeration. Neighbour vectors
            # depend on the exact removed tracks, layer and anchor only.
            if signature[0] not in boundaries:
                ids = set(signature[0])
                boundaries[signature[0]] = [s for s in tracks if id(s) not in ids], {}
            outside, neighbors = boundaries[signature[0]]
            if any(
                _creates_boundary_right_angle(t, pt, outside, neighbors)
                for t in edit.new
                for pt in ends(t)
                if pt in edit.anchors
            ):
                continue
            if _touches_other_same_net(
                edit.new,
                outside,
                [
                    v
                    for v in vias
                    if v is not edit.via and not preserves_contact(edit, v, graph)
                ],
                edit.anchors,
            ):
                continue
            if edit.moved and any(
                point_to_segment_distance(
                    edit.moved.x, edit.moved.y, *ends(s)[0], *ends(s)[1]
                )
                <= (edit.moved.size + s.width) / 2
                for s in outside
            ):
                continue
            if prior:
                final = visible_entries(outside + list(edit.new), pads)
                if not all(preserves_exit(v, final.get(k)) for k, v in prior.items()):
                    continue
                count = sum(final[k] < v - 1e-9 for k, v in prior.items())
                if count:
                    edit = replace(edit, improved_entries=count)
            yield edit
