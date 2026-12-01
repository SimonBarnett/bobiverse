"""MRB #11044 pin: net-new gitjobs + TipForm-restore harvest tips."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

GITJOBS_TIP = "<!-- harvest-tip:intake-in_4c97705a548646c6 -->"
GITJOBS_NEEDLE = (
    "gitjobs FR-1: ship SQL DDL + gitjobs_migrate.py --dry-run in CI; "
    "walrus apply stays ops sqlcmd not seat pin"
)

TIPFORM_TIP = "<!-- harvest-tip:intake-in_3ea6df962a1e4ece -->"
TIPFORM_NEEDLE = (
    "via-intake TipForm-restore titles are shop FR receipts: seat closes NOT_PLANNED "
    "with #9462 pointer, not a new implement PR from redqueen"
)


def test_mrb11044_gitjobs_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert GITJOBS_TIP in text
    assert text.count(GITJOBS_NEEDLE) == 1
    assert text.index(GITJOBS_TIP) < eof
    assert text.index(GITJOBS_NEEDLE) < eof


def test_mrb11044_tipform_restore_receipt_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIPFORM_TIP in text
    assert text.count(TIPFORM_NEEDLE) == 1
    assert text.index(TIPFORM_TIP) < eof
    assert text.index(TIPFORM_NEEDLE) < eof