"""Plan native trials on immutable edit rows. Only KiCad certifies a batch."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import os
import shutil
from time import perf_counter

from dgloss.certification import CandidateRejected
from dgloss.finish_geometry import native, NM
from dgloss.krt_api import point_to_segment_distance
from .pad_trials import TrialState
from .retry_gain import MARGINAL_FAILURE_LIMIT, RetryGain


def implicated_rows(rows, reports, names):
    # A track start in the report may be either end after serialization.
    # This is a scheduling hint only. Even these edits get a fresh trial.
    points = defaultdict(set)
    for findings in reports:
        for _, key in findings:
            finding = json.loads(key)
            items = finding["items"]
            for obj in items:
                pos = obj.get("pos")
                if pos:
                    points[native((pos["x"], pos["y"]))].add(obj["description"])
                # A zone may replace a track as the witness at a mask
                # opening after refill. Rank the closest copper to the
                # aperture, never the (possibly remote) zone origin.
                desc = obj["description"]
                if (not pos or not desc.startswith(("NPTH pad", "Polygon on "))
                        or not any(i["description"].startswith("Zone ") for i in items)):
                    continue
                face = finding.get("description", "").split(" ", 1)[0]
                side = {"Front": "F.Cu", "Rear": "B.Cu", "Back": "B.Cu"}.get(face)
                gaps = {}
                for row in rows:
                    s = row.get("new")
                    if s is not None and (not side or s.layer == side):
                        gap = point_to_segment_distance(pos["x"], pos["y"],
                                                        s.start_x, s.start_y,
                                                        s.end_x, s.end_y) - s.width / 2
                        gaps[id(row)] = round(gap * NM)
                if gaps:
                    closest = min(gaps.values())
                    yield from (i for i, d in gaps.items() if d == closest)
    for row in rows:
        s = row.get("new")
        if s is None or not hasattr(s, "start_x"):
            continue
        for xy in ((s.start_x, s.start_y), (s.end_x, s.end_y)):
            if any(f"[{names[s.net_id]}]" in desc and s.layer in desc
                   for desc in points.get(native(xy), ())):
                yield id(row)
                break


def grouped(trials, names, reports, failed, boards, render, scan, differences, *, stop_at=None):
    """Grow one certified state. Never merge certificates from sibling runs."""
    missing = set(trials.outcome.stats["native_drc_rejected_nets"])
    initial = missing.copy()
    rows = trials.proposal.visual_changes
    risk = set(implicated_rows(rows["segments"], reports, names))
    atoms = trials.independent_edits(missing)
    layer_sets = trials.independent_layers(missing)
    all_ids = defaultdict(set)
    by_layer = defaultdict(lambda: defaultdict(set))
    for group in rows.values():
        for row in group:
            s = row.get("new", row.get("old"))
            if s.net_id in missing:
                all_ids[s.net_id].add(id(row))
                if s.net_id in layer_sets:
                    by_layer[s.net_id][s.layer].add(id(row))

    # As in the original sweep, try complete layers first on fixed vias.
    # Split into endpoint-connected blocks when no layer was recovered.
    priority = trials.improved_pad_nets(missing)
    order = priority + sorted(missing.difference(priority))
    parts = []
    for n in order:
        pieces = list(by_layer[n].values()) or atoms.get(n) or [all_ids[n]]
        parts.extend((n, frozenset(ids)) for ids in pieces)

    accepted = frozenset()
    attempted = set()
    winner = TrialState.capture(trials)
    gain = RetryGain(trials, priority)
    failures = skipped = 0

    def plan(ids):
        excluded, layers, blocks = set(), {}, {}
        for net in order:
            keep = ids.intersection(all_ids[net])
            if not keep:
                excluded.add(net)
            elif keep != all_ids[net]:
                complete = frozenset(k for k, v in by_layer[net].items() if v <= keep)
                if complete and set().union(*(by_layer[net][k] for k in complete)) == keep:
                    layers[net] = complete
                else:
                    blocks[net] = keep
        return excluded, layers, blocks

    prepared = {}

    def geometry(ids):
        if stop_at is not None and perf_counter() >= stop_at:
            return None
        if ids in prepared:
            prepared.pop(ids).restore(trials)
            return True
        if ids in attempted or ids == accepted:
            return None
        excluded, layers, blocks = plan(ids)
        if not layers and not blocks and frozenset(excluded) in failed:
            return None
        try:
            valid = trials.reject(excluded, layers=layers, blocks=blocks, exact=True)
        except CandidateRejected:
            valid = False
        if not valid or set(trials.outcome.stats["native_drc_rejected_nets"]) != excluded:
            attempted.add(ids)
            return False
        return True

    def prepare(ids, slot):
        if not geometry(ids):
            return None
        attempted.add(ids)
        path = boards[1].parent.parent / f"group{slot}" / boards[1].name
        path.parent.mkdir(exist_ok=True)
        for suffix in (".kicad_pro", ".kicad_dru"):
            side = boards[0].with_suffix(suffix)
            if side.exists():
                shutil.copyfile(side, path.with_suffix(suffix))
        render(boards[0], path)
        return path, TrialState.capture(trials)

    # Each worker owns a separate PCB, project and report. Never reuse
    # a directory while a speculative CLI still holds its files.
    draining = {}
    def free_slot():
        for slot, future in list(draining.items()):
            if future.done():
                future.result()
                del draining[slot]
        slot = 0
        while slot in draining:
            slot += 1
        return slot

    def check(batches):
        # KRT and pcbnew stay on the calling thread. Only detached CLI files
        # run concurrently, in distinct folders with the original project.
        nonlocal winner, accepted, failures
        pending = []
        try:
            reserved = set()
            for batch in batches:
                ids = accepted.union(*(piece for _, piece in batch))
                slot = free_slot()
                while slot in reserved or slot in draining:
                    slot += 1
                candidate = prepare(ids, slot)
                if candidate:
                    reserved.add(slot)
                    path, state = candidate
                    future = pool.submit(scan, path)
                    draining[slot] = future
                    pending.append((ids, path, state, future))
            for ids, path, state, future in pending:
                state.restore(trials)
                if not differences(future.result(), path):
                    accepted = ids
                    winner = TrialState.capture(trials)
                    failures = 0
                    return True
                failures += 1
            return False
        finally:
            winner.restore(trials)
            # A winner changes the base immediately. Let any remaining
            # independent native work finish while G5 prepares the next one.
            # Never consume its certificate for a different base.

    def assemble(batch, seed):
        # Tentative only. Keep the edits that can coexist according to G5
        # and pay for a single refill of the resulting combined proposal.
        if not batch:
            return seed
        ids = seed.union(*(piece for _, piece in batch))
        if geometry(ids):
            # Le dernier assemblage G5 validé est précisément celui que
            # grow va tenter. Son DRC natif reste intégralement à faire.
            prepared.clear()
            prepared[ids] = TrialState.capture(trials)
            return ids
        if len(batch) == 1:
            return seed
        mid = len(batch) // 2
        return assemble(batch[mid:], assemble(batch[:mid], seed))

    def grow(batch):
        # Traverse in preorder. Predict failures only until the first win.
        # Keep the stack for each such win, so later siblings are always
        # retried on the new base, never granted a sibling certificate.
        stack = [batch] if batch else []
        while stack and (stop_at is None or perf_counter() < stop_at):
            window, resume = [], {}
            while stack and len(window) < workers:
                part = stack.pop()
                target = accepted.union(*(piece for _, piece in part))
                if target <= accepted:
                    continue
                if target not in attempted and target not in resume:
                    resume[target] = stack.copy()
                    window.append(part)
                if len(part) > 1:
                    mid = len(part) // 2
                    stack.extend((part[mid:], part[:mid]))
            if window and check(window):
                stack = resume[accepted]

    workers = min(4, os.cpu_count() or 1)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        safe = [p for p in parts if not p[1] & risk]
        try:
            combined = assemble(safe, accepted)
        finally:
            winner.restore(trials)
        if combined:
            grow([p for p in safe if p[1] <= combined])
        # A failed batch does not test its individual branches. Give the
        # first sweep its own budget even if the group search failed.
        failures = 0
        # Revisit whole nets and individual parts after each gain. A sibling
        # success is only valid on its own base, never on a changed winner.
        while stop_at is None or perf_counter() < stop_at:
            pending = []
            for n in order:
                for piece in [all_ids[n], *by_layer[n].values()]:
                    if not piece <= accepted:
                        pending.append([(n, piece)])
            for n in order:
                # A single recovered branch is not a complete layer.
                if any(piece <= accepted for piece in by_layer[n].values()):
                    continue
                pending.extend([(n, part)] for part in atoms.get(n, ()) if not part <= accepted)
            unique = {}
            for batch in pending:
                ids = accepted.union(batch[0][1])
                if ids not in attempted:
                    unique.setdefault(ids, batch)
            def rank(batch):
                net, piece = batch[0]
                score = gain.rank(net, accepted, piece)
                return score[0], bool((piece - accepted) & risk), *score[1:]

            ranked = sorted(((rank(b), b) for b in unique.values()), key=lambda pair: pair[0])
            # Do not speculate on a marginal sibling beyond the limit. A
            # successful extension resets the streak and changes all gains.
            i = 0
            while i < len(ranked) and (stop_at is None or perf_counter() < stop_at):
                marginal = ranked[i][0][0]
                if marginal and failures >= MARGINAL_FAILURE_LIMIT:
                    skipped = len(ranked) - i
                    break
                # Never evaluate a marginal proposal beyond the failure cap.
                width = min(workers, MARGINAL_FAILURE_LIMIT - failures) if marginal else workers
                batch = [b for score, b in ranked[i:i+width] if score[0] == marginal]
                # Do not let speculative work mark a future superset as
                # attempted if an earlier proposal wins. Keep the original
                # pair (one after a marginal failure) for overlapping edits.
                original = 1 if marginal and failures else 2
                for j in range(original, len(batch)):
                    if any((earlier[0][1] - accepted) <= batch[j][0][1]
                           for earlier in batch[:j]):
                        batch = batch[:j]
                        break
                if check(batch):
                    break
                i += len(batch)
            if skipped or i >= len(ranked):
                break
    for future in draining.values():
        future.result()
    excluded, layers, blocks = plan(accepted)
    trials.outcome.stats.update(
        recovery_marginal_skipped=skipped,
        native_drc_readmitted_nets=sorted(initial - excluded - layers.keys() - blocks.keys()),
        native_drc_partial_layers={n: sorted(v) for n, v in layers.items()})
