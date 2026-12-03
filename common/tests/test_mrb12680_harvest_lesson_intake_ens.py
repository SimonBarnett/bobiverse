"""MRB #12680: pin intake bundle lessons (deduped) before harvest-lessons-eof."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = (
    (
        "<!-- harvest-tip:intake-in_b0f2e5009d9a47bd -->",
        "verify origin/main before merge; supersede-close when later PRs landed acceptance",
    ),
    (
        "<!-- harvest-tip:intake-in_2555cbca8ab64a65 -->",
        "mark-offered: direct queue stamp via bobcallback /bob/v1/offer",
    ),
    (
        "<!-- harvest-tip:intake-in_c8ef5b63a633432f -->",
        "digest_ci_auth_missing, not BLOCK_DIGEST_CI",
    ),
    (
        "<!-- harvest-tip:intake-in_dad614ff60c04856 -->",
        "FR93 pytest modules in CI, not only test_fr5",
    ),
)

REMOVED = (
    "<!-- harvest-tip:intake-in_9e5d9fa6d26849bb -->",
    "<!-- harvest-tip:intake-in_ens_3af0d31e9ec5 -->",
)


def test_mrb12680_harvest_lessons_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    eof = text.index("<!-- harvest-lessons-eof -->")
    prev = -1
    for tip, needle in LESSONS:
        assert text.count(tip) == 1, tip
        pos = text.index(tip)
        assert pos < eof
        assert pos > prev
        prev = pos
        window = text[pos : pos + 400]
        assert needle in window


def test_mrb12680_duplicate_reap_and_skill_dag_mrb_giveup_not_reintroduced():
    text = HARVEST.read_text(encoding="utf-8")
    for tip in REMOVED:
        assert tip not in text, tip
    assert text.count("<!-- harvest-tip:intake-in_ens_d024910155fa -->") == 1
