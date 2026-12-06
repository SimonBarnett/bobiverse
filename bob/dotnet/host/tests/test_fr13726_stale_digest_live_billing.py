"""FR #13726: Cursor gate prefers live ear billing over stale local digest.json zero."""
import shutil
import subprocess
from pathlib import Path

DOTNET = Path(__file__).resolve().parents[2]
HOST = DOTNET / "BobEar.Host" / "BobEar.Host.csproj"
HOST_OUT = DOTNET / "BobEar.Host" / "bin" / "Release" / "net8.0"
SEAT_PROJECTS = (
    DOTNET / "seats" / "cursor" / "BobEar.Seat.Cursor.csproj",
    DOTNET / "seats" / "copilot" / "BobEar.Seat.Copilot.csproj",
)


def _stage_seat_plugins() -> None:
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    for proj in SEAT_PROJECTS:
        subprocess.check_call(["dotnet", "build", str(proj), "-c", "Release", "-v", "q"])
        out_dir = proj.parent / "bin" / "Release" / "net8.0"
        for dll in out_dir.glob("BobEar.*.dll"):
            shutil.copy2(dll, HOST_OUT)


def test_live_billing_restores_cursor_spawns_when_local_digest_is_zero():
    _stage_seat_plugins()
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
            "TokenGateChecks",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "publish-live99=yes" in out
    assert "live-cursor-pct=99" in out
    assert "local-digest-still-zero=yes" in out
    assert "spawn-after-live99=2" in out
    assert "stored-after-live99=2" in out
    assert "dry-start-count=2" in out
    assert "dry-start-repeat=same" in out
    assert "live-zero-blocks-local=closed" in out
    assert "malformed-clears-live=yes" in out
    assert "wrong-machine-live=none" in out
    assert "live-expired=yes" in out
    assert "post-fail-keeps-live=yes" in out
    assert "copilot-unchanged=yes" in out