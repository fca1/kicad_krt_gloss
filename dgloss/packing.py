"""Finite alternative packing. Each column represents one complete replacement.

The MILP optimum is local to the enumerated domain. Neither an exhausted clock
nor a lack of new columns proves optimality of the continuous PCB problem.
"""

from collections import Counter, defaultdict
from copy import copy

from .alternatives import candidates
from .board_views import board_views
from .context import build_gloss_context
from .execution import perf_counter
from .finish_refine import turns
from .finish_terminals import entries_allow
from .milp_process import Solver, SolverUnavailable
from .topology import _connectivity_worse, check_local_connectivity
from .route_geometry import _touches_other_same_net


def select(edits, cuts, deadline, stats, solver=None, step=.1):
    """Prefer visible simplifications over sub-grid length differences."""
    if not edits:
        return []
    if len(edits) == 1:
        return [] if cuts else [0]
    resources = defaultdict(set)
    for i, edit in enumerate(edits):
        for tag in edit.resources():
            resources[tag].add(i)
    groups = sorted({tuple(sorted(v)) for v in resources.values() if len(v) > 1})
    limits = [1] * len(groups) + [len(c) - 1 for c in cuts]
    groups.extend(sorted(cuts))
    # Même unité que ViaNudger. Un coude supprimé vaut un pas, sans
    # assouplir les conditions d'admissibilité de la proposition conjointe.
    scale = max(1, round(step * 1e6))
    costs = [-(round(e.gain * 1e6) + scale * (
        e.turns + getattr(e, "improved_entries", 0))) for e in edits]
    if not groups:
        return [i for i, c in enumerate(costs) if c < 0]
    if solver is None:
        with Solver() as single:
            chosen = single.solve(costs, groups, limits, deadline)
    else:
        chosen = solver.solve(costs, groups, limits, deadline)
    stats["solves"] += 1
    if chosen is None:
        stats["incomplete"] += 1
        return []
    # Never trust a fractional assignment or a tolerance on a cardinality.
    chosen_set = set(chosen)
    if any(len(chosen_set.intersection(g)) > k for g, k in zip(groups, limits)):
        raise ValueError("inconsistent track assignment")
    return chosen


def apply(context, batch, history=None):
    old = [s for e in batch for s in e.old]
    new = [s for e in batch for s in e.new]
    context.apply_replacement(
        old, new, [e.via for e in batch if e.via], [e.moved for e in batch if e.moved]
    )
    if history is not None:
        history.segments.extend(dict(old=s, stage="joint") for s in old)
        history.segments.extend(dict(new=s, stage="joint") for s in new)
        history.vias.extend(
            dict(old=e.via, new=e.moved, stage="joint") for e in batch if e.via
        )


def detached(context, batch):
    pcb = copy(context.pcb_data)
    pcb._gloss_views = None
    pcb._plane_fill_models = {}
    pcb._foreign_seg_arr_cache = None
    pcb._gloss_reference_grades = {}
    trial = build_gloss_context(pcb, context.config, context.net_ids)
    apply(trial, batch)
    return build_gloss_context(pcb, context.config, context.net_ids)


def clears(adapter, e):
    return adapter.connector_clears(e.new) and (
        not e.via or adapter.via_clears(e.moved, ignored_via=e.moved)
    )


def conflicts(context, batch):
    """Separate conflicting new copper, then check the aggregate net topology."""
    trial = detached(context, batch)
    bad = [i for i, e in enumerate(batch) if not clears(trial.clearance_adapter, e)]
    if bad:
        # A pair cut is justified only by an actual pair replay.
        for i in bad:
            for j in bad:
                if i >= j:
                    continue
                pair = detached(context, [batch[i], batch[j]])
                if not all(clears(pair.clearance_adapter, batch[k]) for k in (i, j)):
                    return (i, j)
        return tuple(range(len(batch)))
    before = board_views(context.pcb_data)
    after = board_views(trial.pcb_data)
    for n in sorted({e.net for e in batch}):
        rows = tuple(i for i, e in enumerate(batch) if e.net == n)
        pads = trial.pcb_data.pads_by_net.get(n, [])
        current = before.segments(n)
        changed = after.segments(n)
        vias = after.vias(n)
        for i in rows:
            e = batch[i]
            for j in rows:
                if j != i and _touches_other_same_net(
                    e.new, batch[j].new, [batch[j].moved] if batch[j].moved else [], ()
                ):
                    return (i, j)
        if not entries_allow(pads, current, changed):
            return rows
        if any(
            a > b
            for a, b in zip(
                turns(changed, vias, pads), turns(current, before.vias(n), pads)
            )
        ):
            return rows
        if _connectivity_worse(
            check_local_connectivity(
                n, current, before.vias(n), pads, [], pcb_data=context.pcb_data
            ),
            check_local_connectivity(
                n, changed, vias, pads, [], pcb_data=trial.pcb_data
            ),
        ):
            return rows
    return ()


def refine(context, options, history, deadline):
    if (
        options.stay_in_corridor
        or perf_counter() >= deadline
        or not options.enable_g3_4
        or getattr(context, "zone_guard", None)
    ):
        return set(), {}
    # Plane-owner copper requires fill-aware routing. Keep its existing
    # specialized passes and still regrade every affected zone at G5.
    zones = {z.net_id for z in context.pcb_data.zones}
    nets = sorted(set(context.net_ids) - zones)
    with Solver() as solver:
        return _refine_batches(context, options, history, deadline, nets, solver)


def _refine_batches(context, options, history, deadline, nets, solver):
    stats = Counter()
    changed = set()
    started = perf_counter()
    # Resolve dependencies on vacated copper inside the joint transaction.
    # G4 remains independent and uses its original pass count.
    while True:
        if perf_counter() >= deadline:
            stats["incomplete"] += 1
            break
        with context.clearance_adapter.stable_copper():
            edits = list(candidates(context, nets, options.move_vias, deadline, stats))
        stats["columns"] += len(edits)
        if perf_counter() >= deadline:
            stats["incomplete"] += 1
            break
        cuts = set()
        while True:
            try:
                chosen = select(edits, cuts, deadline, stats, solver, context.coord.grid_step)
            except SolverUnavailable:
                # The child explicitly reported the optional dependency missing.
                # A crash or malformed response instead aborts the transaction.
                print("HiGHS indisponible, sélection MILP ignorée.")
                stats["missing_milp"] += 1
                chosen = []
            if not chosen:
                break
            batch = [edits[i] for i in chosen]
            bad = conflicts(context, batch)
            if not bad:
                break
            clause = tuple(sorted(chosen[j] for j in bad))
            cuts.add(clause)
            if len(clause) == 2 and edits[clause[0]].net != edits[clause[1]].net:
                cuts.update(
                    crossings(
                        context.clearance_adapter,
                        edits,
                        *(edits[i].net for i in clause),
                        deadline
                    )
                )
            stats["cuts"] += 1
            if perf_counter() >= deadline:
                stats["incomplete"] += 1
                chosen = []
                break
        if not chosen:
            break
        stats["rounds"] += 1
        apply(context, batch, history)
        changed.update(e.net for e in batch)
        stats["proposed_nm"] += round(sum(e.gain for e in batch) * 1e6)
        stats["edits"] += len(batch)
        if not options.repeat_until_stable:
            break
    stats["ms"] = round(1000 * (perf_counter() - started), 2)
    return changed, dict(stats)


def crossings(adapter, edits, n, m, deadline):
    """Expand a witnessed pair conflict to proved KRT capsule overlaps."""
    from .krt_api import segments_intersect, point_to_segment_distance as distance
    from .physical import ends

    def supports(net):
        candidates = defaultdict(set)
        for i, e in enumerate(edits):
            if e.net == net:
                for s in e.new:
                    a, b = sorted(ends(s))
                    candidates[s.layer, a, b, s.width].add(i)
        return candidates

    right = supports(m)
    for (layer, a, b, w), left_ids in supports(n).items():
        if perf_counter() >= deadline:
            return
        for (l, c, d, width), right_ids in right.items():
            gap = (
                (width + w) / 2
                + min(
                    adapter._effective_clearance(n, layer),
                    adapter._effective_clearance(m, layer),
                )
                - 1e-6
            )
            if l != layer or b[0] + gap < c[0] or d[0] + gap < a[0]:
                continue
            if (
                segments_intersect(*a, *b, *c, *d)
                or min(
                    distance(*a, *c, *d),
                    distance(*b, *c, *d),
                    distance(*c, *a, *b),
                    distance(*d, *a, *b),
                )
                < gap
            ):
                for i in left_ids:
                    for j in right_ids:
                        yield tuple(sorted((i, j)))
