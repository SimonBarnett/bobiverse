"""FR #14101: BUILD v1 remote recipe lesson in bobiverse-build book."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "bobiverse-build" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_4b4f23d4ac29 -->"
NEEDLE = (
    "pin `load_recipe_for_build_v1_route` on the BUILD v1 accept path "
    "(`ref=` / `recipe=` remote fetch via `gh`), not `load_recipe_from_candidates` local-only"
)


def test_fr14101_build_v1_route_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    window = text[start : start + 520]
    assert NEEDLE in window
    assert "test_fr14092_build_v1_route_recipe_remote.py" in window