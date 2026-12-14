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


def finding_deltas(boards, before, after):
    """KiCad rounds width and length in reports. Recheck a retained UUID
    when its actual board record changes even if the labels are identical.
    """
    lost, added = before - after, after - before
    shared = {}
    for key, count in (before & after).items():
        if key[0] != "violations" or '"track_width"' not in key[1]:
            continue
        row = json.loads(key[1])
        if row.get("type") == "track_width":
            for item in row["items"]:
                if item.get("uuid"):
                    shared.setdefault(item["uuid"], set()).add(key)
    if shared:
        old, new = (fixed_records(path, set(shared)) for path in boards)
        changed = {key for uid, keys in shared.items()
                   if uid not in old or old[uid] != new.get(uid) for key in keys}
        for key in changed:
            lost[key] = before[key]
            added[key] = after[key]
    return lost, added


def _width_runs(board_path, rows):
    """Prove the identity of simple under-width runs on a detached KiCad board.

    Only the global minimum is position independent. Do not equate local,
    class-specific or maximum-width findings by a textual similarity.
    """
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
    return _anchored_runs(edges)


def _anchored_runs(edges):
    """Match only unbranched intervals, never a net-wide error budget."""
    by_point = {}
    for uid, (rule, a, b, _, _) in edges.items():
        for point in (a, b):
            by_point.setdefault((rule, point), []).append(uid)
    runs = {}
    seen = set()
    for (rule, start), incident in sorted(by_point.items()):
        if len(incident) != 1 or incident[0] in seen:
            continue
        uid = incident[0]
        point = start
        path, legs, keys = [], [], []
        members, overlaps = set(), set()
        while True:
            if uid in seen:
                return {}
            seen.add(uid)
            members.add(uid)
            _, a, b, contacts, key = edges[uid]
            end = b if point == a else a
            neighbors = set(by_point[rule, point] + by_point[rule, end]) - {uid}
            if not neighbors.issubset(contacts):
                return {}
            # Short steps can overlap other steps of the same chain.
            # An attachment to another chain is never an internal overlap.
            overlaps.update((contacts & edges.keys()) - neighbors)
            external = contacts - edges.keys()
            # Any intermediate attachment would split the electrical run.
            # Its length could grow while another section gets shorter.
            if external and point != start and len(by_point[rule, end]) != 1:
                return {}
            direction = tuple((y > x) - (y < x) for x, y in zip(point, end))
            legs.append((direction, tuple(sorted(external))))
            path.append((point, end))
            keys.append(key)
            onward = by_point[rule, end]
            if len(onward) == 1:
                if overlaps <= members:
                    signature = tuple(legs)
                    directions = frozenset(d for d, _ in legs)
                    # A monotone staircase may be compressed between the
                    # same end contacts and tangents. No fold, branch or
                    # change of direction family is covered by this proof.
                    if all(x*u + y*v >= 0 for x, y in directions for u, v in directions):
                        signature = (legs[0], directions, legs[-1])
                    elif overlaps:
                        break
                    runs[rule, start, end, signature] = path, keys, bool(overlaps)
                break
            if len(onward) != 2:
                return {}
            point, uid = end, next(other for other in onward if other != uid)
    return runs


def _match_width(boards, candidates, added):
    try:
        from dgloss.finish_geometry import grows_octilinear
        old, new = [_width_runs(board, rows) for board, rows in zip(boards, candidates)]
    except (ImportError, AttributeError, RuntimeError, OSError):
        # A missing native reader is never evidence of equivalence.
        return added
    result = added.copy()
    for identity, run in new.items():
        if identity not in old:
            continue
        path, keys, *overlap = run
        prior = old[identity][0]
        if any(overlap) or len(path) > len(prior):
            continue
        # A fixed bend remains an anchor even when earlier steps merged.
        # Neither the violation count nor the exact under-width length
        # may grow on any span between consecutive fixed anchors.
        stops = {b: i for i, (_, b) in enumerate(prior, 1)}
        left = right = 0
        for j, (_, end) in enumerate(path, 1):
            if end not in stops:
                continue
            i = stops[end]
            if (i - left < j - right or
                    grows_octilinear(prior[left:i], path[right:j])):
                break
            left, right = i, j
        else:
            if left == len(prior) and right == len(path):
                result.subtract(keys)
    return +result


def _global_width(row):
    items = row.get("items", ())
    return (row.get("type") == "track_width" and len(items) == 1
            and items[0].get("uuid")
            and re.fullmatch(r"Track width \(board setup constraints min width "
                             r"[0-9]+[.][0-9]+ mm; actual [0-9]+[.][0-9]+ mm\)", row.get("description", "")))


def residual(cli, boards, reports, strict):
    """Consume matched before/after witnesses once, preserving multiplicity."""
    from .final_drc import finding_key

    candidates = []
    widths = []
    for report, delta in zip(reports, strict):
        rows = []
        width_rows = []
        remaining = delta.copy()
        for section in ("violations", "unconnected_items"):
            for row in report[section]:
                is_width = section == "violations" and _global_width(row)
                if not is_width and row["type"] not in ("silk_overlap", "unconnected_items"):
                    continue
                key = finding_key(section, row)
                if remaining[key]:
                    remaining[key] -= 1
                    (width_rows if is_width else rows).append((key, row))
        candidates.append(rows)
        widths.append(width_rows)
    added = _match_width(boards, widths, strict[1]) if all(widths) else strict[1]
    if not all(candidates):
        return added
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
    result = added.copy()
    for key, row in candidates[1]:
        witness = identity(row)
        if witness and old[witness]:
            old[witness] -= 1
            result[key] -= 1
    return +result
