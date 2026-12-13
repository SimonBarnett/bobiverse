"""FR #14577: harvest PR #14551 wrong-book lessons rerouted out of harvest SKILL."""
from __future__ import annotations

from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)
JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)
TROUBLESHOOT = (
    Path(__file__).resolve().parents[2]
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-troubleshooting"
    / "SKILL.md"
)

FORBIDDEN_HARVEST = (
    "hours-mcp rule PRs: owner prose Not for merge until Si approves",
    "When human-equivalent PR head advances past a prior PASS SHA",
    "fr11322 driver test must monkeypatch _pyodbc not pyodbc",
    "intake-in_ens_3857cbb29858",
    "intake-in_ens_9b2c2078f8ed",
    "intake-in_ens_45a93bbc647e",
    "JeevesHttpOnlyWebhooks",
)


def test_fr14577_harvest_skill_has_no_tip_14551_wrong_book_lessons():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    for needle in FORBIDDEN_HARVEST:
        assert needle not in text, needle


def test_fr14577_job_mrb_owns_pass_sha_advance_playbook():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert "human-equivalent PR head advances past a prior PASS SHA" in text
    assert "FR #14577" in text


def test_fr14577_jeeves_troubleshooting_digest_lock_bobcallback():
    text = TROUBLESHOOT.read_text(encoding="utf-8")
    assert "digest.lock busy" in text
    assert "schtasks /Run /TN BobCallback" in text
    assert "FR #14577" in text
    row_start = text.index("Digest GET 200 locally but `/bob/v1/report` times out")
    row_end = text.index("\n|", row_start + 1)
    row = text[row_start:row_end]
    assert "BobCallback" in row
    assert "restart JeevesHttpOnlyWebhooks" not in row