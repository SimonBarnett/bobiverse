"""FR #14091: airc MSI embeds config\\console.password; install seeds ConsoleHome without mint."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-Airc.ps1"
OPS = ROOT / "airc" / "docs" / "airc-ops.md"
WF = ROOT / ".github" / "workflows" / "build-airc-msi.yml"


def test_fr14091_pack_airc_embeds_console_password():
    t = PACK.read_text(encoding="utf-8-sig")
    assert "FR #14091" in t
    assert "config\\console.password" in t or "config/console.password" in t
    assert "AIRC_PACK_CONSOLE_PASSWORD" in t
    assert "len=" in t
    assert "value not printed" in t


def test_fr14091_pack_skipmsi_skips_console_embed():
    t = PACK.read_text(encoding="utf-8-sig")
    assert re.search(
        r"if\s*\(\s*\$SkipMsi\s*\).*\$wantEmbedConsole\s*=\s*\$false",
        t,
        re.S,
    )


def test_fr14091_install_stages_and_seeds_embedded_console():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #14091" in t
    assert "config\\console.password" in t or "config/console.password" in t
    assert "AIRC_PACK_CONSOLE_PASSWORD" in t
    assert "console.password-minted" in t
    # Still fail closed when no embedded source on upgrade (FR #4579 backstop)
    assert "upgrade refused to mint a new console.password" in t
    i_embed = t.index("FR #14091")
    i_throw = t.index("upgrade refused to mint")
    assert i_embed < i_throw


def test_fr14091_docs_mention_embed():
    ops = OPS.read_text(encoding="utf-8")
    assert "FR #14091" in ops
    assert "console.password" in ops


def test_fr14091_build_airc_msi_ci_wires_console_secret():
    """FIX #14739: workflow must pass AIRC_PACK_CONSOLE_PASSWORD before Pack (FR #14091)."""
    text = WF.read_text(encoding="utf-8")
    assert "secrets.AIRC_PACK_CONSOLE_PASSWORD" in text
    assert "FR #14091" in text
    assert "soft-skip" in text
    idx_env = text.index("secrets.AIRC_PACK_CONSOLE_PASSWORD")
    idx_pack = text.index("& \"$root\\common\\scripts\\Pack-BobiverseRelease.ps1\"")
    assert idx_env < idx_pack