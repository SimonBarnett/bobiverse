"""Hostile pins for MRB #11565 / FR #11568 (docs/mrb-11565 quiet git webhook)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO, ROOT

JEEVES = REPO / "jeeves"
COMMON_TESTS = ROOT / "common" / "tests"


def test_mrb11565_docs_pin_file_exists():
    text = (JEEVES / "docs" / "mrb-11565.md").read_text(encoding="utf-8-sig")
    assert "announced is False" in text
    assert "push" in text.lower()
    assert "workflow_run" in text
    assert "CI complete" in text
    assert "#11565" in text


def test_mrb11565_hostile_apply_git_webhook_modules_named():
    assert (COMMON_TESTS / "test_mrb11565_quiet_git_announce.py").is_file()
    src = (COMMON_TESTS / "test_mrb11565_quiet_git_announce.py").read_text(encoding="utf-8")
    assert "test_push_webhook_updates_claim_path_without_fleet_announce" in src
    assert "test_workflow_run_success_enqueues_ci_complete" in src
    doc = (JEEVES / "docs" / "mrb-11565.md").read_text(encoding="utf-8-sig")
    assert "test_mrb11565_quiet_git_announce.py" in doc


def test_mrb11565_format_ci_helpers_still_pinned():
    src = (COMMON_TESTS / "test_quiet_git_announce.py").read_text(encoding="utf-8")
    assert "test_workflow_run_announces_ci_complete" in src
    assert "format_ci_fleet_line" in src


def test_mrb11565_apply_git_webhook_default_path_stamps_quiet():
    """Push/issue/pull paths stamp delivery and return announced=False (FR #3212 / MRB #11565)."""
    src = (ROOT / "common" / "scripts" / "bobreport.py").read_text(encoding="utf-8")
    start = src.index("def apply_git_webhook")
    end = src.find("\ndef ", start + 1)
    chunk = src[start:end]
    assert "gab.stamp_git_webhook(home)" in chunk
    assert "return GitWebhookOutcome(ok=True, announced=False)" in chunk
    assert "Do not repeat" in chunk