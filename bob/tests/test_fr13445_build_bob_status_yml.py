"""FR #13445: .bobiverse/build-bob-status.yml pins status !build recipe."""
from __future__ import annotations

from repo_layout import ROOT

RECIPE = ROOT / ".bobiverse" / "build-bob-status.yml"


def test_fr13445_status_recipe_builds_status_only():
    text = RECIPE.read_text(encoding="utf-8")
    assert "Build-BobDialogs.ps1" in text
    assert "Targets status" in text
    assert "bob-status.exe" in text
    assert "bob-tray.exe" not in text.split("artifacts:")[0]
    assert "Invoke-BobiverseReleasePack" not in text