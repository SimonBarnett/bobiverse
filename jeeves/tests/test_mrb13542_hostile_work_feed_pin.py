"""Hostile pins for MRB #13542 / FR #13548 (docs/mrb-13542 work feed held-predecessor)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO, ROOT

JEEVES = REPO / "jeeves"
COMMON_TESTS = ROOT / "common" / "tests"


def test_mrb13542_docs_pin_file_exists():
    text = (JEEVES / "docs" / "mrb-13542.md").read_text(encoding="utf-8-sig")
    assert "/gitlocal/work" in text
    assert "hold" in text.lower()
    assert "fail-closed" in text.lower() or "fail closed" in text.lower()
    assert "queue.json" in text
    assert "#13542" in text
    assert "NextFromWork" in text


def test_mrb13542_hostile_work_feed_modules_named():
    assert (COMMON_TESTS / "test_fr13540_work_held_predecessor.py").is_file()
    src = (COMMON_TESTS / "test_fr13540_work_held_predecessor.py").read_text(encoding="utf-8")
    assert "test_work_list_drops_child_of_held_predecessor" in src
    assert "test_github_issue_held_fails_closed" in src
    doc = (JEEVES / "docs" / "mrb-13542.md").read_text(encoding="utf-8-sig")
    assert "test_fr13540_work_held_predecessor.py" in doc


def test_mrb13542_gitjobs_connection_documents_work_feed():
    conn = (JEEVES / "docs" / "gitjobs-connection.md").read_text(encoding="utf-8-sig")
    assert "hold" in conn.lower() and "/gitlocal/work" in conn
    assert "fail" in conn.lower()


def test_mrb13542_jeeves_commands_work_feed_no_queue_fallback():
    cmds = (JEEVES / "docs" / "jeeves-commands.md").read_text(encoding="utf-8-sig")
    assert "13540" in cmds or "13542" in cmds
    assert "/gitlocal/work" in cmds
    assert "queue.json" in cmds


def test_mrb13542_digest_doc_offer_path_mentions_work_feed():
    digest = (JEEVES / "docs" / "fr-digest-vs-hold-vs-depends-on.md").read_text(encoding="utf-8-sig")
    assert "/gitlocal/work" in digest
    assert "13540" in digest