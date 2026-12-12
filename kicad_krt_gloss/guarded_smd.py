"""Run the SMD search on the certified V1 transaction before the single live apply."""

from copy import copy
from pathlib import Path
import shutil
import tempfile

from .board_adapter import render_native_outcome
from .final_drc import certify
from dgloss.branches import elementary_branch_segment_ids
from dgloss.changes import GlossChanges
from dgloss.finish_engine import run_final_gloss
from dgloss.krt_api import mm_to_iu
from dgloss.outcome_geometry import _final_visual_changes
from dgloss.smd_metrics import compare, measure


def _after_v1(initial, baseline):
    data = copy(initial)
    edits = baseline.visual_changes
    removed = {id(r["old"]) for r in edits["segments"] if "old" in r}

    # The V1 solver can retain sub-nanometre coordinates. Start phase two
    # from exactly the geometry written by the KiCad adapter.
    def native_copy(obj, fields):
        native = copy(obj)
        for field in fields:
            setattr(native, field, mm_to_iu(getattr(obj, field)) / 1e6)
        return native

    added = [
        native_copy(r["new"], ("start_x", "start_y", "end_x", "end_y", "width"))
        for r in edits["segments"]
        if "new" in r
    ]
    via_edits = [dict(r, new=native_copy(r["new"], ("x", "y"))) for r in edits["vias"]]
    moves = {id(r["old"]): r["new"] for r in via_edits}
    data.segments = [s for s in initial.segments if id(s) not in removed] + added
    data.vias = [moves.get(id(v), v) for v in initial.vias]
    data._plane_fill_models = {}
    data._foreign_seg_arr_cache = None
    data._gloss_views = None
    data._gloss_reference_grades = {}
    return data, added, via_edits


def _certify_pair(project, before, after):
    return certify(
        project,
        lambda p: shutil.copyfile(before, p),
        lambda _, p: shutil.copyfile(after, p),
    )


def finish(
    board,
    initial,
    config,
    options,
    results,
    baseline,
    *,
    net_ids,
    excluded_net_ids,
    seed_segments,
):
    import pcbnew

    data, added, via_edits = _after_v1(initial, baseline)
    editable = None
    if seed_segments:
        editable, _ = elementary_branch_segment_ids(initial, seed_segments)
        if not editable:
            return results, baseline
        # The first pass already enforced the branch boundary. Its replacement
        # segments inherit editability even when the selected seed disappeared.
        editable.update(id(s) for s in added)
    extra = run_final_gloss(
        [],
        data,
        config,
        options,
        net_ids=net_ids,
        excluded_net_ids=excluded_net_ids,
        editable_ids=editable,
        smd_only=True,
    )
    if not extra.stats.get("g5_valid") or not extra.visual_changes["segments"]:
        print("SMD finish: retained V1 (no certified SMD change).")
        return results, baseline
    delta = _final_visual_changes(
        initial.segments,
        initial.vias,
        data,
        GlossChanges(vias=via_edits),
    )
    combined = copy(baseline)
    combined.stats = dict(baseline.stats)
    combined.input_strip_segments = [r["old"] for r in delta.segments if "old" in r]
    combined.visual_changes = combined.changes = delta.as_dict()
    stages = [
        dict(
            new_segments=[r["new"] for r in delta.segments if "new" in r],
            new_vias=[r["new"] for r in delta.vias],
        )
    ]
    names = {net: obj.name for net, obj in initial.nets.items()}
    project = board.GetFileName()
    if not project:
        raise ValueError("Save the board once so KiCad can resolve its project rules")
    with tempfile.TemporaryDirectory(prefix="krg-smd-") as directory:
        root = Path(directory)
        paths = []
        for label in ("source", "v1", "combined"):
            folder = root / label
            folder.mkdir()
            paths.append(folder / Path(project).name)
            for ext in (".kicad_pro", ".kicad_dru"):
                rule = Path(project).with_suffix(ext)
                if rule.exists():
                    shutil.copyfile(rule, folder / rule.name)
        source, v1, candidate = paths
        pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard(str(source), board)
        render_native_outcome(source, v1, names, results, baseline)
        render_native_outcome(source, candidate, names, stages, combined)
        before, after = measure(v1), measure(candidate)
        metrics = compare(before, after)
        if (
            after[0]["mm"] > before[0]["mm"] + 1e-9
            or metrics["bends_removed"] < 0
            or metrics["lost"]
            or metrics["degraded"]
            or not metrics["improved"]
        ):
            print("SMD finish: serialized geometry guard retained V1.")
            return results, baseline
        try:
            elapsed = _certify_pair(project, v1, candidate)
            elapsed += _certify_pair(project, source, candidate)
        except ValueError as exc:
            print(f"SMD finish: native DRC retained V1 ({exc}).")
            return results, baseline
    stats = combined.stats
    stats["segment_changes"] = len(delta.segments)
    stats["saved_mm"] += metrics["saved_mm"]
    stats["after_mm"] -= metrics["saved_mm"]
    stats["native_drc_ms"] = stats.get("native_drc_ms", 0) + elapsed
    stats["pad_entries_aligned"] = (
        stats.get("pad_entries_aligned", 0) + metrics["axial_gained"]
    )
    print(
        f"SMD finish: {metrics['improved']} improved pad entries, "
        f"{metrics['axial_gained']} newly axial, "
        f"{abs(metrics['saved_mm']):.4f} additional mm and {metrics['bends_removed']} bends removed."
    )
    return stages, combined
