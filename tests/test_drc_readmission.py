"""Native DRC recovery must keep an exact, monotonically growing certificate."""

import json
from types import SimpleNamespace as NS

import gloss
from dgloss.finish_subset import NativeTrials
from kicad_krt_gloss import final_drc


def test_only_stationary_vias_allow_splitting_a_net():
    segments = [dict(old=NS(net_id=n, layer=layer))
                for n in (1, 2) for layer in ("F.Cu", "B.Cu")]
    vias = [dict(old=NS(net_id=2), new=NS(net_id=2))]
    proposal = NS(stats={}, visual_changes=dict(segments=segments, vias=vias))
    trials = NativeTrials(None, None, [], proposal)
    assert trials.independent_layers({1, 2}) == {1: {"F.Cu", "B.Cu"}}
    assert trials.independent_layers({2}) == {}


def test_single_net_keeps_only_the_certified_layer(tmp_path, monkeypatch):
    # The front layer changes the airwire witness. The back is safe.
    # Both subsets have the same net IDs, but different physical copper.
    class Trials:
        nets = {1}
        results = ["B.Cu", "F.Cu"]
        outcome = NS(stats={})
        withdrawal_path = []

        def improved_pad_nets(self, excluded):
            return []

        def independent_layers(self, nets):
            return {1: frozenset(self.results_original)}

        results_original = tuple(results)

        def reject(self, excluded, *, layers=None):
            self.results[:] = [] if excluded else sorted(layers[1])
            self.outcome.stats = dict(native_drc_rejected_nets=sorted(excluded))
            return True

    trials = Trials()
    scanned = []

    def scan(cli, path):
        layers = json.loads(path.read_text())
        scanned.append(layers)
        issue = dict(type="clearance", description="gap", items=[dict(description="Track [N]")])
        data = dict(violations=[issue] if "F.Cu" in layers else [],
                    unconnected_items=[], schematic_parity=[])
        path.with_suffix(".json").write_text(json.dumps(data))
        return final_drc.findings(data)

    monkeypatch.setattr(final_drc, "cli_path", lambda: "cli")
    monkeypatch.setattr(final_drc, "run_drc", scan)
    final_drc.certify(tmp_path / "test.kicad_pcb", lambda p: p.write_text("[]"),
                      lambda _, p: p.write_text(json.dumps(trials.results)),
                      trials=trials, names={1: "N"})
    assert scanned.count(["B.Cu", "F.Cu"]) == 1
    assert trials.results == ["B.Cu"]
    assert json.loads(trials.outcome._drc_board.pcb) == trials.results
    assert trials.outcome.stats["native_drc_rejected_nets"] == []
    assert trials.outcome.stats["native_drc_partial_layers"] == {1: ["B.Cu"]}


def test_unrelated_gain_can_unlock_a_previously_failed_net():
    trials = NS(outcome=NS(stats={"native_drc_rejected_nets": [1, 2, 3]}),
                results=[], improved_pad_nets=lambda _: [])
    seen = []

    def verify(excluded, layers):
        seen.append(excluded)
        trials.results[:] = sorted({1, 2, 3} - excluded)
        trials.outcome.stats = dict(native_drc_rejected_nets=sorted(excluded))
        return 3 in excluded and 2 not in excluded

    final_drc._readmit(trials, verify)
    # Finish the sweep (including net 3) before retrying net 1 after the gain.
    assert seen == [{2, 3}, {1, 3}, {1}, {3}, set()]
    assert trials.results == [1, 2]
    assert trials.outcome.stats["native_drc_readmitted_nets"] == [1, 2]
    assert trials.outcome.stats["native_drc_rejected_nets"] == [3]
