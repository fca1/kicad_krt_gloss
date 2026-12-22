"""Prepared immutable geometry and physical broad-phase filters for Gloss.

Integrated from the validated performance prototype. KRT predicates remain
unchanged; pads/rules are fixed per run, copper arrays follow list revisions.
"""
import math
import numpy as np
from . import krt_clearance as clearance, krt_sweep as sweep


# Outside this range, rounding can consume KRT's nanometre comparison epsilon.
# This only disables the broad phase; the original exact calculation remains.
FILTER_COORD_LIMIT = clearance.FP_EPS_MM / (32 * np.finfo(float).eps)


def candidate_bounds(x1, y1, x2, y2, reach):
    values = (x1, y1, x2, y2, reach)
    if reach < 0 or not all(math.isfinite(v) and abs(v) <= FILTER_COORD_LIMIT
                            for v in values):
        return None
    margin = math.nextafter(reach + clearance.FP_EPS_MM, math.inf)
    return (math.nextafter(min(x1, x2)-margin, -math.inf),
            math.nextafter(min(y1, y2)-margin, -math.inf),
            math.nextafter(max(x1, x2)+margin, math.inf),
            math.nextafter(max(y1, y2)+margin, math.inf))


def polygon_bounds(polygons):
    """Enclose every component; malformed/extreme outlines use the exact path."""
    try:
        points = [point for ring in polygons for point in ring]
        if not points or any(not ring for ring in polygons):
            return None
        if any(len(point) != 2 or not all(
                math.isfinite(v) and abs(v) <= FILTER_COORD_LIMIT for v in point)
                for point in points):
            return None
        xs, ys = zip(*points)
        return (math.nextafter(min(xs), -math.inf),
                math.nextafter(min(ys), -math.inf),
                math.nextafter(max(xs), math.inf),
                math.nextafter(max(ys), math.inf))
    except (TypeError, ValueError, OverflowError):
        return None


def prepared_holes(self):
    """KRT's fixed drill capsules, retained for this adapter's single action."""
    if '_fixed_holes' not in self.__dict__:
        arrays = clearance._foreign_hole_capsules(self.pcb)
        _nid, ax, ay, bx, by, radius, local = arrays
        valid = np.ones(len(ax), dtype=bool)
        for values in (ax, ay, bx, by, radius, local):
            valid &= np.isfinite(values) & (np.abs(values) <= FILTER_COORD_LIMIT)
        valid &= radius >= 0
        with np.errstate(over='ignore', invalid='ignore'):
            bounds = (np.nextafter(np.minimum(ax, bx)-radius, -np.inf),
                      np.nextafter(np.minimum(ay, by)-radius, -np.inf),
                      np.nextafter(np.maximum(ax, bx)+radius, np.inf),
                      np.nextafter(np.maximum(ay, by)+radius, np.inf))
        self._fixed_holes = arrays, bounds, valid
    return self._fixed_holes


def early_segment(self, seg):
    effective = self._effective_clearance(seg.net_id, seg.layer)
    required = effective + seg.width / 2 - clearance.FP_EPS_MM
    if not self._pad_distance(seg.net_id, seg.start_x, seg.start_y,
            seg.end_x, seg.end_y, seg.layer, effective, seg.width / 2) >= required:
        return False
    if not clearance._exact_foreign_segment_distance(
            self.pcb, seg.net_id, seg.start_x, seg.start_y, seg.end_x, seg.end_y,
            seg.layer, net_clearances=self.net_clearances, base_clearance=effective,
            track_clearances=self.track_clearances,
            prepared_copper=self._prepared_copper(seg.layer), half_width=seg.width/2) >= required:
        return False
    return finish_segment(self, seg, effective)


def finish_segment(self, seg, effective):
    """KRT remains responsible for holes, board edges and keepouts."""
    if not clearance._exact_foreign_hole_distance(self.pcb, seg.net_id,
            seg.start_x, seg.start_y, seg.end_x, seg.end_y, self.npth_clearance,
            prepared_holes=self._prepared_holes(), half_width=seg.width/2
            ) >= self.npth_clearance + seg.width / 2 - clearance.FP_EPS_MM:
        return False
    if (getattr(self, "via_hole_floor", 0.) > effective or
            getattr(self, "track_via_limit", 0.) > effective):
        from .via_holes import segment_clear
        if not segment_clear(self, seg, effective):
            return False
    return self._edge_clears(seg) and self._keepouts_clear(seg)


def prepared_pad_distance(self, net_id, x1, y1, x2, y2, layer, effective, half_width):
    cache = self.__dict__.setdefault('_perf_fixed_pads', {})
    if layer not in cache:
        arrays = sweep._foreign_pad_arrays(self.pcb, layer)
        nid, cx, cy, hx, hy, radius, c, s, ex, ey, local, custom = arrays
        ix, iy = hx-radius, hy-radius
        corners_x = np.asarray([-ix, ix, ix, -ix])
        corners_y = np.asarray([-iy, -iy, iy, iy])
        ax = cx + corners_x*c - corners_y*s
        ay = cy + corners_x*s + corners_y*c
        cache[layer] = arrays, (ix, iy, ax, ay, np.roll(ax, -1, axis=0),
                               np.roll(ay, -1, axis=0)), {}, [
            (foreign_net, pad, polygon_bounds(pad.polygons))
            for foreign_net, pad in custom]
    arrays, geometry, rule_cache, custom_bounds = cache[layer]
    nid, cx, cy, hx, hy, radius, c, s, ex, ey, local, custom = arrays
    if effective not in rule_cache:
        rules = np.maximum(effective, local)
        if self.net_clearances:
            rules = np.maximum(rules, [self.net_clearances.get(int(n), effective) for n in nid])
        rule_cache[effective] = rules
    rules = rule_cache[effective]
    reach = rules + half_width
    near = ((nid != net_id) & (cx+ex >= min(x1, x2)-reach) &
            (cx-ex <= max(x1, x2)+reach) & (cy+ey >= min(y1, y2)-reach) &
            (cy-ey <= max(y1, y2)+reach))
    best = float('inf')
    if near.any():
        ix, iy, ax, ay, bx, by = geometry
        distance = np.min(sweep._seg_capsule_axis_dist(
            x1, y1, x2, y2, ax[:, near], ay[:, near], bx[:, near], by[:, near]), axis=0)
        for x, y in ((x1, y1), (x2, y2)):
            lx = (x-cx[near])*c[near]+(y-cy[near])*s[near]
            ly = -(x-cx[near])*s[near]+(y-cy[near])*c[near]
            distance = np.where((np.abs(lx) <= ix[near]) & (np.abs(ly) <= iy[near]), 0., distance)
        distance = np.maximum(0., distance-radius[near])
        best = float(np.min(distance-(rules[near]-effective)))
    return custom_distance(self, custom_bounds, net_id, x1, y1, x2, y2, effective, half_width, best)


def custom_distance(self, custom_bounds, net_id, x1, y1, x2, y2, effective, half_width, best=math.inf):
    """Keep KRT polygon checks identical on native and Python paths."""
    previous = None
    for foreign_net, pad, bounds in custom_bounds:
        if foreign_net != net_id:
            rule = max(effective, getattr(pad, 'local_clearance', 0.) or 0.,
                       (self.net_clearances or {}).get(foreign_net, effective))
            if rule != previous:
                query = candidate_bounds(x1, y1, x2, y2, rule+half_width)
                previous = rule
            if bounds and query is not None and (bounds[2] < query[0] or bounds[0] > query[2]
                                      or bounds[3] < query[1] or bounds[1] > query[3]):
                continue
            best = min(best, sweep.polygon_axis_distance(x1, y1, x2, y2, pad.polygons)
                       -(rule-effective))
    return best


class BoardSubset:
    def __init__(self, pcb, **overrides):
        self._source = pcb
        self.__dict__.update(overrides)

    def __getattr__(self, name):
        return getattr(self._source, name)


def via_subset(adapter, old, new):
    """Bound the complete swept copper and drill. Keep every uncertain obstacle."""
    pcb = adapter.pcb
    cache = adapter.__dict__.setdefault('_perf_via_arrays', {})
    if cache.get('segments') is not pcb.segments:
        cache['segments'] = pcb.segments  # retain the revision's objects
        raw = np.asarray([(s.start_x, s.start_y, s.end_x, s.end_y, s.width)
                          for s in pcb.segments], dtype=float).reshape((-1, 5))
        a, b, x, y, width = raw.T
        half = width / 2
        cache['bounds'] = np.array([np.minimum(a, x)-half, np.minimum(b, y)-half,
                                    np.maximum(a, x)+half, np.maximum(b, y)+half])
        cache['windows'] = {}
        cache['segment_rules'] = {}
    own = max(adapter.clearance, (adapter.net_clearances or {}).get(old.net_id, adapter.clearance))
    if own not in cache['segment_rules']:
        # The KRT stack rule takes the clearance value, not the segment.
        # Evaluate each distinct input once across revisions of this adapter.
        lookup = cache.setdefault("stack_rules", {})
        def stack(value):
            if value not in lookup:
                lookup[value] = adapter.config.stack_clearance(value)
            return lookup[value]
        if adapter.net_clearances:
            by_net = {n: stack(max(own, c)) for n, c in adapter.net_clearances.items()}
            default = stack(max(own, adapter.clearance))
            rules = np.fromiter((by_net.get(s.net_id, default) for s in pcb.segments),
                                dtype=float, count=len(pcb.segments))
        else:
            rules = np.array([stack(max(own, adapter.clearance))])
        # Outward rounding is identical for every track with one clearance.
        # Keep the vector path for mixed classes.
        cache['segment_rules'][own] = rules[0] if rules.size and (rules == rules[0]).all() else rules
    x0, x1 = sorted((old.x, new.x))
    y0, y1 = sorted((old.y, new.y))
    bounds = cache['bounds']
    rules = cache['segment_rules'][own]
    if np.ndim(rules) == 0:
        radius = max(max(float(rules), adapter.track_via_limit) + max(old.size, new.size)/2,
                     adapter.via_hole_floor + max(old.drill, new.drill)/2)
        box = (math.nextafter(x0-radius, -math.inf), math.nextafter(y0-radius, -math.inf),
               math.nextafter(x1+radius, math.inf), math.nextafter(y1+radius, math.inf))
        indices = _window_indices(bounds, box, cache['windows'], 'tracks')
    else:
        radius = np.maximum(np.maximum(rules, adapter.track_via_limit)
                            + max(old.size, new.size)/2,
                            adapter.via_hole_floor + max(old.drill, new.drill)/2)
        indices = np.flatnonzero((bounds[2] >= np.nextafter(x0-radius, -np.inf)) &
                                 (bounds[0] <= np.nextafter(x1+radius, np.inf)) &
                                 (bounds[3] >= np.nextafter(y0-radius, -np.inf)) &
                                 (bounds[1] <= np.nextafter(y1+radius, np.inf)))
    segments = [pcb.segments[i] for i in indices]
    # Drill spacing applies even to same-net vias. Keep both physical envelopes.
    hole = getattr(adapter.config, 'hole_to_hole_clearance', None) or clearance.HOLE_TO_HOLE_CLEARANCE
    if cache.get("vias") is not pcb.vias:
        cache["vias"], cache["via_rules"] = pcb.vias, {}
    if own not in cache["via_rules"]:
        cache["via_rules"][own] = _bounds_table([
            candidate_bounds(v.x, v.y, v.x, v.y, max(
                adapter.config.stack_clearance(max(own, (adapter.net_clearances or {}).get(
                    v.net_id, adapter.clearance))) + v.size/2, hole + v.drill/2,
                adapter.via_hole_floor + max(v.size, v.drill)/2))
            for v in pcb.vias])
    query = candidate_bounds(old.x, old.y, new.x, new.y,
                             max(old.size, new.size, old.drill, new.drill)/2)
    windows = cache["windows"]
    via_table = cache["via_rules"][own]
    vias = [pcb.vias[i] for i in _window_indices(via_table.T, query, windows, 'vias')]
    fixed = cache.setdefault("pad_rules", {})
    if own not in fixed:
        items = [(n, pad) for n, pads in pcb.pads_by_net.items() for pad in pads]
        fixed[own] = items, _bounds_table([
            _pad_envelope(adapter, n, pad, own, hole) for n, pad in items])
    items, table = fixed[own]
    pads = {}
    for i in _window_indices(table.T, query, windows, 'pads'):
        net, pad = items[i]
        pads.setdefault(net, []).append(pad)
    return BoardSubset(pcb, segments=segments, vias=vias, pads_by_net=pads)


def _window_indices(columns, query, windows, key):
    """Reuse a local, ordered subset only while the whole query fits.

    Expanding the window affects the shortlist only. Test all four original
    inequalities against the real outward-rounded box for every candidate.
    """
    if query is None:
        return range(columns.shape[1])
    x0, y0, x1, y1 = query
    saved = windows.get(key)
    owner = columns.base if columns.base is not None else columns
    if saved is not None and saved[0] is owner:
        _, left, bottom, right, top, rows = saved
        if left <= x0 and bottom <= y0 and right >= x1 and top >= y1:
            return [i for i, a, b, c, d in rows
                    if c >= x0 and a <= x1 and d >= y0 and b <= y1]
    left, bottom, right, top = x0 - 1., y0 - 1., x1 + 1., y1 + 1.
    a, b, c, d = columns
    near = np.flatnonzero((c >= left) & (a <= right) & (d >= bottom) & (b <= top))
    if len(near) > 40:
        return _near_indices(columns.T, query)
    rows = [(i, *coords) for i, coords in zip(near.tolist(), columns[:, near].T.tolist())]
    windows[key] = owner, left, bottom, right, top, rows
    return [i for i, a, b, c, d in rows
            if c >= x0 and a <= x1 and d >= y0 and b <= y1]


def _bounds_table(rows):
    return np.asarray([row or (-np.inf, -np.inf, np.inf, np.inf)
                       for row in rows], dtype=float).reshape((-1, 4))


def _near_indices(table, query):
    if query is None:
        return range(len(table))
    x0, y0, x1, y1 = query
    return np.flatnonzero((table[:, 2] >= x0) & (table[:, 0] <= x1) &
                          (table[:, 3] >= y0) & (table[:, 1] <= y1))


def _pad_envelope(adapter, net, pad, own, hole):
    # Le cercle circonscrit couvre toutes les rotations. Un perçage oblong
    # décalé peut dépasser ce cercle. Conserver alors les deux enveloppes.
    if getattr(pad, "polygons", None):
        return None
    layers = clearance.pad_copper_layers(pad, adapter.pcb.board_info.copper_layers)
    pair = clearance.pads_shared_layer_clearance(
        max(own, (adapter.net_clearances or {}).get(net, adapter.clearance)),
        getattr(adapter.config, "layer_clearances", None), layers)
    pair = max(adapter.via_hole_floor, adapter.config.pad_override_clearance(pair, pad))
    radius = math.hypot(pad.size_x, pad.size_y)/2
    copper = candidate_bounds(pad.global_x, pad.global_y, pad.global_x, pad.global_y,
                              radius + pair)
    if not copper or not getattr(pad, "drill", 0.):
        return copper
    a, b, r = clearance.pad_drill_capsule(pad)
    drill = candidate_bounds(*a, *b, r + max(hole, pair))
    if not drill:
        return None
    return (min(copper[0], drill[0]), min(copper[1], drill[1]),
            max(copper[2], drill[2]), max(copper[3], drill[3]))
