"""Regression tests for the disposable HiGHS process under a Gloss thread."""

from collections import Counter
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from kicad_krt_gloss.runtime import configure_krt_runtime

configure_krt_runtime()
from dgloss import execution, milp_process, packing


def fake_worker(monkeypatch, program):
    children = []

    def launch():
        proc = subprocess.Popen(
            [sys.executable, "-I", "-B", "-c", "import sys, os, time\n" + program],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        children.append(proc)
        return proc

    monkeypatch.setattr(milp_process, "launch", launch)
    return children


def run(solver):
    return solver.solve([-1, -2], [[0, 1]], [1], time.perf_counter() + 10)


def test_kicad_host_uses_sibling_python_not_the_editor(monkeypatch, tmp_path):
    exe = tmp_path / "python.exe"
    exe.touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "kicad.exe"))
    assert milp_process.interpreter() == exe


def test_lazy_start_for_uncontested_edits_and_expired_budget(monkeypatch):
    monkeypatch.setattr(
        milp_process, "launch", lambda: pytest.fail("unexpected launch")
    )
    with milp_process.Solver() as solver:
        assert solver.solve([-1], [[0]], [1], 0) is None
        edits = [SimpleNamespace(resources=lambda: [], gain=i, turns=1) for i in (1, 2)]
        assert packing.select(edits, set(), float("inf"), Counter(), solver) == [0, 1]


def test_real_solver_reused_off_thread_and_no_milp_in_host(monkeypatch):
    import scipy.optimize

    monkeypatch.setattr(
        scipy.optimize, "milp", lambda *a, **k: pytest.fail("unsafe call")
    )
    result = []

    def task():
        with milp_process.Solver() as solver:
            result.append(run(solver))
            proc = solver.proc
            result.append(solver.solve([-4, -2], [[0, 1]], [1], float("inf")))
            assert solver.proc is proc and proc.pid != os.getpid()
        result.append(proc.poll())

    thread = threading.Thread(target=task)
    thread.start()
    thread.join(15)
    assert not thread.is_alive()
    assert result == [[1], [0], 0]


@pytest.mark.parametrize(
    "reply",
    [
        "oops",
        "[2,[1]]",
        "[1,[2]]",
        "[1,[-1]]",
        "[1,[true]]",
        "[1,[0,0]]",
        "[1,[0.5]]",
        "[1,{}]",
        "x" * 512,
    ],
)
def test_bad_replies_fail_closed(monkeypatch, reply):
    children = fake_worker(monkeypatch, f"input()\nprint({reply!r},flush=True)")
    with pytest.raises(milp_process.SolverError):
        with milp_process.Solver() as solver:
            run(solver)
    assert children[0].poll() is not None


def test_cardinality_rechecked_in_host(monkeypatch):
    fake_worker(monkeypatch, "input()\nprint('[1,[0,1]]',flush=True)")
    edits = [
        SimpleNamespace(resources=lambda: ["one"], gain=i, turns=1) for i in (1, 2)
    ]
    with pytest.raises(ValueError, match="inconsistent"):
        packing.select(edits, set(), float("inf"), Counter())


@pytest.mark.parametrize("after_reply", [False, True])
def test_native_exit_during_search_or_final_cleanup_aborts(monkeypatch, after_reply):
    code = "input()\n"
    if after_reply:
        code += "print('[1,[1]]',flush=True)\nsys.stdin.read()\n"
    children = fake_worker(monkeypatch, code + "os._exit(37)")
    with pytest.raises(milp_process.SolverError):
        with milp_process.Solver() as solver:
            run(solver)
    assert len(children) == 1 and children[0].poll() == 37


def test_missing_scipy_is_distinct_from_process_failure(monkeypatch):
    fake_worker(
        monkeypatch,
        """input()
print('[1,"unavailable"]',flush=True)""",
    )
    with pytest.raises(milp_process.SolverUnavailable):
        with milp_process.Solver() as solver:
            run(solver)


def test_hung_solver_reaped_when_deadline_expires(monkeypatch):
    children = fake_worker(monkeypatch, "time.sleep(20)")
    with milp_process.Solver() as solver:
        # Saturate the stdin pipe too. A blocking write must not trap Gloss.
        assert solver.solve([1] * 100000, [[1]], [1], time.perf_counter() + 0.3) is None
    assert children[0].poll() is not None


def test_cancel_reaps_pending_worker(monkeypatch):
    control = execution.RunControl()
    monkeypatch.setattr(execution._thread, "control", control, raising=False)
    children = fake_worker(monkeypatch, "input()\ntime.sleep(20)")
    timer = threading.Timer(0.2, control.cancel)
    timer.start()
    try:
        with pytest.raises(execution.GlossCancelled):
            with milp_process.Solver() as solver:
                run(solver)
    finally:
        timer.cancel()
    assert children[0].poll() is not None
