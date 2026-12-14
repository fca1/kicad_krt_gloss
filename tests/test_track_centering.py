"""Small KRT boards with a constrained passage and fixed outer terminals."""

import pytest
import gloss  # initialize the isolated KRT runtime

from dgloss import GlossConfig, run_final_gloss
from dgloss.centering import center_tracks
from dgloss.context import build_gloss_context
from dgloss.route_geometry import _segments_for_points
from dgloss.tests.test_g0_g1_g3 import _pad
from kicad_parser import BoardInfo, Net, PCBData
from routing_config import GridRouteConfig


def example(xs=(.14,), radius=.6, rotate=False):
    def xy(x, y):
        return (-y, x) if rotate else (x, y)
    tracks, pads = [], {}
    for net, x in enumerate(xs, 1):
        points = [xy(-1, -3), xy(x, -2+x), xy(x, 2+x), xy(1, 3)]
        if len(xs) > 1:
            points = [xy(x-1, -3), xy(x, -2), xy(x, 2), xy(x+1, 3)]
        tracks.extend(_segments_for_points(points, 'F.Cu', .2, net))
        pads[net] = [_pad('A', *points[0], net, size=.14),
                     _pad('B', *points[-1], net, size=.14)]
    pads[8] = [_pad('L', *xy(-radius, 0), 8, size=.4)]
    pads[9] = [_pad('R', *xy(radius, 0), 9, size=.4)]
    for n in (8, 9):
        setattr(pads[n][0], "size_x" if rotate else "size_y", 2.)
    pcb = PCBData(BoardInfo({}, ['F.Cu'], (-10., -10., 10., 10.)),
                  {n: Net(n, f'N{n}') for n in pads}, {}, [], tracks, pads)
    config = GridRouteConfig(track_width=.2, clearance=.1, grid_step=.05,
                             layers=['F.Cu'], board_edge_clearance=0.)
    return pcb, config


def apply(pcb, config, **kwargs):
    context = build_gloss_context(pcb, config, **kwargs)
    return center_tracks(context, GlossConfig(center_tracks=True), float("inf"))


@pytest.mark.parametrize("rotate", [False, True])
def test_equal_gaps_and_stable(rotate):
    pcb, config = example(rotate=rotate)
    assert apply(pcb, config) == pytest.approx({1: 0.})
    mid = pcb.segments[1]
    assert (mid.start_y if rotate else mid.start_x) == pytest.approx(0.)
    assert not apply(pcb, config)


def test_different_clearances():
    pcb, config = example()
    config.net_clearances = {8: .2, 9: .1}
    assert apply(pcb, config)
    assert pcb.segments[1].start_x == pytest.approx(.05)


def test_bundle():
    pcb, config = example((-.31, .15), radius=.8)
    assert set(apply(pcb, config)) == {1, 2}
    assert sorted(s.start_x for s in pcb.segments if s.start_x == s.end_x) == pytest.approx(
        [-.233333, .233333], abs=1e-6)


def test_open_and_out_of_scope():
    pcb, config = example()
    assert not apply(pcb, config, editable_segment_ids={id(pcb.segments[1])})
    del pcb.pads_by_net[8]
    assert not apply(pcb, config)


def test_final_pipeline():
    assert not GlossConfig().center_tracks
    pcb, config = example()
    outcome = run_final_gloss([], pcb, config, GlossConfig(center_tracks=True),
                              net_ids=[1])
    assert outcome.stats["g5_valid"], outcome.stats
    assert outcome.stats["centered_nets"] == [1]
    assert len(pcb.segments) == 3
    assert pcb.segments[1].start_x == pytest.approx(0.)


def test_via_walls_diagonal():
    from dgloss.krt_api import Via
    pcb, config = example()
    pcb.pads_by_net = {1: [_pad('A', -3, -2, 1), _pad('B', 3, 2, 1)]}
    pcb.segments = _segments_for_points(
        [(-3, -2), (-1.9, -2), (2.1, 2), (3, 2)], 'F.Cu', .2, 1)
    pcb.vias = [Via(x, -x, .4, .15, ['F.Cu'], n)
                for n, x in [(8, -.4), (9, .4)]]
    assert apply(pcb, config)
    mid = pcb.segments[1]
    assert mid.start_x == mid.start_y and mid.end_x == mid.end_y


def test_blocked_bundle_rolls_back(monkeypatch):
    from dgloss import centering
    pcb, config = example((-.31, .15), radius=.8)
    original = set(map(id, pcb.segments))
    tried = []
    real = centering._try_move

    def blocked(context, source, *args):
        tried.append(source[1].net_id)
        return real(context, source, *args) if len(tried) == 1 else None

    monkeypatch.setattr(centering, "_try_move", blocked)
    assert not apply(pcb, config)
    assert len(tried) == 2
    assert set(map(id, pcb.segments)) == original


def test_locked_and_excluded():
    pcb, config = example()
    pcb.segments[1].locked = True
    assert not apply(pcb, config)
    pcb.segments[1].locked = False
    old = list(pcb.segments)
    result = run_final_gloss([], pcb, config, GlossConfig(center_tracks=True),
                             net_ids=[1], excluded_net_ids=[1])
    assert result.stats['g5_valid']
    assert pcb.segments == old


def test_wrong_layer_and_time_limit():
    pcb, config = example()
    ctx = build_gloss_context(pcb, config)
    assert not center_tracks(ctx, GlossConfig(center_tracks=True), 0.)
    pcb.pads_by_net[8][0].layers = ['B.Cu']
    assert not apply(pcb, config)


def test_krt_clearance_veto(monkeypatch):
    pcb, config = example()
    old = list(pcb.segments)
    ctx = build_gloss_context(pcb, config)
    monkeypatch.setattr(ctx.clearance_adapter, "connector_clears", lambda segments: False)
    assert not center_tracks(ctx, GlossConfig(center_tracks=True), float("inf"))
    assert pcb.segments == old


def test_three_tracks_with_corridor_and_g5():
    pcb, config = example((-.54, -.05, .44), radius=1.05)
    options = GlossConfig(center_tracks=True, stay_in_corridor=True)
    outcome = run_final_gloss([], pcb, config, options)
    assert outcome.stats["g5_valid"], outcome.stats
    assert outcome.stats["centered_nets"] == [1, 2, 3]
    assert len(pcb.segments) == 9
    assert sorted(s.start_x for s in pcb.segments if s.start_x == s.end_x) == pytest.approx(
        [-.475, 0., .475])


def test_krt_protected_pair_is_out_of_scope(monkeypatch):
    from dgloss import context
    pcb, config = example((-.31, .15), radius=.8)
    original = list(pcb.segments)
    monkeypatch.setattr(context, "_smooth_skip_net_ids", lambda data: {1, 2})
    outcome = run_final_gloss([], pcb, config, GlossConfig(center_tracks=True))
    assert outcome.stats["excluded_net_ids"] == [1, 2]
    assert not outcome.stats["centered_nets"]
    assert pcb.segments == original
