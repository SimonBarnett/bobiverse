"""FR #10463: digest lock lesson lives in bobiverse-bob-troubleshooting, not harvest."""
from __future__ import annotations

from repo_layout import REPO


def test_fr10455_digest_lesson_in_bob_troubleshooting_skill():
    path = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert "purge_dead_holder" in text
    assert "DigestLockBusy" in text
    assert "FR #10455" in text


def test_fr10463_lesson_not_in_harvest_skill():
    path = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert "in_ens_5c20e574ec75" not in text