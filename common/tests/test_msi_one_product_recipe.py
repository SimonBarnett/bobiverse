"""Each MSI recipe lists only the artifacts that product ships."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BOBIVERSE = ROOT / ".bobiverse"
CATALOG = ROOT / "common" / "defaults" / "builds-catalog.example.json"


def _pack(name: str) -> dict:
    data = yaml.safe_load((BOBIVERSE / name).read_text(encoding="utf-8"))
    return data["pack"]


def test_airc_recipe_does_not_ship_jeeves_or_bob():
    pack = _pack("build.yml")
    cmd = pack["cmd"]
    arts = " ".join(pack["artifacts"])
    assert "-Product airc" in cmd
    assert "-Product all" not in cmd
    assert "airc-{{version}}.msi" in arts
    assert "jeeves-" not in arts
    assert "bob-" not in arts


def test_bob_and_jeeves_recipes_are_single_product():
    bob = _pack("build-bob.yml")
    jeeves = _pack("build-jeeves-msi.yml")
    assert "-Product bob" in bob["cmd"]
    assert "bob-{{version}}.msi" in bob["artifacts"]
    assert all(not a.startswith("jeeves-") and not a.startswith("airc-") for a in bob["artifacts"])
    assert "-Product jeeves" in jeeves["cmd"]
    assert "jeeves-{{version}}.msi" in jeeves["artifacts"]
    assert all(not a.startswith("bob-") and not a.startswith("airc-") for a in jeeves["artifacts"])


def test_fleet_catalog_has_per_product_msi_recipes_not_omnibus():
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    fleet = [r for r in rows if r.get("install") == "fleet"]
    ymls = {str(r.get("yml") or "") for r in fleet}
    assert "SimonBarnett/bobiverse:.bobiverse/build.yml" in ymls
    assert "SimonBarnett/bobiverse:.bobiverse/build-bob.yml" in ymls
    assert "SimonBarnett/bobiverse:.bobiverse/build-jeeves-msi.yml" in ymls
    assert not (BOBIVERSE / "build-jeeves.yml").exists()


def test_flamingo_bob_row_uses_bob_recipe_not_airc():
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    flamingo = [
        r
        for r in rows
        if r.get("install") == "flamingo" and "flamingo only" in (r.get("name") or "")
    ]
    assert len(flamingo) == 1
    row = flamingo[0]
    assert row["yml"] == "SimonBarnett/bobiverse:.bobiverse/build-bob.yml"
    assert row["dep"] == ["bob-ear", "bob-tray", "bob-worker"]
