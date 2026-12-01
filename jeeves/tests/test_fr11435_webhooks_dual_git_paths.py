"""FR #11435: webhooks.md dual Git hook paths (chair /git, gitjobs /github)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEBHOOKS = ROOT / "jeeves" / "docs" / "webhooks.md"

STALE_ONLY_GIT = "Git hooks must target **`/bob/v1/git`**, never `/bob/v1/report`."


def test_fr11435_webhooks_dual_git_hook_paths():
    doc = WEBHOOKS.read_text(encoding="utf-8")
    assert STALE_ONLY_GIT not in doc
    start = doc.index("Git hooks must")
    paragraph = doc[start : start + 420]
    assert "`/bob/v1/git`" in paragraph
    assert "`/bob/v1/github`" in paragraph
    assert "New-BobGitWebhook.ps1" in paragraph
    assert "/bob/v1/report" in paragraph