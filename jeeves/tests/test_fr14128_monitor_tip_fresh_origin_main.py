# -*- coding: utf-8 -*-
"""FR #14128: tip-fresh vs origin/main; install_provenance_lag sees composed jeeves."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

INVOKE = REPO / "jeeves" / "scripts" / "Invoke-JeevesMonitorCheck.ps1"
MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import install_provenance_lag as ipl  # noqa: E402
import monitor_tip_sync as mts  # noqa: E402

_GIT = pytest.mark.skipif(not shutil.which("git"), reason="needs git")


def test_fr14128_invoke_uses_origin_main_blob_tip_fresh():
    text = INVOKE.read_text(encoding="utf-8-sig")
    assert "14128" in text or "origin/main" in text
    assert "Resolve-BobiverseGitRepo" in text
    assert "Test-BobMonitorProbeBlobMatch" in text
    assert "hash-object" in text
    assert "rev-parse" in text
    assert "idle_seats.py" in text
    assert "LastWriteTimeUtc" not in text.split("Test-BobMonitorTipFresh")[1].split("function")[0]


def test_fr14128_invoke_sets_jeeves_install_root_for_python():
    tail = INVOKE.read_text(encoding="utf-8-sig").split("& $python @argv", 1)[0]
    assert "JEEVES_INSTALL_ROOT" in tail
    assert "$here" in tail


@_GIT
def test_monitor_tip_sync_matches_repo_tree(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_MONITOR_TIP_FRESH_SKIP_FETCH", "1")
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_SKIP_FETCH", "1")
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(REPO))
    install = tmp_path / "flat"
    src = REPO / "jeeves" / "tools" / "monitor"
    for name in mts.MONITOR_PROBE_FILES:
        dest = install / "tools" / "monitor" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / name, dest)
    mm, reason = mts.monitor_probe_mismatches(install, REPO, fetch=False)
    assert reason is None
    assert mm == []


@_GIT
def test_monitor_tip_sync_detects_stale_probe(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_MONITOR_TIP_FRESH_SKIP_FETCH", "1")
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(REPO))
    install = tmp_path / "flat"
    for name in mts.MONITOR_PROBE_FILES:
        dest = install / "tools" / "monitor" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / "jeeves" / "tools" / "monitor" / name, dest)
    stale = install / "tools" / "monitor" / "idle_seats.py"
    stale.write_text(stale.read_text(encoding="utf-8") + "\n# stale\n", encoding="utf-8")
    mm, _ = mts.monitor_probe_mismatches(install, REPO, fetch=False)
    assert "idle_seats.py" in mm


@_GIT
def test_install_provenance_lag_monitor_behind_on_composed_jeeves(
    tmp_path: Path, monkeypatch
):
    jeeves = tmp_path / "j"
    jeeves.mkdir()
    (jeeves / "jeeves.exe").write_bytes(b"MZ")
    for name in mts.MONITOR_PROBE_FILES:
        dest = jeeves / "tools" / "monitor" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / "jeeves" / "tools" / "monitor" / name, dest)
    stale = jeeves / "tools" / "monitor" / "intervene_assign.py"
    stale.write_text(stale.read_text(encoding="utf-8") + "\n# lag\n", encoding="utf-8")
    monkeypatch.delenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", raising=False)
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(tmp_path / "nobob"))
    monkeypatch.setenv("JEEVES_INSTALL_ROOT", str(jeeves))
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_SKIP_FETCH", "1")
    monkeypatch.setenv("BOB_MONITOR_TIP_FRESH_SKIP_FETCH", "1")
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_ALLOW_EPHEMERAL", "1")
    payload, code = ipl.check(None)
    assert code == 1
    assert payload.get("behind_n", 0) > ipl.lag_threshold()