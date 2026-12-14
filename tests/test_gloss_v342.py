"""Regression coverage for whole-withdrawal aliases, look-ahead and zone views."""
import json
from types import SimpleNamespace as NS

import pytest

import gloss
from dgloss import zone_windows
from kicad_krt_gloss import file_finish, final_drc


def report(fail=False):
    items = [dict(description="Pad [A]"), dict(description="Track [B]")]
    issue = dict(type="clearance", description="gap", items=items)
    return dict(violations=[issue] if fail else [], unconnected_items=[], schematic_parity=[])


class Cascade:
    nets = {1, 2, 3, 4}

    def __init__(self):
        self.outcome = NS(stats={})
        self.results = [1, 2, 3, 4]
        self.calls = []
        self.withdrawal_path = []

    def reject(self, requested):
        self.calls.append(set(requested))
        self.withdrawal_path = [frozenset(requested)]
        effective = set(requested)
        if 1 in requested:
            effective.add(3)
            self.withdrawal_path.append(frozenset(effective))
        self.results[:] = sorted(self.nets - effective)
        self.outcome.stats = dict(native_drc_rejected_nets=sorted(effective))
        return True

    def improved_pad_nets(self, excluded):
        return [1]


def install_scan(monkeypatch, admit):
    checked = []

    def scan(cli, path):
        contents = json.loads(path.read_text())
        checked.append(contents)
        bad = 1 in contents and (2 in contents or not admit)
        data = report(bad)
        path.with_suffix(".json").write_text(json.dumps(data))
        return final_drc.findings(data)

    monkeypatch.setattr(final_drc, "cli_path", lambda: "cli")
    monkeypatch.setattr(final_drc, "run_drc", scan)
    return checked


@pytest.mark.parametrize("parallel", [False, True])
@pytest.mark.parametrize("admit", [False, True])
def test_recovery_order_and_exact_winning_report(tmp_path, monkeypatch, parallel, admit):
    trials = Cascade()
    checked = install_scan(monkeypatch, admit)
    source = tmp_path / "input.kicad_pcb"
    final_drc.certify(
        source, lambda p: p.write_text("[]"),
        lambda _, p: p.write_text(json.dumps(trials.results)),
        trials=trials, names={1: "A", 2: "B", 3: "C", 4: "D"}, parallel_pads=parallel)
    assert trials.calls[:2] == [{1, 2}, {2, 3}]
    assert len(trials.calls) == len({frozenset(c) for c in trials.calls})
    assert checked.count([4]) == 1
    # Net 2 is safe if 1 failed. Net 3 is blocked by 1's withdrawal
    # and must be tried again once 1 is restored.
    assert trials.results == ([1, 3, 4] if admit else [2, 4])
    assert trials.outcome.stats["native_drc_rejected_nets"] == ([2] if admit else [1, 3])
    assert json.loads(trials.outcome._drc_board.pcb) == trials.results
    assert json.loads(trials.outcome._drc_board.report) == report(False)


def test_cli_publishes_certified_board_after_failed_readmission(tmp_path, monkeypatch):
    trials = Cascade()
    install_scan(monkeypatch, False)
    src, dst = tmp_path / "input.kicad_pcb", tmp_path / "output.kicad_pcb"
    src.write_text("[]")
    monkeypatch.setattr(file_finish, "NativeTrials", lambda *args: trials)
    monkeypatch.setattr(file_finish, "render", lambda _, p, *args: p.write_text(json.dumps(trials.results)))
    pcb = NS(nets={i: NS(name=n) for i, n in enumerate("ABCD", 1)})
    args = NS(input_file=str(src), output_file=str(dst), debug_layer=None)
    file_finish.publish(args, pcb, None, trials.results, trials.outcome)
    assert json.loads(dst.read_bytes()) == [2, 4]
    assert src.read_text() == "[]"


@pytest.mark.parametrize("suffix", [None, ".kicad_pcb", ".kicad_pro", ".kicad_dru"])
def test_finish_scans_every_new_candidate_and_invalidates_changed_reference(
        tmp_path, monkeypatch, suffix):
    paths = []
    for i in range(3):
        path = tmp_path / str(i) / "board.kicad_pcb"
        path.parent.mkdir()
        path.write_text(str(i))
        paths.append(path)
    source, old, new = paths
    raw = json.dumps(report()).encode()
    old.with_suffix(".json").write_bytes(raw)
    saved = final_drc.CertifiedBoard.capture("cli", old)
    if suffix:
        old.with_suffix(suffix).write_text("different")
    scanned = []

    def scan(cli, path):
        scanned.append(path)
        path.with_suffix(".json").write_bytes(raw)
        return final_drc.findings(report())

    monkeypatch.setattr(final_drc, "cli_path", lambda: "cli")
    monkeypatch.setattr(final_drc, "run_drc", scan)
    out = NS()
    final_drc.certify_finish(*paths, previous=saved, retain=out,
                             reference=(final_drc._reference_key("cli", source), raw))
    assert set(scanned) == ({old, new} if suffix else {new})
    assert out._drc_board.pcb == new.read_bytes()


def test_zone_views_include_drills_tracks_and_priority_dependencies(monkeypatch):
    z = NS(net_id=1, polygon=[(0, 0)], layer="F.Cu", min_thickness=.2, clearance=.2)
    higher = []
    krt = NS(_NC_ATTR="rules", _CACHE_ATTR="cache", _PINCH_REACH=.25,
             _higher_pours=lambda *a: higher, _zone_grid=lambda *a: (0, 0, .05, 20, 20),
             kicad_fill_hole_clearance=lambda p: .5,
             CopperView=lambda p, s, v: NS(segments=s, vias=v))
    monkeypatch.setattr(zone_windows, "krt", krt)
    far = NS(start_x=5., start_y=6., end_x=7., end_y=8., width=.1)
    near = NS(start_x=-10., start_y=0., end_x=10., end_y=2., width=.1)
    via = NS(x=-1.05, y=.4, size=.5, drill=.3)
    pcb = NS(segments=[far] * 130 + [near], vias=[via])
    view = zone_windows.local_views(pcb, [z])[id(z)]
    assert view.vias == [via] and view.segments == [near]
    higher.append(NS(teardrop=False))
    assert not zone_windows.local_views(pcb, [z])
    higher.clear()
    pcb.cache = {(1, "F.Cu", id(z)): object()}
    assert not zone_windows.local_views(pcb, [z])


@pytest.mark.parametrize("change", ["none", "board", "edits", "rules", "binary"])
def test_restore_bound_to_source_rules_program_and_edit_set(tmp_path, monkeypatch, change):
    src = tmp_path / "source.kicad_pcb"
    dst = tmp_path / "previous.kicad_pcb"
    cli = tmp_path / "cli"
    cli.write_bytes(b"exe")
    src.write_bytes(b"start")
    monkeypatch.setattr(final_drc, "cli_path", lambda: str(cli))
    baseline = NS(_drc_reference=(final_drc._reference_key(str(cli), src), b"report"),
                  _drc_delta={"a": 1}, _drc_board=NS(pcb=b"validated UUIDs"))
    if change == "board":
        src.write_bytes(b"changed")
    if change == "rules":
        src.with_suffix(".kicad_dru").write_bytes(b"new")
    if change == "binary":
        cli.write_bytes(b"different exe")
    delta = {"a": int(change != "edits")}
    ok = final_drc.restore_previous(src, dst, baseline, delta)
    assert ok == (change == "none")
    if ok:
        assert dst.read_bytes() == b"validated UUIDs"
    else:
        assert not dst.exists()


def test_krt_failure_in_local_raster_retries_complete_board(monkeypatch):
    z, pcb, view = object(), object(), object()
    seen = []

    def model(board, zone):
        seen.append(board)
        if board is view:
            raise RuntimeError("local raster unavailable")
        return "full"

    monkeypatch.setattr(zone_windows, "local_views", lambda *args: {id(z): view})
    monkeypatch.setattr(zone_windows, "prepare_zone_models", lambda *args: None)
    monkeypatch.setattr(zone_windows, "krt", NS(get_zone_model=model))
    options = zone_windows.grade_options(pcb, [z])
    assert options["fill_model_for"](z) == "full"
    assert seen == [view, pcb]

def library_report(names, physical=False):
    data = report(physical)
    for name in names:
        data["violations"].append(dict(
            type="lib_footprint_issues", severity="warning",
            description="missing library " + name,
            items=[dict(description="Footprint X")]))
    return final_drc.findings(data)


@pytest.mark.parametrize("unstable", [0, 1, 2])
def test_one_serial_control_on_asymmetric_library_findings(tmp_path, monkeypatch, unstable):
    paths = [tmp_path / f"board{i}.kicad_pcb" for i in range(3)]
    for p in paths:
        p.write_text("unchanged")
    before = [library_report(["common"], physical=i == 2) for i in range(3)]
    initial = before[:]
    initial[unstable] = library_report(["common", "extra"], physical=unstable == 2)
    order = []

    def scan(cli, path):
        order.append(path)
        return before[paths.index(path)]

    monkeypatch.setattr(final_drc, "run_drc", scan)
    result = final_drc._consistent_reports("cli", paths, initial)
    assert order == paths
    assert result == before
    assert sum((result[2] - result[0]).values()) == 1  # real clearance survives


@pytest.mark.parametrize("reason", ["persistent", "clearance", "rules", "missing_common"])
def test_failed_replay_never_becomes_a_copper_search(tmp_path, monkeypatch, reason):
    files = [tmp_path / "input.kicad_pcb", tmp_path / "proposal.kicad_pcb"]
    old = [library_report(["base"]), library_report(["base", "extra"])]
    calls = []

    def scan(cli, path):
        calls.append(path)
        if path == files[1]:
            if reason == "persistent":
                return old[1]
            if reason == "clearance":
                return library_report(["base"], True)
            if reason == "rules":
                path.with_suffix(".kicad_dru").write_text("different")
        return library_report([]) if reason == "missing_common" else old[0]

    monkeypatch.setattr(final_drc, "run_drc", scan)
    with pytest.raises(ValueError, match="inconsistent"):
        final_drc._consistent_reports("cli", files, old)
    assert calls == files


def test_identical_library_context_never_rechecks_physical_deltas(monkeypatch):
    def forbidden(*args):
        pytest.fail("No retry allowed for an electrical delta")

    monkeypatch.setattr(final_drc, "run_drc", forbidden)
    original = [library_report(["X"]), library_report(["X"], True)]
    assert final_drc._consistent_reports("cli", ["a", "b"], original) == original

def test_library_only_drift_cannot_withdraw_the_first_bus(tmp_path, monkeypatch):
    calls = []

    def scan(cli, path):
        # The first proposal alone sees a missing footprint library.
        stage = path.parent.name
        calls.append(stage)
        extra = stage == "after" and calls.count("after") == 1
        data = report()
        if extra:
            data["violations"].append(dict(
                type="lib_footprint_issues", severity="warning",
                description="unknown library", items=[dict(description="Footprint U2")]))
        path.with_suffix(".json").write_text(json.dumps(data))
        return final_drc.findings(data)

    monkeypatch.setattr(final_drc, "run_drc", scan)
    monkeypatch.setattr(final_drc, "cli_path", lambda: "cli")
    trials = Cascade()
    final_drc.certify(tmp_path / "input.kicad_pcb", lambda p: p.write_bytes(b"source"),
                      lambda _, p: p.write_bytes(b"proposal"), trials=trials,
                      names={n: str(n) for n in trials.nets})
    assert sorted(calls[:2]) == ["after", "before"]
    assert calls[2:] == ["before", "after"]
    assert trials.calls == []
    assert trials.outcome._drc_board.pcb == b"proposal"
    assert json.loads(trials.outcome._drc_board.report) == report()
