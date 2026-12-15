"""Arc fitting regressions based on dimensions, independent of board names."""
import math
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

import gloss
from dgloss.arc_fit import fit
from dgloss.arc_search import candidates, reserve_selected_bends
from dgloss.branches import elementary_branch_segment_ids
from dgloss.krt_api import Segment
from dgloss.smd_metrics import _arc_spans
from dgloss.transaction import GlossOutcome
from kicad_krt_gloss import guarded_arcs, guarded_smd, selection
from kicad_krt_gloss.board_adapter import _copper_delta


def staircase(transform=lambda p: p):
    points = [0j, .4-.4j, .425-.4j, .45-.425j, .475-.425j, .5-.45j, 1-.45j]
    points = [transform(p) for p in points]
    edges = [Segment(a.real, a.imag, b.real, b.imag, .2, "B.Cu", 1)
             for a, b in zip(points, points[1:])]
    return points, edges


def board(edges):
    return NS(segments=edges, vias=[], zones=[], pads_by_net={}, nets={1: NS(name="A")},
              board_info=NS(copper_layers=["F.Cu", "B.Cu"]))


@pytest.mark.parametrize("factor", [1, -1, 1j, -1j])
@pytest.mark.parametrize("reverse", [True, False])
def test_tangent_round_trip_and_length(factor, reverse):
    points, edges = staircase(lambda p: factor * p + 18 + 5j)
    if reverse:
        points.reverse()
        edges.reverse()
    bend = fit(points, edges)
    chord = points[-2] - points[1]
    ripple = max(abs(((p - points[1]) / chord).imag) for p in points[1:-1]) * abs(chord)
    assert bend and 0 < bend.error <= min(ripple, edges[0].width / 2)
    assert bend.saved == pytest.approx(.01284008, abs=1e-6)
    chords = bend.arc.chords()
    for part in chords:
        part.uuid = "arc"
    spans = _arc_spans(chords)
    a, b, u, v, length = spans[id(chords[0])]
    assert all(spans[id(part)] is None for part in chords[1:])
    for tangent, lead in ((u, a - points[0]), (v, points[-1] - b)):
        assert abs((tangent / abs(tangent)) - (lead / abs(lead))) < 3e-5
    assert length == pytest.approx(math.pi * .29840545 / 4, abs=3e-6)


def test_wrong_shape_cannot_be_forced_into_a_circle():
    points, edges = staircase()
    points[2] += .2j
    assert fit(points, edges) is None
    assert fit(points[:5], edges[:4]) is None


def test_chains_stop_at_via_locked_track_junction_or_width_change():
    pts, edges = staircase()
    data = board(edges)

    def scan():
        return candidates(data, data, [1], [], [], math.inf)

    assert len(scan()) == 1
    assert candidates(data, data, [2], [], [], math.inf) == []
    assert candidates(data, data, [1], [1], [], math.inf) == []
    assert candidates(data, data, [1], [], [], 0.) == []
    data.vias.append(NS(x=pts[2].real, y=pts[2].imag, net_id=1, locked=False))
    assert not scan()
    data.vias.clear()
    edges[2].width = .3
    assert not scan()
    edges[2].width = .2
    edges[1].locked = True
    assert not scan()
    edges[1].locked = False
    edges.append(Segment(pts[2].real, pts[2].imag, .42, -1., .2, "B.Cu", 1))
    assert not scan()


def test_native_arc_chords_are_not_straight_replacements():
    points, edges = staircase()
    bend = fit(points, edges)
    baseline = GlossOutcome(stats=dict(after_mm=4., saved_mm=.1))
    stages, result = guarded_arcs._combine([], baseline, [bend])
    assert not baseline.input_strip_segments and baseline.stats["after_mm"] == 4.
    assert result.input_strip_segments == edges
    assert len(stages[0]["new_segments"]) == 2
    assert len(stages[0]["new_arcs"]) == 1
    expected = _copper_delta(stages, result)
    assert len(expected) == len(edges) + 3
    assert result.stats["arc_steps"] == 4
    bend.arc.mid = (1., 1.)
    assert _copper_delta(stages, result) != expected


def test_diff_pair_option_controls_arc_reservation_and_search():
    _, edges = staircase()
    data = board(edges)
    data.live_records_provider = lambda: {"protected_nets": {"A": "diff-pair"}}
    scope = dict(net_ids=[1], excluded_net_ids=[], seed_segments=[edges[2]])
    reserve_selected_bends(data, **scope)
    assert not getattr(data, "gloss_reserved_bends", None)
    assert not candidates(data, data, [1], [], [edges[2]], math.inf)
    reserve_selected_bends(data, **scope, protect_diff_pairs=False)
    assert data.gloss_reserved_bends == set(map(id, edges))
    assert candidates(data, data, [1], [], [edges[2]], math.inf, protect_diff_pairs=False)


def test_selected_bend_is_reserved_without_widening_to_another_branch():
    _, first = staircase()
    _, second = staircase(lambda p: p + 10j)
    data = board(first + second)
    reserve_selected_bends(data, net_ids=[1], excluded_net_ids=[], seed_segments=[first[2]])
    assert data.gloss_reserved_bends == set(map(id, first))
    proposals = candidates(data, data, [1], [], [first[2]], math.inf)
    assert len(proposals) == 1
    assert set(map(id, proposals[0].removed)) == data.gloss_reserved_bends


def test_native_identity_pins_only_chords_and_immediate_leads():
    points, edges = staircase()
    bend = fit(points, edges)
    pieces = bend.arc.chords()
    for s in pieces:
        s.uuid = "arc"
    extra = Segment(-1, 0, 0, 0, .2, "B.Cu", 1)
    first, last = bend.leads
    data = board([extra, first, *pieces, last])
    arc = NS(GetClass=lambda: "PCB_ARC", GetNetCode=lambda: 1,
             m_Uuid=NS(AsString=lambda: "arc"))
    selection.protect_native_arcs(NS(GetTracks=lambda: [arc]), data)
    assert data.gloss_unsafe_arc_nets == set()
    assert all(s.gloss_arc_fixed for s in [first, *pieces, last])
    assert not getattr(extra, "gloss_arc_fixed", False)
    ids, _ = elementary_branch_segment_ids(data, [extra])
    assert ids == {id(extra), id(first)}
    assert not candidates(data, data, [1], [], [], math.inf)
    missing = board([extra])
    selection.protect_native_arcs(NS(GetTracks=lambda: [arc]), missing)
    assert missing.gloss_unsafe_arc_nets == {1}


@pytest.mark.parametrize("corridor, calls", [(True, 0), (False, 1)])
def test_arc_failure_keeps_previous_certified_proposal(monkeypatch, corridor, calls):
    original = ([], GlossOutcome())
    monkeypatch.setattr(guarded_smd, "_finish_smd", Mock(return_value=original))
    monkeypatch.setattr(guarded_smd, "_after_v1", Mock(return_value=(None, [], [])))
    attempt = Mock(side_effect=ValueError("native refusal"))
    monkeypatch.setattr(guarded_arcs, "finish_arcs", attempt)
    options = NS(stay_in_corridor=corridor, budget_seconds=20)
    result = guarded_smd.finish(None, None, None, options, *original)
    assert result[1] is original[1] and result[0] is original[0]
    assert attempt.call_count == calls
