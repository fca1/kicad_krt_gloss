"""Private stdin/stdout worker, independent of the editor and routing code.

Run SciPy on this interpreter's main thread. The process lives for exactly
one joint refinement, including all its cuts and successive batches.
"""

import json
import sys


def solve(costs, groups, limits, seconds):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    rows, cols = zip(*((j, k) for j, g in enumerate(groups) for k in g))
    mat = coo_matrix(
        (np.ones(len(rows)), (rows, cols)), shape=(len(groups), len(costs))
    )
    options = {"mip_rel_gap": 0.0}
    if seconds is not None:
        options["time_limit"] = seconds
    result = milp(
        costs,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(mat, ub=limits),
        options=options,
    )
    if not result.success:
        return None
    if not np.all(np.isfinite(result.x)) or not np.all(
        np.minimum(abs(result.x), abs(result.x - 1)) <= 1e-6
    ):
        raise ValueError("Non-binary MILP solution")
    return np.flatnonzero(result.x > 0.5).tolist()


def main():
    try:
        from scipy.optimize import milp  # noqa: F401
    except ImportError:
        # Consume the request first so a large write cannot hit a broken pipe.
        if sys.stdin.buffer.readline():
            print('[1,"unavailable"]', flush=True)
        return
    for line in sys.stdin.buffer:
        seq, costs, groups, limits, seconds = json.loads(line)
        chosen = solve(costs, groups, limits, seconds)
        print(json.dumps([seq, chosen], separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
