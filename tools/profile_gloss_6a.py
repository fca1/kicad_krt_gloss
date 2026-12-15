"""Lot 6A. Exécuter avec le Python KiCad, sur des copies dans un dossier neuf."""
import argparse
import cProfile
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

BOARDS = """set17/rfswitch01 set23/micro_dmm set1/megadesk
set10/cgmatt__nano_eeprom_programmer set10/unsignedarduino__esp32_camera_pcb
set11/meshbot_v1 set12/tensorrail_mini set15/bm_svf set15/gb_cart256k
set19/spwm_sine_inverter set21/picofx_pump set22/crazyflie_fpga_deck
set22/esp32s3_m2_som set23/a7s_backplane""".split()


def worker(source, dest, mode):
    from benchmark_pareto import run
    profiler = cProfile.Profile() if mode == "profile" else None
    result = dict(board=source.name, accepted=False, stage="load", sha256={}, budget=120)
    try:
        # Même marge dans les deux séries pour éviter la troncature sous cProfile.
        run(source, dest, result, budget=result["budget"], profiler=profiler)
        if profiler is not None:
            profiler.dump_stats(str(dest / "engine.prof"))
    except Exception as exc:
        result["error"] = str(exc)
        raise
    finally:
        (dest / "result.json").write_text(json.dumps(result, indent=2), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--worker", choices=["control", "profile"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        # Comme le banc Pareto, ne pas attendre la boucle wx en fin de processus.
        code = 0
        try:
            worker(args.sources.resolve(), args.out.resolve(), args.worker)
        except Exception:
            traceback.print_exc()
            code = 1
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    args.out.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
               RAYON_NUM_THREADS="1", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    failed = []
    for i, board in enumerate(BOARDS):
        src = (args.sources / (board + ".kicad_pcb")).resolve(strict=True)
        for mode in (["control", "profile"] if i % 2 == 0 else ["profile", "control"]):
            dest = args.out / mode / board
            dest.mkdir(parents=True)
            with (dest / "run.log").open("wb") as log:
                status = subprocess.run([sys.executable, "-B", __file__, src, dest,
                                         "--worker", mode], env=env, stdout=log,
                                        stderr=subprocess.STDOUT).returncode
            print(board, mode, status, flush=True)
            if status:
                failed.append(str(dest))
                if i == 0:
                    break
        if i == 0 and failed:
            break
    if failed:
        raise SystemExit(failed)


if __name__ == "__main__":
    main()
