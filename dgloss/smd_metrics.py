"""Geometry and visible pad angles on serialized KiCad copper."""

from collections import defaultdict
import hashlib
import math
from dgloss.krt_api import parse_kicad_pcb
from .finish_terminals import visible_entries


def measure(path):
    # Metrics read only copper and pads. Never chain the annotation dashes
    # on User.1 into router guides, even on an already glossed board.
    pcb = parse_kicad_pcb(str(path), guide_layer="")
    graph = defaultdict(list)
    distance = 0.0
    by_net = defaultdict(list)
    tracks = 0
    for segment in pcb.segments:
        if segment.graphic:
            continue
        tracks += 1
        by_net[segment.net_id].append(segment)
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
        by_id = {id(pad): pad for pad in pads}
        for (identity, layer), sine in visible_entries(by_net[net], pads).items():
            pad = by_id[identity]
            key = f"{pad.component_ref}.{pad.pad_number} {layer} {pcb.nets[net].name}"
            exits[key] = round(math.degrees(math.asin(min(1, sine))), 2)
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
