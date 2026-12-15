"""Run the dialog's checked-net path on private copies with KiCad Python."""
import argparse
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter
from types import ModuleType
import traceback

import pcbnew
import wx
from check_gloss_6b import groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget", type=int, default=20, choices=range(10, 241))
    parser.add_argument("--threshold", type=int, default=10, choices=range(5, 41))
    parser.add_argument("--all-seeds", action="store_true")
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    # Do not register an editor plugin, install dependencies or refresh a live board.
    package = ModuleType("kicad_krt_gloss")
    package.__path__ = [str(root / package.__name__)]
    sys.modules[package.__name__] = package
    from kicad_krt_gloss import action_plugin as action
    action.configure_krt_runtime()
    from dgloss.native_geometry import core
    print("Rust", getattr(core, "__file__", None), flush=True)
    action.ensure_krt_dependencies = lambda parent: True
    action.KICAD.refresh = lambda: None
    plugin = action.KiCadKrtGlossPlugin()
    values = dict(action.DEFAULTS, center_tracks=True, budget_seconds=args.budget,
                  selection_uses_elementary_branches=True,
                  g4_min_gain_percent=args.threshold)
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    path = dest / args.source.name
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        src = args.source.with_suffix(ext)
        if src.exists():
            shutil.copyfile(src, path.with_suffix(ext))
    board = pcbnew.LoadBoard(str(path))
    reference = groups(path)
    print(reference, flush=True)
    names = {name for name, _ in plugin._modifiable_net_rows(
        board, action.KICAD.build_pcb_data(board))}
    for i in range(args.runs):
        start = perf_counter()
        ready, ids = plugin._prepare_checked_nets(board, None, names)
        # BranchDialog with every net checked and no per-branch restriction
        # deliberately passes no seeds, even if the EB switch is on.
        if not args.all_seeds:
            ready = ready[0], []
        ok = plugin._run_gloss(board, None, values, ids, prepared=ready,
                               show_progress=False, started_at=start, append_log=print)
        print(plugin._last_debug, "Elapsed", perf_counter() - start, flush=True)
        if not ok:
            raise RuntimeError(plugin._last_log)
        folder = dest / str(i)
        folder.mkdir()
        for rule in dest.glob("*.kicad_*"):
            if rule.suffix in (".kicad_pro", ".kicad_dru"):
                shutil.copyfile(rule, folder / rule.name)
        candidate = folder / path.name
        pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard(str(candidate), board)
        if groups(candidate) != reference:
            raise RuntimeError("Pad connectivity changed")
        print("Pad connectivity verified", flush=True)


if __name__ == "__main__":
    app = wx.App(False)
    wx.Log.SetActiveTarget(wx.LogStderr())
    try:
        main()
    except Exception:
        traceback.print_exc()
        os._exit(1)
    os._exit(0)
