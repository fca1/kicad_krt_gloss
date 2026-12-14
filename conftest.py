"""Bootstrap the private KRT runtime before any test imports dgloss."""

from pathlib import Path
import sys
from kicad_krt_gloss.runtime import configure_krt_runtime

root = configure_krt_runtime()
# Historical fixtures also compare against the upstream, flat KRT modules.
for directory in (Path(__file__).parent / "tests", root / "py_router",
                  root / "rust_router", root):
    sys.path.insert(0, str(directory))
