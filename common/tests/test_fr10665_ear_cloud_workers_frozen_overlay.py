"""FR #10665: frozen ear overlays InstallRoot scripts/ear_cloud_workers.py.

Flamingo seats-off hotpatches copied tip ear_cloud_workers beside an older
frozen bob-ear.exe, but FROZEN_SCRIPT_OVERLAY only listed bobreport,
opencode_fuel, and startworker — the embed kept starting cloud seats until
rebuild. Allowlist ear_cloud_workers (marker cloud_seats_suppressed_detail)
so git_ff / robocopy hotpatch wins without provenance-gating the module.
"""
from __future__ import annotations

import importlib
import sys
import textwrap
from pathlib import Path

import irc_agent
from repo_layout import ROOT

AGENT = ROOT / "common" / "scripts" / "irc_agent.py"
ECW = ROOT / "common" / "scripts" / "ear_cloud_workers.py"


def test_fr10665_ear_cloud_workers_in_frozen_script_overlay():
    assert "ear_cloud_workers" in irc_agent.FROZEN_SCRIPT_OVERLAY
    assert "ear_cloud_workers.py" not in irc_agent.EAR_RUNTIME_DISK_SCRIPTS


def test_fr10665_ear_cloud_workers_overlay_marker_on_tip():
    src = AGENT.read_text(encoding="utf-8")
    assert "EAR_CLOUD_WORKERS_OVERLAY_MARKER" in src
    assert irc_agent.EAR_CLOUD_WORKERS_OVERLAY_MARKER == "cloud_seats_suppressed_detail"
    tip = ECW.read_text(encoding="utf-8")
    assert "cloud_seats_suppressed_detail" in tip


def test_fr10665_frozen_overlay_loads_disk_ear_cloud_workers(tmp_path: Path, monkeypatch):
    """Disk tip ear_cloud_workers with suppress detail wins over an old embed."""
    install = tmp_path / "bob"
    scripts = install / "scripts"
    scripts.mkdir(parents=True)
    mei = tmp_path / "_MEI"
    mei.mkdir()
    exe = scripts / "bob-ear.exe"
    exe.write_bytes(b"MZ")

    (mei / "ear_cloud_workers.py").write_text(
        textwrap.dedent(
            """
            def cloud_seats_suppressed_detail(install_root, env=None, registry=None):
                return "", ""

            def start_from_ear(ear):
                raise AssertionError("old embed must not run")
            """
        ).lstrip(),
        encoding="utf-8",
    )
    (scripts / "ear_cloud_workers.py").write_text(
        textwrap.dedent(
            """
            def cloud_seats_suppressed_detail(install_root, env=None, registry=None):
                return "cloud_disabled", "process"

            def cloud_seats_suppressed(install_root, env=None):
                return cloud_seats_suppressed_detail(install_root, env)[0]

            def start_from_ear(ear):
                pass
            """
        ).lstrip(),
        encoding="utf-8",
    )
    (scripts / "bobreport.py").write_text(
        "def opencode_install_root(*a, **k):\n    return None\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("BOB_INSTALL_ROOT", str(install))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(mei), raising=False)
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)

    sys.modules.pop("ear_cloud_workers", None)
    sys.meta_path[:] = [
        f for f in sys.meta_path if not isinstance(f, irc_agent._InstallScriptOverlay)
    ]
    monkeypatch.setattr(
        sys,
        "path",
        [str(mei)] + [p for p in sys.path if "bobiverse" not in p.replace("\\", "/").lower()],
    )

    got = irc_agent.prefer_install_scripts_path(
        env={"BOB_INSTALL_ROOT": str(install)},
        frozen=True,
        executable=exe,
        path_list=None,
    )
    assert got is not None
    ecw = importlib.import_module("ear_cloud_workers")
    reason, _src = ecw.cloud_seats_suppressed_detail(install, {})
    assert reason == "cloud_disabled"
    assert ecw.__file__ and str(scripts) in str(Path(ecw.__file__).resolve())


def test_fr10665_old_disk_ear_cloud_workers_without_marker_not_overlaid(tmp_path: Path):
    install = tmp_path / "bob"
    scripts = install / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "bobreport.py").write_text(
        "def opencode_install_root(*a, **k):\n    return None\n",
        encoding="utf-8",
    )
    (scripts / "ear_cloud_workers.py").write_text(
        "def cloud_seats_suppressed(install_root, env=None):\n    return ''\n",
        encoding="utf-8",
    )
    finder = irc_agent._InstallScriptOverlay(scripts)
    assert finder.find_spec("ear_cloud_workers", None) is None