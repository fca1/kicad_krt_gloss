"""Glissement local de décrochements dans le moteur KRGloss."""

import math
import pytest

from dgloss.chain_topology import _simple_chains
from dgloss import GlossConfig, run_final_gloss
from dgloss.context import build_gloss_context
from dgloss.finish_geometry import native
from dgloss.krt_api import BoardInfo, GridRouteConfig, Net, Pad, PCBData, Segment
from dgloss.step_slider import _families, _slide, step_replacement


PATH = ((2, 4), (5, 4), (6, 5), (10, 5), (11, 4), (14, 4))


def board(path=PATH, blocked=False):
    a, b = path[0], path[-1]
    pads = {1: [Pad(ref, "1", x, y, 0., 0., .4, .4, "rect", ["F.Cu"], 1, "N1")
                for ref, (x, y) in zip("AB", (a, b))]}
    tracks = [Segment(*p, *q, .2, "F.Cu", 1) for p, q in zip(path, path[1:])]
    if blocked:
        tracks.append(Segment(8, 3.8, 8, 4.1, .2, "F.Cu", 2))
    data = PCBData(BoardInfo({}, ["F.Cu", "B.Cu"], (0., 0., 18., 18.)),
                   {1: Net(1, "N1"), 2: Net(2, "N2")}, {}, [], tracks, pads)
    cfg = GridRouteConfig(track_width=.2, clearance=.2, grid_step=.1,
                          layers=["F.Cu"], board_edge_clearance=.2)
    return data, cfg


def propose(data, cfg, corridor=False, ids=None, deadline=None):
    ctx = build_gloss_context(data, cfg, [1], editable_segment_ids=ids)
    current = [s for s in data.segments if s.net_id == 1]
    for chain in _simple_chains(data, 1, ids):
        result = step_replacement(ctx, chain, 1, current, [], deadline, corridor)
        if result:
            return result


@pytest.mark.parametrize("u,v", [(1, 0), (0, 1), (-1, 0), (0, -1),
                                 (1, 1), (1, -1), (-1, 1), (-1, -1)])
@pytest.mark.parametrize("sign", [1, -1])
def test_orientation(u, v, sign):
    pts = tuple((u*x - sign*v*y, v*x + sign*u*y) for x, y in PATH)
    assert any(_slide(pts, *family) == (pts[0], pts[-1])
               for family in _families(pts, None))


def test_equal_length_merge():
    pts = PATH[:4] + ((11, 6), (14, 6))
    old, new = propose(*board(pts))
    assert len(new) < len(old)
    def length(tracks):
        return sum(math.hypot(s.start_x-s.end_x, s.start_y-s.end_y) for s in tracks)
    assert length(old) == pytest.approx(length(new))


@pytest.mark.parametrize("corridor", [False, True])
def test_cancel_and_partial(corridor):
    data, cfg = board()
    before = tuple(data.segments)
    old, new = propose(data, cfg, corridor)
    assert tuple(data.segments) == before
    assert len(old) == 5 and len(new) == 1
    data, cfg = board(blocked=True)
    old, new = propose(data, cfg, corridor)
    assert all(s.net_id == 1 for s in old + new)
    assert 4.5 <= max(s.end_y for s in new) < 5


def test_boundaries():
    data, cfg = board()
    assert propose(data, cfg, ids={id(s) for s in data.segments[2:]}) is None
    assert propose(data, cfg, deadline=0) is None
    data.segments[2].width = .3
    assert propose(data, cfg) is None


def test_multi_segment_translation():
    path = ((2, 4), (4, 4), (5, 5), (7, 5), (8, 6), (10, 6),
            (11, 5), (13, 5), (14, 4), (16, 4))
    pts = tuple(map(native, path))
    family = next(f for f in _families(pts, None) if f[:2] == (1, 7))
    assert _slide(pts, *family) == tuple(map(native, (
        (2, 4), (6, 4), (7, 5), (9, 5), (10, 4), (16, 4))))


def test_selected_branch_through_g5():
    data, cfg = board(PATH[:4] + ((11, 6), (14, 6)))
    frozen = Segment(10, 11, 13, 11, .2, "F.Cu", 1)
    data.segments.append(frozen)
    out = run_final_gloss([], data, cfg, GlossConfig(), net_ids=[1],
                          seed_segments=[data.segments[2]])
    assert out.stats["g5_valid"] and out.stats["elementary_branches"] == 1
    assert out.stats["step_slides_proposed"] == 1
    assert out.stats["saved_mm"] == pytest.approx(0.)
    assert not out.visual_changes["vias"]
    assert any(s is frozen for s in data.segments)
    assert all(r.get("old") is not frozen for r in out.visual_changes["segments"])
    assert len(data.segments) == 3


def test_corridor_cannot_jump_an_obstacle():
    data, cfg = board(((2, 4), (4, 4), (6, 6), (10, 6), (12, 4), (14, 4)))
    data.segments.append(Segment(8, 4.9, 8, 5.1, .2, "F.Cu", 2))
    assert len(propose(data, cfg)[1]) == 1
    partial = propose(data, cfg, True)
    assert partial is None or max(s.end_y for s in partial[1]) >= 5.5


def test_same_net_branch_and_lock():
    data, cfg = board()
    data.segments.append(Segment(6, 5, 6, 8, .2, "F.Cu", 1))
    assert propose(data, cfg) is None
    data, cfg = board()
    data.segments[2].locked = True
    assert propose(data, cfg) is None


def test_small_saving_allows_straight_line_without_short_new_member():
    data, cfg = board(((2, 4), (5, 4), (5.1, 4.1), (10, 4.1), (10.1, 4), (14, 4)))
    old, new = propose(data, cfg)
    assert len(old) == 5 and len(new) == 1
    assert (new[0].start_y, new[0].end_y) == (4, 4)
    assert abs(new[0].end_x-new[0].start_x) == 12


def test_unchanged_tails_preserved():
    pts = ((1, 3),) + PATH + ((15, 5),)
    data, cfg = board(pts)
    old, new = propose(data, cfg)
    assert data.segments[0] not in old and data.segments[-1] not in old
    assert len(new) == 1


def test_no_rounding_of_ineligible_edges():
    assert not list(_families(((0, 0), (3, 0), (4, 2), (7, 2), (9, 0)), None))
