"""MRB #11332: pin harvest gitjobs focus-on-Repo lesson (intake in_ens_c40f1be59b7e)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_c40f1be59b7e -->"
NEEDLE = (
    "After schema-5 Repo table, focus lives on Repo rows via "
    "focus_ignore.load_focus(BOB_DIGEST_HOME), not Job.FocusPriority mirrors."
)


def test_mrb11332_gitjobs_focus_repo_lesson_before_eof():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(280, len(NEEDLE) + 64)]
    assert NEEDLE in window