"""docs/mrb-10837: pin FR #10823 status-vs-alive report-only lesson in bobiverse-bob-troubleshooting."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TROUBLE = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
NEEDLE = (
    "status-vs-alive is report-only: never KillEngineTree when writerReason is "
    "status-vs-alive and engine.alive is healthy."
)


def test_mrb10837_troubleshooting_pins_status_vs_alive_report_only():
    raw = TROUBLE.read_bytes()
    assert raw[:3] != b"\xef\xbb\xbf"
    t = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in t
    assert "<!-- harvest-tip:intake-in_ea6e333c0296431d -->" in t
    assert NEEDLE in t
    idx = t.index(NEEDLE)
    window = t[idx : idx + len(NEEDLE) + 80]
    assert "KillEngineTree" in window