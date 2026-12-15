"""Exercise grouped recovery with real G5 and controlled native findings."""
import json
from threading import get_ident

import pytest

from dgloss.finish_subset import NativeTrials
from dgloss.transaction import GlossOutcome
from kicad_krt_gloss import final_drc
from kicad_krt_gloss.drc_groups import grouped, implicated_rows
from tests.test_recovery_v52 import example


def test_scan_cache_requires_identical_input(tmp_path, monkeypatch):
    file = tmp_path / "demo.kicad_pcb"
    file.write_bytes(b"board")
    calls = []

    def scan(cli, path):
        calls.append(path)
        data = dict(violations=[], unconnected_items=[], schematic_parity=[])
        path.with_suffix(".json").write_text(json.dumps(data))
        return final_drc.findings(data)

    monkeypatch.setattr(final_drc, "run_drc", scan)
    cached = final_drc._cached_scan("cli")
    cached(file)
    file.with_suffix(".json").write_bytes(b"stale")
    assert not cached(file)
    assert json.loads(file.with_suffix(".json").read_bytes())["violations"] == []
    for ext in [".kicad_pro", ".kicad_dru", ".kicad_pcb"]:
        file.with_suffix(ext).write_bytes(b"changed")
        cached(file)
    assert len(calls) == 4


def test_witness_requires_layer_net_and_endpoint():
    _, _, changes = example()
    row = next(r for r in changes.segments if "new" in r)
    s = row["new"]
    obj = dict(description="Track [1] on F.Cu", pos=dict(x=s.end_x, y=s.end_y))
    def match():
        report = [("violations", json.dumps(dict(items=[obj])))]
        return list(implicated_rows([row], [report], {1: "1"}))
    assert match() == [id(row)]
    obj["description"] = "Track [1] on B.Cu"
    assert not match()
    obj["description"] = "Track [10] on F.Cu"
    assert not match()


@pytest.mark.parametrize("bad", [{1, 3}, set(), {1, 2, 3, 4}])
def test_batch_uses_only_exact_winning_certificate(tmp_path, bad):
    pcb, config, delta = example()
    out = GlossOutcome(visual_changes=delta.as_dict(), stats={"before_mm": 24})
    trials = NativeTrials(pcb, config, [], out)
    assert trials.reject(set(pcb.nets))
    out._drc_board = []
    main = get_ident()
    checks = []

    def render(source, dest):
        assert get_ident() == main
        dest.write_text(json.dumps(sorted(s.net_id for s in out.input_strip_segments)))

    def scan(path):
        assert get_ident() != main
        return json.loads(path.read_text())

    def check(report, path):
        assert get_ident() == main
        assert report == sorted(s.net_id for s in out.input_strip_segments)
        checks.append(report)
        if bad.intersection(report):
            return True
        out._drc_board = report
        return False

    f = tmp_path / "before" / "test.kicad_pcb"
    # The full proposal must have failed for recovery to run.
    bad = bad | {4}
    witness = dict(description="Track [4] on F.Cu", pos=dict(x=2, y=8))
    reports = [[("violations", json.dumps(dict(items=[witness])))]]
    grouped(trials, {n: str(n) for n in pcb.nets}, reports, set(), [f, f], render, scan, check)
    assert out._drc_board == sorted(set(pcb.nets) - bad)
    assert out.stats["native_drc_rejected_nets"] == sorted(bad)
    if bad == {4}:
        assert checks == [[1, 2, 3]]



def test_zone_only_mask_witness_uses_nearest_front_track_with_ties():
    _, _, delta = example()
    rows = [r for r in delta.segments if "new" in r]
    rows[0]["new"].layer = "B.Cu"
    issue = dict(description="Front solder mask aperture bridges items", items=[
        dict(description="NPTH pad of J1", pos=dict(x=3, y=2)),
        dict(description="Zone [GND]", pos=dict(x=8, y=8))])
    reports = [[("violations", json.dumps(issue))]]
    assert set(implicated_rows(rows, reports, {n: str(n) for n in (1, 2, 3, 4)})) == {id(rows[1]), id(rows[2])}


def test_drc_fails_closed_if_rules_change_during_scan(tmp_path, monkeypatch):
    board = tmp_path / "demo.kicad_pcb"
    board.write_bytes(b"board")

    def change(cli, path):
        path.with_suffix(".kicad_dru").write_bytes(b"new rules")
        return {}

    monkeypatch.setattr(final_drc, "run_drc", change)
    with pytest.raises(ValueError, match="input changed"):
        final_drc._cached_scan("cli")(board)


def test_concurrent_trials_never_combine_two_individual_certificates(tmp_path, monkeypatch):
    from threading import Barrier
    from kicad_krt_gloss import drc_groups
    monkeypatch.setattr(drc_groups.os, "cpu_count", lambda: 2)
    pcb, config, delta = example((1, 2))
    out = GlossOutcome(visual_changes=delta.as_dict(), stats={"before_mm": 12})
    trials = NativeTrials(pcb, config, [], out)
    assert trials.reject({1, 2})
    barrier = Barrier(2)
    folders = set()

    def scan(path):
        folders.add(path.parent)
        barrier.wait(timeout=10)
        return path.read_text()

    def render(_, path):
        path.write_text(str(out.input_strip_segments[0].net_id))

    def check(report, path):
        out._drc_board = report
        return False

    items = [dict(description=f"Track [{i}] on F.Cu", pos=dict(x=2, y=i*2)) for i in (1, 2)]
    reports = [[("violations", json.dumps(dict(items=items)))]]
    f = tmp_path / "before" / "test.kicad_pcb"
    grouped(trials, {1: "1", 2: "2"}, reports, {frozenset()}, [f, f], render, scan, check)
    assert len(folders) == 2
    assert out._drc_board == "1"
    assert out.stats["native_drc_rejected_nets"] == [2]


def test_multilayer_branch_recovery_keeps_trying_after_one_gain(tmp_path):
    pcb, config, delta = example((1, 1, 1, 1, 2))
    for row in delta.segments[9:12]:
        row.get("new", row.get("old")).layer = "B.Cu"
    pcb.board_info.copper_layers = ["F.Cu", "B.Cu"]
    config.layers = ["F.Cu", "B.Cu"]
    out = GlossOutcome(visual_changes=delta.as_dict(), stats={"before_mm": 30})
    trials = NativeTrials(pcb, config, [], out)
    assert trials.reject({1, 2})

    def render(_, path):
        path.write_text(json.dumps(sorted(s.start_y for s in out.input_strip_segments)))

    def check(report, path):
        if not set(report) <= {2, 4}:
            return True
        out._drc_board = report
        return False

    f = tmp_path / "before" / "test.kicad_pcb"
    grouped(trials, {1: "1", 2: "2"}, [], {frozenset()}, [f, f], render,
            lambda p: json.loads(p.read_text()), check)
    assert out._drc_board == [2, 4]


@pytest.mark.parametrize("limit", [2, 4, 8])
def test_marginal_readmissions_stop_only_after_certified_winner(tmp_path, monkeypatch, limit):
    from kicad_krt_gloss import drc_groups
    assert drc_groups.MARGINAL_FAILURE_LIMIT == 4
    monkeypatch.setattr(drc_groups, "MARGINAL_FAILURE_LIMIT", limit)
    pcb, config, delta = example((1, 2, 3, 4, 5, 6))
    out = GlossOutcome(visual_changes=delta.as_dict(), stats={"before_mm": 36})
    trials = NativeTrials(pcb, config, [], out)
    assert trials.reject(set(pcb.nets))
    out._drc_board = "certified"
    checks = []
    items = [dict(description=f"Track [{n}] on F.Cu", pos=dict(x=2, y=n*2))
             for n in pcb.nets]
    reports = [[("violations", json.dumps(dict(items=items)))]]
    f = tmp_path / "before" / "test.kicad_pcb"
    grouped(trials, {n: str(n) for n in pcb.nets}, reports, set(), [f, f],
            lambda src, path: path.write_text("test"), lambda p: True,
            lambda report, path: checks.append(report) or True)
    assert len(checks) == min(limit, 6)
    assert out.stats["recovery_marginal_skipped"] == max(0, 6 - limit)
    assert out._drc_board == "certified"


def test_recovery_protects_large_gain_and_pad():
    from kicad_krt_gloss.retry_gain import RetryGain
    pcb, config, delta = example()
    out = GlossOutcome(visual_changes=delta.as_dict(), stats={})
    gain = RetryGain(NativeTrials(pcb, config, [], out), [2])
    ids = frozenset(map(id, delta.segments))
    assert gain.rank(1, set(), ids)[0]
    assert not gain.rank(2, set(), ids)[0]
    delta.segments[2]["new"].end_x -= .11
    assert not gain.rank(1, set(), ids)[0]
    assert gain.rank(1, ids, ids)[0]
