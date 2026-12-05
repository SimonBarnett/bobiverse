"""FR #13417: the ear sends !bored as the seat nick and starts seats itself."""
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"


def test_bored_cadence_nicks_and_no_startworker_queue():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "BoredChecks"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "next=redqueen-cursor2" in out
    assert "drain=redqueen-cursor10,redqueen-cursor2" in out
    assert "bored=redqueen-cursor1 !bored" in out
    assert "while-ack=1" in out
    assert "missed-finish=1" in out
    assert "after-done=2" in out
    assert "before-cadence=2" in out
    assert "first-cadence=3" in out
    assert "next-cadence=4" in out
    assert "spawned=redqueen-cursor1" in out
    assert "queued=no" in out
    assert "identity=interactive-user" in out
    src = (HOST.parent / "SeatSupervisor.cs").read_text(encoding="utf-8")
    assert "startworker" in src
    assert "taskkill" not in src.lower()


def test_workflow_scopes_the_seat_host():
    workflow = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "build-bob-ear-seat-host.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/seat-host/tests" in text
