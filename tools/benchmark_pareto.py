"""Replay one whole-board V3.3 measurement with KiCad's Python on a fresh copy.

Usage: python tools/benchmark_pareto.py input.kicad_pcb new_result_directory
Run once per process to isolate native KiCad state. No board is opened in the UI.
"""
import argparse
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import traceback
from time import perf_counter
from types import ModuleType


def run(source, dest, result):
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    # Avoid the ActionPlugin registration in the package initializer.
    bridge = ModuleType("_benchmark_bridge")
    bridge.__path__ = [str(root / "kicad_krt_gloss")]
    sys.modules[bridge.__name__] = bridge
    from _benchmark_bridge.runtime import configure_krt_runtime
    configure_krt_runtime()
    import dgloss
    import pcbnew
    import wx
    from _benchmark_bridge.kicad_bridge import KiCadBoardBridge
    from _benchmark_bridge.final_drc import certify
    from _benchmark_bridge.guarded_smd import finish
    from dgloss.smd_metrics import compare, measure

    app = wx.App(False)
    work = dest / "input"
    work.mkdir()
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        path = source.with_suffix(suffix)
        if path.is_file():
            shutil.copyfile(path, work / path.name)
            result["sha256"][suffix] = hashlib.sha256((work / path.name).read_bytes()).hexdigest()
    src = work / source.name
    board = pcbnew.LoadBoard(str(src))
    save = pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard
    before, after = dest / "source.kicad_pcb", dest / "candidate.kicad_pcb"
    save(str(before), board)
    adapter = KiCadBoardBridge()
    start = perf_counter()
    data = adapter.build_pcb_data(board)
    config = adapter.build_krt_config(board, data, .1, net_ids=None)
    options = dgloss.GlossConfig(budget_seconds=20, move_vias=True,
                                 repeat_until_stable=True, g4_max_passes=1,
                                 stay_in_corridor=False)
    scope = dict(net_ids=None, excluded_net_ids=adapter.native_arc_net_ids(board),
                 seed_segments=[])
    original, changes = copy(data), []
    result["stage"] = "engine"
    t = perf_counter()
    outcome = dgloss.run_final_gloss(changes, data, config, options, **scope)
    result["engine"] = perf_counter() - t
    if not outcome.stats.get("g5_valid"):
        raise ValueError(outcome.stats.get("error", "G5 failed"))
    result["stage"] = "native"
    if outcome.stats["segment_changes"] or outcome.stats["via_changes"]:
        adapter.check_board(board, original, config, changes, outcome)
    result["stage"] = "finish"
    changes, outcome = finish(board, original, config, options, changes, outcome, **scope)
    if outcome.stats["segment_changes"] or outcome.stats["via_changes"] or outcome.input_strip_segments:
        adapter.apply_outcome(board, changes, outcome)
    save(str(after), board)
    result["total"] = perf_counter() - start
    result["stage"] = "external"
    t = perf_counter()
    certify(src, lambda p: shutil.copyfile(before, p), lambda _, p: shutil.copyfile(after, p))
    result["external"] = perf_counter() - t
    result["stage"] = "quality"
    result["geometry"] = compare(measure(before), measure(after))
    result["geometry"].pop("angles", None)
    result["stage"] = "complete"
    result["accepted"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = args.board.resolve(strict=True)
    if not source.is_file() or source.suffix != ".kicad_pcb":
        parser.error("Expected a .kicad_pcb file")
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    result = dict(board=source.name, accepted=False, stage="load", sha256={})
    try:
        run(source, dest, result)
    except Exception as exc:
        result["error"] = str(exc)
        raise
    finally:
        (dest / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    # KiCad's wx teardown can wait on a GUI event loop in a headless process.
    # Exit this one-shot worker only after closing the report and flushing IO.
    status = 0
    try:
        main()
    except Exception:
        traceback.print_exc()
        status = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(status)
