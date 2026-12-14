"""Owner balancing and cleanup without starting a second wx event loop."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize("failure", [False, True])
def test_busy_phases_balance_even_with_an_outer_cursor(failure):
    source = Path(__file__).parents[1] / "kicad_krt_gloss" / "settings_dialog.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    methods = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
               and n.name in {"set_gloss_phase", "_on_gloss"}]
    levels = ["editor"]
    wx = SimpleNamespace(BeginBusyCursor=lambda: levels.append("Gloss"),
                         EndBusyCursor=levels.pop)
    ns = {"wx": wx}
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(source), "exec"), ns)
    dialog = Mock()
    dialog.gloss_running = dialog._owns_busy_cursor = False
    dialog.set_gloss_phase = ns["set_gloss_phase"].__get__(dialog)
    dialog.scope_net_panel.get_selected_nets.return_value = ["A", "B"]

    def calculate(*args):
        assert dialog.gloss_running and levels == ["editor", "Gloss"]
        dialog.gloss_button.Update.assert_called_once()
        dialog.set_gloss_phase(None)
        assert levels == ["editor"]
        dialog.set_gloss_phase("Validation DRC en cours…")
        dialog.set_gloss_phase("Application du cuivre…")
        assert levels == ["editor", "Gloss"]
        if failure:
            raise RuntimeError("interrupted")

    dialog._on_gloss_callback = calculate
    if failure:
        with pytest.raises(RuntimeError, match="interrupted"):
            ns["_on_gloss"](dialog, None)
    else:
        ns["_on_gloss"](dialog, None)
    assert levels == ["editor"]
    assert not dialog.gloss_running
    dialog.gloss_button.SetLabel.assert_called_with("Gloss")
    dialog.gloss_button.Enable.assert_called_once_with(True)
