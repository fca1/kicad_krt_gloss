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
                not nodes
                or id(s) in duplicates
                or getattr(s, "locked", False)
                or getattr(s, "gloss_arc_fixed", False)
            ):
                ambiguous = True
            touched.append(s)
        if ambiguous:
            continue
        # A taper can have multiple short steps inside the same via. Trace
        # each side to its sole terminal, never across a fork or a through run.
        by_layer = defaultdict(list)
        for s in touched:
            by_layer[s.layer].append(s)
        if len(by_layer) != 2:
            continue
        terminals = []
        inside = set()
        for layer, group in by_layer.items():
            adj = defaultdict(list)
            for s in group:
                for p in ends(s):
                    adj[p].append(s)
            tips = [p for p, v in adj.items() if len(v) == 1]
            if len(tips) != 2 or any(len(v) > 2 for v in adj.values()):
                break
            inner = [p for p in tips if dist(p, center) <= radius + 1e-9]
            if len(inner) != 1:
                break
            tip = inner[0]
            other = next(p for p in tips if p != tip)
            if dist(other, center) <= radius + adj[other][0].width / 2:
                break
            seen = set()
            at = tip
            while at != other and at not in seen:
                seen.add(at)
                choices = [p for edge in adj[at] for p in ends(edge) if p not in seen]
                if len(choices) != 1:
                    break
                at = choices[0]
            if at != other or len(seen) != len(group):
                break
            if any(dist(p, center) > radius + 1e-9 for p in seen):
                break
            inside.update((key(p), layer) for p in seen if p != tip)
            terminals.append(((key(tip), layer), adj[tip][0]))
        if len(terminals) == 2:
            bridges.append((via, *terminals, inside))
    links = {}
    for via, (a, s), (b, t), inside in bridges:
        if all(len(owners[node]) == 1 for node in inside | {a, b}):
            stops.difference_update(inside)
            links[a] = (b, t, via)
            links[b] = (a, s, via)
    return Contacts(links, stops, duplicates)


def preserves_contact(edit, via, graph):
    """Prove that the only contact is the very same terminal ray.

    Each ray must extend beyond the entire contact disk before it can
    turn. Checking all new pieces excludes any second contact on the way.
    """
    from .profiles import direction

    center = via.x, via.y
    contact = False
    for s in edit.new:
        a, b = ends(s)
        radius = (s.width + via.size) / 2
        if point_to_segment_distance(*center, *a, *b) > radius + 1e-9:
            continue
        if contact:
            return False
        for anchor, other in ((a, b), (b, a)):
            link = graph.links.get((key(anchor), s.layer))
            if anchor not in edit.anchors or not link or link[2] is not via:
                continue
            reach = radius + dist(anchor, center)
            if dist(anchor, other) <= reach:
                continue
            for t in edit.old:
                if t.layer != s.layer or t.width != s.width or anchor not in ends(t):
                    continue
                x, y = ends(t)
                target = y if anchor == x else x
                if dist(anchor, target) > reach and direction(
                    anchor, target
                ) == direction(anchor, other):
                    contact = True
        if not contact:
            return False
    return contact
