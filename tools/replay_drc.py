"""Replay a captured source/proposal pair without resaving or changing UUIDs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import sys
from types import ModuleType


def replay(trace, dest, repetitions):
    pkg = ModuleType("_replay")
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "kicad_krt_gloss")]
    sys.modules[pkg.__name__] = pkg
    from _replay.final_drc import cli_path, run_drc

    cli = cli_path()
    paths = [next(p.glob("*.kicad_pcb")) for p in sorted(trace.iterdir())
             if p.name.endswith(("-before", "-after"))][:2]
    if len(paths) != 2 or {p.parent.name[3:] for p in paths} != {"before", "after"}:
        raise ValueError("Expected a complete first validation")
    paths.sort(key=lambda p: p.parent.name.endswith("-after"))
    dest.mkdir(parents=True, exist_ok=False)
    summary = []
    for i in range(repetitions):
        pair = []
        # Alternate sequential and concurrent comparisons on identical bytes.
        for path in paths:
            folder = dest / str(i) / path.parent.name
            folder.mkdir(parents=True)
            for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
                source = path.with_suffix(suffix)
                if source.is_file():
                    shutil.copyfile(source, folder / source.name)
            pair.append(folder / path.name)
        with ThreadPoolExecutor(max_workers=1 + i % 2) as pool:
            before, after = pool.map(lambda board: run_drc(cli, board), pair)
        summary.append(dict(parallel=bool(i % 2), added=sum((after-before).values()),
                            removed=sum((before-after).values()),
                            sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in pair]))
        (dest / "results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--count", type=int, default=30)
    args = parser.parse_args()
    replay(args.trace, args.dest, args.count)
