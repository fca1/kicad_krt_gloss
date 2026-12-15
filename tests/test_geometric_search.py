"""Geometric invariants of the post-processing search."""

import math
from types import SimpleNamespace as NS

import pytest

import gloss  # Configure the KRT runtime before importing the engine.

from dgloss.arc_fit import fit
from dgloss.arc_search import candidates
from dgloss.finish_geometry import descending_lattice, path_grows, quality
from dgloss.finish_refine import turns
from dgloss.krt_api import Segment
from dgloss.splice_search import corner_cuts, splice_paths


def tracks(points, width):
    return [Segment(a.real, a.imag, b.real, b.imag, width, "F.Cu", 1)
            for a, b in zip(points, points[1:])]


def test_graph_prefers_two_fewer_bends_to_a_subgrid_shortcut():
    from dgloss.algorithm import _shortest_path
    from dgloss.krt_api import calculate_route_length
    def edge(points, label):
        path = tracks(points, .2)
        return (1, path, True, calculate_route_length(path), label)
    simple = edge([0j, .3+.3j, 3.7+.3j, 4+0j], "simple")
    short = edge([0j, .1+.1j, 1+.1j, 1.1+.2j, 3.8+.2j, 4+0j], "short")
    assert 0 < simple[3] - short[3] < .1
    edges = {0: [short, simple]}
    points = [(0., 0.), (4., 0.)]
    assert _shortest_path(edges, points, set(), bend_cost=.1)[0][1] == simple
    assert _shortest_path(edges, points, {"simple"}, bend_cost=.1)[0][1] == short


@pytest.mark.parametrize("scale", [.1, 1, 10, 100])
@pytest.mark.parametrize("rotation", [1, 1j, -1, -1j])
def test_arc_error_scales_with_the_source_copper(scale, rotation):
    points = [0j, .4-.4j, .425-.4j, .45-.425j, .475-.425j, .5-.45j, 1-.45j]
    points = [rotation * scale * p + 10j for p in points]
    bend = fit(points, tracks(points, .2 * scale))
    assert bend
    assert bend.error == pytest.approx(.008943375 * scale, abs=1e-6)
    assert bend.saved == pytest.approx(.01284008 * scale, abs=1e-6)
    assert fit(points, tracks(points, .01 * scale)) is None


def test_long_staircase_is_considered_as_a_whole(monkeypatch):
    points = [0j]
    for _ in range(20):
        points.extend((points[-1] + 1, points[-1] + 2 + 1j))
    edges = tracks(points, .2)
    board = NS(segments=edges, vias=[], zones=[], nets={1: NS(name="a")},
               pads_by_net={}, board_info=NS(copper_layers=["F.Cu"]))
    examined = []
    monkeypatch.setattr("dgloss.arc_search.fit", lambda p, s: examined.append(len(s)))
    candidates(board, board, [1], [], [], math.inf)
    assert examined[0] == len(edges)


def test_native_angles_distinguish_one_nm_from_collinearity():
    assert turns(tracks([0j, 10, 20], .2), [], []) == (0, 0)
    assert turns(tracks([0j, 10, 20 + .000001j], .2), [], []) == (0, 1)
    for dx, expected in ((-1, (1, 1)), (0, (0, 1)), (1, (0, 0))):
        path = ((0, 0), (10000000, 0), (10000000 + dx, 10000000))
        assert quality(path, (None, None))[1:3] == expected


def test_lattice_visits_extrema_and_respects_pitch():
    assert list(descending_lattice(3, 23, 6)) == [23, 17, 11, 5, 3]
    assert list(descending_lattice(4, 3, 1)) == []
    path = ((0, 0), (100, 0), (100, 100))
    routes = list(corner_cuts(path, 10, math.inf))
    assert ((0, 0), (10, 0), (100, 90), (100, 100)) in routes
    assert all(math.dist(a, b) >= 10 for route in routes for a, b in zip(route, route[1:]))
    assert not list(corner_cuts(path, 10, 0))


def test_internal_splice_can_cross_more_than_seven_edges():
    path = tuple((i * 100, (i % 2) * 100) for i in range(11))
    expected = (path[0], path[1], path[9], path[10])
    assert expected in splice_paths(path, (None, None), 10, 10, math.inf)


def test_same_rounded_length_is_not_a_proof_of_equal_copper():
    straight = ((0, 0), (577, 0))
    diagonal = ((0, 0), (408, 408))
    assert round(math.hypot(408, 408)) == 577
    assert path_grows(diagonal, straight)
    assert not path_grows(straight, diagonal)
    assert not path_grows(straight, ((0, 0), (222, 0), (577, 0)))


def test_search_budget_is_shared_between_passes(monkeypatch):
    from dgloss.config import GlossConfig
    from kicad_krt_gloss import guarded_smd
    from dgloss.transaction import GlossOutcome

    budgets = []

    def spend(board, initial, config, options, results, outcome, **scope):
        budgets.append(options.budget_seconds)
        outcome.stats["search_ms"] += options.budget_seconds * 1000
        return results, outcome

    monkeypatch.setattr(guarded_smd, "_finish_smd", spend)
    options = GlossConfig(budget_seconds=1)
    outcome = GlossOutcome(stats={"search_ms": 750})
    for _ in range(2):
        guarded_smd.finish(None, None, None, options, [], outcome)
    assert budgets == [.25]
    assert options.budget_seconds == 1


def test_chamfer_does_not_jump_an_obstructed_cell(monkeypatch):
    from dgloss import algorithm
    context = NS(coord=NS(grid_step=1), clearance_adapter=NS(connector_clears=lambda s: False))
    probes = []

    def clear(context, obstacles, segments):
        length = math.dist((segments[1].start_x, segments[1].start_y),
                           (segments[1].end_x, segments[1].end_y))
        probes.append(round(length / math.sqrt(2)))
        return probes[-1] != 3

    monkeypatch.setattr(algorithm, "_clears_krt_grid", clear)
    routes = list(algorithm._adaptive_chamfer_candidates(
        context, [], (0, 0), (10.2, 10.2), "F.Cu", .2, 1, 21))
    assert len(routes) == 2
    assert probes == [1, 2, 3, 1, 2, 3]
