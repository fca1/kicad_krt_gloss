"""Exact endpoint incidence, plus unambiguous contacts on actual via copper.

Point identity never uses a clearance tolerance. A physical bridge requires a
unique track end inside each of two annuli on different spanned layers. Any
extra touch, through track, stacked via or ambiguous endpoint fences the via.
"""

from collections import defaultdict
from dataclasses import dataclass
from math import dist

from .krt_api import point_to_segment_distance, via_copper_layers


def ends(track):
    return (track.start_x, track.start_y), (track.end_x, track.end_y)


def key(point):
    return tuple(round(x * 1_000_000) for x in point)


def geometry(track):
    return track.layer, tuple(sorted(map(key, ends(track)))), track.width


@dataclass
class Contacts:
    links: dict
    stops: set
    duplicates: set


def contacts(board, net, tracks, vias):
    stack = getattr(getattr(board, "board_info", None), "copper_layers", None)
    groups = defaultdict(list)
    for s in tracks:
        groups[geometry(s)].append(s)
    duplicates = {id(s) for group in groups.values() if len(group) > 1 for s in group}
    stops, bridges, owners = set(), [], defaultdict(set)
    for via in vias:
        if via.net_id != net:
            continue
        layers = via_copper_layers(via, stack)
        center = via.x, via.y
        radius = via.size / 2
        touched = []
        ambiguous = False
        for s in tracks:
            if s.layer not in layers:
                continue
            a, b = ends(s)
            reach = radius + s.width / 2
            if (
                min(a[0], b[0]) - reach > via.x
                or max(a[0], b[0]) + reach < via.x
                or min(a[1], b[1]) - reach > via.y
                or max(a[1], b[1]) + reach < via.y
            ):
                continue
            if point_to_segment_distance(*center, *a, *b) > reach + 1e-9:
                continue
            nodes = [
                (key(p), s.layer) for p in (a, b) if dist(p, center) <= reach + 1e-9
            ]
            stops.update(nodes)
            for node in nodes:
                owners[node].add(id(via))
            if (
                len(nodes) != 1
                or min(dist(a, center), dist(b, center)) > radius + 1e-9
                or id(s) in duplicates
                or getattr(s, "locked", False)
                or getattr(s, "gloss_arc_fixed", False)
            ):
                ambiguous = True
                continue
            touched.append((nodes[0], s))
        if not ambiguous and len(touched) == 2 and touched[0][0][1] != touched[1][0][1]:
            bridges.append((via, *touched))
    links = {}
    for via, (a, s), (b, t) in bridges:
        if len(owners[a]) == len(owners[b]) == 1:
            links[a] = (b, t, via)
            links[b] = (a, s, via)
    return Contacts(links, stops, duplicates)
