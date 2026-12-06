"""FR #11460: product FR PR bodies need full Closes + Duplicates closed before DONE."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

from fr_pr_body_gate import (  # noqa: E402
    check_fr_implementer_pr_body,
    duplicates_closed_present,
    full_form_closes_origin,
)

REPO = "SimonBarnett/bobiverse"


def test_fr11460_pr11443_body_fails_gate():
  """Live regression shape: PR #11443 had no Closes link and no Duplicates line."""
  body = (
    "## Summary\n"
    "- Put the database write back on POST /bob/v1/git.\n\n"
    "## Test plan\n"
    "- [x] common/tests/test_github_db_webhook.py\n"
  )
  errs = check_fr_implementer_pr_body(body, repo=REPO, issue=11443)
  assert any("Closes" in e for e in errs)
  assert any("Duplicates closed" in e for e in errs)


def test_full_form_closes_and_duplicates_ok():
  body = (
    f"Closes {REPO}#11460\n\n"
    "Evidence: pytest green.\n\n"
    "Duplicates closed: none (searched: Closes Duplicates)\n"
  )
  assert full_form_closes_origin(body, repo=REPO, issue=11460)
  assert duplicates_closed_present(body)
  assert check_fr_implementer_pr_body(body, repo=REPO, issue=11460) == []


def test_short_closes_hash_only_is_not_full_form():
  body = "Closes #11460\nDuplicates closed: none\n"
  assert not full_form_closes_origin(body, repo=REPO, issue=11460)
  errs = check_fr_implementer_pr_body(body, repo=REPO, issue=11460)
  assert any("full-form" in e.lower() or "owner/repo" in e.lower() for e in errs)


def test_refs_only_does_not_satisfy_closes():
  body = (
    f"Refs {REPO}#11460\n\nDuplicates closed: none (searched: x)\n"
  )
  errs = check_fr_implementer_pr_body(body, repo=REPO, issue=11460)
  assert any("Closes" in e for e in errs)


def test_bob_worker_doc_mentions_fr_pr_body_gate():
  doc = (ROOT / "bob" / "docs" / "bob-worker.md").read_text(encoding="utf-8-sig")
  assert "fr_pr_body_gate.py" in doc
  assert "13730" in doc or "Refs owner/repo" in doc