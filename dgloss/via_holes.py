"""Présélection cuivre-perçage. KRT décide des paires et des couches."""
from collections import Counter
from types import SimpleNamespace
import numpy as np

from .krt_api import hole_rule_grade, FP_EPS_MM, _seg_capsule_axis_dist, check_via_segment_overlap


def track_rule_limit(config):
    rules = getattr(getattr(config, 'rules', None), 'rules', ()) or ()
    return max((r.constraints.get('clearance', {}).get('min') or 0.
                for r in rules), default=0.)


def track_pair_clear(config, via, seg):
    rules = config.rules
    c = rules.resolve('clearance', rules.track_item(seg), rules.via_item(via), seg.layer)
    if not c.min_rule or not c.kicad_min:
        return True
    # Une règle de sévérité réduite ou non résolue reste au DRC natif.
    if any(r.name == c.min_rule and r.severity in ('warning', 'ignore')
           for r in rules.rules):
        return True
    return not check_via_segment_overlap(via, seg, c.kicad_min, 0.)[0]


def floor_for(config):
    rules = getattr(config, 'rules', None)
    return (getattr(rules, 'board_min', None) or {}).get('min_hole_clearance') or 0.


def grade(pcb, config):
    rules = getattr(config, 'rules', None)
    return hole_rule_grade(pcb, rules if hasattr(rules, 'rules') else None,
                           pcb.board_info.copper_layers, config.clearance, 0.,
                           board_min=floor_for(config))


def differences(before, after):
    """Comparer aussi l'emplacement et le déficit. Une disparition ne compense rien."""
    def key(row):
        return tuple(sorted(row.items()))
    left = Counter(map(key, before))
    for row in after:
        k = key(row)
        if left[k]:
            left[k] -= 1
        else:
            yield row


def segment_clear(adapter, seg, effective):
    floor = adapter.via_hole_floor
    rule = adapter.track_via_limit
    if max(floor, rule) <= effective or not adapter.pcb.vias:
        return True
    board = adapter.pcb
    cached = getattr(adapter, '_via_drills', None)
    if cached is None or cached[0] is not board.vias:
        vias = [v for v in board.vias if v.drill > 0]
        cached = adapter._via_drills = (board.vias, vias, np.asarray([
            (v.x, v.y, v.drill / 2, (v.size-v.drill)/2, v.net_id)
            for v in vias]).reshape((-1, 5)).T, {})
    _, vias, (x, y, radius, ring, net), eligibility = cached
    # This term of the original mask is independent of the candidate's
    # position. If all annuli cover the drill floor, there is no such pair.
    if rule <= effective:
        if effective not in eligibility:
            eligibility[effective] = bool((ring + effective < floor).any())
        if not eligibility[effective]:
            return True
    ax, ay, bx, by = seg.start_x, seg.start_y, seg.end_x, seg.end_y
    reach = radius + floor + seg.width / 2
    if rule > effective:
        reach = np.maximum(reach, radius + ring + rule + seg.width/2)
    near = ((net != seg.net_id) & ((ring + effective < floor) | (rule > effective)) &
            (x >= min(ax, bx)-reach) & (x <= max(ax, bx)+reach) &
            (y >= min(ay, by)-reach) & (y <= max(ay, by)+reach))
    if not near.any():
        return True
    dx, dy = x[near], y[near]
    suspect = np.flatnonzero(near)[_seg_capsule_axis_dist(
        ax, ay, bx, by, dx, dy, dx, dy) < reach[near] - FP_EPS_MM]
    if not len(suspect):
        return True
    if rule > effective and any(not track_pair_clear(adapter.config, vias[i], seg)
                                for i in suspect):
        return False
    if floor <= effective:
        return True
    # Une règle locale peut diminuer ou annuler le minimum global.
    view = SimpleNamespace(nets=board.nets, segments=[seg], footprints={},
                           vias=[vias[i] for i in suspect], board_info=board.board_info)
    rules = getattr(adapter.config, 'rules', None)
    rows, unread = hole_rule_grade(view, rules if hasattr(rules, 'rules') else None,
                                  board.board_info.copper_layers, adapter.clearance, 0.,
                                  board_min=floor, area_board=board)
    return bool(unread) or not any(r['type'] == 'track-hole' and 'rule' not in r
                                   for r in rows)


def moved_clear(adapter, via, old):
    """Inclure les deux sens via/pad et via/via sans attribuer un défaut voisin."""
    floor = adapter.via_hole_floor
    if adapter.track_via_limit and any(
            seg.net_id != via.net_id and not getattr(seg, "graphic", False)
            and not track_pair_clear(adapter.config, via, seg)
            for seg in adapter.pcb.segments):
        return False
    if floor <= 0 or via is old:
        return True
    board = adapter.pcb
    view = SimpleNamespace(nets=board.nets, segments=board.segments,
                           vias=[v for v in board.vias if v is not old] + [via],
                           footprints={n: SimpleNamespace(pads=pads)
                                       for n, pads in board.pads_by_net.items()},
                           board_info=board.board_info)
    rules = getattr(adapter.config, 'rules', None)
    rows, unread = hole_rule_grade(view, rules if hasattr(rules, 'rules') else None,
                                  board.board_info.copper_layers, adapter.clearance, 0.,
                                  board_min=floor, area_board=board._source)
    xy = via.x, via.y
    return bool(unread) or not any('rule' not in r and
        ((r['hole_kind'] == 'via' and r['hole_loc'] == xy) or r.get('via_loc') == xy)
        for r in rows)
