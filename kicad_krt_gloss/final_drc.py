"""Certify a proposed native board against the input with the KiCad 10 DRC."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter


def finding_key(section, finding):
    item = dict(finding)
    item["items"] = sorted(
        ({k: v for k, v in obj.items() if k != "uuid"} for obj in item["items"]),
        key=lambda obj: json.dumps(obj, sort_keys=True),
    )
    return section, json.dumps(item, sort_keys=True)


def findings(report):
    return Counter(
        finding_key(section, row)
        for section in ("violations", "unconnected_items", "schematic_parity")
        for row in report[section]
    )


def cli_path():
    for path in (
        Path(sys.executable).with_name("kicad-cli.exe"),
        os.getenv("KICAD_CLI"),
        shutil.which("kicad-cli"),
    ):
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError("KiCad 10 CLI unavailable for final DRC")


def run_drc(cli, board):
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
        capture_output=True,
        check=True,
    )
    data = json.loads(report.read_text(encoding="utf-8"))
    if not data["kicad_version"].startswith("10.0."):
        raise RuntimeError("Track Gloss V2 requires the KiCad 10.0 DRC")
    return findings(data)


def _reference_key(cli, path):
    """Within one click even a changed rule, UUID or project invalidates reuse."""
    from hashlib import sha256
    files = (path, path.with_suffix(".kicad_pro"), path.with_suffix(".kicad_dru"))
    return (cli, path.name, *(sha256(f.read_bytes()).digest() if f.exists() else None
                              for f in files))


def certify_finish(source, baseline, candidate, *, reference=None):
    """Compare one immutable candidate against both detached references.

    All three directories already have the same project basename and rules.
    Keep the raw reports for KiCad's physical witness reconciliation.
    """
    from .drc_witnesses import residual
    started = perf_counter()
    cli = cli_path()

    def checked(path):
        if path == source and reference and reference[0] == _reference_key(cli, path):
            # Witness comparisons consume the full report including item UUIDs.
            path.with_suffix(".json").write_bytes(reference[1])
            return findings(json.loads(reference[1]))
        return run_drc(cli, path)

    with ThreadPoolExecutor(max_workers=3) as pool:
        initial, previous, after = pool.map(checked, (source, baseline, candidate))
    for path, before in ((baseline, previous), (source, initial)):
        strict = after - before
        if strict:
            boards = [path, candidate]
            reports = tuple(json.loads(p.with_suffix(".json").read_bytes()) for p in boards)
            added = residual(cli, boards, reports, (before - after, strict))
            if added:
                raise ValueError(f"KiCad DRC rejected {sum(added.values())} new or changed findings")
    return round((perf_counter() - started) * 1000, 1)


def certify(source, save_before, save_after, *, trials=None, names=None):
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
        with ThreadPoolExecutor(max_workers=2) as pool:
            before, after = pool.map(lambda board: run_drc(cli, board), boards)
        from .drc_witnesses import residual

        baseline_report = None
        audit = []

        def counts(delta):
            totals = Counter()
            for (_, key), count in delta.items():
                totals[json.loads(key)["type"]] += count
            return dict(totals)

        def differences(after):
            nonlocal baseline_report
            strict = after - before
            added = strict
            if strict:
                if baseline_report is None:
                    baseline_report = json.loads(boards[0].with_suffix(".json").read_bytes())
                proposal = json.loads(boards[1].with_suffix(".json").read_bytes())
                added = residual(cli, boards, (baseline_report, proposal), (before - after, strict))
            audit.append({"raw": counts(strict), "equivalent": counts(strict - added),
                          "unresolved": counts(added)})
            return added

        added = differences(after)
        if added and trials and names:
            # Retrying the identical exclusion set restores the same detached
            # proposal. Keep one successful result and remember failed keys
            # only inside this immutable request, never across toolbar clicks.
            failed = set()
            accepted = None

            def passes(rejected):
                nonlocal accepted
                key = frozenset(rejected)
                if key in failed:
                    return False
                if accepted is not None and accepted[0] == key:
                    _, state, results = accepted
                    vars(trials.outcome).update(state)
                    trials.results[:] = results
                    return True
                if not trials.reject(rejected):
                    return False
                save_after(boards[0], boards[1])
                if differences(run_drc(cli, boards[1])):
                    failed.add(key)
                    return False
                # NativeTrials.reject replaces dictionaries and lists on
                # each trial. The retained objects are never edited in place.
                if hasattr(trials, "results"):
                    accepted = key, vars(trials.outcome).copy(), trials.results[:]
                return True

            descriptions = [item["description"] for _, key in added
                            for item in json.loads(key)["items"]]
            named = {n for n in trials.nets if any(
                f"[{names[n]}]" in desc for desc in descriptions
            )}
            if named and passes(named):
                added.clear()
            else:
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
                for excluded in chain(trials.nearby_subsets(added),
                                      trials.compact_subsets(named)):
                    if excluded == named:
                        continue
                    try:
                        if passes(excluded) and trials.outcome.stats["nets_changed"]:
                            added.clear()
                            break
                    except (CopperClearanceChange, TopologyChange):
                        continue
            elif trials.outcome.stats.get("native_drc_rejected_nets"):
                from dgloss.certification import CopperClearanceChange, TopologyChange

                withdrawn = set(trials.outcome.stats.get("native_drc_rejected_nets", []))
                last_trial_passed = True
                for net in trials.improved_pad_nets(withdrawn):
                    candidate = withdrawn - {net}
                    if not candidate:
                        continue  # The complete proposal has already failed.
                    try:
                        last_trial_passed = passes(candidate)
                    except (CopperClearanceChange, TopologyChange):
                        last_trial_passed = False
                    if last_trial_passed:
                        withdrawn = set(trials.outcome.stats["native_drc_rejected_nets"])
                if not last_trial_passed and not passes(withdrawn):
                    raise ValueError("KiCad DRC could not reproduce the retained pad corrections")
        if trials is not None:
            trials.outcome.stats["native_drc_comparisons"] = audit
            report = boards[0].with_suffix(".json")
            if not added and report.exists():
                trials.outcome._drc_reference = (_reference_key(cli, boards[0]), report.read_bytes())
        if added:
            _, sample = next(iter(added))
            raise ValueError(
                f"KiCad DRC rejected {sum(added.values())} new or changed findings: "
                + json.loads(sample)["description"]
            )
    return round((perf_counter() - started) * 1000, 1)
