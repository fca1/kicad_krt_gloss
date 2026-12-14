import subprocess

import pytest

from kicad_krt_gloss.final_drc import run_drc


@pytest.mark.parametrize("windows", [True, False])
def test_drc_console_flags_preserve_diagnostics(monkeypatch, tmp_path, windows):
    flag = 0x08000000
    if windows:
        monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", flag, raising=False)
    else:
        monkeypatch.delattr(subprocess, "CREATE_NO_WINDOW", raising=False)

    def fail(command, *, creationflags, capture_output, check):
        assert creationflags == (flag if windows else 0)
        assert capture_output and check
        assert command[:3] == ["kicad-cli", "pcb", "drc"]
        raise subprocess.CalledProcessError(1, command, stderr=b"DRC failed")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError) as error:
        run_drc("kicad-cli", tmp_path / "board.kicad_pcb")
    assert error.value.stderr == b"DRC failed"
