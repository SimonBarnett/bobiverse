"""MRB #13891: build-webhooks-exe pin glob lesson before harvest-lessons-eof (in_ens_0c3da75e9205)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
HARVEST = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "build-webhooks-exe pin tests must not glob test_*webhook* (pulls monitor heal); "
    "freeze gitcust into webhooks.exe; gitcust _save_sql upserts under Hours FK"
)
TIP = "<!-- harvest-tip:intake-in_ens_0c3da75e9205 -->"


def test_mrb13891_webhooks_exe_pin_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_0c3da75e9205") == 1
    assert NEEDLE in text
    assert TIP in text
    start = text.index(TIP)
    window = text[start : start + max(400, len(NEEDLE) + 80)]
    assert NEEDLE in window
    eof = text.rindex("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof


def test_mrb13891_wrong_book_harvest_absent():
    h = HARVEST.read_text(encoding="utf-8")
    assert "intake-in_ens_0c3da75e9205" not in h
    assert NEEDLE not in h