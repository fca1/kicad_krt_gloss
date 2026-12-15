"""Geometry and visible pad angles on serialized KiCad copper."""

from collections import Counter, defaultdict
import hashlib
import math
from dgloss.krt_api import parse_kicad_pcb
from .finish_terminals import visible_entries


def _arc_spans(segments):
    """Collapse KRT's equal-angle chords for length and tangent measurements.

    All pieces of a KiCad arc inherit its UUID. Leave unrelated segments,
    malformed groups and degenerate arcs on the ordinary measurement path.
    """
    groups = defaultdict(list)
    for s in segments:
        if getattr(s, "uuid", None) and not s.graphic:
            groups[s.uuid].append(s)
    spans = {}
    for parts in groups.values():
        if len(parts) < 2:
            continue
        if any((a.net_id, a.layer, a.end_x, a.end_y) !=
               (b.net_id, b.layer, b.start_x, b.start_y) for a, b in zip(parts, parts[1:])):
            continue
        vectors = [complex(s.end_x - s.start_x, s.end_y - s.start_y) for s in parts]
        if not all(vectors):
            continue
        step = vectors[1] / vectors[0]
        half = math.atan2(step.imag, step.real) / 2
        turn = complex(math.cos(half), math.sin(half))
        if abs(half) < 1e-10 or any(abs(v - u * turn * turn) > 1e-8
                                   for u, v in zip(vectors, vectors[1:])):
            continue
        start = complex(parts[0].start_x, parts[0].start_y)
        end = complex(parts[-1].end_x, parts[-1].end_y)
        length = sum(map(abs, vectors)) * half / math.sin(half)
        spans[id(parts[0])] = (start, end, vectors[0] / turn, vectors[-1] * turn, length)
        spans.update((id(s), None) for s in parts[1:])
    return spans


def measure(path):
    # Metrics read only copper and pads. Never chain the annotation dashes
    # on User.1 into router guides, even on an already glossed board.
    pcb = parse_kicad_pcb(str(path), guide_layer="")
    graph = defaultdict(list)
    distance = 0.0
    by_net = defaultdict(list)
    tracks = 0
    arcs = _arc_spans(pcb.segments)
    for segment in pcb.segments:
        if segment.graphic:
            continue
        by_net[segment.net_id].append(segment)
        if id(segment) in arcs:
            span = arcs[id(segment)]
            if span:
                start, end, incoming, outgoing, length = span
                distance += length
                tracks += 1
                for p, d in ((start, incoming), (end, -outgoing)):
                    key = round(p.real, 6), round(p.imag, 6)
                    graph[segment.net_id, segment.layer, key].append(
                        (key[0] + d.real, key[1] + d.imag))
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
        # Une empreinte peut relier deux pastilles éloignées portant le
        # même numéro. Identifier les deux même si une sortie disparaît.
        labels = Counter((p.component_ref, p.pad_number) for p in pads)
        by_id = {id(pad): pad for pad in pads}
        for (identity, layer), sine in visible_entries(by_net[net], pads).items():
            pad = by_id[identity]
            key = f"{pad.component_ref}.{pad.pad_number} {layer} {pcb.nets[net].name}"
            if labels[pad.component_ref, pad.pad_number] > 1:
                key += f" ({pad.global_x:.6f}, {pad.global_y:.6f})"
                if key in exits:
                    key += f" #{getattr(pad, 'uuid', '') or list(by_id).index(identity)}"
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
