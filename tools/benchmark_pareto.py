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
import re
import shutil
import sys
import traceback
from time import perf_counter
from types import ModuleType


def copper_signature(path):
    """Compare KiCad's serialized routing, ignoring only UUIDs and item order."""
    from dgloss.krt_api import find_matching_paren

    text = path.read_text(encoding="utf-8")
    # KiCad 10 writes top-level items at one tab. Keep duplicate tracks and
    # all physical properties, including layers, locks and via padstacks.
    blocks = []
    for match in re.finditer(r"(?m)^\t\((?:segment|via|arc)\s", text):
        start = match.start() + 1
        block = text[start:find_matching_paren(text, start)]
        blocks.append(re.sub(r'(?m)^\t\t\(uuid "[^"]+"\)$', "", block))
    if not blocks:
        raise ValueError("No serialized routing found")
    return hashlib.sha256("\n".join(sorted(blocks)).encode()).hexdigest()


def trace_validation(drc, dest, result):
    """Archive each detached input and report before the worker removes them."""
    from itertools import count
    from dgloss.finish_subset import NativeTrials

    numbers = count()
    scans, retries = [], []
    result.update(scans=scans, retries=retries)
    run_drc, reject = drc.run_drc, NativeTrials.reject

    def scan(cli, board):
        folder = dest / "trace" / f"{next(numbers):02d}-{board.parent.name}"
        folder.mkdir(parents=True)
        started = perf_counter()
        try:
            return run_drc(cli, board)
        finally:
            elapsed = perf_counter() - started
            for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".json"):
                side = board.with_suffix(suffix)
                if side.exists():
                    shutil.copyfile(side, folder / side.name)
            scans.append(dict(stage=result["stage"], path=folder.name, seconds=elapsed,
                              copper=copper_signature(board)))

    def trial(self, excluded, **options):
        started = perf_counter()
        try:
            return reject(self, excluded, **options)
        finally:
            retries.append(dict(request=sorted(excluded), seconds=perf_counter() - started,
                                actual=self.outcome.stats.get("native_drc_rejected_nets")))

    # The benchmark process runs exactly one board. No hooks in the GUI.
    drc.run_drc = scan
    NativeTrials.reject = trial


def run(source, dest, result, root=None, *, budget=20, profiler=None):
    root = root or Path(__file__).resolve().parents[1]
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

    if os.getenv("GLOSS_BENCH_TRACE") == "1":
        from _benchmark_bridge import final_drc
        trace_validation(final_drc, dest, result)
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
    options = dgloss.GlossConfig(budget_seconds=budget, move_vias=True,
                                 repeat_until_stable=True, g4_max_passes=1,
                                 stay_in_corridor=False)
    scope = dict(net_ids=None, excluded_net_ids=getattr(data, "gloss_unsafe_arc_nets",
                                                       adapter.native_arc_net_ids(board)),
                 seed_segments=[])
    if result.get("seed"):
        layer, *coords = result["seed"]
        a, b, x, y = map(float, coords)
        scope["seed_segments"] = [
            s for s in data.segments if s.layer == layer and
            {(s.start_x, s.start_y), (s.end_x, s.end_y)} == {(a, b), (x, y)}]
        if len(scope["seed_segments"]) != 1:
            raise ValueError("The benchmark needs one unique seed")
    original, changes = copy(data), []
    result["stage"] = "engine"
    t = perf_counter()
    if result.get("reference"):
        # The optimizer sees only the source edges. Freeze all remaining
        # copper, including other branches and other portions of this net.
        from reference_paths import refs
        from dgloss.pipeline import run_post_smooth_gloss

        net, layer, width, path, _ = refs[result["reference"]]
        edges = {frozenset(pair) for pair in zip(path, path[1:])}
        picked = [s for s in data.segments if data.nets[s.net_id].name == net
                  and s.layer == layer and s.width == width and frozenset((
                      (s.start_x, s.start_y), (s.end_x, s.end_y))) in edges]
        if len(picked) != len(edges):
            raise ValueError("Reference window does not match the input")
        allowed = {id(s) for s in picked}
        scope.update(net_ids=[picked[0].net_id], _editable_segment_ids=allowed)
        outcome = run_post_smooth_gloss(changes, data, config, options, **scope)
        if outcome.visual_changes["vias"] or any(
                id(row["old"]) not in allowed for row in outcome.visual_changes["segments"]
                if "old" in row):
            raise ValueError("Reference window exceeded")
    else:
        engine = dgloss.run_final_gloss
        if profiler is not None:
            engine = lambda *a, **kw: profiler.runcall(dgloss.run_final_gloss, *a, **kw)
        outcome = engine(changes, data, config, options, **scope)
    result["engine"] = perf_counter() - t
    result["via_in"] = len(original.vias)
    result["stats"] = {k: v for k, v in outcome.stats.items()
                       if k.endswith("_ms") or k in ("via_nudges_proposed", "vias_removed")}
    result["joint"] = outcome.stats.get("joint", {})
    result["caches"] = {k: outcome.stats.get(k, {}) for k in ("search_cache", "copper_data_cache")}
    if not outcome.stats.get("g5_valid"):
        raise ValueError(outcome.stats.get("error", "G5 failed"))
    result["stage"] = "native"
    if outcome.stats["segment_changes"] or outcome.stats["via_changes"]:
        adapter.check_board(board, original, config, changes, outcome)
    result["audit"] = outcome.stats.get("native_drc_comparisons", [])
    result["stage"] = "finish"
    if not result.get("reference"):
        changes, outcome = finish(board, original, config, options, changes, outcome, **scope)
    result["arcs"] = outcome.stats.get("arcs_created", 0)
    result["arc_saved_mm"] = outcome.stats.get("arc_saved_mm", 0.)
    result["arc_steps"] = outcome.stats.get("arc_steps", 0)
    result["arc_max_error"] = outcome.stats.get("arc_max_error", 0.)
    if outcome.stats["segment_changes"] or outcome.stats["via_changes"] or outcome.input_strip_segments:
        adapter.apply_outcome(board, changes, outcome)
    save(str(after), board)
    result["total"] = perf_counter() - start
    # KRT measures an arc as a series of chords. Keep native object counts
    # and true track lengths alongside the historical chord-based metrics.
    tracks = [t for t in board.GetTracks() if t.GetClass() in ("PCB_TRACK", "PCB_ARC")]
    # Retained copper may differ from the engine proposal after native retries.
    result["via_out"] = sum(t.GetClass() == "PCB_VIA" for t in board.GetTracks())
    result["post"] = {k: v for k, v in outcome.stats.items()
                      if k in ("recovery_marginal_skipped", "recovery_drill_skipped", "restored_before_transfers")}
    result["native_objects"] = len(tracks)
    result["native_arc_count"] = sum(t.GetClass() == "PCB_ARC" for t in tracks)
    result["native_length_mm"] = sum(t.GetLength() for t in tracks) / 1e6
    result["native_ms"] = outcome.stats.get("native_drc_ms", 0)
    result["excluded"] = {key: outcome.stats.get(key, []) for key in
                          ("g5_rejected_nets", "native_drc_rejected_nets")}
    # Measure reopening a board with the Gloss comparison layer separately.
    result["stage"] = "reimport"
    t = perf_counter()
    adapter.build_pcb_data(board)
    result["reimport"] = perf_counter() - t
    result["copper_sha256"] = copper_signature(after)
    result["stage"] = "external"
    t = perf_counter()
    certify(src, lambda p: shutil.copyfile(before, p), lambda _, p: shutil.copyfile(after, p))
    result["external"] = perf_counter() - t
    result["stage"] = "quality"
    result["geometry"] = compare(measure(before), measure(after))
    from gloss_quality import features, compare_routes
    result["routes"] = compare_routes(features(before), features(after))
    result["stage"] = "complete"
    result["accepted"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--root", type=Path, help="Local Gloss checkout including KRT")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--seed", nargs=5, metavar=("LAYER", "X1", "Y1", "X2", "Y2"))
    selection.add_argument("--reference", help="Restrict G0–G5 to one manual source window")
    args = parser.parse_args()
    source = args.board.resolve(strict=True)
    if not source.is_file() or source.suffix != ".kicad_pcb":
        parser.error("Expected a .kicad_pcb file")
    dest = args.output.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    result = dict(board=source.name, accepted=False, stage="load", sha256={})
    if args.seed:
        result["seed"] = args.seed
    if args.reference:
        result["reference"] = args.reference
    try:
        run(source, dest, result, args.root.resolve(strict=True) if args.root else None)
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
