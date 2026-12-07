"""FR #13966: Install-Airc prefer-prior scans the same legacy homes as FR #4388 tip heal."""

from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

INSTALL = ROOT / "airc" / "scripts" / "Install-Airc.ps1"
SERVICE = ROOT / "airc" / "scripts" / "airc_console_service.py"
SKILL = (
    ROOT
    / "airc"
    / ".grok"
    / "skills"
    / "bobiverse-airc-troubleshooting"
    / "SKILL.md"
)


def test_fr13966_install_legacy_candidates_include_programdata_and_user_airc():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #13966" in t
    assert r"Bobiverse\airc\home" in t or "Bobiverse/airc/home" in t
    assert r"Airc\home" in t or "Airc/home" in t
    assert ".airc'" in t or ".airc`" in t or ".airc" in t
    assert "USERPROFILE" in t and "Administrator" in t


def test_fr13966_legacy_path_parity_with_console_service():
    install = INSTALL.read_text(encoding="utf-8-sig")
    svc = SERVICE.read_text(encoding="utf-8")
    for needle in (
        "System32",
        "systemprofile",
        "Bobiverse",
        "airc",
        "home",
    ):
        assert needle in install
        assert needle in svc


def test_fr13966_skill_mentions_install_prefer_prior_programdata():
    skill = SKILL.read_text(encoding="utf-8")
    assert "FR #13966" in skill

def test_fr13966_mrb_does_not_drop_fr11785_update_honor():
    install = INSTALL.read_text(encoding="utf-8-sig")
    honor = "([string]$priorCap.update).Trim().ToLowerInvariant() -in @('off', 'on')"
    assert honor in install
    assert "FR #11785" in install


def test_fr13966_install_waits_airc_running_before_post_hide():
    install = INSTALL.read_text(encoding="utf-8-sig")
    start_idx = install.index("Invoke-BobiverseAircFleetServiceControl -Action 'start'")
    hide_idx = install.index("Set-BobiverseAircServicesMscHide -Name 'Airc'", start_idx)
    block = install[start_idx:hide_idx]
    assert "Wait-BobiverseAircFleetServiceState" in block
    assert "Want RUNNING" in block
    assert "FR #13966" in block