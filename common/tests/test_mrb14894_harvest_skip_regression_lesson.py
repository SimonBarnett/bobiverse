"""MRB #14894: pin skip-regression vs fallback lesson before harvest-lessons-eof."""
from pathlib import Path

JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_c47ba566532b44fc -->"
NEEDLE = (
    "A skip regression test must distinguish an operation that was not called from "
    "an operation that failed and reached the same fallback; use a valid distinct "
    "result or a call counter."
)


def test_mrb14894_skip_regression_lesson_contiguous_before_eof():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not JOB_MRB.read_bytes().startswith(b"\xef\xbb\xbf")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    start = text.index(TIP)
    assert start < eof
    assert NEEDLE in text[start : start + max(400, len(NEEDLE) + 80)]