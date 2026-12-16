"""One click, one clock, immutable certified checkpoints and one live apply."""
from copy import copy
from dataclasses import replace
from subprocess import TimeoutExpired
from time import perf_counter
import traceback

from dgloss.execution import wall_limit
from dgloss.branches import elementary_branch_segment_ids
from dgloss.changes import GlossChanges
from dgloss.context import build_gloss_context, resolve_gloss_scope
from dgloss.finish_subset import retain_certified_nets
from dgloss.outcome_geometry import _final_visual_changes
from dgloss.pipeline import run_post_smooth_gloss
from dgloss.route_quality import Quality, compare, measure, preference
from dgloss.transaction import GlossOutcome
from .final_drc import time_limit, certify_finish
from .guarded_smd import _after_v1, finish
from .kicad_bridge import KiCadBoardBridge, detached_finish

TIMEOUT = (TimeoutError, TimeoutExpired)


def _remaining(deadline):
    left = deadline - perf_counter()
    if left <= 0:
        raise TimeoutError("Gloss budget exhausted")
    return left


def _signature(results, outcome):
    # The signed native delta is independent of object order and Python ids.
    return KiCadBoardBridge.copper_signature(results, outcome)


def _editable(initial, seeds, added):
    if not seeds:
        return None
    ids, _ = elementary_branch_segment_ids(initial, seeds)
    if not ids:
        raise ValueError("Empty elementary branch selection")
    return set(ids).union(map(id, added))


def _merge_stats(stats, extra):
    by_net = dict(stats.get("finish_by_net", {}))
    for n, (pads, extension) in extra.get("finish_by_net", {}).items():
        old, growth = by_net.get(n, (0, 0.))
        by_net[n] = old + pads, growth + extension
    stats["finish_by_net"] = by_net
    layers = dict(stats.get("centered_layers", {}))
    for n, items in extra.get("centered_layers", {}).items():
        layers[n] = sorted(set(layers.get(n, ())).union(items))
    stats["centered_layers"] = layers
    for field in ("centered_nets", "g5_rejected_nets", "partial_nets"):
        stats[field] = sorted(set(stats.get(field, ())).union(extra.get(field, ())))


def _cycle(initial, config, options, previous, scope, deadline):
    data, added, via_edits = _after_v1(initial, previous)
    editable = _editable(initial, scope.get("seed_segments"), added)
    # Keep refused nets as fixed obstacles for the rest of this click. A
    # later action reconstructs the scope from the board and its current rules.
    excluded = set(scope.get("excluded_net_ids") or ())
    excluded.update(previous.stats.get("native_drc_rejected_nets", ()))
    extra = run_post_smooth_gloss(
        [], data, config, replace(options, repeat_until_stable=False,
                                 budget_seconds=_remaining(deadline)),
        net_ids=scope.get("net_ids"), excluded_net_ids=excluded,
        _editable_segment_ids=editable)
    _remaining(deadline)
    if not extra.stats.get("g5_valid"):
        print("Cycle refused", extra.stats.get("error"))
        return None
    history = GlossChanges(vias=via_edits + extra.visual_changes["vias"])
    delta = _final_visual_changes(initial.segments, initial.vias, data, history)
    preserved = {id(r["new"]) for r in extra.visual_changes["segments"]
                 if "new" in r and r.get("geometry_preserving")}
    preserved.update(id(s) for s, row in zip(
        added, (r for r in previous.visual_changes["segments"] if "new" in r))
        if row.get("geometry_preserving"))
    for row in delta.segments:
        if id(row.get("new")) in preserved:
            row["geometry_preserving"] = True
    stats = dict(previous.stats)
    _merge_stats(stats, extra.stats)
    stats["search_ms"] = stats.get("search_ms", 0.) + extra.stats.get("search_ms", 0.)
    # Every cumulative transaction must pass G5 against the actual input,
    # including via movements chained across several complete iterations.
    candidate = GlossOutcome(visual_changes=delta.as_dict(), stats=stats)
    if not delta.segments and not delta.vias:
        return [], candidate
    stages = []
    if not retain_certified_nets(initial, config, stages, candidate, set(),
                                 exact=True, recheck=True):
        return None
    return stages, candidate


def _last_center(board, initial, config, options, results, baseline, scope):
    from dgloss.centering import finish_spacing
    from dgloss.board_views import board_views
    from dgloss.finish_thermals import ThermalContacts
    from dgloss.certification import _certify_g5_copper, _g5_grade, _validate_final
    from dgloss.krt_api import calculate_route_length

    data, added, _ = _after_v1(initial, baseline)
    before = copy(data)
    before.segments = list(data.segments)
    ids, excluded, reasons = resolve_gloss_scope(
        data, scope.get("net_ids"), scope.get("excluded_net_ids"), options.protect_diff_pairs)
    # Arc chords are for visualization, never replacements for real arcs.
    protected = {arc.net_id for row in results for arc in row.get("new_arcs", ())}
    protected.update(baseline.stats.get("native_drc_rejected_nets", ()))
    ids = [n for n in ids if n not in protected]
    if not ids:
        return results, baseline
    ctx = build_gloss_context(data, config, ids, excluded_net_ids=excluded,
                              exclusion_reasons=reasons,
                              editable_segment_ids=_editable(initial, scope.get("seed_segments"), added))
    ctx.thermal_contacts = ThermalContacts(data, ctx.clearance_adapter)
    board_views(data).finish_thermals = ctx.thermal_contacts
    ctx.finish_extra_mm = 0.
    metrics, layers = {}, {}
    centered = finish_spacing(ctx, options, float("inf"), metrics, layers=layers)
    if not centered:
        return results, baseline
    delta = _final_visual_changes(before.segments, before.vias, data, GlossChanges())
    affected = centered.union(z.net_id for z in data.zones if z.net_id)
    grades = {n: _g5_grade(before, n) for n in affected}
    _validate_final(ctx, grades, calculate_route_length(before.segments) + ctx.finish_extra_mm,
                    delta, grade=_g5_grade)
    with ctx.clearance_adapter.stable_copper():
        _certify_g5_copper(ctx, grades, delta, grade=_g5_grade)
    # Map the nanometre copies back to their owners. Preserve native arcs,
    # vias and any previous input removals in the same detached transaction.
    old_rows = baseline.visual_changes["segments"]
    owners = {id(s): r["new"] for s, r in zip(added, (r for r in old_rows if "new" in r))}
    removed = [r["old"] for r in delta.segments if "old" in r]
    discard = {id(owners[id(s)]) for s in removed if id(s) in owners}
    strips = [s for s in removed if id(s) not in owners]
    new = [r["new"] for r in delta.segments if "new" in r]
    rows = [r for r in old_rows if id(r.get("new")) not in discard]
    rows.extend(dict(old=s, stage="Center") for s in strips)
    rows.extend(dict(new=s, stage="Center") for s in new)
    stages = [dict(r, new_segments=[s for s in r.get("new_segments", ()) if id(s) not in discard])
              for r in results]
    stages.append(dict(new_segments=new, new_vias=[]))
    out = copy(baseline)
    out.input_strip_segments = [*baseline.input_strip_segments, *strips]
    out.changes = out.visual_changes = dict(segments=rows, vias=baseline.visual_changes["vias"])
    out.stats = stats = dict(baseline.stats)
    if _signature(stages, out) == _signature(results, baseline):
        return results, baseline
    with detached_finish(board, initial, results, baseline, stages, out) as paths:
        elapsed = certify_finish(*paths, reference=getattr(baseline, "_drc_reference", None),
                                 previous=getattr(baseline, "_drc_board", None))
    gain = calculate_route_length(removed) - calculate_route_length(new)
    _merge_stats(stats, dict(centered_nets=centered, centered_layers=layers, finish_by_net=metrics))
    stats.update(native_drc_ms=stats.get("native_drc_ms", 0.) + elapsed,
                 saved_mm=stats.get("saved_mm", 0.) + gain, after_mm=stats["after_mm"] - gain,
                 segment_changes=len(rows), final_centered=len(centered), center_delta_mm=-gain)
    return stages, out


def _quality(initial, config, options, scope, outcome=None):
    if initial is None:
        return Quality()
    data = initial if outcome is None else _after_v1(initial, outcome)[0]
    return measure(data, config.grid_step, nets=scope.get("net_ids"),
                   config=config if options.center_tracks else None,
                   intra_component_only=options.intra_component_only)


def complete(adapter, board, initial, config, options, results, outcome, scope,
             started, deadline, phase=lambda label: None):
    """Keep the last certified result if the clock expires during a later trial."""
    history = []
    last = frozenset()
    seen = {last}
    best = None
    previous_gain = None
    rejected = set()
    stop = "disabled"
    native_ms = 0.
    original_length = outcome.stats["before_mm"]
    prior = None
    try:
        with time_limit(deadline), wall_limit(deadline):
            while True:
                _remaining(deadline)
                key = _signature(results, outcome)
                if not history and not key:
                    best = results, outcome
                    stop = "stable"
                    break
                if key in seen:
                    stop = "stable" if key == last else "cycle"
                    break
                seen.add(key)
                phase("Validation DRC en cours…")
                adapter.check_board(board, initial, config, results, outcome)
                native_ms += outcome.stats.get("native_drc_ms", 0.)
                rejected.update(outcome.stats.get("native_drc_rejected_nets", ()))
                outcome.stats["native_drc_rejected_nets"] = sorted(rejected)
                _remaining(deadline)
                final = _signature(results, outcome)
                if not final or (final != key and final in seen):
                    stop = "stable"
                    break
                seen.add(final)
                last = final
                old_length = original_length if not best else best[1].stats["after_mm"]
                gain = old_length - outcome.stats["after_mm"]
                # Recovery can remove part of a candidate. Judge only the
                # surviving copper against the last certified geometry.
                if prior is None:
                    prior = _quality(initial, config, options, scope)
                current = _quality(initial, config, options, scope, outcome)
                delta = compare(prior, current)
                rank = preference(delta)
                print("Certified cycle quality", delta)
                _remaining(deadline)
                if rank < (0, 0, 0) or (rank == (0, 0, 0) and gain < -1e-6):
                    stop = "no_gain"
                    break
                prior = current
                best = results, outcome
                history.append(dict(gain_mm=gain, quality=delta, seconds=perf_counter() - started))
                if not options.repeat_until_stable or outcome.stats.get("nets_in_scope", 0) < 2:
                    break
                if rank == (0, 0, 0) and options.g4_min_gain_percent > 0 and previous_gain is not None and previous_gain > 1e-9 and (
                        gain <= previous_gain * options.g4_min_gain_percent / 100):
                    stop = "marginal_gain"
                    break
                previous_gain = gain
                # Do not start another search if even the last successful
                # native check would no longer fit.
                search_end = deadline - outcome.stats.get("native_drc_ms", 0.) / 1000
                if perf_counter() >= search_end:
                    stop = "budget"
                    break
                phase(f"Gloss · cycle {len(history)+1}…")
                with wall_limit(search_end):
                    trial = _cycle(initial, config, options, outcome, scope, search_end)
                if not trial:
                    stop = "validation"
                    break
                results, outcome = trial
            if best and stop != "budget":
                phase("Finition et contrôles…")
                best[1].stats["native_drc_ms"] = native_ms
                finish_scope = dict(scope, excluded_net_ids=set(
                    scope.get("excluded_net_ids") or ()).union(rejected))
                refined = finish(board, initial, config, options, *best,
                                 deadline=deadline, **finish_scope)
                _remaining(deadline)
                best = refined
    except TIMEOUT:
        stop = "budget"
    except Exception:
        if not best:
            raise
        print(traceback.format_exc())
        stop = "validation"
    if best is None:
        best = [], GlossOutcome(stats=dict(before_mm=original_length, after_mm=original_length,
            segment_changes=0, via_changes=0, g5_valid=True, native_drc_ms=native_ms))
    best[1].stats["native_drc_rejected_nets"] = sorted(rejected)
    best[1].stats["native_drc_ms"] = max(native_ms, best[1].stats.get("native_drc_ms", 0.))
    elapsed = perf_counter() - started
    if options.center_tracks:
        phase("Centrage final et contrôles…")
        try:
            best = _last_center(board, initial, config, options, *best, scope)
        except Exception as exc:
            best[1].stats["final_center_error"] = str(exc)
            print(traceback.format_exc())
    stats = best[1].stats
    stats.update(global_history=history, global_cycles=len(history), global_stop=stop,
                 global_seconds=elapsed, center_seconds=perf_counter()-started-elapsed,
                 native_drc_rejected_nets=sorted(rejected - adapter.changed_nets(*best)))
    return best
