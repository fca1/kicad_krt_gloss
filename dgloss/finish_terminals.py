"""Boundary conditions for an exposed track at an elongated SMD terminal."""

from collections import defaultdict
import math
from .finish_geometry import NM, native
from .krt_api import point_to_pad_distance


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
        if point_to_pad_distance(b[0] / NM, b[1] / NM, pad) > 1e-8:
            dx, dy = b[0] - a[0], b[1] - a[1]
            return abs(dx * axis[1] - dy * axis[0]) / math.hypot(dx, dy)
    return None


def preserves_exit(before, after):
    return before is None or (after is not None and after <= before + 1e-9)


def visible_entries(segments, pads):
    """Trace each unambiguous centre connection through copper inside the pad."""
    graph = defaultdict(list)
    for seg in segments:
        if seg.graphic:
            continue
        a, b = native((seg.start_x, seg.start_y)), native((seg.end_x, seg.end_y))
        if a != b:
            graph[seg.layer, a].append(b)
            graph[seg.layer, b].append(a)
    result = {}
    for pad in pads:
        center = native((pad.global_x, pad.global_y))
        for layer in pad.layers:
            if (layer, center) not in graph:
                continue
            terminal = pad_axis((pad,), center, layer)
            if terminal is None:
                continue
            visited = {center}
            point = center
            while True:
                following = [p for p in graph[layer, point] if p not in visited]
                if len(following) != 1:
                    break
                end = following[0]
                if point_to_pad_distance(end[0] / NM, end[1] / NM, pad) > 1e-6:
                    result[id(pad), layer] = exit_error((point, end), terminal)
                    break
                visited.add(end)
                point = end
    return result


def entries_allow(pads, current, proposed):
    before = visible_entries(current, pads)
    if not before:
        return True
    after = visible_entries(proposed, pads)
    return all(preserves_exit(error, after.get(key)) for key, error in before.items())
