"""Persist dialog options in the current KiCad profile."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


GRID = dict(min=0.01, max=2.0)
BUDGET = dict(min=10.0, max=240.0)
CONVERGENCE = dict(min=0, max=40)
_LIMITS = {"grid_step": GRID, "budget_seconds": BUDGET, "g4_min_gain_percent": CONVERGENCE}


def validated(data, defaults):
    result = dict(defaults)
    if not isinstance(data, dict):
        return result
    for key, default in defaults.items():
        value = data.get(key)
        if isinstance(default, bool):
            if type(value) is bool:
                result[key] = value
        elif key in _LIMITS:
            limits = _LIMITS[key]
            if type(value) not in (int, float):
                continue
            if isinstance(default, int) and type(value) is not int:
                continue
            if limits["min"] <= value <= limits["max"]:
                result[key] = type(default)(value)
    return result


def load(path, defaults):
    try:
        return validated(json.loads(path.read_text(encoding="utf-8")), defaults)
    except (OSError, ValueError, RecursionError):
        return dict(defaults)


def save(path, values, defaults):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w",
                            encoding="utf-8") as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(json.dumps(validated(values, defaults), indent=2),
                             encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
