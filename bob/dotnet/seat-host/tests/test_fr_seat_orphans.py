"""A new seat start kills agent.exe left behind for that nick's prompt.txt."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
SESSION = HOST.parent / "SeatSession.cs"


def test_seat_orphans_killed_before_launch():
    session = SESSION.read_text(encoding="utf-8")
    launch = session.split("string Launch(", 1)[1].split("readonly record struct Launched", 1)[0]
    assert "SeatOrphans.Terminate(nick, 0)" in launch
    assert launch.index("SeatOrphans.Terminate(nick, 0)") < launch.index("SeatUser.Start(")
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
            "HostChecks",
            "seat-orphans",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "ok" in out
