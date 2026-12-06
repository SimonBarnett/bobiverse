# -*- coding: utf-8 -*-
"""FR #13807: chair command resync tests must not hit live BobWebhooks (CI WinError 10061)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_chair_commands_020_stubs_resync_webhook():
    text = (ROOT / "jeeves" / "tests" / "test_chair_commands_020.py").read_text(encoding="utf-8")
    assert "chair_health.urllib.request" in text and "urlopen" in text
    assert "github_resync: ok" in text
    assert "GitHub FR/MRB re-sync queued" not in text.split("def test_resync")[1].split("def ")[0]