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
