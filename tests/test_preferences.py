import json

import pytest

from kicad_krt_gloss import preferences


DEFAULTS = dict(center_tracks=False, intra_component_only=True, move_vias=True, grid_step=0.1, protect_diff_pairs=True,
                budget_seconds=20.0, g4_min_gain_percent=10, stay_in_corridor=False,
                selection_uses_elementary_branches=True, repeat_until_stable=True)


def test_dialog_options_round_trip_without_board_state(tmp_path):
    path = tmp_path / "profile" / "gloss.json"
    assert preferences.load(path, DEFAULTS) == DEFAULTS
    assert not path.exists()
    values = {k: not v for k, v in DEFAULTS.items() if isinstance(v, bool)}
    values.update(grid_step=2.0, budget_seconds=240.0, g4_min_gain_percent=40)
    preferences.save(path, dict(values, log="private", nets=["N"]), DEFAULTS)
    assert json.loads(path.read_text()) == values
    assert preferences.load(path, DEFAULTS) == values
    preferences.save(path, DEFAULTS, DEFAULTS)
    assert preferences.load(path, DEFAULTS) == DEFAULTS


@pytest.mark.parametrize("data", ["{", "null", "[]", "false", '{"center_tracks":"false"}'])
def test_invalid_profile_keeps_defaults(tmp_path, data):
    path = tmp_path / "gloss.json"
    path.write_text(data)
    assert preferences.load(path, DEFAULTS) == DEFAULTS


def test_bad_fields_do_not_discard_valid_choices():
    data = dict(center_tracks=1, grid_step=float("nan"), g4_min_gain_percent=2.5,
                budget_seconds=9, move_vias=False)
    assert preferences.validated(data, DEFAULTS) == dict(DEFAULTS, move_vias=False)
    assert preferences.BUDGET == dict(min=10, max=240)


def test_failed_replace_preserves_profile(tmp_path, monkeypatch):
    path = tmp_path / "gloss.json"
    preferences.save(path, DEFAULTS, DEFAULTS)

    def fail(*args):
        raise PermissionError()

    monkeypatch.setattr(preferences.os, "replace", fail)
    with pytest.raises(PermissionError):
        preferences.save(path, {"move_vias": False}, DEFAULTS)
    assert list(tmp_path.iterdir()) == [path]
    assert preferences.load(path, DEFAULTS) == DEFAULTS

def test_old_profile_keeps_intra_component_mode_until_explicitly_changed(tmp_path):
    path = tmp_path / "gloss.json"
    path.write_text('{"center_tracks": true}')
    values = preferences.load(path, DEFAULTS)
    assert values["center_tracks"] and values["intra_component_only"]
    preferences.save(path, dict(values, intra_component_only=False), DEFAULTS)
    assert not preferences.load(path, DEFAULTS)["intra_component_only"]
