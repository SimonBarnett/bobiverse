"""FR #10671: Sync compose must not robocopy over operator-pinned bob-ear.exe."""
from __future__ import annotations

from pathlib import Path

import pytest

from repo_layout import ROOT

import bob_ear_install_guard as guard

SYNC = ROOT / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
INSTALL_EXE = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_sync_scripts_robocopy_excludes_bob_ear_under_guard():
    text = SYNC.read_text(encoding="utf-8")
    assert "Get-BobiverseBobEarInstallRefused" in text
    assert "sync-skip-bob-ear-compose" in text
    assert "FR #10671" in text
    assert "/XF" in text
    assert "bob-ear.exe" in text
    idx = text.index("sync-skip-bob-ear-compose")
    window = text[max(0, idx - 400) : idx + 200]
    assert "provenance.txt" in window


def test_common_exports_bob_ear_install_refused_helper():
    text = COMMON.read_text(encoding="utf-8-sig")
    assert "function Get-BobiverseBobEarInstallRefused" in text
    assert "ear-pin.marker" in text
    assert "autoupdate.disabled" in text
    assert "FR #10671" in text


def test_sync_full_skip_still_uses_no_update_reason_only():
    """Pin-only machines still compose other scripts; full sync skip is not expanded to ear-pin."""
    sync_text = SYNC.read_text(encoding="utf-8")
    assert "$noUpdateReason = Get-BobiverseNoUpdateReason -InstallRoot $InstallRoot" in sync_text
    common = COMMON.read_text(encoding="utf-8-sig")
    idx = common.index("function Get-BobiverseNoUpdateReason")
    nxt = common.find("\nfunction ", idx + 40)
    no_update_body = common[idx : nxt if nxt > 0 else idx + 2500]
    assert "ear-pin.marker" not in no_update_body


def test_install_bob_ear_uses_bob_ear_install_refused():
    text = INSTALL_EXE.read_text(encoding="utf-8-sig")
    assert "Get-BobiverseBobEarInstallRefused -InstallRoot $InstallRoot" in text


def test_bob_ear_install_guard_refuses_autoupdate_disabled(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOBIVERSE_NO_UPDATE", raising=False)
    install = tmp_path / "bob"
    flag = install / "config" / "autoupdate.disabled"
    flag.parent.mkdir(parents=True)
    flag.write_text("", encoding="utf-8")
    assert guard.bob_ear_install_refused(install) == "config\\autoupdate.disabled present"


def test_bob_ear_install_guard_refuses_ear_pin_marker(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOBIVERSE_NO_UPDATE", raising=False)
    install = tmp_path / "bob"
    pin = install / "config" / "ear-pin.marker"
    pin.parent.mkdir(parents=True)
    pin.write_text("sha256_prefix=65AEF\n", encoding="utf-8")
    assert guard.bob_ear_install_refused(install) == "config\\ear-pin.marker present"


def test_docs_mention_ear_pin_marker():
    text = EAR_DOC.read_text(encoding="utf-8")
    assert "ear-pin.marker" in text
    assert "10671" in text