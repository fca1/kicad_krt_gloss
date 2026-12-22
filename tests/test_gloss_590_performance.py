"""Regression cases for native geometry and the KiCad 10 CLI library scope."""
import random
from types import SimpleNamespace as NS

import pytest

from dgloss import native_geometry, zone_models
from dgloss.clearance_preparation import early_segment, via_subset
from dgloss.krt_api import Segment, Via
from dgloss.krt_clearance import KrtClearanceAdapter
from dgloss.tests.test_g0_g1_g3 import _parallel_board, _pad
from kicad_krt_gloss.drc_environment import _stock_rows


def _row(name):
    return (f' (lib (name "{name}") (type "KiCad") '
            f'(uri "${{KICAD10_FOOTPRINT_DIR}}/{name}.pretty") '
            '(options "") (descr "Default"))')


TABLE = '\n'.join(['(fp_lib_table', ' (version 7)', _row('A'), _row('AB'), _row('B'), ')'])


def test_drc_keeps_full_native_libraries_without_prefix_matching():
    result = _stock_rows(TABLE, b'(footprint "AB:part") (footprint "B:other")')
    assert result.splitlines()[2:-1] == [_row('AB'), _row('B')]


@pytest.mark.parametrize('table,board', [
    (TABLE, b'(footprint "missing:part")'),
    (TABLE, b'(footprint "A:p") (footprint ambiguous)'),
    (TABLE, b'(footprint "A:p") (footprint "B:p") (footprint "AB:p")'),
    (TABLE.replace('"KiCad"', '"Table"'), b'(footprint "B:x")'),
    (TABLE.replace('A.pretty', 'custom.pretty'), b'(footprint "B:x")'),
    (TABLE.replace(_row('B'), _row('A')), b'(footprint "A:x")'),
])
def test_unrecognized_drc_inputs_use_full_configuration(table, board):
    assert _stock_rows(table, board) is None


def test_zone_handoff_accepts_geometry_stamp_only_on_native_models(monkeypatch):
    class Native:
        pass
    model = Native()
    model._stamped_geo = {}
    monkeypatch.setattr(zone_models, 'krt', NS(
        _model_is_current=object(), _CACHE_ATTR='cache', ZoneFillModel=Native))
    target = NS()
    zone_models.seed_zone_updates(NS(cache={1: model, 2: NS(_stamped_geo={}), 3: Native()}), target)
    assert target.cache == {1: model}


def test_python_bounds_can_follow_native_index_within_one_revision():
    board, config, *_ = _parallel_board()
    adapter = KrtClearanceAdapter(board, config)
    with adapter.stable_copper():
        arrays, bounds = adapter._prepared_copper('F.Cu', need_bounds=False)
        assert bounds is None
        same, bounds = adapter._prepared_copper('F.Cu')
        assert same is arrays and len(bounds) == 4


@pytest.mark.skipif(native_geometry.core is None, reason='Native extension unavailable')
def test_polygon_and_regular_pads_match_python_for_mixed_clearances():
    board, config, *_ = _parallel_board()
    pad = _pad('polygon', 4., 3., 2)
    pad.polygons = [[(3., 2.), (5., 2.), (5., 3.), (4., 4.), (3., 3.)]]
    pad.local_clearance = .35
    board.pads_by_net[2].append(pad)
    adapter = KrtClearanceAdapter(board, config)
    rng = random.Random(590)
    with adapter.stable_copper():
        for net in (1, 2):
            for _ in range(500):
                x, y = rng.uniform(1, 8), rng.uniform(1, 7)
                seg = Segment(x, y, x + .5, y, .2, 'F.Cu', net)
                assert native_geometry.check(adapter, [seg]) == early_segment(adapter, seg)
        assert adapter._native_custom['F.Cu']
        assert not adapter.segment_clears(Segment(3., 3., 5., 3., .2, 'F.Cu', 1))


@pytest.mark.parametrize('mixed', [False, True])
def test_via_filter_rounds_outward_at_clearance_limit(mixed):
    board, config, first, second = _parallel_board()
    if mixed:
        config.net_clearances = {2: .4}
    adapter = KrtClearanceAdapter(board, config)
    for y in (5., 6.):
        via = Via(5., y, .45, .2, ['F.Cu', 'B.Cu'], 1)
        nearby = via_subset(adapter, via, via).segments
        assert (first if y == 5. else second) in nearby


def test_stock_mirror_only_copies_exact_references(tmp_path):
    from kicad_krt_gloss.drc_environment import _project_libraries
    stock = tmp_path / 'stock'
    out = tmp_path / 'out'
    out.mkdir()
    for name in ('A', 'AB', 'B'):
        folder = stock / (name + '.pretty')
        folder.mkdir(parents=True)
        for part in ('one', 'unused'):
            (folder / (part + '.kicad_mod')).write_bytes(b'exact\r\n')
    pcb = b'(footprint "A:one") (footprint "AB:missing") (footprint "B:../unused")'
    result = _project_libraries(TABLE, pcb, stock, out)
    assert _row('AB') in result and _row('B') in result
    assert (out / 'A.pretty').as_posix() in result
    assert (out / 'A.pretty/one.kicad_mod').read_bytes() == b'exact\r\n'
    assert list(out.rglob('*.kicad_mod')) == [out / 'A.pretty/one.kicad_mod']


def test_via_neighbor_cache_distinguishes_anchors_and_layers():
    from dgloss.via_mobile import _creates_boundary_right_angle
    siblings = [Segment(4., 4., 4., 6., .2, 'F.Cu', 1),
                Segment(4., 4., 6., 4., .2, 'B.Cu', 1)]
    cache = {}
    for layer in ('F.Cu', 'B.Cu'):
        for anchor in ((4., 4.), (4., 6.), (4.0000001, 4.)):
            for dx, dy in ((1., 0.), (0., 1.), (1., 1.), (-1., 0.)):
                leg = Segment(*anchor, anchor[0]+dx, anchor[1]+dy, .2, layer, 1)
                assert _creates_boundary_right_angle(leg, anchor, siblings, cache) == (
                    _creates_boundary_right_angle(leg, anchor, siblings))
    assert len(cache) == 6


def test_parallel_drc_preserves_serial_choices_with_conflicting_nets(tmp_path, monkeypatch):
    from dgloss.finish_subset import NativeTrials
    from dgloss.transaction import GlossOutcome
    from kicad_krt_gloss import drc_groups
    from tests.test_recovery_v52 import example

    def recover(workers):
        monkeypatch.setattr(drc_groups.os, "cpu_count", lambda: workers)
        pcb, config, changes = example(tuple(range(1, 7)))
        out = GlossOutcome(visual_changes=changes.as_dict(), stats={"before_mm": 36})
        trials = NativeTrials(pcb, config, [], out)
        assert trials.reject(set(pcb.nets))
        out._drc_board = ()
        decisions = []

        def current():
            return tuple(sorted(s.net_id for s in out.input_strip_segments))

        def render(source, dest):
            dest.write_bytes(bytes(current()))

        def reject(nets, path):
            assert current() == nets
            decisions.append(nets)
            if 2 in nets or {1, 4} <= set(nets) or {3, 5} <= set(nets):
                return True
            out._drc_board = nets
            return False

        f = tmp_path / "before" / "test.kicad_pcb"
        drc_groups.grouped(trials, {n: str(n) for n in pcb.nets}, [], set(),
                           [f, f], render, lambda p: tuple(p.read_bytes()), reject)
        assert out._drc_board == current() == (1, 3, 6)
        return decisions

    assert recover(1) == recover(4)
