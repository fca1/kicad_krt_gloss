"""Certify a proposed native board against the input with the KiCad 10 DRC."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter


def findings(report):
    result = Counter()
    for section in ("violations", "unconnected_items", "schematic_parity"):
        for finding in report[section]:
            item = dict(finding)
            item["items"] = sorted(
                (
                    {k: v for k, v in obj.items() if k != "uuid"}
                    for obj in item["items"]
                ),
                key=lambda obj: json.dumps(obj, sort_keys=True),
            )
            result[section, json.dumps(item, sort_keys=True)] += 1
    return result


def cli_path():
    for path in (
        Path(sys.executable).with_name("kicad-cli.exe"),
        os.getenv("KICAD_CLI"),
        shutil.which("kicad-cli"),
    ):
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError("KiCad 10 CLI unavailable for final DRC")


def run_drc(cli, board):
    report = board.with_suffix(".json")
    subprocess.run(
        [
            cli,
            "pcb",
            "drc",
            "--format",
            "json",
            "--units",
            "mm",
            "--severity-all",
            "--all-track-errors",
            "--refill-zones",
            "-o",
            str(report),
            str(board),
        ],
        capture_output=True,
        check=True,
    )
    data = json.loads(report.read_text(encoding="utf-8"))
    if not data["kicad_version"].startswith("10.0."):
        raise RuntimeError("Track Gloss V2 requires the KiCad 10.0 DRC")
    return findings(data)


def certify(source, save_before, save_after, *, exclude=None, names=None):
    """Retry without implicated nets; each retained board gets full DRC."""
    started = perf_counter()
    source = Path(source).resolve()
    cli = cli_path()
    with tempfile.TemporaryDirectory(prefix="track-gloss-v2-") as directory:
        boards = []
        for label in ("before", "after"):
            parent = Path(directory) / label
            parent.mkdir()
            for suffix in (".kicad_pro", ".kicad_dru"):
                side = source.with_suffix(suffix)
                if side.is_file():
                    shutil.copy2(side, parent / side.name)
            boards.append(parent / source.name)
        save_before(boards[0])
        save_after(boards[0], boards[1])
        with ThreadPoolExecutor(max_workers=2) as pool:
            before, after = pool.map(lambda board: run_drc(cli, board), boards)
        added = after - before
        # Dropping one net restores its original copper, which can constrain a
        # retained neighbour. Permit one more dependency correction. Each
        # correction must remove newly implicated nets and receives a full DRC.
        withdrawn = set()
        for _ in range(2):
            if not (added and exclude and names):
                break
            descriptions = [
                item["description"]
                for _, key in added
                for item in json.loads(key)["items"]
            ]
            suspect = {
                net
                for net, name in names.items()
                if any(f"[{name}]" in desc for desc in descriptions)
            } - withdrawn
            if not suspect or not exclude(suspect):
                break
            withdrawn.update(suspect)
            save_after(boards[0], boards[1])
            added = run_drc(cli, boards[1]) - before
        if added:
            _, sample = next(iter(added))
            raise ValueError(
                f"KiCad DRC rejected {sum(added.values())} new or changed findings: "
                + json.loads(sample)["description"]
            )
    return round((perf_counter() - started) * 1000, 1)
