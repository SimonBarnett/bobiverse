"""FR #10658: harvest pin for flamingo clean worktree Build-BobEar when install tree is stale."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_fr10658_harvest_tip_clean_worktree_rebuild():
    text = HARVEST.read_text(encoding="utf-8")
    assert "<!-- harvest-tip:fr-10658 -->" in text
    idx = text.index("<!-- harvest-tip:fr-10658 -->")
    window = text[idx : idx + 900]
    assert "clean" in window.lower()
    assert "BOBIVERSE_NO_UPDATE" in window
    assert "step=suppressed" in window
    assert "seat_target=0" in window
    assert "10573" in window


def test_fr10658_bob_ear_doc_clean_worktree_playbook():
    doc = EAR_DOC.read_text(encoding="utf-8")
    assert "FR #10658" in doc
    assert "clean" in doc.lower()
    assert "step=suppressed" in doc