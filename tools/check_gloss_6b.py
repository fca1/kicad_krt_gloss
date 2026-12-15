"""Independently reload all ten boards with original rules and compare pad UUIDs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

import pcbnew
import wx


def groups(path):
    board = pcbnew.LoadBoard(str(path))
    board.BuildConnectivity()
    if list(board.Zones()) and pcbnew.ZONE_FILLER(board).Fill(board.Zones()) is False:
        raise RuntimeError(f"Zone fill failed: {path}")
    board.BuildConnectivity()
    graph = board.GetConnectivity()
    clusters = set()
    for pad in board.GetPads():
        if pad.GetNetCode():
            ids = {p.m_Uuid.AsString() for p in graph.GetConnectedItems(pad)
                   if p.GetClass() == "PAD"}
            ids.add(pad.m_Uuid.AsString())
            clusters.add(tuple(sorted(ids)))
    return dict(pads=len({p for cluster in clusters for p in cluster}),
                groups=len(clusters), missing=graph.GetUnconnectedCount(False),
                fingerprint=hashlib.sha256(json.dumps(sorted(clusters)).encode()).hexdigest())


def check(run, dest):
    rows = json.loads((run / "summary.json").read_bytes())
    if sorted(row["run"] for row in rows) != sorted(
            mode + str(i) for mode in ("python", "rust") for i in range(1, 6)):
        raise ValueError("Incomplete campaign")
    dest.mkdir(parents=True, exist_ok=False)
    source = next((run / "python1/input").glob("*.kicad_pcb"))
    results = {"source": groups(source)}
    for row in rows:
        folder = dest / row["run"]
        folder.mkdir()
        for rule in source.parent.iterdir():
            if rule.suffix in (".kicad_pro", ".kicad_dru"):
                shutil.copyfile(rule, folder / rule.name)
        path = folder / source.name
        shutil.copyfile(run / row["run"] / "candidate.kicad_pcb", path)
        results[row["run"]] = groups(path)
    (dest / "groups.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    print(results["source"], flush=True)
    return all(group == results["source"] for group in results.values())


if __name__ == "__main__":
    app = wx.App(False)
    wx.Log.SetActiveTarget(wx.LogStderr())
    ok = check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    os._exit(0 if ok else 1)
