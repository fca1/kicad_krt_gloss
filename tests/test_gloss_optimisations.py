"""Contrats de performance sur cuivre réel KRT et comparaison des branches."""
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
import random

import pytest

from dgloss import step_slider
from dgloss.context import build_gloss_context
from dgloss.krt_api import DesignRules, Segment, Via, parse_dru
from dgloss.krt_clearance import KrtClearanceAdapter
from dgloss.packing import select
from dgloss.via_holes import differences
from tests.test_progressive_via import example
from tests.test_spatial_clearance_filters import pad, rectangle
from tests.test_step_slider import board, propose
from tools.gloss_quality import compare_routes, simplify


def test_clearance_distincte_du_percage_et_du_cuivre():
    data, cfg = example()
    data.vias = [Via(4., 4., .4, .3, ['F.Cu','B.Cu'], 2)]
    cfg.rules = DesignRules(board_min={'min_hole_clearance': .2})
    adapter = KrtClearanceAdapter(data, cfg)

    def clears(y, net=1):
        return adapter.segment_clears(Segment(3., y, 5., y, .2, 'F.Cu', net))
    assert not clears(4.41)
    assert clears(4.45)
    assert clears(4.41, 2)


def test_regle_resolue_pour_la_paire_et_non_pour_la_carte():
    data, cfg = example()
    data.vias = [Via(4., 4., .4, .3, ['F.Cu','B.Cu'], 2)]
    rules, _ = parse_dru("""(version 1)
      (rule "pistes et vias" (constraint clearance (min 0.2mm))
        (condition "A.isPlated() && B.Type == 'track'"))""")
    cfg.rules = DesignRules(rules=rules, copper_layers=['F.Cu','B.Cu'])
    adapter = KrtClearanceAdapter(data, cfg)
    assert not adapter.segment_clears(Segment(3., 4.45, 5., 4.45, .2, 'F.Cu', 1))
    assert adapter.segment_clears(Segment(3., 4.5, 5., 4.5, .2, 'F.Cu', 1))
    assert adapter.segment_clears(Segment(3., 5.35, 5., 5.35, .2, 'F.Cu', 2))


def test_differentiel_percage_conserve_multiplicite_et_position():
    a = dict(hole_loc=(1.,2.), seg_loc=(0.,0.,1.,0.), overlap_mm=.01)
    b = dict(a, overlap_mm=.02)
    c = dict(a, hole_loc=(1.,3.))
    assert list(differences([a], [a, a, b, c])) == [a,b,c]


@pytest.mark.parametrize('clear', [True, False])
def test_cache_exact_position_et_balayage(monkeypatch, clear):
    data, cfg = example()
    a = KrtClearanceAdapter(data, cfg)
    old = data.vias[0]
    moved = replace(old, x=4.)
    calls = Counter()

    def check(name):
        def answer(*args):
            calls[name] += 1
            return clear
        return answer
    monkeypatch.setattr(a, '_sweep_subset', check('motion'))
    monkeypatch.setattr(a, '_position_subset', check('body'))
    with a.stable_copper():
        for _ in range(2):
            assert a.via_clears(replace(moved), old) == clear
            assert a.via_sweep_clears(old, replace(moved)) == clear
        assert calls == dict(motion=1, body=1)
        a.via_clears(replace(moved, drill=.19), old)
        a.via_clears(moved, None)
    a.via_clears(moved, old)
    a.via_sweep_clears(old, moved)
    assert calls == dict(motion=2, body=4)


def test_calcul_spatial_equivalent_au_calcul_integral():
    data, cfg = example()
    rng = random.Random(331)
    data.pads_by_net[2] = [
        pad(2., 2., rect_rotation=43., size_y=1.5, size_x=.7, local_clearance=.65),
        pad(3., 1., drill=.45, drill_x=.8, drill_y=.45),
        pad(18., 18., polygons=[rectangle(1., 3.)])]
    data.vias.append(Via(4., 2., .45, .32, ['F.Cu', 'B.Cu'], 1))
    a = KrtClearanceAdapter(data, cfg)
    old = data.vias[0]
    for _ in range(80):
        new = replace(old, x=rng.uniform(-1,6), y=rng.uniform(-1,6))
        assert a.via_clears(new, old) == a._via_clears_exact(new, old)
        assert a.via_sweep_clears(old, new) == a._via_sweep_clears_exact(old, new)


def test_cache_g4_revoque_par_obstacle_retire():
    data, cfg = example()
    cache = build_gloss_context(data, cfg).search_cache
    token = lambda: cache.token("G3.4", 1, data.vias + data.segments, ())
    cache.remember_failure(token()[0], data.vias + data.segments)
    cache.changed([Segment(100, 100, 100, 110, .2, "F.Cu", 2)])
    assert token()[1]
    cache.changed([Segment(3, 5, 3, 10, .2, "F.Cu", 2)])
    assert not token()[1]


def test_delai_conserve_une_solution_deja_validee(monkeypatch):
    families = step_slider._families
    expired = False

    def twice(points, deadline):
        nonlocal expired
        family = next(f for f in families(points, None)
                      if len(step_slider._slide(points, *f)) == 2)
        yield family
        expired = True
        yield family
    monkeypatch.setattr(step_slider, "_families", twice)
    monkeypatch.setattr(step_slider, "perf_counter", lambda: 2 if expired else 0)
    assert len(propose(*board(), deadline=1)[1]) == 1
    assert expired


def test_petit_decroche_redresse_et_nouvelle_piste_assez_longue():
    old, new = propose(*board(((2,4),(5,4),(5.024,4.024),(10,4.024),(10.024,4),(14,4))))
    assert len(old) == 5 and len(new) == 1
    assert new[0].start_y == new[0].end_y == 4


@pytest.mark.parametrize('turns,entries', [(1,0),(0,1)])
def test_gain_visible_avant_un_nanometre(turns, entries):
    def edit(gain, bends, pads):
        return SimpleNamespace(gain=gain, turns=bends, improved_entries=pads,
                               resources=lambda:['same'])
    opts = [edit(.100001,0,0),edit(.100000,turns,entries)]
    assert select(opts, set(), float('inf'), Counter()) == [1]


def test_comparaison_par_ancrages_sans_confondre_les_subdivisions():
    a = simplify([(0,0),(500000,0),(1000000,0)])
    b = ((0,0),(100000,0),(120000,20000),(800000,20000),(820000,0),(1000000,0))
    k = ("N","F.Cu",a[0],a[-1])
    before = (dict(branches=1), {k:[b]})
    after = (dict(branches=1), {k:[a]})
    delta = compare_routes(before, after)["changes"]
    assert delta['straight_added'] == 1 and delta['bends_removed'] == 4
    assert delta['micro_removed'] == 2
    assert not compare_routes((dict(branches=2), {k:[b,b]}), after)["details"]


def test_raccord_retour_a_135_degres_avec_un_bras_conserve():
    from dgloss.algorithm import _shortest_path
    a, q, b, c = (22.,14.1425), (22.3566,14.1425), (22.5,13.9991), (22.5,14.55)

    def seg(u, v):
        return Segment(*u, *v, .2, "F.Cu", 1)
    edges = {0: [(1, [seg(a,q), seg(q,b)], True, .56, 1)],
             1: [(2, [seg(c,b)], False, .55, None)]}
    assert not _shortest_path(edges, [a,b,c], set())
    edges[0].append((2, [seg(a,c)], True, 1.2, 2))
    assert _shortest_path(edges, [a,b,c], set())[0][1][4] == 2


def test_deux_pastilles_de_meme_numero_restent_distinctes(monkeypatch):
    from pathlib import Path
    from dgloss import smd_metrics
    pcb, _ = board()
    first, second = pcb.pads_by_net[1]
    second.component_ref = first.component_ref
    first.size_y = second.size_y = .8
    monkeypatch.setattr(smd_metrics, "parse_kicad_pcb", lambda *a, **k: pcb)
    entries = smd_metrics.measure(Path(__file__))[1]
    assert len(entries) == 2
    assert all("A.1 F.Cu N1" in k for k in entries)
