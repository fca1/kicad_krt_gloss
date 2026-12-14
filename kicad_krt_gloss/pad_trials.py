"""Bounded look-ahead for DRC retries. Only subprocesses run off-thread."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import shutil

from dgloss.certification import CopperClearanceChange, TopologyChange


@dataclass
class TrialState:
    fields: dict
    results: list
    path: list

    @classmethod
    def capture(cls, trials):
        # NativeTrials replaces each edited list and stats dict on rejection.
        return cls(vars(trials.outcome).copy(), trials.results[:],
                   list(getattr(trials, "withdrawal_path", ())))

    def restore(self, trials):
        vars(trials.outcome).update(self.fields)
        trials.results[:] = self.results
        trials.withdrawal_path = self.path


def scan_pair(cli, boards, trials, render, scan):
    """Check the named withdrawal and its first pad recovery concurrently.

    No decisions here. The caller still consumes the two results in order
    and discards the second if the first didn't pass. The renderer and KRT
    must remain on KiCad's calling thread.
    """
    withdrawn = set(trials.outcome.stats.get("native_drc_rejected_nets", []))
    ranked = trials.improved_pad_nets(withdrawn) if len(withdrawn) > 1 else []
    if not ranked:
        return scan(cli, boards[1]), None
    target = withdrawn - {ranked[0]}
    current = TrialState.capture(trials)
    pending = None
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(scan, cli, boards[1])
        try:
            if trials.reject(target) and not set(current.path).intersection(trials.withdrawal_path):
                candidate = boards[1].parent.parent / "pad" / boards[1].name
                candidate.parent.mkdir()
                for suffix in (".kicad_pro", ".kicad_dru"):
                    src = boards[0].with_suffix(suffix)
                    if src.is_file():
                        shutil.copyfile(src, candidate.with_suffix(suffix))
                render(boards[0], candidate)
                pending = target, TrialState.capture(trials), candidate, scan(cli, candidate)
        except (CopperClearanceChange, TopologyChange):
            # Leave normal retry and rejection handling to the caller.
            pass
        finally:
            current.restore(trials)
        return first.result(), pending
