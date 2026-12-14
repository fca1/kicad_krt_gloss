"""Local electrical certificates using the same KRT graph as final validation."""

from dgloss.krt_api import check_net_connectivity as _check
from dgloss.krt_api import UnionFind
from .zone_models import prepare_zone_models


def terminal_partition(grade):
    """Compare terminal identities, independently of KRT graph node numbering."""
    graph = grade.get("graph") or {}
    groups = {}
    if graph:
        edges = graph.get("edges", ())
        if graph.get("num_points") and len(edges) >= 128:
            # Use KRT's Rust connectivity kernel for dense integer graphs.
            # Preserve terminal identities independently of the chosen root.
            import numpy as np
            from .krt_api import component_labels
            items = [((kind, index), point)
                     for kind, key in (("pad", "pad_index_repr"), ("zone", "zone_index_repr"))
                     for index, point in (graph.get(key) or {}).items()]
            if not items:
                return frozenset()
            labels = component_labels(
                graph["num_points"], np.asarray(edges, dtype=np.int64),
                np.empty(0, dtype=np.int64),
                np.asarray([point for _, point in items], dtype=np.int64))
            for (identity, _), label in zip(items, labels, strict=True):
                groups.setdefault(int(label), set()).add(identity)
            return frozenset(frozenset(group) for group in groups.values())
        union = UnionFind()
        for first, second in graph.get("edges", ()):
            union.union(first, second)
        for kind, key in (("pad", "pad_index_repr"),
                          ("zone", "zone_index_repr")):
            for index, point in (graph.get(key) or {}).items():
                groups.setdefault(union.find(point), set()).add((kind, index))
    else:
        for pad, component in (grade.get("pad_components") or {}).items():
            groups.setdefault(component, set()).add(pad)
    return frozenset(frozenset(group) for group in groups.values())


def check_local_connectivity(net_id, segments, vias, pads, zones, *, pcb_data):
    # Use the loaded KRT zone model, just like final certification. This is an
    # electrical graph check, not a substitute for a native zone refill/DRC.
    zones = [zone for zone in (getattr(pcb_data, "zones", None) or [])
             if zone.net_id == net_id]
    prepare_zone_models(pcb_data, zones)
    return _check(net_id, segments, vias, pads, zones, pcb_data=pcb_data,
                  return_graph=True)


def reference_connectivity(pcb_data, net_id, segments, vias):
    """Reuse only the current reference graph; trial/final checks stay fresh."""
    cache = getattr(pcb_data, '_gloss_reference_grades', None)
    if cache is None:
        cache = pcb_data._gloss_reference_grades = {}
    key = tuple(map(id, segments)), tuple(map(id, vias))
    found = cache.get(net_id)
    if found is not None and found[0] == key:
        return found[1]
    grade = check_local_connectivity(net_id, segments, vias,
        pcb_data.pads_by_net.get(net_id, []), [], pcb_data=pcb_data)
    # Retain source objects so identities cannot be recycled under this key.
    cache[net_id] = key, grade, tuple(segments), tuple(vias)
    return grade


class ZoneGuard:
    """Check a foreign filled zone on candidates after a final topology conflict."""

    def __init__(self, pcb, zone_net, watched_net=None):
        from .certification import _g5_grade
        self.zone = zone_net
        self.watched_net = watched_net
        self.previous = ()
        self.partition = terminal_partition(_g5_grade(pcb, zone_net))

    def allows(self, pcb, net, segments, vias):
        from copy import copy
        from .certification import _g5_grade

        if any(not guard.allows(pcb, net, segments, vias) for guard in self.previous):
            return False
        if self.watched_net is not None and net != self.watched_net:
            return True
        trial = copy(pcb)
        trial.segments = [s for s in pcb.segments if s.net_id != net] + list(segments)
        trial.vias = [v for v in pcb.vias if v.net_id != net] + list(vias)
        trial._plane_fill_models = {}
        trial._foreign_seg_arr_cache = None
        from .zone_models import reset_copper_models
        try:
            return terminal_partition(_g5_grade(trial, self.zone)) == self.partition
        finally:
            reset_copper_models(trial)


class ReplacementGuard:
    """Compute the baseline only if a geometrically valid contender reaches us."""

    def __init__(self, pcb_data, net_id, segments, vias):
        self.pcb_data = pcb_data
        self.net_id = net_id
        self.segments = segments
        self.vias = vias
        self.before = None
        self.before_entries = None
        self.before_sharp = None
        self.last_trial = None
        self.last_result = None

    def __call__(self, removed, added):

        pads = self.pcb_data.pads_by_net.get(self.net_id, [])
        removed_ids = {id(segment) for segment in removed}
        trial = [segment for segment in self.segments
                 if id(segment) not in removed_ids] + added
        if (self.last_trial is not None and len(trial) == len(self.last_trial) and
                all(first is second for first, second in zip(trial, self.last_trial))):
            return self.last_result
        from .board_views import board_views
        from .finish_terminals import entries_allow, visible_entries
        thermals = getattr(board_views(self.pcb_data), "finish_thermals", None)
        if thermals:
            if not thermals.allows(added):
                return False
            # A shortcut can be smooth by itself and still create a right
            # angle at a retained stub. Include the two fixed neighbours.
            from .finish_refine import turns
            if self.before_sharp is None:
                self.before_sharp = turns(self.segments, self.vias, pads)[0]
            if turns(trial, self.vias, pads)[0] > self.before_sharp:
                return False
            if pads and self.before_entries is None:
                self.before_entries = visible_entries(self.segments, pads)
            if not entries_allow(pads, self.segments, trial, before=self.before_entries):
                return False
        if self.before is None:
            self.before = reference_connectivity(
                self.pcb_data, self.net_id, self.segments, self.vias)
        after = check_local_connectivity(
            self.net_id, trial, self.vias, pads, [], pcb_data=self.pcb_data)
        watch = getattr(board_views(self.pcb_data), "zone_guard", None)
        if watch and not watch.allows(self.pcb_data, self.net_id, trial, self.vias):
            return False
        self.last_trial = trial  # retain objects, preventing identity reuse
        self.last_result = not _connectivity_worse(self.before, after)
        return self.last_result


def _connectivity_worse(before, after):
    """Use KRT's connectivity grade without requiring an initially clean net."""
    if (before.get("graph") is not None and after.get("graph") is not None and
            terminal_partition(before) != terminal_partition(after)):
        return True
    return ((before.get("connected") and not after.get("connected")) or
            len(after.get("disconnected_pads") or []) >
            len(before.get("disconnected_pads") or []) or
            (after.get("num_components") or 1) >
            (before.get("num_components") or 1))
