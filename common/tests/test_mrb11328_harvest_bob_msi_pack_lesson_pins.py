"""MRB #11328: pin harvest bob MSI manual pack lesson (intake in_ens_b1a6769e1868)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "A named bob MSI at version N needs Pack -Version N plus Tray/Status/Watcher artifact dirs"
)


def test_mrb11328_bob_msi_pack_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    idx = text.index(NEEDLE)
    window = text[idx : idx + max(360, len(NEEDLE) + 200)]
    assert "gh release upload --clobber" in window
    assert "FIX #9742" in window
    assert "do not send !build for a full release" in window