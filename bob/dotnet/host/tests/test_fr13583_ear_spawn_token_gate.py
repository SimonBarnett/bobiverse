"""FR #13583: net8 ear must not start a seat type when that pool has no tokens."""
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


def test_ensure_stored_skips_spawn_when_cursor_pool_is_empty():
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
    assert "has-cursor-zero=no" in out
    assert "has-copilot-zero=no" in out
    assert "has-cursor-pos=yes" in out
    assert "has-cursor-unknown=no" in out
    assert "has-copilot-exhausted=no" in out
    assert "has-copilot-pos=yes" in out
    assert "stored-after-skip=2" in out
    assert "running-after-skip=0" in out
    assert "spawn-skip-log=yes" in out
    assert "skip-log-once=yes" in out