"""Spatial filtering for the foreign-copper scans of KRT's zone solver."""

import math

import numpy as np

from .krt_api import plane_fill_model as krt
from .zone_models import prepare_zone_models


def _window(pcb, zone, clearance):
    """Include the full raster, erosion, pinch probes and integer rounding."""
    if not zone.polygon:
        return None
    # A higher regular pour can depend on remote copper anywhere on that
    # pour. KRT treats higher teardrops as fixed outlines only.
    if any(not getattr(z, "teardrop", False) for z in krt._higher_pours(pcb, zone)):
        return None
    thickness = (zone.min_thickness if zone.min_thickness is not None
                 else krt.defaults.PLANE_MIN_THICKNESS)
    grid = krt._zone_grid(zone, thickness)
    if grid is None:
        return None
    x, y, cell, nx, ny = grid
    gap = zone.clearance if zone.clearance is not None else krt.defaults.PLANE_ZONE_CLEARANCE
    margin = max(gap, clearance) + thickness / 2 + krt._PINCH_REACH + 2 * cell
    return x - margin, y - margin, x + nx * cell + margin, y + ny * cell + margin


def _boxes(pcb):
    # All layers are admitted here. KRT filters tracks by layer and keeps
    # every via. Cover drill and annulus even if different rules apply.
    rows = [(s.start_x, s.start_y, s.end_x, s.end_y, s.width / 2) for s in pcb.segments]
    rows.extend((v.x, v.y, v.x, v.y, max(v.size, v.drill or 0.) / 2) for v in pcb.vias)
    a, b, c, d, radius = np.asarray(rows, dtype=float).T
    return (np.minimum(a, c) - radius, np.minimum(b, d) - radius,
            np.maximum(a, c) + radius, np.maximum(b, d) + radius)


def local_views(pcb, zones):
    """One immutable grade only. CopperView has an isolated KRT model cache."""
    if not zones or len(pcb.segments) + len(pcb.vias) < 128:
        return {}
    views = {}
    try:
        cache = getattr(pcb, krt._CACHE_ATTR, None) or {}
        rules = getattr(pcb, krt._NC_ATTR, None) or {}
        clearance = max([0., krt.kicad_fill_hole_clearance(pcb), *rules.values()])
        boxes = None
        for z in zones:
            if (z.net_id, z.layer, id(z)) in cache:
                continue
            bounds = _window(pcb, z, clearance)
            if bounds is None or not all(map(math.isfinite, bounds)):
                continue
            if boxes is None:
                boxes = _boxes(pcb)
            a, b, c, d = boxes
            x0, y0, x1, y1 = bounds
            far = (c < x0) | (a > x1) | (d < y0) | (b > y1)
            if np.count_nonzero(far) <= len(far) // 2:
                continue
            n = len(pcb.segments)
            segs = [pcb.segments[i] for i in np.flatnonzero(~far[:n])]
            vias = [pcb.vias[i] for i in np.flatnonzero(~far[n:])]
            views[id(z)] = krt.CopperView(pcb, segs, vias)
    except (AttributeError, TypeError, IndexError, ValueError, OverflowError):
        return {}
    return views


def grade_options(pcb, zones):
    """Pass the complete net to KRT. Only the zone raster sees a local view."""
    views = local_views(pcb, zones)
    prepare_zone_models(pcb, [z for z in zones if id(z) not in views])
    if not views:
        return {}

    def model(zone):
        view = views.get(id(zone))
        if view is not None:
            try:
                from .zone_models import zone_for_view
                local = (zone_for_view(view, zone)
                         if getattr(view, "_gloss_fill_history", None) is not None
                         else krt.get_zone_model(view, zone))
                if local is not None:
                    return local
            except Exception:
                # A failed optimization must never substitute blob connectivity.
                pass
        return krt.get_zone_model(pcb, zone)

    return dict(fill_model_for=model)
