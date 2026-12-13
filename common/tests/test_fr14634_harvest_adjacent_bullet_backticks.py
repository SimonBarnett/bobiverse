"""FR #14634: harvest-tip folds must not strip adjacent bullet backticks (MRB #14623 class)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
TIP_NEEDLE = "intake-in_d709a9f5504d4fb2"
TITLE = "**Live gh MRB probe skip (FR #14607"


def test_fr14634_live_gh_probe_bullet_backticks_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP_NEEDLE in text
    bullet_start = text.index("- " + TITLE)
    assert bullet_start < eof
    bullet = text[bullet_start : text.index("\n", bullet_start)]
    assert "`gh pr view`" in bullet
    assert "`test_fr14568_*`" in bullet
    assert "`_gh_subprocess_env`" in bullet
    assert "`GH_FORCE_TTY=0`" in bullet
    assert "`pytest.skip`" in bullet
    assert "`common/.grok/skills/harvest`" in bullet
    assert "\test_fr14568" not in bullet
    assert "\t" not in bullet


def test_fr14634_harvest_fold_hygiene_playbook_pins_adjacent_restore():
    text = SKILL.read_text(encoding="utf-8")
    section = text[text.index("## Skill / markdown diff hygiene") : text.index("## Harvested MRB discipline")]
    assert "FR #14634" in section
    assert "origin/main" in section
    assert "test_fr14634_harvest_adjacent_bullet_backticks.py" in section