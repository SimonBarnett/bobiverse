"""MRB #11554: pin bored-replay + green-build harvest lessons in product skill books."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
JOB_IRC = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-irc" / "SKILL.md"
JEEVES_BUILD = REPO / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-agent-build" / "SKILL.md"

BORED_NEEDLE = "Do not answer a post-assign !bored with NAK busy"
BUILD_NEEDLES = (
    "later pushes on that branch do not run build-jeeves",
    "test_fr7478_webhook_docs_logo.py",
    "assert_jeeves_pyodbc_embed failed",
)


def test_mrb11554_bored_replay_lesson_contiguous():
    text = JOB_IRC.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    start = text.index("!bored after an assign repeats that job")
    window = text[start : start + 520]
    assert BORED_NEEDLE in window


def test_mrb11554_jeeves_build_green_lessons_contiguous():
    text = JEEVES_BUILD.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    start = text.index("Never compile Jeeves locally")
    window = text[start : start + 900]
    for needle in BUILD_NEEDLES:
        assert needle in window, needle