"""MRB #10989 pin: harvest lessons for stall pr_exists + ticket_closure reconcile."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP_PR_EXISTS = "<!-- harvest-tip:intake-in_ec69557125e04658 -->"
NEEDLE_PR_EXISTS = (
    "When stall waiting tips are already merged pulls, pass pr_exists into "
    "detect_self_review_deadlock or resync purges before filing."
)
TIP_TC = "<!-- harvest-tip:intake-in_4ad3477347a94f88 -->"
NEEDLE_TC = (
    "When a stall receipt evidence.row issue is closed, auto-close the bobiverse "
    "stall via ticket_closure reconcile, not only when seats still give up on "
    "live queue rows."
)
OVERLAY_UNIQUE = (
    "Walrus overlay: ircbob_ear uses _common.non_chair_overlay(require_missing_queue=False) "
    "and _missing_digest_overlay_blocked so unknown child probe does not fake ear-down"
)


def test_mrb10989_stall_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(NEEDLE_PR_EXISTS) == 1
    assert text.count(NEEDLE_TC) == 1
    assert text.count(OVERLAY_UNIQUE) == 1
    assert text.index(TIP_PR_EXISTS) < eof
    assert text.index(TIP_TC) < eof
    assert text.index(NEEDLE_PR_EXISTS) < eof
    assert text.index(NEEDLE_TC) < eof