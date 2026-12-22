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


def parallel_subsets(candidates, trials, boards, render, scan, failed):
    """These whole-net proposals all derive from the same immutable proposal.

    Generate and verify geometry on the owner thread. Only detached native
    checks run ahead. Feed their results to the usual decision path in order.
    """
    from dgloss.certification import CandidateRejected
    from itertools import islice
    import os

    width = min(4, os.cpu_count() or 1)
    with ThreadPoolExecutor(max_workers=width) as pool:
        while batch := list(islice(candidates, width)):
            futures = []
            for slot, excluded in enumerate(batch):
                if frozenset(excluded) in failed:
                    continue
                try:
                    if not trials.reject(excluded):
                        continue
                except CandidateRejected:
                    continue
                if any(step in failed for step in trials.withdrawal_path):
                    failed.add(frozenset(excluded))
                    continue
                path = boards[1].parent.parent / f"subset{slot}" / boards[1].name
                path.parent.mkdir(exist_ok=True)
                for suffix in (".kicad_pro", ".kicad_dru"):
                    src = boards[0].with_suffix(suffix)
                    if src.is_file():
                        shutil.copyfile(src, path.with_suffix(suffix))
                render(boards[0], path)
                futures.append((excluded, TrialState.capture(trials), path, pool.submit(scan, path)))
            for rejected, state, path, future in futures:
                yield rejected, state, path, future.result()
