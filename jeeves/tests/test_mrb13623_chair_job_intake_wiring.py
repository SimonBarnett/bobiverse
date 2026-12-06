"""MRB #13623: chair tick WARN paths wire _warn_job_failure (hostile source pin)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHAIR = ROOT / "common" / "scripts" / "chair_health.py"


def test_chair_github_resync_failure_uses_warn_job_failure():
    text = CHAIR.read_text(encoding="utf-8")
    idx = text.index("def _resync")
    nxt = text.find("\n    def ", idx + 1)
    chunk = text[idx:] if nxt < 0 else text[idx:nxt]
    assert "_warn_job_failure(\"github-resync\", exc)" in chunk
    assert "WARN github-resync error:" not in chunk