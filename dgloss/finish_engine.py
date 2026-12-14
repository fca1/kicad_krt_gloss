"""Track Gloss V2. Detached search, one deadline, final certified delta."""

from collections import Counter
from copy import copy
from .topology import terminal_partition
from .zone_models import reset_copper_models
from .branches import elementary_branch_segment_ids
from .certification import (
    CopperClearanceChange,
    TopologyChange,
    _certify_g5_copper,
    _g5_grade,
    _validate_final,
)
from .changes import GlossChanges, release_result_custody
from .config import GlossConfig
from .context import build_gloss_context, resolve_gloss_scope
from .execution import GlossCancelled, perf_counter
from .finish_joints import fit_joints
from .finish_thermals import ThermalContacts
from .finish_search import fit_tracks
from .finish_terminals import visible_entries
from .board_views import board_views
from .finish_tighten import tighten_tracks
from .finish_refine import refine_spans
from .krt_api import calculate_route_length
from .outcome_geometry import _final_visual_changes
from .transaction import GlossOutcome, _result_snapshot, _restore


def _isolate_zone_edit(initial, proposed, retained, witness, baseline, deadline):
    expected = terminal_partition(baseline[witness])

    def accepts(trial):
        return terminal_partition(_g5_grade(trial, witness)) == expected

    return bisect_zone_edit(initial, proposed, retained, deadline, accepts)


def bisect_zone_edit(initial, proposed, retained, deadline, accepts):
    """Locate a passing/failing transition. Only full validation can accept a retry."""
    ids = sorted(retained)
    lo, hi = 0, len(ids)
    if not ids:
        return None
    while hi - lo > 1:
        if perf_counter() >= deadline:
            return None
        mid = (lo + hi) // 2
        selected = set(ids[:mid])
        trial = copy(initial)
        trial._gloss_views = trial._foreign_seg_arr_cache = None
        trial._plane_fill_models = {}
        trial.segments = ([s for s in initial.segments if s.net_id not in selected] +
                          [s for s in proposed.segments if s.net_id in selected])
        trial.vias = ([v for v in initial.vias if v.net_id not in selected] +
                      [v for v in proposed.vias if v.net_id in selected])
        try:
            if accepts(trial):
                lo = mid
            else:
                hi = mid
        finally:
            reset_copper_models(trial)
    return ids[lo] if perf_counter() < deadline else None


def certify_finished_nets(context, nets, initial, baseline, delta, changed, per_net_metrics):
    """Certify the candidate and keep a certified subset on a multi-net board."""
    pcb_data, config = context.pcb_data, context.config
    original, original_vias = initial.segments, initial.vias
    thermals = context.thermal_contacts
    editable = None if context.only_arc_limits else context.editable_segment_ids
    rejected = set()
    # A change in one zone can invalidate otherwise independent nets.
    # Certify subsets of the existing proposal without restarting search.
    proposal = delta
    retained = set(changed)
    counts = Counter(s.net_id for s in original)
    pad_priority = {}
    while True:
        try:
            _validate_final(
                context,
                {},
                calculate_route_length(original) + context.finish_extra_mm,
                delta,
                grade=_g5_grade,
            )
            with context.clearance_adapter.stable_copper():
                certificate = _certify_g5_copper(
                    context, baseline, delta, grade=_g5_grade
                )
            break
        except (TopologyChange, CopperClearanceChange) as exc:
            if editable is not None or len(retained) < 2:
                raise
            reject = exc.net_id if exc.net_id in retained else None
            if (isinstance(exc, TopologyChange) and exc.net_id in baseline
                    and any(z.net_id == exc.net_id for z in pcb_data.zones)):
                culprit = _isolate_zone_edit(initial, pcb_data, retained, exc.net_id,
                                             baseline, float("inf"))
                if culprit is not None:
                    reject = culprit
            if reject is not None:
                rejected.add(reject)
                retained.remove(reject)
            else:
                if not pad_priority:
                    for net in retained:
                        pads = pcb_data.pads_by_net.get(net, ())
                        before_entries = visible_entries(
                            [s for s in original if s.net_id == net], pads
                        )
                        after_entries = visible_entries(
                            board_views(pcb_data).segments(net), pads
                        )
                        pad_priority[net] = sum(
                            angle - after_entries.get(key, angle)
                            for key, angle in before_entries.items()
                        )
                ordered = sorted(
                    retained, key=lambda n: (-pad_priority[n], counts[n], n)
                )
                retained = set(ordered[: (len(ordered) + 1) // 2])
                rejected.update(changed - retained)
            pcb_data.segments, pcb_data.vias = original, original_vias
            reset_copper_models(pcb_data)
            pcb_data._foreign_seg_arr_cache = None
            context = build_gloss_context(pcb_data, config, nets)
            context.thermal_contacts = thermals
            segments = [
                r
                for r in proposal.segments
                if r.get("new", r.get("old")).net_id in retained
            ]
            vias = [r for r in proposal.vias if r["old"].net_id in retained]
            delta = GlossChanges(segments, vias)
            context.apply_replacement(
                [r["old"] for r in segments if "old" in r],
                [r["new"] for r in segments if "new" in r],
                [r["old"] for r in vias],
                [r["new"] for r in vias],
            )
            context.finish_extra_mm = sum(
                per_net_metrics.get(n, (0, 0))[1] for n in retained
            )
            context.finish_pad_gain = sum(
                per_net_metrics.get(n, (0, 0))[0] for n in retained
            )
    return context, delta, certificate, rejected


def run_final_gloss(results, pcb_data, config, gloss_config=None, **scope):
    return run_post_smooth_gloss(results, pcb_data, config, gloss_config, **scope)


def run_post_smooth_gloss(
    results,
    pcb_data,
    config,
    gloss_config=None,
    *,
    net_ids=None,
    excluded_net_ids=None,
    seed_segments=None,
    krt_strips=None,
    krt_stats=None,
    krt_ms=0.0,
    _emit_log=True,
    krt_smooth_complete=False,
    smd_only=False,
    editable_ids=None,
    _zone_watch=None,
    _started=None,
):
    started = perf_counter() if _started is None else _started
    options = GlossConfig.from_value(
        gloss_config or getattr(config, "gloss_config", None)
    )
    deadline = started + options.budget_seconds
    original = list(pcb_data.segments)
    original_vias = list(pcb_data.vias)
    snapshots = _result_snapshot(results)
    prior = list(krt_strips or ())
    try:
        editable = editable_ids
        branches = 0
        if seed_segments:
            seeds = {s.net_id for s in seed_segments}
            net_ids = seeds.intersection(net_ids) if net_ids else seeds
            editable, branches = elementary_branch_segment_ids(pcb_data, seed_segments)
            if not editable or not net_ids:
                raise ValueError(
                    "Selected branches no longer match the requested copper"
                )
        nets, excluded, reasons = resolve_gloss_scope(
            pcb_data, net_ids, excluded_net_ids
        )
        context = build_gloss_context(
            pcb_data,
            config,
            nets,
            excluded_net_ids=excluded,
            exclusion_reasons=reasons,
            editable_segment_ids=editable,
        )
        thermals = ThermalContacts(pcb_data, context.clearance_adapter)
        context.thermal_contacts = thermals
        before = calculate_route_length([s for s in original if s.net_id in nets])
        context.finish_pad_gain = 0
        context.finish_extra_mm = 0.0
        history = GlossChanges()
        changed = set()
        visited = set()
        per_net_metrics = {}
        initial = copy(pcb_data)
        initial._gloss_views = None
        initial._plane_fill_models = {}
        initial._foreign_seg_arr_cache = None
        watch_partition = (
            terminal_partition(_g5_grade(initial, _zone_watch))
            if _zone_watch is not None
            else None
        )
        counts = Counter(s.net_id for s in original)
        search_nets = nets
        if smd_only:
            # A second pass can only improve a measurable non-axial exit.
            # Revisit a net only if its own geometry changed in this pass.
            search_nets = [n for n in nets if any(
                e > 1e-9 for e in visible_entries(
                    board_views(pcb_data).segments(n), pcb_data.pads_by_net.get(n, ())
                ).values())]
        search_nets = sorted(search_nets, key=lambda net: (counts[net], net))
        extra = 0
        # Complete the pad-entry and junction pass over the board before a
        # difficult branch can consume the remaining shortening budget.
        for polish in ((False,) if smd_only else (False, True)):
            for iteration in range(
                1 + (options.g4_max_passes if options.repeat_until_stable else 0)
            ):
                touched = False
                if perf_counter() >= deadline:
                    break
                for index, net in enumerate(search_nets):
                    if smd_only and iteration and net not in changed:
                        continue
                    if perf_counter() >= deadline:
                        break
                    visited.add(net)
                    last = pcb_data.segments
                    prior_metrics = context.finish_pad_gain, context.finish_extra_mm
                    last_vias = pcb_data.vias
                    history_len = len(history.vias)
                    editable_before = (
                        set(context.editable_segment_ids)
                        if context.branch_scoped
                        else None
                    )
                    if smd_only:
                        from .splice_search import search_tracks
                        now = perf_counter()
                        share = now + (deadline - now) / (len(search_nets) - index)
                        search_tracks(context, net, options, share, smd_only=True)
                    elif polish:
                        # Preserve time for the rest of the board. Unused shares
                        # carry forward and a lone branch receives the remainder.
                        now = perf_counter()
                        net_deadline = now + (deadline - now) / (len(nets) - index)
                        tighten_tracks(context, net, options, net_deadline)
                        refine_spans(context, net, options, net_deadline, history)
                        if pcb_data.segments is not last:
                            fit_joints(context, net, options, net_deadline, history)
                            fit_tracks(context, net, options, net_deadline)
                    else:
                        fit_joints(context, net, options, deadline, history)
                        fit_tracks(context, net, options, deadline)
                    if pcb_data.segments is not last:
                        if (
                            _zone_watch is not None
                            and terminal_partition(_g5_grade(pcb_data, _zone_watch))
                            != watch_partition
                        ):
                            pcb_data.segments, pcb_data.vias = last, last_vias
                            pcb_data._gloss_reference_grades = {}
                            pcb_data._foreign_seg_arr_cache = None
                            reset_copper_models(pcb_data)
                            context.editable_segment_ids = editable_before
                            context.finish_pad_gain, context.finish_extra_mm = (
                                prior_metrics
                            )
                            del history.vias[history_len:]
                            continue
                        context.refresh_net_obstacles(net)
                        aligns, extra_mm = per_net_metrics.get(net, (0, 0.0))
                        per_net_metrics[net] = (
                            aligns + context.finish_pad_gain - prior_metrics[0],
                            extra_mm + context.finish_extra_mm - prior_metrics[1],
                        )
                        changed.add(net)
                        touched = True
                if not polish and iteration and perf_counter() < deadline:
                    extra += 1
                if not touched:
                    break
        # Rebalance after a detached SMD edit, before its own G5 / native DRC.
        if options.center_tracks and (changed or not smd_only):
            from .centering import finish_spacing
            board_views(pcb_data).finish_thermals = thermals
            changed.update(finish_spacing(context, options, deadline, per_net_metrics))
        search_finished = perf_counter()
        expired = search_finished >= deadline
        delta = _final_visual_changes(original, original_vias, pcb_data, history)
        rejected = set()
        if delta:
            affected = changed | {z.net_id for z in pcb_data.zones if z.net_id}
            baseline = {net: _g5_grade(initial, net) for net in affected}
            context, delta, certificate, rejected = certify_finished_nets(
                context, nets, initial, baseline, delta, changed, per_net_metrics)
            retained = changed - rejected
            changed = retained
            per_net_metrics = {
                n: v for n, v in per_net_metrics.items() if n in retained
            }
            if smd_only:
                # Count final, measurable pad exits once, even if several
                # chains on a branched pad changed during the search.
                for net in retained:
                    pads = pcb_data.pads_by_net.get(net, ())
                    start = visible_entries(board_views(initial).segments(net), pads)
                    end = visible_entries(board_views(pcb_data).segments(net), pads)
                    aligned = sum(error > 1e-9 and end.get(key, 1) <= 1e-9
                                  for key, error in start.items())
                    per_net_metrics[net] = aligned, per_net_metrics[net][1]
                context.finish_pad_gain = sum(v[0] for v in per_net_metrics.values())
        else:
            certificate = {"segments_certified": 0, "vias_certified": 0}
        removed = [r["old"] for r in delta.segments if "old" in r]
        added = [r["new"] for r in delta.segments if "new" in r]
        strips, via_strips = release_result_custody(
            results, removed, [r["old"] for r in delta.vias]
        )
        if delta:
            results.append(
                dict(
                    new_segments=added,
                    new_vias=[r["new"] for r in delta.vias],
                    cleanup="track_gloss_v2",
                    track_gloss_changes=delta.as_dict(),
                )
            )
        after = calculate_route_length(
            [s for s in pcb_data.segments if s.net_id in nets]
        )
        elapsed = (perf_counter() - started) * 1000
        stats = dict(
            engine="V2",
            thermal_contact_patches=context.thermal_contacts.count,
            thermal_candidates_rejected=context.thermal_contacts.rejected,
            g5_valid=True,
            g5_rejected_nets=sorted(rejected),
            config=options.as_dict(),
            nets_processed=len(visited),
            nets_in_scope=len(nets),
            nets_excluded=len(excluded),
            exclusion_reasons=reasons,
            nets_changed=len(changed),
            before_mm=before,
            after_mm=after,
            saved_mm=before - after,
            krt_after_mm=before,
            krt_baseline_ms=krt_ms,
            post_krt_saved_mm=before - after,
            vias_moved=len(delta.vias),
            via_changes=len(delta.vias),
            segment_changes=len(delta.segments),
            segments_removed=len(removed),
            segments_added=len(added),
            g4_passes_completed=extra,
            total_ms=elapsed,
            search_ms=(search_finished - started) * 1000,
            final_validation_ms=elapsed - (search_finished - started) * 1000,
            finish_by_net=per_net_metrics,
            pad_entries_aligned=context.finish_pad_gain,
            permitted_extension_mm=context.finish_extra_mm,
            excluded_net_ids=sorted(excluded),
            elementary_branches=branches,
            branch_scoped=editable is not None,
            g5_segments_certified=certificate["segments_certified"],
            g5_vias_certified=certificate["vias_certified"],
            gloss=dict(budget_expired=expired),
            connectivity_regressions=0,
        )
        if _emit_log:
            print(
                f"Track Gloss V2: {len(visited)}/{len(nets)} nets, "
                f"{len(removed)} -> {len(added)} segments, {elapsed:.0f} ms"
            )
        return GlossOutcome(
            prior + strips, via_strips, delta.as_dict(), delta.as_dict(), stats
        )
    except Exception as exc:
        _restore(results, len(snapshots), snapshots, pcb_data, original, original_vias)
        if (
            isinstance(exc, TopologyChange)
            and _zone_watch is None
            and exc.net_id in {z.net_id for z in pcb_data.zones}
            and perf_counter() < deadline
        ):
            return run_post_smooth_gloss(
                results,
                pcb_data,
                config,
                options,
                net_ids=net_ids,
                excluded_net_ids=excluded_net_ids,
                seed_segments=seed_segments,
                krt_strips=prior,
                krt_stats=krt_stats,
                krt_ms=krt_ms,
                _emit_log=_emit_log,
                smd_only=smd_only,
                editable_ids=editable_ids,
                _zone_watch=exc.net_id,
                _started=started,
            )
        if isinstance(exc, GlossCancelled):
            raise
        if _emit_log:
            print(f"Track Gloss V2: {exc}")
        return GlossOutcome(
            input_strip_segments=prior,
            stats=dict(engine="V2", g5_valid=False, gloss_errors=1, error=str(exc)),
        )
