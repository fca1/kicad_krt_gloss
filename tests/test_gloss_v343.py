"""Synthetic fixtures only. The manual benchmark is an independent oracle."""

from types import SimpleNamespace
import pytest
from kicad_krt_gloss.runtime import configure_krt_runtime

configure_krt_runtime()
from dgloss.branches import elementary_branch_segment_ids
from dgloss.physical import contacts
from dgloss.krt_api import Segment, Via


def board(segs, vias):
    return SimpleNamespace(
        segments=segs,
        vias=vias,
        pads_by_net={},
        board_info=SimpleNamespace(copper_layers=["F.Cu", "B.Cu"]),
    )


def test_offset_requires_actual_unique_via_and_both_layers():
    a = Segment(0, 0, 1.9, 0, 0.15, "B.Cu", 1)
    b = Segment(2, 0, 3, 1, 0.15, "F.Cu", 1)
    v = Via(2, 0, 0.6, 0.3, ["F.Cu", "B.Cu"], 1)
    pcb = board([a, b], [v])
    for seed in (a, b):
        assert elementary_branch_segment_ids(pcb, [seed]) == ({id(a), id(b)}, 1)
    pcb.vias = []
    assert elementary_branch_segment_ids(pcb, [a]) == ({id(a)}, 1)
    pcb.vias = [v]
    pcb.segments.append(Segment(1, -1, 3, 1, 0.15, "B.Cu", 1))
    assert elementary_branch_segment_ids(pcb, [a]) == ({id(a)}, 1)


def test_coincident_geometry_is_not_silently_deleted():
    a = Segment(0, 0, 1, 1, 0.15, "F.Cu", 1)
    b = Segment(1, 1, 0, 0, 0.15, "F.Cu", 1)
    pc = board([a, b], [])
    assert contacts(pc, 1, pc.segments, []).duplicates == {id(a), id(b)}
    assert len(pc.segments) == 2


from dgloss.profiles import Path, octile, profiles, bends, width_budget
from dgloss.alternatives import straight_choices, via_choices


def tracks(points, widths, layer="F.Cu"):
    return Path(
        tuple(
            Segment(*p, *q, w, layer, 1) for p, q, w in zip(points, points[1:], widths)
        ),
        tuple(points),
    )


@pytest.mark.parametrize("rotation", range(4))
@pytest.mark.parametrize("sign", [-1, 1])
def test_multistep_neck_reaches_octile_bound(rotation, sign):
    def transform(x, y):
        x *= sign
        for _ in range(rotation):
            x, y = -y, x
        return x, y

    p = [
        transform(x, y)
        for x, y in [(0, 0), (1, 1), (3, 1), (3.1, 1), (3.2, 1), (4.2, 0)]
    ]
    branch = tracks(p, [0.13, 0.13, 0.138, 0.146, 0.15])
    choices = list(straight_choices(branch, 0.1, float("inf")))
    best = max(choices, key=lambda e: e.gain)
    assert best.gain == pytest.approx(2 * (2**0.5 - 1))
    assert [s.width for s in best.new] == [0.13, 0.138, 0.146, 0.15]
    assert width_budget(best.old, best.new)


def test_shortened_path_cannot_swallow_mandatory_width_steps():
    c = tracks([(0, 0), (0.1, 0.1), (0.2, 0)], [0.13, 0.15])
    assert not list(profiles(((0, 0), (0.15, 0)), c.tracks, 0.1))


def test_via_uses_intermediate_supports():
    v = Via(3, 3, 0.6, 0.3, ["F.Cu", "B.Cu"], 1)
    a = tracks([(3, 3), (2, 2), (1, 2), (0, 1)], [0.15] * 3)
    b = tracks([(3, 3), (2, 4), (-2, 4)], [0.15] * 2, "B.Cu")
    cc = SimpleNamespace(coord=SimpleNamespace(grid_step=0.1))
    moves = list(via_choices(cc, v, a, b, float("inf")))
    assert any(e.gain > 0.5 and len(e.old) == 3 for e in moves)


from collections import Counter
from dgloss.packing import select, refine
from dgloss.alternatives import Edit
from dgloss.physical import preserves_contact
from dgloss.via_supports import slides
from dgloss.profiles import paths
from dgloss.config import GlossConfig


def test_packing_solves_shared_copper_then_enforces_a_new_cut():
    # A single 6 mm win must lose to two disjoint 4 mm wins.
    a, b, c = tracks([(0, 0), (4, 0), (6, 0), (10, 0)], [0.15] * 3).tracks
    options = [
        Edit((a, b), (), 0, ()),
        Edit((a,), (), 0, ()),
        Edit((c,), (), 0, ()),
    ]
    # First option also consumes the common endpoint of b and c.
    assert select(options, set(), float("inf"), Counter()) == [1, 2]
    assert select(options, {(1, 2)}, float("inf"), Counter()) == [0]


def test_narrow_copper_cannot_grow_when_leg_extends():
    arm = tracks([(0, 0), (0.25, 0), (1, 0)], [0.13, 0.15])
    proposals = list(profiles(((0, 0), (1.2, 0)), arm.tracks, 0.1, via_leg=True))
    assert proposals
    assert all(width_budget(arm.tracks, x, allow_widest_growth=True) for x in proposals)
    assert all(not width_budget(arm.tracks, x) for x in proposals)


@pytest.mark.parametrize("rotation", range(4))
@pytest.mark.parametrize("reflection", [-1, 1])
def test_slide_with_offset_terminal_preserves_only_existing_ray(rotation, reflection):
    def xy(x, y):
        x *= reflection
        for _ in range(rotation):
            x, y = -y, x
        return x, y

    def via(x, y):
        return Via(*xy(x, y), 0.6, 0.3, ["F.Cu", "B.Cu"], 1)

    straight = tracks([xy(5, 2), xy(5, 2.1), xy(5, 4)], [0.15, 0.15])
    elbow = tracks([xy(5, 2), xy(3, 0), xy(0, 0)], [0.15, 0.15], "B.Cu")
    old, fixed, event = via(5, 2.1), via(-0.1, 0), via(2, 3)
    tail = tracks([xy(-0.1, 0), xy(-2, 0)], [0.15])
    pcb = board(straight.tracks + elbow.tracks + tail.tracks, [old, fixed, event])
    cc = SimpleNamespace(pcb_data=pcb, coord=SimpleNamespace(grid_step=0.1))
    graph = contacts(pcb, 1, pcb.segments, pcb.vias)
    edits = list(slides(cc, old, straight, elbow, float("inf")))
    kept = [
        e
        for e in edits
        if (e.moved.x, e.moved.y) == xy(5, 3) and preserves_contact(e, fixed, graph)
    ]
    assert kept and kept[0].gain == pytest.approx(2 - 2**0.5)
    assert any(not preserves_contact(e, fixed, graph) for e in edits)


def test_partial_selection_never_crosses_frozen_member():
    a, b, c = tracks([(0, 0), (1, 1), (3, 1), (4, 0)], [0.15] * 3).tracks
    pcb = board([a, b, c], [])
    cc = SimpleNamespace(pcb_data=pcb, segments_editable=lambda segs: b not in segs)
    windows = list(paths(cc, 1, pcb.segments, contacts(pcb, 1, pcb.segments, [])))
    assert {id(s) for p in windows for s in p.tracks} == {id(a), id(c)}
    assert all(len(p.tracks) == 1 for p in windows)


def test_corridor_and_expired_budget_never_trigger_assignment():
    assert refine(None, GlossConfig(stay_in_corridor=True), None, float("inf")) == (
        set(),
        {},
    )
    assert refine(None, GlossConfig(), None, 0) == (set(), {})


def test_merge_keeps_existing_short_member_but_not_one_nm_shift():
    from dgloss.krt_merge import changed_members

    a, b = tracks([(0, 0), (0.05, 0.05), (0.1, 0.1)], [0.15, 0.15]).tracks
    back, shifted = tracks(
        [(0.05, 0.05), (0, 0), (0.050001, 0.050001)], [0.15, 0.15]
    ).tracks
    old, new = changed_members([a, b], [back, shifted])
    assert len(old) == len(new) == 1
    assert old[0] is b and new[0] is shifted
    assert changed_members([a], [back, back]) == ([], [back])
