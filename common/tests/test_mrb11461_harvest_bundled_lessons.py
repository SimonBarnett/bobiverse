"""MRB #11461: pin bundled harvest lessons before harvest-lessons-eof."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = (
    (
        "<!-- harvest-tip:intake-in_1d48fc9656804816 -->",
        "publish Invoke-BobiverseScExe/Invoke-BobiverseServiceScViaSystem",
        "Get-Command at Import entry",
    ),
    (
        "<!-- harvest-tip:intake-in_26cb5cd0a6ba4cdd -->",
        "ear_cloud_workers-parity start-config.json before HELO",
        "supervisor tick test",
    ),
    (
        "<!-- harvest-tip:intake-in_2d51f172277243b6 -->",
        "Airc MSI flatten puts control scripts in scripts\\",
        "Dns.GetHostAddresses",
    ),
    (
        "<!-- harvest-tip:intake-in_34b15cce349b42c1 -->",
        "delete focus_ignore.parse_copilot_cmd",
        "test_fr10063",
    ),
    (
        "<!-- harvest-tip:intake-in_4597d42f818f4bae -->",
        "Ear copilot: fold when DIRTY",
        "before PASS push",
    ),
    (
        "<!-- harvest-tip:intake-in_bb273696dbda4064 -->",
        "systray Agents item maps to one vendored exe",
        "fails bob MSI CI",
    ),
    (
        "<!-- harvest-tip:intake-in_ens_d88abe9724a0 -->",
        "retry mrb_merge_gate --merge after ~5s",
        "comment list lags fresh PASS board",
    ),
)


def test_mrb11461_harvest_lessons_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, *needles in LESSONS:
        assert tip in text
        pos = text.index(tip)
        assert pos < eof
        window = text[pos : pos + 420]
        for needle in needles:
            assert needle in window


def test_mrb11461_airc_import_lesson_distinct_from_fr2928_neighbor():
    """Neighbor d103c1e is FR #2928 global publish; 1d48fc96 is Get-Command stamp check."""
    text = HARVEST.read_text(encoding="utf-8")
    assert "harvest-tip:intake-in_d103c1e224a5460c" in text
    assert "harvest-tip:intake-in_1d48fc9656804816" in text
    assert text.count("Invoke-BobiverseScExe") >= 1