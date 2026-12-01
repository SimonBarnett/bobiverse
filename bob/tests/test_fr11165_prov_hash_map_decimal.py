"""FR #11165: Get-ProvHashMap must load decimal provenance keys (exe_size_bytes)."""
from __future__ import annotations

from repo_layout import ROOT

INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"


def test_fr11165_get_prov_hash_map_parses_decimal_values():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #11165" in t or r"=\s*(\d+)" in t
    fn = t.split("function Get-ProvHashMap", 1)[1].split("function Assert-FileSha256", 1)[0]
    assert r"([0-9a-fA-F]{64})" in fn
    assert r"(\d+)" in fn