"""jeeves-mcp harvest tip #59 MOVED: late merged MRB playbook in job-mrb book."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MRB_SKILL = ROOT.parent / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_3e1e1202f6e9 -->"
NEEDLE = (
    "Late-merged MRB (MRB #13718 / intake in_ens_3e1e1202f6e9):** post PASS board at head SHA; "
    "when the product PR is already MERGED, `mrb_merge_gate.py` exit 2 is expected (PR not OPEN)"
)


def test_mrb_jeeves59_late_merged_mrb_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    window = text[start : start + 720]
    assert NEEDLE in window