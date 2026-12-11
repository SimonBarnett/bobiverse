"""FR #14365: harvest lesson for walrus ircJeeves deploy pin + offer-gap unpin."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common/.grok/skills/harvest/SKILL.md"
LOG = ROOT / "common/docs/skill-harvest-log.md"


def _no_bom(path: Path) -> None:
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf"), path


def test_fr14365_harvest_skill_walrus_deploy_pin_lesson():
    text = HARVEST.read_text(encoding="utf-8")
    _no_bom(HARVEST)
    assert "#14365" in text or "#14359" in text
    assert "_REQUIRE_MACHINE_ISSUE_PINS" in text
    assert "_REQUIRE_MACHINE_ISSUE_UNPINS" in text
    assert 'task="MRB"' in text
    assert "infer_require_machine" in text


def test_fr14365_skill_harvest_log():
    text = LOG.read_text(encoding="utf-8")
    _no_bom(LOG)
    assert "#14365" in text
    assert "walrus" in text.lower()
    assert "ircJeeves" in text
    assert text.endswith("\n")
