"""MRB #11017: job-mrb home for FR #6384 held-vision/doc control-char playbook (harvest tip MOVED)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "Held vision/docs FAIL on FR #6384 control chars (MRB #11001 / harvest tip #11017 MOVED)"
)
PHRASE = "fast-forward the fix tip onto the docs branch and push"
TEST_REF = "jeeves/tests/test_fr6384_docs_no_control_chars.py"
WRONG_BOOK = "<!-- harvest-tip:intake-in_ens_cc951925b02d -->"


def test_mrb11017_playbook_lives_in_job_mrb_skill():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    idx = text.index(NEEDLE)
    window = text[idx : idx + 600]
    assert PHRASE in window
    assert TEST_REF in window
    assert "test_mrb11001" not in window


def test_mrb11017_harvest_tip_not_on_main():
    harvest = HARVEST.read_text(encoding="utf-8")
    assert WRONG_BOOK not in harvest
    assert "fast-forward the fix tip onto the docs branch" not in harvest