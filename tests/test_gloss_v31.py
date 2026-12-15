"""V3.1 contracts on KRT graphs, edge geometry, pad entries and zone edits."""
from copy import copy
import math
from types import SimpleNamespace

import gloss  # configure the private KRT runtime
from dgloss import finish_engine
from dgloss.algorithm import _split_connectors
from dgloss.board_views import board_views
from dgloss.krt_api import BoardInfo, GridRouteConfig, Net, PCBData, Segment
from dgloss.krt_clearance import KrtClearanceAdapter
from dgloss.topology import ReplacementGuard, terminal_partition


def track(a, b, net=1):
    return Segment(*a, *b, .2, "F.Cu", net)


def board(segments):
    return PCBData(BoardInfo({}, ["F.Cu"], (0, 0, 40, 40)),
                   {1: Net(1, "N")}, {}, [], segments, {})


def test_split_supports_all_octants_at_exact_anchors():
    for dx, dy in ((7, 4), (4, 7), (-7, 4), (-4, 7),
                   (7, -4), (4, -7), (-7, -4), (-4, -7)):
        a = (12.000001, 12.000007)
        b = a[0]+dx, a[1]+dy
        routes = list(_split_connectors(a, b, "F.Cu", .2, 1, .1))
        assert len(routes) == 6
        for route in routes:
            assert (route[0].start_x, route[0].start_y) == a
            assert (route[-1].end_x, route[-1].end_y) == b
            distance = sum(math.hypot(s.end_x-s.start_x, s.end_y-s.start_y) for s in route)
            assert math.isclose(distance, 3 + 4*math.sqrt(2))


def test_dense_rust_partition_matches_union_find_with_isolated_zone():
    graph = dict(edges=[(i, i+1) for i in range(150)],
                 pad_index_repr={0: 0, 1: 150, 2: 151},
                 zone_index_repr={0: 100, 1: 152})
    expected = terminal_partition({"graph": graph})
    assert len(expected) == 3
    assert terminal_partition({"graph": dict(graph, num_points=153)}) == expected


def test_retained_stub_prevents_new_right_angle():
    stub = track((1, 1), (2, 1))
    original = [track((2, 1), (3, 2)), track((3, 2), (3, 3))]
    pcb = board([stub] + original)
    board_views(pcb).finish_thermals = SimpleNamespace(allows=lambda _: True)
    guard = ReplacementGuard(pcb, 1, pcb.segments, [])
    assert not guard(original, [track((2, 1), (2, 3)), track((2, 3), (3, 3))])


def test_edge_disk_never_bridges_cutout_or_concavity():
    config = GridRouteConfig(track_width=.2, clearance=.1, grid_step=.1, layers=["F.Cu"])
    adapter = KrtClearanceAdapter(board([]), config)
    outer = [(0, 0), (40, 0), (40, 40), (15, 40), (15, 20), (0, 20)]
    hole = [(10, 5), (11, 5), (11, 6), (10, 6)]
    adapter._rect = None
    adapter.edge_outer, adapter.edge_cutouts = [outer], [hole]
    adapter.edge_rings = [outer, hole]
    assert adapter._edge_clears(track((20, 10), (22, 10)), .1)
    assert not adapter._edge_clears(track((8, 5.5), (12, 5.5)), .1)
    assert not adapter._edge_clears(track((8, 19), (16, 25)), .1)
    assert not adapter._edge_clears(track((8, 4.81), (12, 4.81)), .1)


def test_bisect_foreign_zone_does_not_mutate_input(monkeypatch):
    source = board([track((1, 1), (3, 1), n) for n in range(1, 9)])
    proposal = copy(source)
    proposal.segments = [track((1, 2), (3, 2), n) for n in range(1, 9)]
    def grade(pcb, net):
        broken = any(s.net_id == 6 and s.start_y == 2 for s in pcb.segments)
        return {"pad_components": {0: 0, 1: int(broken)}}
    monkeypatch.setattr(finish_engine, "_g5_grade", grade)
    args = source, proposal, set(range(1, 9)), 3, {3: grade(source, 3)}
    assert finish_engine._isolate_zone_edit(*args, math.inf) == 6
    assert finish_engine._isolate_zone_edit(*args, 0) is None
    assert all(s.start_y == 1 for s in source.segments)
    assert all(s.start_y == 2 for s in proposal.segments)


def test_smd_net_filter_keeps_total_length_and_scope():
    from dgloss.config import GlossConfig
    data = board([track((1, 1), (10, 1))])
    config = GridRouteConfig(track_width=.2, clearance=.1, grid_step=.1, layers=["F.Cu"])
    result = finish_engine.run_final_gloss([], data, config, GlossConfig(), smd_only=True)
    assert result.stats["g5_valid"]
    assert result.stats["before_mm"] == result.stats["after_mm"] == 9
    assert result.stats["nets_in_scope"] == 1
    assert result.stats["nets_processed"] == 0


def test_shared_drc_still_compares_both_references(tmp_path, monkeypatch):
    import json
    import pytest
    from kicad_krt_gloss import final_drc, drc_witnesses

    paths = [tmp_path / f"{name}.kicad_pcb" for name in ("source", "v1", "candidate")]
    monkeypatch.setattr(final_drc, "cli_path", lambda: "unused")
    monkeypatch.setattr(drc_witnesses, "residual", lambda cli, boards, reports, diffs: diffs[1])
    for clean in paths[:2]:
        calls = []

        def check(cli, path):
            calls.append(path)
            path.with_suffix(".json").write_text("{}")
            issue = final_drc.finding_key("violations", {
                "description": "test clearance", "type": "clearance", "items": []})
            return final_drc.Counter() if path == clean else final_drc.Counter({issue: 1})

        monkeypatch.setattr(final_drc, "run_drc", check)
        with pytest.raises(ValueError, match="rejected 1"):
            final_drc.certify_finish(*paths)
        assert sorted(calls) == sorted(paths)
