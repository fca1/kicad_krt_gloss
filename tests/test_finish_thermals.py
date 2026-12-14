from types import SimpleNamespace

import gloss
from dgloss.finish_thermals import ThermalContacts
from dgloss.krt_api import Pad, Segment, Via


def domain(mode="thermal", holes=()):
    pad = Pad("C1", "2", 0, 0, 0, 0, 1, 1, "rect", ["F.Cu"], 1, "GND")
    zone = SimpleNamespace(uuid="z", layer="F.Cu", net_id=1, pad_connection=mode,
                           teardrop=False, thermal_gap=.5, min_thickness=.25, clearance=.2)
    fills = [("z", "F.Cu", [(0, -.2), (3, -.2), (3, .2), (0, .2)], holes)]
    pcb = SimpleNamespace(zones=[zone], pads_by_net={1: [pad]}, gloss_live_fills=fills)
    return ThermalContacts(pcb, SimpleNamespace(_effective_clearance=lambda n, l: .1))


def line(x, layer="F.Cu", net=2):
    return Segment(x, -.5, x, .5, .2, layer, net)


def test_protects_local_zone_contact_not_whole_island():
    contacts = domain()
    assert not contacts.allows([line(.95)])
    assert contacts.allows([line(2)])
    assert contacts.allows([line(.95, "B.Cu")])
    assert contacts.allows([line(.95, net=1)])
    assert domain("solid").allows([line(.95)])


def test_clearance_boundary_and_via_layer_span():
    contacts = domain()
    assert contacts.allows([line(1.55)])
    assert not contacts.allows([line(1.549)])
    via = Via(.9, 0, .3, .15, ["F.Cu", "B.Cu"], 2)
    assert not contacts.allows([], via)
    via.via_type, via.layers = "buried", ["In1.Cu", "In2.Cu"]
    assert contacts.allows([], via)

def test_cutout_in_the_reference_fill_keeps_its_interior_free():
    pad = Pad("C", "1", 0, 0, 0, 0, 2, 2, "rect", ["F.Cu"], 1, "GND")
    zone = SimpleNamespace(uuid="z", layer="F.Cu", net_id=1, pad_connection="thermal",
                           teardrop=False, thermal_gap=.5, min_thickness=.25, clearance=.2)
    outer = [(-3, -3), (3, -3), (3, 3), (-3, 3)]
    hole = [(-.8, -.8), (-.8, .8), (.8, .8), (.8, -.8)]
    # The file stores the two rings joined by a zero-width bridge. The
    # native API can supply the outline and its hole separately.
    fractured = [outer[0], *hole, hole[0], *outer]
    for shell, holes in ((outer, [hole]), (fractured, [])):
        pcb = SimpleNamespace(zones=[zone], pads_by_net={1: [pad]},
                              gloss_live_fills=[("z", "F.Cu", shell, holes)])
        contacts = ThermalContacts(pcb, SimpleNamespace(_effective_clearance=lambda n, l: .1))
        assert contacts.allows([line(0)])
        assert not contacts.allows([line(.7)])
