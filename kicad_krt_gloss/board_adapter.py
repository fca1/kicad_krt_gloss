"""Thin pcbnew boundary around KRT data and dgloss structured changes."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from contextvars import ContextVar


POSITION_DECIMALS = 6
_new_ids = ContextVar("gloss_new_ids", default=None)


@contextmanager
def copper_identities():
    """Keep KiCad-generated IDs across previews and apply for this click only."""
    token = _new_ids.set({})
    try:
        yield
    finally:
        _new_ids.reset(token)


def _reuse_identity(track, pcbnew, occurrences):
    # KiCad orders items by UUID on save. Recreating IDs after DRC can change
    # which item witnesses a mask conflict. Net codes can change on reload.
    cache = _new_ids.get()
    if cache is None:
        return
    points = [track.GetStart(), track.GetEnd()]
    if track.GetClass() == "PCB_ARC":
        points.insert(1, track.GetMid())
    key = (track.GetNetname(), track.GetLayer(), track.GetWidth(),
           tuple((p.x, p.y) for p in points))
    occurrences[key] += 1
    slot = (key, occurrences[key])
    if slot in cache:
        track.SetUuidDirect(pcbnew.KIID(cache[slot]))
    else:
        cache[slot] = track.m_Uuid.AsString()


def _mm(pcbnew, value):
    return float(pcbnew.ToMM(value))


def _refill_and_rebuild(board, pcbnew):
    """Follow KRT's refill-before-connectivity order, without its error fallback."""
    board.SetModified()
    try:
        zones = list(board.Zones())
        for zone in zones:
            zone.SetNeedRefill(True)
        if zones:
            # KRT gui_utils.refill_all_zones uses this same native sequence.
            # Do not reuse its best-effort fallback: stale fills are unsafe.
            if pcbnew.ZONE_FILLER(board).Fill(zones) is False:
                raise RuntimeError("KiCad zone filler reported failure")
        board.BuildConnectivity()
    except Exception as exc:
        raise RuntimeError(
            "Track Gloss copper has already been applied, but zone refill "
            "or connectivity rebuild failed. The result is not validated; "
            "refill zones and run KiCad DRC, or undo the changes. "
            f"Details: {exc}") from exc


def build_krt_config(board, pcb_data, grid_step, net_ids=None):
    """Build GridRouteConfig from live native rules plus the standalone grid."""
    import pcbnew
    from dgloss.krt_api import GridRouteConfig
    from dgloss.krt_api import DesignRules

    settings = board.GetDesignSettings()
    net_settings = getattr(settings, "m_NetSettings", None)
    rules = DesignRules.from_pcbnew(board, pcb_data)
    config = GridRouteConfig(
        track_width=rules.class_value(0, "track_width") or 0.1,
        clearance=rules.class_value(0, "clearance") or 0.1,
        via_size=rules.class_value(0, "via_diameter") or 0.3,
        via_drill=rules.class_value(0, "via_drill") or 0.2,
        grid_step=float(grid_step),
        layers=list(pcb_data.board_info.copper_layers),
        board_edge_clearance=rules.board_min.get("min_copper_edge_clearance", 0.0),
        hole_to_hole_clearance=rules.board_min.get("min_hole_to_hole"),
    )

    clearances = {}
    for net_id, net in pcb_data.nets.items():
        if not net_id:
            continue
        value = rules.class_value(net_id, "clearance") or config.clearance
        # KRT currently reads membership assignments from disk. Preserve live
        # effective assignments too, including edits not yet saved by KiCad.
        try:
            net_class = net_settings.GetEffectiveNetClass(net.name)
            resolved = _mm(pcbnew, net_class.GetClearance())
            if resolved > 0:
                value = resolved
        except Exception:
            pass
        clearances[net_id] = value
    routed_net_ids = sorted(set(net_ids or clearances))
    config.set_net_clearances(clearances, routed_net_ids)
    # Reuse KRT's rule-file resolvers.  PCBData.source_path points at the live
    # board's project, which remains the authority for .kicad_dru rules.
    from dgloss.rules import install_gloss_rules
    source_path = getattr(pcb_data, "source_path", "") or \
        (board.GetFileName() or "")
    install_gloss_rules(config, pcb_data, routed_net_ids,
                        source_path=source_path, rules=rules)
    return config


def _segment_key(segment):
    a = (round(segment.start_x, POSITION_DECIMALS),
         round(segment.start_y, POSITION_DECIMALS))
    b = (round(segment.end_x, POSITION_DECIMALS),
         round(segment.end_y, POSITION_DECIMALS))
    return (frozenset((a, b)), segment.layer, int(segment.net_id),
            round(float(segment.width), POSITION_DECIMALS))


def _native_segment_key(board, pcbnew, track):
    a = (round(_mm(pcbnew, track.GetStart().x), POSITION_DECIMALS),
         round(_mm(pcbnew, track.GetStart().y), POSITION_DECIMALS))
    b = (round(_mm(pcbnew, track.GetEnd().x), POSITION_DECIMALS),
         round(_mm(pcbnew, track.GetEnd().y), POSITION_DECIMALS))
    return (frozenset((a, b)), pcbnew.LayerName(track.GetLayer()),
            int(track.GetNetCode()),
            round(_mm(pcbnew, track.GetWidth()), POSITION_DECIMALS))


def _native_arc_key(pcbnew, item):
    def point(p):
        return int(p.x), int(p.y)
    return ("arc", point(item.GetStart()), point(item.GetMid()), point(item.GetEnd()),
            int(item.GetWidth()), pcbnew.LayerName(item.GetLayer()), int(item.GetNetCode()))


def _layer_map(pcbnew):
    result = {"F.Cu": pcbnew.F_Cu, "B.Cu": pcbnew.B_Cu}
    for index in range(1, 31):
        value = getattr(pcbnew, f"In{index}_Cu", None)
        if value is not None:
            result[f"In{index}.Cu"] = value
    return result


def _native_via_key(board, pcbnew, via):
    # Match KRT's native importer: padstack-aware KiCad 9/10 vias require
    # GetFrontWidth first. A layerless GetWidth can trigger a native assertion.
    try:
        diameter = via.GetFrontWidth()
    except Exception:
        diameter = via.GetWidth()  # Compatibility with older native bindings.
    layers = tuple(sorted((pcbnew.LayerName(via.TopLayer()),
                           pcbnew.LayerName(via.BottomLayer()))))
    return (round(_mm(pcbnew, via.GetPosition().x), POSITION_DECIMALS),
            round(_mm(pcbnew, via.GetPosition().y), POSITION_DECIMALS),
            int(via.GetNetCode()),
            round(_mm(pcbnew, diameter), POSITION_DECIMALS),
            round(_mm(pcbnew, via.GetDrillValue()), POSITION_DECIMALS),
            layers)


def _krt_via_key(via):
    return (round(via.x, POSITION_DECIMALS),
            round(via.y, POSITION_DECIMALS), int(via.net_id),
            round(float(via.size), POSITION_DECIMALS),
            round(float(via.drill), POSITION_DECIMALS),
            tuple(sorted(via.layers)))


def _copper_delta(results, outcome):
    """Signed multiset of changes at the precision actually written by KiCad."""
    from dgloss.krt_api import mm_to_iu

    def mm(value):
        return mm_to_iu(value) / 1e6

    delta = Counter()
    for segment in {id(s): s for s in outcome.input_strip_segments}.values():
        delta[_segment_key(segment)] -= 1
    for result in results:
        for arc in result.get("new_arcs", ()):
            points = tuple(tuple(mm_to_iu(x) for x in p) for p in (arc.start, arc.mid, arc.end))
            delta[("arc", *points, mm_to_iu(arc.width), arc.layer, int(arc.net_id))] += 1
        for s in result.get("new_segments") or ():
            ends = frozenset(((mm(s.start_x), mm(s.start_y)), (mm(s.end_x), mm(s.end_y))))
            delta[ends, s.layer, int(s.net_id), mm(s.width)] += 1
    for move in outcome.changes.get("vias", ()):
        old, new = move["old"], move.get("new")
        key = _krt_via_key(old)
        delta[(mm(old.x), mm(old.y)) + key[2:]] -= 1
        if new is not None:
            delta[(mm(new.x), mm(new.y)) + key[2:]] += 1
    return {key: count for key, count in delta.items() if count}


def _verify_copper(board, pcbnew, expected):
    for item in board.GetTracks():
        if item.Type() == pcbnew.PCB_TRACE_T:
            expected[_native_segment_key(board, pcbnew, item)] -= 1
        elif item.Type() == pcbnew.PCB_VIA_T:
            expected[_native_via_key(board, pcbnew, item)] -= 1
        elif item.GetClass() == "PCB_ARC":
            expected[_native_arc_key(pcbnew, item)] -= 1
    if any(expected.values()):
        raise RuntimeError("Le cuivre relu dans KiCad diffère du résultat validé. "
                           "Vérifier la carte avant de continuer.")


def apply_gloss(board, results, outcome, *, preview=False):
    """Apply prevalidated KRT objects to the live board and render overlays."""
    import pcbnew
    from dgloss.krt_api import mm_to_iu
    from .debug_overlay import LAYER_NAME, USER_LAYER_NAMES
    from .gloss_visualization import (add_changes_to_board,
                                      disable_intermediate_layers)

    tracks = defaultdict(list)
    vias = {}
    expected = Counter()
    for item in board.GetTracks():
        if item.Type() == pcbnew.PCB_TRACE_T:
            key = _native_segment_key(board, pcbnew, item)
            tracks[key].append(item)
        elif item.Type() == pcbnew.PCB_VIA_T:
            key = _native_via_key(board, pcbnew, item)
            vias[key] = item
        elif item.GetClass() == "PCB_ARC":
            key = _native_arc_key(pcbnew, item)
        else:
            continue
        expected[key] += 1
    expected.update(_copper_delta(results, outcome))

    remove = []
    seen_segments = set()
    for segment in outcome.input_strip_segments:
        if getattr(segment, "gloss_arc_fixed", False):
            raise RuntimeError("Attempted to replace a protected arc or tangent")
        if id(segment) in seen_segments:
            continue
        seen_segments.add(id(segment))
        bucket = tracks.get(_segment_key(segment), [])
        if not bucket:
            raise RuntimeError("Copper changed before Track Gloss apply")
        remove.append(bucket.pop())

    resolved_moves = {}
    via_state = dict(vias)
    for change in outcome.changes.get("vias", []):
        old, new = change.get("old"), change.get("new")
        if old is None:
            continue
        key = _krt_via_key(old)
        native = via_state.get(key)
        if native is None:
            raise RuntimeError("Via changed before Track Gloss apply")
        if new is None:
            if (change.get("stage") != "3B" or expected[key] != 0
                    or native.IsLocked() or id(native) in resolved_moves):
                raise RuntimeError("Ambiguous or protected via removal")
            remove.append(via_state.pop(key))
            continue
        identity = id(native)
        if identity not in resolved_moves:
            resolved_moves[identity] = [native, native.GetPosition(), new]
        else:
            resolved_moves[identity][2] = new
        via_state.pop(key, None)
        via_state[_krt_via_key(new)] = native
    via_moves = list(resolved_moves.values())

    layers = _layer_map(pcbnew)
    additions = [segment for result in results
                 for segment in (result.get("new_segments") or [])]
    created = []
    occurrences = Counter()
    moved = []
    removed = []
    try:
        for arc in (a for result in results for a in result.get("new_arcs", ())):
            track = pcbnew.PCB_ARC(board)
            for setter, point in ((track.SetStart, arc.start), (track.SetMid, arc.mid),
                                  (track.SetEnd, arc.end)):
                setter(pcbnew.VECTOR2I(*(mm_to_iu(x) for x in point)))
            track.SetWidth(mm_to_iu(arc.width))
            track.SetLayer(layers[arc.layer])
            track.SetNetCode(arc.net_id)
            _reuse_identity(track, pcbnew, occurrences)
            board.Add(track)
            created.append(track)
        for segment in additions:
            track = pcbnew.PCB_TRACK(board)
            track.SetStart(pcbnew.VECTOR2I(
                mm_to_iu(segment.start_x), mm_to_iu(segment.start_y)))
            track.SetEnd(pcbnew.VECTOR2I(
                mm_to_iu(segment.end_x), mm_to_iu(segment.end_y)))
            track.SetWidth(mm_to_iu(segment.width))
            track.SetLayer(layers[segment.layer])
            track.SetNetCode(segment.net_id)
            _reuse_identity(track, pcbnew, occurrences)
            board.Add(track)
            created.append(track)
        for native, before, new in via_moves:
            moved.append((native, before))
            position = pcbnew.VECTOR2I(mm_to_iu(new.x), mm_to_iu(new.y))
            native.SetStart(position)
            native.SetEnd(position)
        for track in remove:
            board.RemoveNative(track)
            removed.append(track)
    except Exception:
        for native, before in moved:
            native.SetStart(before)
            native.SetEnd(before)
        for track in created:
            try:
                board.RemoveNative(track)
            except Exception:
                pass
        # Removal is deliberately last; failures before it leave input intact.
        if removed:
            raise RuntimeError("Partial native removal; use KiCad Undo")
        raise

    if preview:
        _verify_copper(board, pcbnew, expected)
        return len(remove), len(created), len(via_moves), None

    # Visualisation is optional and must never affect the validated copper.
    debug_layer = None
    try:
        disable_intermediate_layers(board, pcbnew)
        overlay_count = add_changes_to_board(
            board, outcome.visual_changes, stage="G4")
        if overlay_count:
            for name in USER_LAYER_NAMES:
                layer_id = getattr(pcbnew, f"User_{name.split('.')[1]}", None)
                if (layer_id is not None and
                        board.GetLayerName(layer_id) == LAYER_NAME):
                    debug_layer = name
                    break
    except Exception as exc:
        print(f"Track Gloss: debug overlay skipped: {exc}")
    _refill_and_rebuild(board, pcbnew)
    _verify_copper(board, pcbnew, expected)
    return len(remove), len(created), len(via_moves), debug_layer


def render_native_outcome(source, target, names, results, outcome):
    import pcbnew
    from copy import copy
    io = pcbnew.PCB_IO_KICAD_SEXPR()
    detached = pcbnew.LoadBoard(str(source))
    nets = detached.GetNetsByName()
    name_map = {
        net: nets[name].GetNetCode() for net, name in names.items() if name in nets
    }

    def translate(obj):
        mapped = copy(obj)
        mapped.net_id = name_map[obj.net_id]
        return mapped

    staged = copy(outcome)
    staged.input_strip_segments = [
        translate(s) for s in outcome.input_strip_segments
    ]
    staged.changes = {
        "segments": [],
        "vias": [
            dict(r, old=translate(r["old"]), new=translate(r["new"]))
            if "new" in r else dict(r, old=translate(r["old"]))
            for r in outcome.changes["vias"]
        ],
    }
    staged.visual_changes = {"segments": [], "vias": []}
    stages = [
        {"new_segments": [translate(s) for s in r["new_segments"]],
         "new_arcs": [translate(a) for a in r.get("new_arcs", ())]} for r in results
    ]
    apply_gloss(detached, stages, staged, preview=True)
    io.SaveBoard(str(target), detached)


def rule_snapshot(pcb_data):
    """Snapshot the native provider only for a single detached Gloss run."""
    from copy import copy
    live = getattr(pcb_data, "live_rules_provider", None)
    if not callable(live):
        return pcb_data, lambda: None
    original = live()
    if not isinstance(original, dict) or not original:
        return pcb_data, lambda: None
    rules = original.copy()
    view = copy(pcb_data)
    view.live_rules_provider = rules.copy

    def verify():
        if rules != live():
            raise ValueError("KiCad design rules changed during Gloss")

    return view, verify


def check_board(board, pcb_data, config, results, outcome):
    import pcbnew
    from .final_drc import certify
    from dgloss.finish_subset import NativeTrials

    path = board.GetFileName()
    if not path:
        raise ValueError("Save the board once so KiCad can resolve its project rules")
    io = pcbnew.PCB_IO_KICAD_SEXPR()

    def before(path):
        io.SaveBoard(str(path), board)

    def after(source, target):
        render_native_outcome(source, target, names, results, outcome)

    names = {net: obj.name for net, obj in pcb_data.nets.items()}
    if _new_ids.get() is not None:
        from .retry_render import NativeRetries
        after = NativeRetries(names, results, outcome, after)
    prior = vars(outcome).pop("_before_transfers", None)
    stats = dict(outcome.stats) if prior else None
    outcome.stats["native_drc_ms"] = certify(
        path,
        before,
        after,
        names=names,
        trials=NativeTrials(pcb_data, config, results, outcome), parallel_pads=True,
    )
    if getattr(outcome, "_drc_board", None):
        outcome._drc_delta = _copper_delta(results, outcome)
    if prior and not outcome.stats.get("vias_removed") and outcome.stats.get("native_drc_rejected_nets"):
        _retry_before_transfers(board, pcb_data, config, results, outcome, prior, stats)


def _retry_before_transfers(board, pcb, config, results, outcome, prior, stats):
    """If every deletion was withdrawn, regrade the independent original route."""
    from dgloss.finish_subset import retain_certified_nets
    from dgloss.transaction import GlossOutcome

    alt = GlossOutcome(changes=prior, visual_changes=prior, stats=stats)
    stages = []
    if not retain_certified_nets(pcb, config, stages, alt, set(), exact=True, recheck=True):
        return
    # Fresh outcome carries neither a previous certificate nor another retry.
    try:
        check_board(board, pcb, config, stages, alt)
    except ValueError:
        # Keep the already certified result on a rejected alternative.
        return
    total = outcome.stats["native_drc_ms"] + alt.stats["native_drc_ms"]
    def score(row):
        return (round(row.stats["saved_mm"], 6),
                row.stats["segments_removed"] - row.stats["segments_added"])
    if score(alt) > score(outcome):
        results[:] = stages
        vars(outcome).clear()
        vars(outcome).update(vars(alt))
        outcome.stats["restored_before_transfers"] = True
    outcome.stats["native_drc_ms"] = total
