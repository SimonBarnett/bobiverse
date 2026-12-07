"""MRB #13742 (flamingo-cursor2): SeatUserChecks exports must load WTS on Windows seats."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"


def test_wts_exports_self_check_live_load_on_windows():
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
    if sys.platform == "win32":
        assert "wts-load-live=yes" in out, out
    else:
        assert "wts-load-live=skip" in out