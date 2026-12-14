"""Track width findings must be proved equivalent on native copper."""
import json
from collections import Counter
from types import SimpleNamespace

import pytest
import gloss  # configure the same KRT runtime as the CLI

from dgloss.finish_geometry import grows_octilinear
from kicad_krt_gloss import drc_witnesses as witness
from kicad_krt_gloss.final_drc import findings


def report(prefix):
    return dict(violations=[dict(
        type="track_width", severity="error",
        description="Track width (board setup constraints min width 0.2000 mm; actual 0.1270 mm)",
        items=[dict(uuid=prefix+str(i), description="Track [N] on F.Cu")])
        for i in range(3)], schematic_parity=[], unconnected_items=[])


def edges(rows, points, *, width=127000, layer="F.Cu", net="N", terminal="via"):
    ids = [row["items"][0]["uuid"] for key, row in rows]
    output = {}
    for i, (uid, (key, row)) in enumerate(zip(ids, rows)):
        neighbors = {u for j, u in enumerate(ids) if abs(i-j) == 1}
        if i == 0:
            neighbors.add(terminal)
        rule = net, layer, 200000, width, row["severity"]
        output[uid] = rule, points[i], points[i+1], neighbors, key
    return output


@pytest.mark.parametrize("change", ["equal", "longer", "narrow", "layer", "net",
                                    "anchor", "via", "fork", "class", "severity",
                                    "extra", "missing_reader"])
def test_only_same_physical_run_qualifies(monkeypatch, change):
    before, after = report("a"), report("b")
    old = [(0, 0), (10, 10), (10, 30), (0, 40)]
    new = [(0, 0), (9, 9), (9, 31), (0, 40)]
    if change == "equal":
        old = [(0, 0), (10, 10), (10, 30), (20, 40)]
        new = [(0, 0), (9, 9), (9, 29), (20, 40)]
    if change == "longer":
        old, new = new, old
    if change == "anchor":
        new[-1] = (1, 39)
    if change == "severity":
        after["violations"][0]["severity"] = "warning"
    if change == "class":
        for row in after["violations"]:
            row["description"] = row["description"].replace("board setup constraints", "rule R")
    if change == "extra":
        after["violations"].append(dict(type="clearance", description="short", items=[]))

    def native(board, rows):
        if change == "missing_reader":
            raise ImportError
        opts = {"narrow": dict(width=126999), "net": dict(net="M"),
                "layer": dict(layer="B.Cu"), "via": dict(terminal="other")}
        data = edges(rows, old if board == 0 else new,
                     **(opts.get(change, {}) if board else {}))
        if change == "fork" and board:
            data["b1"][3].add("foreign")
        return witness._anchored_runs(data)

    monkeypatch.setattr(witness, "_width_runs", native)
    x, y = findings(before), findings(after)
    result = witness.residual(None, [0, 1], (before, after), (x-y, y-x))
    assert bool(result) == (change != "equal")
    if change == "extra":
        assert [json.loads(k[1])["type"] for k in result] == ["clearance"]


def test_identical_rounded_report_with_one_nm_width_change(tmp_path):
    files = [tmp_path / f"{n}.kicad_pcb" for n in (0, 1)]
    for i, file in enumerate(files):
        file.write_text('(kicad_pcb ' + ''.join(
            f'(segment (width {0.127 - (i if j == 0 else 0)/1e6:.6f}) (uuid "a{j}"))'
            for j in range(3)) + ')')
    counts = findings(report("a"))
    lost, added = witness.finding_deltas(files, counts, counts)
    assert sum(added.values()) == 1 and lost == added
    assert "a0" in next(iter(added))[1]


def test_no_compensation_across_fixed_bend(monkeypatch):
    common = (0, 40)
    def path(x, y):
        pts = [(0, 0), (x, x), (x, 40-x), common, (-y, 40+y), (-y, 80-y), (0, 80)]
        return list(zip(pts, pts[1:]))
    a, b = path(8, 10), path(9, 8)
    assert not grows_octilinear(a, b)
    key = ("violations", "width")
    monkeypatch.setattr(witness, "_width_runs", lambda board, rows: {1: (board, [key])})
    assert witness._match_width([a, b], [[], []], Counter([key])) == Counter([key])


def test_under_width_centering_does_not_extend_run():
    from dgloss.centering import _try_move
    from dgloss import GlossConfig
    from dgloss.route_geometry import _segments_for_points
    points = [(0, 0), (1, 1), (1, 3), (0, 4)]
    source = _segments_for_points(points, 'F.Cu', .127, 1)
    ctx = SimpleNamespace(coord=SimpleNamespace(grid_step=.1),
                          config=SimpleNamespace(rules=SimpleNamespace(
                              board_min={"min_track_width": .2})))
    assert _try_move(ctx, source, points, -.000001, GlossConfig(), float("inf")) is None


@pytest.mark.parametrize("case", ["merge", "new_steps", "fork", "contact", "backtrack",
                                  "different_direction", "non_octilinear"])
def test_staircase_equivalence_needs_fixed_contacts_and_no_extra_steps(monkeypatch, case):
    original = [(0, 0), (0, 4), (1, 5), (1, 6), (4, 9)]
    reduced = [(0, 0), (0, 5), (4, 9)]
    if case == "new_steps":
        original, reduced = reduced, original
    if case == "backtrack":
        original = [(0, 0), (0, 6), (0, 5), (4, 9)]
    if case == "different_direction":
        original = [(0, 0), (0, 6), (1, 6), (4, 9)]
    if case == "non_octilinear":
        reduced = [(0, 0), (0, 6), (4, 9)]

    def native(board, rows):
        path = (original, reduced)[board]
        rows = [(("violations", str(i)), {"items": [{"uuid": str(i)}],
                 "severity": "error"}) for i in range(len(path)-1)]
        data = edges(rows, path)
        if not board and case == "merge":
            data["0"][3].add("2")
            data["2"][3].add("0")
        if not board and case == "fork":
            data["1"][3].add("branch")
        if board and case == "contact":
            data["0"][3].add("pad")
        return witness._anchored_runs(data)

    monkeypatch.setattr(witness, "_width_runs", native)
    added = Counter(("violations", str(i)) for i in range(len(reduced)-1))
    result = witness._match_width([0, 1], [[], []], added)
    assert result == (Counter() if case == "merge" else added)


def test_through_via_board_limits_are_inclusive_at_one_nm():
    from dgloss.rules import via_below_board_minimum
    minimum = dict(min_via_diameter=.5, min_through_hole_diameter=.3,
                   min_via_annular_width=.1)
    cfg = SimpleNamespace(rules=SimpleNamespace(board_min=minimum))
    for size, drill, blocked in [(.5, .3, False), (.499999, .3, True),
                                 (.5, .299999, True), (.5, .300001, True)]:
        via = SimpleNamespace(size=size, drill=drill, via_type="through")
        assert via_below_board_minimum(cfg, via) == blocked
