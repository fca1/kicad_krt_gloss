"""Revalidate a partial transaction after the native DRC identifies conflicts."""

from copy import copy
from .certification import (
    _g5_grade,
    _certify_g5_copper,
    CopperClearanceChange,
    TopologyChange,
)
from .changes import GlossChanges
from .context import build_gloss_context
from .krt_api import calculate_route_length


class NativeTrials:
    """Every DRC trial starts from the same immutable proposal."""

    def __init__(self, pcb, config, results, outcome):
        self.pcb, self.config = pcb, config
        self.results, self.outcome = results, outcome
        reference = getattr(outcome, "_input_grades", None)
        if reference is not None:
            del outcome._input_grades
        self.proposal = copy(outcome)
        self.initial_stats = dict(outcome.stats)
        self.initial_results = list(results)
        # Only the input board is immutable across all trials of this DRC.
        # A proposed subset always gets a new graph and a new native check.
        self._reference_grades = {}
        self._previous_trial = []
        self.check_drills = False
        self.drill_reference = None
        self.drill_skips = 0
        self.withdrawal_path = []
        if reference is not None:
            segments, vias, zones, rules, grades = reference
            # The GUI worker copies the two lists, not their immutable items.
            if (_same_items(pcb.segments, segments) and _same_items(pcb.vias, vias)
                    and pcb.zones is zones and config is rules):
                self._reference_grades.update(grades)
        changes = outcome.visual_changes
        self.nets = {row.get("new", row.get("old")).net_id
                     for rows in changes.values() for row in rows}

    def improved_pad_nets(self, excluded):
        """Rank withdrawn nets by the visible pad improvement in their proposal."""
        from .finish_terminals import visible_entries

        segments = self.proposal.visual_changes["segments"]
        removed = {id(r["old"]) for r in segments if "old" in r}
        priority = []
        for net in excluded:
            before = [s for s in self.pcb.segments if s.net_id == net]
            after = [s for s in before if id(s) not in removed]
            after.extend(r["new"] for r in segments if "new" in r and r["new"].net_id == net)
            pads = self.pcb.pads_by_net.get(net, ())
            original = visible_entries(before, pads)
            candidate = visible_entries(after, pads)
            gain = sum(error - candidate.get(key, error) for key, error in original.items())
            if gain > 1e-9:
                priority.append((-gain, net))
        return [net for _, net in sorted(priority)]

    def nearby_subsets(self, findings):
        """Look for foreign edits nearest to the witnesses, including old copper."""
        import json
        from .krt_api import point_to_segment_distance
        from math import hypot
        delta = self.proposal.visual_changes
        by_net = {}
        for rows in delta.values():
            for row in rows:
                for key in ("old", "new"):
                    if key in row:
                        obj = row[key]
                        by_net.setdefault(obj.net_id, []).append(obj)

        def gap(obj, x, y):
            if hasattr(obj, "start_x"):
                return point_to_segment_distance(x, y, obj.start_x, obj.start_y,
                                                 obj.end_x, obj.end_y) - obj.width / 2
            return hypot(x - obj.x, y - obj.y) - obj.size / 2

        points = {(item['pos']['x'], item['pos']['y'])
                  for _, key in findings for item in json.loads(key)["items"] if "pos" in item}
        # Group equal copper distances at native resolution. Never split a
        # tie by net ID or by the order of findings in KiCad's report.
        from .finish_geometry import NM
        ranks = {}
        for x, y in points:
            rings = {}
            for net, objects in by_net.items():
                distance = min(gap(obj, x, y) for obj in objects)
                rings.setdefault(round(distance * NM), set()).add(net)
            for rank, distance in enumerate(sorted(rings)):
                ranks.setdefault(rank, set()).update(rings[distance])
        excluded = set()
        for ring in ranks.values():
            if ring <= excluded:
                continue
            excluded.update(ring)
            if excluded == self.nets:
                break
            yield excluded.copy()

    def compact_subsets(self, implicated):
        """Rank fixed-via, zone-free edits for a last partial recovery."""
        from .finish_refine import turns

        changes = self.proposal.visual_changes
        excluded = set(implicated)
        excluded.update(r["old"].net_id for r in changes["vias"])
        excluded.update(z.net_id for z in self.pcb.zones)
        removed = {id(r["old"]) for r in changes["segments"] if "old" in r}
        ranked = []
        for net in self.nets - excluded:
            old = [s for s in self.pcb.segments if s.net_id == net]
            new = [s for s in old if id(s) not in removed]
            new.extend(r["new"] for r in changes["segments"]
                       if "new" in r and r["new"].net_id == net)
            vias = [v for v in self.pcb.vias if v.net_id == net]
            pads = self.pcb.pads_by_net.get(net, ())
            gain = calculate_route_length(old) - calculate_route_length(new)
            bends = turns(old, vias, pads)[1] - turns(new, vias, pads)[1]
            if gain >= -1e-9 and bends > 0:
                ranked.append((-bends, -gain, net))
        keep = [n for _, _, n in sorted(ranked)]
        while keep:
            rejected = self.nets.difference(keep)
            if rejected and rejected != implicated:
                yield rejected
            keep = keep[:len(keep) // 2]

    def independent_layers(self, nets):
        """A moved via couples layers. Only split fixed-via track proposals."""
        changes = self.proposal.visual_changes
        fixed = set(nets) - {row["old"].net_id for row in changes["vias"]}
        layers = {}
        for row in changes["segments"]:
            item = row.get("new", row.get("old"))
            if item.net_id in fixed:
                layers.setdefault(item.net_id, set()).add(item.layer)
        return {n: frozenset(group) for n, group in layers.items() if len(group) > 1}

    def independent_edits(self, nets):
        from .recovery import by_net, independent_edits
        groups = {}
        for net, delta in by_net(GlossChanges(**self.proposal.visual_changes)).items():
            if net not in nets:
                continue
            parts = independent_edits(delta)
            if len(parts) > 1:
                groups[net] = [frozenset(id(row) for row in p.segments + p.vias)
                               for p in parts]
        return groups

    def reject(self, nets, *, layers=None, blocks=None, exact=False):
        self.withdrawal_path = []
        outcome = self.outcome
        for field in ("input_strip_segments", "input_strip_vias", "visual_changes", "changes"):
            setattr(outcome, field, getattr(self.proposal, field))
        outcome.stats = dict(self.initial_stats)
        self.results[:] = self.initial_results
        valid = retain_certified_nets(self.pcb, self.config, self.results, outcome, nets,
                                     reference_grades=self._reference_grades,
                                     previous_trial=self._previous_trial,
                                     withdrawal_path=self.withdrawal_path, layers=layers, blocks=blocks,
                                     exact=exact)
        if valid and self.check_drills and self._previous_trial:
            from .via_holes import grade, differences
            if self.drill_reference is None:
                self.drill_reference = grade(self.pcb, self.config)
            before, unknown = self.drill_reference
            rows, unread = grade(self._previous_trial[0], self.config)
            if not unknown and not unread and any(
                    'rule' not in row for row in differences(before, rows)):
                self.drill_skips += 1
                return False
        return valid


def _same_items(left, right):
    return left is right or (len(left) == len(right) and all(
        a is b for a, b in zip(left, right)))


def retain_certified_nets(original, config, results, outcome, rejected, *,
                          reference_grades=None, previous_trial=None, withdrawal_path=None,
                          layers=None, blocks=None, exact=False, recheck=False):
    delta = outcome.visual_changes

    layers = layers or {}
    blocks = blocks or {}
    if any("new" not in r and r["old"].net_id in (layers.keys() | blocks.keys())
           for r in delta["vias"]):
        return False

    def keep(row):
        item = row.get("new", row.get("old"))
        return item.net_id not in rejected and (
            item.net_id not in layers or item.layer in layers[item.net_id]
        ) and (
            item.net_id not in blocks or id(row) in blocks[item.net_id]
        )

    rejected = set(rejected)
    if reference_grades is None:
        reference_grades = {}
    before = None
    while True:
        # Record whole sets, never infer a dependency from one net alone.
        # Each step rebuilds from the immutable proposal, so a cascade
        # reaching an identical set has exactly the same remaining edits.
        if withdrawal_path is not None:
            withdrawal_path.append(frozenset(rejected))
        changes = GlossChanges(
            [r for r in delta["segments"] if keep(r)],
            [r for r in delta["vias"] if keep(r)],
        )
        if not recheck and len(changes.segments) == len(delta["segments"]) and len(changes.vias) == len(
            delta["vias"]
        ):
            return False
        removed = [r["old"] for r in changes.segments if "old" in r]
        added = [r["new"] for r in changes.segments if "new" in r]
        old_vias = [r["old"] for r in changes.vias]
        new_vias = [r["new"] for r in changes.vias if "new" in r]
        pcb = copy(original)
        pcb._plane_fill_models = {}
        pcb._foreign_seg_arr_cache = None
        changed = {s.net_id for s in removed + old_vias}
        context = build_gloss_context(pcb, config, changed)
        affected = changed | {z.net_id for z in pcb.zones if z.net_id}
        if before is None:
            for net in affected:
                if net not in reference_grades:
                    reference_grades[net] = _g5_grade(pcb, net)
            before = {net: reference_grades[net] for net in affected}
        context.apply_replacement(removed, added, old_vias, new_vias)
        if previous_trial is not None:
            from .zone_models import seed_zone_updates
            if previous_trial:
                seed_zone_updates(previous_trial[0], pcb)
            previous_trial[:] = [pcb]
        try:
            with context.clearance_adapter.stable_copper():
                invalid = {
                    s.net_id
                    for s in added
                    if not context.clearance_adapter.segment_clears(s)
                }
                invalid.update(
                    v.net_id
                    for v in new_vias
                    if not context.clearance_adapter.via_clears(v, ignored_via=v)
                )
                if invalid:
                    # A readmission cannot drop any other accepted net.
                    if exact:
                        return False
                    rejected.update(invalid)
                    continue
                if blocks or recheck:
                    # A split can invalidate a previously certified movement.
                    # Only complete nets keep their original length allowance.
                    from .certification import _validate_final, CandidateRejected
                    limit = calculate_route_length(original.segments) + sum(
                        gain[1] for n, gain in outcome.stats.get("finish_by_net", {}).items()
                        if n in changed and n not in blocks)
                    try:
                        _validate_final(context, before, limit, changes, grade=_g5_grade)
                    except CandidateRejected:
                        return False
                _certify_g5_copper(context, before, changes, grade=_g5_grade)
            break
        except (CopperClearanceChange, TopologyChange) as exc:
            if exact:
                return False
            if exc.net_id not in changed:
                raise
            rejected.add(exc.net_id)
    outcome.input_strip_segments = removed
    outcome.input_strip_vias = old_vias
    outcome.visual_changes = outcome.changes = changes.as_dict()
    results[:] = (
        [
            dict(
                new_segments=added,
                new_vias=new_vias,
                cleanup="track_gloss_v2",
                track_gloss_changes=changes.as_dict(),
            )
        ]
        if changes
        else []
    )
    saved = calculate_route_length(removed) - calculate_route_length(added)
    retained_metrics = {
        n: v for n, v in outcome.stats.get("finish_by_net", {}).items() if n in changed
    }
    # Whole-net entry counts and extensions do not describe a layer subset.
    for net in layers.keys() & changed:
        growth = (calculate_route_length([s for s in added if s.net_id == net])
                  - calculate_route_length([s for s in removed if s.net_id == net]))
        retained_metrics[net] = (0, max(0., growth))
    for n in blocks:
        retained_metrics.pop(n, None)
    if blocks:
        outcome.stats["partial_nets"] = sorted(set(outcome.stats.get("partial_nets", ())) | set(blocks))
    if "centered_nets" in outcome.stats:
        centered = outcome.stats.get("centered_layers", {})
        retained = {n: sorted(set(group).intersection(layers.get(n, group)))
                    for n, group in centered.items() if n in changed}
        outcome.stats["centered_layers"] = {n: v for n, v in retained.items() if v}
        outcome.stats["centered_nets"] = sorted(
            n for n in outcome.stats["centered_nets"] if n in changed and n not in blocks
            and (n not in layers or retained.get(n)))
    outcome.stats.update(
        finish_by_net=retained_metrics,
        pad_entries_aligned=sum(v[0] for v in retained_metrics.values()),
        permitted_extension_mm=sum(v[1] for v in retained_metrics.values()),
        nets_changed=len(changed),
        segments_removed=len(removed),
        segments_added=len(added),
        saved_mm=saved,
        post_krt_saved_mm=saved,
        after_mm=outcome.stats["before_mm"] - saved,
        segment_changes=len(changes.segments),
        via_changes=len(old_vias),
        vias_removed=len(old_vias) - len(new_vias),
        vias_moved=len(new_vias),
        g5_segments_certified=len(added),
        g5_vias_certified=len(new_vias),
        native_drc_rejected_nets=sorted(
            rejected.union(outcome.stats.get("native_drc_rejected_nets", []))
        ),
    )
    return True
