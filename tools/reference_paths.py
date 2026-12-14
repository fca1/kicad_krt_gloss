"""Reproduce the three independent, fixed-endpoint 3.4.3 reference edits on copies.

Run with KiCad Python. Source, output root and board key are positional.
No dependency from the search engine to this benchmark.
"""

import os
import sys
import json
import shutil
import traceback
import hashlib
from pathlib import Path
from types import ModuleType

refs = {
    "ice4pi": (
        "LED1",
        "B.Cu",
        0.25,
        [(91.05, 62.8), (102.35, 62.8), (103.15, 63.6), (103.15, 65.8)],
        [(91.05, 62.8), (100.15, 62.8), (103.15, 65.8)],
    ),
    "ov9281_dual_cam": (
        "/CAM_RST_1V8",
        "F.Cu",
        0.15,
        [(170.9, 109.5), (170.9, 105.3385), (172.6645, 103.574), (182.55, 103.574)],
        [(170.9, 109.5), (170.9, 106.0885), (173.4145, 103.574), (182.55, 103.574)],
    ),
    "job_storage_exp": (
        "Net-(D1-C)",
        "F.Cu",
        0.2,
        [(162.15, 126.1), (166.65, 126.1), (167.65, 127.1), (167.65, 131.05)],
        [(162.15, 126.1), (166.0, 126.1), (167.65, 127.75), (167.65, 131.05)],
    ),
}


def run():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    pkg = ModuleType("_manual_bridge")
    pkg.__path__ = [str(root / "kicad_krt_gloss")]
    sys.modules[pkg.__name__] = pkg
    from _manual_bridge.runtime import configure_krt_runtime

    configure_krt_runtime()
    import pcbnew
    import wx
    from _manual_bridge.final_drc import certify
    from dgloss.smd_metrics import compare, measure

    app = wx.App(False)
    source, dest = map(lambda x: Path(x).resolve(), sys.argv[1:3])
    name = sys.argv[3]
    net, layer, width, before, after = refs[name]
    dest.mkdir(parents=True, exist_ok=False)
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        file = source.with_suffix(ext)
        if file.is_file():
            shutil.copyfile(file, dest / file.name)
    copied = dest / source.name
    board = pcbnew.LoadBoard(str(copied))

    def xy(p):
        return pcbnew.VECTOR2I(*(round(x * 1e6) for x in p))

    def key(p):
        return p.x, p.y

    edges = [frozenset(map(key, (xy(a), xy(b)))) for a, b in zip(before, before[1:])]
    originals = [
        t
        for t in board.GetTracks()
        if t.GetClass() == "PCB_TRACK"
        and t.GetNetname() == net
        and board.GetLayerName(t.GetLayer()) == layer
        and t.GetWidth() == round(width * 1e6)
        and frozenset((key(t.GetStart()), key(t.GetEnd()))) in edges
    ]
    assert len(originals) == len(edges) and all(not t.IsLocked() for t in originals)
    save = pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard
    initial, final = dest / "before.kicad_pcb", dest / "after.kicad_pcb"
    save(str(initial), board)
    for a, b in zip(after, after[1:]):
        track = pcbnew.PCB_TRACK(board)
        track.SetNetCode(originals[0].GetNetCode())
        track.SetLayer(originals[0].GetLayer())
        track.SetWidth(originals[0].GetWidth())
        track.SetStart(xy(a))
        track.SetEnd(xy(b))
        board.Add(track)
    for track in originals:
        board.Remove(track)
    save(str(final), board)
    certify(
        copied,
        lambda p: shutil.copyfile(initial, p),
        lambda _, p: shutil.copyfile(final, p),
    )
    metrics = compare(measure(initial), measure(final))
    metrics.pop("angles", None)
    assert not metrics["degraded"] and not metrics["lost"]
    result = dict(
        name=name,
        sha256=hashlib.sha256(copied.read_bytes()).hexdigest(),
        reference=refs[name],
        external=True,
        geometry=metrics,
    )
    (dest / "reference.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(name, metrics["saved_mm"], metrics["bends_removed"])


if __name__ == "__main__":
    status = 0
    try:
        run()
    except Exception:
        traceback.print_exc()
        status = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)
