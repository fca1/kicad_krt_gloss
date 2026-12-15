from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import gloss  # configure the private KRT runtime
from dgloss import GlossConfig
from dgloss.transaction import GlossOutcome
from kicad_krt_gloss import convergence as loop, preferences, final_drc


@pytest.mark.parametrize("threshold", [0, 4, 5, 40, -1, 41])
def test_threshold_and_migration(threshold):
    profile = dict(g4_min_gain_percent=threshold, g4_max_passes=3)
    saved = preferences.validated(profile, {"g4_min_gain_percent": 10})
    assert saved == {"g4_min_gain_percent": threshold if 0 <= threshold <= 40 else 10}
    if not 0 <= threshold <= 40:
        with pytest.raises(ValueError):
            GlossConfig(g4_min_gain_percent=threshold)


def trial(length):
    return [], GlossOutcome(stats=dict(before_mm=100., after_mm=length, nets_in_scope=2))


@pytest.fixture
def run(monkeypatch):
    clock = [0.]
    monkeypatch.setattr(loop, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(loop, "_signature", lambda r, out: out.stats["after_mm"])
    monkeypatch.setattr(loop, "finish", lambda b, i, c, o, r, out, **kw: (r, out))
    adapter = SimpleNamespace(check_board=Mock(), changed_nets=lambda *args: set())

    def solve(*steps, center=False, threshold=10):
        options = GlossConfig(center_tracks=center, g4_min_gain_percent=threshold)
        monkeypatch.setattr(loop, "_cycle", Mock(side_effect=steps))
        return loop.complete(adapter, None, None, None, options, *trial(90.), {}, 0., 20.)[1].stats
    return solve, clock, adapter


@pytest.mark.parametrize("threshold,lengths,reason", [
    (10, [89.], "marginal_gain"), (40, [86.], "marginal_gain"),
    (0, [89.9, 89.9], "stable"), (5, [89., 89.], "stable"), (5, [89., 90.], "cycle")])
def test_keep_validated_gain_and_stop(run, threshold, lengths, reason):
    solve, _, adapter = run
    stats = solve(*map(trial, lengths), threshold=threshold)
    assert stats["after_mm"] == lengths[0]
    assert stats["global_stop"] == reason
    assert adapter.check_board.call_count == 2


def test_timeout_discards_late_result_then_centers_once(run, monkeypatch):
    solve, clock, adapter = run

    def validate(*args):
        clock[0] += 11

    def center(b, i, c, options, results, outcome, scope):
        assert final_drc._deadline.get() is None
        clock[0] += 3
        return results, outcome

    adapter.check_board.side_effect = validate
    monkeypatch.setattr(loop, "_last_center", center)
    stats = solve(trial(85.), center=True)
    assert stats["global_stop"] == "budget"
    assert stats["global_cycles"] == 1
    assert stats["after_mm"] == 90.
    assert stats["center_seconds"] == 3.


def test_timeout_during_first_drc_no_unverified_apply(run):
    solve, _, adapter = run
    adapter.check_board.side_effect = TimeoutError
    stats = solve()
    assert stats["global_cycles"] == 0
    assert stats["before_mm"] == stats["after_mm"]


def test_native_scan_keeps_absolute_deadline_in_worker(monkeypatch, tmp_path):
    monkeypatch.setattr(final_drc, "perf_counter", lambda: 21.)
    with final_drc.time_limit(20.):
        scan = final_drc._limited_scan()
    with pytest.raises(TimeoutError):
        scan("cli", tmp_path / "board.kicad_pcb")


def test_recovery_worker_stops_at_same_deadline(monkeypatch, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(final_drc, "perf_counter", lambda: 21.)
    with final_drc.time_limit(20.):
        scan = final_drc._cached_scan("cli")
    with ThreadPoolExecutor(1) as pool, pytest.raises(TimeoutError):
        pool.submit(scan, tmp_path / "board.kicad_pcb").result()


def test_first_cycle_can_expire_before_search():
    from dgloss import run_final_gloss
    data = SimpleNamespace(segments=[], vias=[])
    results = []
    out = run_final_gloss(results, data, None, GlossConfig(), wall_deadline=0.)
    assert out.stats["native_timeout"]
    assert not out.stats["g5_valid"]
    assert not results


def test_rejected_center_leaves_validated_checkpoint(run, monkeypatch):
    solve, _, _ = run
    monkeypatch.setattr(loop, "_last_center", Mock(side_effect=ValueError("rejected")))
    stats = solve(trial(89.), center=True)
    assert stats["after_mm"] == 89.
    assert stats["final_center_error"] == "rejected"


@pytest.mark.parametrize("values,expected,reason", [
    ([(4,.4), (2,.3), (2,0.)], 90.5, "stable"),
    ([(4,.4), (2,.3), (3,.3)], 90., "no_gain"),
    ([(4,.4), (2,.3), (2,.3)], 90., "no_gain")])
def test_geometry_after_drc_drives_acceptance(run, monkeypatch, values, expected, reason):
    solve, _, adapter = run
    states = [loop.Quality(bends=n, gaps={"a": g}) for n, g in values]
    monkeypatch.setattr(loop, "_quality", Mock(side_effect=states))
    # Better spacing can cost length. An extra bend cannot buy a shorter cycle.
    length = 85. if values[-1][0] == 3 else 90.5
    stats = solve(trial(length), trial(length))
    assert adapter.check_board.call_count == 2
    assert stats["global_stop"] == reason
    assert stats["after_mm"] == expected
