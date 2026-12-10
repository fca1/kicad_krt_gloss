"""Behavior of the KiCad 10 finish engine at a connector, independent of V1."""

import math
import gloss
from dgloss.finish_geometry import shortest_forms, simplify
from dgloss.krt_api import BoardInfo, GridRouteConfig, Net, Pad, PCBData, Segment
from dgloss.finish_engine import run_final_gloss
from dgloss.config import GlossConfig


def connector(blocked=False, fragmented=False):
    points = [(2, 2), (4, 2), (8, 6)]
    if fragmented:
        points.insert(1, (3, 2))
    copper = [Segment(*a, *b, 0.2, "F.Cu", 1) for a, b in zip(points, points[1:])]
    pad = Pad("J1", "1", 8, 6, 0, 0, 2, 0.8, "rect", ["F.Cu"], 1, "signal")
    pads = {1: [pad]}
    if blocked:
        # The free horizontal entry would cross this foreign pad.
        pads[2] = [Pad("X", "1", 7, 6, 0, 0, 0.4, 0.4, "rect", ["F.Cu"], 2, "other")]
    pcb = PCBData(
        BoardInfo({}, ["F.Cu"], (0, 0, 12, 10)),
        {1: Net(1, "signal"), 2: Net(2, "other")},
        {},
        [],
        copper,
        pads,
    )
    config = GridRouteConfig(
        track_width=0.2, clearance=0.15, grid_step=0.1, layers=["F.Cu"]
    )
    return pcb, config


def run(pcb, config, **opts):
    result = run_final_gloss([], pcb, config, GlossConfig(budget_seconds=2, **opts))
    assert result.stats["g5_valid"], result.stats
    return result.stats


def geometry(pcb):
    return [(s.start_x, s.start_y, s.end_x, s.end_y) for s in pcb.segments]


def test_connector_entry_changes_at_equal_length():
    pcb, config = connector()
    stats = run(pcb, config)
    assert abs(stats["saved_mm"]) < 1e-8
    assert stats["pad_entries_aligned"] == 1
    assert any(s.end_x == 8 and s.end_y == s.start_y == 6 for s in pcb.segments)
    baseline = geometry(pcb)
    assert run(pcb, config)["nets_changed"] == 0
    assert geometry(pcb) == baseline


def test_blocked_entry_preserves_safe_approach():
    pcb, config = connector(blocked=True)
    original = geometry(pcb)
    run(pcb, config)
    assert geometry(pcb) == original


def test_native_segmentation_does_not_change_fit():
    outputs = []
    for split in (False, True):
        pcb, config = connector(fragmented=split)
        run(pcb, config)
        outputs.append(geometry(pcb))
    assert outputs[0] == outputs[1]


def test_families_independent_of_coordinate_scale_and_octilinear():
    for scale in (1, 100, 10000000):
        paths = shortest_forms((0, 0), (31 * scale, -17 * scale))
        assert len(paths) <= 4
        for path in paths:
            assert path == simplify(path)
            for a, b in zip(path, path[1:]):
                x, y = abs(b[0] - a[0]), abs(b[1] - a[1])
                assert x == 0 or y == 0 or x == y
            assert math.isclose(
                sum(math.dist(a, b) for a, b in zip(path, path[1:])),
                scale * (14 + 17 * math.sqrt(2)),
            )


def test_alignment_cannot_buy_a_new_elbow_at_pad_edge():
    pcb, config = connector()
    tracks = [Segment(5, 2, 8, 5, 0.2, "F.Cu", 1), Segment(8, 5, 8, 6, 0.2, "F.Cu", 1)]
    pcb.segments = tracks
    run(pcb, config)
    for a, b in zip(pcb.segments, pcb.segments[1:]):
        if (a.end_x, a.end_y) == (b.start_x, b.start_y):
            assert (a.end_x - a.start_x) * (b.end_x - b.start_x) + (
                a.end_y - a.start_y
            ) * (b.end_y - b.start_y) > 0
