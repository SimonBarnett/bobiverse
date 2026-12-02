"""FR #11750: gh api -f body=@file on WinPS posts literal path; skill documents workarounds."""
from pathlib import Path

from repo_layout import REPO


def test_gh_cli_windows_skill_api_body_atfile_pitfall():
    p = REPO / "common" / ".grok" / "skills" / "gh-cli-windows" / "SKILL.md"
    assert p.is_file()
    text = p.read_text(encoding="utf-8")
    assert "FR #11750" in text
    assert "body=@" in text or "body=@file" in text
    assert "literal" in text.lower()
    assert "--body-file" in text
    assert "--input" in text