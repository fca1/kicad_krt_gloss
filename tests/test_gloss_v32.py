"""Board-independent bend reduction and time sharing contracts."""
from types import SimpleNamespace

import pytest

import gloss  # configure private KRT imports
from dgloss import algorithm
from dgloss.krt_api import Segment


def tracks(*points):
    return [Segment(*a, *b, .2, "F.Cu", 1) for a, b in zip(points, points[1:])]


@pytest.mark.parametrize("dx,dy", [(1, 0), (0, 1), (-1, 0), (0, -1)])
def test_subgrid_saving_can_remove_a_bend_but_needs_both_certificates(dx, dy):
    points = [(1., 1.), (1 + .1*(dx-dy), 1 + .1*(dx+dy)), (1 + .2*dx, 1 + .2*dy)]
    source = tracks(*points)
    chain = algorithm._Chain(source, points, "F.Cu", .2)
    for clear, connected in [(False, True), (True, False), (True, True)]:
        ctx = SimpleNamespace(
            coord=SimpleNamespace(grid_step=.1), certify_whole_board=True,
            clearance_adapter=SimpleNamespace(connector_clears=lambda candidate: clear))
        edit = algorithm._best_chain_replacement(
            ctx, chain, 1, None, source, [], accept_replacement=lambda old, new: connected)
        if clear and connected:
            assert edit[0] == source and len(edit[1]) == 1
            assert 0 < (algorithm.calculate_route_length(source) -
                        algorithm.calculate_route_length(edit[1])) < .1
        else:
            assert edit is None


def test_blocked_whole_chain_keeps_equal_length_subspan_available():
    points = [(0, 0), (1, 0), (2, 1), (3, 1), (4, 2)]
    source = tracks(*points)
    chain = algorithm._Chain(source, points, "F.Cu", .2)

    def clear(candidate):
        return candidate[-1].end_x <= 3

    ctx = SimpleNamespace(
        coord=SimpleNamespace(grid_step=.1), certify_whole_board=True,
        clearance_adapter=SimpleNamespace(connector_clears=clear))
    removed, added = algorithm._best_chain_replacement(ctx, chain, 1, None, source, [])
    assert removed == source[:3] and len(added) == 2
    assert algorithm.calculate_route_length(added) == pytest.approx(
        algorithm.calculate_route_length(removed))


def test_dag_counts_turn_at_shared_anchor_in_both_traversal_directions():
    a, b, c = (0, 0), (1, 0), (3, 1)
    for prefix in (tracks(a, b), tracks(b, a)):
        # Both routes have two records and one internal bend, but only
        # the second continues straight at the end of the fixed prefix.
        dogleg = tracks(b, (2, 1), c)
        aligned = tracks(b, (2, 0), c)
        edges = {0: [(1, prefix, False, 1., None)],
                 1: [(2, path, True, algorithm.calculate_route_length(path), key)
                     for key, path in enumerate((dogleg, aligned))]}
        prepared = {}
        assert algorithm._shortest_path(edges, [a, b, c], set(), prepared)[-1][1][4] == 1
        assert algorithm._shortest_path(edges, [a, b, c], {1}, prepared)[-1][1][4] == 0


def test_scheduling_preserves_ties_and_reuses_unspent_time(monkeypatch):
    from dgloss import width_transitions
    clock = [0.]
    calls = []

    def probe(context, net, current, vias, deadline):
        calls.append((net, deadline))
        clock[0] += 1.

    empty = SimpleNamespace(segments=lambda n: [], vias=lambda n: [])
    pcb = SimpleNamespace(segments=[], zones=[SimpleNamespace(net_id=n) for n in (2, 1, 2)])
    ctx = SimpleNamespace(pcb_data=pcb, certify_whole_board=True, editable_segment_ids=None)
    monkeypatch.setattr(algorithm, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(algorithm, "board_views", lambda pcb: empty)
    monkeypatch.setattr(algorithm, "_scheduled_chains", lambda *args: [])
    monkeypatch.setattr(width_transitions, "transition_replacement", probe)
    algorithm.shorten_routes(ctx, [], deadline=12., net_ids=[2, 4, 3, 1])
    assert calls == [(4, 3.), (3, 1 + 11/3), (1, 7.), (2, 12.)]
