"""Schedule optional readmissions only after a fully certified state exists."""
from collections import defaultdict

from dgloss.finish_refine import turns
from dgloss.krt_api import calculate_route_length


MARGINAL_FAILURE_LIMIT = 4


class RetryGain:
    """Compare each extension with the current winner on the same net.

    Ranking never certifies copper. In particular a failed sibling cannot
    donate its DRC or G5 result to the next batch.
    """

    def __init__(self, trials, priority):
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
        return sharp, bends, len(vias), calculate_route_length(tracks)

    def rank(self, net, accepted, extra):
        before = self.metrics(net, accepted)
        after = self.metrics(net, accepted | extra)
        sharp, bends, vias, mm = (x-y for x, y in zip(before, after))
        # One grid step is the existing minimum for moving a via. Protect
        # genuine simplifications and pad corrections even at equal length.
        valuable = (net in self.priority or sharp > 0 or vias > 0 or
                    bends > 0 or mm > self.step + 1e-12)
        return (not valuable, -sharp, net not in self.priority, -vias, -mm, -bends)
