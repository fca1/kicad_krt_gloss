"""Recover only independently certified pieces of a failed copper proposal."""

from collections import defaultdict
from copy import copy

from .certification import CandidateRejected, _g5_grade, _validate_final
from .changes import GlossChanges
from .context import build_gloss_context
from .krt_api import calculate_route_length
from .zone_models import reset_copper_models


def net_of(row):
    return row.get("new", row.get("old")).net_id


def by_net(delta):
    edits = defaultdict(GlossChanges)
    for row in delta.segments:
        edits[net_of(row)].segments.append(row)
    for row in delta.vias:
        edits[net_of(row)].vias.append(row)
    return dict(edits)


def independent_edits(delta):
    """Keep both sides of each connected rewrite together, including moved vias.

    Endpoints are exact coordinates of the existing objects. A shared point
    binds the edits conservatively even at a junction. Never split a pure
    removal from a replacement with no common endpoint.
    """
    # Layer transfers stay atomic even when a later merge hides a boundary.
    if any("new" not in row for row in delta.vias):
        return [delta]
    rows = delta.segments + delta.vias
    owners = defaultdict(list)
    points = []
    for index, row in enumerate(rows):
        anchors = set()
        for key in ("old", "new"):
            item = row.get(key)
            if item is None:
                continue
            if index < len(delta.segments):
                anchors.update(((item.start_x, item.start_y), (item.end_x, item.end_y)))
            else:
                anchors.add((item.x, item.y))
        points.append(anchors)
        for anchor in anchors:
            owners[anchor].append(index)
    seen = set()
    parts = []
    for first in range(len(rows)):
        if first in seen:
            continue
        pending = [first]
        part = GlossChanges()
        while pending:
            index = pending.pop()
            if index in seen:
                continue
            seen.add(index)
            bucket = part.segments if index < len(delta.segments) else part.vias
            bucket.append(rows[index])
            for point in points[index]:
                pending.extend(owners.pop(point, ()))
        if not all(any(key in row for row in part.segments) for key in ("old", "new")):
            return [delta]
        parts.append(part)
    return parts


def combined(parts):
    delta = GlossChanges()
    for part in parts:
        delta.segments.extend(part.segments)
        delta.vias.extend(part.vias)
    return delta


def objects(delta):
    return ([r["old"] for r in delta.segments if "old" in r],
            [r["new"] for r in delta.segments if "new" in r],
            [r["old"] for r in delta.vias], [r["new"] for r in delta.vias if "new" in r])


def recover(initial, config, proposal, metrics, certify, *, suspect=None):
    """Bisect rejected batches, then test independent rewrites of a single net.

    All trials start from the immutable input. The winner covers the complete
    retained set, never a union of certificates issued on different boards.
    """
    edits = by_net(proposal)
    if not edits:
        return None
    original = copy(initial)
    original._gloss_views = original._foreign_seg_arr_cache = None
    original._plane_fill_models = {}
    original._gloss_reference_grades = {}
    baseline = {}
    length = calculate_route_length(initial.segments)
    zones = {z.net_id for z in initial.zones if z.net_id}
    accepted = []
    winner = None
    partial = set()

    def attempt(batch, split=False):
        nonlocal winner
        parts = accepted + batch
        delta = combined(parts)
        if (len(delta.segments) == len(proposal.segments)
                and len(delta.vias) == len(proposal.vias)):
            # Full set already failed. Split the pending part without retesting it.
            if len(batch) > 1:
                mid = len(batch) // 2
                attempt(batch[:mid], split)
                attempt(batch[mid:], split)
            elif not split:
                blocks = independent_edits(batch[0])
                if len(blocks) > 1:
                    attempt(blocks, True)
            return
        nets = {net_of(r) for r in delta.segments + delta.vias}
        removed, added, old_vias, new_vias = objects(delta)
        trial = copy(original)
        trial._plane_fill_models = {}
        trial._gloss_reference_grades = {}
        context = build_gloss_context(trial, config, nets)
        context.apply_replacement(removed, added, old_vias, new_vias)
        # Partial edits cannot inherit an extension allowance from a different
        # part of the net. Only complete, original net proposals carry credit.
        credit = sum(metrics.get(net, (0, 0))[1] for net in nets
                     if any(part is edits[net] for part in parts))
        try:
            for n in nets | zones:
                if n not in baseline:
                    baseline[n] = _g5_grade(original, n)
            before = {n: baseline[n] for n in nets | zones}
            _validate_final(context, before, length + credit, delta, grade=_g5_grade)
            with context.clearance_adapter.stable_copper():
                certificate = certify(context, before, delta, grade=_g5_grade)
        except CandidateRejected:
            pass
        else:
            accepted.extend(batch)
            winner = delta, certificate
            if split:
                partial.update(net_of(r) for part in batch for r in part.segments)
            return
        finally:
            reset_copper_models(trial)
        if len(batch) > 1:
            mid = len(batch) // 2
            attempt(batch[:mid], split)
            attempt(batch[mid:], split)
        elif not split:
            blocks = independent_edits(batch[0])
            if len(blocks) > 1:
                mid = len(blocks) // 2
                attempt(blocks[:mid], True)
                attempt(blocks[mid:], True)

    try:
        # Never retry the identical failed proposal as a way to waive a check.
        if len(edits) > 1:
            pending = list(edits)
            if suspect in edits:
                pending.remove(suspect)
                pending.append(suspect)
                mid = len(pending) - 1
            else:
                mid = len(pending) // 2
            attempt([edits[n] for n in pending[:mid]])
            attempt([edits[n] for n in pending[mid:]])
        else:
            blocks = independent_edits(next(iter(edits.values())))
            if len(blocks) > 1:
                mid = len(blocks) // 2
                attempt(blocks[:mid], True)
                attempt(blocks[mid:], True)
        if winner is None:
            return None
        delta, certificate = winner
        rejected = set(edits) - set(by_net(delta))
        return delta, certificate, rejected, partial
    finally:
        reset_copper_models(original)


def recover_pass(pcb, config, proposal, delta, results, metrics, scope, suspect):
    """Build a normal native transaction only from a certified partial result."""
    from .changes import release_result_custody
    from .certification import _certify_g5_copper
    from .transaction import GlossOutcome

    # A moved via must have a complete chain to its original object.
    _, _, old, new = objects(delta)
    if ({id(v) for v in pcb.vias} - {id(v) for v in old} !=
            {id(v) for v in proposal.vias} - {id(v) for v in new}):
        return None
    if not set(by_net(delta)).issubset(scope):
        return None
    winner = recover(pcb, config, delta, metrics, _certify_g5_copper, suspect=suspect)
    if not winner:
        return None
    retained, certificate, rejected, partial = winner
    removed, added, old, new = objects(retained)
    changed = set(by_net(retained))
    before = calculate_route_length([s for s in pcb.segments if s.net_id in scope])
    saved = calculate_route_length(removed) - calculate_route_length(added)
    kept = {n: v for n, v in metrics.items() if n in changed - partial}
    stats = dict(g5_valid=True, g5_rejected_nets=sorted(rejected),
                 partial_nets=sorted(partial), nets_changed=len(changed),
                 nets_in_scope=len(scope), nets_processed=len(scope),
                 before_mm=before, after_mm=before - saved, saved_mm=saved,
                 post_krt_saved_mm=saved, krt_after_mm=before,
                 g5_segments_certified=certificate["segments_certified"],
                 g5_vias_certified=certificate["vias_certified"],
                 segments_removed=len(removed), segments_added=len(added),
                 segment_changes=len(retained.segments), via_changes=len(old), vias_removed=len(old)-len(new),
                 vias_moved=len(new), finish_by_net=kept,
                 pad_entries_aligned=sum(v[0] for v in kept.values()),
                 permitted_extension_mm=sum(v[1] for v in kept.values()))
    context = build_gloss_context(pcb, config, scope)
    context.apply_replacement(removed, added, old, new)
    strips, via_strips = release_result_custody(results, removed, old)
    results.append(dict(new_segments=added, new_vias=new, cleanup="track_gloss_final",
                        track_gloss_changes=retained.as_dict()))
    return GlossOutcome(strips, via_strips, retained.as_dict(), retained.as_dict(), stats)
