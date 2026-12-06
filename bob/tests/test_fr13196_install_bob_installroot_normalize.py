# -*- coding: utf-8 -*-
"""FR #13196: Install-Bob must normalize InstallRoot before NSSM AppParameters."""

from __future__ import annotations

from pathlib import Path

INSTALL = Path(__file__).resolve().parents[1] / "scripts" / "Install-Bob.ps1"


def test_install_bob_normalizes_installroot_before_admin_gate():
    text = INSTALL.read_text(encoding="utf-8-sig")
    assert "TrimEnd('.', '\\', '/')" in text
    assert "[IO.Path]::GetFullPath($InstallRoot)" in text
    admin = text.index("if (-not (Test-BobiverseIsAdmin))")
    norm = text.index("GetFullPath($InstallRoot)")
    assert norm < admin


def test_install_bob_appparams_use_installroot_variable():
    text = INSTALL.read_text(encoding="utf-8-sig")
    assert '-InstallRoot `"$InstallRoot`"' in text