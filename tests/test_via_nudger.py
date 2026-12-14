"""G3.4 on real KRT geometry with controlled exclusions of via destinations."""
from math import dist
import pytest

from test_progressive_via import example, build_gloss_context, MotionCertificate
from dgloss.via_mobile import move_mobile_vias, refine_mobile_vias
from dgloss.pipeline import _grade, _certify_g5_copper
from dgloss.krt_api import Segment, calculate_route_length
from dgloss.physical import ends
from dgloss.route_geometry import _octolinear_points


def setup_case(transform=lambda x, y: (x, y), corridor=True):
    pcb, cfg = example(points=((8., 5.), (8., 1.)), transform=transform)
    ctx = build_gloss_context(pcb, cfg, [1])
    if corridor:
        ctx._reduction_motion = MotionCertificate()
    return pcb, ctx


def restrict(ctx, monkeypatch, allow):
    adapter = ctx.clearance_adapter
    original = adapter.via_clears
    monkeypatch.setattr(adapter, "via_clears",
                        lambda v, **kw: allow(v.x, v.y) and original(v, **kw))


@pytest.mark.parametrize("rotation", range(4))
@pytest.mark.parametrize("mirror", [-1, 1])
@pytest.mark.parametrize("diagonal", [False, True])
def test_two_elbows_and_native_attributes(monkeypatch, rotation, mirror, diagonal):
    def xy(x, y):
        x *= mirror
        if diagonal:
            x, y = x-y, x+y
        for _ in range(rotation):
            x, y = -y, x
        return x + .012345, y + .067891

    pcb, ctx = setup_case(xy)
    before = _grade(pcb, 1)
    old = pcb.vias[0]
    target = xy(5., 3.)
    restrict(ctx, monkeypatch, lambda x, y: dist((x, y), target) < 1e-8)
    assert not move_mobile_vias(ctx, [], net_ids=[1])[3]["vias_moved"]
    removed, added, changes, stats = refine_mobile_vias(ctx, [], net_ids=[1])
    assert stats["via_nudges_proposed"] == 1
    assert stats["saved_mm"] > .1
    assert removed == [old] and added == pcb.vias and len(added) == 1
    assert len(pcb.segments) == 4
    for s in pcb.segments:
        assert _octolinear_points(*ends(s)) and dist(*ends(s)) >= .1
    assert ctx._reduction_motion.stats["via_sweeps"]
    assert ctx._reduction_motion.stats["sweeps"]
    _certify_g5_copper(ctx, {1: before}, changes)


@pytest.mark.parametrize("corridor", [False, True])
def test_partial_move_after_blocked_targets(monkeypatch, corridor):
    pcb, ctx = setup_case(corridor=corridor)
    restrict(ctx, monkeypatch, lambda x, y: .5 < dist((x, y), (8, 5)) < 1.1)
    before = calculate_route_length(pcb.segments)
    assert refine_mobile_vias(ctx, [], net_ids=[1])[3]["via_nudges_proposed"] == 1
    assert before - calculate_route_length(pcb.segments) > .1
    assert .5 < dist((pcb.vias[0].x, pcb.vias[0].y), (8, 5)) < 1.1


@pytest.mark.parametrize("block", ["sweep", "corridor", "selection", "locked",
                                   "third_contact", "deadline", "free", "width", "held_by", "sense"])
def test_rejected_nudge_preserves_copper(monkeypatch, block):
    pcb, ctx = setup_case(corridor=block == "corridor")
    restrict(ctx, monkeypatch, lambda x, y: (x, y) == (5, 3))
    if block == "sweep":
        monkeypatch.setattr(ctx.clearance_adapter, "via_sweep_clears", lambda *_: False)
    elif block == "corridor":
        monkeypatch.setattr(ctx.clearance_adapter, "sweep_triangle_clears", lambda *_: False)
    elif block == "selection":
        monkeypatch.setattr(ctx, "segments_editable", lambda segs: len(segs) == 1)
    elif block == "locked":
        pcb.segments[0].locked = True
    elif block == "third_contact":
        pcb.segments.append(Segment(7.9, 4, 7.9, 6, .2, "F.Cu", 1))
    elif block in ("held_by", "sense"):
        setattr(pcb.segments[0], block, "protected")
    elif block == "free":
        pcb.vias[0].free = True
    elif block == "width":
        # At (5,3) the second arm shrinks too. Force growth of the narrow arm.
        pcb.segments[1].width = .13
        monkeypatch.setattr(ctx.clearance_adapter, "via_clears",
                            lambda v, **kw: (v.x, v.y) == (5, 5))
    initial = pcb.segments, pcb.vias
    stats = refine_mobile_vias(ctx, [], net_ids=[1], deadline=0 if block == "deadline" else None)[3]
    assert not stats["vias_moved"]
    assert pcb.segments is initial[0] and pcb.vias is initial[1]


def test_classic_solution_has_priority():
    pcb, ctx = setup_case()
    stats = refine_mobile_vias(ctx, [], net_ids=[1])[3]
    assert stats["vias_moved"] == 1 and not stats["via_nudges_proposed"]

def test_real_obstacle_stops_the_sweep_before_the_pad():
    from test_progressive_via import Net, _pad
    pcb, cfg = example(points=((8., 5.), (2., 5.)))
    pcb.nets[2] = Net(2, "BLOCK")
    pcb.pads_by_net[2] = [_pad("X", 5., 5.32, 2, size=.1)]
    ctx = build_gloss_context(pcb, cfg, [1])
    ctx._reduction_motion = MotionCertificate()
    grade = _grade(pcb, 1)
    _, _, changes, stats = refine_mobile_vias(ctx, [], net_ids=[1])
    assert stats["via_nudges_proposed"] == 1
    assert 5 < pcb.vias[0].x < 8 and pcb.vias[0].y == 5
    assert ctx._reduction_motion.stats["rejected"]
    _certify_g5_copper(ctx, {1: grade}, changes)


def test_pipeline_with_real_obstacle_and_fixed_via_option():
    from test_progressive_via import Net, _pad, run_final_gloss, GlossConfig
    for enabled in (False, True):
        pcb, cfg = example(points=((8., 5.), (2., 5.)))
        pcb.nets[2] = Net(2, "BLOCK")
        pcb.pads_by_net[2] = [_pad("X", 5., 5.32, 2, size=.1)]
        options = GlossConfig(move_vias=enabled, stay_in_corridor=True,
                              repeat_until_stable=False, budget_seconds=2.)
        result = run_final_gloss([], pcb, cfg, options, net_ids=[1])
        assert result.stats["g5_valid"]
        assert result.stats["via_nudges_proposed"] == int(enabled)
        assert len(pcb.vias) == 1
        assert (pcb.vias[0].x < 8) == enabled
