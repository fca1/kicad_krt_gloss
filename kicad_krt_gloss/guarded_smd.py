"""Run the SMD search on the certified V1 transaction before the single live apply."""

from copy import copy
from dataclasses import replace
from time import perf_counter

from .kicad_bridge import detached_finish
from .final_drc import certify_finish
from dgloss.branches import elementary_branch_segment_ids
from dgloss.changes import GlossChanges
from dgloss.finish_engine import run_final_gloss
from dgloss.krt_api import mm_to_iu
from dgloss.outcome_geometry import _final_visual_changes
from dgloss.smd_metrics import compare, measure


def _after_v1(initial, baseline):
    data = copy(initial)
    edits = baseline.visual_changes
    removed = {id(r["old"]) for r in edits["segments"] if "old" in r}

    # The V1 solver can retain sub-nanometre coordinates. Start phase two
    # from exactly the geometry written by the KiCad adapter.
    def native_copy(obj, fields):
        native = copy(obj)
        for field in fields:
            setattr(native, field, mm_to_iu(getattr(obj, field)) / 1e6)
        return native

    added = [
        native_copy(r["new"], ("start_x", "start_y", "end_x", "end_y", "width"))
        for r in edits["segments"]
        if "new" in r
    ]
    via_edits = [dict(r, new=native_copy(r["new"], ("x", "y"))) if "new" in r else r
                 for r in edits["vias"]]
    moves = {id(r["old"]): r.get("new") for r in via_edits}
    data.segments = [s for s in initial.segments if id(s) not in removed] + added
    data.vias = [u for v in initial.vias if (u := moves.get(id(v), v)) is not None]
    data._plane_fill_models = {}
    data._foreign_seg_arr_cache = None
    data._gloss_views = None
    data._gloss_reference_grades = {}
    return data, added, via_edits


def finish(board, initial, config, options, results, baseline, *, deadline=None, **scope):
    """Keep the last certified proposal if optional arc fitting is unavailable."""
    # Native calls share the original deadline, including KiCad validation.
    def remaining():
        if deadline is not None:
            return max(0., deadline - perf_counter())
        return max(0., options.budget_seconds - baseline.stats.get("search_ms", 0.) / 1000)

    available = remaining()
    if not available:
        return results, baseline
    phase = options if available == options.budget_seconds else replace(
        options, budget_seconds=available)
    results, baseline = _finish_smd(board, initial, config, phase, results, baseline, **scope)
    if options.stay_in_corridor or (deadline is not None and not remaining()):
        return results, baseline
    try:
        from .guarded_arcs import finish_arcs
        prepared = vars(baseline).pop("_prepared_arcs", None)
        if prepared is None and not remaining():
            return results, baseline
        data = _after_v1(initial, baseline)[0] if prepared is None else None
        return finish_arcs(board, initial, data, config, results, baseline,
                           protect_diff_pairs=getattr(options, "protect_diff_pairs", True),
                           prepared=prepared, deadline=perf_counter() + remaining(),
                           **scope)
    except Exception as exc:
        print(f"Arc finish skipped, retaining previous copper. {exc}")
        return results, baseline


def _finish_smd(
    board,
    initial,
    config,
    options,
    results,
    baseline,
    *,
    net_ids,
    excluded_net_ids,
    seed_segments,
):

    data, added, via_edits = _after_v1(initial, baseline)
    editable = None
    if seed_segments:
        editable, _ = elementary_branch_segment_ids(initial, seed_segments)
        if not editable:
            return results, baseline
        # The first pass already enforced the branch boundary. Its replacement
        # segments inherit editability even when the selected seed disappeared.
        editable.update(id(s) for s in added)
    extra = run_final_gloss(
        [],
        data,
        config,
        options,
        net_ids=net_ids,
        excluded_net_ids=excluded_net_ids,
        editable_ids=editable,
        smd_only=True,
    )
    search_ms = extra.stats.get("search_ms", 0.)
    baseline.stats["search_ms"] = baseline.stats.get("search_ms", 0.) + search_ms
    arc_budget = options.budget_seconds - search_ms / 1000
    if not extra.stats.get("g5_valid") or not extra.visual_changes["segments"]:
        print("SMD finish: retained V1 (no certified SMD change).")
        return results, baseline
    delta = _final_visual_changes(
        initial.segments,
        initial.vias,
        data,
        GlossChanges(vias=via_edits),
    )
    combined = copy(baseline)
    combined.stats = dict(baseline.stats)
    combined.input_strip_segments = [r["old"] for r in delta.segments if "old" in r]
    combined.visual_changes = combined.changes = delta.as_dict()
    stages = [
        dict(
            new_segments=[r["new"] for r in delta.segments if "new" in r],
            new_vias=[r["new"] for r in delta.vias if "new" in r],
        )
    ]
    with detached_finish(board, initial, results, baseline, stages, combined) as paths:
        source, v1, candidate = paths
        before, after = measure(v1), measure(candidate)
        metrics = compare(before, after)
        # Le raccord a été jugé localement sur la chaîne du pad. Vérifier
        # l'angle réellement sauvegardé sans opposer le total des coudes.
        if (
            after[0]["mm"] > before[0]["mm"] + extra.stats.get("permitted_extension_mm", 0.) + 1e-9
            or metrics["sharp_removed"] < 0
            or metrics["lost"]
            or metrics["degraded"]
            or not metrics["improved"]
        ):
            print("SMD finish: serialized geometry guard retained V1.")
            return results, baseline

        def prepare_arcs():
            # Only the external DRC processes run in parallel. Keep KRT on
            # this thread. Discard the plan with its SMD parent on refusal.
            if options.stay_in_corridor or arc_budget <= 0:
                return
            try:
                from .guarded_arcs import plan_arcs
                view, _, _ = _after_v1(initial, combined)
                combined._prepared_arcs = plan_arcs(
                    view, initial, config, net_ids=net_ids,
                    protect_diff_pairs=getattr(options, "protect_diff_pairs", True),
                    deadline=perf_counter() + arc_budget, stats=baseline.stats,
                    excluded_net_ids=excluded_net_ids, seed_segments=seed_segments)
            except Exception as exc:
                print(f"Arc planning unavailable ({exc}).")
                combined._prepared_arcs = []
            finally:
                combined.stats["search_ms"] = baseline.stats["search_ms"]

        try:
            elapsed = certify_finish(
                source, v1, candidate, reference=getattr(baseline, "_drc_reference", None),
                previous=getattr(baseline, "_drc_board", None), retain=combined,
                prepare=prepare_arcs)
        except ValueError as exc:
            print(f"SMD finish: native DRC retained V1 ({exc}).")
            return results, baseline
    stats = combined.stats
    stats["segment_changes"] = len(delta.segments)
    stats["saved_mm"] += metrics["saved_mm"]
    stats["after_mm"] -= metrics["saved_mm"]
    stats["native_drc_ms"] = stats.get("native_drc_ms", 0) + elapsed
    stats["pad_entries_aligned"] = (
        stats.get("pad_entries_aligned", 0) + metrics["axial_gained"]
    )
    print(
        f"SMD finish: {metrics['improved']} improved pad entries, "
        f"{metrics['axial_gained']} newly axial, "
        f"{-metrics['saved_mm']:+.4f} mm and {metrics['bends_removed']} bends removed."
    )
    return stages, combined
