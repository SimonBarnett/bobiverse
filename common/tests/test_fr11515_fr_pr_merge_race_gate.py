"""FR #11515: FR seats must not push/DONE after the implement PR merged (parallel fr-N)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

from fr_pr_merge_race_gate import (  # noqa: E402
    branch_push_allowed,
    check_fr_done_pr_state,
)


def test_done_refuses_merged_implement_pr():
    errs = check_fr_done_pr_state("MERGED", merged_at="2026-12-01T00:00:00Z")
    assert errs
    assert any("MERGED" in e for e in errs)


def test_done_allows_open_implement_pr():
    assert check_fr_done_pr_state("OPEN", merged_at=None) == []


def test_done_refuses_closed_unmerged():
    errs = check_fr_done_pr_state("CLOSED", merged_at=None)
    assert any("CLOSED" in e for e in errs)


def test_push_refuses_when_only_merged_pr_on_branch():
    prs = [{"number": 11512, "state": "MERGED", "mergedAt": "2026-12-01T18:54:03Z"}]
    ok, reason = branch_push_allowed(prs)
    assert not ok
    assert "11512" in reason or "merged" in reason.lower()


def test_push_allows_when_open_pr_exists():
    prs = [
        {"number": 11512, "state": "MERGED", "mergedAt": "x"},
        {"number": 11514, "state": "OPEN", "mergedAt": None},
    ]
    ok, reason = branch_push_allowed(prs)
    assert ok
    assert not reason


def test_push_allows_fresh_branch_with_no_prs():
    ok, reason = branch_push_allowed([])
    assert ok
    assert not reason


def test_bob_worker_doc_mentions_fr_pr_merge_race_gate():
    doc = (ROOT / "bob" / "docs" / "bob-worker.md").read_text(encoding="utf-8-sig")
    assert "fr_pr_merge_race_gate.py" in doc


def test_fr_skill_documents_check_done_skip_on_empty_resume_merged():
    skill = (
        ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"
    ).read_text(encoding="utf-8-sig")
    assert "Skip `check-done`" in skill
    assert "MERGED" in skill