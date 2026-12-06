"""FR #13445 digest: builds-catalog.example.json matches Bob/Jeeves recipe parts."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import yaml

import build_ci_status as bcs
from repo_layout import ROOT

CATALOG = ROOT / "common" / "defaults" / "builds-catalog.example.json"
BOBIVERSE = ROOT / ".bobiverse"


def _rows():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _by_name(name: str) -> dict:
    hits = [r for r in _rows() if r.get("name") == name]
    assert len(hits) == 1, f"expected one catalog row named {name!r}, got {len(hits)}"
    return hits[0]


def test_fr13445_no_fleet_or_flamingo_airc_or_omnibus_bob_rows():
    rows = _rows()
    names = {r.get("name") for r in rows}
    assert "Bobiverse fleet MSI" not in names
    assert "Bobiverse (flamingo only)" not in names
    fleet_ymls = {r.get("yml") for r in rows if r.get("install") == "fleet"}
    assert "SimonBarnett/bobiverse:.bobiverse/build.yml" not in fleet_ymls
    airc = _by_name("Airc MSI")
    assert airc["yml"] == "SimonBarnett/bobiverse:.bobiverse/build.yml"
    assert airc["install"] == "walrus"


def test_fr13445_jeeves_rows_use_recipe_paths():
    assert _by_name("Jeeves")["yml"].endswith(".bobiverse/build-jeeves-msi.yml")
    assert _by_name("Jeeves IRC")["yml"].endswith(".bobiverse/build-jeeves-ircd.yml")
    assert _by_name("Jeeves webhooks")["yml"].endswith(".bobiverse/build-webhooks.yml")


def test_fr13445_bob_tray_and_status_recipes_exist_and_skip_msi():
    tray = yaml.safe_load((BOBIVERSE / "build-bob-tray.yml").read_text(encoding="utf-8"))
    status = yaml.safe_load((BOBIVERSE / "build-bob-status.yml").read_text(encoding="utf-8"))
    assert "Build-BobDialogs.ps1" in tray["pack"]["cmd"]
    assert "tray,about" in tray["pack"]["cmd"]
    assert tray["pack"]["artifacts"] == ["bob-tray.exe", "bob-about.exe"]
    assert "Invoke-BobiverseReleasePack" not in tray["pack"]["cmd"]
    assert "Build-BobDialogs.ps1" in status["pack"]["cmd"]
    assert "Targets status" in status["pack"]["cmd"]
    assert status["pack"]["artifacts"] == ["bob-status.exe"]
    assert _by_name("Bob systray")["yml"].endswith(".bobiverse/build-bob-tray.yml")
    assert _by_name("Bob pool dialog")["yml"].endswith(".bobiverse/build-bob-status.yml")


def test_fr13445_pool_dialog_tracks_build_bob_status_ci_not_tray():
    """!build status lines use catalog dep before recipe map (build_ci_status.workflows_for_entry)."""
    row = _by_name("Bob pool dialog")
    assert row["dep"] == ["bob-status"]
    entry = SimpleNamespace(repo="SimonBarnett/bobiverse", yml=row["yml"], dep=row["dep"])
    assert bcs.workflows_for_entry(entry) == ["build-bob-status"]
    tray = SimpleNamespace(
        repo="SimonBarnett/bobiverse",
        yml=_by_name("Bob systray")["yml"],
        dep=_by_name("Bob systray")["dep"],
    )
    assert bcs.workflows_for_entry(tray) == ["build-bob-tray"]
