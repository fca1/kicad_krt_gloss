"""A failed batch never grants a certificate to an untested combination."""

import pytest

from dgloss import certification as checks, pipeline, recovery
from dgloss.changes import GlossChanges
from dgloss.config import GlossConfig
from dgloss.execution import GlossCancelled
from dgloss.finish_subset import NativeTrials
from dgloss.krt_api import BoardInfo, GridRouteConfig, Net, PCBData, Segment, Via
from dgloss.transaction import GlossOutcome
from kicad_krt_gloss.final_drc import _readmit


def example(nets=(1, 2, 3, 4)):
    # Replace each straight line by two exact halves on the same copper.
    original, edits = [], GlossChanges()
    for i, n in enumerate(nets):
        y = 2 + i * 2
        old = Segment(2, y, 8, y, .2, "F.Cu", n)
        original.append(old)
        edits.segments.append(dict(old=old))
        for x in (2, 5):
            edits.segments.append(dict(new=Segment(x, y, x+3, y, .2, "F.Cu", n)))
    board = PCBData(BoardInfo({}, ["F.Cu"], (0, 0, 12, 16)),
                    {n: Net(n, str(n)) for n in nets}, {}, [], original, {})
    config = GridRouteConfig(track_width=.2, clearance=.15, grid_step=.1, layers=["F.Cu"])
    return board, config, edits


def test_two_failures_recheck_entire_winner_on_original_copper():
    pcb, config, delta = example()
    seen = []

    def certify(ctx, before, changes, **kwargs):
        nets = set(recovery.by_net(changes))
        seen.append(nets)
        for n in (1, 3):
            if n in nets:
                raise checks.CopperClearanceChange(n)
        assert set(before) == nets
        return checks._certify_g5_copper(ctx, before, changes, **kwargs)

    winner, _, rejected, partial = recovery.recover(pcb, config, delta, {}, certify)
    assert rejected == {1, 3} and not partial
    assert set(recovery.by_net(winner)) == {2, 4} == seen[-1]
    assert len(pcb.segments) == 4


def test_one_bad_branch_does_not_discard_its_sibling():
    pcb, config, delta = example((1, 1))
    first, second = recovery.independent_edits(delta)
    assert len(first.segments) == len(second.segments) == 3

    def certify(ctx, before, changes, **kwargs):
        if changes.segments[0] in first.segments:
            raise checks.TopologyChange(1)
        return checks._certify_g5_copper(ctx, before, changes, **kwargs)

    winner, _, rejected, partial = recovery.recover(pcb, config, delta, {}, certify)
    assert not rejected and partial == {1}
    assert winner.segments == second.segments


def test_moved_via_binds_both_layers_and_both_positions():
    pcb, _, delta = example((1, 1))
    for row in delta.segments[3:]:
        row.get("new", row.get("old")).layer = "B.Cu"
    delta.vias.append(dict(old=Via(2, 2, .6, .3, ["F.Cu", "B.Cu"], 1),
                           new=Via(2, 4, .6, .3, ["F.Cu", "B.Cu"], 1)))
    assert len(recovery.independent_edits(delta)) == 1


@pytest.mark.parametrize("error", [RuntimeError, GlossCancelled])
def test_unexpected_error_and_cancellation_propagate(error):
    pcb, config, delta = example()
    def fail(*args, **kwargs):
        raise error()
    with pytest.raises(error):
        recovery.recover(pcb, config, delta, {}, fail)
    assert len(pcb.segments) == 4


def test_expired_search_recovers_only_a_validated_subset(monkeypatch):
    pcb, config, delta = example((1, 2))
    original = list(pcb.segments)
    results = []
    def fail(results, context, *args, **kwargs):
        context.apply_replacement(*recovery.objects(delta))
        results.append(dict(track_gloss_changes=delta.as_dict()))
        raise checks.CopperClearanceChange(1)

    monkeypatch.setattr(pipeline, "_run_optimization_pass", fail)
    result = pipeline.run_final_gloss(results, pcb, config, GlossConfig(budget_seconds=0))
    assert result.stats["g5_valid"], result.stats
    assert result.stats["g5_rejected_nets"] == [1]
    assert original[0] in pcb.segments and original[1] not in pcb.segments
    assert result.input_strip_segments == [original[1]]
    assert len(results) == 1 and len(results[0]["new_segments"]) == 2


def test_native_failed_branch_does_not_overwrite_winning_certificate():
    pcb, config, delta = example((1, 1, 1))
    outcome = GlossOutcome(visual_changes=delta.as_dict(), stats={"before_mm": 18})
    trials = NativeTrials(pcb, config, [], outcome)
    assert trials.reject({1})
    seen = []
    def verify(excluded, layers, blocks=None):
        if not blocks:
            return False
        assert trials.reject(excluded, layers=layers, blocks=blocks)
        seen.append([s.start_y for s in outcome.input_strip_segments])
        outcome._drc_board = tuple(seen[-1])
        return seen[-1] == [2]
    _readmit(trials, verify)
    assert seen == [[2], [2, 4], [2, 6]]
    assert outcome._drc_board == (2,)
    assert outcome.stats["partial_nets"] == [1]
    assert outcome.input_strip_segments == [pcb.segments[0]]
    assert not outcome.stats["native_drc_rejected_nets"]
