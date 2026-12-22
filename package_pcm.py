#!/usr/bin/env python3
"""Build the standalone KiCad KRT Gloss PCM archive."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile


ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "kicad_krt_gloss"
KRT = ROOT / "KRT"
VERSION = "5.9.2"
KRT_VERSION = (KRT / "VERSION").read_text(encoding="utf-8").strip()
BINARIES = (
    "grid_router-linux-x86_64.so",
    "grid_router-macos-arm64.so",
    "grid_router-macos-x86_64.so",
    "grid_router-windows-x86_64.pyd",
)


def _copytree(source, destination):
    shutil.copytree(source, destination,
                    ignore=shutil.ignore_patterns(
                        "__pycache__", "*.pyc", ".pytest_cache", "target",
                        "grid_router.pyd", "grid_router.so"))


def _download_binaries(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for name in BINARIES:
        url = ("https://github.com/drandyhaas/KiCadRoutingTools/releases/"
               f"download/v{KRT_VERSION}/{name}")
        print("Downloading " + url)
        request = urllib.request.Request(url, headers={"User-Agent": "krg"})
        with urllib.request.urlopen(request, timeout=120) as response:
            with open(destination / name, "wb") as output:
                shutil.copyfileobj(response, output)


def build(output_dir, *, stage_only=False):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / f"KiCadKrtGloss-{VERSION}.zip"
    with tempfile.TemporaryDirectory(prefix="krg-pcm-") as temporary:
        stage = Path(temporary)
        plugins = stage / "plugins"
        plugins.mkdir()
        for name in ("__init__.py", "action_plugin.py", "board_adapter.py", "kicad_bridge.py",
                     "final_drc.py", "drc_environment.py", "drc_groups.py", "retry_gain.py", "retry_render.py", "pad_trials.py", "convergence.py", "guarded_smd.py", "guarded_arcs.py",
                     "final_geometry.py",
                     "drc_witnesses.py", "file_finish.py",
                     "debug_overlay.py", "gloss_visualization.py", "runtime.py", "selection.py",
                     "branch_selection_prototype.py", "branch_scope_list.py", "native_branch_selection.py",
                     "settings_dialog.py", "preferences.py", "progress_dialog.py", "version.py", "icon_24.png", "icon_64.png",
                     "icon_24_dark.png"):
            shutil.copy2(PLUGIN / name, plugins / name)
        dialog_images = plugins / "img_dlg"
        dialog_images.mkdir()
        for name in ("selection_scope_illustration.png",
                     "corridor_illustration.png", "via_illustration.png", "selection_net_illustration.png"):
            shutil.copy2(PLUGIN / "img_dlg" / name, dialog_images / name)
        package_documents = (
            (ROOT / "docs" / "AUTHORS.md", "AUTHORS.md"),
            (ROOT / "LICENSE", "LICENSE"),
            (ROOT / "NOTICE", "NOTICE"),
            (ROOT / "README.md", "README.md"),
        )
        for source, archive_name in package_documents:
            shutil.copy2(source, plugins / archive_name)
        # Preserve the relative links in the public README after installation.
        readme_docs = plugins / "docs"
        readme_docs.mkdir()
        for name in ("AUTHORS.md", "V5.9.md", "V5.8.md", "V5.7.md", "V5.6.md", "V5.5.md", "V5.4.md", "V5.3.md", "ARCHITECTURE.md"):
            shutil.copy2(ROOT / "docs" / name, readme_docs / name)
        reports = readme_docs / "reports"
        (reports / "data").mkdir(parents=True)
        for name in ("V530_2026_12_14.md", "V2_KICAD10.md", "V2_CHART_R2.png", "data/v2_pack0_kicad10.json"):
            shutil.copy2(ROOT / "docs" / "reports" / name, reports / name)
        shutil.copy2(ROOT / "docs" / "PACK0.json", readme_docs / "PACK0.json")
        _copytree(ROOT / "docs" / "assets", readme_docs / "assets")
        _copytree(ROOT / "dgloss", plugins / "dgloss")

        native = plugins / "gloss_core" / "bin"
        native.mkdir(parents=True)
        for name in ("gloss_core-windows-x86_64.pyd", "gloss_core-linux-x86_64.so"):
            shutil.copy2(ROOT / "gloss_core" / "bin" / name, native / name)

        runtime = plugins / "KRT"
        _copytree(KRT / "py_router", runtime / "py_router")
        (runtime / "kicad_routing_plugin").mkdir(parents=True)
        shutil.copy2(KRT / "kicad_routing_plugin" / "__init__.py",
                     runtime / "kicad_routing_plugin" / "__init__.py")
        shutil.copy2(KRT / "kicad_routing_plugin" / "deps_check.py",
                     runtime / "kicad_routing_plugin" / "deps_check.py")
        shutil.copy2(KRT / "kicad_routing_plugin" / "fanout_gui.py",
                     runtime / "kicad_routing_plugin" / "fanout_gui.py")
        shutil.copy2(KRT / "requirements.txt", runtime / "requirements.txt")
        shutil.copy2(KRT / "LICENSE", runtime / "LICENSE")
        shutil.copy2(KRT / "VERSION", runtime / "VERSION")
        _download_binaries(runtime / "rust_router")
        # Le contrôle de compatibilité Rust lit ce fichier depuis __file__.
        shutil.copy2(KRT / "rust_router" / "Cargo.toml",
                     runtime / "rust_router" / "Cargo.toml")
        shutil.copy2(PLUGIN / "isolated_krt.py", plugins / "isolated_krt.py")

        shutil.copy2(PLUGIN / "metadata.json", stage / "metadata.json")
        resources = stage / "resources"
        resources.mkdir()
        shutil.copy2(PLUGIN / "icon_64.png", resources / "icon.png")
        if stage_only:
            # Exercise the exact install layout without creating a ZIP.
            destination = output_dir / "unpacked"
            shutil.copytree(stage, destination)
            return destination
        if archive_path.exists():
            archive_path.unlink()
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=9) as archive:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(stage).as_posix())

    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    with zipfile.ZipFile(archive_path) as archive:
        install_size = sum(item.file_size for item in archive.infolist())
    sidecar = archive_path.with_suffix(".meta.json")
    sidecar.write_text(json.dumps({
        "version": VERSION,
        "krt_version": KRT_VERSION,
        "sha256": digest,
        "download_size": archive_path.stat().st_size,
        "install_size": install_size,
    }, indent=2) + "\n", encoding="utf-8")
    print(archive_path)
    print("sha256=" + digest)
    return archive_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(ROOT / "dist"))
    parser.add_argument("--stage-only", action="store_true",
                        help="Prepare an unpacked installation for testing, without a ZIP")
    args = parser.parse_args()
    build(args.output_dir, stage_only=args.stage_only)
