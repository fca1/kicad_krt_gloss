"""Removal must be provable on the original physical connections."""
from copy import copy
from math import inf
import pytest
from test_progressive_via import (example, _pad, Segment, Via, Net, build_gloss_context,
                                  GlossConfig, run_final_gloss)
from dgloss.via_reduction import reduce_vias
from dgloss.recovery import independent_edits, objects
from dgloss.changes import GlossChanges
from dgloss.pipeline import ThermalContacts
from dgloss.finish_subset import retain_certified_nets


def board(pair=True, transform=lambda x, y: (x, y)):
    pcb, cfg = example()
    a, v, w, b = [transform(x, 5.) for x in (2., 4., 7., 9.)]
    pcb.segments = [Segment(*a, *v, .2, "F.Cu", 1),
                    Segment(*v, *w, .2, "B.Cu", 1)]
    pcb.vias = [Via(*v, .5, .2, ["F.Cu", "B.Cu"], 1)]
    if pair:
        pcb.segments.append(Segment(*w, *b, .2, "F.Cu", 1))
        pcb.vias.append(Via(*w, .5, .2, ["F.Cu", "B.Cu"], 1))
        end = _pad("B", *b, 1)
    else:
        end = _pad("B", *w, 1, "*.Cu", size=1.)
        end.pad_type = "thru_hole"
        end.drill = .4
    pcb.pads_by_net = {1: [_pad("A", *a, 1), end]}
    return pcb, cfg


def apply(pcb, cfg, ids=None, deadline=inf, **kw):
    ctx = build_gloss_context(pcb, cfg, [1], editable_segment_ids=ids)
    ctx.thermal_contacts = ThermalContacts(pcb, ctx.clearance_adapter)
    return reduce_vias(ctx, [], GlossConfig(**kw), [1], deadline)


@pytest.mark.parametrize("xy", [lambda x,y:(x,y), lambda x,y:(-y,x), lambda x,y:(x-y,x+y)])
def test_certified_removal_and_custody(xy):
    pcb, cfg = board(False, xy)
    before = copy(pcb)
    results = []
    out = run_final_gloss(results, pcb, cfg, GlossConfig(budget_seconds=2), net_ids=[1])
    assert out.stats["g5_valid"]
    assert out.stats["vias_removed"] == len(before.vias)
    assert out.stats["vias_moved"] == 0
    assert not pcb.vias and len(pcb.segments) == 1
    assert out.input_strip_vias == before.vias
    assert all(not row["new_vias"] for row in results)
    delta = GlossChanges(**out.changes)
    assert {r["stage"] for r in delta.vias} == {"3B"}
    assert independent_edits(delta) == [delta]
    assert objects(delta)[3] == []
    assert not retain_certified_nets(before, cfg, results, out, set(), blocks={1:set()})
    assert retain_certified_nets(before, cfg, results, out, {1})
    assert not out.input_strip_vias and not out.stats["vias_removed"]


@pytest.mark.parametrize("guard", ["corridor", "off", "deadline", "selection", "free",
    "locked", "blind", "sense", "held_by", "width", "branch", "stack", "across",
    "obstacle", "fixed", "extra_pad", "mid_pad"])
def test_protected_pth(guard):
    pcb, cfg = board(False)
    kw = {}
    if guard == "corridor": kw["stay_in_corridor"] = True
    if guard == "off": kw["move_vias"] = False
    if guard == "deadline": kw["deadline"] = 0
    if guard == "selection": kw["ids"] = {id(s) for s in pcb.segments[:1]}
    if guard in ("locked","free","sense","held_by"): setattr(pcb.vias[0], guard, True)
    if guard == "blind": pcb.vias[0].via_type = "blind"
    if guard == "width": pcb.segments[0].width = .3
    if guard == "fixed": pcb.segments[-1].locked = True
    if guard == "branch": pcb.segments.append(Segment(4,5,4,7,.2,"F.Cu",1))
    if guard == "stack": pcb.vias.append(copy(pcb.vias[0]))
    if guard == "across": pcb.segments.append(Segment(4,3,4,7,.2,"B.Cu",1))
    if guard == "obstacle":
        pcb.nets[2] = Net(2, "OTHER")
        pcb.segments.append(Segment(5,3,5,7,.2,"F.Cu",2))
    if guard == "extra_pad": pcb.pads_by_net[1].append(_pad("C",4,5,1))
    if guard == "mid_pad": pcb.pads_by_net[1].append(_pad("C",5,5,1,"B.Cu"))
    original = pcb.segments, pcb.vias
    assert not apply(pcb,cfg,**kw)
    assert pcb.segments is original[0] and pcb.vias is original[1]


@pytest.mark.parametrize("guard", ["smd","np_thru_hole","undrilled","offset","layer"])
def test_pad_needs_actual_plated_terminal(guard):
    pcb, cfg = board(False)
    pad = pcb.pads_by_net[1][-1]
    if guard in ("smd", "np_thru_hole"): pad.pad_type = guard
    if guard == "undrilled": pad.drill = 0
    if guard == "offset": pad.global_x += .01
    if guard == "layer": pad.layers = ["B.Cu"]
    assert not apply(pcb,cfg)


def test_original_identity_after_two_moves_then_removal():
    from dataclasses import replace
    from dgloss.outcome_geometry import _final_visual_changes
    from kicad_krt_gloss.guarded_smd import _after_v1
    from types import SimpleNamespace
    pcb, _ = board(False)
    initial = copy(pcb)
    via, = pcb.vias
    mid, last = replace(via, x=5.), replace(via, x=6.)
    history = GlossChanges(vias=[dict(old=via,new=mid), dict(old=mid,new=last),
                                dict(old=last,stage="3B")])
    pcb.vias = []
    delta = _final_visual_changes(initial.segments, initial.vias, pcb, history)
    assert delta.vias == [dict(old=via,stage="3B")]
    view, _, _ = _after_v1(initial, SimpleNamespace(visual_changes=delta.as_dict()))
    assert not view.vias and initial.vias == [via]


def test_pair_is_never_removed():
    pcb, cfg = board()
    assert not apply(pcb, cfg)
    out = run_final_gloss([], pcb, cfg, GlossConfig(budget_seconds=2), net_ids=[1])
    assert len(pcb.vias) == 2
    assert out.stats["vias_removed"] == 0


def test_partial_pth_cannot_be_removed_by_native_trial():
    pcb, cfg = board(False)
    before = copy(pcb)
    results = []
    out = run_final_gloss(results, pcb, cfg, GlossConfig(budget_seconds=2), net_ids=[1])
    assert not retain_certified_nets(before, cfg, results, out, set(), layers={1:{"F.Cu"}})
    assert len(out.input_strip_vias) == 1


def test_cli_deletes_only_the_certified_via(tmp_path):
    from kicad_krt_gloss.file_finish import render
    from kicad_krt_gloss.debug_overlay import overlay_lines
    from types import SimpleNamespace
    pcb, _ = board()
    old = pcb.vias[0]
    old.uuid = "aaa"
    delta = GlossChanges(vias=[dict(old=old,stage="3B")])
    output = SimpleNamespace(input_strip_segments=[], changes=delta.as_dict())
    source, target = tmp_path / "input", tmp_path / "output"
    source.write_text('(kicad_pcb (via (at 4 5) (uuid "aaa")) (via (at 7 5) (uuid "bbb")))')
    render(source, target, pcb, output)
    assert target.read_text().strip() == '(kicad_pcb  (via (at 7 5) (uuid "bbb")))'
    assert len(list(overlay_lines(delta.as_dict()))) == 10


@pytest.mark.parametrize("stage", [None, "3A"])
def test_g5_rejects_an_unmarked_deletion(stage):
    from dgloss.certification import CandidateRejected
    from dgloss.pipeline import _certify_g5_copper, _grade
    pcb, cfg = board(False)
    grade = _grade(pcb, 1)
    delta = apply(pcb, cfg)
    ctx = build_gloss_context(pcb, cfg, [1])
    _certify_g5_copper(ctx, {1: grade}, delta)
    delta.vias[0]["stage"] = stage
    with pytest.raises(CandidateRejected, match="unverified via removal"):
        _certify_g5_copper(ctx, {1: grade}, delta)


def test_same_net_contact_without_axis_crossing_is_preserved():
    pcb, cfg = board(False)
    pcb.segments.append(Segment(5,5.15,6,5.15,.2,"B.Cu",1))
    assert not apply(pcb,cfg)


def test_same_net_zone_prevents_removal():
    from types import SimpleNamespace
    pcb, cfg = board(False)
    ctx = build_gloss_context(pcb, cfg, [1])
    pcb.zones = [SimpleNamespace(net_id=1)]
    assert not reduce_vias(ctx, [], GlossConfig(), [1], inf)


def test_multiple_segments_on_intermediate_layer():
    pcb, cfg = board(False)
    pcb.segments[1:2] = [Segment(4,5,5,6,.2,"B.Cu",1),
                         Segment(5,6,6,6,.2,"B.Cu",1),
                         Segment(6,6,7,5,.2,"B.Cu",1)]
    delta = apply(pcb,cfg)
    assert len(delta.vias) == 1 and not pcb.vias
    assert len(pcb.segments) == 1 and pcb.segments[0].layer == "F.Cu"


@pytest.mark.parametrize("decision", ["better", "worse", "rejected"])
def test_restore_prior_route_requires_fresh_certificate(monkeypatch, decision):
    from kicad_krt_gloss import board_adapter
    from dgloss.transaction import GlossOutcome
    from dgloss import finish_subset
    pcb, cfg = board(False)
    initial = copy(pcb)
    prior = run_final_gloss([], pcb, cfg, GlossConfig(budget_seconds=2), net_ids=[1])
    winner = GlossOutcome(stats=dict(saved_mm=-1 if decision=="better" else 1,
                                     segments_removed=0, segments_added=0, native_drc_ms=2))
    winner._drc_board = "first"
    stages = []
    calls = []
    certify = finish_subset._certify_g5_copper

    def g5(*args, **kwargs):
        calls.append("G5")
        return certify(*args, **kwargs)

    def verify(board, original, config, results, outcome):
        calls.append("native")
        assert not hasattr(outcome, "_drc_board")
        assert not hasattr(outcome, "_before_transfers")
        if decision == "rejected":
            raise ValueError("refused")
        outcome._drc_board = "second"
        outcome.stats["native_drc_ms"] = 3

    monkeypatch.setattr(finish_subset, "_certify_g5_copper", g5)
    monkeypatch.setattr(board_adapter, "check_board", verify)
    board_adapter._retry_before_transfers(None, initial, cfg, stages, winner,
                                           prior.changes, dict(prior.stats))
    assert calls == ["G5", "native"]
    assert bool(stages) == (decision == "better")
    assert winner._drc_board == ("second" if decision == "better" else "first")
