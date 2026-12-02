"""jeeves-mcp harvest tip #59 MOVED: late merged MRB playbook in job-mrb book."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MRB_SKILL = ROOT.parent / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_7b000b22a36f -->"
NEEDLE = (
    "Late merged MRB (class of MRB #41):** when the product PR merged before the seat finishes, "
    "pytest on `origin/main`, post PASS board @ `gh pr view` `headRefOid`, "
    "expect `mrb_merge_gate` exit 2 (no merge path)"
)


def test_mrb_jeeves59_late_merged_mrb_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    window = text[start : start + 720]
    assert NEEDLE in window