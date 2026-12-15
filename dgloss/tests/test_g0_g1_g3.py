#!/usr/bin/env python3
"""Targeted acceptance tests for Track Gloss milestones G0, G1 and G3."""

import math
import os
import sys
import types
from collections import defaultdict
from unittest.mock import patch

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KRT = os.path.join(REPO, "KRT")
for path in (REPO, KRT, os.path.join(KRT, "py_router"),
             os.path.join(KRT, "rust_router")):
    if path not in sys.path:
        sys.path.insert(0, path)

from dgloss.context import GlossContext, build_gloss_context
from dgloss.krt_clearance import (KrtClearanceAdapter,
                                  _exact_foreign_segment_distance)
from dgloss.config import GlossConfig
from dgloss.changes import GlossChanges
from dgloss.comparison import compare_smoothers, format_comparison_table
from dgloss.algorithm import (_Chain, _adaptive_chamfer_candidates,
                              _best_chain_replacement,
                              _candidate_clearance,
                              _candidate_clears,
                              _chamfer_candidate_families)
from dgloss.pipeline import (_certify_g5_copper, _g5_grade, _grade,
                             _validate_final, run_final_gloss,
                             run_post_smooth_gloss)
from dgloss.pad_terminals import _best_pad_connector, optimize_pad_terminals
from dgloss.sliding_nodes import slide_t_nodes
from dgloss.via_mobile import move_mobile_vias, refine_mobile_vias
from kicad_krt_gloss.gloss_visualization import (
    _line_parts, add_changes_to_board, add_layer_user,
    disable_intermediate_layers)
from dgloss.krt_api import (BoardInfo, Net, Pad, PCBData, Segment, Via,
                           calculate_route_length, GridRouteConfig, pos_key)


def _pad(ref, x, y, net_id, layer="F.Cu", size=0.5):
    return Pad(ref, "1", x, y, 0.0, 0.0, size, size, "rect", [layer],
               net_id, f"N{net_id}")


def _parallel_board():
    first = Segment(2.0, 5.0, 8.0, 5.0, 0.2, "F.Cu", 1)
    second = Segment(2.0, 6.0, 8.0, 6.0, 0.2, "F.Cu", 2)
    pads = {
        1: [_pad("A", 2.0, 5.0, 1), _pad("B", 8.0, 5.0, 1)],
        2: [_pad("C", 2.0, 6.0, 2), _pad("D", 8.0, 6.0, 2)],
    }
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 10.0, 10.0)),
        {1: Net(1, "N1"), 2: Net(2, "N2")}, {}, [], [first, second], pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.2, grid_step=0.1,
        layers=["F.Cu"], board_edge_clearance=0.2)
    return pcb, config, first, second


def _staircase_board():
    segments = [
        Segment(1.0, 1.0, 2.0, 1.0, 0.2, "F.Cu", 1),
        Segment(2.0, 1.0, 2.0, 2.0, 0.2, "F.Cu", 1),
        Segment(2.0, 2.0, 4.0, 2.0, 0.2, "F.Cu", 1),
    ]
    pads = {1: [_pad("A", 1.0, 1.0, 1), _pad("B", 4.0, 2.0, 1)]}
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 6.0, 4.0)),
        {1: Net(1, "N1")}, {}, [], segments, pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu"], board_edge_clearance=0.0)
    return pcb, config, segments


def _blocked_canonical_board():
    segments = [
        Segment(1.0, 1.0, 5.0, 1.0, 0.2, "F.Cu", 1),
        Segment(5.0, 1.0, 6.0, 2.0, 0.2, "F.Cu", 1),
        Segment(6.0, 2.0, 6.0, 8.0, 0.2, "F.Cu", 1),
    ]
    pads = {
        1: [_pad("A", 1.0, 1.0, 1), _pad("B", 6.0, 8.0, 1)],
        # Each pad blocks one of KRT's two canonical shortest bends.
        2: [_pad("X", 2.0, 2.0, 2), _pad("Y", 2.0, 4.0, 2)],
    }
    pcb = PCBData(
        BoardInfo({}, ["F.Cu"], (0.0, 0.0, 10.0, 10.0)),
        {1: Net(1, "N1"), 2: Net(2, "N2")}, {}, [], segments, pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu"], board_edge_clearance=0.0)
    return pcb, config, segments


def test_g0_rebuilds_all_layers_with_krt_rust_map():
    pcb, config, _first, _second = _parallel_board()
    context = build_gloss_context(pcb, config)
    assert context.net_ids == [1, 2]
    assert set(context.layer_map) == {"F.Cu", "B.Cu"}
    assert context.working_obstacles is None
    context.foreign_obstacles(1)
    assert context.working_obstacles is not None
    assert hasattr(context.working_obstacles, "segment_blocked")


def test_g0_reuses_one_foreign_map_and_keeps_it_synchronized():
    class FakeMap:
        def __init__(self, cells):
            self.cells = set(cells)
            self.clone_calls = 0

        def clone_fresh(self):
            self.clone_calls += 1
            return FakeMap(self.cells)

    working = FakeMap({"n1", "n2"})
    context = GlossContext(
        pcb_data=object(), config=object(), coord=None, layer_map={},
        net_ids=[1, 2], working_obstacles=working,
        net_obstacles={1: "n1", 2: "n2"}, clearance_adapter=None,
        excluded_net_ids=set(), exclusion_reasons={})
    revisions = iter(("n1-new", "n1-newer"))

    def add(obstacles, cache):
        obstacles.cells.add(cache)

    def remove(obstacles, cache):
        obstacles.cells.discard(cache)

    with patch("dgloss.context.add_net_obstacles_from_cache",
               side_effect=add), \
         patch("dgloss.context.remove_net_obstacles_from_cache",
               side_effect=remove), \
         patch("dgloss.context.precompute_net_obstacles",
               side_effect=lambda *_args, **_kwargs: next(revisions)):
        foreign = context.foreign_obstacles(1)
        assert foreign.cells == {"n2"}
        assert context.foreign_obstacles(1) is foreign

        # The new cache of a changed excluded net is restored on transition.
        context.refresh_net_obstacles(1)
        assert foreign.cells == {"n2"}
        assert context.foreign_obstacles(2) is foreign
        assert foreign.cells == {"n1-new"}

        # A changed non-excluded net is synchronized in both maps.
        context.refresh_net_obstacles(1)
        assert foreign.cells == {"n1-newer"}
        context.foreign_obstacles(1)
        assert foreign.cells == {"n2"}

    assert working.clone_calls == 1
    assert working.cells == {"n1-newer", "n2"}


def test_dgloss_runtime_has_no_pcbnew_or_plugin_dependency():
    import ast
    runtime_dir = os.path.join(REPO, "dgloss")
    for name in os.listdir(runtime_dir):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(runtime_dir, name), encoding="utf-8") as handle:
            source = handle.read()
        # The lazy facade contains an optional GUI symbol's module NAME.
        # Inspect real imports, not strings/comments that do not load a plugin.
        for node in ast.walk(ast.parse(source)):
            modules = ([a.name for a in node.names] if isinstance(node, ast.Import)
                       else [node.module] if isinstance(node, ast.ImportFrom) else [])
            assert not any(m and m.split('.')[0] in ('pcbnew', 'kicad_routing_plugin')
                           for m in modules), name


def test_g3_5_config_defaults_enable_every_optional_stage():
    config = GlossConfig()
    assert config.enable_g3_1
    assert config.enable_g3_2
    assert config.enable_g3_3
    assert config.enable_g3_4
    assert config.enable_noncollinear_t_rails
    assert config.enable_multipasses
    assert config.budget_seconds == 20.0


def test_g0_post_smooth_entry_never_runs_krt_smooth_again():
    pcb, config, _first, _second = _parallel_board()
    disabled = GlossConfig(False, False, False, False)
    with patch("pcb_modification.smooth_octolinear_chains") as smooth:
        outcome = run_post_smooth_gloss([], pcb, config, disabled)
    smooth.assert_not_called()
    assert outcome.stats["config"]["enable_g3_1"] is False
    assert all(not outcome.stats["gloss"]["stages"][stage]["enabled"]
               for stage in ("G3.1", "G3.2", "G3.3", "G3.4"))


def test_empty_net_list_means_all_and_nonempty_list_filters_complete_nets():
    pcb, config, _first, _second = _parallel_board()
    all_nets = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(False, False, False, False), net_ids=[])
    assert all_nets.stats["nets_processed"] == 2

    pcb, config, _first, _second = _parallel_board()
    selected = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(False, False, False, False), net_ids=[2])
    assert selected.stats["nets_processed"] == 1
    assert math.isclose(selected.stats["before_mm"], 6.0)
    assert math.isclose(selected.stats["after_mm"], 6.0)


def test_diff_pair_selected_branch_shortens_without_its_partner():
    pcb, config, segments = _staircase_board()
    records = {"protected_nets": {"N1": "diff-pair", "N2": "diff-pair"}}
    pcb.live_records_provider = lambda: records
    skipped = run_final_gloss([], pcb, config, GlossConfig(), seed_segments=[segments[1]])
    assert skipped.stats["excluded_net_ids"] == [1]
    assert len(pcb.segments) == 3
    outcome = run_final_gloss([], pcb, config, GlossConfig(protect_diff_pairs=False),
                              seed_segments=[segments[1]])
    assert outcome.stats["excluded_net_ids"] == []
    assert calculate_route_length(pcb.segments) < 4.0
    assert len(pcb.segments) < 3
    assert records["protected_nets"] == {"N1": "diff-pair", "N2": "diff-pair"}


def test_diff_pair_global_and_selected_scope_keep_other_exclusions():
    from dgloss.context import resolve_gloss_scope
    pcb, _, _, _ = _parallel_board()
    records = {"protected_nets": {"N1": "diff-pair", "N2": "diff-pair"}}
    pcb.live_records_provider = lambda: records
    assert resolve_gloss_scope(pcb)[1] == {1, 2}
    assert resolve_gloss_scope(pcb, protect_diff_pairs=False) == ([1, 2], set(), {})
    assert resolve_gloss_scope(pcb, [1], protect_diff_pairs=False) == ([1], set(), {})
    assert resolve_gloss_scope(pcb, [1], [1], False) == ([], {1}, {1: "arc"})
    records["net_impedance"] = {"N1": {"ohms": 50}}
    pcb.vias.append(Via(3.0, 6.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 2, locked=True))
    assert resolve_gloss_scope(pcb, protect_diff_pairs=False)[1] == {1, 2}


def test_diff_pair_pending_notes_do_not_override_other_protections():
    from dgloss.context import resolve_gloss_scope
    from dgloss.krt_api import protected_nets
    pcb, _, _, _ = _parallel_board()
    pcb.live_records_provider = lambda: {"protected_nets": {"N2": "length-match"}}
    pending = {"N1": "diff-pair", "N2": "diff-pair"}
    with patch.dict(protected_nets._notes, {protected_nets.PRO_KEY: pending}):
        assert resolve_gloss_scope(pcb)[0] == []
        assert resolve_gloss_scope(pcb, protect_diff_pairs=False)[0] == [1]
        assert pending == {"N1": "diff-pair", "N2": "diff-pair"}
        pending["N1"] = "time-match"
        assert resolve_gloss_scope(pcb, protect_diff_pairs=False)[0] == []


def test_g0_excludes_krt_protected_nets_once_for_every_gloss_stage():
    pcb, config, first, second = _parallel_board()
    with patch("dgloss.context._smooth_skip_net_ids", return_value={1}):
        outcome = run_post_smooth_gloss(
            [], pcb, config, GlossConfig(False, False, False, False))
    assert outcome.stats["nets_processed"] == 1
    assert outcome.stats["excluded_net_ids"] == [1]
    assert outcome.stats["exclusion_reasons"][1] == "KRT protected"
    assert pcb.segments == [first, second]


def test_g0_excludes_linearized_arc_nets_before_building_the_grid():
    pcb, config, first, second = _parallel_board()
    first.uuid = "arc-source"
    pcb.segments.append(Segment(
        first.end_x, first.end_y, first.end_x + 0.1, first.end_y,
        first.width, first.layer, first.net_id, uuid="arc-source"))
    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(False, False, False, False))
    assert outcome.stats["nets_processed"] == 1
    assert outcome.stats["excluded_net_ids"] == [1]
    assert outcome.stats["exclusion_reasons"][1] == "arc"


def test_g0_treats_a_locked_via_as_protection_for_the_complete_net():
    pcb, config, _first, _second = _parallel_board()
    pcb.vias.append(Via(
        3.0, 2.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 1, locked=True))
    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(False, False, False, False))
    assert outcome.stats["nets_processed"] == 1
    assert outcome.stats["excluded_net_ids"] == [1]
    assert "KRT protected" in outcome.stats["exclusion_reasons"][1]


def test_g4_reuses_the_single_context_built_by_g0():
    pcb, config, _first, _second = _parallel_board()
    from dgloss.context import build_gloss_context as real_build
    with patch("dgloss.pipeline.build_gloss_context",
               wraps=real_build) as build:
        run_post_smooth_gloss(
            [], pcb, config, GlossConfig(
                False, False, False, False, enable_multipasses=True))
    assert build.call_count == 1


def test_nonempty_selection_without_routed_copper_does_not_expand_to_all():
    pcb, config, first, second = _parallel_board()
    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(enable_multipasses=False), net_ids=[99])
    assert outcome.stats["nets_processed"] == 0
    assert pcb.segments == [first, second]
    assert not outcome.changes["segments"]


def test_via_clearance_enforces_same_net_hole_spacing():
    pcb, config, _first, _second = _parallel_board()
    existing = Via(5.0, 5.0, 0.3, 0.2, ["F.Cu", "B.Cu"], 1)
    candidate = Via(5.35, 5.0, 0.3, 0.2, ["F.Cu", "B.Cu"], 1)
    pcb.vias = [existing]
    assert not KrtClearanceAdapter(pcb, config).via_clears(candidate)


def test_via_clearance_uses_the_board_hole_to_hole_rule():
    pcb, config, _first, _second = _parallel_board()
    config.hole_to_hole_clearance = 0.3
    existing = Via(5.0, 5.0, 0.3, 0.2, ["F.Cu", "B.Cu"], 2)
    candidate = Via(5.45, 5.0, 0.3, 0.2, ["F.Cu", "B.Cu"], 1)
    pcb.vias = [existing]

    assert not KrtClearanceAdapter(pcb, config).via_clears(candidate)


def test_via_clearance_honours_foreign_pad_local_clearance():
    pcb, config, _first, _second = _parallel_board()
    pad = pcb.pads_by_net[2][0]
    pad.local_clearance = 0.5
    candidate = Via(2.7, 6.0, 0.3, 0.2, ["F.Cu", "B.Cu"], 1)
    assert not KrtClearanceAdapter(pcb, config).via_clears(candidate)


def test_via_pad_override_replaces_class_clearance_but_respects_board_floor():
    from design_rules import DesignRules

    pcb, config, _first, _second = _parallel_board()
    pcb.segments = []
    pad = pcb.pads_by_net[2][0]
    pcb.pads_by_net = {2: [pad]}
    config.clearance = 0.5
    pad.local_clearance = 0.1
    candidate = Via(2.65, 6.0, 0.3, 0.2, ["F.Cu", "B.Cu"], 1)
    config.rules = DesignRules(board_min={"min_clearance": 0.1})
    assert KrtClearanceAdapter(pcb, config).via_clears(candidate)
    config.rules = DesignRules(board_min={"min_clearance": 0.3})
    assert not KrtClearanceAdapter(pcb, config).via_clears(candidate)


def test_final_entry_passes_the_same_complete_net_scope_to_krt_and_dgloss():
    pcb, config, _first, _second = _parallel_board()
    disabled = GlossConfig(False, False, False, False)
    with patch("pcb_modification.smooth_octolinear_chains",
               return_value=(0, set(), [], [], {"saved_mm": 0.0})) as smooth:
        outcome = run_final_gloss(
            [], pcb, config, disabled, net_ids=[2])
    smooth.assert_not_called()
    assert outcome.stats["nets_processed"] == 1


def test_final_entry_certifies_that_krt_smooth_completed():
    pcb, config, _first, _second = _parallel_board()
    sentinel = object()
    with patch("pcb_modification.smooth_octolinear_chains",
               return_value=(0, set(), [], [], {"saved_mm": 0.0})), \
            patch("dgloss.pipeline.run_post_smooth_gloss",
                  return_value=sentinel) as post_smooth:
        outcome = run_final_gloss([], pcb, config, net_ids=[1])

    assert outcome is sentinel
    assert post_smooth.call_args.kwargs.get("krt_smooth_complete", False) is False


def test_final_entry_excludes_adapter_arc_nets_before_krt_smooth_and_g0():
    pcb, config, _first, _second = _parallel_board()
    disabled = GlossConfig(False, False, False, False)
    with patch("pcb_modification.smooth_octolinear_chains",
               return_value=(0, set(), [], [], {"saved_mm": 0.0})) as smooth:
        outcome = run_final_gloss(
            [], pcb, config, disabled, excluded_net_ids=[1])
    smooth.assert_not_called()
    assert outcome.stats["nets_processed"] == 1
    assert outcome.stats["excluded_net_ids"] == [1]


def test_g3_stage_modules_do_not_rebuild_locked_lists_or_krt_caches():
    for name in ("algorithm.py", "via_mobile.py", "pad_terminals.py",
                 "sliding_nodes.py"):
        with open(os.path.join(REPO, "dgloss", name), encoding="utf-8") as handle:
            source = handle.read()
        assert "locked_nets" not in source
        assert "precompute_net_obstacles" not in source
        assert "remove_net_obstacles_from_cache" not in source


def test_g3_5_each_optional_stage_can_be_disabled_independently():
    targets = {
        "enable_g3_1": ("G3.1", "dgloss.pipeline.move_mobile_vias"),
        "enable_g3_2": ("G3.2", "dgloss.pipeline.optimize_pad_terminals"),
        "enable_g3_3": ("G3.3", "dgloss.pipeline.slide_t_nodes"),
        "enable_g3_4": ("G3.4", "dgloss.pipeline.refine_mobile_vias"),
    }
    for field, (stage, target) in targets.items():
        pcb, config, _first, _second = _parallel_board()
        selected = GlossConfig(**{field: False})
        with patch(target, side_effect=AssertionError("disabled stage ran")):
            outcome = run_post_smooth_gloss([], pcb, config, selected)
        assert outcome.stats["gloss"]["stages"][stage]["enabled"] is False


def test_g3_5_zero_budget_keeps_a_complete_certified_board():
    pcb, config, _segments = _staircase_board()
    before = list(pcb.segments)
    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(budget_seconds=0.0, repeat_until_stable=False))
    assert pcb.segments == before
    assert outcome.stats["gloss"]["budget_expired"]
    assert outcome.stats["connectivity_regressions"] == 0


def test_g4_respects_the_shared_search_budget():
    pcb, config, _segments = _staircase_board()
    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(budget_seconds=0.0))
    assert outcome.stats['g4_passes_completed'] == 0
    assert outcome.stats['g4_stop_reason'] == 'budget'
    assert outcome.stats['saved_mm'] == 0
    assert outcome.stats['g5_valid']


def test_g3_shortens_one_net_without_changing_widths():
    pcb, config, segments = _staircase_board()
    before_length = sum(math.hypot(s.end_x - s.start_x,
                                   s.end_y - s.start_y) for s in pcb.segments)
    results = [{"new_segments": [segments[0]], "new_vias": []}]
    outcome = run_final_gloss(results, pcb, config)
    after_length = sum(math.hypot(s.end_x - s.start_x,
                                  s.end_y - s.start_y) for s in pcb.segments)
    assert after_length < before_length - config.grid_step
    assert all(math.isclose(s.width, 0.2) for s in pcb.segments)
    assert outcome.stats["krt_baseline_saved_mm"] == 0
    assert outcome.stats["saved_mm"] > config.grid_step
    assert outcome.input_strip_segments


def test_g3_krt_adapter_allows_own_terminal_pad():
    """G3 must inherit KRT smooth's same-net terminal-pad semantics."""
    pcb, config, _segments = _staircase_board()
    context = build_gloss_context(pcb, config)
    connector = Segment(1.0, 1.0, 4.0, 2.0, 0.2, "F.Cu", 1)
    assert context.clearance_adapter.connector_clears([connector])


def test_g3_uses_certified_chamfer_when_canonical_bends_are_blocked():
    # Keep exercising the historical chamfer fallback independently.
    with patch("dgloss.algorithm._split_connectors", return_value=()), \
            patch("dgloss.splice_search.search_tracks"):
        _check_blocked_canonical(False)


def test_g3_reaches_octile_minimum_between_two_blocked_canonical_bends():
    _check_blocked_canonical(True)


def _check_blocked_canonical(split):
    pcb, config, original = _blocked_canonical_board()
    before = calculate_route_length(original)
    results = []
    outcome = run_final_gloss(
        results, pcb, config, GlossConfig(enable_multipasses=False))
    result = [s for s in pcb.segments if s.net_id == 1]
    after = calculate_route_length(result)
    diagonals = [s for s in result
                 if math.isclose(abs(s.end_x - s.start_x),
                                 abs(s.end_y - s.start_y), abs_tol=1e-9)]
    assert after < before - config.grid_step
    assert len(result) == 3 and diagonals
    assert abs(diagonals[0].end_x - diagonals[0].start_x) > 1.0
    chamfer_step = result[0].end_x - result[0].start_x
    # The contact refinement may improve the old 0.8 mm grid solution.
    if split:
        assert math.isclose(after, 2 + 5 * math.sqrt(2), abs_tol=1e-9)
    else:
        assert config.grid_step <= chamfer_step <= .8 + 1e-9
    assert build_gloss_context(pcb, config).clearance_adapter.connector_clears(result)
    assert outcome.stats['g5_valid']
    assert outcome.stats["nets_changed"] == 1
    assert outcome.stats["nets_processed"] == 1
    assert outcome.stats["segment_changes"] > 0
    assert outcome.stats["via_changes"] == 0
    visible = [result for result in results
               if result.get("track_gloss_changes")]
    assert len(visible) == 1
    assert visible[0]["cleanup"] == "track_gloss_final_visualization"
    assert visible[0]["new_segments"] == []
    assert all(change.get("stage") == "Final" for kind in ("segments", "vias")
               for change in visible[0]["track_gloss_changes"][kind])


def test_grid_rejection_never_eliminates_a_geometrically_clear_candidate():
    source = Segment(2.0, 1.0, 2.0, 6.0, 0.4, "B.Cu", 1)
    first_leg = Segment(0.0, 0.0, 2.0, 2.0, 0.4, "B.Cu", 1)
    retained = Segment(2.0, 2.0, 2.0, 6.0, 0.4, "B.Cu", 1)
    adapter = types.SimpleNamespace(connector_clears=lambda _segments: True)
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=adapter)

    def grid_check(_context, _obstacles, segments):
        return segments[0] is first_leg

    with patch("dgloss.algorithm._clears_krt_grid", side_effect=grid_check):
        assert _candidate_clears(
            context, object(), [first_leg, retained], "chamfer", [source])

        new_rejected = Segment(3.0, 2.0, 3.0, 6.0, 0.4, "B.Cu", 1)
        assert _candidate_clearance(
            context, object(), [first_leg, new_rejected], "chamfer", [source],
            defer_exact=True)
        assert _candidate_clearance(
            context, object(), [first_leg, retained], "chamfer", [source],
            defer_exact=True)


def test_exact_clearance_certificate_is_carried_by_the_candidate():
    candidate = [Segment(0.0, 0.0, 1.0, 1.0, 0.2, "F.Cu", 1)]
    calls = []
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=types.SimpleNamespace(
            connector_clears=lambda segments: calls.append(segments) or True))

    decision = _candidate_clearance(
        context, object(), candidate, "canonical")

    assert decision
    assert decision.exact_segment_ids == frozenset({id(candidate[0])})
    assert calls == [candidate]


def test_exact_foreign_segment_distance_composes_krt_primitives():
    foreign = Segment(0.0, 0.0, 10.0, 0.0, 0.4, "F.Cu", 2)
    pcb = PCBData(
        BoardInfo({}, ["F.Cu"], (-2.0, -2.0, 12.0, 3.0)),
        {1: Net(1, "N1"), 2: Net(2, "N2")}, {}, [], [foreign], {})

    crossing = _exact_foreign_segment_distance(
        pcb, 1, 5.0, -1.0, 5.0, 1.0, "F.Cu")
    parallel_with_rule = _exact_foreign_segment_distance(
        pcb, 1, 0.0, 1.0, 10.0, 1.0, "F.Cu",
        net_clearances={2: 0.3}, base_clearance=0.1)

    assert math.isclose(crossing, -0.2, abs_tol=1e-12)
    assert math.isclose(parallel_with_rule, 0.6, abs_tol=1e-12)


def test_pad_candidates_are_exact_checked_in_gain_order_until_one_passes():
    pad = _pad("P", 0.0, 0.0, 1)
    chain = [
        Segment(0.0, 0.0, 0.0, 5.0, 0.2, "F.Cu", 1),
        Segment(0.0, 5.0, 5.0, 5.0, 0.2, "F.Cu", 1),
    ]
    best_rejected = [
        Segment(0.0, 0.0, 5.0, 5.0, 0.2, "F.Cu", 1)]
    accepted = [
        Segment(0.0, 0.0, 1.0, 0.0, 0.2, "F.Cu", 1),
        Segment(1.0, 0.0, 5.0, 4.0, 0.2, "F.Cu", 1),
        Segment(5.0, 4.0, 5.0, 5.0, 0.2, "F.Cu", 1),
    ]
    worse_unused = [
        Segment(0.0, 0.0, 2.0, 0.0, 0.2, "F.Cu", 1),
        Segment(2.0, 0.0, 5.0, 3.0, 0.2, "F.Cu", 1),
        Segment(5.0, 3.0, 5.0, 5.0, 0.2, "F.Cu", 1),
    ]
    checked = []
    adapter = types.SimpleNamespace(
        connector_clears=lambda candidate:
        checked.append(candidate) or candidate is accepted)
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=adapter)

    with patch("dgloss.pad_terminals._connector_families",
               return_value=[("canonical", iter((best_rejected, accepted, worse_unused)))]):
        result = _best_pad_connector(
            context, pad, chain, [(0.0, 0.0), (0.0, 5.0), (5.0, 5.0)],
            [], [], object())

    assert result is accepted
    assert checked == [best_rejected, accepted]


def test_g4_exposes_only_the_final_user1_delta():
    pcb, config, _original = _blocked_canonical_board()
    results = []

    run_final_gloss(results, pcb, config)

    visible = [result for result in results
               if result.get("track_gloss_changes")]
    assert len(visible) == 1
    assert visible[0]["cleanup"] == "track_gloss_final_visualization"
    assert all(change.get("stage") == "Final"
               for kind in ("segments", "vias")
               for change in visible[0]["track_gloss_changes"][kind])


def test_g3_5_uses_krt_to_merge_equal_length_collinear_segments():
    segments = [
        Segment(1.0, 1.0, 2.0, 1.0, 0.2, "F.Cu", 1),
        Segment(2.0, 1.0, 3.0, 1.0, 0.2, "F.Cu", 1),
        Segment(3.0, 1.0, 5.0, 1.0, 0.2, "F.Cu", 1),
    ]
    pcb = PCBData(
        BoardInfo({}, ["F.Cu"], (0.0, 0.0, 6.0, 3.0)),
        {1: Net(1, "N1")}, {}, [], list(segments),
        {1: [_pad("A", 1.0, 1.0, 1), _pad("B", 5.0, 1.0, 1)]})
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu"], board_edge_clearance=0.0)
    before = calculate_route_length(pcb.segments)
    results = []

    outcome = run_post_smooth_gloss(
        results, pcb, config, GlossConfig(enable_multipasses=False))

    assert len(pcb.segments) == 1
    assert math.isclose(calculate_route_length(pcb.segments), before,
                        abs_tol=1e-12)
    assert outcome.stats["segments_merged"] == 2
    assert outcome.stats["merge_joints"] == 2
    assert outcome.stats["merge_nets_changed"] == 1
    assert len(outcome.input_strip_segments) == 3
    additions = [segment for result in results
                 for segment in result.get("new_segments", [])]
    assert additions == pcb.segments
    assert not {id(segment) for segment in additions}.intersection(
        id(segment) for segment in outcome.input_strip_segments)
    assert outcome.stats["connectivity_regressions"] == 0


def test_g3_5_reduces_noncollinear_chain_at_equal_length():
    segments = [
        Segment(1.0, 1.0, 2.0, 1.0, 0.2, "F.Cu", 1),
        Segment(2.0, 1.0, 3.0, 2.0, 0.2, "F.Cu", 1),
        Segment(3.0, 2.0, 4.0, 2.0, 0.2, "F.Cu", 1),
    ]
    pcb = PCBData(
        BoardInfo({}, ["F.Cu"], (0.0, 0.0, 6.0, 4.0)),
        {1: Net(1, "N1")}, {}, [], list(segments),
        {1: [_pad("A", 1.0, 1.0, 1), _pad("B", 4.0, 2.0, 1)]})
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu"], board_edge_clearance=0.0)
    before = calculate_route_length(pcb.segments)

    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(enable_multipasses=False))

    assert len(pcb.segments) == 2
    assert math.isclose(calculate_route_length(pcb.segments), before,
                        abs_tol=1e-9)
    assert outcome.stats["equal_length_segment_reduction"] == 1
    assert outcome.stats["segments_merged"] == 0
    assert outcome.stats["connectivity_regressions"] == 0


def test_g3_5_delegates_segment_reduction_to_krt():
    pcb, config, _first, _second = _parallel_board()
    with patch("dgloss.pipeline.merge_collinear_segments",
               return_value=(0, 0, [], [], {
                   "joints": 0, "segs_removed": 0, "segs_added": 0,
                   "nets_skipped_large": 0})) as merge:
        run_post_smooth_gloss(
            [], pcb, config, GlossConfig(enable_multipasses=False))

    assert merge.call_count == 1
    assert merge.call_args.args[2] == {1, 2}


def test_g3_5_segment_reduction_respects_selected_complete_net_scope():
    segments = [
        Segment(1.0, 1.0, 2.0, 1.0, 0.2, "F.Cu", 1),
        Segment(2.0, 1.0, 4.0, 1.0, 0.2, "F.Cu", 1),
        Segment(1.0, 3.0, 2.0, 3.0, 0.2, "F.Cu", 2),
        Segment(2.0, 3.0, 4.0, 3.0, 0.2, "F.Cu", 2),
    ]
    pads = {
        1: [_pad("A", 1.0, 1.0, 1), _pad("B", 4.0, 1.0, 1)],
        2: [_pad("C", 1.0, 3.0, 2), _pad("D", 4.0, 3.0, 2)],
    }
    pcb = PCBData(
        BoardInfo({}, ["F.Cu"], (0.0, 0.0, 5.0, 4.0)),
        {1: Net(1, "N1"), 2: Net(2, "N2")}, {}, [], segments, pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu"], board_edge_clearance=0.0)

    outcome = run_post_smooth_gloss(
        [], pcb, config, GlossConfig(enable_multipasses=False), net_ids=[1])

    assert len([segment for segment in pcb.segments
                if segment.net_id == 1]) == 1
    assert len([segment for segment in pcb.segments
                if segment.net_id == 2]) == 2
    assert {segment.net_id for segment in
            outcome.input_strip_segments} == {1}


def test_g3_5_certifies_only_segments_present_in_the_final_board():
    pcb, config, first, _second = _parallel_board()
    removed_intermediate = Segment(
        2.0, 5.0, 2.01, 5.0, 0.2, "F.Cu", 1)
    changes = GlossChanges(segments=[
        {"old": first, "stage": "G3"},
        {"new": removed_intermediate, "stage": "G3"},
    ])
    context = build_gloss_context(pcb, config)
    grades = {net_id: _grade(pcb, net_id) for net_id in context.net_ids}

    assert math.isclose(
        _validate_final(context, grades,
                        calculate_route_length(pcb.segments), changes),
        calculate_route_length(pcb.segments), abs_tol=1e-12)

    preserved_micro = Segment(
        2.0, 5.0, 2.01, 5.0, 0.2, "F.Cu", 1)
    pcb.segments.append(preserved_micro)
    changes.segments.append({
        "new": preserved_micro, "stage": "G3.5",
        "geometry_preserving": True})
    assert math.isclose(
        _validate_final(context, grades,
                        calculate_route_length(pcb.segments), changes),
        calculate_route_length(pcb.segments), abs_tol=1e-12)


def test_g5_rejects_a_changed_pad_partition_even_if_connectivity_improves():
    pcb, config, _first, _second = _parallel_board()
    context = build_gloss_context(pcb, config, net_ids=[1])
    before = {
        "connected": False, "num_components": 2,
        "disconnected_pads": [(8.0, 5.0)],
        "pad_components": {("A",): 10, ("B",): 20},
    }
    after = {
        "connected": True, "num_components": 1,
        "disconnected_pads": [],
        "pad_components": {("A",): 30, ("B",): 30},
    }
    try:
        with patch("dgloss.pipeline._g5_grade", return_value=after):
            _certify_g5_copper(context, {1: before}, GlossChanges())
    except RuntimeError as exc:
        assert "topology changed" in str(exc)
    else:
        raise AssertionError("G5 accepted a changed pad partition")


def test_g5_rechecks_only_final_non_preserving_copper_with_krt():
    pcb, config, first, _second = _parallel_board()
    context = build_gloss_context(pcb, config, net_ids=[1])
    removed = Segment(2.0, 4.0, 8.0, 4.0, 0.2, "F.Cu", 1)
    preserving = Segment(2.0, 5.0, 8.0, 5.0, 0.2, "F.Cu", 1)
    pcb.segments.append(preserving)
    changes = GlossChanges(segments=[
        {"new": removed, "stage": "G3"},
        {"new": first, "stage": "G3"},
        {"new": preserving, "stage": "G3.5",
         "geometry_preserving": True},
    ])
    checked = []
    context.clearance_adapter.segment_clears = (
        lambda segment: checked.append(segment) or True)

    certified = _certify_g5_copper(
        context, {1: _g5_grade(pcb, 1)}, changes)

    assert checked == [first]
    assert certified == {
        "segments_certified": 1,
        "segments_geometry_preserved": 1,
        "vias_certified": 0,
    }


def test_g5_rejects_final_changed_copper_that_fails_krt_clearance():
    pcb, config, first, _second = _parallel_board()
    context = build_gloss_context(pcb, config, net_ids=[1])
    context.clearance_adapter.segment_clears = lambda _segment: False
    changes = GlossChanges(segments=[{"new": first, "stage": "G3"}])
    try:
        _certify_g5_copper(
            context, {1: _g5_grade(pcb, 1)}, changes)
    except RuntimeError as exc:
        assert "clearance regression" in str(exc)
    else:
        raise AssertionError("G5 accepted copper rejected by KRT")


def test_g5_rejects_changed_mobile_via_attributes():
    pcb, config, _first, _second = _parallel_board()
    old = Via(4.0, 5.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 1)
    moved = Via(4.1, 5.0, 0.6, 0.2, ["F.Cu", "B.Cu"], 1)
    pcb.vias.append(moved)
    context = build_gloss_context(pcb, config, net_ids=[1])
    changes = GlossChanges(vias=[{"old": old, "new": moved, "stage": "G3.1"}])
    try:
        _certify_g5_copper(
            context, {1: _g5_grade(pcb, 1)}, changes)
    except RuntimeError as exc:
        assert "attributes changed" in str(exc)
    else:
        raise AssertionError("G5 accepted changed via attributes")


def test_g3_chamfer_candidates_never_join_axes_at_90_degrees():
    families = list(_chamfer_candidate_families(
        (1.0, 1.0), (6.0, 8.0), "F.Cu", 0.2, 1, 0.1))
    assert len(families) == 2
    for family in families:
        for candidate in family:
            for first, second in zip(candidate, candidate[1:]):
                ux = first.end_x - first.start_x
                uy = first.end_y - first.start_y
                vx = second.end_x - second.start_x
                vy = second.end_y - second.start_y
                assert not math.isclose(ux * vx + uy * vy, 0.0,
                                        abs_tol=1e-9)


def test_g3_adaptive_chamfer_uses_five_grid_cells_then_refines_one_cell():
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=types.SimpleNamespace(
            connector_clears=lambda segments: segments[0].start_x >= 3.0))

    def indexed_candidate(_a, _b, layer, width, net_id, _step, index, _order):
        return [Segment(float(index), 0.0, float(index + 1), 0.0,
                        width, layer, net_id)]

    with patch("dgloss.algorithm._last_positive_chamfer_index",
               return_value=16), \
            patch("dgloss.algorithm._chamfer_candidate_at",
                  side_effect=indexed_candidate), \
            patch("dgloss.algorithm._clears_krt_grid", return_value=False):
        candidates = list(_adaptive_chamfer_candidates(
            context, object(), (0.0, 0.0), (10.0, 10.0),
            "F.Cu", 0.2, 1, 20.0))

    assert [candidate[0].start_x for candidate in candidates] == [3.0, 3.0]


def test_g3_rejects_new_90_degree_corner_at_candidate_boundary():
    points = [(0.0, 0.0), (0.0, 1.0), (3.0, 4.0),
              (4.0, 5.0), (8.0, 5.0)]
    segments = [Segment(*points[i], *points[i + 1], 0.2, "F.Cu", 1)
                for i in range(len(points) - 1)]
    chain = _Chain(segments, points, "F.Cu", 0.2)
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=types.SimpleNamespace(
            connector_clears=lambda _segments: True))

    def only_bad_boundary_candidate(a, b, layer, width, net_id):
        if a == points[0] and b == points[3]:
            yield [Segment(0.0, 0.0, 4.0, 4.0, width, layer, net_id),
                   Segment(4.0, 4.0, 4.0, 5.0, width, layer, net_id)]

    with patch("dgloss.algorithm._candidate_segments",
               side_effect=only_bad_boundary_candidate), \
            patch("dgloss.algorithm._adaptive_chamfer_candidates",
                  return_value=[]), \
            patch("dgloss.algorithm._candidate_clears", return_value=True):
        replacement = _best_chain_replacement(
            context, chain, 1, None, segments, [])
    assert replacement is None


def test_g3_lazy_exact_keeps_micro_guard_before_krt_clearance():
    points = [(0.0, 0.0), (0.0, 2.0), (3.0, 2.0)]
    segments = [Segment(*points[i], *points[i + 1], 0.2, "F.Cu", 1)
                for i in range(len(points) - 1)]
    chain = _Chain(segments, points, "F.Cu", 0.2)
    micro = [
        Segment(0.0, 0.0, 0.025, 0.025, 0.2, "F.Cu", 1),
        Segment(0.025, 0.025, 2.0, 2.0, 0.2, "F.Cu", 1),
        Segment(2.0, 2.0, 3.0, 2.0, 0.2, "F.Cu", 1),
    ]
    valid = [
        Segment(0.0, 0.0, 1.0, 0.0, 0.2, "F.Cu", 1),
        Segment(1.0, 0.0, 3.0, 2.0, 0.2, "F.Cu", 1),
    ]
    checked = []
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=types.SimpleNamespace(
            connector_clears=lambda candidate:
            checked.append(candidate) or True))

    with patch("dgloss.algorithm._candidate_segments",
               return_value=iter((micro, valid))), \
            patch("dgloss.algorithm._adaptive_chamfer_candidates",
                  return_value=[]):
        replacement = _best_chain_replacement(
            context, chain, 1, None, segments, [])

    assert replacement == (segments, valid)
    assert checked == [valid]


def test_g3_lazy_exact_advances_to_next_family_candidate_after_rejection():
    points = [(0.0, 0.0), (0.0, 2.0), (3.0, 2.0)]
    segments = [Segment(*points[i], *points[i + 1], 0.2, "F.Cu", 1)
                for i in range(len(points) - 1)]
    chain = _Chain(segments, points, "F.Cu", 0.2)
    rejected = [
        Segment(0.0, 0.0, 2.0, 2.0, 0.2, "F.Cu", 1),
        Segment(2.0, 2.0, 3.0, 2.0, 0.2, "F.Cu", 1),
    ]
    accepted = [
        Segment(0.0, 0.0, 1.0, 0.0, 0.2, "F.Cu", 1),
        Segment(1.0, 0.0, 3.0, 2.0, 0.2, "F.Cu", 1),
    ]
    checked = []
    context = types.SimpleNamespace(
        coord=types.SimpleNamespace(grid_step=0.1),
        clearance_adapter=types.SimpleNamespace(
            connector_clears=lambda candidate:
            checked.append(candidate) or candidate is accepted))

    with patch("dgloss.algorithm._candidate_segments",
               return_value=iter((rejected, accepted))), \
            patch("dgloss.algorithm._adaptive_chamfer_candidates",
                  return_value=[]):
        replacement = _best_chain_replacement(
            context, chain, 1, None, segments, [])

    assert replacement == (segments, accepted)
    assert checked == [rejected, accepted]


def test_locked_segment_is_unchanged():
    pcb, config, segments = _staircase_board()
    segments[0].locked = True
    before = list(pcb.segments)
    outcome = run_final_gloss([], pcb, config)
    assert pcb.segments == before
    assert outcome.stats["nets_changed"] == 0


def test_g3_keeps_via_position_and_contact_fixed():
    pcb, config, _segments = _staircase_board()
    via = Via(x=2.0, y=2.0, size=0.5, drill=0.2,
              layers=["F.Cu", "B.Cu"], net_id=1)
    pcb.vias.append(via)
    original = (via.x, via.y, via.size, via.drill, tuple(via.layers))
    run_final_gloss([], pcb, config)
    assert (via.x, via.y, via.size, via.drill, tuple(via.layers)) == original
    assert any((math.isclose(s.start_x, via.x) and math.isclose(s.start_y, via.y)) or
               (math.isclose(s.end_x, via.x) and math.isclose(s.end_y, via.y))
               for s in pcb.segments if s.net_id == 1)


def test_g3_1_moves_only_a_simple_two_layer_via_on_krt_grid():
    segments = [
        Segment(1.0, 1.0, 3.0, 1.0, 0.2, "F.Cu", 1),
        Segment(3.0, 1.0, 3.0, 4.0, 0.2, "B.Cu", 1),
    ]
    via = Via(3.0, 1.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 1)
    pads = {1: [_pad("A", 1.0, 1.0, 1),
                _pad("B", 3.0, 4.0, 1, "B.Cu")]}
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 6.0, 6.0)),
        {1: Net(1, "VCC")}, {}, [via], segments, pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu", "B.Cu"], board_edge_clearance=0.0)

    before = calculate_route_length(segments)
    outcome = run_final_gloss([], pcb, config)
    moved = pcb.vias[0]
    after = calculate_route_length(pcb.segments)

    assert outcome.stats["vias_moved"] == 1
    assert after < before - config.grid_step
    assert (moved.x, moved.y) != (via.x, via.y)
    assert math.isclose(moved.x / config.grid_step,
                        round(moved.x / config.grid_step), abs_tol=1e-9)
    assert math.isclose(moved.y / config.grid_step,
                        round(moved.y / config.grid_step), abs_tol=1e-9)
    assert (moved.size, moved.drill, moved.layers, moved.net_id) == \
           (via.size, via.drill, via.layers, via.net_id)
    assert outcome.input_strip_vias == [via]
    assert any(change.get("stage") == "G3.1"
               for change in outcome.changes["vias"])


def test_g3_2_uses_the_native_pad_centre_as_fixed_terminal():
    segments = [
        Segment(1.4, 1.0, 2.0, 1.0, 0.2, "F.Cu", 1),
        Segment(2.0, 1.0, 2.0, 2.0, 0.2, "F.Cu", 1),
        Segment(2.0, 2.0, 4.0, 2.0, 0.2, "F.Cu", 1),
    ]
    pad = _pad("A", 1.0, 1.0, 1)
    pad.size_x = pad.size_y = 0.8
    via = Via(4.0, 2.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 1,
              locked=True)
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 6.0, 4.0)),
        {1: Net(1, "VCC")}, {}, [via], segments, {1: [pad]})
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu", "B.Cu"], board_edge_clearance=0.0)
    context = build_gloss_context(pcb, config)
    before = calculate_route_length(pcb.segments)

    strips, added, changes, stats = optimize_pad_terminals(
        context, [], net_ids=context.net_ids)

    assert stats["pads_changed"] == 1
    assert calculate_route_length(pcb.segments) < before - config.grid_step
    assert any(pos in ((segment.start_x, segment.start_y),
                       (segment.end_x, segment.end_y))
               for segment in pcb.segments for pos in [(pad.global_x,
                                                         pad.global_y)])
    touching = [segment for segment in pcb.segments
                if (pad.global_x, pad.global_y) in
                ((segment.start_x, segment.start_y),
                 (segment.end_x, segment.end_y))]
    assert len(touching) == 1
    assert strips == segments and added
    assert all(change.get("stage") == "G3.2"
               for change in changes.segments)


def test_g3_3_slides_only_the_t_branch_and_keeps_rail_identity():
    rail_left = Segment(1.0, 2.0, 3.0, 2.0, 0.2, "F.Cu", 1)
    rail_right = Segment(3.0, 2.0, 7.0, 2.0, 0.2, "F.Cu", 1)
    branch = Segment(3.0, 2.0, 4.0, 1.0, 0.2, "F.Cu", 1)
    branch_tail = Segment(4.0, 1.0, 6.0, 1.0, 0.2, "F.Cu", 1)
    pads = {1: [_pad("L", 1.0, 2.0, 1),
                _pad("R", 7.0, 2.0, 1),
                _pad("B", 6.0, 1.0, 1)]}
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 8.0, 6.0)),
        {1: Net(1, "N1")}, {}, [],
        [rail_left, rail_right, branch, branch_tail], pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu", "B.Cu"], board_edge_clearance=0.0)
    context = build_gloss_context(pcb, config)

    strips, added, changes, stats = slide_t_nodes(
        context, [], net_ids=context.net_ids)

    assert stats["t_branches_slid"] == 1
    assert rail_left in pcb.segments and rail_right in pcb.segments
    assert id(rail_left) == id(pcb.segments[0])
    assert id(rail_right) == id(pcb.segments[1])
    assert branch not in pcb.segments and branch_tail not in pcb.segments
    assert strips == [branch, branch_tail]
    assert len(added) == 1
    moved = added[0]
    assert {(moved.start_x, moved.start_y),
            (moved.end_x, moved.end_y)} == {(6.0, 1.0), (6.0, 2.0)}
    rail_vector = (rail_right.end_x - rail_right.start_x,
                   rail_right.end_y - rail_right.start_y)
    branch_vector = (moved.end_x - moved.start_x,
                     moved.end_y - moved.start_y)
    assert rail_vector[0] * branch_vector[0] + \
           rail_vector[1] * branch_vector[1] == 0.0
    assert all(change.get("stage") == "G3.3"
               for change in changes.segments)


def test_g3_3_pad_or_via_at_node_has_priority_over_sliding():
    rails = [Segment(1.0, 2.0, 3.0, 2.0, 0.2, "F.Cu", 1),
             Segment(3.0, 2.0, 7.0, 2.0, 0.2, "F.Cu", 1)]
    branch = Segment(3.0, 2.0, 6.0, 5.0, 0.2, "F.Cu", 1)
    via = Via(3.0, 2.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 1)
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 8.0, 6.0)),
        {1: Net(1, "N1")}, {}, [via], rails + [branch], {1: []})
    config = GridRouteConfig(clearance=0.1, grid_step=0.1,
                             layers=["F.Cu", "B.Cu"])
    context = build_gloss_context(pcb, config)

    _strips, _added, _changes, stats = slide_t_nodes(
        context, [], net_ids=context.net_ids)

    assert stats["t_branches_slid"] == 0
    assert pcb.segments == rails + [branch]


def test_g3_3_experiment_slides_noncollinear_t_and_cleans_old_right_angle():
    rail = Segment(3.0, 3.0, 7.0, 3.0, 0.2, "F.Cu", 1)
    residual = Segment(3.0, 3.0, 3.0, 7.0, 0.2, "F.Cu", 1)
    branch = Segment(3.0, 3.0, 4.0, 2.0, 0.2, "F.Cu", 1)
    tail = Segment(4.0, 2.0, 6.0, 2.0, 0.2, "F.Cu", 1)
    pads = {1: [_pad("R", 7.0, 3.0, 1),
                _pad("U", 3.0, 7.0, 1),
                _pad("B", 6.0, 2.0, 1)]}
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 9.0, 9.0)),
        {1: Net(1, "N1")}, {}, [], [rail, residual, branch, tail], pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu", "B.Cu"], board_edge_clearance=0.0)
    context = build_gloss_context(pcb, config)
    before = calculate_route_length(pcb.segments)

    strips, added, _changes, stats = slide_t_nodes(
        context, [], net_ids=context.net_ids)

    assert stats["noncollinear_t_slid"] == 1
    assert stats["right_angles_cleaned"] == 1
    assert calculate_route_length(pcb.segments) < before - config.grid_step
    assert branch in strips and tail in strips
    assert rail in strips and residual in strips
    assert added

    incidence = defaultdict(list)
    for segment in pcb.segments:
        for point in ((segment.start_x, segment.start_y),
                      (segment.end_x, segment.end_y)):
            other = ((segment.end_x, segment.end_y)
                     if point == (segment.start_x, segment.start_y)
                     else (segment.start_x, segment.start_y))
            incidence[pos_key(*point)].append(
                (other[0] - point[0], other[1] - point[1]))
    assert not any(len(vectors) == 2 and math.isclose(
        vectors[0][0] * vectors[1][0] +
        vectors[0][1] * vectors[1][1], 0.0, abs_tol=1e-9)
        for vectors in incidence.values())


def test_g3_3_noncollinear_t_variant_can_be_disabled():
    rail = Segment(3.0, 3.0, 7.0, 3.0, 0.2, "F.Cu", 1)
    residual = Segment(3.0, 3.0, 3.0, 7.0, 0.2, "F.Cu", 1)
    branch = Segment(3.0, 3.0, 4.0, 2.0, 0.2, "F.Cu", 1)
    tail = Segment(4.0, 2.0, 6.0, 2.0, 0.2, "F.Cu", 1)
    pads = {1: [_pad("R", 7.0, 3.0, 1),
                _pad("U", 3.0, 7.0, 1),
                _pad("B", 6.0, 2.0, 1)]}
    original = [rail, residual, branch, tail]
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 9.0, 9.0)),
        {1: Net(1, "N1")}, {}, [], list(original), pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu", "B.Cu"], board_edge_clearance=0.0)

    _strips, _added, _changes, stats = slide_t_nodes(
        build_gloss_context(pcb, config), [], net_ids=[1],
        allow_noncollinear=False)

    assert stats["noncollinear_t_slid"] == 0
    assert pcb.segments == original


def test_g3_4_optimizes_both_complete_portions_around_mobile_via():
    paths = [
        ([(1.0, 1.0), (3.0, 1.0), (4.0, 2.0), (4.0, 4.0)], "F.Cu"),
        ([(4.0, 4.0), (5.0, 5.0), (7.0, 5.0), (7.0, 8.0)], "B.Cu"),
    ]
    segments = [
        Segment(*vertices[index], *vertices[index + 1], 0.2, layer, 1)
        for vertices, layer in paths
        for index in range(len(vertices) - 1)
    ]
    via = Via(4.0, 4.0, 0.5, 0.2, ["F.Cu", "B.Cu"], 1,
              free=True, tenting_attrs={"tenting": "(front yes)"})
    pads = {1: [_pad("A", 1.0, 1.0, 1),
                _pad("B", 7.0, 8.0, 1, "B.Cu")]}
    pcb = PCBData(
        BoardInfo({}, ["F.Cu", "B.Cu"], (0.0, 0.0, 10.0, 10.0)),
        {1: Net(1, "N1")}, {}, [via], segments, pads)
    config = GridRouteConfig(
        track_width=0.2, clearance=0.1, grid_step=0.1,
        layers=["F.Cu", "B.Cu"], board_edge_clearance=0.0)
    context = build_gloss_context(pcb, config)
    before = calculate_route_length(pcb.segments)

    with patch("dgloss.algorithm._clears_krt_grid", return_value=False) as grid, \
            patch.object(context.clearance_adapter, "connector_clears", return_value=False) as exact:
        _blocked_in, _blocked_out, _blocked_changes, blocked = \
            refine_mobile_vias(context, [], net_ids=context.net_ids)
    grid.assert_not_called()
    assert exact.call_count > 0
    assert blocked["vias_moved"] == 0

    _s1, _v1, _c1, g31 = move_mobile_vias(
        context, [], net_ids=context.net_ids)
    input_vias, emitted, changes, g34 = refine_mobile_vias(
        context, [], net_ids=context.net_ids)

    assert g31["vias_moved"] == 0
    assert g34["vias_moved"] == 1
    assert g34["saved_mm"] > config.grid_step
    assert calculate_route_length(pcb.segments) < before - config.grid_step
    assert input_vias == [via]
    assert {id(segment) for segment in g34["segment_strips"]} == \
           {id(segment) for segment in segments}
    assert len(emitted) == 1 and emitted[0] is pcb.vias[0]
    assert (emitted[0].size, emitted[0].drill, emitted[0].layers,
            emitted[0].net_id, emitted[0].free,
            emitted[0].tenting_attrs) == \
           (via.size, via.drill, via.layers, via.net_id, via.free,
            via.tenting_attrs)
    assert all(change.get("stage") == "G3.4"
               for change in changes.segments + changes.vias)


def test_g3_comparison_uses_identical_input_and_reports_timing():
    pcb, config, _segments = _staircase_board()
    rows = compare_smoothers(pcb, config, net_ids=[1])
    assert len(rows) == 1
    row = rows[0]
    assert row["initial_mm"] > row["krt_final_mm"]
    assert row["initial_mm"] > row["dgloss_final_mm"]
    assert row["krt_valid"] and row["dgloss_valid"]
    assert row["dgloss_preparation_ms"] >= 0
    assert row["dgloss_ms"] >= 0
    table = format_comparison_table(rows)
    assert "KRT gain" in table and "dgloss gain" in table


def test_gloss_failure_restores_exact_krt_custody():
    pcb, config, first, _second = _parallel_board()
    results = [{"new_segments": [first], "new_vias": []}]
    board_ids = [id(s) for s in pcb.segments]
    result_ids = [id(s) for s in results[0]["new_segments"]]
    with patch("dgloss.pipeline.build_gloss_context",
               side_effect=RuntimeError("synthetic failure")):
        outcome = run_final_gloss(results, pcb, config)
    assert [id(s) for s in pcb.segments] == board_ids
    assert [id(s) for s in results[0]["new_segments"]] == result_ids
    assert len(results) == 1
    assert outcome.stats["gloss_errors"] == 1


def test_g1_is_lazy_and_dashes_old_copper():
    fake = types.SimpleNamespace(User_1=1)

    class EmptyBoard:
        def GetLayerName(self, layer): return "User.1"
        def GetDrawings(self): return []

    with patch.dict(sys.modules, {"pcbnew": fake}):
        assert add_changes_to_board(
            EmptyBoard(), {"segments": [], "vias": []}) == 0
    parts = _line_parts((0.0, 0.0), (1.0, 0.0), dash=0.2, gap=0.1)
    assert len(parts) == 4
    assert parts[0] == ((0.0, 0.0), (0.2, 0.0))
    assert parts[-1][1][0] <= 1.0 + 1e-12


def test_empty_g1_result_clears_the_previous_owned_overlay():
    fake = types.SimpleNamespace(User_1=1, User_2=2)

    class Drawing:
        def __init__(self, layer): self.layer = layer
        def GetLayer(self): return self.layer

    class Board:
        def __init__(self):
            self.drawings = [Drawing(1), Drawing(2)]
            self.modified = False
        def GetLayerName(self, layer):
            return "TrackGloss Changes" if layer == 1 else "Measurements"
        def GetDrawings(self): return self.drawings
        def RemoveNative(self, item): self.drawings.remove(item)
        def SetModified(self): self.modified = True

    board = Board()
    with patch.dict(sys.modules, {"pcbnew": fake}):
        assert add_changes_to_board(
            board, {"segments": [], "vias": []}) == 0
    assert [item.GetLayer() for item in board.drawings] == [2]
    assert board.modified


def test_g1_renames_a_free_layer_and_draws_changes():
    class Shape:
        def __init__(self, board):
            self.layer = None

        def SetShape(self, value): self.shape = value
        def SetStart(self, value): self.start = value
        def SetEnd(self, value): self.end = value
        def SetWidth(self, value): self.width = value
        def SetLayer(self, value): self.layer = value
        def GetLayer(self): return self.layer

    fake = types.ModuleType("pcbnew")
    for i in range(1, 10):
        setattr(fake, f"User_{i}", i)
    fake.PCB_SHAPE = Shape
    fake.SHAPE_T_SEGMENT = 1
    fake.VECTOR2I = lambda x, y: (x, y)

    class Board:
        def __init__(self):
            self.names = {i: f"User.{i}" for i in range(1, 10)}
            self.drawings = []
            self.modified = False

        def GetLayerName(self, layer): return self.names[layer]
        def SetLayerName(self, layer, name): self.names[layer] = name
        def GetEnabledLayers(self): return self
        def Contains(self, layer): return layer == fake.User_1
        def GetDrawings(self): return self.drawings
        def Add(self, item): self.drawings.append(item)
        def RemoveNative(self, item): self.drawings.remove(item)
        def SetModified(self): self.modified = True

    old = Segment(1.0, 1.0, 2.0, 1.0, 0.2, "F.Cu", 1)
    new = Segment(1.0, 1.0, 2.0, 1.0, 0.6, "F.Cu", 1)
    board = Board()
    with patch.dict(sys.modules, {"pcbnew": fake}):
        count = add_changes_to_board(
            board, {"segments": [{"old": old, "new": new}], "vias": []})
    assert count == len(board.drawings) and count > 1
    assert board.names[fake.User_1] == "TrackGloss Changes"
    assert board.modified


def test_add_layer_user_enables_missing_user1_without_overwriting_content():
    class LayerSet:
        def __init__(self): self.layers = set()
        def Contains(self, layer): return layer in self.layers
        def AddLayer(self, layer): self.layers.add(layer)

    fake = types.SimpleNamespace(User_1=101)

    class Board:
        def __init__(self):
            self.enabled = LayerSet()
            self.visible = LayerSet()
            self.names = {101: "User.1"}
            self.count = 0
        def GetDrawings(self): return []
        def GetLayerName(self, layer): return self.names[layer]
        def SetLayerName(self, layer, name): self.names[layer] = name
        def GetUserDefinedLayerCount(self): return self.count
        def SetUserDefinedLayerCount(self, count): self.count = count
        def GetEnabledLayers(self): return self.enabled
        def SetEnabledLayers(self, layers): self.enabled = layers
        def GetVisibleLayers(self): return self.visible
        def SetVisibleLayers(self, layers): self.visible = layers

    board = Board()
    assert add_layer_user(board, fake, "G3") == 101
    assert board.count == 1
    assert board.enabled.Contains(101) and board.visible.Contains(101)
    assert board.names[101] == "TrackGloss Changes"


def test_g4_disables_owned_intermediate_layers_without_deleting_drawings():
    class LayerSet:
        def __init__(self, layers): self.layers = set(layers)
        def Contains(self, layer): return layer in self.layers
        def RemoveLayer(self, layer): self.layers.remove(layer)

    fake = types.SimpleNamespace(**{f"User_{i}": i for i in range(1, 7)})

    class Board:
        def __init__(self):
            self.enabled = LayerSet(range(1, 7))
            self.visible = LayerSet(range(1, 7))
            self.names = {
                1: "TrackGloss Changes", 2: "TrackGloss G3.1",
                3: "TrackGloss G3.2", 4: "User notes",
                5: "TrackGloss G3.4", 6: "TrackGloss G3.5",
            }
            self.drawings = [object(), object()]
        def GetLayerName(self, layer): return self.names[layer]
        def GetEnabledLayers(self): return self.enabled
        def SetEnabledLayers(self, layers): self.enabled = layers
        def GetVisibleLayers(self): return self.visible
        def SetVisibleLayers(self, layers): self.visible = layers

    board = Board()
    before = list(board.drawings)
    disable_intermediate_layers(board, fake)
    assert board.enabled.layers == {1, 4}
    assert board.visible.layers == {1, 4}
    assert board.drawings == before


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items())
             if name.startswith("test_") and callable(value)]
    for test in tests:
        print(test.__name__)
        test()
        print("  PASS")
    print("ALL PASS")
