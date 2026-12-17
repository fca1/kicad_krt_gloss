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


def test_visible_entry_can_spend_only_the_improved_pad_half_width():
    from dgloss.context import build_gloss_context
    from dgloss.finish_search import fit_tracks
    from dgloss.finish_thermals import ThermalContacts
    for slack, allowed in ((.6, True), (.3, False)):
        pcb, config = connector()
        points = [(4-slack, 2), (5-slack, 3), (5, 3), (8, 6)]
        pcb.segments = [Segment(*a, *b, .2, "F.Cu", 1) for a, b in zip(points, points[1:])]
        original = geometry(pcb)
        ctx = build_gloss_context(pcb, config, [1])
        ctx.finish_pad_gain = ctx.finish_extra_mm = 0
        ctx.thermal_contacts = ThermalContacts(pcb, ctx.clearance_adapter)
        fit_tracks(ctx, 1, GlossConfig(), float("inf"), entries_only=True)
        if allowed:
            assert 0 < ctx.finish_extra_mm <= .4
            assert ctx.finish_pad_gain == 1
            assert len(pcb.segments) == 3
            assert pcb.segments[-1].start_y == pcb.segments[-1].end_y == 6.
        else:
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


def test_exit_angle_is_measured_at_pad_boundary():
    from dgloss.finish_geometry import native
    from dgloss.finish_terminals import exit_error, pad_axis, preserves_exit

    pcb, _ = connector()
    terminal = pad_axis(pcb.pads_by_net[1], native((8, 6)), "F.Cu")
    # Both starts are hidden inside the same pad. Only the exposed edges differ.
    def error(points):
        return exit_error(tuple(map(native, points)), terminal)

    axial = error([(8, 6), (8.2, 6.2), (10, 6.2)])
    diagonal = error([(8, 6), (8.2, 6), (9.2, 7)])
    assert axial == 0
    assert math.isclose(diagonal, math.sqrt(0.5))
    assert preserves_exit(diagonal, axial)
    assert not preserves_exit(axial, diagonal)


def test_paste_domain_depends_on_physical_layer_and_protection():
    from types import SimpleNamespace
    from dgloss.finish_paste import PasteDomain
    from dgloss.krt_api import Via

    pcb, _ = connector()
    pad = pcb.pads_by_net[1][0]
    pcb.paste_apertures = [SimpleNamespace(
        source="pad", layer="F.Paste", shape_pad=pad, bounds=(7, 5.6, 9, 6.4)
    )]
    domain = PasteDomain(pcb)
    via = Via(9.1, 6, 0.4, 0.2, ["F.Cu", "B.Cu"], 2)
    assert not domain.allows(via)
    via.x = 9.3
    assert domain.allows(via)
    via.x = 8
    via.via_type, via.layers = "buried", ["In1.Cu", "In2.Cu"]
    assert domain.allows(via)
    via.via_type = "through"
    via.tenting_attrs = {"capping": "yes"}
    assert not domain.allows(via)
    via.tenting_attrs["filling"] = "yes"
    assert domain.allows(via)


def test_single_selected_diagonal_is_refit_at_its_smd_pad():
    from dgloss.finish_terminals import visible_entries

    pcb, config = connector()
    seed = Segment(4, 2, 8, 6, 0.2, "F.Cu", 1)
    other = Segment(1, 1, 2, 1, 0.2, "F.Cu", 2)
    pcb.segments = [seed, other]
    pad = pcb.pads_by_net[1][0]
    pad.size_x, pad.size_y = 1.0, 0.8
    key = id(pad), "F.Cu"
    assert math.isclose(visible_entries([seed], [pad])[key], math.sqrt(0.5))
    outcome = run_final_gloss(
        [],
        pcb,
        config,
        GlossConfig(budget_seconds=2),
        net_ids=[1],
        seed_segments=[seed],
    )
    assert outcome.stats["g5_valid"]
    assert outcome.stats["elementary_branches"] == 1
    assert outcome.stats["pad_entries_aligned"] == 1
    assert other in pcb.segments
    assert visible_entries([s for s in pcb.segments if s.net_id == 1], [pad])[key] == 0


def test_span_shortening_cannot_hide_a_worse_exit_across_a_pad_stub():
    from dgloss.finish_terminals import entries_allow

    pcb, _ = connector()
    pad = pcb.pads_by_net[1][0]
    stub = Segment(8, 6, 8.2, 6.2, 0.2, "F.Cu", 1)
    axial = Segment(8.2, 6.2, 10, 6.2, 0.2, "F.Cu", 1)
    oblique = Segment(8.2, 6.2, 10, 8, 0.2, "F.Cu", 1)
    assert not entries_allow([pad], [stub, axial], [stub, oblique])
    assert entries_allow([pad], [stub, oblique], [stub, axial])


def test_multi_net_certificate_can_retain_only_the_unaffected_finish(monkeypatch):
    from dgloss import finish_engine
    from dgloss.certification import TopologyChange

    pcb, config = connector()
    originals = [
        Segment(2, 5, 4, 5, 0.2, "F.Cu", 2),
        Segment(4, 5, 8, 9, 0.2, "F.Cu", 2),
    ]
    pcb.segments.extend(originals)
    pcb.pads_by_net[2] = [
        Pad("J2", "1", 8, 9, 0, 0, 2, 0.8, "rect", ["F.Cu"], 2, "other")
    ]
    certify = finish_engine._certify_g5_copper

    def reject_second_net(context, baseline, delta, *, grade):
        if any(row["new"].net_id == 2 for row in delta.segments if "new" in row):
            raise TopologyChange(2)
        return certify(context, baseline, delta, grade=grade)

    monkeypatch.setattr(finish_engine, "_certify_g5_copper", reject_second_net)
    stats = run(pcb, config)
    assert stats["g5_rejected_nets"] == [2]
    assert stats["nets_changed"] == stats["pad_entries_aligned"] == 1
    assert [s for s in pcb.segments if s.net_id == 2] == originals


def test_public_gloss_aligns_an_smd_without_spending_length_or_bends():
    from dgloss import run_final_gloss as run_public
    from dgloss.finish_refine import turns
    from dgloss.finish_terminals import visible_entries

    pcb, config = connector()
    pads = pcb.pads_by_net[1]
    before = turns(pcb.segments, [], pads)
    result = run_public([], pcb, config, GlossConfig(budget_seconds=2),
                        seed_segments=[pcb.segments[0]])
    assert result.stats["g5_valid"]
    assert abs(result.stats["saved_mm"]) < 1e-8
    assert turns(pcb.segments, [], pads) == before
    assert visible_entries(pcb.segments, pads)[id(pads[0]), "F.Cu"] == 0


def test_public_gloss_keeps_a_single_diagonal_when_an_axial_entry_needs_two_bends():
    from dgloss import run_final_gloss as run_public

    pcb, config = connector()
    seed = Segment(4, 2, 8, 6, 0.2, "F.Cu", 1)
    pcb.segments = [seed]
    pad = pcb.pads_by_net[1][0]
    pad.size_x, pad.size_y = 1.0, 0.8
    result = run_public([], pcb, config, GlossConfig(budget_seconds=2),
                        seed_segments=[seed])
    assert result.stats["g5_valid"]
    assert result.stats["elementary_branches"] == 1
    assert pcb.segments == [seed]

def test_smd_finish_honours_the_surviving_v1_branch_and_preserves_copper():
    pcb, config = connector()
    original = list(pcb.segments)
    # La diagonale seule peut désormais s'aligner sans déplacer son ancre.
    selected = {id(original[1])}
    outcome = run_final_gloss([], pcb, config, GlossConfig(budget_seconds=2),
                              editable_ids=selected, smd_only=True)
    assert outcome.stats["g5_valid"] and outcome.stats["pad_entries_aligned"] == 1
    assert any(s is original[0] for s in pcb.segments)
    assert all(row.get("old") is not original[0] for row in outcome.visual_changes["segments"])
    assert outcome.stats["saved_mm"] < 0
    pcb, config = connector()
    original = list(pcb.segments)
    outcome = run_final_gloss([], pcb, config, GlossConfig(budget_seconds=2),
                              editable_ids={id(s) for s in original}, smd_only=True)
    assert outcome.stats["g5_valid"] and outcome.stats["pad_entries_aligned"] == 1
    assert len(pcb.segments) == len(original) and abs(outcome.stats["saved_mm"]) < 1e-9

def test_smd_restarts_on_native_v1_coordinates_without_mutating_its_fallback():
    from copy import copy
    from types import SimpleNamespace
    from kicad_krt_gloss.guarded_smd import _after_v1

    pcb, _ = connector()
    original = pcb.segments[0]
    replacement = copy(original)
    replacement.end_x += 0.0000003
    outcome = SimpleNamespace(visual_changes={
        "segments": [{"old": original}, {"new": replacement}], "vias": []})
    data, added, via_edits = _after_v1(pcb, outcome)
    assert added[0].end_x == original.end_x
    assert data.segments[-1] is added[0]
    assert replacement.end_x > original.end_x and pcb.segments[0] is original
    assert via_edits == []


def test_exit_on_first_nanometre_agrees_with_serialized_measurement(monkeypatch):
    from pathlib import Path
    from dgloss import smd_metrics
    from dgloss.finish_terminals import exit_error, pad_axis, visible_entries

    pcb, _ = connector()
    pad = pcb.pads_by_net[1][0]
    pad.global_x = pad.global_y = 0
    pad.layers = ["*.Cu"]
    monkeypatch.setattr(smd_metrics, "parse_kicad_pcb", lambda _, *, guide_layer: pcb)
    terminal = pad_axis([pad], (0, 0), "F.Cu")
    for nm, degrees in ((1, 45), (2, 0)):
        x = 1_000_000 + nm
        path = [(0, 0), (x, 0), (x + 1_000_000, 1_000_000)]
        pcb.segments = [
            Segment(a / 1e6, b / 1e6, c / 1e6, d / 1e6, .2, "F.Cu", 1)
            for (a, b), (c, d) in zip(path, path[1:])
        ]
        error = exit_error(path, terminal)
        assert math.isclose(error, math.sin(math.radians(degrees)))
        assert visible_entries(pcb.segments, [pad]) == {(id(pad), "F.Cu"): error}
        assert list(smd_metrics.measure(Path(__file__))[1].values()) == [degrees]


def test_smd_pad_bounds_match_exact_krt_for_rotated_and_custom_copper():
    from dgloss.splice_search import expanded_pad, touches_pad
    from dgloss.krt_api import segment_pad_gap

    pcb, _ = connector()
    pad = pcb.pads_by_net[1][0]
    pad.rect_rotation = 45
    for polygons in ([], [[(5, 5), (6, 5), (6, 6), (5, 6)]]):
        pad.polygons = polygons
        for width in (.1, .4):
            bounds = [expanded_pad(pad, width / 2)]
            for step in range(81):
                y = 4 + step * .05
                segment = Segment(4, y, 10, y, width, "F.Cu", 1)
                exact = segment_pad_gap(4, y, 10, y, pad) <= width / 2
                assert touches_pad(segment, bounds) == exact


def test_off_center_exit_is_protected_but_two_exits_are_ambiguous():
    from dgloss.finish_terminals import visible_entries, entries_allow

    pcb, _ = connector()
    pads = pcb.pads_by_net[1]
    axial = Segment(8, 6.005, 10, 6.005, .2, "F.Cu", 1)
    diagonal = Segment(8, 6.005, 10, 8.005, .2, "F.Cu", 1)
    assert visible_entries([axial], pads) == {(id(pads[0]), "F.Cu"): 0}
    assert not entries_allow(pads, [axial], [diagonal])
    assert not visible_entries([axial, diagonal], pads)
    assert not entries_allow(pads, [axial], [axial, diagonal])


def test_smd_search_visits_only_chains_owning_a_unique_improvable_exit(monkeypatch):
    from types import SimpleNamespace
    from dgloss import splice_search

    pcb, _ = connector()
    diagonal = Segment(8, 6.005, 10, 8.005, .2, "F.Cu", 1)
    remote = Segment(20, 20, 22, 22, .2, "F.Cu", 1)
    pcb.segments = [remote, diagonal]
    context = SimpleNamespace(pcb_data=pcb, editable_segment_ids=set(map(id, pcb.segments)))
    visited = []
    monkeypatch.setattr(splice_search, "improve_chain",
                        lambda ctx, net, chain, *a, **kw: visited.extend(chain.segments))
    splice_search.search_tracks(context, 1, GlossConfig(), math.inf, smd_only=True)
    assert visited == [diagonal]


def test_smd_finish_aligns_diagonal_independently_of_segmentation():
    from dgloss.finish_refine import turns
    from dgloss.finish_terminals import visible_entries

    outputs = []
    for step in (4, 2):
        pcb, config = connector()
        pads = pcb.pads_by_net[1]
        pcb.segments = [Segment(i, i-2, i+step, i+step-2, .2, "F.Cu", 1)
                        for i in range(4, 8, step)]
        result = run_final_gloss([], pcb, config, GlossConfig(budget_seconds=2), smd_only=True)
        assert result.stats["g5_valid"] and result.stats["pad_entries_aligned"] == 1
        assert visible_entries(pcb.segments, pads)[id(pads[0]), "F.Cu"] == 0
        assert turns(pcb.segments, [], pads) == (0, 2)
        assert result.stats["saved_mm"] < -pads[0].size_y / 2
        outputs.append(geometry(pcb))
        repeat = run_final_gloss([], pcb, config, GlossConfig(budget_seconds=2), smd_only=True)
        assert repeat.stats["g5_valid"] and geometry(pcb) == outputs[-1]
    assert outputs[0] == outputs[1]


def test_smd_finish_preserves_blocked_or_ineligible_diagonals():
    for blocked, square, enabled in ((True, False, True), (False, True, True),
                                     (False, False, False)):
        pcb, config = connector(blocked=blocked)
        if square:
            pcb.pads_by_net[1][0].size_x = .8
        pcb.segments = [pcb.segments[-1]]
        original = geometry(pcb)
        options = GlossConfig(budget_seconds=2, optimize_pad_approaches=enabled)
        result = run_final_gloss([], pcb, config, options, smd_only=True)
        assert result.stats["g5_valid"] and geometry(pcb) == original
