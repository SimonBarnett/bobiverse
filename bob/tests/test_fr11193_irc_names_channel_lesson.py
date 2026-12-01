"""FR #11193: harvest lesson cites real dotnet NAMES channel tests, not WssAgpkSessionTests."""
from __future__ import annotations

from pathlib import Path

def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_fr11193_skill_lesson_cites_names_channel_tests():
    skill = _repo_root() / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "IrcSessionNamesChannelArgsTests" in text
    assert "WssAgpkSessionTests" in text and "#11055" in text


def test_fr11193_names_channel_test_file_exists():
    path = (
        _repo_root()
        / "airc"
        / "dotnet"
        / "AircServiceNet"
        / "AircServiceNet.Tests"
        / "IrcSessionNamesChannelArgsTests.cs"
    )
    assert path.is_file()
    body = path.read_text(encoding="utf-8")
    assert "353" in body and "366" in body


def test_fr11193_wss_agpk_tests_not_on_main():
    """WssAgpkSessionTests is FR #11055 tip-only until that PR merges."""
    root = _repo_root()
    hits = list(root.glob("**/WssAgpk*.cs"))
    assert not hits, f"unexpected on main before #11055: {hits}"