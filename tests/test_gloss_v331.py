"""Regression tests for consecutive SWIG actions, independent of a running editor."""
from collections import Counter
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

import gloss  # initialise the isolated KRT runtime
from dgloss.krt_api import Segment
from dgloss.transaction import GlossOutcome
from kicad_krt_gloss import board_adapter as adapter
from kicad_krt_gloss.branch_selection_prototype import activate, BranchMemory, Branch


@pytest.fixture
def native(monkeypatch):
    # Execute the real registered Run/BranchDialog methods without a wx event loop.
    wx = NS(MessageBox=Mock(), OK=1, ICON_INFORMATION=2, ICON_WARNING=4)
    monkeypatch.setitem(sys.modules, "wx", wx)
    monkeypatch.setitem(sys.modules, "pcbnew", NS(ActionPlugin=object))
    monkeypatch.setitem(sys.modules, "kicad_krt_gloss.settings_dialog",
                        NS(GlossSettingsDialog=object, DEFAULTS={}))
    monkeypatch.delenv("KRG_IPC", raising=False)
    spec = importlib.util.spec_from_file_location(
        "kicad_krt_gloss._test_action", Path(adapter.__file__).with_name("action_plugin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    board = object()
    module.KICAD = Mock()
    module.KICAD.active_board.return_value = board
    module.KICAD.selected_net_ids.return_value = [1]
    restore = activate(module)
    try:
        action = module.KiCadKrtGlossPlugin()
        dialog = action._settings_dialog = object.__new__(module.GlossSettingsDialog)
        dialog._branch_board = board
        dialog._branch_memory = BranchMemory()
        dialog._eb_enabled = lambda: True
        dialog.IsShown = lambda: True
        dialog.Raise = Mock()
        dialog.gloss_running = False
        dialog._capture_branches = Mock(return_value=True)
        dialog._show_action_tab = Mock()
        dialog._on_gloss = Mock()
        dialog.scope_status = Mock()
        dialog.append_log = Mock()
        yield module, action, dialog
    finally:
        restore()


def test_open_dialog_reimports_every_toolbar_selection(native):
    module, action, dialog = native
    action.Run()
    module.KICAD.selected_net_ids.return_value = [2]
    action.Run()
    assert dialog._capture_branches.call_count == dialog._on_gloss.call_count == 2
    dialog._capture_branches.assert_called_with(add=False)


@pytest.mark.parametrize("ids,busy,captures", [([], False, 0), ([1], True, 0),
                                               ([1, 2], False, 1)])
def test_no_implicit_run_for_empty_multiple_or_busy(native, ids, busy, captures):
    module, action, dialog = native
    module.KICAD.selected_net_ids.return_value = ids
    dialog.gloss_running = busy
    action.Run()
    assert dialog._capture_branches.call_count == captures
    dialog._on_gloss.assert_not_called()


def test_import_failure_never_runs_the_old_selection(native):
    module, action, dialog = native
    dialog._capture_branches.return_value = False
    dialog.scope_net_panel = Mock()
    action.Run()
    dialog._on_gloss.assert_not_called()


def test_whole_board_only_when_every_eligible_net_is_unrestricted(native):
    module, action, dialog = native
    data = NS(nets={1: NS(name="a"), 2: NS(name="b")}, segments=[NS(net_id=1), NS(net_id=2)])
    board = dialog._branch_board
    action._prepare_selection = lambda *_: (data, [data.segments[0]])
    action._modifiable_net_rows = lambda *_: [("a", 1), ("b", 2)]
    prepare = lambda names: action._prepare_checked_nets(board, dialog, names)
    assert prepare(["a", "b"]) == ((data, []), [1, 2])
    assert prepare(["a"]) == ((data, [data.segments[0]]), [1])
    dialog._branch_memory.by_net["a"] = [Branch(frozenset({"gone"}))]
    module.KICAD.branch_track_index.return_value = {}
    dialog._preview_branches = Mock()
    assert prepare(["a", "b"]) == (None, [])
    dialog._preview_branches.assert_called_once()


def test_delta_compares_integer_geometry_with_multiplicity():
    old = Segment(0, 0, 1, 0, .2, "F.Cu", 1)
    reverse = Segment(1.0000001, 0, 0, 0, .2, "F.Cu", 1)
    outcome = GlossOutcome(input_strip_segments=[old, old])
    delta = lambda *tracks: adapter._copper_delta([dict(new_segments=tracks)], outcome)
    assert not delta(reverse)
    assert delta(reverse, reverse) == {adapter._segment_key(old): 1}
    reverse.start_x = 1.000001
    assert len(delta(reverse)) == 2


def test_via_motion_is_verified_even_with_unchanged_tracks():
    def via(x):
        return NS(x=x, y=0, size=.5, drill=.2, net_id=1, layers=["F.Cu", "B.Cu"])
    outcome = GlossOutcome(changes={"vias": [{"old": via(1), "new": via(2)}]})
    assert adapter._copper_delta([], outcome) == {
        adapter._krt_via_key(via(1)): -1, adapter._krt_via_key(via(2)): 1}


def test_readback_detects_one_missing_duplicate(monkeypatch):
    pcb = NS(PCB_TRACE_T=1, PCB_VIA_T=2)
    item = NS(Type=lambda: 1)
    board = NS(GetTracks=lambda: [item])
    monkeypatch.setattr(adapter, "_native_segment_key", lambda *_: "track")
    adapter._verify_copper(board, pcb, Counter(track=1))
    with pytest.raises(RuntimeError, match="cuivre relu"):
        adapter._verify_copper(board, pcb, Counter(track=2))


@pytest.mark.parametrize("rejected", [True, False])
@pytest.mark.parametrize("from_dialog", [True, False])
def test_unchanged_preserves_previous_overlay(native, rejected, from_dialog):
    module, action, dialog = native
    append_log = dialog.append_log if from_dialog else None
    action._unchanged(append_log, "status", rejected=rejected)
    module.KICAD.clear_overlay.assert_not_called()
    module.KICAD.apply_outcome.assert_not_called()
    if rejected and not from_dialog:
        assert module.wx.MessageBox.call_args.args[2] == 5
    else:
        module.wx.MessageBox.assert_not_called()


def test_dialog_dispatch_brackets_one_change_in_native_action(native):
    module, action, dialog = native
    action.name = "Gloss"
    item, frame = Mock(), Mock()
    item.GetSubMenu.return_value = None
    item.GetItemLabelText.return_value = action.name
    item.GetId.return_value = 47
    bar = frame.GetMenuBar.return_value
    bar.GetMenuCount.return_value = 1
    bar.GetMenu.return_value.GetMenuItems.return_value = [item]
    module.wx.GetTopLevelWindows = lambda: [frame]
    events = []

    def command(key):
        assert key == 47
        events.append("before")
        action.Run()
        events.append("after")

    def change(board):
        assert board is module.KICAD.active_board.return_value
        events.append("apply")
        return True

    frame.ProcessCommand.side_effect = command
    assert action._dispatch_gloss(change, dialog.append_log)
    assert events == ["before", "apply", "after"]
    assert action._pending_gloss is None
    dialog._capture_branches.assert_not_called()
    # A missing menu or a command consumed by the editor must never fall
    # back to changing the board outside KiCad's undo bookkeeping.
    frame.ProcessCommand.side_effect = None
    assert not action._dispatch_gloss(change, dialog.append_log)
    assert action._pending_gloss is None
    module.wx.GetTopLevelWindows = lambda: []
    assert not action._dispatch_gloss(change, dialog.append_log)
    assert events == ["before", "apply", "after"]


def test_toolbar_with_dialog_does_not_dispatch_twice(native):
    module, action, dialog = native
    change = Mock(return_value=True)
    dialog._on_gloss.side_effect = lambda _: action._dispatch_gloss(change, dialog.append_log)
    action.Run()
    change.assert_called_once_with(module.KICAD.active_board.return_value)
    assert not action._inside_toolbar
