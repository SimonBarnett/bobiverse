"""FR #11492: webhooks.md and hook scripts document POST /bob/v1/git only (MRB #11443)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEBHOOKS = ROOT / "jeeves" / "docs" / "webhooks.md"
NEW_HOOK = ROOT / "jeeves" / "tools" / "New-BobGitWebhook.ps1"

SINGLE_PATH_LINE = "Git hooks must target **`/bob/v1/git`**, never `/bob/v1/report`."
DUAL_PATH_SNIPPET = "`/bob/v1/github`"


def test_fr11492_webhooks_no_dual_github_hook_path_in_doc():
    doc = WEBHOOKS.read_text(encoding="utf-8")
    assert DUAL_PATH_SNIPPET not in doc
    assert SINGLE_PATH_LINE in doc


def test_fr11492_new_bob_git_webhook_defaults_to_git_path():
    text = NEW_HOOK.read_text(encoding="utf-8")
    assert "https://bob.ntsa.uk/bob/v1/git" in text
    assert "/bob/v1/github" not in text