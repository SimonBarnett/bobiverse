"""FR #13738 digest: WTS P/Invoke entry points must match kernel32/wtsapi32 exports."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"
SRC = ROOT / "BobEar.Host" / "SeatUserSession.cs"


def test_wts_entry_point_names_in_source():
    text = SRC.read_text(encoding="utf-8")
    for needle in (
        'EntryPoint = "WTSGetActiveConsoleSessionId"',
        'EntryPoint = "WTSEnumerateSessions"',
        'EntryPoint = "WTSFreeMemory"',
        'EntryPoint = "WTSQueryUserToken"',
    ):
        assert needle in text, f"missing {needle} in SeatUserSession.cs"


def test_wts_select_logged_on_live_self_check():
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
            "exports",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "wts-entrypoints=yes" in out