"""Private GLOSS accelerator. Explicit opt-in is strict for differential tests."""
import os
import platform
import sys
import warnings
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def _filename(system, machine):
    if machine.lower() not in ("amd64", "x86_64"):
        return None
    if system == "win32":
        return "gloss_core-windows-x86_64.pyd"
    if system.startswith("linux"):
        return "gloss_core-linux-x86_64.so"
    return None


def _load():
    mode = os.environ.get("GLOSS_CORE_6B", "auto")
    if mode == "0":
        return None
    name = _filename(sys.platform, platform.machine())
    if not name:
        if mode == "1":
            raise ImportError("No gloss_core binary for this platform")
        return None
    binary = Path(__file__).resolve().parents[1] / "gloss_core" / "bin" / name
    try:
        # Never import a same-named extension from another plugin or sys.path.
        spec = spec_from_file_location("gloss_core", binary)
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        if not hasattr(module, "Index") or not hasattr(module, "_touches_other_same_net"):
            raise ImportError("Incompatible gloss_core")
        return module
    except (ImportError, OSError) as exc:
        if mode == "1":
            raise
        warnings.warn(f"KRGloss: {exc}. Using Python geometry.", RuntimeWarning)
        return None


core = _load()


def _index(ids, columns, adapter, is_pad):
    # KRT infers the dtype independently on each axis. Integral coordinates
    # are valid, but the Rust interface requires i64 IDs and f64 geometry.
    import numpy as np
    return core.Index(np.asarray(ids, dtype=np.int64),
                      [np.asarray(c, dtype=np.float64) for c in columns],
                      adapter.net_clearances or {},
                      {} if is_pad else (adapter.track_clearances or {}), is_pad)


def pads(adapter, layer):
    from .krt_sweep import _foreign_pad_arrays
    cache = adapter.__dict__.setdefault("_native_pads", {})
    if layer not in cache:
        ids, *columns, custom = _foreign_pad_arrays(adapter.pcb, layer)
        from .clearance_preparation import polygon_bounds
        # The regular array excludes custom polygons. Keep these separately
        # for the same KRT predicate used on the pure Python path.
        adapter.__dict__.setdefault("_native_custom", {})[layer] = [
            (net, pad, polygon_bounds(pad.polygons)) for net, pad in custom]
        cache[layer] = _index(ids, columns, adapter, True)
    return cache[layer]


def tracks(adapter, layer):
    # This dict belongs to stable_copper(), never to the adapter lifetime.
    cache = adapter._copper_batch.setdefault("_native_tracks", {})
    if layer not in cache:
        arrays, _ = adapter._prepared_copper(layer, need_bounds=False)
        cache[layer] = _index(arrays[0], arrays[1:], adapter, False)
    else:
        # A native index hit reuses the same copper without asking NumPy again.
        adapter.copper_data_stats["reuses"] += 1
    return cache[layer]


def check(adapter, segments):
    from .clearance_preparation import finish_segment, early_segment, custom_distance
    from .krt_api import FP_EPS_MM
    first = segments[0]
    net, layer = first.net_id, first.layer
    if any(s.net_id != net or s.layer != layer for s in segments):
        return None
    pad_index = pads(adapter, layer)
    custom = adapter._native_custom[layer]
    certificates = adapter._copper_batch.setdefault("certificates", {})
    pending = []
    for s in segments:
        key = (net, layer, s.width, s.start_x, s.start_y, s.end_x, s.end_y)
        if key in certificates:
            adapter.copper_data_stats["certificate_hits"] += 1
            if not certificates[key]:
                return False
        else:
            pending.append((key, s))
    if not pending:
        return True
    effective = adapter._effective_clearance(net, layer)
    results = pad_index.early_segment(tracks(adapter, layer), net,
        [(key[3:], s.width / 2) for key, s in pending], effective, FP_EPS_MM)
    for (key, s), verdict in zip(pending, results, strict=True):
        if verdict is None:
            ok = early_segment(adapter, s)
        else:
            ok = verdict
            if ok and custom:
                half = s.width / 2
                ok = custom_distance(adapter, custom, net, *key[3:], effective, half) >= (
                    effective + half - FP_EPS_MM)
            ok = ok and finish_segment(adapter, s, effective)
        certificates[key] = ok
        if not ok:
            return False
    return True
