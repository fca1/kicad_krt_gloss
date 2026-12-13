"""Fast paths must preserve the original KRT predicates and their scope."""
from types import SimpleNamespace as NS

import numpy as np
import pytest

import gloss
from dgloss import zone_models
from dgloss.batch_clearance import blocked_edges
from dgloss.finish_subset import NativeTrials
from dgloss.krt_api import FP_EPS_MM, Segment
from dgloss.krt_clearance import _exact_foreign_segment_distance
from kicad_krt_gloss import final_drc


@pytest.mark.parametrize("change", ["", ".kicad_pcb", ".kicad_pro", ".kicad_dru"])
def test_finish_reuses_only_identical_source(tmp_path, monkeypatch, change):
    import json
    inputs = []
    for label in ("source", "baseline", "candidate"):
        f = tmp_path / label / "test.kicad_pcb"
        f.parent.mkdir()
        f.write_bytes(b"board")
        inputs.append(f)
    source = inputs[0]
    raw = json.dumps(dict(violations=[], unconnected_items=[], schematic_parity=[])).encode()
    reference = final_drc._reference_key("cli", source), raw
    if change:
        source.with_suffix(change).write_bytes(b"edited")
    scans = []

    def run(cli, path):
        scans.append(path)
        return final_drc.findings(json.loads(raw))

    monkeypatch.setattr(final_drc, "cli_path", lambda: "cli")
    monkeypatch.setattr(final_drc, "run_drc", run)
    final_drc.certify_finish(*inputs, reference=reference)
    assert set(scans) == set(inputs if change else inputs[1:])
    if not change:
        assert source.with_suffix(".json").read_bytes() == raw


def test_second_attempt_restores_certified_subset_without_replaying(tmp_path, monkeypatch):
    import json
    source = tmp_path / "test.kicad_pcb"
    source.write_text("[]")
    issue = dict(type="clearance", description="gap", items=[dict(description="[A]")])
    trials = NS(nets={1, 2, 3}, outcome=NS(stats={}), results=[1, 2, 3])
    calls = []

    def reject(ids):
        calls.append(set(ids))
        trials.results[:] = sorted(trials.nets - ids)
        trials.outcome.stats = {"native_drc_rejected_nets": sorted(ids)}
        return True

    def run(cli, path):
        findings = [issue] if 1 in json.loads(path.read_text()) else []
        report = dict(violations=findings, unconnected_items=[], schematic_parity=[])
        path.with_suffix(".json").write_text(json.dumps(report))
        return final_drc.findings(report)

    trials.reject = reject
    trials.improved_pad_nets = lambda _: [1]
    # The first success withdrew nets 1 and 3. Try putting net 1
    # back, then restore the certified state under the same exclusion key.
    issue["items"].append(dict(description="[C]"))
    monkeypatch.setattr(final_drc, "cli_path", lambda: "cli")
    monkeypatch.setattr(final_drc, "run_drc", run)
    final_drc.certify(source, lambda p: p.write_text("[]"),
                      lambda _, p: p.write_text(json.dumps(trials.results)),
                      trials=trials, names={1: "A", 2: "B", 3: "C"})
    assert calls == [{1, 3}, {3}]
    assert trials.results == [2]
    assert trials.outcome.stats["native_drc_rejected_nets"] == [1, 3]


def test_grade_transfer_is_one_shot_and_bound_to_input_lists():
    pcb = NS(segments=[object()], vias=[], zones=[])
    rules = object()
    for same in (False, True):
        reference = (pcb.segments[:] if same else [object()], pcb.vias, pcb.zones, rules, {1: "A"})
        outcome = NS(stats={}, visual_changes={}, _input_grades=reference)
        trials = NativeTrials(pcb, rules, [], outcome)
        assert trials._reference_grades == ({1: "A"} if same else {})
        assert not hasattr(outcome, "_input_grades")


def test_zone_handoff_never_forwards_unstamped_fills(monkeypatch):
    class Native:
        pass

    stamped, live, current = Native(), Native(), Native()
    stamped._stamped_ids = {123}
    monkeypatch.setattr(zone_models, "krt", NS(
        _model_is_current=object(), _CACHE_ATTR="cache", ZoneFillModel=Native))
    src = NS(cache={1: stamped, 2: live, 3: stamped})
    dst = NS(cache={3: current})
    zone_models.seed_zone_updates(src, dst)
    assert dst.cache == {1: stamped, 3: current}
    assert dst.cache is not src.cache


@pytest.mark.parametrize("size", [0, 1, 150, 2100])
def test_bulk_rejections_match_individual_krt_queries(size):
    rng = np.random.default_rng(42)
    net = rng.integers(1, 6, size=size)
    ax, ay, bx, by = rng.uniform(-5, 5, size=(4, size))
    half = rng.uniform(.05, .3, size=size)
    arrays = net, ax, ay, bx, by, half
    bounds = (np.minimum(ax, bx)-half, np.maximum(ax, bx)+half,
              np.minimum(ay, by)-half, np.maximum(ay, by)+half)
    adapter = NS(_copper_batch={}, _prepared_copper=lambda _: (arrays, bounds),
                 net_clearances={2: .4}, track_clearances={4: .5},
                 _effective_clearance=lambda n, l: .2)
    candidates = {i: [Segment(*rng.uniform(-7, 7, size=4), .2, "F.Cu", 1)
                      for _ in range(1 + i % 2)] for i in range(137)}

    def blocked(s):
        return _exact_foreign_segment_distance(
            None, 1, s.start_x, s.start_y, s.end_x, s.end_y, s.layer,
            net_clearances=adapter.net_clearances, base_clearance=.2,
            track_clearances=adapter.track_clearances, prepared_copper=(arrays, bounds),
            half_width=.1) < .2 + .1 - FP_EPS_MM

    assert blocked_edges(adapter, candidates) == {
        i for i, group in candidates.items() if any(map(blocked, group))}
    adapter._copper_batch = None
    assert blocked_edges(adapter, candidates) == set()
