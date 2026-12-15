from types import SimpleNamespace
import pytest
from dgloss.changes import GlossChanges
from dgloss.krt_api import Segment
from dgloss.krt_clearance import KrtClearanceAdapter
from dgloss.tip_support import lost_support
from test_spatial_clearance_filters import adapter, pad, hole_decision


@pytest.mark.parametrize("minimum,local,limit", [(.25, 0, .25), (.1, 0, .2), (.25, .4, .4)])
def test_hole_rule(minimum, local, limit):
    orig = adapter([pad(0., 0., drill=2., pad_type="np_thru_hole", local_clearance=local)])
    orig.config.rules = SimpleNamespace(board_min={"min_hole_clearance": minimum})
    a = KrtClearanceAdapter(orig.pcb, orig.config)
    for offset in (-.00001, .00001):
        y = 1.1 + limit + offset
        assert hole_decision(a, (-2, y), (2, y)) == (offset > 0)


@pytest.mark.parametrize("case", ["lost", "supported", "pad", "existing", "other_layer", "zone"])
def test_overlap_tip(case):
    tip = Segment(0., 1., 0., 3., .2, "F.Cu", 1)
    original = Segment(0., 0., 0., 3., .32, "F.Cu", 1)
    replacement = Segment(.425, 0., .425, 3., .32, "F.Cu", 1)
    pcb = SimpleNamespace(segments=[tip, replacement], vias=[], pads_by_net={}, zones=[])
    if case == "supported":
        replacement.start_x = replacement.end_x = .1
    if case == "pad":
        pcb.pads_by_net[1] = [pad(0, 1, 1), pad(0, 3, 1)]
    if case == "existing":
        original.start_x = original.end_x = 1.
    if case == "other_layer":
        original.layer = "B.Cu"
    if case == "zone":
        pcb.zones.append(SimpleNamespace(net_id=1))
    delta = GlossChanges([dict(old=original), dict(new=replacement)])
    assert lost_support(pcb, delta) == (1 if case == "lost" else None)
