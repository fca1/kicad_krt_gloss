"""Geometry and visible pad angles on serialized KiCad copper."""

from collections import defaultdict
import hashlib
import math
from dgloss.krt_api import parse_kicad_pcb, point_to_pad_distance


def measure(path):
    pcb = parse_kicad_pcb(str(path))
    graph = defaultdict(list)
    distance = 0.0
    tracks = 0
    for segment in pcb.segments:
        if segment.graphic:
            continue
        tracks += 1
        a = (round(segment.start_x, 6), round(segment.start_y, 6))
        b = (round(segment.end_x, 6), round(segment.end_y, 6))
        distance += math.dist(a, b)
        if a != b:
            graph[segment.net_id, segment.layer, a].append(b)
            graph[segment.net_id, segment.layer, b].append(a)

    stops = {(v.net_id, (round(v.x, 6), round(v.y, 6))) for v in pcb.vias}
    exits = {}
    for net, pads in pcb.pads_by_net.items():
        for pad in pads:
            center = round(pad.global_x, 6), round(pad.global_y, 6)
            stops.add((net, center))
            if (
                pad.drill
                or abs(pad.size_x - pad.size_y) < 1e-6
                or pad.shape not in ("rect", "roundrect", "oval")
            ):
                continue
            axis = math.radians(pad.rect_rotation) + (
                math.pi / 2 if pad.size_y > pad.size_x else 0
            )
            for layer in pcb.board_info.copper_layers:
                if layer not in pad.layers and "*.Cu" not in pad.layers:
                    continue
                point = center
                visited = set()
                while point not in visited:
                    visited.add(point)
                    next_points = [
                        p
                        for p in graph.get((net, layer, point), ())
                        if p not in visited
                    ]
                    if len(next_points) != 1:
                        break
                    end = next_points[0]
                    if point_to_pad_distance(*end, pad) > 1e-6:
                        dx, dy = end[0] - point[0], end[1] - point[1]
                        sine = abs(
                            dx * math.sin(axis) - dy * math.cos(axis)
                        ) / math.hypot(dx, dy)
                        key = f"{pad.component_ref}.{pad.pad_number} {layer} {pcb.nets[net].name}"
                        exits[key] = round(math.degrees(math.asin(min(1, sine))), 2)
                        break
                    point = end
    bends = sharp = 0
    for (net, _, point), ends in graph.items():
        if len(ends) != 2 or (net, point) in stops:
            continue
        a, b = ends
        dot = sum((x - p) * (y - p) for x, y, p in zip(a, b, point))
        cosine = dot / (math.dist(a, point) * math.dist(b, point))
        bends += cosine > -0.999999
        sharp += cosine >= -1e-6
    return (
        dict(
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            mm=distance,
            segments=tracks,
            bends=bends,
            sharp=sharp,
        ),
        exits,
    )


def compare(before, after):
    original, start = before
    final, end = after
    common = start.keys() & end.keys()
    return dict(
        source=original,
        output=final,
        saved_mm=round(original["mm"] - final["mm"], 6),
        bends_removed=original["bends"] - final["bends"],
        sharp_removed=original["sharp"] - final["sharp"],
        comparable=len(common),
        improved=sum(end[k] < start[k] for k in common),
        axial_gained=sum(end[k] == 0 < start[k] for k in common),
        degraded=sum(end[k] > start[k] for k in common),
        lost=sorted(start.keys() - end.keys()),
        added=sorted(end.keys() - start.keys()),
        angles={k: [start[k], end[k]] for k in sorted(common) if start[k] != end[k]},
    )
