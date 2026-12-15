"""Publish only the certified copper edits. Preserve other board records."""

from pathlib import Path
import os
import re
import shutil
import tempfile
from .final_drc import certify
from dgloss.finish_subset import NativeTrials
from dgloss.krt_api import generate_segment_sexpr


def copper_records(text):
    depth = 0
    start = None
    kind = None
    for token in re.finditer(r'"(?:\\.|[^"\\])*"|\(|\)', text):
        char = token[0]
        if char == "(":
            if depth == 1:
                head = re.match(
                    r"(segment|via)\s", text[token.end() : token.end() + 10]
                )
                kind = head[1] if head else None
                start = token.start()
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 1 and kind:
                yield kind, start, token.end()
                kind = None
    if depth:
        raise ValueError("Invalid KiCad board syntax")


def render(source, target, pcb, outcome):
    raw = Path(source).read_bytes()
    text = raw.decode("utf-8")
    removed = {s.uuid for s in outcome.input_strip_segments}
    if any("new" not in r and r.get("stage") not in ("3A", "3B")
           for r in outcome.changes["vias"]):
        raise ValueError("Unverified via removal")
    moves = {r["old"].uuid: r.get("new") for r in outcome.changes["vias"]}
    if "" in removed or "" in moves:
        raise ValueError("Cannot identify a native copper record")
    chunks = []
    cursor = 0
    named = False
    for kind, a, b in copper_records(text):
        record = text[a:b]
        named |= bool(re.search(r'\(net\s+"', record))
        uid = re.search(r'\((?:uuid|tstamp)\s+"?([\w-]+)"?\)', record)
        if not uid:
            continue
        if kind == "segment" and uid[1] in removed:
            removed.remove(uid[1])
            replacement = ""
        elif kind == "via" and uid[1] in moves and moves[uid[1]] is None:
            moves.pop(uid[1])
            replacement = ""
        elif kind == "via" and uid[1] in moves:
            via = moves.pop(uid[1])
            replacement, count = re.subn(
                r"\(at\s+[-+.\deE]+\s+[-+.\deE]+\)",
                f"(at {via.x:.6f} {via.y:.6f})",
                record,
                count=1,
            )
            if not count:
                raise ValueError("Unrecognized via position")
        else:
            continue
        chunks.extend((text[cursor:a], replacement))
        cursor = b
    if removed or moves:
        raise ValueError("Source copper differs from the calculated input")
    end = text.rfind(")")
    chunks.append(text[cursor:end])
    for row in outcome.changes["segments"]:
        if "new" in row:
            s = row["new"]
            chunks.append(
                generate_segment_sexpr(
                    (s.start_x, s.start_y),
                    (s.end_x, s.end_y),
                    s.width,
                    s.layer,
                    s.net_id,
                    pcb.nets[s.net_id].name if named else None,
                )
                + "\n"
            )
    chunks.append(text[end:])
    Path(target).write_bytes("".join(chunks).encode("utf-8"))


def publish(args, original, config, results, outcome):
    source = Path(args.input_file)
    destination = Path(args.output_file)
    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / source.name

        def after(before, target):
            debug_layer = None
            render(before, target, original, outcome)
            if args.debug_layer:
                from .debug_overlay import write_cli_debug_overlay

                debug_layer = write_cli_debug_overlay(
                    target, outcome.visual_changes, args.debug_layer
                )
            outcome._drc_debug = debug_layer

        outcome.stats["native_drc_ms"] = certify(
            source,
            lambda p: shutil.copyfile(source, p),
            after,
            names={n: v.name for n, v in original.nets.items()},
            trials=NativeTrials(original, config, results, outcome),
        )
        # A failed pad retry can be the last render even when an earlier
        # certificate wins. Publish exactly the bytes from the winning DRC.
        staged.write_bytes(outcome._drc_board.pcb)
        debug_layer = outcome._drc_debug
        for suffix in (".kicad_pro", ".kicad_dru"):
            side = source.with_suffix(suffix)
            target = destination.with_suffix(suffix)
            if side.exists() and not target.exists():
                shutil.copyfile(side, target)
            elif target.exists() and (
                not side.exists() or side.read_bytes() != target.read_bytes()
            ):
                raise ValueError("Output project rules differ from the certified board")
        os.replace(staged, destination)
    return debug_layer
