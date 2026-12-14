"""Branch-selected foreign copper must preserve a zone's terminals."""
from copy import copy
from math import inf
from types import SimpleNamespace as NS

import pytest
import gloss
from dgloss import certification, pipeline
from dgloss.krt_api import Segment
from dgloss.topology import ZoneGuard


def grade(split=False):
    return dict(graph=dict(pad_index_repr={0: 0, 1: 1}, zone_index_repr={0: 2},
                           edges=[(0, 2)] if split else [(0, 2), (1, 2)]),
                connected=not split, num_components=1 + int(split))


def board(y):
    return NS(segments=[Segment(0, y, 1, y, .2, "F.Cu", net)
                        for net in (1, 4, 6, 8)],
              vias=[], zones=[NS(net_id=2)], nets={2: NS(name="GND")},
              pads_by_net={2: [NS(component_ref="J1", pad_number="1"),
                               NS(component_ref="J5", pad_number="2")]})


def check(pcb, after):
    certification._validate_final(NS(pcb_data=pcb), {2: grade()}, 4,
                                  NS(segments=[]), grade=lambda *_: after)


def test_disconnected_terminal_is_named_and_rejected():
    with pytest.raises(certification.ConnectivityRegression) as caught:
        check(board(0), grade(True))
    assert str(caught.value) == "G3.5 · GND · pastille isolée J5.2"


@pytest.mark.parametrize("change", [dict(connected=False), dict(num_components=2),
                                    dict(disconnected_pads=[1]),
                                    dict(graph=grade(True)["graph"])])
def test_each_independent_regression_still_blocks(change):
    with pytest.raises(certification.ConnectivityRegression):
        check(board(0), dict(grade(), **change))


def test_zone_search_targets_foreign_copper_and_never_approves_a_trial(monkeypatch):
    initial, proposed = board(0), board(1)

    def evaluate(pcb, net):
        assert net == 2
        return grade(any(t.net_id == 6 and t.start_y == 1 for t in pcb.segments))

    monkeypatch.setattr(pipeline, "_grade", evaluate)
    monkeypatch.setattr(certification, "_g5_grade", evaluate)
    failure = certification.ConnectivityRegression(initial, 2, grade(), grade(True))
    culprit = pipeline._zone_candidate(initial, proposed, failure, inf)
    assert culprit == 6
    assert pipeline._zone_candidate(initial, proposed, failure, 0) is None
    assert pipeline._zone_candidate(initial, copy(initial), failure, inf) is None
    guard = ZoneGuard(initial, 2, culprit)
    assert not guard.allows(initial, 6, [proposed.segments[2]], [])
    assert guard.allows(initial, 6, [initial.segments[2]], [])
    assert guard.allows(initial, 4, [proposed.segments[1]], [])
    assert all(t.start_y == 0 for t in initial.segments)
    assert all(t.start_y == 1 for t in proposed.segments)
    with pytest.raises(certification.ConnectivityRegression):
        check(proposed, evaluate(proposed, 2))



@pytest.mark.parametrize("zone, budget, attempts", [(True, 20, 2), (False, 20, 1),
                                                    (True, 0, 1)])
def test_retry_rolls_back_and_never_ignores_a_second_failure(
        monkeypatch, zone, budget, attempts):
    from dgloss.config import GlossConfig

    pcb = board(0)
    pcb.nets[6] = NS(name="JTAG_TCK2")
    if not zone:
        pcb.zones = []
    original = list(pcb.segments)
    baseline = [dict(new_segments=list(original), new_vias=[])]
    deadlines = []

    def make_context(pcb, config, **kwargs):
        return NS(pcb_data=pcb, clearance_adapter=None, branch_scoped=True,
                  only_arc_limits=False, net_ids=kwargs["net_ids"])

    def fail(results, context, selected, nets, deadline, **kwargs):
        assert pcb.segments == original and len(results) == 1
        assert results[0]["new_segments"] == original
        if deadlines:
            assert context.zone_guard.watched_net == 6
        deadlines.append(deadline)
        pcb.segments = [board(1).segments[2] if t.net_id == 6 else t for t in original]
        results[0]["new_segments"].clear()
        results.append({})
        raise certification.ConnectivityRegression(pcb, 2, grade(), grade(True))

    monkeypatch.setattr(pipeline, "build_gloss_context", make_context)
    monkeypatch.setattr(pipeline, "ThermalContacts", lambda *_: None)
    monkeypatch.setattr(pipeline, "_grade", lambda *_: grade())
    monkeypatch.setattr(certification, "_g5_grade", lambda *_: grade())
    monkeypatch.setattr(pipeline, "_run_optimization_pass", fail)
    result = pipeline.run_post_smooth_gloss(
        baseline, pcb, NS(), GlossConfig(budget_seconds=budget),
        _resolved_scope=([2, 6], set(), {}),
        _editable_segment_ids=set(map(id, original)))
    assert not result.stats["g5_valid"]
    assert "GND · pastille isolée J5.2" in result.stats["error"]
    assert len(deadlines) == attempts and len(set(deadlines)) == 1
    assert pcb.segments == original
    assert baseline == [dict(new_segments=original, new_vias=[])]


def test_two_zone_conflicts_share_deadline_and_preserve_both_guards(monkeypatch):
    from dgloss.config import GlossConfig

    pcb = board(0)
    pcb.zones.append(NS(net_id=3))
    pcb.nets.update({n: NS(name=f"N{n}") for n in (3, 6, 8)})
    original = list(pcb.segments)
    seen = []

    def make_context(pcb, config, **kwargs):
        return NS(pcb_data=pcb, clearance_adapter=None, branch_scoped=True,
                  only_arc_limits=False, net_ids=kwargs["net_ids"])

    def conflict(results, context, selected, nets, deadline, **kwargs):
        assert pcb.segments == original
        if seen:
            guard = context.zone_guard
            assert (guard.zone, guard.watched_net) == seen[-1][:2]
            assert [(g.zone, g.watched_net) for g in guard.previous] == [
                row[:2] for row in seen[:-1]]
        zone, net = (2, 6) if not seen else (3, 8)
        seen.append((zone, net, deadline))
        pcb.segments = [s if s.net_id != net else Segment(
            0, 1, 1, 1, .2, "F.Cu", net) for s in original]
        raise certification.ConnectivityRegression(pcb, zone, grade(), grade(True))

    monkeypatch.setattr(pipeline, "build_gloss_context", make_context)
    monkeypatch.setattr(pipeline, "ThermalContacts", lambda *_: None)
    monkeypatch.setattr(pipeline, "_grade", lambda *_: grade())
    monkeypatch.setattr(certification, "_g5_grade", lambda *_: grade())
    monkeypatch.setattr(pipeline, "_run_optimization_pass", conflict)
    result = pipeline.run_post_smooth_gloss(
        [], pcb, NS(), GlossConfig(), _resolved_scope=([2, 3, 6, 8], set(), {}),
        _editable_segment_ids=set(map(id, original)))
    assert not result.stats["g5_valid"]
    assert [r[:2] for r in seen] == [(2, 6), (3, 8), (3, 8)]
    assert len({r[2] for r in seen}) == 1
    assert pcb.segments == original
