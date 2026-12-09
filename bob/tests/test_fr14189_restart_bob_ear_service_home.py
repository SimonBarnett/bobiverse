"""FR #14189: Restart-BobEar must use live ircBob service home, not script-path guess.

MARCHHARE nests scripts under bob\\bob\\scripts while NSSM AppDirectory points at the
flat install; Get-BobiverseEarServiceHome must prefer NSSM over InstallRoot\\home and
Restart-BobEar must not mkdir a wrong second home when resolution fails.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
EAR = ROOT / "bob" / "scripts" / "Restart-BobEar.ps1"


def _t(p: Path) -> str:
    assert p.is_file(), p
    return p.read_text(encoding="utf-8-sig")


def test_fr14189_helper_prefers_nssm_before_installroot_param():
    text = _t(COMMON)
    fn = text[text.find("function Get-BobiverseEarServiceHome") :]
    window = fn[:2500]
    i_nssm = window.find("AppDirectory")
    i_ir = window.find("Join-Path $root 'home'")
    if i_ir < 0:
        i_ir = window.find('Join-Path $root "home"')
    assert i_nssm >= 0, "NSSM AppDirectory lookup required"
    assert i_ir >= 0, "InstallRoot fallback still required"
    assert i_nssm < i_ir, "service registry must win over InstallRoot parameter"


def test_fr14189_restart_bob_ear_mkdir_only_when_missing():
    text = _t(EAR)
    assert "Get-BobiverseEarServiceHome" in text
    i_test = text.find("Test-Path -LiteralPath $BobHome")
    i_mkdir = text.find("New-Item -ItemType Directory")
    assert i_test >= 0, "must check for existing ear home before mkdir"
    assert i_mkdir > i_test, "mkdir only after Test-Path guard (FR #14189)"
    assert "mkdir skipped" in text.lower()


def test_fr14189_restart_bob_ear_service_home_comment():
    text = _t(EAR)
    assert "14189" in text or "service home" in text.lower()