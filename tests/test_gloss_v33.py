"""V3.3 tradeoffs, geometric guides and independent DRC conflicts."""
import json
import math
from types import SimpleNamespace

import pytest

import gloss  # configure private KRT imports
from dgloss import algorithm, pad_terminals
from dgloss.krt_api import Segment, calculate_route_length
from dgloss.finish_subset import NativeTrials
from kicad_krt_gloss import final_drc


def tracks(*points, net=1):
    return [Segment(*a, *b, .2, "F.Cu", net) for a, b in zip(points, points[1:])]


def test_pareto_keeps_two_paths_in_same_direction_and_reprices_after_rejection():
    a, b = (0, 0), (10, 0)
    points = [a, (5, 6), b]
    alternatives = [
        tracks(a, (1, 0), (1.9, .9), (9.1, .9), b),
        tracks(a, (1, 1), (9, 1), b),
        tracks(a, (1.2, 1.2), (8.8, 1.2), b),
    ]
    edges = {0: [(2, path, True, calculate_route_length(path), i)
                 for i, path in enumerate(alternatives)]}
    cache = {}

    def pick(fraction, blocked=()):
        return algorithm._shortest_path(
            edges, points, set(blocked), cache, tradeoff=fraction)[0][1][-1]

    assert pick(0.) == 0
    assert pick(.01) == 0
    assert pick(.02) == 1
    assert pick(.02, [1]) == 0
    assert pick(.02, [0, 1]) == 2
    assert pick(.02) == 1
    # A shorter input leaves insufficient headroom for the same compromise.
    points[1] = (5, 1)
    assert pick(.02) == 0


def test_dominated_prefix_is_discarded_regardless_of_order():
    costs = [(3., 1, 3), (2., 2, 3), (4., 1, 2), (3., 1, 2), (2., 3, 5)]
    for order in (costs, reversed(costs)):
        front = []
        for cost in order:
            algorithm._insert_label(front, cost, None, None)
        assert sorted(label[0] for label in front) == [(2., 2, 3), (3., 1, 2)]


@pytest.mark.parametrize("rotate", range(4))
@pytest.mark.parametrize("reflection", [-1, 1])
def test_two_bends_slide_through_off_grid_guide(rotate, reflection):
    def transform(x, y):
        y *= reflection
        for _ in range(rotate):
            x, y = -y, x
        return 10 + x, 10 + y

    a, b = transform(0, 0), transform(8, 3)
    guide = transform(2.237, 1)
    paths = list(algorithm._split_connectors(a, b, "F.Cu", .2, 1, .1, [guide]))
    assert any(math.dist((p[0].end_x, p[0].end_y), transform(1.237, 0)) < 1e-9
               for p in paths)
    for path in paths:
        assert calculate_route_length(path) == pytest.approx(5 + 3*math.sqrt(2))
        assert min(calculate_route_length([s]) for s in path) >= .1 - 1e-9


@pytest.mark.parametrize("clear", [False, True])
@pytest.mark.parametrize("connected", [False, True])
def test_equal_length_pad_prefix_must_reduce_a_real_turn(clear, connected):
    a, b, c = (1, 1), (2, 1), (3, 2)
    ctx = SimpleNamespace(
        coord=SimpleNamespace(grid_step=.1), certify_whole_board=True,
        pcb_data=SimpleNamespace(pads_by_net={}),
        clearance_adapter=SimpleNamespace(connector_clears=lambda candidate: clear))
    pad = SimpleNamespace(global_x=1, global_y=1)
    for end in [(4, 2), (4, 3)]:
        result = pad_terminals._best_pad_connector(
            ctx, pad, tracks(a, b, c), [a, b, c], tracks(c, end), [], None,
            accept_replacement=lambda old, new: connected)
        assert bool(result) == (clear and connected and end == (4, 2))


def test_partial_recovery_excludes_moving_vias_planes_and_implicated_nets():
    old, replacements = [], []
    for net in range(1, 6):
        old.extend(tracks((0, 0), (1, 1), (2, 0), net=net))
        replacements.extend(tracks((0, 0), (2, 0), net=net))
    via = SimpleNamespace(net_id=4, x=1., y=1.)
    pcb = SimpleNamespace(segments=old, vias=[via], pads_by_net={},
                          zones=[SimpleNamespace(net_id=3)])
    changes = dict(segments=[{"old": s} for s in old] + [{"new": s} for s in replacements],
                   vias=[{"old": via, "new": via}])
    trials = NativeTrials(pcb, None, [], SimpleNamespace(stats={}, visual_changes=changes))
    assert list(trials.compact_subsets({2})) == [{2, 3, 4}, {2, 3, 4, 5}]


@pytest.mark.parametrize("safe", [False, True])
def test_recovery_after_independent_conflicts_still_requires_full_drc(tmp_path, monkeypatch, safe):
    board = tmp_path / "source.kicad_pcb"
    board.write_text("(kicad_pcb)")
    issue = dict(type="clearance", description="gap", severity="error", items=[])

    class Trials:
        nets = {1, 2, 3, 4}
        retained = nets
        outcome = SimpleNamespace(stats={})

        def reject(self, nets):
            self.retained = self.nets - nets
            self.outcome.stats["nets_changed"] = len(self.retained)
            return True

        def compact_subsets(self, implicated):
            yield {1, 3}

        def nearby_subsets(self, findings):
            return ()

    trials = Trials()

    def run(cli, path):
        retained = set(json.loads(path.read_text()))
        bad = bool(retained and (not safe or retained & {1, 3}))
        report = dict(violations=[issue] if bad else [], unconnected_items=[], schematic_parity=[])
        path.with_suffix(".json").write_text(json.dumps(report))
        return final_drc.findings(report)

    monkeypatch.setattr(final_drc, "cli_path", lambda: "unused")
    monkeypatch.setattr(final_drc, "run_drc", run)

    def certify():
        final_drc.certify(board, lambda p: p.write_text("[]"),
                          lambda _, p: p.write_text(json.dumps(sorted(trials.retained))),
                          trials=trials, names={n: str(n) for n in trials.nets})

    if safe:
        certify()
        assert trials.retained == {2, 4}
        assert trials.outcome.stats["native_drc_comparisons"][-1]["unresolved"] == {}
    else:
        with pytest.raises(ValueError, match="DRC rejected"):
            certify()


def test_spatial_recovery_considers_removed_tracks_and_moved_vias():
    via = SimpleNamespace(net_id=3, x=50., y=0., size=.4)
    moved = SimpleNamespace(net_id=3, x=60., y=0., size=.4)
    changes = dict(
        segments=[{"old": tracks((0, 0), (1, 0), net=1)[0]},
                  {"new": tracks((2, 0), (3, 0), net=1)[0]},
                  {"new": tracks((0, 1), (1, 1), net=2)[0]},
                  {"new": tracks((45, 0), (46, 0), net=4)[0]},
                  {"new": tracks((100, 0), (101, 0), net=5)[0]}],
        vias=[{"old": via, "new": moved}])
    trials = NativeTrials(None, None, [], SimpleNamespace(stats={}, visual_changes=changes))

    def report(points):
        items = [{"pos": {"x": x, "y": y}} for x, y in points]
        return {("violations", json.dumps({"items": items})): 1}

    findings = report([(.5, .1), (60, 0)])
    assert list(trials.nearby_subsets(findings)) == [{1, 3}, {1, 2, 3, 4}]
    assert list(trials.nearby_subsets(report([]))) == []
    dense = report([(x, 0) for x in range(65)])
    assert next(trials.nearby_subsets(dense)) == {1, 3, 4}
    tied = report([(.5, .5)])
    assert list(trials.nearby_subsets(tied)) == [{1, 2}, {1, 2, 4}, {1, 2, 3, 4}]


def test_dominated_continuation_can_become_optimal_after_an_exact_rejection():
    points = [(0, 0), (1, 0), (2, 0)]
    straight = tracks(points[0], points[-1])
    detour = tracks(points[0], (.5, .5), (1., .5), (1.5, 0), points[-1])
    edges = {0: [(2, path, True, calculate_route_length(path), i)
                 for i, path in enumerate([straight, detour])]}
    cache = {}
    for excluded, expected in [(set(), 0), ({0}, 1), (set(), 0)]:
        chosen = algorithm._shortest_path(edges, points, excluded, cache, tradeoff=.02)
        assert chosen[0][1][4] == expected
    assert algorithm._shortest_path(edges, points, {0, 1}, cache, tradeoff=.02) == []


def test_pareto_front_matches_exhaustive_enumeration():
    from itertools import product

    # Each stage offers a direct route and a shorter but more complex
    # alternative around an obstacle. Costs below are synthetic DAG weights.
    points = [(i * 4, 0) for i in range(8)]
    edges = {}
    for i, (a, b) in enumerate(zip(points, points[1:])):
        x = a[0]
        detour = tracks(a, (x + .5, 0), (x + 1, .5), (x + 2, .5), (x + 2.5, 0), b)
        edges[i] = [(i + 1, tracks(a, b), True, 4., i * 2),
                    (i + 1, detour, True, 4. - (i + 1) / 100, i * 2 + 1)]
    cache = {}
    for excluded in [set(), {1, 3}, {2, 5, 9}]:
        scores = [(sum(e[3] for e in path), sum(len(e[1]) - 1 for e in path))
                  for path in product(*edges.values()) if not any(e[4] in excluded for e in path)]
        shortest = min(scores)[0]
        for fraction in (0., .02, .10, .25, .75, 1.):
            limit = shortest + fraction * (28. - shortest)
            expected = min((b, d) for d, b in scores if d <= limit + 1e-12)
            path = algorithm._shortest_path(edges, points, excluded, cache, tradeoff=fraction)
            assert sum(len(e[1]) - 1 for _, e in path) == expected[0]
            assert sum(e[3] for _, e in path) == pytest.approx(expected[1])
