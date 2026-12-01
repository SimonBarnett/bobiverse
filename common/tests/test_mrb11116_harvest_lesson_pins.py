"""MRB #11116 pin: bundled harvest lesson tips stay deduped and before eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

OVERLAY_DUP = (
    "non_chair_overlay require_missing_queue=False plus "
    "_missing_digest_overlay_blocked narrows false digest EXIT1 on overlay hosts"
)
LEDGER = (
    "FR #10999/#11100/#11105: _ledger_blocks does not refuse MRB/UAT on ledger touch "
    "(audit-only); giveup + fr_done still block; repo UAT needs_human keys off giveup-all "
    "not touch-only; workers own self-UAT."
)
JOB_WT_TIP = "<!-- harvest-tip:intake-in_15ada303df7b40b2 -->"
MERGE_TIP = "<!-- harvest-tip:intake-in_260c614e6d6c4587 -->"
TRAY_TIP = "<!-- harvest-tip:intake-in_467b0db973364ace -->"


def test_mrb11116_lessons_deduped_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert OVERLAY_DUP not in text
    assert text.count(LEDGER) == 1
    assert text.index(LEDGER) < eof
    assert text.index(JOB_WT_TIP) < eof
    assert text.index(MERGE_TIP) < eof
    assert text.index(TRAY_TIP) < eof
    assert "assume_free_gb tests" in text
    assert "merge_missing_harvest_tip_blocks" in text
    assert "TrayEngineFailure at storm trip" in text