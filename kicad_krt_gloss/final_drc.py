"""Certify a proposed native board against the input with the KiCad 10 DRC."""

from collections import Counter
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter
from contextlib import contextmanager
from contextvars import ContextVar
from functools import partial


# subprocess.run waits for termination and closes pipes on timeout. Leave
# 100 ms for that cleanup inside the shared deadline, including on Windows.
_DRC_CLEANUP_SECONDS = 0.1
_deadline = ContextVar("gloss_native_deadline", default=None)


@contextmanager
def time_limit(deadline):
    token = _deadline.set(deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def _limited_scan():
    # A worker thread does not inherit ContextVars on all supported Pythons.
    deadline = _deadline.get()
    return run_drc if deadline is None else partial(run_drc, deadline=deadline)


def finding_key(section, finding):
    item = dict(finding)
    item["items"] = sorted(
        # A rebuilt track can share a rounded position and length with an
        # unrelated one. Reconcile changed width witnesses on native copper.
        ({k: v for k, v in obj.items() if k != "uuid" or finding["type"] == "track_width"}
         for obj in item["items"]),
        key=lambda obj: json.dumps(obj, sort_keys=True),
    )
    return section, json.dumps(item, sort_keys=True)


def findings(report):
    return Counter(
        finding_key(section, row)
        for section in ("violations", "unconnected_items", "schematic_parity")
        for row in report[section]
    )


def rejection_message(added):
    """Keep the original count and identify the copper in every unresolved row."""
    lines = []
    for (_, key), count in added.items():
        row = json.loads(key)
        details = []
        for item in row.get("items", ()):
            text = item.get("description") or item.get("uuid", "?")
            pos = item.get("pos", {})
            if "x" in pos and "y" in pos:
                text += f" ({pos['x']}, {pos['y']} mm)"
            details.append(text)
        label = row["description"] + (" × " + str(count) if count > 1 else "")
        lines.append(label + (" — " + " ↔ ".join(details) if details else ""))
    return f"KiCad DRC rejected {sum(added.values())} new or changed findings: " + "\n".join(lines)


def cli_path():
    for path in (
        Path(sys.executable).with_name("kicad-cli.exe"),
        os.getenv("KICAD_CLI"),
        shutil.which("kicad-cli"),
    ):
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError("KiCad 10 CLI unavailable for final DRC")


def run_drc(cli, board, *, deadline=None):
    if deadline is None:
        deadline = _deadline.get()
    from .drc_environment import drc_environment
    with drc_environment(cli, board) as options:
        remaining = None if deadline is None else deadline - perf_counter() - _DRC_CLEANUP_SECONDS
        if remaining is not None and remaining <= 0:
            raise TimeoutError("Gloss DRC budget exhausted")
        report = board.with_suffix(".json")
        subprocess.run(
            [
                cli,
                "pcb",
                "drc",
                "--format",
                "json",
                "--units",
                "mm",
                "--severity-all",
                "--all-track-errors",
                "--refill-zones",
                "-o",
                str(report),
                str(board),
            ],
            # KiCad runs without a console. Avoid opening one for every DRC.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            capture_output=True,
            check=True,
            **options,
            **({"timeout": remaining} if remaining is not None else {}),
        )
    data = json.loads(report.read_text(encoding="utf-8"))
    if not data["kicad_version"].startswith("10.0."):
        raise RuntimeError("Track Gloss V2 requires the KiCad 10.0 DRC")
    return findings(data)


def _library_warnings(report):
    """Compare footprint-library context, preserving severity and multiplicity."""
    warnings = Counter()
    for key, count in report.items():
        if key[0] == "violations" and "lib_footprint_issues" in key[1]:
            finding = json.loads(key[1])
            if finding["type"] == "lib_footprint_issues" and finding.get("severity") == "warning":
                warnings[key] = count
    return warnings


def _consistent_reports(cli, paths, reports):
    """A changing library table cannot be repaired by removing tracks.

    Retry the same files once, serially. Only transient library warnings
    may disappear. Every other finding must reproduce on its own board,
    and the common library warnings must be exactly the original overlap.
    """
    libraries = [_library_warnings(r) for r in reports]
    if all(lib == libraries[0] for lib in libraries[1:]):
        return reports
    print("KiCad library warnings differ. Rechecking identical boards in sequence.")
    common = libraries[0].copy()
    for lib in libraries[1:]:
        common &= lib
    keys = [_reference_key(cli, p) for p in paths]
    checked = [run_drc(cli, p) for p in paths]
    for path, key, old, lib, new in zip(paths, keys, reports, libraries, checked):
        if (key != _reference_key(cli, path) or _library_warnings(new) != common
                or old - lib != new - common):
            raise ValueError("KiCad DRC inconsistent on unchanged inputs. Check footprint libraries.")
    return checked


def _reference_key(cli, path):
    """Within one click even a changed rule, UUID or project invalidates reuse."""
    from hashlib import sha256
    files = (path, path.with_suffix(".kicad_pro"), path.with_suffix(".kicad_dru"))
    binary = Path(cli)
    info = binary.stat() if binary.is_file() else None
    version = (info.st_size, info.st_mtime_ns) if info else None
    digests = tuple(sha256(f.read_bytes()).digest() if f.exists() else None for f in files)
    return cli, version, path.name, *digests


@dataclass(frozen=True)
class CertifiedBoard:
    """The actual DRC input, including random KiCad item IDs, for this click."""
    key: tuple
    pcb: bytes
    report: bytes

    @classmethod
    def capture(cls, cli, path):
        return cls(_reference_key(cli, path), path.read_bytes(),
                   path.with_suffix(".json").read_bytes())


def restore_previous(source, previous, baseline, delta):
    """Reuse only a board derived from this identical source and edit set."""
    saved = getattr(baseline, "_drc_board", None)
    reference = getattr(baseline, "_drc_reference", None)
    if not saved or not reference or reference[0] != _reference_key(cli_path(), source):
        return False
    if getattr(baseline, "_drc_delta", None) != delta:
        return False
    previous.write_bytes(saved.pcb)
    return True


def certify_finish(source, baseline, candidate, *, reference=None, previous=None,
                   retain=None, prepare=None):
    """Compare one immutable candidate against both detached references.

    All three directories already have the same project basename and rules.
    Keep the raw reports for KiCad's physical witness reconciliation.
    """
    from .drc_witnesses import finding_deltas, residual
    started = perf_counter()
    cli = cli_path()

    limited_scan = _limited_scan()

    def checked(path):
        if path == source and reference and reference[0] == _reference_key(cli, path):
            # Witness comparisons consume the full report including item UUIDs.
            path.with_suffix(".json").write_bytes(reference[1])
            return findings(json.loads(reference[1]))
        if path == baseline and previous and previous.key == _reference_key(cli, path):
            path.with_suffix(".json").write_bytes(previous.report)
            return findings(json.loads(previous.report))
        return limited_scan(cli, path)

    with ThreadPoolExecutor(max_workers=3) as pool:
        checks = pool.map(checked, (source, baseline, candidate))
        if prepare is not None:
            prepare()
        initial, prior, after = checks
    initial, prior, after = _consistent_reports(
        cli, (source, baseline, candidate), (initial, prior, after))
    for path, before in ((baseline, prior), (source, initial)):
        boards = [path, candidate]
        lost, strict = finding_deltas(boards, before, after)
        if strict:
            reports = tuple(json.loads(p.with_suffix(".json").read_bytes()) for p in boards)
            added = residual(cli, boards, reports, (lost, strict))
            if added:
                raise ValueError(rejection_message(added))
    if retain is not None:
        retain._drc_reference = (_reference_key(cli, source), source.with_suffix(".json").read_bytes())
        retain._drc_board = CertifiedBoard.capture(cli, candidate)
    return round((perf_counter() - started) * 1000, 1)


def _readmit(trials, verify):
    """Grow a certified subset monotonically, revisiting conflicts after each gain."""
    from dgloss.certification import CopperClearanceChange, TopologyChange
    from .pad_trials import TrialState

    missing = set(trials.outcome.stats["native_drc_rejected_nets"])
    initial = missing.copy()
    priority = trials.improved_pad_nets(missing)
    order = priority + sorted(missing.difference(priority))
    groups = trials.independent_layers(missing) if hasattr(trials, "independent_layers") else {}
    partial = {}
    attempted = set()

    def attempt(excluded, layers):
        key = frozenset(excluded), frozenset(layers.items())
        if key in attempted:
            return False
        attempted.add(key)
        accepted = TrialState.capture(trials) if hasattr(trials, "results") else None
        try:
            if verify(excluded, layers):
                return True
        except (CopperClearanceChange, TopologyChange):
            pass
        if accepted is not None:
            accepted.restore(trials)
        elif not trials.reject(missing):
            raise ValueError("Cannot restore the last certified subset")
        return False

    # First test the collateral withdrawals together. They can depend on
    # one another even when neither net appears in the native findings.
    if hasattr(trials, "withdrawal_path") and trials.withdrawal_path:
        collateral = missing.difference(trials.withdrawal_path[0])
        if len(collateral) > 1 and attempt(missing - collateral, {}):
            missing.difference_update(collateral)

    while True:
        gained = False
        # Complete a sweep before revisiting failures. Restarting at the first
        # net after every gain repeated the same costly mask conflicts.
        for net in order:
            if net not in missing and net not in partial:
                continue
            layers = {n: v for n, v in partial.items() if n != net}
            if attempt(missing - {net}, layers):
                missing.discard(net)
                partial = layers
                gained = True
        if gained:
            continue
        for net, group in sorted(groups.items()):
            if net not in missing and net not in partial:
                continue
            kept = partial.get(net, frozenset())
            for layer in sorted(group - kept):
                candidate = kept | {layer}
                if candidate == group:
                    continue
                layers = {**partial, net: candidate}
                if attempt(missing - {net}, layers):
                    missing.discard(net)
                    partial = layers
                    gained = True
                    break
        if not gained:
            break
    blocks = {}
    if missing and hasattr(trials, "independent_edits"):
        # A foreign zone can reject one edit while an independent branch on
        # the same net is sound. Every accepted expansion owns a full DRC.
        groups = trials.independent_edits(missing)
        from .retry_gain import MARGINAL_FAILURE_LIMIT, RetryGain
        from dgloss.finish_subset import NativeTrials
        gain = RetryGain(trials, priority) if groups and isinstance(trials, NativeTrials) else None
        skipped = 0
        for net, parts in sorted(groups.items()):
            failures = 0
            if gain:
                parts = sorted(parts, key=lambda p: gain.rank(net, frozenset(), p))
            for part in parts:
                if (gain and failures >= MARGINAL_FAILURE_LIMIT and
                        gain.rank(net, blocks.get(net, frozenset()), part)[0]):
                    skipped += 1
                    continue
                candidate = {**blocks, net: blocks.get(net, frozenset()) | part}
                saved = TrialState.capture(trials)
                try:
                    if verify(missing - {net}, partial, candidate):
                        missing.discard(net)
                        blocks = candidate
                        failures = 0
                        continue
                except (CopperClearanceChange, TopologyChange):
                    pass
                saved.restore(trials)
                failures += 1
        trials.outcome.stats["recovery_marginal_skipped"] = skipped
    trials.outcome.stats.update(
        native_drc_readmitted_nets=sorted(initial - missing - partial.keys() - blocks.keys()),
        native_drc_partial_layers={n: sorted(v) for n, v in partial.items()},
    )


def _cached_scan(cli):
    """Reuse only byte-identical input within this single request."""
    from threading import Lock
    # Capture on the caller thread: grouped retries execute on pool workers.
    limited_scan = _limited_scan()
    reports = {}
    lock = Lock()

    def scan(path):
        key = _reference_key(cli, path)
        report = path.with_suffix(".json")
        with lock:
            previous = reports.get(key)
        if previous is not None:
            report.write_bytes(previous)
            return findings(json.loads(previous))
        result = limited_scan(cli, path)
        if key != _reference_key(cli, path):
            raise ValueError("KiCad DRC input changed during validation")
        if report.exists():
            with lock:
                reports[key] = report.read_bytes()
        return result
    return scan


def certify(source, save_before, save_after, *, trials=None, names=None, parallel_pads=False):
    """Retry without implicated nets; each retained board gets full DRC."""
    started = perf_counter()
    source = Path(source).resolve()
    cli = cli_path()
    with tempfile.TemporaryDirectory(prefix="track-gloss-v2-") as directory:
        boards = []
        for label in ("before", "after"):
            parent = Path(directory) / label
            parent.mkdir()
            for suffix in (".kicad_pro", ".kicad_dru"):
                side = source.with_suffix(suffix)
                if side.is_file():
                    shutil.copy2(side, parent / side.name)
            boards.append(parent / source.name)
        save_before(boards[0])
        save_after(boards[0], boards[1])
        scan_started = perf_counter()
        with ThreadPoolExecutor(max_workers=2) as pool:
            scan_drc = _limited_scan()
            before, after = pool.map(lambda board: scan_drc(cli, board), boards)
        before, after = _consistent_reports(cli, boards, (before, after))
        scan_seconds = perf_counter() - scan_started
        from .drc_witnesses import finding_deltas, residual

        scan = _cached_scan(cli)
        baseline_report = None
        audit = []

        def counts(delta):
            totals = Counter()
            for (_, key), count in delta.items():
                totals[json.loads(key)["type"]] += count
            return dict(totals)

        def differences(after, candidate=boards[1]):
            nonlocal baseline_report
            # The input report is pinned after the initial comparison.
            # A later drift must never trigger another withdrawal cascade.
            if _library_warnings(after) != _library_warnings(before):
                raise ValueError("KiCad footprint libraries changed during DRC recovery.")
            lost, strict = finding_deltas((boards[0], candidate), before, after)
            added = strict
            if strict:
                if baseline_report is None:
                    baseline_report = json.loads(boards[0].with_suffix(".json").read_bytes())
                proposal = json.loads(candidate.with_suffix(".json").read_bytes())
                added = residual(cli, (boards[0], candidate), (baseline_report, proposal),
                                 (lost, strict))
            audit.append({"raw": counts(strict), "equivalent": counts(strict - added),
                          "unresolved": counts(added)})
            # Capture before a subsequent failed retry overwrites the files.
            # Restoring the accepted trial restores its own report as well.
            if (not added and trials is not None and
                    candidate.with_suffix(".json").exists()):
                trials.outcome._drc_board = CertifiedBoard.capture(cli, candidate)
            return added

        added = differences(after)
        if added and trials and names:
            # Retrying the identical exclusion set restores the same detached
            # proposal. Keep one successful result and remember failed keys
            # only inside this immutable request, never across toolbar clicks.
            failed = set()
            witnesses = {}
            original_findings = added.copy()
            if "hole_clearance" in counts(added) and hasattr(trials, "check_drills"):
                trials.check_drills = True
            accepted = pending = None

            def recall(keys):
                """True/False are settled. None still needs a native check."""
                if keys & failed:
                    failed.update(keys)
                    return False
                if accepted is None or not keys & accepted[0]:
                    return None
                aliases, state, results = accepted
                aliases.update(keys)
                vars(trials.outcome).update(state)
                trials.results[:] = results
                return True

            def passes(rejected, *, speculate=False):
                nonlocal accepted, pending
                paired = pending if pending and pending[0] == rejected else None
                pending = None
                keys = {frozenset(rejected)}
                known = recall(keys)
                if known is not None:
                    return known
                if paired:
                    paired[1].restore(trials)
                else:
                    from dgloss.certification import CandidateRejected
                    try:
                        if not trials.reject(rejected):
                            return False
                    except CandidateRejected:
                        return False
                # A different request can lead KRT back to the same subset.
                keys.update(getattr(trials, "withdrawal_path", ()))
                known = recall(keys)
                if known is not None:
                    return known
                if paired:
                    _, _, candidate, report = paired
                else:
                    candidate = boards[1]
                    save_after(boards[0], candidate)
                    if speculate:
                        from .pad_trials import scan_pair
                        report, pending = scan_pair(cli, boards, trials, save_after, scan_drc)
                    else:
                        report = scan(candidate)
                unresolved = differences(report, candidate)
                if unresolved:
                    witnesses[frozenset(rejected)] = unresolved
                    pending = None
                    failed.update(keys)
                    return False
                # NativeTrials.reject replaces dictionaries and lists on
                # each trial. The retained objects are never edited in place.
                if hasattr(trials, "results"):
                    accepted = keys, vars(trials.outcome).copy(), trials.results[:]
                return True

            def verify(excluded, layers, blocks=None):
                nonlocal pending
                if not layers and not blocks and frozenset(excluded) in failed:
                    return False
                paired = pending if not layers and not blocks and pending and pending[0] == excluded else None
                pending = None
                if paired:
                    paired[1].restore(trials)
                elif blocks:
                    if not trials.reject(excluded, layers=layers, blocks=blocks):
                        return False
                elif layers:
                    if not trials.reject(excluded, layers=layers):
                        return False
                elif not trials.reject(excluded):
                    return False
                # A G5 cascade must not trade previously accepted nets
                # for the one being tried, or silently remove it again.
                if set(trials.outcome.stats["native_drc_rejected_nets"]) != excluded:
                    return False
                if paired:
                    _, _, candidate, report = paired
                else:
                    candidate = boards[1]
                    save_after(boards[0], candidate)
                    report = scan(candidate)
                remaining = differences(report, candidate)
                audit[-1].update(excluded=sorted(excluded),
                                 layers={n: sorted(v) for n, v in layers.items()})
                return not remaining

            def implicated(findings):
                descriptions = [item["description"] for _, key in findings
                                for item in json.loads(key)["items"]]
                return {n for n in trials.nets if any(
                    f"[{names[n]}]" in desc for desc in descriptions
                )}

            from dgloss.finish_subset import NativeTrials
            named = implicated(added)
            if isinstance(trials, NativeTrials):
                # A zone can be KiCad's only witness for an aperture. Try
                # withdrawing the closest edited copper in the same round.
                from .drc_groups import implicated_rows
                rows = trials.proposal.visual_changes["segments"]
                suspect = set(implicated_rows(rows, [added], names))
                named.update(row["new"].net_id for row in rows if id(row) in suspect)
            # If one named net has just one non-centered layer, try
            # dropping that layer directly. The only larger set (the full
            # proposal) has already failed. Require fresh G5 and native DRC.
            if len(named) == 1 and hasattr(trials, "independent_layers"):
                from dgloss.certification import CopperClearanceChange, TopologyChange
                net = next(iter(named))
                layers = trials.independent_layers(named).get(net, frozenset())
                centered = layers.intersection(
                    trials.outcome.stats.get("centered_layers", {}).get(net, ()))
                if centered and len(layers - centered) == 1:
                    try:
                        if verify(set(), {net: centered}):
                            trials.outcome.stats["native_drc_partial_layers"] = {
                                net: sorted(centered)}
                            added.clear()
                    except (CopperClearanceChange, TopologyChange):
                        pass
            # A refill can expose a different witness after the first
            # withdrawal. Expand only with newly implicated nets.
            excluded = named
            ahead = iter(())
            while added and excluded:
                if passes(excluded, speculate=parallel_pads and excluded == named):
                    added.clear()
                    break
                unresolved = witnesses.get(frozenset(excluded), ())
                extra = implicated(unresolved) - excluded
                if not extra and unresolved and hasattr(trials, "nearby_subsets"):
                    # An unchanged zone can be the sole witness. Grow the
                    # withdrawal from its nearest remaining copper, ties intact.
                    rings = (ring | excluded for ring in trials.nearby_subsets(unresolved)
                             if ring - excluded)
                    following = next(rings, None)
                    extra = following - excluded if following else set()
                    # Predict only the next few concentric withdrawals. Never
                    # consume one unless the latest real report requires it.
                    if (following and following != trials.nets and parallel_pads
                            and isinstance(trials, NativeTrials)):
                        trial = next(ahead, None)
                        if not trial or trial[0] != following:
                            from .pad_trials import parallel_subsets
                            from itertools import chain, islice
                            if hasattr(ahead, 'close'):
                                ahead.close()
                            proposals = list(islice(chain([following], rings), 4))
                            ahead = parallel_subsets((s for s in proposals if s != trials.nets),
                                                      trials, boards, save_after, scan, failed.copy())
                            trial = next(ahead, None)
                        if trial and trial[0] == following:
                            pending = trial
                if not extra or excluded | extra == trials.nets:
                    break
                excluded = excluded | extra
            if hasattr(ahead, 'close'):
                ahead.close()
            if added:
                # A finding names its victim, which need not own the changed
                # copper. Test complementary halves of the withdrawn set.
                # Every retained nonempty edit set has its own full DRC.
                group = sorted(trials.nets)
                certified = None
                current_certified = False
                while len(group) > 1:
                    middle = len(group) // 2
                    for half in (group[:middle], group[middle:]):
                        current_certified = passes(set(half))
                        if current_certified:
                            certified = group = half
                            break
                    else:
                        break
                if certified is not None and (current_certified or passes(set(certified))):
                    added.clear()
            if added:
                # Both halves can contain independent conflicts. Keep a
                # smaller productive set only after fresh G5 and native DRC.
                from dgloss.certification import CopperClearanceChange, TopologyChange
                from itertools import chain
                candidates = (s for s in chain(trials.nearby_subsets(added),
                                                trials.compact_subsets(named))
                              if s != named)
                if isinstance(trials, NativeTrials) and parallel_pads:
                    from .pad_trials import parallel_subsets
                    for trial in parallel_subsets(candidates, trials, boards, save_after, scan, failed):
                        pending = trial
                        if passes(trial[0]) and trials.outcome.stats["nets_changed"]:
                            added.clear()
                            break
                else:
                    for excluded in candidates:
                        try:
                            if passes(excluded) and trials.outcome.stats["nets_changed"]:
                                added.clear()
                                break
                        except (CopperClearanceChange, TopologyChange):
                            continue
            # A zone can be the sole witness with no implicated edited
            # net. Seed recovery from the unchanged board as a last resort.
            if added and hasattr(trials, "independent_layers") and passes(trials.nets):
                added.clear()
            if not added and trials.outcome.stats.get("native_drc_rejected_nets"):
                # The initial proposal already failed. Never grant a layer
                # subset the certificate of a whole-net trial or vice versa.
                failed.add(frozenset())

                if isinstance(trials, NativeTrials) and len(
                        trials.outcome.stats["native_drc_rejected_nets"]) > 1:
                    from .drc_groups import grouped
                    # The current subset already passed. Leave enough time
                    # for the controller to accept it instead of losing it
                    # while probing another optional group.
                    deadline = _deadline.get()
                    grouped(trials, names, [original_findings, *witnesses.values()],
                            failed, boards, save_after, scan, differences,
                            stop_at=None if deadline is None else deadline - scan_seconds - 0.25)
                else:
                    _readmit(trials, verify)
        if trials is not None:
            trials.outcome.stats["native_drc_comparisons"] = audit
            trials.outcome.stats["recovery_drill_skipped"] = getattr(trials, "drill_skips", 0)
            report = boards[0].with_suffix(".json")
            if not added and report.exists():
                trials.outcome._drc_reference = (_reference_key(cli, boards[0]), report.read_bytes())
        if added:
            raise ValueError(rejection_message(added))
        from .retry_render import NativeRetries
        if isinstance(save_after, NativeRetries):
            save_after.verify(*boards)
    return round((perf_counter() - started) * 1000, 1)
