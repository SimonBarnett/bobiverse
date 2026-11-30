"""FR #10650: harvest pin for flamingo local Build-BobEar tip when gh is rate-limited."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_fr10650_harvest_tip_local_ear_freeze():
    text = HARVEST.read_text(encoding="utf-8")
    needle = "Flamingo local ear tip"
    assert needle in text
    idx = text.index(needle)
    window = text[idx : idx + 600]
    assert "Build-BobEar" in window
    assert "seat_target=0" in window
    assert "gh" in window.lower() and "rate" in window.lower()


def test_fr10650_bob_ear_doc_local_freeze_playbook():
    doc = EAR_DOC.read_text(encoding="utf-8")
    assert "FR #10650" in doc
    assert "Build-BobEar" in doc
    assert "rate" in doc.lower()