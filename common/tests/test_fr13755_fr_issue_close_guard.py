"""FR #13755: originating FR must stay open while an implement PR with Closes is OPEN."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

from fr_issue_close_guard import (  # noqa: E402
    check_not_planned_close,
    open_implement_prs_for_issue,
    pr_closes_issue,
)

REPO = "SimonBarnett/bobiverse"
NEEDLE = "FR #13755"
GUARD = "fr_issue_close_guard.py"


def test_blocks_not_planned_on_originating_fr_with_open_closes_pr():
    prs = [
        {
            "number": 13743,
            "state": "OPEN",
            "body": f"Closes {REPO}#13740\n",
            "closingIssuesReferences": [{"number": 13740}],
        }
    ]
    errs = check_not_planned_close(
        repo=REPO,
        issue=13740,
        close_reason="not planned",
        is_originating_fr=True,
        open_prs=prs,
    )
    assert errs
    assert "13743" in errs[0] or "implement PR" in errs[0]


def test_allows_not_planned_on_duplicate_issue():
    prs = [
        {
            "number": 99,
            "state": "OPEN",
            "body": f"Closes {REPO}#1\n",
            "closingIssuesReferences": [],
        }
    ]
    assert (
        check_not_planned_close(
            repo=REPO,
            issue=13740,
            close_reason="not planned",
            is_originating_fr=False,
            open_prs=prs,
        )
        == []
    )


def test_allows_intentional_abandon():
    prs = [
        {
            "number": 1,
            "state": "OPEN",
            "body": f"Closes {REPO}#5\n",
            "closingIssuesReferences": [{"number": 5}],
        }
    ]
    assert (
        check_not_planned_close(
            repo=REPO,
            issue=5,
            close_reason="not planned",
            is_originating_fr=True,
            open_prs=prs,
            intentional_abandon=True,
        )
        == []
    )


def test_pr_closes_issue_from_body_when_references_empty():
    pr = {"state": "OPEN", "body": f"Closes {REPO}#42\n", "closingIssuesReferences": []}
    assert pr_closes_issue(pr, repo=REPO, issue=42)


def test_open_implement_prs_filters_merged():
    prs = [
        {"number": 1, "state": "MERGED", "body": f"Closes {REPO}#7\n", "closingIssuesReferences": []},
        {"number": 2, "state": "OPEN", "body": f"Closes {REPO}#7\n", "closingIssuesReferences": []},
    ]
    open_prs = open_implement_prs_for_issue(prs, repo=REPO, issue=7)
    assert len(open_prs) == 1
    assert open_prs[0]["number"] == 2


def test_fr_skill_documents_fr13755_close_guard():
    skill = (
        ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"
    ).read_text(encoding="utf-8-sig")
    assert NEEDLE in skill
    assert GUARD in skill
    assert "intentional-abandon" in skill.lower()


def test_mrb_skill_documents_reopen_before_merge():
    skill = (
        ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
    ).read_text(encoding="utf-8-sig")
    assert NEEDLE in skill
    assert "NOT_PLANNED" in skill or "not planned" in skill.lower()
    assert GUARD in skill


def test_gh_cli_skill_documents_reopen_not_planned():
    skill = (
        ROOT / "common" / ".grok" / "skills" / "gh-cli-windows" / "SKILL.md"
    ).read_text(encoding="utf-8-sig")
    assert NEEDLE in skill
    assert "gh issue reopen" in skill.lower()


def test_bob_worker_doc_mentions_fr_issue_close_guard():
    doc = (ROOT / "bob" / "docs" / "bob-worker.md").read_text(encoding="utf-8-sig")
    assert GUARD in doc