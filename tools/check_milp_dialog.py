"""Exercise multi-net Gloss through the actual wx dialog on detached copper.

Use KiCad's Python. The two arguments for plugins are the directories
containing their respective __init__.py files. Use a fresh output directory.
"""

import argparse
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback


def run(args, record):
    import pcbnew
    import wx

    from benchmark_pareto import copper_signature

    app = wx.App(False)
    actions, messages, children, sessions = [], [], [], []
    pcbnew.PYTHON_ACTION_PLUGINS.register_action = staticmethod(actions.append)
    wx.MessageBox = lambda text, *a, **k: messages.append(str(text)) or wx.OK
    for folder in (args.legacy, args.plugin):
        if folder is None:
            continue
        folder = folder.resolve(strict=True)
        name = folder.name
        sys.path.insert(0, str(folder.parent))
        pcbnew.LoadPluginModule(str(folder.parent), name, name)
        plugin = sys.modules[name]
        assert Path(plugin.__file__).resolve().parent == folder
        plugin.runtime.configure_krt_runtime()
    record["actions"] = [action.name for action in actions]
    assert len(actions) == 1 + bool(args.legacy)
    action = actions[-1]
    module = sys.modules[action.__class__.__module__]
    bridge = module.KICAD
    source = args.board.resolve(strict=True)
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        item = source.with_suffix(ext)
        if item.is_file():
            shutil.copyfile(item, args.output / item.name)
    copied = args.output / source.name
    board = pcbnew.LoadBoard(str(copied))
    before = args.output / "input_copy.kicad_pcb"
    after = args.output / "applied_copy.kicad_pcb"
    save = pcbnew.PCB_IO_KICAD_SEXPR().SaveBoard
    save(str(before), board)
    bridge.active_board = lambda: board
    bridge.refresh = lambda: None
    for item in board.GetTracks():
        item.SetSelected()
    record["nets"] = len(bridge.selected_net_ids(board))
    assert record["nets"] > 1

    # Preserve the registration order and private engine used by the package.
    engine = name + ".dgloss" if name == "kicad_krt_gloss_v33" else "dgloss"
    ipc = importlib.import_module(engine + ".milp_process")
    launch = ipc.launch
    exchange = ipc.exchange
    progress = importlib.import_module(name + ".progress_dialog").GlossProgressDialog
    modal = progress.ShowModal

    def trace_launch():
        child = launch()
        children.append(child)
        return child

    def trace_exchange(proc, request, size):
        record["requests"] += 1
        if args.interrupt and record["requests"] == 2:
            proc.kill()
        return exchange(proc, request, size)

    def trace_modal(self):
        sessions.append(self.session)
        self.SetTransparent(0)
        return modal(self)

    ipc.launch = trace_launch
    ipc.exchange = trace_exchange
    progress.ShowModal = trace_modal
    module.GlossSettingsDialog.Show = lambda self: True
    action.Run()
    dialog = action._settings_dialog
    assert dialog is not None, messages
    dialog.budget_seconds.SetValue(args.seconds)
    assert dialog.values()["budget_seconds"] == args.seconds
    record["checked"] = len(dialog.scope_net_panel.get_selected_nets())
    assert record["checked"] == record["nets"]
    button = dialog.gloss_button
    event = wx.CommandEvent(wx.EVT_BUTTON.typeId, button.GetId())
    event.SetEventObject(button)
    start = time.perf_counter()
    handled = button.GetEventHandler().ProcessEvent(event)
    assert handled
    record["elapsed"] = time.perf_counter() - start
    app.ProcessPendingEvents()
    assert len(sessions) == 1
    session = sessions[0]
    session._worker.join(5)
    assert not session._worker.is_alive()
    assert session._worker is not threading.current_thread()
    assert not messages, messages
    assert children and all(p.poll() is not None for p in children)
    record["children"] = [p.returncode for p in children]
    _, outcome = session.result()
    record["joint"] = outcome.stats.get("joint")
    record["g5"] = outcome.stats.get("g5_valid")
    record["reason"] = outcome.stats.get("error")
    record["budget"] = args.seconds
    log = dialog.log_value()
    dialog.Destroy()
    app.ProcessPendingEvents()
    save(str(after), board)
    record["before"] = copper_signature(before)
    record["after"] = copper_signature(after)
    if args.interrupt:
        assert record["requests"] == 2 and record["children"][0] != 0
        assert not record["g5"] and record["before"] == record["after"]
        assert "HiGHS" in str(record["reason"]) and "HiGHS" in log
    else:
        assert record["g5"] and not any(record["children"])
        assert "Gloss appliqu" in log and record["before"] != record["after"]
        drc = importlib.import_module(name + ".final_drc")
        record["drc_ms"] = drc.certify(
            copied,
            lambda p: shutil.copyfile(before, p),
            lambda _, p: shutil.copyfile(after, p),
        )
        metrics = importlib.import_module(engine + ".smd_metrics")
        result = metrics.compare(metrics.measure(before), metrics.measure(after))
        for key in ("saved_mm", "bends_removed", "degraded", "lost"):
            record[key] = result[key]
        assert not result["degraded"] and not result["lost"]
    # Continue pumping wx after the search thread and child have exited,
    # including the delayed failure window seen in the Windows reports.
    end = time.perf_counter() + args.observe
    while time.perf_counter() < end:
        app.Yield()
        time.sleep(0.05)
    record["observation_seconds"] = args.observe
    record["passed"] = True


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run this regression check with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("board", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--legacy", type=Path)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--interrupt", action="store_true")
    parser.add_argument("--observe", type=int, default=0)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    record = {"requests": 0, "passed": False}
    try:
        run(args, record)
    except BaseException:
        traceback.print_exc()
    (args.output / "check.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8"
    )
    print(record)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0 if record["passed"] else 1)
