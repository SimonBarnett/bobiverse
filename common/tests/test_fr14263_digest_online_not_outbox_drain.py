"""FR #14263: digest-online stuck-outbox lesson lives in bobiverse-bob-troubleshooting, not harvest."""
from __future__ import annotations

from repo_layout import REPO

NEEDLE = (
    "Digest online/lastSeen is not IRC presence: if outbox grows while pos~=len, "
    "Restart-Service ircBob then UTF8-rewrite outbox and reset outbox.txt.pos to 0"
)


def test_fr14263_lesson_in_bob_troubleshooting_skill():
    path = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert "in_ens_d9ce511be82d" in text


def test_fr14263_lesson_not_in_harvest_skill():
    path = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
    text = path.read_text(encoding="utf-8")
    assert "in_ens_d9ce511be82d" not in text
    assert NEEDLE not in text