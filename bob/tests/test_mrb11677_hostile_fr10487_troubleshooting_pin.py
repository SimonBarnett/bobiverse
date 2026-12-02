"""docs/mrb-11677: pin FR #10487 silent watchdog lesson in bobiverse-bob-troubleshooting."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TROUBLE = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
MARKER = "<!-- harvest-tip:intake-in_4d8b069a7d7a4c59 -->"
NEEDLE = (
    "FR #10487: reap wedged tool procs from live tray/worker health (Win32 taskkill), "
    "never nest PowerShell; worker IO counters backstop toolhelp cmdline gaps."
)


def test_mrb11677_troubleshooting_pins_fr10487_silent_watchdog():
    raw = TROUBLE.read_bytes()
    assert raw[:3] != b"\xef\xbb\xbf"
    text = raw.decode("utf-8")
    assert MARKER in text
    assert NEEDLE in text
    idx = text.index(NEEDLE)
    window = text[idx : idx + len(NEEDLE) + 40]
    assert "never nest PowerShell" in window
    assert "toolhelp cmdline gaps" in window