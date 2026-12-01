"""MRB #11020: pin bobiverse-bob-worker FR #10323 cursor-home profile bullet."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKER_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"

NEEDLE = (
    r"run_dir\cursor-home\` so parallel seats do not EPERM-race on shared `cli-config.json`"
)


def test_mrb11020_worker_skill_cursor_home_contiguous():
    raw = WORKER_SKILL.read_bytes()
    assert not raw.startswith(b"\ufeff")
    text = raw.decode("utf-8")
    assert "**Cursor profile (FR #10323):**" in text
    idx = text.index("**Cursor profile (FR #10323):**")
    window = text[idx : idx + 420]
    assert NEEDLE in window
    assert "seeds `cli-config.json` once from the machine profile" in window