"""FR #13740: SeatUserSession P/Invoke must use case-sensitive WTS export names."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"
SESSION_SRC = ROOT / "BobEar.Host" / "SeatUserSession.cs"


def test_fr13740_seat_user_session_source_wts_exports():
    text = SESSION_SRC.read_text(encoding="utf-8")
    assert "WTSGetActiveConsoleSessionId" in text
    assert "WTSEnumerateSessions" in text
    assert "WTSFreeMemory" in text
    assert "WTSQueryUserToken" in text
    assert "WtsGetActiveConsoleSessionId" not in text
    assert "WtsEnumerateSessions" not in text
    assert "WtsFreeMemory" not in text
    assert "WtsQueryUserToken" not in text


def test_fr13740_seat_user_checks_wts_exports():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        [
            "dotnet",
            "run",
            "--project",
            str(HOST),
            "-c",
            "Release",
            "--no-build",
            "--",
            "--self-check",
            "SeatUserChecks",
            "wts-exports",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "wts-exports=yes" in out