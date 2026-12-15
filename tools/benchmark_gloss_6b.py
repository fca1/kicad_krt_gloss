"""Run five paired benchmarks with KiCad Python, on fresh copies."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main(source, output):
    output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
               RAYON_NUM_THREADS="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    rows = []
    for i in range(5):
        for native in (i % 2, 1 - i % 2):
            name = ("rust" if native else "python") + str(i + 1)
            dest = output / name
            with (output / (name + ".log")).open("wb") as log:
                subprocess.run([sys.executable, "-B", ROOT / "tools/benchmark_pareto.py",
                                source, dest], stdout=log, stderr=subprocess.STDOUT,
                               env=dict(env, GLOSS_CORE_6B=str(native)), check=True)
            data = json.loads((dest / "result.json").read_bytes())
            if not data["accepted"]:
                raise RuntimeError(name)
            row = {k: data[k] for k in ("engine", "total", "external", "sha256", "copper_sha256",
                   "native_length_mm", "via_out", "excluded", "stats", "native_ms")}
            row.update(run=name, bends=data["geometry"]["output"]["bends"],
                       sharp=data["geometry"]["output"]["sharp"],
                       degraded=data["geometry"]["degraded"], lost=data["geometry"]["lost"])
            rows.append(row)
            print(name, row["engine"], row["total"], row["copper_sha256"][:10], flush=True)
            (output / "summary.json").write_text(json.dumps(rows, indent=2), encoding="utf8")
    if any(row["sha256"] != rows[0]["sha256"] or
           row["copper_sha256"] != rows[0]["copper_sha256"] for row in rows):
        raise SystemExit("Input or copper mismatch")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2]).resolve())
