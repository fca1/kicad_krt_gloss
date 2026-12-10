"""Identify the same physical KiCad finding when the numerical witness changes."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from .kicad_bridge import native_islands


def fixed_records(board, ids):
    """Fingerprint the entire owning board record, including footprint placement."""
    text = board.read_text(encoding="utf-8")
    result = {}
    depth = 0
    for token in re.finditer(r'"(?:\\.|[^"\\])*"|\(|\)', text):
        if token[0] == "(":
            if depth == 1:
                start = token.start()
            depth += 1
        elif token[0] == ")":
            depth -= 1
            if depth == 1:
                block = text[start:token.end()]
                for uid in ids.intersection(re.findall(r'\((?:uuid|tstamp)\s+"?([\w-]+)"?\)', block)):
                    kind = block[1:].split(None, 1)[0]
                    result[uid] = kind, hashlib.sha256(block.encode()).digest()
    return result


def residual(cli, boards, reports, strict):
    """Consume matched before/after witnesses once, preserving multiplicity."""
    from .final_drc import finding_key

    candidates = []
    for report, delta in zip(reports, strict):
        rows = []
        remaining = delta.copy()
        for section in ("violations", "unconnected_items"):
            for row in report[section]:
                if row["type"] not in ("silk_overlap", "unconnected_items"):
                    continue
                key = finding_key(section, row)
                if remaining[key]:
                    remaining[key] -= 1
                    rows.append((key, row))
        candidates.append(rows)
    if not all(candidates):
        return strict[1]
    ids = {i["uuid"] for rows in candidates for _, r in rows for i in r["items"]}
    original, proposed = [fixed_records(b, ids) for b in boards]
    fixed = {u: val[0] for u, val in original.items() if proposed.get(u) == val}
    gap_ids = {i["uuid"] for rows in candidates for _, r in rows
               if r["type"] == "unconnected_items" for i in r["items"] if i["uuid"] in fixed}
    left, right = native_islands(cli, boards, gap_ids)
    stable = {u: group for u, group in left.items() if right.get(u) == group}

    def identity(row):
        items = row["items"]
        uids = [item["uuid"] for item in items]
        if len(items) != 2 or not all(u in fixed for u in uids):
            return None
        meta = {k: v for k, v in row.items() if k != "items"}
        if row["type"] == "unconnected_items" and all(u in stable for u in uids):
            ends = [stable[u] for u in uids]
            if ends[0] == ends[1]:
                return None
        elif row["type"] == "silk_overlap" and all(
            fixed[u] in ("footprint", "gr_text", "gr_line", "gr_rect", "gr_arc",
                         "gr_circle", "gr_poly") for u in uids
        ):
            # Identical fixed geometry, same pair, same rule and threshold.
            meta["description"] = re.sub(r"; actual [0-9.]+ mm\)$", ")", meta["description"])
            ends = items
        else:
            return None
        return json.dumps([meta, sorted(ends, key=lambda x: json.dumps(x, sort_keys=True))], sort_keys=True)

    old = Counter(identity(row) for _, row in candidates[0])
    result = strict[1].copy()
    for key, row in candidates[1]:
        witness = identity(row)
        if witness and old[witness]:
            old[witness] -= 1
            result[key] -= 1
    return +result
