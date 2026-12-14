"""Fixed manufacturing geometry shared by all via-position queries in one run."""

from bisect import bisect_left, bisect_right
from .krt_api import fab_notes, via_on_layer, via_paste_penetration


class PasteDomain:
    def __init__(self, pcb):
        self.setup = getattr(pcb.board_info, "via_protection_setup", None) or {}
        self.openings = sorted(pcb.paste_apertures, key=lambda ap: ap.bounds[0])
        self.left = [ap.bounds[0] for ap in self.openings]
        self.max_width = max((ap.bounds[2] - ap.bounds[0] for ap in self.openings), default=0)

    def allows(self, via):
        radius = via.size / 2
        lo = bisect_left(self.left, via.x - radius - self.max_width)
        hi = bisect_right(self.left, via.x + radius)
        for ap in self.openings[lo:hi]:
            _, bottom, right, top = ap.bounds
            if right < via.x - radius or bottom > via.y + radius or top < via.y - radius:
                continue
            if via_on_layer(via, ap.layer.replace(".Paste", ".Cu")) and (
                via_paste_penetration(via.x, via.y, via.size, ap) > 1e-6
            ):
                effective = fab_notes.effective_via_protection(via.tenting_attrs, self.setup)
                return fab_notes.is_filled_and_capped(effective)
        return True
