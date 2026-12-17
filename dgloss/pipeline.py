"""Public KRT integration points for the final gloss."""

from copy import copy
from .execution import GlossCancelled, perf_counter
from .finish_search import fit_tracks
from .finish_engine import certify_finished_nets, bisect_zone_edit
from .finish_thermals import ThermalContacts
from .board_views import board_views
from .topology import terminal_partition as _terminal_partition
from dgloss.krt_api import calculate_route_length
from dgloss.krt_api import merge_collinear_segments
from .algorithm import shorten_routes
from .branches import elementary_branch_segment_ids
from .changes import GlossChanges, release_result_custody
from .config import GlossConfig
from .context import build_gloss_context, resolve_gloss_scope
from .pad_terminals import optimize_pad_terminals
from .passes import run_multinet_passes
from .sliding_nodes import slide_t_nodes
from .stats import GlossStats
from .via_mobile import move_mobile_vias, refine_mobile_vias
from .transaction import (GlossOutcome, _result_snapshot, _restore)
from .outcome_geometry import (_route_signature, _final_visual_changes)
from .certification import _g5_grade
from . import certification
from .optimization import PassOperations, run_optimization_pass


def _grade(pcb_data, net_id):
    # Local and pass-level validation must use the same electrical model.
    from .board_views import board_views
    from .topology import reference_connectivity
    views = board_views(pcb_data)
    return reference_connectivity(pcb_data, net_id, views.segments(net_id),
                                  views.vias(net_id))


def _zone_candidate(initial, proposal, failure, deadline):
    """Narrow a pass failure to a net for extra checks, never for acceptance."""
    from .topology import _connectivity_worse

    changed = set()
    for old, new in ((initial.segments, proposal.segments),
                     (initial.vias, proposal.vias)):
        objects = {id(item): item.net_id for item in old}
        current = {id(item): item.net_id for item in new}
        changed.update(objects[key] for key in objects.keys() - current.keys())
        changed.update(current[key] for key in current.keys() - objects.keys())

    def accepts(trial):
        trial._gloss_reference_grades = {}
        return not _connectivity_worse(failure.before, _grade(trial, failure.net_id))

    return bisect_zone_edit(initial, proposal, changed, deadline, accepts)


def _merge_collinear_in_scope(results, context, net_ids):
    """KRT proposes; exact support and electrical checks authorize publication."""
    from .krt_merge import merge_in_scope
    return merge_in_scope(results, context, net_ids, merge_collinear_segments, remember=True)


def run_final_gloss(results, pcb_data, config, gloss_config=None, *,
                    net_ids=None, excluded_net_ids=None, seed_segments=None,
                    wall_deadline=None):
    """Shared transactional entry point for plugin and command-line callers."""
    from .execution import wall_limit
    try:
        with wall_limit(wall_deadline):
            outcome = run_post_smooth_gloss(
                results, pcb_data, config, gloss_config, net_ids=net_ids,
                excluded_net_ids=excluded_net_ids, seed_segments=seed_segments)
            if wall_deadline is None or outcome.stats.get("g5_valid"):
                return outcome
            perf_counter()  # distinguish a timeout caught during rollback
            return outcome
    except TimeoutError:
        if wall_deadline is None:
            raise
        # The native controller discards this trial and can still center the input.
        length = calculate_route_length(pcb_data.segments)
        return GlossOutcome(stats=dict(before_mm=length, after_mm=length,
                                       budget_expired=True, native_timeout=True, g5_valid=False))


def run_post_smooth_gloss(results, pcb_data, config, gloss_config=None, *,
                          net_ids=None, krt_strips=None, krt_stats=None,
                          krt_ms=0.0, excluded_net_ids=None, _emit_log=True,
                          _resolved_scope=None,
                          krt_smooth_complete=False, seed_segments=None,
                          _editable_segment_ids=None, _branch_count=0,
                          _input_before_length=None, _input_signatures=None,
                          _visual_baseline_segments=None,
                          _visual_baseline_vias=None, _total_started=None,
                          _zone_watch=None, _search_deadline=None, _watched_net=None,
                          _prior_guards=()):
    """Transactional optimization engine (legacy entry-point name).

    krt_smooth_complete is accepted for compatibility, but never disables a
    candidate family: every caller gets the same search and safety policy.
    """
    final_visual = None
    finish_by_net = {}
    centered = set()
    baseline_segments = list(pcb_data.segments)
    baseline_vias = list(pcb_data.vias)
    visual_baseline_segments = (
        baseline_segments if _visual_baseline_segments is None else
        list(_visual_baseline_segments))
    visual_baseline_vias = (
        baseline_vias if _visual_baseline_vias is None else
        list(_visual_baseline_vias))
    baseline_count = len(results)
    baseline_results = _result_snapshot(results)
    krt_strips = list(krt_strips or [])
    krt_stats = krt_stats or {}
    selected = GlossConfig.from_value(
        gloss_config if gloss_config is not None
        else getattr(config, "gloss_config", None))
    gloss_stats = GlossStats(budget_seconds=selected.budget_seconds,
                             emit=_emit_log)
    started = perf_counter()
    deadline = (started + selected.budget_seconds if _search_deadline is None
                else _search_deadline)

    try:
        if seed_segments:
            seeded_net_ids = {segment.net_id for segment in seed_segments
                              if segment.net_id}
            net_ids = (seeded_net_ids if not net_ids else
                       set(net_ids).intersection(seeded_net_ids))
            if not net_ids:
                raise RuntimeError(
                    "selected seeds do not belong to the requested nets")
        if _resolved_scope is None:
            scope_net_ids, excluded, exclusion_reasons = resolve_gloss_scope(
                pcb_data, net_ids, excluded_net_ids, selected.protect_diff_pairs)
        else:
            scope_net_ids, excluded, exclusion_reasons = _resolved_scope
        if seed_segments and _editable_segment_ids is None:
            _editable_segment_ids, _branch_count = \
                elementary_branch_segment_ids(pcb_data, seed_segments)
            if not _editable_segment_ids:
                raise RuntimeError(
                    "no elementary branch matched the selected seed")
        context = build_gloss_context(
            pcb_data, config, net_ids=scope_net_ids,
            excluded_net_ids=excluded, exclusion_reasons=exclusion_reasons,
            editable_segment_ids=_editable_segment_ids)
        context.thermal_contacts = ThermalContacts(pcb_data, context.clearance_adapter)
        board_views(pcb_data).finish_thermals = context.thermal_contacts
        context.certify_whole_board = len(scope_net_ids) > 1 and (
            not context.branch_scoped or context.only_arc_limits)
        if _zone_watch is not None:
            from .topology import ZoneGuard
            context.zone_guard = ZoneGuard(pcb_data, _zone_watch, _watched_net)
            context.zone_guard.previous = tuple(ZoneGuard(pcb_data, zone, net)
                                                for zone, net in _prior_guards)
            board_views(pcb_data).zone_guard = context.zone_guard
        context.finish_pad_gain = 0
        context.finish_extra_mm = 0.0
        if _emit_log and _editable_segment_ids is not None:
            print(f"Track Gloss G0: {_branch_count} elementary branch(es), "
                  f"{len(_editable_segment_ids)} editable segment(s)")
        if _emit_log and excluded:
            print(f"Track Gloss G0: {len(excluded)} protected net(s) excluded")
        board_before_length = calculate_route_length(pcb_data.segments)
        before_length = calculate_route_length([
            segment for segment in pcb_data.segments
            if segment.net_id in scope_net_ids])
        # Whole-board G5 grades the actual delta and all zone owners below.
        # Only a branch or single-net run consumes the local pre-pass grades.
        before_grades = {} if context.certify_whole_board else {
            net_id: _grade(pcb_data, net_id) for net_id in scope_net_ids}
        original = copy(pcb_data)
        original._plane_fill_models = {}
        original._foreign_seg_arr_cache = None
        # Le certificat négatif n'est valable que pour les répétitions de
        # cette action, avec les mêmes prédicats et la même portée.
        context.cache_via_failures = (selected.repeat_until_stable and
                                      context.certify_whole_board)
        initial = _run_optimization_pass(
            results, context, selected, scope_net_ids, deadline,
            emit_log=_emit_log,
            skip_smoothed_canonical=False)
        changes = initial["changes"]
        gloss_stats = initial["stage_stats"]
        g3, via, pad = dict(initial["g3"]), dict(initial["via"]), dict(initial["pad"])
        node, refine = dict(initial["node"]), dict(initial["refine"])
        equal = dict(initial["equal"])
        merged_count, merged_nets = (initial["merged_count"],
                                     initial["merged_nets"])
        merge, merge_ms = dict(initial["merge"]), initial["merge_ms"]

        gloss_stats.budget_expired |= perf_counter() >= deadline
        run = selected.repeat_until_stable
        g4 = run_multinet_passes(
            context, selected, list(context.net_ids), results,
            deadline, _run_optimization_pass,
            initial_gain=max(0.0, initial["before_length"] -
                             initial["after_length"])) if run else {
                "segment_strips": [], "via_strips": [],
                "changes": GlossChanges(), "passes": [],
                "passes_completed": 0, "transformations": 0,
                "segment_reduction": 0,
                "net_ids_changed": set(), "saved_mm": 0.0,
                "algorithm_ms": 0.0,
                "stop_reason": "disabled",
            }

        # Public operation counters cover every pass, not only the first one.
        for name, counters in (("g3", g3), ("via", via), ("pad", pad),
                               ("node", node), ("refine", refine),
                               ("equal", equal), ("merge", merge)):
            for key, value in g4.get("operation_totals", {}).get(name, {}).items():
                counters[key] = counters.get(key, 0) + value
        equal["segments_removed"] += g3.get("early_equal_removed", 0)
        equal["segments_added"] += g3.get("early_equal_added", 0)
        merge_totals = g4.get("operation_totals", {}).get("merge_summary", {})
        merged_count += merge_totals.get("merged_count", 0)
        merged_nets += merge_totals.get("merged_nets", 0)
        merge_ms += merge_totals.get("merge_ms", 0)
        changes.segments.extend(g4["changes"].segments)
        changes.vias.extend(g4["changes"].vias)
        gloss_stats.record(
            "G4", enabled=selected.repeat_until_stable,
            skipped_budget=False,
            changes=g4["transformations"], saved_mm=g4["saved_mm"],
            elapsed_ms=g4["algorithm_ms"], label="multi-net transformations")

        # A late via move or an equal-length rewrite can expose a shorter
        # connector on a net already visited by G4. Reopen just those nets.
        if g4["net_ids_changed"] and perf_counter() < deadline:
            _, _, reopened, summary = shorten_routes(
                context, results, deadline=deadline,
                net_ids=sorted(g4["net_ids_changed"]), stage="G4 local",
                stay_in_corridor=selected.stay_in_corridor)
            changes.segments.extend(reopened.segments)
            equal["segments_removed"] += summary["early_equal_removed"]
            equal["segments_added"] += summary["early_equal_added"]
            gloss_stats.record("G4 local", changes=summary["nets_changed"],
                               saved_mm=summary["saved_mm"], elapsed_ms=summary["algorithm_ms"],
                               label="nets improved")

        pad_nets = set()
        if selected.optimize_pad_approaches:
            from .splice_search import search_tracks
            for index, net in enumerate(scope_net_ids):
                if perf_counter() >= deadline:
                    break
                prior = pcb_data.segments
                gain, extension = context.finish_pad_gain, context.finish_extra_mm
                fit_tracks(context, net, selected, deadline, entries_only=True)
                now = perf_counter()
                if now < deadline:
                    share = now + (deadline - now) / (len(scope_net_ids) - index)
                    search_tracks(context, net, selected, share, polish=True)
                if pcb_data.segments is not prior:
                    pad_nets.add(net)
                    context.refresh_net_obstacles(net)
                    finish_by_net[net] = (context.finish_pad_gain - gain,
                                          context.finish_extra_mm - extension)
        from .packing import refine as refine_profiles
        joint_nets, joint_stats = refine_profiles(context, selected, changes, deadline)
        # Replacing a profile can leave redundant boundaries at its seams.
        # Reuse G3.5 in the changed scope. New merged pieces still go through
        # the full G5 check because the input profiles are themselves new.
        if joint_nets and perf_counter() < deadline:
            scope = sorted(joint_nets)
            _, _, cleanup, counts = shorten_routes(
                context, results, deadline=deadline, net_ids=scope,
                objective="fewer_segments", stage="G3.5")
            changes.segments.extend(cleanup.segments)
            for key in ("segments_removed", "segments_added"):
                equal[key] += counts[key]
            if perf_counter() < deadline:
                first = perf_counter()
                count, nets, _, _, details = _merge_collinear_in_scope(
                    results, context, scope)
                merge_ms += (perf_counter() - first) * 1000
                merged_count += count
                merged_nets += nets
                for key in ("joints", "segs_removed", "segs_added", "rejected_nets"):
                    merge[key] = merge.get(key, 0) + details.get(key, 0)
                joint_stats["merged"] = count
        centered = set()
        if selected.center_tracks:
            from .centering import finish_spacing
            centered_layers = {}
            centered = finish_spacing(context, selected, deadline, finish_by_net,
                                      layers=centered_layers)
        # Keep the optimized route as the baseline for layer transfers.
        # No later reduction pass may spend the length saved on another net.
        from .via_reduction import reduce_vias
        # apply_replacement replaces lists, so this shallow snapshot keeps
        # the optimized pre-transfer copper without copying the whole board.
        prior = copy(pcb_data)
        transfer_start = perf_counter()
        reductions = reduce_vias(context, results, selected, scope_net_ids, deadline)
        transfer_ms = (perf_counter() - transfer_start) * 1000
        prior_delta = None
        if reductions.vias and not baseline_count and not krt_strips:
            prior_delta = _final_visual_changes(
                visual_baseline_segments, visual_baseline_vias, prior, changes)
        changes.vias.extend(reductions.vias)
        changes.segments.extend(reductions.segments)
        final_visual = _final_visual_changes(
            visual_baseline_segments, visual_baseline_vias, pcb_data, changes)
        search_finished = perf_counter()
        gloss_stats.budget_expired |= search_finished >= deadline
        affected = {r.get("new", r.get("old")).net_id
                    for r in final_visual.segments + final_visual.vias}
        if affected:
            affected.update(z.net_id for z in pcb_data.zones if z.net_id)
        g5_before_grades = {n: _g5_grade(original, n) for n in affected}
        # Collinear merges have already proved exact support and may retain
        # pre-existing short copper. Preserve this evidence in the final check.
        preserved = {id(r["new"]) for r in changes.segments if r.get("geometry_preserving")}
        for row in final_visual.segments:
            if "new" in row and id(row["new"]) in preserved:
                row["geometry_preserving"] = True
        g5_started = search_finished
        rejected = set()
        if context.certify_whole_board and final_visual:
            changed = {r.get("new", r.get("old")).net_id
                       for r in final_visual.segments + final_visual.vias}
            context, final_visual, g5, rejected = certify_finished_nets(
                context, scope_net_ids, original, g5_before_grades,
                final_visual, changed, finish_by_net)
            finish_by_net = {n: v for n, v in finish_by_net.items() if n not in rejected}
        else:
            _validate_final(context, before_grades, board_before_length + context.finish_extra_mm,
                            final_visual)
            g5 = _certify_g5_copper(context, g5_before_grades, final_visual)
        after_length = calculate_route_length([
            segment for segment in pcb_data.segments if segment.net_id in scope_net_ids])
        g5_ms = (perf_counter() - g5_started) * 1000.0
        gloss_stats.record(
            "G5", changes=(g5["segments_certified"] +
                           g5["vias_certified"]),
            saved_mm=0.0, elapsed_ms=g5_ms,
            label="final objects certified")
        changed_net_ids = set(initial["changed_net_ids"])
        changed_net_ids.update(r["old"].net_id for r in reductions.vias)
        changed_net_ids.update(g4["net_ids_changed"])
        changed_net_ids.update(pad_nets)
        changed_net_ids.update(joint_nets)
        changed_net_ids.update(centered)
        changed_net_ids.difference_update(rejected)
        if _input_signatures is not None:
            changed_net_ids = {
                net_id for net_id in scope_net_ids
                if _input_signatures.get(net_id) !=
                _route_signature(pcb_data, net_id)}
        elapsed_ms = (perf_counter() - (
            started if _total_started is None else _total_started)) * 1000.0
        input_before_length = (before_length if _input_before_length is None
                               else float(_input_before_length))
        krt_saved = input_before_length - before_length
        post_krt_saved = before_length - after_length
        total_saved = round(input_before_length - after_length, 4)
        stats = dict(g3)
        stats['joint'] = joint_stats
        if selected.center_tracks:
            stats['centered_nets'] = sorted(centered - rejected)
            stats['centered_layers'] = {
                n: sorted(centered_layers[n]) for n in centered - rejected
            }
            if _emit_log:
                print(f"Track centering: {len(stats['centered_nets'])} net(s) adjusted")
        stats.update({
            "g5_rejected_nets": sorted(rejected),
            "partial_nets": sorted(getattr(context, "partial_nets", ())),
            "search_ms": (search_finished - (deadline - selected.budget_seconds)) * 1000,
            "final_validation_ms": g5_ms,
            "engine": "0.1.6+SMD", "finish_by_net": finish_by_net,
            "pad_entries_aligned": context.finish_pad_gain,
            "permitted_extension_mm": context.finish_extra_mm,
            "config": selected.as_dict(), "gloss": gloss_stats.as_dict(),
            "nets_processed": len(context.net_ids),
            "nets_excluded": len(context.excluded_net_ids),
            "excluded_net_ids": sorted(context.excluded_net_ids),
            "exclusion_reasons": dict(context.exclusion_reasons),
            "nets_changed": len(changed_net_ids), "saved_mm": total_saved,
            "elementary_branches": int(_branch_count),
            "branch_scoped": _editable_segment_ids is not None,
            "editable_layers": list(config.layers),
            "segment_changes": len(changes.segments),
            "via_changes": len(changes.vias),
            "before_mm": round(input_before_length, 4),
            "krt_after_mm": round(before_length, 4),
            "after_mm": round(after_length, 4),
            "total_ms": round(elapsed_ms, 3),
            "krt_baseline_ms": round(krt_ms, 3),
            "krt_baseline_saved_mm": round(krt_saved, 4),
            "post_krt_saved_mm": round(post_krt_saved, 4),
            "vias_moved": via["vias_moved"],
            "via_reduction_ms": round(transfer_ms, 3),
            "via_algorithm_ms": via["algorithm_ms"],
            "pads_changed": pad["pads_changed"],
            "pad_algorithm_ms": pad["algorithm_ms"],
            "pad_saved_mm": pad["saved_mm"],
            "t_branches_slid": node["t_branches_slid"],
            "noncollinear_t_slid": node["noncollinear_t_slid"],
            "right_angles_cleaned": node["right_angles_cleaned"],
            "node_algorithm_ms": node["algorithm_ms"],
            "node_saved_mm": node["saved_mm"],
            "vias_refined": refine["vias_moved"],
            "via_nudges_proposed": refine.get("via_nudges_proposed", 0),
            "refine_via_algorithm_ms": refine["algorithm_ms"],
            "refine_via_saved_mm": refine["saved_mm"],
            "equal_length_nets_changed": equal["nets_changed"],
            "equal_length_segments_removed": equal["segments_removed"],
            "equal_length_segments_added": equal["segments_added"],
            "equal_length_segment_reduction": (
                equal["segments_removed"] - equal["segments_added"]),
            "equal_length_algorithm_ms": equal["algorithm_ms"],
            "segments_merged": merged_count,
            "merge_nets_changed": merged_nets,
            "merge_joints": merge.get("joints", 0),
            "merge_rejected_nets": merge.get("rejected_nets", 0),
            "merge_segments_removed": merge.get("segs_removed", 0),
            "merge_segments_added": merge.get("segs_added", 0),
            "merge_nets_skipped_large": merge.get(
                "nets_skipped_large", 0),
            "merge_algorithm_ms": round(merge_ms, 3),
            "g4_passes": g4["passes"],
            "g4_passes_completed": g4["passes_completed"],
            "g4_transformations": g4["transformations"],
            "g4_segment_reduction": g4["segment_reduction"],
            "g4_saved_mm": g4["saved_mm"],
            "g4_algorithm_ms": g4["algorithm_ms"],
            "g4_stop_reason": g4["stop_reason"],
            "g5_segments_certified": g5["segments_certified"],
            "g5_segments_geometry_preserved": (
                g5["segments_geometry_preserved"]),
            "g5_vias_certified": g5["vias_certified"],
            "g5_algorithm_ms": round(g5_ms, 3),
            "g5_valid": True,
            "connectivity_regressions": 0,
        })
        stats["pad_distance_cache"] = context.clearance_adapter._pad_distance.cache_info()._asdict()
        stats["copper_data_cache"] = dict(context.clearance_adapter.copper_data_stats)
        stats["search_cache"] = dict(context.search_cache.stats)
        stats["zone_invalidations"] = context.zone_invalidations
        motion = getattr(context, "_reduction_motion", None)
        stats["corridor_motion"] = dict(motion.stats) if motion is not None else {}
        if _emit_log:
            copper_delta = (f"-{total_saved:.4f}" if total_saved >= 0.0 else
                            f"+{-total_saved:.4f}")
            print(f"Track Gloss G5 proposal: {len(context.net_ids)} nets processed, "
                  f"{len(changed_net_ids)} changed, {copper_delta} mm, "
                  f"{elapsed_ms:.1f} ms")
        # Native adapters consume the final copper, including pad edits and
        # chained via moves, exactly once. Restore prior result ownership first.
        del results[baseline_count:]
        for result, segments, vias in baseline_results:
            result["new_segments"], result["new_vias"] = segments, vias
        removed = [r["old"] for r in final_visual.segments if "old" in r]
        added = [r["new"] for r in final_visual.segments if "new" in r]
        strips, via_strips = release_result_custody(
            results, removed, [r["old"] for r in final_visual.vias])
        if final_visual:
            results.append(dict(new_segments=added,
                                new_vias=[r["new"] for r in final_visual.vias if "new" in r],
                                cleanup="track_gloss_final"))
            results.append(dict(new_segments=[], new_vias=[],
                                cleanup="track_gloss_final_visualization",
                                track_gloss_changes=final_visual.as_dict()))
        via_stages = {id(r["old"]): r.get("stage", "Final") for r in changes.vias}
        for row in final_visual.vias:
            if "new" in row:
                row["stage"] = via_stages.get(id(row["old"]), "Final")
        stats.update(segments_removed=len(removed), segments_added=len(added),
                     nets_in_scope=len(scope_net_ids),
                     vias_removed=sum("new" not in r for r in final_visual.vias),
                     vias_moved=sum("new" in r for r in final_visual.vias),
                     segment_changes=len(final_visual.segments),
                     via_changes=len(final_visual.vias))
        outcome = GlossOutcome(krt_strips + strips, via_strips, final_visual.as_dict(),
                               final_visual.as_dict(), stats)
        outcome._merge_checked = getattr(context, "_merge_checked", {})
        if prior_delta and not rejected and not getattr(context, "partial_nets", None):
            outcome._before_transfers = prior_delta.as_dict()
        # Native retries run immediately on a shallow copy of this exact
        # immutable input. Never serialize connectivity graphs into stats.
        if final_visual and len(scope_net_ids) > 1:
            outcome._input_grades = (original.segments, original.vias, original.zones,
                                     config, g5_before_grades)
        return outcome
    except Exception as exc:
        # Keep the failed geometry detached. Always roll back before probing it.
        regression = isinstance(exc, certification.ConnectivityRegression)
        proposal = copy(pcb_data) if isinstance(exc, certification.CandidateRejected) else None
        history = GlossChanges()
        if proposal is not None and final_visual is None:
            for result in results[baseline_count:]:
                history.vias.extend(result.get("track_gloss_changes", {}).get("vias", ()))
        _restore(results, baseline_count, baseline_results, pcb_data,
                 baseline_segments, baseline_vias)
        retry = ((regression or isinstance(exc, certification.TopologyChange))
                 and _editable_segment_ids is not None
                 and perf_counter() < deadline
                 and exc.net_id in {z.net_id for z in pcb_data.zones})
        guards = _prior_guards
        if _zone_watch is not None:
            guards += ((_zone_watch, _watched_net),)
        watched = None
        if retry and regression:
            watched = _zone_candidate(pcb_data, proposal, exc, deadline)
            retry = watched is not None
        if retry and (exc.net_id, watched) not in guards and (exc.net_id, None) not in guards:
            if _emit_log and watched is not None:
                print(f"{exc} · reprise ciblée sur {pcb_data.nets[watched].name}")
            return run_post_smooth_gloss(
                results, pcb_data, config, selected, net_ids=net_ids,
                krt_strips=krt_strips, krt_stats=krt_stats, krt_ms=krt_ms,
                excluded_net_ids=excluded_net_ids, _emit_log=_emit_log,
                _resolved_scope=_resolved_scope, _editable_segment_ids=_editable_segment_ids,
                _branch_count=_branch_count, _input_before_length=_input_before_length,
                _input_signatures=_input_signatures, _total_started=started if _total_started is None else _total_started,
                _visual_baseline_segments=visual_baseline_segments, _visual_baseline_vias=visual_baseline_vias,
                _zone_watch=exc.net_id, _search_deadline=deadline, _watched_net=watched,
                _prior_guards=guards)
        if proposal is not None and _visual_baseline_segments is None and _visual_baseline_vias is None:
            from .recovery import recover_pass, by_net
            delta = final_visual if final_visual is not None else _final_visual_changes(
                baseline_segments, baseline_vias, proposal, history)
            recovered = recover_pass(pcb_data, config, proposal, delta, results,
                                     finish_by_net, scope_net_ids,
                                     watched if watched is not None else getattr(exc, "net_id", None))
            if recovered is not None:
                recovered.input_strip_segments[:0] = krt_strips
                kept = set(by_net(GlossChanges(**recovered.visual_changes)))
                stats = recovered.stats
                stats.update(config=selected.as_dict(), elementary_branches=_branch_count,
                             branch_scoped=_editable_segment_ids is not None,
                             centered_nets=sorted((centered & kept) - set(stats["partial_nets"])),
                             recovery_reason=str(exc), gloss=gloss_stats.as_dict(),
                             total_ms=(perf_counter() - (started if _total_started is None
                                                        else _total_started)) * 1000)
                return recovered
        if isinstance(exc, GlossCancelled):
            raise
        if _emit_log:
            print(f"Track Gloss skipped; input preserved: {exc}")
        return GlossOutcome(
            input_strip_segments=krt_strips,
            stats={"error": str(exc), "g5_valid": False, "nets_changed": 0, "saved_mm": 0.0,
                   "krt_baseline_saved_mm": krt_stats.get("saved_mm", 0.0),
                   "gloss_errors": 1, "config": selected.as_dict(),
                   "gloss": gloss_stats.as_dict()})


def _validate_final(context, before_grades, before_length, changes):
    # Whole-board topology is certified on the combined delta, including zones
    # affected by a change on another net. Individual replacements remain guarded.
    if getattr(context, "certify_whole_board", False):
        before_grades = {}
    return certification._validate_final(context, before_grades, before_length,
                                       changes, grade=_grade)

def _certify_g5_copper(context, before_grades, changes):
    return certification._certify_g5_copper(context, before_grades, changes,
                                          grade=_g5_grade)


def _run_optimization_pass(results, context, selected, net_ids, deadline, *,
                           emit_log, skip_smoothed_canonical=False):
    operations = PassOperations(shorten_routes, move_mobile_vias,
        optimize_pad_terminals, slide_t_nodes, refine_mobile_vias,
        _merge_collinear_in_scope, _grade, _validate_final)
    return run_optimization_pass(results, context, selected, net_ids, deadline,
        operations=operations, emit_log=emit_log,
        skip_smoothed_canonical=skip_smoothed_canonical)
