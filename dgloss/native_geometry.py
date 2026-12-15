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


def pads(adapter, layer):
    from .krt_sweep import _foreign_pad_arrays
    cache = adapter.__dict__.setdefault("_native_pads", {})
    if layer not in cache:
        ids, *columns, custom = _foreign_pad_arrays(adapter.pcb, layer)
        # Custom polygons require KRT's complete polygon predicate.
        cache[layer] = None if custom else core.Index(
            ids, columns, adapter.net_clearances or {}, {}, True)
    return cache[layer]


def tracks(adapter, layer):
    # This dict belongs to stable_copper(), never to the adapter lifetime.
    cache = adapter._copper_batch.setdefault("_native_tracks", {})
    if layer not in cache:
        arrays, _ = adapter._prepared_copper(layer)
        cache[layer] = core.Index(arrays[0], arrays[1:], adapter.net_clearances or {},
                                  adapter.track_clearances or {}, False)
    return cache[layer]


def check(adapter, segments):
    from .clearance_preparation import finish_segment, early_segment
    from .krt_api import FP_EPS_MM
    first = segments[0]
    net, layer = first.net_id, first.layer
    if any(s.net_id != net or s.layer != layer for s in segments):
        return None
    pad_index = pads(adapter, layer)
    if pad_index is None:
        return None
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
            ok = verdict and finish_segment(adapter, s, effective)
        certificates[key] = ok
        if not ok:
            return False
    return True
