"""FR #13445: .bobiverse/build-bob-tray.yml pins tray !build recipe."""
from __future__ import annotations

from repo_layout import ROOT

RECIPE = ROOT / ".bobiverse" / "build-bob-tray.yml"


def test_fr13445_tray_recipe_builds_dialogs_not_msi():
    text = RECIPE.read_text(encoding="utf-8")
    assert "build-bob-tray.yml" not in text
    assert "Build-BobDialogs.ps1" in text
    assert "bob-tray.exe" in text
    assert "bob-about.exe" in text
    assert "Invoke-BobiverseReleasePack" not in text
    assert "bob-{{version}}.msi" not in text