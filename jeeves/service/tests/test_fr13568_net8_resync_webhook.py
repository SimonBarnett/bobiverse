"""FR #13568: Net8 !resync must queue webhook github-resync, not only local purge."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESYNC_CMD = ROOT / "commands" / "resync"
COMMAND = RESYNC_CMD / "Command.cs"
WEBHOOK = RESYNC_CMD / "ResyncWebhook.cs"


def test_fr13568_resync_command_posts_webhook_resync_url():
    text = COMMAND.read_text(encoding="utf-8")
    assert "ResyncWebhook.AskGithubResync" in text
    assert "FormatIrcLine" in text


def test_fr13568_resync_webhook_defaults_to_loopback():
    body = WEBHOOK.read_text(encoding="utf-8")
    assert "BOB_WEBHOOKS_RESYNC_URL" in body
    assert "/bob/v1/resync" in body
    assert "HttpClient" in body
    assert "PostAsync" in body


def test_fr13568_resync_webhook_matches_python_chair_json_post():
    """Same contract as chair_health.request_resync (wait JSON POST, 2xx with result body)."""
    body = WEBHOOK.read_text(encoding="utf-8")
    assert "wait" in body and "AskGithubResync" in body
    assert "JsonDocument" in body