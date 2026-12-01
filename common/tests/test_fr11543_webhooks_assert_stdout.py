"""FR #11543: Pack must not leak assert_jeeves_pyodbc_embed stdout into heat Stage."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
WEBHOOKS_BUILD = ROOT / "jeeves" / "scripts" / "Build-Webhooks.ps1"


def test_fr11543_pack_captures_build_webhooks_invoke():
    p = PACK.read_text(encoding="utf-8")
    assert "FR #11543" in p or "FR #6969/#11543" in p
    assert "$null = & $buildWebhooks -RepoRoot $RepoRoot -OutDir $whOut" in p
    bare = "\n            & $buildWebhooks -RepoRoot $RepoRoot -OutDir $whOut\n"
    assert bare not in p.replace("\r\n", "\n")


def test_fr11543_build_webhooks_captures_pyodbc_assert_stdout():
    b = WEBHOOKS_BUILD.read_text(encoding="utf-8")
    assert "FR #11543" in b
    assert "$null = & $Python $assertPyodbc $work" in b
    bare = "\n& $Python $assertPyodbc $work\n"
    assert bare not in b.replace("\r\n", "\n")