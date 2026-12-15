"""Check retained track tips whose physical support was removed by an edit."""
from collections import Counter, defaultdict
from math import dist

from .krt_api import point_to_segment_distance, point_to_pad_distance, via_copper_layers
from .physical import ends
from .pad_terminals import _pad_on_layer


def lost_support(pcb, delta):
    # A preserved pad partition can hide a loose tip in the middle of
    # another track. Refilled zones remain the native DRC's responsibility.
    zones = {z.net_id for z in getattr(pcb, "zones", ()) or ()}
    removed = defaultdict(list)
    new = set()
    for row in delta.segments:
        if "old" in row:
            s = row["old"]
            if s.net_id not in zones:
                removed[s.net_id, s.layer].append(s)
        if "new" in row:
            new.add(id(row["new"]))
    if not removed:
        return
    live = defaultdict(list)
    for s in pcb.segments:
        key = s.net_id, s.layer
        if key in removed:
            live[key].append(s)
    for (net, layer), tracks in live.items():
        degree = Counter(p for s in tracks for p in ends(s))
        for track in tracks:
            if id(track) in new or track.graphic:
                continue
            for point in ends(track):
                if degree[point] > 1:
                    continue
                half = track.width / 2 + 1e-9

                def touches(s):
                    a, b = ends(s)
                    return point_to_segment_distance(*point, *a, *b) <= half + s.width / 2

                if not any(map(touches, removed[net, layer])):
                    continue
                if any(s is not track and touches(s) for s in tracks):
                    continue
                if any(_pad_on_layer(pad, layer) and point_to_pad_distance(*point, pad) <= half
                       for pad in pcb.pads_by_net.get(net, ())):
                    continue
                if any(v.net_id == net and dist(point, (v.x, v.y)) <= half + v.size / 2
                       and layer in via_copper_layers(v, pcb.board_info.copper_layers)
                       for v in pcb.vias):
                    continue
                return net
