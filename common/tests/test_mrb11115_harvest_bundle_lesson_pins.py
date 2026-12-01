"""MRB #11115 pins: bundled harvest lessons stay before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_ens_d52ccf6c6edb -->",
        "FR #11105: after scrapping chair self-MRB, drop UAT touch from _ledger_blocks too",
    ),
    (
        "<!-- harvest-tip:intake-in_e97550ec5ab54cb2 -->",
        "non_chair_overlay require_missing_queue=False plus _missing_digest_overlay_blocked",
    ),
    (
        "<!-- harvest-tip:intake-in_15ada303df7b40b2 -->",
        "Get-BobiverseJobWorktreeBase already redirects low-full C",
    ),
    (
        "<!-- harvest-tip:intake-in_260c614e6d6c4587 -->",
        "merge_missing_harvest_tip_blocks(skill_file, main_md) before overlay_open_harvest_lesson_skill_md",
    ),
    (
        "<!-- harvest-tip:intake-in_467b0db973364ace -->",
        "Defer TrayEngineFailure at storm trip until after FR9471 reload",
    ),
]


def test_mrb11115_harvest_bundle_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count("<!-- harvest-lessons-eof -->") == 1
    for tip, needle in LESSONS:
        assert tip in text
        assert needle in text
        assert text.index(tip) < eof
        assert text.index(needle) < eof
        assert needle in text[text.index(tip) : text.index(tip) + max(320, len(needle) + 40)]