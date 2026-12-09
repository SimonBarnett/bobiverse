"""MRB #12253: pin bundled harvest monitor cycle26 lessons before harvest-lessons-eof."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

WRONG_BOOK_TIP = "<!-- harvest-tip:intake-in_ens_b5974e5051e8 -->"

LESSONS = (
    (
        "<!-- harvest-tip:intake-in_2171a6adef354733 -->",
        "find_upward_file; Path.parents[3] raises IndexError",
    ),
    (
        "<!-- harvest-tip:intake-in_745f741c3d574972 -->",
        "surface channel failed / h2 protocol",
    ),
    (
        "<!-- harvest-tip:intake-in_83c62ac4724a466e -->",
        "github_rate_limit remaining hits 0",
    ),
    (
        "<!-- harvest-tip:intake-in_e9c95e9bb4164685 -->",
        "prune C:\\ai\\cloud-worktrees via git worktree remove",
    ),
    (
        "<!-- harvest-tip:intake-in_ens_76c893de41c5 -->",
        "Do not Install-JeevesWalrusWinRm -SiYes when gitjobs.Ci has zero",
    ),
    (
        "<!-- harvest-tip:intake-in_ee8979f3ad7e4093 -->",
        "Invoke-JeevesMonitorCheck in its own process",
    ),
    (
        "<!-- harvest-tip:intake-in_ens_327f2d2818bd -->",
        "ircbob_ear ENOSPC can stay EXIT1 on historical stderr while FreeGB is healthy",
    ),
)


def test_mrb12253_bored_mute_tip_not_in_harvest_skill():
    text = HARVEST.read_text(encoding="utf-8")
    assert WRONG_BOOK_TIP not in text
    assert "Non-chair monitor: ear-relay" not in text


def test_mrb12253_harvest_lessons_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    eof = text.index("<!-- harvest-lessons-eof -->")
    prev = -1
    for tip, needle in LESSONS:
        assert tip in text
        pos = text.index(tip)
        assert pos < eof
        assert pos > prev
        prev = pos
        window = text[pos : pos + 400]
        assert needle in window