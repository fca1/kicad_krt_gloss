"""Boundary conditions for an exposed track at an elongated SMD terminal."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
import math
from .finish_geometry import NM, native
from .krt_api import SpatialIndex, point_to_pad_distance

# Match the serialized copper measurement at KiCad's nanometre resolution.
EXIT_TOL_MM = 1e-6


def exposed(point, pad):
    return point_to_pad_distance(*point, pad) > EXIT_TOL_MM


def pad_axis(pads, point, layer):
    for pad in pads:
        if (
            layer not in pad.layers
            and "*.Cu" not in pad.layers
            or max(abs(point[0] / NM - pad.global_x), abs(point[1] / NM - pad.global_y))
            > (pad.size_x + pad.size_y) / 2
            or point_to_pad_distance(point[0] / NM, point[1] / NM, pad) > 1e-8
            or pad.drill
            or pad.shape not in ("rect", "roundrect", "oval")
            or abs(pad.size_x - pad.size_y) < 1e-6
        ):
            continue
        angle = math.radians(getattr(pad, "rect_rotation", 0))
        if pad.size_y > pad.size_x:
            angle += math.pi / 2
        return (
            (math.cos(angle), math.sin(angle)),
            max(pad.size_x, pad.size_y) * NM / 2,
            min(pad.size_x, pad.size_y) * NM / 2,
            pad,
        )
    return None


def exit_error(path, terminal):
    """Sine of the unsigned axis error of the first edge leaving convex pad copper."""
    if terminal is None:
        return None
    axis, _, _, pad = terminal
    for a, b in zip(path, path[1:]):
        if exposed((b[0] / NM, b[1] / NM), pad):
            dx, dy = b[0] - a[0], b[1] - a[1]
            return abs(dx * axis[1] - dy * axis[0]) / math.hypot(dx, dy)
    return None


def preserves_exit(before, after):
    return before is None or (after is not None and after <= before + 1e-9)


def visible_entries(segments, pads, *, owners=None):
    """Measure a unique inside-to-outside edge per pad and layer on one net."""
    graph = defaultdict(lambda: defaultdict(list))
    for seg in segments:
        if seg.graphic:
            continue
        a, b = native((seg.start_x, seg.start_y)), native((seg.end_x, seg.end_y))
        if a != b:
            graph[seg.layer][a].append((b, seg))
            graph[seg.layer][b].append((a, seg))
    points = {layer: sorted(nodes) for layer, nodes in graph.items()}
    result = {}
    for pad in pads:
        center = native((pad.global_x, pad.global_y))
        for layer, nodes in graph.items():
            terminal = pad_axis((pad,), center, layer)
            if terminal is None:
                continue
            # A terminal need not be at the pad centre. Use bounds only to
            # narrow the search. KRT decides copper membership at both ends.
            dx, dy = SpatialIndex._pad_half_extents(pad)
            rx, ry = math.ceil(dx * NM) + 2, math.ceil(dy * NM) + 2
            x, y = center
            ordered = points[layer]
            lo = bisect_left(ordered, (x - rx,))
            hi = bisect_right(ordered, (x + rx, math.inf))
            exits = []
            for a in ordered[lo:hi]:
                if abs(a[1] - y) > ry or exposed((a[0] / NM, a[1] / NM), pad):
                    continue
                for b, segment in nodes[a]:
                    error = exit_error((a, b), terminal)
                    if error is not None:
                        exits.append((error, segment))
                if len(exits) > 1:
                    break
            if len(exits) == 1:
                result[id(pad), layer] = exits[0][0]
                if owners is not None:
                    owners[id(pad), layer] = exits[0][1]
    return result


def entries_allow(pads, current, proposed, *, before=None, after=None):
    if not pads:
        return True
    if before is None:
        before = visible_entries(current, pads)
    if not before:
        return True
    if after is None:
        after = visible_entries(proposed, pads)
    return all(preserves_exit(error, after.get(key)) for key, error in before.items())
