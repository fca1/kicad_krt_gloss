"""Own the HiGHS subprocess and its two anonymous pipes.

Native thread cleanup in HiGHS can crash an embedded interpreter. Do not
retry in-process, even if Python is missing or the child returns bad data.
Only the integer packing problem crosses this boundary, never the PCB.
"""

from concurrent.futures import ThreadPoolExecutor, TimeoutError
import json
import math
from pathlib import Path
import subprocess
import sys

from .execution import perf_counter


class SolverError(RuntimeError):
    """Abort the transaction before G5 and any application to KiCad."""


class SolverUnavailable(Exception):
    """The child could not import the optional SciPy solver."""


def interpreter():
    # In embedded Python, sys.executable may designate the host editor.
    exe = Path(sys.executable)
    if exe.stem.lower().startswith("python") and exe.is_file():
        return exe
    for name in ("python.exe", "python3", "python"):
        candidate = exe.with_name(name)
        if candidate.is_file():
            return candidate
    for name in ("python.exe", "bin/python3"):
        candidate = Path(sys.prefix) / name
        if candidate.is_file():
            return candidate
    raise SolverError("Interpréteur Python du solveur HiGHS introuvable")


def launch():
    script = Path(__file__).with_name("milp_worker.py").resolve()
    try:
        return subprocess.Popen(
            [str(interpreter()), "-I", "-B", str(script)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        raise SolverError(f"Démarrage du solveur HiGHS impossible ({exc})") from exc


def exchange(proc, request, size):
    # Both pipe directions can block. Only this I/O thread touches the
    # streams while a request is pending. Killing the child unblocks both.
    proc.stdin.write(request)
    proc.stdin.flush()
    reply = proc.stdout.readline(size)
    if not reply:
        raise SolverError("Le processus HiGHS s'est interrompu")
    if not reply.endswith(b"\n"):
        raise SolverError("Réponse HiGHS incomplète")
    return reply


class Solver:
    def __init__(self):
        self.proc = None
        self.sequence = 0
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Gloss IPC")

    def __enter__(self):
        return self

    def close(self, *, abort):
        proc, self.proc = self.proc, None
        try:
            if proc is not None:
                if abort:
                    proc.kill()
                else:
                    proc.stdin.close()  # EOF requests orderly shutdown.
                try:
                    code = proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise SolverError("Arrêt du solveur HiGHS bloqué")
                if code and not abort:
                    raise SolverError(f"Arrêt anormal du solveur HiGHS ({code})")
        finally:
            self.pool.shutdown(wait=True)
            if proc is not None:
                proc.stdout.close()
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass

    def __exit__(self, kind, value, tb):
        self.close(abort=kind is not None)

    def solve(self, costs, groups, limits, deadline):
        remaining = deadline - perf_counter()
        if remaining <= 0:
            return None
        if self.proc is None:
            self.proc = launch()
        self.sequence += 1
        request = (
            json.dumps(
                [
                    self.sequence,
                    costs,
                    groups,
                    limits,
                    remaining if math.isfinite(remaining) else None,
                ],
                separators=(",", ":"),
                allow_nan=False,
            ).encode("ascii")
            + b"\n"
        )
        future = self.pool.submit(exchange, self.proc, request, 128 + 16 * len(costs))
        while True:
            # Uses the same pause/cancel checkpoints as candidate enumeration.
            remaining = deadline - perf_counter()
            if remaining <= 0:
                self.close(abort=True)
                return None
            try:
                reply = future.result(timeout=min(remaining, 0.05))
                break
            except TimeoutError:
                continue
            except OSError as exc:
                raise SolverError("Communication HiGHS interrompue") from exc
        try:
            seq, chosen = json.loads(reply)
        except (ValueError, TypeError) as exc:
            raise SolverError("Réponse HiGHS illisible") from exc
        if type(seq) is not int or seq != self.sequence:
            raise SolverError("Réponse HiGHS désynchronisée")
        if seq == 1 and chosen == "unavailable":
            raise SolverUnavailable()
        if chosen is None or perf_counter() >= deadline:
            return None
        if (
            not isinstance(chosen, list)
            or any(type(i) is not int or not 0 <= i < len(costs) for i in chosen)
            or len(set(chosen)) != len(chosen)
        ):
            raise SolverError("Indices HiGHS invalides")
        return chosen
