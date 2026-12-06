"""FR #12338: chair worker-event tests exercise claim-queue !bored (not gitlocal-only)."""
from __future__ import annotations

from repo_layout import REPO

CHAIR_EVENTS = REPO / "jeeves" / "tests" / "test_chair_worker_events.py"


def test_fr12338_chair_fixture_sets_bob_gitlocal_off():
    text = CHAIR_EVENTS.read_text(encoding="utf-8")
    assert 'monkeypatch.setenv("BOB_GITLOCAL_OFF", "1")' in text