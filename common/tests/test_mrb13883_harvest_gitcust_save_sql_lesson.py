"""MRB #13883: gitcust _save_sql upsert harvest lesson pin."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_96e28c8d2258 -->"
NEEDLE = (
    "gitcust _save_sql must upsert Customer/Task/Repo links --- never DELETE ALL "
    "when Hours/JiraTicket FK Customer; JSON fallback leaves GET on SQL stale"
)


def test_mrb13883_gitcust_save_sql_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window