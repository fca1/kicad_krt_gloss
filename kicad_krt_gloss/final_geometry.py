"""Fusions sur le cuivre retenu après finition CMS et centrage final."""

from copy import copy
from time import perf_counter

from dgloss.branches import elementary_branch_segment_ids
from dgloss.certification import _certify_g5_copper, _g5_grade, _validate_final
from dgloss.changes import GlossChanges
from dgloss.context import build_gloss_context, resolve_gloss_scope
from dgloss.execution import GlossCancelled
from dgloss.krt_api import calculate_route_length, merge_collinear_segments
from dgloss.krt_merge import merge_in_scope, pending_merge_nets
from dgloss.outcome_geometry import _final_visual_changes
from .final_drc import certify_finish
from .kicad_bridge import detached_finish


def compose(results, baseline, generated, removed, new, stage, arcs=()):
    """Remplacer une piste provisoire annule son ajout, sans suppression native."""
    rows = baseline.visual_changes["segments"]
    owners = {id(s): r["new"] for s, r in zip(generated, (r for r in rows if "new" in r),
                                               strict=True)}
    discard = {id(owners[id(s)]) for s in removed if id(s) in owners}
    strips = [s for s in removed if id(s) not in owners]
    rows = [r for r in rows if id(r.get("new")) not in discard]
    rows.extend(dict(old=s, stage=stage) for s in strips)
    rows.extend(dict(new=s, stage=stage) for s in new)
    # Les cordes servent uniquement à la visualisation. Seul l'arc est émis.
    rows.extend(dict(new=s, stage=stage) for arc in arcs for s in arc.chords())
    stages = [dict(r, new_segments=[s for s in r.get("new_segments", ()) if id(s) not in discard])
              for r in results]
    stages.append(dict(new_segments=new, new_vias=[], new_arcs=list(arcs)))
    out = copy(baseline)
    # Un centrage ou une autre édition crée une nouvelle révision du cuivre.
    vars(out).pop("_prepared_merge", None)
    out.input_strip_segments = [*baseline.input_strip_segments, *strips]
    out.changes = out.visual_changes = dict(segments=rows, vias=baseline.visual_changes["vias"])
    out.stats = dict(baseline.stats, segment_changes=len(rows))
    return stages, out


def _plan_merge(initial, config, options, data, generated, scope, checked=None):
    ids, excluded, reasons = resolve_gloss_scope(
        initial, scope.get("net_ids"), scope.get("excluded_net_ids"),
        getattr(options, "protect_diff_pairs", True))
    if not ids:
        return None
    seeds = scope.get("seed_segments")
    editable = None
    if seeds:
        editable, _ = elementary_branch_segment_ids(initial, seeds)
        if not editable:
            return None
        editable.update(map(id, generated))
    before = copy(data)
    before.segments = list(data.segments)
    ctx = build_gloss_context(data, config, ids, excluded_net_ids=excluded,
                              exclusion_reasons=reasons, editable_segment_ids=editable)
    # KRT réduit les chaînes entières en maintenant les contacts des pastilles.
    ids = pending_merge_nets(ctx, ids, checked)
    if not ids:
        return None
    count, _, _, _, _ = merge_in_scope([], ctx, ids, merge_collinear_segments)
    if not count:
        return None
    delta = _final_visual_changes(before.segments, before.vias, data, GlossChanges())
    removed = [r["old"] for r in delta.segments if "old" in r]
    new = [r["new"] for r in delta.segments if "new" in r]
    # merge_in_scope a prouvé l'égalité du support dans les deux sens.
    for row in delta.segments:
        row["geometry_preserving"] = True
    affected = {s.net_id for s in removed} | {z.net_id for z in data.zones if z.net_id}
    grades = {n: _g5_grade(before, n) for n in affected}
    # Les deux contrôles lisent le même graphe KRT sur un cuivre immuable.
    # Ne partager ni le graphe initial ni ceux d'une autre proposition.
    after = {}

    def grade(pcb, net):
        if net not in after:
            after[net] = _g5_grade(pcb, net)
        return after[net]

    _validate_final(ctx, grades, calculate_route_length(before.segments), delta, grade=grade)
    with ctx.clearance_adapter.stable_copper():
        _certify_g5_copper(ctx, grades, delta, grade=grade)
    return count, generated, removed, new


def prepare_merge(initial, config, options, baseline, **scope):
    """Pendant le DRC CMS, seul le fil appelant travaille sur la copie KRT."""
    from .guarded_smd import _after_v1
    try:
        data, generated, _ = _after_v1(initial, baseline)
        baseline._prepared_merge = _plan_merge(initial, config, options, data, generated, scope,
                                               getattr(baseline, "_merge_checked", None))
    except GlossCancelled:
        raise
    except Exception as exc:
        # L'anticipation est facultative. Le chemin normal reste disponible.
        print(f"Merge preparation unavailable. {exc}")


def _apply_merge(board, initial, results, baseline, plan):
    count, generated, removed, new = plan
    stages, out = compose(results, baseline, generated, removed, new, "Merge")
    with detached_finish(board, initial, results, baseline, stages, out) as paths:
        elapsed = certify_finish(*paths, reference=getattr(baseline, "_drc_reference", None),
                                 previous=getattr(baseline, "_drc_board", None), retain=out)
    out.stats.update(final_merged=count, native_drc_ms=out.stats.get("native_drc_ms", 0.) + elapsed)
    print(f"Final merge: {count} collinear joints removed.")
    return stages, out


def finish_geometry(board, initial, config, options, results, baseline, *, deadline, **scope):
    """Chaque échec conserve le dernier résultat certifié, fusion comprise."""
    from .guarded_smd import _after_v1
    from .guarded_arcs import finish_arcs

    scope.setdefault("net_ids", None)
    scope.setdefault("seed_segments", None)
    # Un arc déjà émis n'est présent dans la vue que par ses cordes.
    arc_nets = {a.net_id for stage in results for a in stage.get("new_arcs", ())}
    scope["excluded_net_ids"] = set(scope.get("excluded_net_ids") or ()).union(
        baseline.stats.get("native_drc_rejected_nets", ()), arc_nets)
    if perf_counter() >= deadline:
        return results, baseline
    data = None
    try:
        if hasattr(baseline, "_prepared_merge"):
            plan = vars(baseline).pop("_prepared_merge")
        else:
            trial, generated, _ = _after_v1(initial, baseline)
            plan = _plan_merge(initial, config, options, trial, generated, scope,
                               getattr(baseline, "_merge_checked", None))
            if plan is None:
                data = trial
        if plan is not None:
            results, baseline = _apply_merge(board, initial, results, baseline, plan)
    except GlossCancelled:
        raise
    except Exception as exc:
        print(f"Final merge skipped, retaining previous copper. {exc}")
    if options.stay_in_corridor or perf_counter() >= deadline:
        return results, baseline
    try:
        # Relire aussi après refus : la proposition non certifiée est jetée.
        if data is None:
            data, generated, _ = _after_v1(initial, baseline)
        return finish_arcs(board, initial, data, config, results, baseline,
                           generated=generated, deadline=deadline,
                           protect_diff_pairs=getattr(options, "protect_diff_pairs", True), **scope)
    except GlossCancelled:
        raise
    except Exception as exc:
        print(f"Arc finish skipped, retaining previous copper. {exc}")
        return results, baseline
