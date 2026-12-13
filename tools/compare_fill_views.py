"""Compare KRT's complete and local fill rasters on benchmark copies."""
import sys
from pathlib import Path
from types import ModuleType

import numpy as np


def check(directory):
    import gloss
    from dgloss.zone_windows import local_views, krt
    src = next((directory / 'input').glob('*.kicad_pcb'))
    args = gloss.build_parser().parse_args([str(src), '--grid-step', '0.1'])
    for filename in ('source.kicad_pcb', 'candidate.kicad_pcb'):
        board = gloss.parse_kicad_pcb(str(directory / filename), guide_layer='')
        gloss.build_krt_config(args, board, None)
        compared = cells = 0
        for net in sorted({z.net_id for z in board.zones if z.net_id}):
            zones = [z for z in board.zones if z.net_id == net]
            views = local_views(board, zones)
            for z in zones:
                view = views.get(id(z))
                if view is None:
                    continue
                local = krt.get_zone_model(view, z)
                full = krt.get_zone_model(board, z)
                if local is None or full is None:
                    if local is not full:
                        raise AssertionError((directory, net, z.layer, "model availability"))
                    continue
                np.testing.assert_array_equal(local.labels, full.labels)
                compared += 1
                cells += local.labels.size
        print(directory.name, filename, compared, cells, flush=True)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    pkg = ModuleType("kicad_krt_gloss")
    pkg.__path__ = [str(root / pkg.__name__)]
    sys.modules[pkg.__name__] = pkg
    for name in sys.argv[1:]:
        check(Path(name))
