"""MRB #13742: WTS imports must not rely on default P/Invoke names (Wts* vs WTS*)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "BobEar.Host" / "SeatUserSession.cs"


def test_wts_dllimport_lines_pin_entrypoint_not_method_name():
    text = SRC.read_text(encoding="utf-8")
    needles = (
        'EntryPoint = "WTSGetActiveConsoleSessionId"',
        'EntryPoint = "WTSEnumerateSessions"',
        'EntryPoint = "WTSFreeMemory"',
        'EntryPoint = "WTSQueryUserToken"',
    )
    for needle in needles:
        assert needle in text, f"missing explicit export pin {needle}"
    assert "WtsGetActiveConsoleSessionId" not in text