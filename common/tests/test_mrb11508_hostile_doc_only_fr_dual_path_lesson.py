"""MRB #11508: doc-only FR harvest lesson (orphan bullet from closed #11506)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
WEBHOOKS = ROOT / "jeeves" / "docs" / "webhooks.md"
NEW_HOOK = ROOT / "jeeves" / "tools" / "New-BobGitWebhook.ps1"

ANCHOR = "<!-- harvest-tip:intake-in_ens_3a01f6932cba -->"
NEEDLE = "Doc-only FRs after a product merge"
SINGLE_PATH_LINE = "Git hooks must target **`/bob/v1/git`**, never `/bob/v1/report`."
DUAL_PATH_SNIPPET = "`/bob/v1/github`"


def test_mrb11508_harvest_doc_only_fr_dual_path_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 320]
    assert NEEDLE in window
    assert "dual-path pytest" in window
    assert "New-BobGitWebhook.ps1" in window


def test_mrb11508_single_git_path_fr_pins_referenced_by_lesson():
    doc = WEBHOOKS.read_text(encoding="utf-8")
    assert DUAL_PATH_SNIPPET not in doc
    assert SINGLE_PATH_LINE in doc
    hook = NEW_HOOK.read_text(encoding="utf-8")
    assert "https://bob.ntsa.uk/bob/v1/git" in hook
    assert "/bob/v1/github" not in hook
    assert (ROOT / "jeeves" / "tests" / "test_fr11435_webhooks_dual_git_paths.py").is_file()
    assert (ROOT / "jeeves" / "tests" / "test_fr11492_webhooks_doc_single_git_path.py").is_file()