"""Preserve local pieces of the reference zone fill which carry a thermal contact."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
import math
import re

from shapely import LineString, Point, Polygon, STRtree, box, clip_by_rect
from .krt_api import (
    find_matching_paren, iter_zone_blocks, pad_zone_connection, read_board_text,
    uuid_or_tstamp, via_on_layer,
)


def saved_fills(path, wanted):
    """KiCad stores each filled island as a ring with bridged holes."""
    text = read_board_text(path)
    for body, _ in iter_zone_blocks(text):
        header, _, _ = body.partition("(polygon")
        uid = uuid_or_tstamp(header)
        if uid not in wanted:
            continue
        for match in re.finditer(r"\(filled_polygon\b", body):
            block = body[match.start():find_matching_paren(body, match.start())]
            layer = re.search(r'\(layer\s+"([^"]+)"\)', block)
            if layer:
                points = [(float(x), float(y)) for x, y in re.findall(
                    r"\(xy\s+([-+.\deE]+)\s+([-+.\deE]+)\)", block
                )]
                if len(points) >= 3:
                    yield uid, layer[1], points, ()


def pad_bounds(pad):
    if pad.polygons:
        pts = [p for ring in pad.polygons for p in ring]
        if pts:
            xs, ys = zip(*pts)
            return min(xs), min(ys), max(xs), max(ys)
    angle = math.radians(pad.rect_rotation)
    c, s = abs(math.cos(angle)), abs(math.sin(angle))
    dx = (pad.size_x * c + pad.size_y * s) / 2
    dy = (pad.size_x * s + pad.size_y * c) / 2
    return pad.global_x - dx, pad.global_y - dy, pad.global_x + dx, pad.global_y + dy


class ThermalContacts:
    def __init__(self, pcb, adapter):
        self.by_layer = {}
        self.rejected = 0
        self.count = 0
        self.adapter = adapter
        windows = {}
        for z in pcb.zones:
            if z.teardrop or not z.uuid or z.thermal_gap is None or z.min_thickness is None:
                continue
            pads = [pad for pad in pcb.pads_by_net.get(z.net_id, ())
                    if (z.layer in pad.layers or "*.Cu" in pad.layers)
                    and pad_zone_connection(pad, z) == "thermal"]
            if pads:
                windows[z.uuid, z.layer] = z, pads
        if not windows:
            return
        if hasattr(pcb, "gloss_live_fills"):
            fills = pcb.gloss_live_fills
        elif pcb.source_path:
            fills = saved_fills(pcb.source_path, {uid for uid, _ in windows})
        else:
            return
        islands = defaultdict(list)
        for uid, layer, shell, holes in fills:
            key = uid, layer
            if key not in windows or len(shell) < 3:
                continue
            shape = Polygon(shell, holes)
            # Fractured KiCad rings revisit their hole bridge. Restoring their
            # polygonal interior drops that zero-width seam, retaining holes.
            if not shape.is_valid:
                shape = shape.buffer(0)
            if not shape.is_empty:
                islands[key].append(shape)
        layers = defaultdict(list)
        for key, shapes in islands.items():
            zone, pads = windows[key]
            tree = STRtree(shapes)
            reach = zone.thermal_gap + zone.min_thickness
            clearance = max(zone.clearance or 0, adapter._effective_clearance(zone.net_id, zone.layer))
            for pad in pads:
                x1, y1, x2, y2 = pad_bounds(pad)
                core = box(x1, y1, x2, y2)
                limits = x1 - reach, y1 - reach, x2 + reach, y2 + reach
                for index in tree.query(core):
                    piece = clip_by_rect(shapes[index], *limits)
                    for part in getattr(piece, "geoms", (piece,)):
                        if not part.is_empty and part.area and part.intersects(core):
                            layers[zone.layer].append((part, zone.net_id, clearance))
        for layer, patches in layers.items():
            self.by_layer[layer] = ContactIndex(patches)
            self.count += len(patches)

    def _clears(self, layer, net, a, b, radius):
        clearance = self.adapter._effective_clearance(net, layer)
        index = self.by_layer[layer]
        shape = None
        for patch, required in index.near(net, a, b, radius + max(clearance, index.clearance)):
            if shape is None:
                shape = Point(a) if a == b else LineString((a, b))
            if shape.distance(patch) + 1e-6 < radius + max(required, clearance):
                self.rejected += 1
                return False
        return True

    def allows(self, tracks, via=None):
        for s in tracks:
            if s.layer in self.by_layer and not self._clears(
                s.layer, s.net_id, (s.start_x, s.start_y), (s.end_x, s.end_y), s.width / 2
            ):
                return False
        if via:
            center = via.x, via.y
            for layer in self.by_layer:
                if via_on_layer(via, layer) and not self._clears(
                    layer, via.net_id, center, center, via.size / 2
                ):
                    return False
        return True


class ContactIndex:
    """Interval rejection before constructing any GEOS query geometry."""

    def __init__(self, patches):
        self.items = sorted(((part.bounds, owner, part, clearance)
                             for part, owner, clearance in patches), key=lambda row: row[0][0])
        self.left = [bounds[0] for bounds, *_ in self.items]
        self.width = max(bounds[2] - bounds[0] for bounds, *_ in self.items)
        self.clearance = max(row[3] for row in self.items)

    def near(self, net, a, b, margin):
        x1, x2 = min(a[0], b[0]) - margin, max(a[0], b[0]) + margin
        y1, y2 = min(a[1], b[1]) - margin, max(a[1], b[1]) + margin
        lo = bisect_left(self.left, x1 - self.width)
        hi = bisect_right(self.left, x2)
        for i in range(lo, hi):
            (_, bottom, right, top), owner, part, clearance = self.items[i]
            if owner != net and right >= x1 and bottom <= y2 and top >= y1:
                yield part, clearance
