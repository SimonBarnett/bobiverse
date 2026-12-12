"""FR #14419: skill pins confirming !focus via digest-home focus.json, not cmd-trace alone."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

COMMANDS = ROOT / "jeeves/.grok/skills/bobiverse-jeeves-commands/SKILL.md"


def _utf8(p: Path) -> str:
    raw = p.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {p}"
    return raw.decode("utf-8")


def test_fr14419_commands_skill_focus_json_confirm_playbook():
    t = _utf8(COMMANDS)
    assert "FR #14419" in t
    assert "digest-home" in t and "focus.json" in t
    assert "cmd-trace.log" in t
    assert "PRIVMSG #bobiverse :!focus medium owner/repo" in t
    assert "PRIVMSG #bobiverse :!resync" in t
    assert "FR #14416" in t
    assert "SimonBarnett/hours-mcp" in t
    assert "DEFAULT_MEDIUM_FOCUS_REPOS" in t