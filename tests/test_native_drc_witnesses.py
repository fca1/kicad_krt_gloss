from copy import deepcopy

from kicad_krt_gloss import drc_witnesses as witness
from kicad_krt_gloss.final_drc import findings


def test_preview_uuids_are_stable_per_occurrence_and_click():
    from collections import Counter
    from types import SimpleNamespace
    from kicad_krt_gloss.board_adapter import copper_identities, _reuse_identity

    def render(prefix):
        ids = []
        occurrences = Counter()
        for i in range(2):
            point = SimpleNamespace(x=1, y=2)
            track = SimpleNamespace(
                GetStart=lambda: point, GetEnd=lambda: point,
                GetClass=lambda: "PCB_TRACK", GetNetname=lambda: "signal",
                GetLayer=lambda: 0, GetWidth=lambda: 125000,
                m_Uuid=SimpleNamespace(AsString=lambda: prefix + str(i)),
                SetUuidDirect=lambda value: setattr(track, "assigned", value))
            _reuse_identity(track, SimpleNamespace(KIID=str), occurrences)
            ids.append(getattr(track, "assigned", track.m_Uuid.AsString()))
        return ids

    with copper_identities():
        assert render("preview") == render("apply") == ["preview0", "preview1"]
    with copper_identities():
        assert render("next") == ["next0", "next1"]


def report(rows, section="violations"):
    data = {"violations": [], "unconnected_items": [], "schematic_parity": []}
    data[section] = rows
    return data


def compare(boards, a, b):
    x, y = findings(a), findings(b)
    return sum(witness.residual("unused", boards, (a, b), (x-y, y-x)).values())


def fixed_boards(tmp_path):
    text = '(kicad_pcb (gr_text "example" (uuid "aaa")) (footprint "U" (pad (uuid "bbb"))))'
    files = [tmp_path / (name + ".kicad_pcb") for name in ("before", "after")]
    for path in files:
        path.write_text(text, encoding="utf-8")
    return files


def test_silk_witness_requires_same_rule_geometry_pair_and_multiplicity(tmp_path):
    boards = fixed_boards(tmp_path)
    row = {"type": "silk_overlap", "severity": "warning",
           "description": "Clearance (rule R clearance 0.1500 mm; actual 0.0525 mm)",
           "items": [{"uuid": "aaa", "description": "text"}, {"uuid": "bbb", "description": "pad"}]}
    other = deepcopy(row)
    other["description"] = row["description"].replace("0.0525", "0.1025")
    assert compare(boards, report([row]), report([other])) == 0
    assert compare(boards, report([row]), report([other, other])) == 1
    changed = dict(other, description=other["description"].replace("0.1500", "0.1700"))
    assert compare(boards, report([row]), report([changed])) == 1
    boards[1].write_text(boards[1].read_text().replace("example", "moved"))
    assert compare(boards, report([row]), report([other])) == 1


def test_airwire_requires_same_two_verified_islands(tmp_path, monkeypatch):
    boards = fixed_boards(tmp_path)
    for path in boards:
        path.write_text('(kicad_pcb (via (uuid "aaa")) (segment (uuid "bbb")) (via (uuid "ccc")))')
    def gap(a, b):
        return report([{"description": "Missing connection between items", "type": "unconnected_items",
                        "severity": "error", "items": [{"uuid": uid, "description": uid}
                                                       for uid in (a, b)]}], "unconnected_items")
    groups = {"aaa": ["N", 0, "abc"], "bbb": ["N", 0, "abc"], "ccc": ["N", 1, "abc"]}
    monkeypatch.setattr(witness, "native_islands", lambda *args: (groups, groups))
    assert compare(boards, gap("aaa", "ccc"), gap("ccc", "bbb")) == 0
    changed = dict(groups, bbb=["N", 2, "def"])
    monkeypatch.setattr(witness, "native_islands", lambda *args: (groups, changed))
    assert compare(boards, gap("aaa", "ccc"), gap("ccc", "bbb")) == 1


def test_native_partition_includes_components_absent_from_report(monkeypatch):
    import sys
    from types import SimpleNamespace as NS
    from kicad_krt_gloss.kicad_bridge import islands

    def item(uid):
        return NS(m_Uuid=NS(AsString=lambda: uid), GetNetCode=lambda: 1, GetNetname=lambda: "N")

    a, b, c, d, e = tracks = list(map(item, "abcde"))
    groups = [[a], [b], [c, d], [e]]
    graph = NS(GetConnectedItems=lambda t: next(g for g in groups if t in g))
    zones = []
    pcb = NS(GetTracks=lambda: tracks, GetPads=lambda: [], Zones=lambda: zones,
             GetConnectivity=lambda: graph, BuildConnectivity=lambda: None)
    monkeypatch.setitem(sys.modules, "pcbnew", NS(GetBuildVersion=lambda: "10.0.8",
                                                  LoadBoard=lambda path: pcb))
    before = islands("board", {"a", "b"})
    assert set(before) == {"a", "b"}
    tracks.reverse()
    assert islands("board", {"a", "b"}) == before
    # Break C-D while joining D-E: the count and both reported ends stay fixed.
    groups[2:] = [[c], [d, e]]
    assert islands("board", {"a", "b"})["a"][2] != before["a"][2]
    zones.append(a)
    assert islands("board", {"a", "b"}) == {}

    # One zone UUID can represent separate islands. A changed fill invalidates
    # the proof even if all the pads and tracks are unchanged.
    zone = item("zone")
    zones[:] = [zone]
    zone.IsFilled = lambda: True
    zone.GetLayerSet = lambda: NS(Seq=lambda: [0, 2])
    polygons = {0: "island A", 2: "island B"}
    zone.GetFilledPolysList = lambda layer: NS(Format=lambda: polygons[layer])
    graph.GetConnectedItems = lambda t: next(g for g in groups if t in g) + [zone]
    sys.modules["pcbnew"].ZONE_FILLER = lambda board: NS(Fill=lambda items: True)
    filled = islands("board", {"a", "b"})
    assert filled["a"][1] != filled["b"][1]
    assert filled == islands("board", {"a", "b"})
    polygons[2] = "changed"
    assert filled["a"][2] != islands("board", {"a", "b"})["a"][2]
    zone.IsFilled = lambda: False
    assert islands("board", {"a", "b"}) == {}


def test_rejection_shows_each_affected_net_and_location():
    from kicad_krt_gloss.final_drc import rejection_message
    rows = [dict(description="Missing connection between items", type="unconnected_items",
                 items=[dict(description=f"Track [{name}]", pos=dict(x=1, y=2))])
            for name in ("A", "B", "B")]
    message = rejection_message(findings(report(rows, "unconnected_items")))
    assert "3 new or changed" in message
    assert "[A]" in message and "[B]" in message
    assert "1, 2 mm" in message and "× 2" in message


def test_airwire_can_change_islands_only_with_proven_full_partition(tmp_path, monkeypatch):
    boards = fixed_boards(tmp_path)
    for path in boards:
        path.write_text('(kicad_pcb (via (uuid "aaa")) (segment (uuid "bbb")) (via (uuid "ccc")))')

    def gap(a, b, severity="error"):
        return {"description": "Missing connection between items", "type": "unconnected_items",
                "severity": severity, "items": [{"uuid": u, "description": u} for u in (a, b)]}

    def check(*rows):
        return compare(boards, report([gap("aaa", "bbb")], "unconnected_items"),
                       report(rows, "unconnected_items"))

    left = {u: ["N", i, "partition1"] for i, u in enumerate(("aaa", "bbb", "ccc"))}
    right = deepcopy(left)
    monkeypatch.setattr(witness, "native_islands", lambda *args: (left, right))
    changed = gap("aaa", "ccc")
    assert check(changed) == 0
    assert check(changed, changed) == 1
    assert check(gap("aaa", "ccc", "warning")) == 1
    for group in right.values():
        group[2] = "partition2"
    assert check(changed) == 1
    right.clear()
    assert check(changed) == 1


def test_native_trials_find_foreign_copper_and_check_retained_set(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import json
    from kicad_krt_gloss import final_drc

    board = tmp_path / "source.kicad_pcb"
    board.write_text("(kicad_pcb)")
    issue = {"type": "starved_thermal", "severity": "error", "description": "one spoke",
             "items": [{"description": "Pad [GND]", "uuid": "aaa"}]}

    class Trials:
        nets = set(range(1, 9))
        rejected = set()
        outcome = SimpleNamespace(stats={})

        def reject(self, nets):
            self.rejected = set(nets)
            return True

    trials = Trials()
    def save(before, after):
        after.write_text(json.dumps(sorted(trials.nets - trials.rejected)))

    def check(cli, path):
        bad = path.parent.name == "after" and 7 in json.loads(path.read_text())
        data = report([issue] if bad else [])
        path.with_suffix(".json").write_text(json.dumps(data))
        return final_drc.findings(data)

    monkeypatch.setattr(final_drc, "cli_path", lambda: "unused")
    monkeypatch.setattr(final_drc, "run_drc", check)
    names = {net: "GND" if net == 1 else str(net) for net in trials.nets}
    final_drc.certify(board, lambda p: p.write_text("[]"), save, trials=trials, names=names)
    assert trials.rejected == {7}
    log = trials.outcome.stats["native_drc_comparisons"]
    assert log[0]["unresolved"] == log[1]["unresolved"] == {"starved_thermal": 1}
    assert log[-1]["unresolved"] == {}


def test_named_nets_with_safe_pad_corrections_are_readmitted(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace
    from kicad_krt_gloss import final_drc

    board = tmp_path / "source.kicad_pcb"
    board.write_text("(kicad_pcb)")
    issue = {"type": "clearance", "severity": "error", "description": "clearance",
             "items": [{"description": "Track [A]", "uuid": "aaa"},
                       {"description": "Track [B]", "uuid": "bbb"}]}

    class Trials:
        nets = {1, 2, 3}
        rejected = set()
        outcome = SimpleNamespace(stats={})

        def reject(self, nets):
            self.rejected = set(nets)
            self.outcome.stats["native_drc_rejected_nets"] = sorted(nets)
            return True

        def improved_pad_nets(self, excluded):
            assert excluded == {1, 2}
            return [1, 2]

    trials = Trials()

    def save(source, after):
        after.write_text(json.dumps(sorted(trials.nets - trials.rejected)))

    def check(cli, path):
        data = report([issue] if 2 in json.loads(path.read_text()) else [])
        path.with_suffix(".json").write_text(json.dumps(data))
        return final_drc.findings(data)

    from kicad_krt_gloss.runtime import configure_krt_runtime
    configure_krt_runtime()
    monkeypatch.setattr(final_drc, "cli_path", lambda: "unused")
    monkeypatch.setattr(final_drc, "run_drc", check)
    final_drc.certify(board, lambda path: path.write_text("[]"), save, trials=trials,
                      names={1: "A", 2: "B", 3: "C"})
    assert trials.rejected == {2}
    assert trials.outcome.stats["native_drc_comparisons"][-1]["unresolved"] == {}
