"""Preserve native decisions and exact broad-phase results across retries."""
from types import SimpleNamespace as NS

import numpy as np
import pytest

from dgloss.clearance_preparation import _window_indices, _near_indices
from kicad_krt_gloss.board_adapter import rule_snapshot
from kicad_krt_gloss.retry_render import NativeRetries, _split


def test_rule_snapshot_is_private_and_rechecks_before_apply():
    values = {"min_track_width": 0.1}
    board = NS(live_rules_provider=values.copy)
    view, verify = rule_snapshot(board)
    query = view.live_rules_provider()
    query.clear()
    assert view.live_rules_provider() == values
    verify()
    values["min_track_width"] = 0.2
    assert view.live_rules_provider()["min_track_width"] == 0.1
    assert board.live_rules_provider()["min_track_width"] == 0.2
    with pytest.raises(ValueError):
        verify()


def test_via_neighborhood_matches_vector_filter_at_all_boundaries():
    rng = np.random.default_rng(591)
    cache = {}
    for count in (0, 3, 10, 800):
        table = rng.uniform(-5., 5., (count, 4))
        table[:, 2:] = table[:, :2] + abs(table[:, 2:]) * .125
        if count:
            table[0] = (-np.inf, -np.inf, np.inf, np.inf)
        for q in [None, (-2., -2., 2., 2.), *table[1:12], *rng.uniform(0., .1, (100, 4))]:
            if q is not None:
                q = (min(q[0], q[2]), min(q[1], q[3]), max(q[0], q[2]), max(q[1], q[3]))
            assert list(_window_indices(table.T, q, cache, 't')) == list(_near_indices(table, q))


def _board(*nets):
    return (b'(kicad_pcb\n' + b''.join(
        b'\t(segment\n\t\t(net "' + n.encode() + b'")\n\t)\n' for n in nets) + b')\n')


def test_render_rejects_noncontiguous_or_unrecognized_copper():
    assert _split(_board('a', 'b', 'a')) is None
    assert _split(_board('a').replace(b'(net "a")', b'(net 1)')) is None
    assert _split(_board('a', 'b').replace(b'\n\t(segment', b'\n\t(gr_text)\n\t(segment')) is None
    assert _split(_board('a').replace(b'\n', b'\r\n')) is not None


def test_recovery_rechecks_native_winner_and_rejects_stale_source(tmp_path):
    source, target = tmp_path / 'source', tmp_path / 'target'
    source.write_bytes(_board('a'))
    outcome = NS(input_strip_segments=[], changes={'vias': []})
    def render(src, dst):
        dst.write_bytes(src.read_bytes())
    retry = NativeRetries({1: 'a'}, [], outcome, render)
    retry(source, target)
    retry(source, target)
    assert retry.hits == 1
    outcome._drc_board = NS(pcb=target.read_bytes())
    retry.verify(source, target)
    outcome._drc_board.pcb = b'different'
    with pytest.raises(ValueError):
        retry.verify(source, target)
    source.write_bytes(_board('b'))
    with pytest.raises(ValueError):
        retry(source, target)
