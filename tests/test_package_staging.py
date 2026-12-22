"""Validate the installation layout without generating a distribution ZIP."""
import json
import runpy
import subprocess
import sys
import package_pcm


def test_staging_preserves_runtime_and_version_contract(tmp_path, monkeypatch):
    def binaries(destination):
        destination.mkdir(parents=True)
        for name in package_pcm.BINARIES:
            (destination / name).write_bytes(b"test binary")

    monkeypatch.setattr(package_pcm, "_download_binaries", binaries)
    staged = package_pcm.build(tmp_path, stage_only=True)
    plugin = staged / "plugins"
    metadata = json.loads((staged / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["versions"][0]["version"] == package_pcm.VERSION
    assert runpy.run_path(str(plugin / "version.py"))["__version__"] == package_pcm.VERSION
    assert not list(tmp_path.rglob("*.zip"))
    assert (plugin / "KRT/VERSION").read_text().strip() == package_pcm.KRT_VERSION
    assert (plugin / "KRT/rust_router/Cargo.toml").read_bytes() == (
        package_pcm.KRT / "rust_router/Cargo.toml").read_bytes()
    for name in ("gloss_core-windows-x86_64.pyd", "gloss_core-linux-x86_64.so"):
        assert (plugin / "gloss_core/bin" / name).read_bytes() == (
            package_pcm.ROOT / "gloss_core/bin" / name).read_bytes()
    assert (plugin / "isolated_krt.py").is_file()
    assert (plugin / "guarded_arcs.py").is_file()
    assert (plugin / "final_geometry.py").is_file()
    assert (plugin / "convergence.py").is_file()
    assert (plugin / "pad_trials.py").is_file()
    assert (plugin / "drc_groups.py").is_file()
    assert (plugin / "drc_environment.py").is_file()
    assert (plugin / "retry_gain.py").is_file()
    assert (plugin / "retry_render.py").is_file()
    import re
    for name in ("README.md", "docs/V5.9.md", "docs/V5.8.md", "docs/V5.7.md", "docs/V5.6.md", "docs/V5.5.md", "docs/V5.4.md", "docs/V5.3.md", "docs/ARCHITECTURE.md"):
        guide = plugin / name
        for link in re.findall(r"\]\(([^ )]+)", guide.read_text(encoding="utf-8")):
            if ":" not in link:
                assert (guide.parent / link.split("#")[0]).exists(), (name, link)
    assert (plugin / "preferences.py").is_file()
    for module in ("arc_fit", "arc_search", "batch_clearance", "zone_windows",
                   "alternatives", "physical", "profiles", "packing", "via_supports",
                   "milp_process", "milp_worker", "tip_support", "via_reduction", "via_nudger", "step_slider", "via_holes"):
        assert (plugin / "dgloss" / (module + ".py")).is_file()
    for name in package_pcm.BINARIES:
        assert (plugin / "KRT/rust_router" / name).is_file()
    assert not (plugin / "KRT/rust_router/grid_router.pyd").exists()
    # KRT 0.23's GUI dependency gate now delegates to this shared module.
    assert (plugin / "KRT/py_router/startup_checks.py").is_file()
    assert (plugin / "KRT/requirements.txt").is_file()
    assert (plugin / "KRT/kicad_routing_plugin/deps_check.py").is_file()
    assert (plugin / "dgloss/krt_api.py").is_file()
    # V5 ships the production centering pass, never its prototypes.
    assert list((plugin / "dgloss").rglob("*centering*")) == [plugin / "dgloss/centering.py"]
    for pattern in ("interpad*", "support_prototype*"):
        assert not list((plugin / "dgloss").rglob(pattern))
    assert not (plugin / "img_dlg/centering_illustration.png").exists()



def test_staged_net_selection_panel_import(tmp_path, monkeypatch):
    """Exercise the dialog's lazy KRT import without an editor or source tree."""
    monkeypatch.setattr(package_pcm, "_download_binaries", lambda destination: destination.mkdir(parents=True))
    plugin = package_pcm.build(tmp_path, stage_only=True) / "plugins"
    # Isolate sys.modules as well as sys.path. Only wx class declarations
    # are stubbed. All KRT Python imports must resolve inside this package.
    probe = """
from pathlib import Path
import runpy, sys, types
root = Path(sys.argv[1])
sys.path.insert(0, str(root))
import isolated_krt
isolated_krt.install(root / 'KRT', root / 'unused.so')
sys.modules['wx'] = types.SimpleNamespace(Panel=object, ScrolledWindow=object,
                                         OK=1, ICON_INFORMATION=2)
api = runpy.run_path(str(root / 'dgloss' / 'krt_api.py'))
panel = api['__getattr__']('NetSelectionPanel')
assert panel.__name__ == 'NetSelectionPanel'
module = sys.modules[isolated_krt.NAMESPACE + '.kicad_routing_plugin.app_nap']
assert Path(module.__file__).resolve() == (
    root / 'KRT' / 'kicad_routing_plugin' / 'app_nap.py').resolve()
"""
    subprocess.run([sys.executable, "-I", "-B", "-c", probe, str(plugin)], check=True)


def test_gloss_only_public_contract():
    import dgloss
    from dgloss.changes import GlossChanges
    assert dgloss.__all__ == ["GlossConfig", "run_final_gloss", "run_post_smooth_gloss"]
    assert not hasattr(dgloss, "run_centering")
    config = dgloss.GlossConfig().as_dict()
    assert "enable_g3_6" not in config
    assert "centering_proximity_mm" not in config
    assert set(GlossChanges().as_dict()) == {"segments", "vias"}
