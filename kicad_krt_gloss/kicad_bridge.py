"""Thin KRG boundary for all native KiCad board operations.

KRT remains the source of truth for board import, rules and validation.  This
module only keeps the plugin's use of KiCad's in-process ``pcbnew`` bindings in
one place, so the orchestration can be tested without a live editor.
"""


from contextlib import contextmanager
import json
import shutil
import tempfile
from pathlib import Path
import subprocess
import sys


class KiCadBoardBridge:
    """Adapt native board access without duplicating KRT's responsibilities."""

    def __init__(self, pcbnew_module=None):
        self._pcbnew_module = pcbnew_module

    def _pcbnew(self):
        if self._pcbnew_module is None:
            import pcbnew
            return pcbnew
        return self._pcbnew_module

    def profile_path(self):
        return self._pcbnew().SETTINGS_MANAGER.GetUserSettingsPath()

    @staticmethod
    def changed_nets(results, outcome):
        from .board_adapter import _copper_delta
        return {key[-1] if key[0] == "arc" else key[2]
                for key in _copper_delta(results, outcome)}

    def active_board(self):
        """Return the board currently owned by KiCad, if any."""
        return self._pcbnew().GetBoard()

    def refresh(self):
        """Ask KiCad to redraw after a successful native board update."""
        self._pcbnew().Refresh()

    @staticmethod
    def build_pcb_data(board):
        """Delegate native-board import to KRT through the dgloss façade."""
        from dgloss.krt_api import build_pcb_data_from_board
        from .debug_overlay import LAYER_NAME
        # The previous comparison can contain thousands of disconnected
        # dashes. These are not routing guides. Keep every other layer intact.
        user_layer = board.GetLayerID("User.1")
        owned = user_layer >= 0 and board.GetLayerName(user_layer) == LAYER_NAME
        data = (build_pcb_data_from_board(board, guide_layer="")
                if owned else build_pcb_data_from_board(board))
        data.gloss_live_fills = list(_live_fill_rings(board))
        if getattr(data, "segments", None):
            from .selection import protect_native_arcs
            protect_native_arcs(board, data)
        return data

    @staticmethod
    def selected_net_ids(board):
        from .selection import selected_net_ids
        return selected_net_ids(board)

    def selected_net_names(self, board):
        """Translate KiCad's current selected tracks into stable net names."""
        selected = set(self.selected_net_ids(board))
        return {net.GetNetname()
                for code, net in board.GetNetsByNetcode().items()
                if code in selected}


    @staticmethod
    def selected_seed_segments(board, pcb_data):
        from .selection import selected_seed_segments
        return selected_seed_segments(board, pcb_data)

    @staticmethod
    def native_arc_net_ids(board):
        from .selection import native_arc_net_ids
        return native_arc_net_ids(board)

    def net_highlighter(self, board):
        """Create a display-only highlighter owned by one settings dialog."""
        from .selection import NetHighlighter
        return NetHighlighter(board, self.refresh)

    def branch_track_index(self, board, pcb_data):
        """Map current imported tracks to native UUIDs without leaking bindings."""
        from .native_branch_selection import track_index
        return track_index(board, pcb_data, self._pcbnew())

    def capture_branches(self, board, pcb_data, index, allowed_names):
        """Read native selection and resolve its complete elementary branches."""
        from .native_branch_selection import capture
        return capture(board, pcb_data, index, self._pcbnew(), allowed_names)

    def branch_highlighter(self, board, memory):
        """Create a UUID-filtered highlighter without changing native selection."""
        from .native_branch_selection import BranchHighlighter
        return BranchHighlighter(board, self.refresh, memory)

    @staticmethod
    def build_krt_config(board, pcb_data, grid_step, net_ids=None):
        from .board_adapter import build_krt_config
        return build_krt_config(board, pcb_data, grid_step, net_ids=net_ids)

    @staticmethod
    def check_board(board, pcb_data, config, results, outcome):
        from .board_adapter import check_board
        return check_board(board, pcb_data, config, results, outcome)

    @staticmethod
    def copper_signature(results, outcome):
        from .board_adapter import _copper_delta
        return frozenset((k, v) for k, v in _copper_delta(results, outcome).items() if v)

    @staticmethod
    def has_copper_delta(results, outcome):
        return bool(KiCadBoardBridge.copper_signature(results, outcome))

    def clear_overlay(self, board):
        from .gloss_visualization import add_changes_to_board
        add_changes_to_board(board, {})
        self.refresh()

    @staticmethod
    def apply_outcome(board, results, outcome):
        from .board_adapter import apply_gloss
        return apply_gloss(board, results, outcome)


@contextmanager
def detached_finish(board, initial, results, baseline, stages, combined):
    """Render a finish and both references with identical project rules."""
    import pcbnew
    from .board_adapter import render_native_outcome, _copper_delta

    if not board.GetFileName():
        raise ValueError("Save the board once so KiCad can resolve its project rules")
    project = Path(board.GetFileName())
    names = {net: obj.name for net, obj in initial.nets.items()}
    with tempfile.TemporaryDirectory(prefix="krg-finish-") as directory:
        paths = []
        for label in ("source", "previous", "candidate"):
            folder = Path(directory) / label
            folder.mkdir()
            paths.append(folder / project.name)
            for ext in (".kicad_pro", ".kicad_dru"):
                rule = project.with_suffix(ext)
                if rule.is_file():
                    shutil.copyfile(rule, folder / rule.name)
        source, previous, candidate = paths
        pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard(str(source), board)
        from .final_drc import restore_previous
        if not restore_previous(source, previous, baseline, _copper_delta(results, baseline)):
            render_native_outcome(source, previous, names, results, baseline)
        render_native_outcome(source, candidate, names, stages, combined)
        combined._drc_delta = _copper_delta(stages, combined)
        # A shallow copy inherited its parent's certificate, not its own.
        vars(combined).pop("_drc_board", None)
        yield source, previous, candidate


def _live_fill_rings(board):
    """Detach polygon coordinates before the background gloss worker starts."""
    import pcbnew

    def ring(chain):
        return [(p.x / 1e6, p.y / 1e6) for p in chain.CPoints()]

    for zone in board.Zones():
        if zone.GetIsRuleArea() or zone.IsTeardropArea():
            continue
        for lid in zone.GetLayerSet().Seq():
            if not pcbnew.IsCopperLayer(lid) or not zone.HasFilledPolysForLayer(lid):
                continue
            polygons = zone.GetFilledPolysList(lid)
            for i in range(polygons.OutlineCount()):
                yield (zone.m_Uuid.AsString(), pcbnew.LayerName(lid),
                       ring(polygons.COutline(i)),
                       [ring(polygons.CHole(i, j)) for j in range(polygons.HoleCount(i))])


def width_edges(board_path, rows):
    import pcbnew
    if not pcbnew.GetBuildVersion().startswith("10.0."):
        return {}
    board = pcbnew.LoadBoard(str(board_path))
    minimum = int(board.GetDesignSettings().m_TrackMinWidth)
    graph = board.GetConnectivity()
    tracks = {s.m_Uuid.AsString(): s for s in board.GetTracks()
              if s.GetClass() == "PCB_TRACK"}
    edges = {}
    for key, row in rows:
        uid = row["items"][0]["uuid"]
        track = tracks.get(uid)
        if track is None or uid in edges:
            return {}
        width = int(track.GetWidth())
        if not track.GetNetname() or not 0 < width < minimum:
            return {}
        a, b = track.GetStart(), track.GetEnd()
        meta = json.dumps({k: v for k, v in row.items() if k != "items"}, sort_keys=True)
        rule = (track.GetNetname(), track.GetLayerName(), minimum, width, meta)
        contacts = {t.m_Uuid.AsString() for t in graph.GetConnectedTracks(track)}
        contacts.update(p.m_Uuid.AsString() for p in graph.GetConnectedPads(track))
        edges[uid] = (rule, (a.x, a.y), (b.x, b.y), contacts, key)
    return edges


def rule_snapshot(pcb_data):
    from .board_adapter import rule_snapshot as capture
    return capture(pcb_data)


def copper_identities():
    """Share KiCad object identities during one Gloss operation."""
    from .board_adapter import copper_identities as session
    return session()


def _filled_zones(pcbnew, pcb, zones):
    """Rebuild the DRC fill and fingerprint each layer, including holes."""
    import hashlib
    try:
        if not pcbnew.ZONE_FILLER(pcb).Fill(pcb.Zones()):
            return {}
        pcb.BuildConnectivity()
        signatures = {}
        for zone in zones:
            if not zone.IsFilled():
                return {}
            uid = zone.m_Uuid.AsString()
            layers = [(layer, zone.GetFilledPolysList(layer).Format())
                      for layer in zone.GetLayerSet().Seq()]
            if not layers or uid in signatures:
                return {}
            signatures[uid] = hashlib.sha256(json.dumps(layers).encode()).hexdigest()
        return signatures
    except (AttributeError, RuntimeError, TypeError):
        # Older bindings may not expose all filled shapes. Never assume equality.
        return {}


def islands(board, ids):
    """Identify each witness and the full partition of its net."""
    import hashlib
    import pcbnew

    if not pcbnew.GetBuildVersion().startswith("10.0."):
        return {}
    pcb = pcbnew.LoadBoard(str(board))
    pcb.BuildConnectivity()
    items = [(item.m_Uuid.AsString(), item) for item in [*pcb.GetTracks(), *pcb.GetPads()]]
    wanted = {item.GetNetCode() for uid, item in items if uid in ids} - {0}
    zones = [z for z in pcb.Zones() if z.GetNetCode() in wanted]
    fills = _filled_zones(pcbnew, pcb, zones) if zones else {}
    if zones and not fills:
        wanted.difference_update(z.GetNetCode() for z in zones)
    connectivity = pcb.GetConnectivity()
    nets = {code: {} for code in wanted}
    for uid, item in items:
        code = item.GetNetCode()
        if code in nets:
            if uid in nets[code]:
                return {}
            nets[code][uid] = item

    result = {}
    for code, net in nets.items():
        zone_ids = {z.m_Uuid.AsString() for z in zones if z.GetNetCode() == code}
        # KiCad may choose different edges of the ratsnest. Visit each
        # connected component once, including those absent from both reports.
        remaining = set(net)
        components = []
        while remaining:
            uid = next(iter(remaining))
            # One zone UUID may own disconnected pours. Never use that UUID
            # to merge components identified by KiCad.
            group = {uid} | ({m.m_Uuid.AsString()
                              for m in connectivity.GetConnectedItems(net[uid])} - zone_ids)
            if not group <= remaining:
                # Unsupported copper or ambiguous connectivity: keep the DRC finding.
                break
            components.append(sorted(group))
            remaining.difference_update(group)
        if remaining:
            continue
        components.sort()
        geometry = [components, sorted((z, fills[z]) for z in zone_ids)]
        signature = hashlib.sha256(json.dumps(geometry).encode()).hexdigest()
        for index, group in enumerate(components):
            for uid in ids.intersection(group):
                result[uid] = [net[uid].GetNetname(), index, signature]
    return result


def native_islands(cli, boards, ids):
    if not ids:
        return {}, {}
    try:
        import pcbnew
    except ImportError:
        python = Path(cli).with_name("python.exe")
        if not python.is_file():
            return {}, {}
        data = subprocess.run(
            [str(python), str(Path(__file__).resolve()), *map(str, boards)],
            input=json.dumps(sorted(ids)), text=True, capture_output=True, check=True,
        )
        return json.loads(data.stdout.splitlines()[-1])
    return [islands(p, ids) for p in boards]


if __name__ == "__main__":
    probes = set(json.load(sys.stdin))
    print(json.dumps([islands(board, probes) for board in sys.argv[1:]]))
