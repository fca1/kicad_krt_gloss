"""Convert native KiCad selections to KRT-oriented selection data."""

from collections import defaultdict



class NetHighlighter:
    """Dialog-owned copper brightening, read directly by KiCad's painter.

    BOARD.HighLightON only stores net metadata. The SWIG API does not expose
    RENDER_SETTINGS.SetHighlight; PCB_RENDER_SETTINGS.GetColor does, however,
    consume EDA_ITEM.IsBrightened. Keep UUIDs rather than SWIG item references
    because running Gloss may replace tracks while this dialog stays open.
    """

    def __init__(self, board, refresh):
        self.board = board
        self.refresh = refresh
        self._owned = set()

    def __call__(self, names):
        chosen = set(names)
        codes = {code for code, net in self.board.GetNetsByNetcode().items()
                 if code > 0 and net.GetNetname() in chosen}
        items = list(self.board.GetTracks())
        items.extend(pad for footprint in self.board.GetFootprints()
                     for pad in footprint.Pads())
        items.extend(self.board.Zones())
        owned = set()
        for item in items:
            key = item.m_Uuid.AsString()
            if item.GetNetCode() in codes:
                if key in self._owned or not item.IsBrightened():
                    item.SetBrightened()
                    owned.add(key)
            elif key in self._owned:
                item.ClearBrightened()
        self._owned = owned
        self.refresh()


def selected_net_ids(board):
    """Return nets designated by one or more selected straight segments."""
    net_ids = set()
    for item in board.GetTracks():
        try:
            if not item.IsSelected() or item.GetClass() != "PCB_TRACK":
                continue
            net_id = int(item.GetNetCode())
        except (AttributeError, TypeError, ValueError):
            continue
        if net_id > 0:
            net_ids.add(net_id)
    return sorted(net_ids)


def selected_seed_segments(board, pcb_data):
    """Map selected native straight tracks to their KRT Segment objects."""
    import pcbnew

    from .board_adapter import _segment_key, _native_segment_key

    segments = defaultdict(list)
    for segment in pcb_data.segments:
        if not getattr(segment, "graphic", False):
            segments[_segment_key(segment)].append(segment)

    selected = []
    for track in board.GetTracks():
        if not track.IsSelected() or track.GetClass() != "PCB_TRACK":
            continue
        bucket = segments.get(_native_segment_key(board, pcbnew, track))
        if bucket:
            selected.append(bucket.pop())
    return selected


def native_arc_net_ids(board):
    """Return nets whose native arc tracks cannot be rewritten as KRT chords."""
    net_ids = set()
    for item in board.GetTracks():
        try:
            is_arc = item.GetClass() == "PCB_ARC"
        except AttributeError:
            is_arc = False
        if is_arc:
            net_id = int(item.GetNetCode())
            if net_id > 0:
                net_ids.add(net_id)
    return sorted(net_ids)
