"""FR #10651: harvest pin for bobreport runtime provenance after flamingo local ear swap."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"
INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"


def test_fr10651_harvest_tip_runtime_provenance_after_local_ear():
    text = HARVEST.read_text(encoding="utf-8")
    needle = "harvest-tip:fr-10651"
    assert needle in text
    idx = text.index(needle)
    window = text[idx : idx + 700]
    assert "bobreport.py" in window
    assert "opencode_fuel.py" in window
    assert "runtime_bobreport_py_sha256" in window
    assert "ProvenancePath" in window
    assert "BobEarPinEnforce" in window
    assert "7548" in window


def test_fr10651_bob_ear_doc_provenance_playbook():
    doc = EAR_DOC.read_text(encoding="utf-8")
    assert "FR #10651" in doc
    assert "runtime_bobreport_py_sha256" in doc
    assert "ProvenancePath" in doc
    assert "BobEarPinEnforce" in doc


def test_fr10651_install_script_still_ships_runtime_scripts():
    inst = INSTALL.read_text(encoding="utf-8-sig")
    assert "runtime_bobreport_py_sha256" in inst
    assert "bobreport.py" in inst
    assert "opencode_fuel.py" in inst
    assert "ProvenancePath" in inst