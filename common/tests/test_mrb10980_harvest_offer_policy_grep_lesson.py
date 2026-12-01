"""MRB #10980: pin grep harvest SKILL after offer-policy-in-code (PR #10972)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok/skills/harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_89b678dd7561426d -->"
NEEDLE = (
    "When product offer policy moves to code (10972), grep harvest SKILL for stale "
    "stay-unoffered tails on adjacent bullets."
)
WALRUS = (
    "Walrus overlay: ircbob_ear uses _common.non_chair_overlay(require_missing_queue=False) "
    "and _missing_digest_overlay_blocked so unknown child probe does not fake ear-down"
)


def test_mrb10980_harvest_offer_policy_grep_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    tip_start = text.index(TIP)
    bullet = text[tip_start : tip_start + 320]
    assert NEEDLE in bullet


def test_mrb10980_no_duplicate_non_chair_overlay_tip_bullet():
    text = HARVEST.read_text(encoding="utf-8")
    assert text.count(WALRUS) == 1
    assert "intake-in_e97550ec5ab54cb2" not in text


def test_mrb10980_stay_unoffered_grep_playbook_once():
    text = HARVEST.read_text(encoding="utf-8")
    assert text.count("stay-unoffered") == 1
    assert "10972" in text[text.index(TIP) : text.index(TIP) + 200]