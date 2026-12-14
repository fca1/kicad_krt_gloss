"""Generate and validate finite same-layer and via alternatives before packing."""

from collections import defaultdict
from dataclasses import dataclass, replace
from math import dist

from .board_views import board_views
from .execution import perf_counter
from .finish_paste import PasteDomain
from .finish_terminals import entries_allow, visible_entries
from .krt_api import calculate_route_length as length, point_to_segment_distance
from .physical import contacts, ends, key
from .profiles import bends, connectors, octile, paths, profiles, smooth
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


def straight_choices(path, step, deadline):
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
                for new in profiles(line, c[i:j], step):
                    yield Edit(c[i:j], new, drop, (a, b))


def via_choices(context, via, left, right, deadline):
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
                for x in profiles((pos, a), c[:i], step):
                    for y in profiles((pos, b), d[:j], step):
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
    for n in nets:
        if perf_counter() >= deadline:
            return
        tracks = views.segments(n)
        vias = views.vias(n)
        if not tracks:
            continue
        graph = contacts(board, n, tracks, vias)
        stats["coincident_objects"] += len(graph.duplicates)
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
                            if not getattr(via, "locked", False) and not getattr(
                                via, "free", False
                            ):
                                by_via[id(via)].append(side)
                yield from straight_choices(path, context.coord.grid_step, deadline)
            for via in vias:
                if perf_counter() >= deadline:
                    return
                sides = by_via[id(via)]
                if (
                    len(sides) == 2
                    and sides[0].tracks[0].layer != sides[1].tracks[0].layer
                ):
                    yield from via_choices(context, via, *sides, deadline)

        for edit in proposals():
            if perf_counter() >= deadline:
                return
            stats["layouts"] += 1
            if edit.gain < -1e-9:
                continue
            if not context.clearance_adapter.connector_clears(edit.new):
                continue
            if edit.via and (
                not paste.allows(edit.moved)
                or not context.clearance_adapter.via_clears(
                    edit.moved, ignored_via=edit.via
                )
            ):
                continue
            if not context.thermal_contacts.allows(edit.new, edit.moved):
                continue
            ids = {id(s) for s in edit.old}
            outside = [s for s in tracks if id(s) not in ids]
            if any(
                _creates_boundary_right_angle(t, pt, outside)
                for t in edit.new
                for pt in ends(t)
                if pt in edit.anchors
            ):
                continue
            if _touches_other_same_net(
                edit.new, outside, [v for v in vias if v is not edit.via], edit.anchors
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
            if not entries_allow(pads, tracks, outside + list(edit.new), before=prior):
                continue
            yield edit
