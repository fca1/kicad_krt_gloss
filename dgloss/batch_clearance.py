"""Reject blocked graph edges in batches on a single immutable copper revision."""

import numpy as np

from .krt_api import FP_EPS_MM, _seg_capsule_axis_dist


def blocked_edges(adapter, candidates):
    """Prove foreign-track conflicts only. Survivors still take the full KRT path.

    A chain has one net and layer. Chunk the bounding-box matrix to avoid
    constructing a dense distance matrix for a large routed board.
    """
    if not candidates or getattr(adapter, "_copper_batch", None) is None:
        return set()
    first = next(iter(candidates.values()))[0]
    layer, net = first.layer, first.net_id
    from . import native_geometry
    if native_geometry.core is not None and hasattr(adapter, "copper_data_stats"):
        # Same Rust track index as connector_clears. Only a clear conflict
        # can eliminate a route; retain NumPy at the numerical boundary.
        index = native_geometry.tracks(adapter, layer)
        base = adapter._effective_clearance(net, layer)
        uncertain = {}
        rejected = set()
        for key, chain in candidates.items():
            for s in chain:
                if s.net_id != net or s.layer != layer:
                    continue
                half = s.width / 2
                d = index._exact_foreign_segment_distance(
                    net, (s.start_x, s.start_y, s.end_x, s.end_y), base, half)
                limit = base + half - FP_EPS_MM
                if d < limit - 1e-10:
                    rejected.add(key)
                    break
                if not d > limit + 1e-10:
                    uncertain[key] = chain
        if not uncertain:
            return rejected
        return rejected | _blocked_array(adapter, uncertain, layer, net)
    return _blocked_array(adapter, candidates, layer, net)


def _blocked_array(adapter, candidates, layer, net):
    arrays, bounds = adapter._prepared_copper(layer)
    nid, ax, ay, bx, by, half = arrays
    if not nid.size:
        return set()
    base = adapter._effective_clearance(net, layer)
    net_rules, tracks = adapter.net_clearances or {}, adapter.track_clearances or {}
    reach = max(base, max(net_rules.values(), default=0.), max(tracks.values(), default=0.))
    rows = [(key, s) for key, chain in candidates.items() for s in chain
            if s.net_id == net and s.layer == layer]
    blocked = set()
    chunk = max(1, min(128, 262144 // nid.size))
    left, right, bottom, top = bounds
    for start in range(0, len(rows), chunk):
        part = rows[start:start + chunk]
        x, y, u, v, w = np.array([(s.start_x, s.start_y, s.end_x, s.end_y, s.width / 2)
                                   for _, s in part], dtype=float).T
        radius = w + reach
        # Same bounds and exact predicate as _exact_foreign_segment_distance.
        i, j = np.nonzero((nid != net)
                          & (right >= (np.minimum(x, u) - radius)[:, None])
                          & (left <= (np.maximum(x, u) + radius)[:, None])
                          & (top >= (np.minimum(y, v) - radius)[:, None])
                          & (bottom <= (np.maximum(y, v) + radius)[:, None]))
        if not len(i):
            continue
        dist = _seg_capsule_axis_dist(x[i], y[i], u[i], v[i], ax[j], ay[j], bx[j], by[j])
        excess = np.array([max(0., net_rules.get(int(n), base) - base,
                               tracks.get(int(n), 0.) - base) for n in nid[j]])
        conflicts = dist - half[j] - excess < base + w[i] - FP_EPS_MM
        blocked.update(part[k][0] for k in i[conflicts])
    return blocked
