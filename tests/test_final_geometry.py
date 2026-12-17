"""Contrôles du cuivre final, avec KRT et sans écriture sur la carte active."""
from contextlib import nullcontext
from copy import copy
from math import inf
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_finish_v2 import connector
from test_gloss_v341 import board, staircase
from dgloss.arc_search import candidates
from dgloss.config import GlossConfig
from dgloss.krt_api import Segment
from dgloss.transaction import GlossOutcome
from kicad_krt_gloss import convergence, final_geometry, guarded_arcs, guarded_smd


def test_new_staircase_inherits_only_the_selected_branch():
    _, original = staircase()
    _, other = staircase(lambda p: p + 10j)
    initial = board(original + other)
    generated = [copy(s) for s in original]
    data = board(generated + other)

    def scan(**kwargs):
        return candidates(data, initial, [1], [], [original[1]], inf, **kwargs)

    assert not scan()
    assert not scan(generated=generated, layers=["F.Cu"])
    bends = scan(generated=generated)
    assert len(bends) == 1
    assert set(map(id, bends[0].removed)) == set(map(id, generated))
    for flag in ("gloss_arc_fixed", "locked", "graphic", "held_by"):
        setattr(generated[2], flag, True)
        assert not scan(generated=generated)
        setattr(generated[2], flag, False)


def test_arc_consumes_generated_leg_once():
    _, edges = staircase()
    initial = board(edges)
    leg = copy(edges[1])
    stages, base = final_geometry.compose([], GlossOutcome(), [], [edges[1]], [leg], "SMD")
    data, generated, _ = guarded_smd._after_v1(initial, base)
    bends = candidates(data, initial, [1], [], [], inf, generated=generated)
    assert len(bends) == 1
    result, final = guarded_arcs._combine(stages, base, bends, generated)
    assert stages[0]["new_segments"] == [leg]
    assert not result[0]["new_segments"]
    assert len(result[1]["new_arcs"]) == 1 and len(result[1]["new_segments"]) == 2
    assert len(final.input_strip_segments) == len(edges)
    assert set(map(id, final.input_strip_segments)) == set(map(id, edges))
    assert all(r.get("new") is not leg for r in final.visual_changes["segments"])


@pytest.mark.parametrize("reason", ["native_arc", "rejected", "other_branch", "expired"])
def test_exact_merge_respects_immutable_copper(monkeypatch, reason):
    initial, config = connector(fragmented=True)
    base = GlossOutcome()
    scope = dict(net_ids=[1], deadline=inf)
    if reason == "native_arc":
        initial.gloss_native_arc_ids = {"arc"}
        initial.segments[0].gloss_arc_fixed = True
    elif reason == "rejected":
        base.stats["native_drc_rejected_nets"] = [1]
    elif reason == "other_branch":
        other = Segment(2, 8, 3, 8, .2, "F.Cu", 1)
        initial.segments.append(other)
        scope["seed_segments"] = [other]
    else:
        scope["deadline"] = 0.
    render = Mock()
    monkeypatch.setattr(final_geometry, "detached_finish", render)
    _, out = final_geometry.finish_geometry(
        object(), initial, config, GlossConfig(stay_in_corridor=True), [], base, **scope)
    render.assert_not_called()
    assert out is base
    assert len(initial.segments) == 3 + (reason == "other_branch")


@pytest.mark.parametrize("refusal", ["merge", "arc", "corridor"])
def test_collinear_pad_entry_after_smd_with_independent_fallbacks(monkeypatch, refusal):
    initial, config = connector()
    original = Segment(4, 2.4, 7.6, 6, .2, "F.Cu", 1)
    stub = Segment(7.6, 6, 8, 6, .2, "F.Cu", 1)
    initial.segments = [original, stub]
    leg = Segment(4, 6, 7.6, 6, .2, "F.Cu", 1)
    stages, base = final_geometry.compose([], GlossOutcome(), [], [original], [leg], "SMD")
    monkeypatch.setattr(final_geometry, "detached_finish", lambda *a: nullcontext((1, 2, 3)))
    certify = Mock(return_value=1., side_effect=ValueError("DRC") if refusal == "merge" else None)
    monkeypatch.setattr(final_geometry, "certify_finish", certify)
    attempt = Mock(side_effect=ValueError("DRC"))
    monkeypatch.setattr(guarded_arcs, "finish_arcs", attempt)
    options = GlossConfig(stay_in_corridor=refusal == "corridor")
    rows, out = final_geometry.finish_geometry(
        object(), initial, config, options, stages, base, deadline=inf, net_ids=[1])
    certify.assert_called_once()
    assert attempt.call_count == (refusal != "corridor")
    assert stages[0]["new_segments"] == [leg] and base.input_strip_segments == [original]
    if refusal == "merge":
        assert rows is stages and out is base
        assert len(attempt.call_args.args[2].segments) == 2
    else:
        assert out.stats["final_merged"] == 1
        assert out.input_strip_segments == [original, stub]
        assert not rows[0]["new_segments"]
        merged, = rows[1]["new_segments"]
        assert {merged.start_x, merged.end_x} == {4, 8}
        assert merged.start_y == merged.end_y == 6
        if refusal == "arc":
            assert len(attempt.call_args.args[2].segments) == 1


@pytest.mark.parametrize("center", [True, False])
def test_one_final_pass_after_last_track_change(monkeypatch, center):
    order = []

    def step(name):
        def run(board, initial, config, options, rows, out, *args, **kw):
            if name == "smd":
                assert kw["defer_geometry"]
            order.append(name)
            return rows, out
        return run

    monkeypatch.setattr(convergence, "finish", step("smd"))
    monkeypatch.setattr(convergence, "_last_center", step("center"))
    monkeypatch.setattr(convergence, "finish_geometry", step("final"))
    adapter = SimpleNamespace(changed_nets=lambda *args: set())
    convergence.complete(adapter, object(), None, None, GlossConfig(center_tracks=center),
                         [], GlossOutcome(stats=dict(before_mm=1.)), {}, 0, inf)
    assert order == (["smd", "center", "final"] if center else ["smd", "final"])


def test_prepared_merge_is_consumed_only_by_its_unchanged_parent(monkeypatch):
    initial, config = connector(fragmented=True)
    options = GlossConfig(stay_in_corridor=True)
    base = GlossOutcome()
    scope = dict(net_ids=[1], excluded_net_ids=set(), seed_segments=[])
    plan = Mock(wraps=final_geometry._plan_merge)
    monkeypatch.setattr(final_geometry, "_plan_merge", plan)
    monkeypatch.setattr(final_geometry, "detached_finish", lambda *a: nullcontext((1, 2, 3)))
    check = Mock(return_value=4.)
    monkeypatch.setattr(final_geometry, "certify_finish", check)
    final_geometry.prepare_merge(initial, config, options, base, **scope)
    check.assert_not_called()
    assert base._prepared_merge[0] == 1
    _, centered = final_geometry.compose([], base, [], [initial.segments[0]], [], "Center")
    assert not hasattr(centered, "_prepared_merge")
    base.stats.update(native_drc_ms=3.)
    _, out = final_geometry.finish_geometry(
        object(), initial, config, options, [], base, deadline=inf, **scope)
    assert out.stats["final_merged"] == 1 and out.stats["native_drc_ms"] == 7.
    assert not hasattr(base, "_prepared_merge")
    plan.assert_called_once()
    check.assert_called_once()


def test_final_merge_rechecks_via_dependencies_and_branch_scope():
    from dgloss.krt_api import merge_collinear_segments
    from dgloss.krt_merge import merge_in_scope, pending_merge_nets

    pcb, _ = connector(fragmented=True)
    pcb.vias = [SimpleNamespace(net_id=1, x=3, y=2)]
    other = Segment(10, 8, 11, 8, .2, "F.Cu", 2)
    pcb.segments.append(other)
    ctx = SimpleNamespace(pcb_data=pcb, branch_scoped=True,
                          editable_segment_ids=set(map(id, pcb.segments)))
    assert not merge_in_scope([], ctx, [1, 2], merge_collinear_segments, remember=True)[0]
    checked = ctx._merge_checked
    assert pending_merge_nets(ctx, [1, 2, 3], checked) == [3]
    pcb.vias[0].x += .1
    assert pending_merge_nets(ctx, [1, 2], checked) == [1]
    ctx.editable_segment_ids.remove(id(other))
    assert pending_merge_nets(ctx, [1, 2], checked) == [1, 2]
    ctx.editable_segment_ids.add(id(other))
    other.start_x += .000001
    assert pending_merge_nets(ctx, [1, 2], checked) == [1, 2]


def test_final_merge_does_not_skip_net_after_merge():
    from dgloss.krt_api import merge_collinear_segments
    from dgloss.krt_merge import merge_in_scope, pending_merge_nets

    pcb, _ = connector(fragmented=True)
    ctx = SimpleNamespace(pcb_data=pcb, branch_scoped=False, apply_replacement=Mock())
    assert merge_in_scope([], ctx, [1], merge_collinear_segments, remember=True)[0] == 1
    assert pending_merge_nets(ctx, [1], ctx._merge_checked) == [1]
