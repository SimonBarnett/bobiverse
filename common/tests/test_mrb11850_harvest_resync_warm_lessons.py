"""MRB #11850: pin resync_open_pulls + warm-shell PASS fold harvest tips."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR_RESYNC = "<!-- harvest-tip:intake-in_ens_3aa5a13b1d88 -->"
NEEDLE_RESYNC = (
    "patch resync_open_pulls on pull_request closed before budget-zero offer/assign; "
    "exempt PASS awaiting-merge from snap-only refusal."
)

ANCHOR_WARM = "<!-- harvest-tip:intake-in_b8886eff24d94b77 -->"
NEEDLE_WARM = (
    "Fold main into a warm-shell tip before PASS when cwd FR and warm FR overlap; "
    "pin WarmPowerShell partialOut apart from cold-shell ReadLimitedAsync."
)


def _assert_tip_before_eof(text: str, anchor: str, needle: str) -> None:
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(anchor) == 1, anchor
    start = text.index(anchor)
    assert start < eof, anchor
    window = text[start : start + max(500, len(needle) + 64)]
    assert needle in window, (anchor, needle)


def test_mrb11850_resync_open_pulls_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    _assert_tip_before_eof(text, ANCHOR_RESYNC, NEEDLE_RESYNC)


def test_mrb11850_warm_shell_pass_fold_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    _assert_tip_before_eof(text, ANCHOR_WARM, NEEDLE_WARM)