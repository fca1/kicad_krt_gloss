"""Regression for a Windows import crash that depends on DLL placement."""
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest


def test_windows_python_import_uses_local_thunk():
    # A successful import alone can mask the old REL32 overflow when ASLR
    # happens to put python311.dll close enough. Inspect the shipped PE too.
    exe = shutil.which("objdump")
    if not exe:
        pytest.skip("GNU objdump required for the Windows link check")
    dll = Path(__file__).resolve().parents[1] / "gloss_core/bin/gloss_core-windows-x86_64.pyd"

    def dump(flag):
        return subprocess.check_output([exe, flag, str(dll)], env=dict(os.environ, LC_ALL="C"),
                                       text=True, errors="replace")

    headers = dump("-p")
    assert re.search(r"DLL Name:\s+python3\.dll", headers, re.I)
    assert not re.search(rb"__fu\d+_PyModule_Create2\x00", dll.read_bytes())
    # GNU objdump versions without IAT addresses in their import list can
    # still detect the old MinGW pseudo-relocation above.
    slot = re.search(r"^\s*([0-9a-f]+)\s+<none>\s+\w+\s+PyModule_Create2\b", headers, re.M)
    if slot:
        base = int(re.search(r"ImageBase\s+([0-9a-f]+)", headers)[1], 16)
        target = base + int(slot[1], 16)
        calls = dump("-d")
        assert re.search(rf"\b(?:jmp|call)\s+\*.*#\s+0x{target:x}\b", calls)
