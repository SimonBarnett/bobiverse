"""MRB #13742: folded tip keeps explicit EntryPoint pins and both export self-checks."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SESSION = ROOT / "BobEar.Host" / "SeatUserSession.cs"
CHECKS = ROOT / "BobEar.Host" / "Checks" / "SeatUserChecks.cs"


def test_seat_user_session_entrypoint_and_wts_names():
    text = SESSION.read_text(encoding="utf-8")
    for ep in (
        'EntryPoint = "WTSGetActiveConsoleSessionId"',
        'EntryPoint = "WTSEnumerateSessions"',
        'EntryPoint = "WTSFreeMemory"',
        'EntryPoint = "WTSQueryUserToken"',
    ):
        assert ep in text
    assert "static extern uint WTSGetActiveConsoleSessionId();" in text
    assert "WtsGetActiveConsoleSessionId" not in text


def test_seat_user_checks_exports_and_wts_exports_subcommands():
    text = CHECKS.read_text(encoding="utf-8")
    assert '"exports" => ExportCases(),' in text
    assert '"wts-exports" => WtsExports(),' in text