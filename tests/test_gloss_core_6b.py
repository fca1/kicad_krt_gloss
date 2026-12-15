"""Cross-check opt-in native queries against the independent NumPy paths."""
import math
import random

import pytest

from dgloss import native_geometry as native
from dgloss.clearance_preparation import prepared_pad_distance, early_segment
from dgloss.krt_api import Segment, FP_EPS_MM, pos_key
from dgloss.krt_clearance import KrtClearanceAdapter, _exact_foreign_segment_distance
from dgloss.route_geometry import _python_contacts, _touches_other_same_net
from dgloss.tests.test_g0_g1_g3 import _parallel_board, _pad, Via

pytestmark = pytest.mark.skipif(native.core is None, reason="build gloss_core and set GLOSS_CORE_6B=1")


def test_distance_and_batch():
    board, config, _, _ = _parallel_board()
    rng = random.Random(6500)
    config.net_clearances = {2: .29}
    config.track_clearances = {2: .36}
    for i in range(72):
        x, y = rng.uniform(1, 9), rng.uniform(1, 9)
        pad = _pad(str(i), x, y, 2)
        pad.size_x, pad.size_y = .65, .25
        pad.shape = ("rect", "oval", "roundrect")[i % 3]
        pad.rect_rotation = i * 13.5
        pad.local_clearance = .42 if i % 2 else .16
        board.pads_by_net[2].append(pad)
        board.segments.append(Segment(x, y, x + .2, y - .4, .14, "F.Cu", 2))
    adapter = KrtClearanceAdapter(board, config)
    layer = "F.Cu"
    with adapter.stable_copper():
        pads = native.pads(adapter, layer)
        tracks = native.tracks(adapter, layer)
        lines = []
        for i in range(1000):
            x, y = rng.uniform(0, 10), rng.uniform(0, 10)
            line = (x, y, x + (i % 3) * .55, y - (i % 4) * .22)
            eff, half = adapter._effective_clearance(1, layer), rng.choice([.05, .1, .2])
            ref = prepared_pad_distance(adapter, 1, *line, layer, eff, half)
            assert math.isclose(pads.prepared_pad_distance(1, line, eff, half),
                                ref, rel_tol=0., abs_tol=1e-12)
            ref = _exact_foreign_segment_distance(
                board, 1, *line, layer, net_clearances=adapter.net_clearances,
                track_clearances=adapter.track_clearances, base_clearance=eff,
                half_width=half, prepared_copper=adapter._prepared_copper(layer))
            assert math.isclose(tracks._exact_foreign_segment_distance(1, line, eff, half),
                                ref, rel_tol=0., abs_tol=1e-12)
            lines.append(Segment(*line, 2 * half, layer, 1))
        for start in range(0, len(lines), 2):
            pair = lines[start:start+2]
            expected = [early_segment(adapter, s) for s in pair]
            assert adapter.connector_clears(pair) == all(expected)
            assert [adapter.segment_clears(s) for s in pair] == expected


def test_revision_and_threshold():
    board, config, _, _ = _parallel_board()
    adapter = KrtClearanceAdapter(board, config)
    test = Segment(4., 6., 5., 6., .2, "F.Cu", 1)
    with adapter.stable_copper():
        assert not adapter.segment_clears(test)
        y = 6. - .4 + FP_EPS_MM
        assert native.pads(adapter, "F.Cu").early_segment(
            native.tracks(adapter, "F.Cu"), 1, [((4., y, 5., y), .1)], .2, FP_EPS_MM
        ) == [None]
    board.segments = board.segments[:1]
    with adapter.stable_copper():
        assert adapter.segment_clears(test)


def test_same_net_predicates():
    rng = random.Random(6501)
    via = Via(2., 2., .45, .2, ["F.Cu", "B.Cu"], 1)
    for i in range(3000):
        points = [(rng.randint(0, 4), rng.randint(0, 4)) for _ in range(5)]
        def track(a, b):
            return Segment(*points[a], *points[b], .2, "F.Cu", 1)
        new, old = [track(0, 1), track(1, 2)], [track(3, 4)]
        allowed = {pos_key(*p) for p in points[:i % 3]}
        assert _touches_other_same_net(new, old, [via], allowed) == _python_contacts(
            new, old, [via], allowed)


def test_platforms_and_loading(monkeypatch):
    geometry = native
    assert geometry._filename("linux", "x86_64") == "gloss_core-linux-x86_64.so"
    assert geometry._filename("win32", "AMD64") == "gloss_core-windows-x86_64.pyd"
    assert geometry._filename("linux", "aarch64") is None
    monkeypatch.setenv("GLOSS_CORE_6B", "0")
    assert geometry._load() is None
    monkeypatch.delenv("GLOSS_CORE_6B")
    monkeypatch.setattr(geometry, "_filename", lambda *_: "absent-test.so" if
                        geometry.sys.platform != "win32" else "absent-test.pyd")
    with pytest.warns(RuntimeWarning):
        assert geometry._load() is None
    monkeypatch.setenv("GLOSS_CORE_6B", "1")
    with pytest.raises(ImportError):
        geometry._load()
