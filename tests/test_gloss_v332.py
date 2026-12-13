"""V3.3.2 performance invariants at the KRT and KiCad boundaries."""
from contextlib import nullcontext
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

import gloss  # initialise the isolated KRT runtime
from dgloss import finish_subset, krt_api, smd_metrics, zone_models
from kicad_krt_gloss import kicad_bridge
from tools.benchmark_pareto import copper_signature


@pytest.mark.parametrize("name, options", [
    ("TrackGloss Changes", {"guide_layer": ""}),
    ("User.1", {}),
    ("Manual routing guides", {}),
])
def test_native_import_preserves_other_guides(monkeypatch, name, options):
    board = Mock()
    board.GetLayerID.return_value = 40
    board.GetLayerName.return_value = name
    build = Mock(return_value=NS())
    monkeypatch.setattr(krt_api, "build_pcb_data_from_board", build)
    monkeypatch.setattr(kicad_bridge, "_live_fill_rings", lambda b: [123])
    data = kicad_bridge.KiCadBoardBridge.build_pcb_data(board)
    board.GetLayerID.assert_called_once_with("User.1")
    build.assert_called_once_with(board, **options)
    assert data.gloss_live_fills == [123]


def test_pad_metrics_never_stitch_graphics(monkeypatch, tmp_path):
    path = tmp_path / "empty.kicad_pcb"
    path.write_text("(kicad_pcb)")
    parse = Mock(return_value=NS(segments=[], vias=[], pads_by_net={}))
    monkeypatch.setattr(smd_metrics, "parse_kicad_pcb", parse)
    smd_metrics.measure(path)
    parse.assert_called_once_with(str(path), guide_layer="")


def test_validating_krt_builds_the_full_zone_directly(monkeypatch):
    board = NS()
    zone = NS(net_id=3, layer="F.Cu", polygon=[(1, 2)])
    backend = NS(_model_is_current=Mock(), _CACHE_ATTR="_cache",
                 _MODELS_BY_ZONE_ID={}, get_zone_model=Mock())
    monkeypatch.setattr(zone_models, "krt", backend)
    subset = Mock()
    monkeypatch.setattr(zone_models, "_zone_obstacle_subset", subset)
    zone_models.prepare_zone_models(board, [zone])
    subset.assert_not_called()
    backend.get_zone_model.assert_called_once_with(board, zone)
    assert backend._MODELS_BY_ZONE_ID[id(zone)] is board._cache[3, "F.Cu", id(zone)]


def test_only_input_grades_are_reused_within_a_native_trial_series(monkeypatch):
    subject = finish_subset
    reference = Mock(side_effect=lambda pcb, net: net)
    certify = Mock()
    monkeypatch.setattr(subject, "_g5_grade", reference)
    monkeypatch.setattr(subject, "_certify_g5_copper", certify)
    monkeypatch.setattr(subject, "calculate_route_length", len)
    context = Mock()
    context.clearance_adapter.stable_copper = nullcontext
    monkeypatch.setattr(subject, "build_gloss_context", Mock(return_value=context))
    changes = dict(segments=[dict(old=NS(net_id=n), new=NS(net_id=n))
                             for n in (1, 2)], vias=[])
    for _ in range(2):
        outcome = NS(stats=dict(before_mm=3), changes=changes, visual_changes=changes,
                     input_strip_segments=[], input_strip_vias=[])
        trials = subject.NativeTrials(NS(zones=[NS(net_id=3)]), NS(), [], outcome)
        for rejected in (2, 1, 2):
            assert trials.reject({rejected})
            assert set(certify.call_args.args[1]) == {3, 3 - rejected}
            assert certify.call_args.kwargs["grade"] is reference
    assert sorted(c.args[1] for c in reference.call_args_list) == [1, 1, 2, 2, 3, 3]
    assert certify.call_count == context.apply_replacement.call_count == 6
    assert context.clearance_adapter.segment_clears.call_count == 6


def test_saved_routing_comparison_ignores_only_uuid_and_order(tmp_path):
    path = tmp_path / "test.kicad_pcb"

    def signature(*items):
        path.write_text("(kicad_pcb\n" + "".join(items) + ")\n")
        return copper_signature(path)

    segment = '\t(segment\n\t\t(start 1 0)\n\t\t(width 0.1)\n\t\t(uuid "a")\n\t)\n'
    via = '\t(via\n\t\t(locked yes)\n\t\t(net 2)\n\t\t(uuid "b")\n\t)\n'
    arc = '\t(arc\n\t\t(mid 2 3)\n\t)\n'
    expected = signature(segment, via, arc)
    assert signature(arc, via, segment.replace('"a"', '"c"')) == expected
    assert signature(segment, via, arc, segment) != expected
    assert signature(segment, via) != expected
    for old, new in [("1 0", "1.000001 0"), ("0.1", "0.2"), ("yes", "no"), ("net 2", "net 1")]:
        assert signature((segment + via + arc).replace(old, new)) != expected
