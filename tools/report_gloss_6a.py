"""Synthèse 6A. Lire uniquement les profils locaux de confiance (format pstats)."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import pstats
import re

from profile_gloss_6a import BOARDS


# Partition des temps propres, jamais des temps cumulés qui se recouvrent.
GROUPS = {
    "6B": "krt_clearance clearance_preparation batch_clearance via_holes krt_sweep",
    "6C": "algorithm route_geometry same_net_index local_candidates local_gloss "
          "corner_reduction reduction_motion segment_sliding step_slider",
    "6D": "via_mobile via_nudger via_supports",
    "6E pads": "pad_terminals sliding_nodes splice_search finish_search",
    "6E conjoint": "profiles alternatives packing",
}


def classify(key):
    path, line, name = key
    name = re.sub(r" at 0x[0-9A-Fa-f]+>", ">", name)
    path = path.replace("\\", "/")
    for marker, group in (("/KRT/", "KRT"), ("/dgloss/", "Gloss"),
                          ("/numpy/", "NumPy"), ("/kicad_krt_gloss/", "Plugin")):
        if marker in path:
            path = marker[1:] + path.rsplit(marker, 1)[1]
            break
    else:
        if "numpy" in name:
            group = "NumPy"
        elif "_thread.lock" in name or "WaitForSingleObject" in name:
            group = "Attentes"
        elif path == "~":
            group = "Natif divers"
        else:
            group = "Autre Python"
            path = path.split("/Lib/")[-1].split("/lib/")[-1]
    lot = "-"
    if group == "Gloss":
        lot = next((k for k, modules in GROUPS.items()
                    if Path(path).stem in modules.split()), "-")
    return group, lot, path, line, name


def summarize(run, out, boards):
    totals = defaultdict(Counter)
    details = []
    callers = []
    for board in boards:
        a, b = [json.loads((run / mode / board / "result.json").read_bytes())
                for mode in ("control", "profile")]
        if not (a["accepted"] and b["accepted"] and a["sha256"] == b["sha256"]
                and a["budget"] == b["budget"] and a["board"] == b["board"]):
            raise ValueError(f"Paire invalide {board}")
        stats = pstats.Stats(str(run / "profile" / board / "engine.prof"))
        groups, lots = Counter(), Counter()
        top = []
        for key, (primitive, calls, own, cumulative, parents) in stats.stats.items():
            label = classify(key)
            if label[-1] in ("early_segment", "connector_clears", "_touches_other_same_net",
                             "_seg_capsule_axis_dist", "pos_key", "_best_chain_replacement",
                             "prepared_pad_distance", "check_net_connectivity", "nudges",
                             "_via_clears_exact", "_via_sweep_clears_exact", "segments_intersect"):
                for parent, (_, count, tt, ct) in parents.items():
                    callers.append((board, *label[2:], *classify(parent)[2:], count, tt, ct))
            if label[0] == "Gloss":
                top.append((own, label[2], label[3], label[4], calls, cumulative))
            groups[label[0]] += own
            lots[label[1]] += own
            # Pondération par le temps témoin de chaque carte, sans supposer
            # que les cartes supportent toutes le même surcoût de profilage.
            scaled = own * a["engine"] / stats.total_tt
            totals[label].update(primitive=primitive, calls=calls, own=own,
                                 cumulative=cumulative, scaled=scaled, boards=1)

        def record(row):
            return {k: row[k] for k in ("engine", "total", "external", "copper_sha256",
                    "via_out", "native_length_mm", "native_ms", "stats", "joint", "excluded")}

        details.append(dict(board=board, inputs=a["sha256"], budget=a["budget"],
                            control=record(a), profile=record(b),
                            same_copper=a["copper_sha256"] == b["copper_sha256"],
                            own_by_group=groups, own_by_lot=lots,
                            smd={k: a["geometry"][k] for k in ("degraded", "lost", "improved")},
                            output=a["geometry"]["output"], calls=stats.total_calls,
                            top_gloss=[dict(file=f, line=l, function=n, calls=c, own_s=t,
                                            cumulative_s=ct)
                                       for t, f, l, n, c, ct in sorted(top, reverse=True)[:10]]))
    out.mkdir(parents=True, exist_ok=True)
    (out / "lot6a_cartes.json").write_text(json.dumps(details, indent=2, ensure_ascii=False),
                                             encoding="utf8")
    with (out / "lot6a_fonctions.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["origine", "lot", "fichier", "ligne", "fonction", "cartes",
                         "appels", "primitifs", "propre_s", "cumule_s", "pondere_s"])
        for key, row in sorted(totals.items(), key=lambda pair: -pair[1]["own"]):
            writer.writerow([*key, row["boards"], row["calls"], row["primitive"],
                             *(f"{row[k]:.9f}" for k in ("own", "cumulative", "scaled"))])
    with (out / "lot6a_appels.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["carte", "fichier", "ligne", "fonction", "appelant_fichier",
                         "appelant_ligne", "appelant", "appels", "propre_s", "cumule_s"])
        for *fields, tt, ct in sorted(callers, key=lambda row: -row[-1]):
            writer.writerow([*fields, f"{tt:.9f}", f"{ct:.9f}"])
    return details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    rows = summarize(args.run, args.out, BOARDS)
    for row in rows:
        print(row["board"], round(row["control"]["engine"], 3),
              round(row["profile"]["engine"], 3), row["same_copper"])
    if any(not row["same_copper"] or row[mode]["stats"]["search_ms"] >=
           row["budget"] * 1000 or row[mode]["joint"].get("incomplete")
           for row in rows for mode in ("control", "profile")):
        raise SystemExit("Vérifier la convergence et les empreintes avant interprétation.")
