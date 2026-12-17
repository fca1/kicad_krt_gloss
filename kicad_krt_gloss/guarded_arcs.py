"""One detached arc proposal, certified against the source and retained Gloss."""

from time import perf_counter

from dgloss.arc_search import candidates, checked_bends
from dgloss.smd_metrics import compare, measure
from .final_geometry import compose
from .kicad_bridge import detached_finish
from .final_drc import certify_finish


def _combine(results, baseline, bends, generated=()):
    """Keep KiCad arcs and visualization chords strictly separate."""
    old = [s for bend in bends for s in bend.removed]
    leads = [s for bend in bends for s in bend.leads]
    arcs = [bend.arc for bend in bends]
    stages, combined = compose(results, baseline, generated, old, leads, "Arc", arcs)
    stats = combined.stats
    saved = sum(b.saved for b in bends)
    stats.update(arcs_created=len(bends), arc_steps=len(old) - len(leads),
                 arc_saved_mm=saved, arc_max_error=max(b.error for b in bends),
                 saved_mm=stats.get("saved_mm", 0.) + saved,
                 after_mm=stats.get("after_mm", 0.) - saved)
    return stages, combined


def plan_arcs(data, initial, config, *, net_ids, excluded_net_ids, seed_segments,
              deadline=float("inf"), stats=None, protect_diff_pairs=True, generated=()):
    started = perf_counter()
    proposed = candidates(data, initial, net_ids, excluded_net_ids, seed_segments,
                          deadline=deadline, protect_diff_pairs=protect_diff_pairs,
                          generated=generated, layers=config.layers)
    if stats is not None:
        stats["search_ms"] = stats.get("search_ms", 0.) + (perf_counter() - started) * 1000
    return checked_bends(data, config, proposed)


def finish_arcs(board, initial, data, config, results, baseline, *,
                generated=(), **scope):
    started = perf_counter()
    bends = plan_arcs(
        data, initial, config, stats=baseline.stats, generated=generated, **scope)
    if not bends or not board.GetFileName():
        return results, baseline
    stages, combined = _combine(results, baseline, bends, generated)
    with detached_finish(board, initial, results, baseline, stages, combined) as paths:
        source, previous, candidate = paths
        metrics = compare(measure(previous), measure(candidate))
        if (metrics["saved_mm"] <= 0 or metrics["bends_removed"] <= 0
                or metrics["lost"] or metrics["degraded"]):
            print("Arc finish: serialized geometry guard retained previous copper.")
            return results, baseline
        elapsed = certify_finish(
            source, previous, candidate, reference=getattr(baseline, "_drc_reference", None),
            previous=getattr(baseline, "_drc_board", None))
    stats = combined.stats
    stats["native_drc_ms"] = stats.get("native_drc_ms", 0.) + elapsed
    print(f"Arc finish: {stats['arc_steps']} steps replaced with {len(bends)} arcs, "
          f"{stats['arc_saved_mm']:.5f} mm saved, {perf_counter() - started:.2f} s")
    return stages, combined
