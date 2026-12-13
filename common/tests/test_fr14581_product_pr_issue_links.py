"""FR #14581: product PR bodies need Closes or explicit Issue links: none."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import intake  # noqa: E402

from fr_pr_body_gate import (  # noqa: E402
    any_full_form_closes,
    check_product_pr_issue_links,
    issue_links_explicit_none,
)

REPO = "SimonBarnett/bobiverse"


def test_pr14579_regression_body_fails_product_gate():
    """PR #14579 merged with no Closes and empty closingIssuesReferences."""
    body = (
        "## Summary\r\n"
        "- Keep focus 1 when focus.json is not in the service home.\r\n\r\n"
        "## Test plan\r\n"
        "- [x] pytest jeeves/tests/test_fr11324_gitjobs_focus_sync.py\n"
    )
    errs = check_product_pr_issue_links(body, repo=REPO)
    assert len(errs) == 1
    assert "Issue links: none" in errs[0] or "Closes" in errs[0]


def test_product_gate_accepts_full_form_closes():
    body = f"Closes {REPO}#11324\n\nEvidence: pytest green.\n"
    assert any_full_form_closes(body, repo=REPO)
    assert check_product_pr_issue_links(body, repo=REPO) == []


def test_product_gate_accepts_explicit_none():
    body = (
        "## Summary\n"
        "- Operational gitjobs focus sync.\n\n"
        "Issue links: none (no open FR; fixes live focus regression only)\n"
    )
    assert issue_links_explicit_none(body)
    assert check_product_pr_issue_links(body, repo=REPO) == []


def test_product_gate_tied_intake_issue_requires_closes_or_none():
    body = "## Summary\n- change only\n"
    errs = check_product_pr_issue_links(body, repo=REPO, issue=14581)
    assert errs
    ok = (
        f"Closes {REPO}#14581\n\n"
        "Duplicates closed: none (searched: n/a — product mode)\n"
    )
    assert check_product_pr_issue_links(ok, repo=REPO, issue=14581) == []


def test_bob_worker_doc_mentions_product_issue_links_gate():
    doc = (ROOT / "bob" / "docs" / "bob-worker.md").read_text(encoding="utf-8-sig")
    assert "14581" in doc
    assert "Issue links: none" in doc
    assert "--mode product" in doc


def test_fr14581_intake_classifier_routes_product_pr_playbook_to_job_fr():
    """FR #14307 + #14581: harvest intake must land this playbook on bobiverse-bob-job-fr."""
    lesson = (
        "Operational product PRs must carry full-form Closes owner/repo#N or "
        "Issue links: none (reason) — run fr_pr_body_gate.py --mode product"
    )
    assert intake.is_fr_process_routing_lesson(lesson)
    assert not intake.is_mrb_skill_playbook_lesson(lesson)