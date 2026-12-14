"""Synthetic fixtures only. The manual benchmark is an independent oracle."""
from types import SimpleNamespace
import pytest
from kicad_krt_gloss.runtime import configure_krt_runtime
configure_krt_runtime()
from dgloss.branches import elementary_branch_segment_ids
from dgloss.physical import contacts
from dgloss.krt_api import Segment, Via


def board(segs, vias):
    return SimpleNamespace(segments=segs,vias=vias,pads_by_net={},board_info=SimpleNamespace(copper_layers=['F.Cu','B.Cu']))


def test_offset_requires_actual_unique_via_and_both_layers():
    a=Segment(0,0,1.9,0,.15,'B.Cu',1)
    b=Segment(2,0,3,1,.15,'F.Cu',1)
    v=Via(2,0,.6,.3,['F.Cu','B.Cu'],1)
    pcb=board([a,b],[v])
    for seed in (a,b):
        assert elementary_branch_segment_ids(pcb,[seed])==({id(a),id(b)},1)
    pcb.vias=[]
    assert elementary_branch_segment_ids(pcb,[a])==({id(a)},1)
    pcb.vias=[v]
    pcb.segments.append(Segment(1,-1,3,1,.15,'B.Cu',1))
    assert elementary_branch_segment_ids(pcb,[a])==({id(a)},1)


def test_coincident_geometry_is_not_silently_deleted():
    a=Segment(0,0,1,1,.15,'F.Cu',1)
    b=Segment(1,1,0,0,.15,'F.Cu',1)
    pc=board([a,b],[])
    assert contacts(pc,1,pc.segments,[]).duplicates=={id(a),id(b)}
    assert len(pc.segments)==2
