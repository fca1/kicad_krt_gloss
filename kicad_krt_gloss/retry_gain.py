"""Schedule optional readmissions only after a fully certified state exists."""
from collections import defaultdict

from dgloss.finish_refine import turns
from dgloss.finish_terminals import visible_entries
from dgloss.krt_api import calculate_route_length


MARGINAL_FAILURE_LIMIT = 4


class RetryGain:
    """Compare each extension with the current winner on the same net.

    Ranking never certifies copper. In particular a failed sibling cannot
    donate its DRC or G5 result to the next batch.
    """

    def __init__(self, trials, priority):
        self.reference = {}
        self.pads = trials.pcb.pads_by_net
        self.step = trials.config.grid_step
        self.priority = set(priority)
        self.original = defaultdict(list)
        self.vias = defaultdict(list)
        for s in trials.pcb.segments:
            self.original[s.net_id].append(s)
        for v in trials.pcb.vias:
            self.vias[v.net_id].append(v)
        self.edits = defaultdict(list)
        for kind in ("segments", "vias"):
            for row in trials.proposal.visual_changes[kind]:
                net = row.get("new", row.get("old")).net_id
                self.edits[net].append((kind, row))

    def metrics(self, net, ids):
        removed = set()
        added = {"segments": [], "vias": []}
        for kind, row in self.edits[net]:
            if id(row) in ids:
                if "old" in row:
                    removed.add(id(row["old"]))
                if "new" in row:
                    added[kind].append(row["new"])
        tracks = [s for s in self.original[net] if id(s) not in removed] + added["segments"]
        vias = [v for v in self.vias[net] if id(v) not in removed] + added["vias"]
        sharp, bends = turns(tracks, vias, self.pads.get(net, ()))
        entries = visible_entries(tracks, self.pads[net]) if self.pads.get(net) else {}
        return (sharp, bends, len(vias), calculate_route_length(tracks)), entries

    def rank(self, net, accepted, extra):
        key = net, frozenset(accepted)
        if key not in self.reference:
            if len(self.reference) >= 128:
                self.reference.clear()
            self.reference[key] = self.metrics(net, accepted)
        before, initial = self.reference[key]
        after, final = self.metrics(net, accepted | extra)
        # Juger le raccord réellement réintroduit, même sur un net déjà
        # partiellement récupéré. Une priorité globale ne vaut que pour le net entier.
        pad = any(final.get(k, v) < v - 1e-9 for k, v in initial.items())
        if net in self.priority and not initial and not self.pads.get(net):
            pad = all(id(row) in extra for _, row in self.edits[net])
        sharp, bends, vias, mm = (x-y for x, y in zip(before, after))
        # One grid step is the existing minimum for moving a via. Protect
        # genuine simplifications and pad corrections even at equal length.
        valuable = (pad or sharp > 0 or vias > 0 or
                    bends > 0 or mm > self.step + 1e-12)
        return (not valuable, -sharp, not pad, -vias, -bends, -mm)
