"""Check one selected straight with the private KiCad plugin on a detached PCB."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback


def run(plugin, source, uid, output):
    import pcbnew
    import wx
    from check_gloss_6b import groups

    # A CLI process has no editor toolbar. Capture the normal registration and
    # run its actual action with KiCad's selection flag, on a fresh copy.
    app = wx.App.Get() or wx.App(False)
    wx.Log.SetActiveTarget(wx.LogStderr())
    registered = []
    pcbnew.PYTHON_ACTION_PLUGINS.register_action = registered.append
    sys.path.insert(0, str(plugin.parent))
    pkg = importlib.import_module(plugin.name)
    assert Path(pkg.__file__).resolve().parent == plugin
    action, = registered
    api = pkg.action_plugin
    api.ensure_krt_dependencies = lambda parent: True
    api.KICAD.refresh = lambda: None
    wx.MessageBox = lambda *a, **kw: print(*a, flush=True)

    output.mkdir(parents=True, exist_ok=False)
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        src = source.with_suffix(suffix)
        if src.is_file():
            shutil.copy2(src, output / src.name)
    dest = output / source.name
    before = groups(dest)
    board = pcbnew.LoadBoard(str(dest))
    api.KICAD.active_board = lambda: board
    track, = [t for t in board.GetTracks() if t.m_Uuid.AsString() == uid]
    assert track.GetClass() == "PCB_TRACK" and not track.IsLocked()
    net = track.GetNetname()
    track.SetSelected()
    assert api.KICAD.selected_net_ids(board) == [track.GetNetCode()]
    action.__class__._settings = dict(api.DEFAULTS, selection_uses_elementary_branches=True,
                                      budget_seconds=60., protect_diff_pairs=False,
                                      center_tracks=True, intra_component_only=True)

    def geometry():
        rows = []
        for t in board.GetTracks():
            a, b = t.GetStart(), t.GetEnd()
            points = sorted(((a.x, a.y), (b.x, b.y)))
            if t.GetClass() == "PCB_ARC":
                m = t.GetMid()
                points.append((m.x, m.y))
            if t.GetClass() == "PCB_VIA":
                dimensions = (t.TopLayer(), t.BottomLayer(), t.GetWidth(t.TopLayer()),
                              t.GetDrillValue())
            else:
                dimensions = (t.GetLayer(), t.GetWidth())
            rows.append((t.GetNetname(), t.GetClass(), dimensions, points))
        return sorted(rows)

    initial = geometry()
    length = sum(t.GetLength() for t in board.GetTracks())
    start = time.perf_counter()
    action.Run()
    elapsed = time.perf_counter() - start
    debug = action._last_debug
    (output / "debug.txt").write_text(debug, encoding="utf-8")
    (output / "summary.txt").write_text(action._last_log, encoding="utf-8")
    assert "Track Gloss BE: 1 segment seed(s) on 1 net(s)" in debug, debug[-600:]
    assert "Traceback" not in debug and "DRC validé" in action._last_log, action._last_log
    native = importlib.import_module(plugin.name + ".dgloss.native_geometry")
    binary = Path(native.core.__file__).resolve()
    assert binary.parent == plugin / "gloss_core" / "bin"
    final = geometry()
    assert initial != final
    assert [r for r in initial if r[0] != net] == [r for r in final if r[0] != net]
    saved = length - sum(t.GetLength() for t in board.GetTracks())
    pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard(str(dest), board)
    after = groups(dest)
    assert before == after, (before, after)
    result = dict(platform=sys.platform, kicad=pcbnew.GetBuildVersion(), seed=uid, net=net,
                  native=binary.name, sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  saved_mm=saved / 1e6, seconds=elapsed, connectivity=after,
                  copper=hashlib.sha256(json.dumps(final).encode()).hexdigest())
    (output / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("board", type=Path)
    parser.add_argument("uuid")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    os.environ["GLOSS_CORE_6B"] = "1"
    try:
        run(args.plugin.resolve(), args.board.resolve(), args.uuid, args.output.resolve())
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    # KiCad owns the native wx objects in a normal session.
    os._exit(0)
