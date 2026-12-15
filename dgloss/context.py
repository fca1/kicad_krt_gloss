"""Thin adapter over KRT's existing obstacle-map machinery."""

from dataclasses import dataclass, replace
from collections import Counter

from dgloss.krt_api import protected_nets, _smooth_skip_net_ids
from dgloss.krt_api import (build_working_obstacle_map,
                            precompute_all_net_obstacles,
                            add_net_obstacles_from_cache,
                            precompute_net_obstacles,
                            remove_net_obstacles_from_cache)
from dgloss.krt_api import build_base_obstacle_map
from dgloss.krt_api import GridCoord
from dgloss.krt_api import build_layer_map

from .krt_clearance import KrtClearanceAdapter
from .search_cache import SearchCache


@dataclass
class GlossContext:
    pcb_data: object
    config: object
    coord: GridCoord
    layer_map: dict
    net_ids: list
    working_obstacles: object
    net_obstacles: dict
    clearance_adapter: object
    excluded_net_ids: set
    exclusion_reasons: dict
    editable_segment_ids: set = None
    only_arc_limits: bool = False
    foreign_working: object = None
    foreign_excluded_net_id: object = None
    search_cache: object = None
    zone_invalidations: int = 0

    def apply_replacement(self, removed, added, old_vias=(), new_vias=()):
        """Commit validated copper and invalidate all revision-dependent views.

        Obstacle-map refresh remains batched once per changed net by the stage.
        """
        removed, added = tuple(removed), tuple(added)
        old_vias, new_vias = tuple(old_vias), tuple(new_vias)
        ids = {id(item) for item in removed}
        if removed or added:
            self.pcb_data.segments = [s for s in self.pcb_data.segments
                                      if id(s) not in ids] + list(added)
        if old_vias or new_vias:
            ids = {id(item) for item in old_vias}
            self.pcb_data.vias = [v for v in self.pcb_data.vias
                                  if id(v) not in ids] + list(new_vias)
        self.replace_editable_segments(removed, added, old_vias, new_vias)

    @property
    def branch_scoped(self):
        return self.editable_segment_ids is not None

    def segments_editable(self, segments):
        return (self.editable_segment_ids is None or
                all(id(segment) in self.editable_segment_ids
                    for segment in segments))

    def replace_editable_segments(self, removed, added, old_vias=(), new_vias=()):
        from .zone_models import invalidate_copper_models

        touched = list(removed) + list(added)
        vias = list(old_vias) + list(new_vias)
        if self.pcb_data is not None:
            self.pcb_data._foreign_seg_arr_cache = None
            invalid = {item.net_id for item in touched + vias}
            # Foreign copper may affect ANY zone-owning net, even when its
            # model has been evicted. Retain only unchanged zone-free nets.
            invalid.update(z.net_id for z in (getattr(self.pcb_data, 'zones', ()) or ()))
            previous = getattr(self.pcb_data, '_gloss_reference_grades', {}) or {}
            self.pcb_data._gloss_reference_grades = {
                net: grade for net, grade in previous.items() if net not in invalid}
        if self.search_cache is not None:
            self.search_cache.changed(touched, vias)
        self.zone_invalidations += len(invalidate_copper_models(self.pcb_data, touched, vias))
        if self.editable_segment_ids is None:
            return
        self.editable_segment_ids.difference_update(
            id(segment) for segment in removed)
        self.editable_segment_ids.update(id(segment) for segment in added)

    def foreign_obstacles(self, net_id):
        """Reusable KRT obstacle map with only ``net_id`` copper removed."""
        if self.working_obstacles is None:
            # Exact-only stages never need a raster. Build from CURRENT copper
            # when the first raster consumer arrives, including prior edits.
            net_clearances = getattr(self.config, "net_clearances", None) or None
            base = build_base_obstacle_map(
                self.pcb_data, self.config, self.net_ids,
                net_clearances=net_clearances, static_base=True)
            self.net_obstacles = precompute_all_net_obstacles(
                self.pcb_data, self.net_ids, self.config, extra_clearance=0.0)
            self.working_obstacles = build_working_obstacle_map(base, self.net_obstacles)
        if self.foreign_working is None:
            self.foreign_working = self.working_obstacles.clone_fresh()
        elif self.foreign_excluded_net_id == net_id:
            return self.foreign_working
        else:
            previous = self.net_obstacles.get(self.foreign_excluded_net_id)
            if previous is not None:
                add_net_obstacles_from_cache(self.foreign_working, previous)
        own_cache = self.net_obstacles.get(net_id)
        if own_cache is not None:
            remove_net_obstacles_from_cache(self.foreign_working, own_cache)
        self.foreign_excluded_net_id = net_id
        return self.foreign_working

    def refresh_net_obstacles(self, net_id):
        """Incrementally replace one changed net in the persistent KRT map."""
        if self.working_obstacles is None:
            return  # The first raster query will build from current copper.
        old_cache = self.net_obstacles.get(net_id)
        if old_cache is not None:
            remove_net_obstacles_from_cache(self.working_obstacles, old_cache)
            if (self.foreign_working is not None and
                    self.foreign_excluded_net_id != net_id):
                remove_net_obstacles_from_cache(
                    self.foreign_working, old_cache)
        new_cache = precompute_net_obstacles(
            self.pcb_data, net_id, self.config, extra_clearance=0.0)
        self.net_obstacles[net_id] = new_cache
        add_net_obstacles_from_cache(self.working_obstacles, new_cache)
        if (self.foreign_working is not None and
                self.foreign_excluded_net_id != net_id):
            add_net_obstacles_from_cache(self.foreign_working, new_cache)


def _linearized_arc_net_ids(pcb_data):
    """Recognize text-parsed KRT arc chords by their shared native UUID."""
    counts = Counter(segment.uuid for segment in pcb_data.segments
                     if getattr(segment, "uuid", ""))
    repeated = {uuid for uuid, count in counts.items() if count > 1}
    repeated.difference_update(getattr(pcb_data, "gloss_native_arc_ids", ()))
    return {segment.net_id for segment in pcb_data.segments
            if getattr(segment, "uuid", "") in repeated and segment.net_id}


def _skip_except_diff_pairs(pcb_data):
    """Keep KRT smoothing protections except the exact diff-pair reason."""
    # KRT's aggregate skip set loses the reasons. Filter each source before
    # taking their union so a pair marker cannot cancel another protection.
    # protection_map also accounts for held groups and locked copper.
    pending = protected_nets._notes
    names = {
        name
        for records in (protected_nets.protection_map(pcb_data),
                        pending.get(protected_nets.PRO_KEY) or {})
        for name, reason in records.items()
        if reason != "diff-pair"
    }
    for specs in (protected_nets.read_impedance_for_pcb_data(pcb_data),
                  pending.get(protected_nets.IMPEDANCE_KEY) or {}):
        names.update(name for name, spec in specs.items()
                     if protected_nets.impedance_reapplies(spec))
    return {nid for nid, net in pcb_data.nets.items() if net.name in names}


def resolve_gloss_scope(pcb_data, net_ids=None, excluded_net_ids=None,
                        protect_diff_pairs=True):
    """G0: resolve the requested scope and every immutable net exactly once."""
    present = {segment.net_id for segment in pcb_data.segments
               if segment.net_id}
    requested = set(net_ids or ())
    scope = present if not requested else present.intersection(requested)
    skip = _smooth_skip_net_ids if protect_diff_pairs else _skip_except_diff_pairs
    protected = set(skip(pcb_data))
    arcs = _linearized_arc_net_ids(pcb_data)
    external = set(excluded_net_ids or ())
    excluded = scope.intersection(protected | arcs | external)
    reasons = {}
    for net_id in excluded:
        labels = []
        if net_id in protected:
            labels.append("KRT protected")
        if net_id in arcs or net_id in external:
            labels.append("arc")
        reasons[net_id] = ", ".join(labels)
    return sorted(scope - excluded), excluded, reasons


def build_gloss_context(pcb_data, config, net_ids=None, *,
                        excluded_net_ids=None, exclusion_reasons=None,
                        editable_segment_ids=None):
    """Prepare exact validators; defer the KRT raster until its first query."""
    import math
    from .board_views import BoardViews
    pcb_data._gloss_views = BoardViews(pcb_data)
    pcb_data._gloss_reference_grades = {}
    if not math.isfinite(config.grid_step) or config.grid_step <= 0:
        raise ValueError("grid_step must be finite and positive")
    layers = list(pcb_data.board_info.copper_layers or config.layers)
    requested_layers = set(config.layers or layers)
    if not requested_layers.issubset(layers):
        raise ValueError("requested layers must be board copper layers")
    if requested_layers != set(layers):
        layer_ids = {id(segment) for segment in pcb_data.segments
                     if segment.layer in requested_layers}
        editable_segment_ids = (layer_ids if editable_segment_ids is None else
                                set(editable_segment_ids).intersection(layer_ids))
    only_arc_limits = False
    reserved = getattr(pcb_data, "gloss_reserved_bends", ())
    if reserved or getattr(pcb_data, "gloss_native_arc_ids", None):
        movable = {id(s) for s in pcb_data.segments if id(s) not in reserved
                   and not getattr(s, "gloss_arc_fixed", False)}
        only_arc_limits = editable_segment_ids is None
        editable_segment_ids = (movable if only_arc_limits else
                                movable.intersection(editable_segment_ids))
    gloss_config = replace(config, layers=layers)
    present_net_ids = {s.net_id for s in pcb_data.segments if s.net_id}
    net_ids = sorted(present_net_ids if net_ids is None
                     else present_net_ids.intersection(net_ids))
    net_clearances = getattr(gloss_config, "net_clearances", None) or None
    gloss_config.set_net_clearances(net_clearances, net_ids)
    return GlossContext(
        pcb_data=pcb_data,
        config=gloss_config,
        coord=GridCoord(gloss_config.grid_step),
        layer_map=build_layer_map(layers),
        net_ids=net_ids,
        working_obstacles=None,
        only_arc_limits=only_arc_limits,
        net_obstacles={},
        clearance_adapter=KrtClearanceAdapter(pcb_data, gloss_config),
        search_cache=SearchCache(pcb_data, gloss_config),
        excluded_net_ids=set(excluded_net_ids or ()),
        exclusion_reasons=dict(exclusion_reasons or {}),
        editable_segment_ids=(None if editable_segment_ids is None else
                              set(editable_segment_ids)),
    )
