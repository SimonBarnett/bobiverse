"""Each MSI recipe lists only the artifacts that product ships."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BOBIVERSE = ROOT / ".bobiverse"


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
    jeeves = _pack("build-jeeves.yml")
    assert "-Product bob" in bob["cmd"]
    assert "bob-{{version}}.msi" in bob["artifacts"]
    assert all(not a.startswith("jeeves-") and not a.startswith("airc-") for a in bob["artifacts"])
    assert "-Product jeeves" in jeeves["cmd"]
    assert "jeeves-{{version}}.msi" in jeeves["artifacts"]
    assert all(not a.startswith("bob-") and not a.startswith("airc-") for a in jeeves["artifacts"])
