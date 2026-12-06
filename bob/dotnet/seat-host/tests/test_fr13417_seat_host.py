"""FR #13417: the ear sends !bored as the seat nick and starts seats itself."""
import os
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


def test_spawn_composes_only_loaded_mef_seat_types():
    root = HOST.parents[1]
    cursor = root / "seats" / "cursor" / "BobEar.Seat.Cursor.csproj"
    copilot = root / "seats" / "copilot" / "BobEar.Seat.Copilot.csproj"
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    subprocess.check_call(["dotnet", "build", str(cursor), "-c", "Release", "-v", "q"])
    subprocess.check_call(["dotnet", "build", str(copilot), "-c", "Release", "-v", "q"])
    out_dir = HOST.parent / "bin" / "Release" / "net8.0"
    for project in (cursor, copilot):
        built = project.parent / "bin" / "Release" / "net8.0" / (project.stem + ".dll")
        assert built.is_file(), built
        target = out_dir / built.name
        target.write_bytes(built.read_bytes())
    env = dict(**os.environ)
    env["BOB_EAR_SPAWN_DRY"] = "1"
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "HostChecks", "spawn"],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "cursor=marchhare-cursor1,marchhare-cursor2" in out
    assert "copilot=marchhare-copilot1" in out
    assert "cloud=none" in out
    assert "loaded=cursor,copilot" in out or "loaded=copilot,cursor" in out
    assert "distinct=yes" in out
    assert "script=no" in out
    assert "running-cursor=2" in out
    assert "running-copilot=1" in out
    assert "start-dry=marchhare-cursor1 type=cursor" in out
    assert "start-dry=marchhare-copilot1 type=copilot" in out
    assert "launcher=SeatSession" in out
    assert "launcher-cloud=no" in out
    assert "runtime=net8" in out
    starter = (HOST.parent / "SeatStarter.cs").read_text(encoding="utf-8")
    assert "python" not in starter.lower()
    assert "start.py" not in starter
    assert "marchhare-cloud" not in out
    host_src = (HOST.parent / "LiveEar.cs").read_text(encoding="utf-8")
    assert "CloudSeats" not in host_src
    assert "ear_cloud_workers" not in host_src


def test_irc_seat_is_net8_and_says_the_reason():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "HostChecks", "seat"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "sentence=The term 'agent.exe' is not recognized as a command" in out
    assert "signin=Choose a sign-in method" in out
    assert "auth=yes" in out
    assert "dacl=same" in out
    assert "nick=yes" in out
    assert "bob-model=composer-2.5" in out
    assert "bob-agent=Bob" in out
    assert "bob-cli=Grok Build" in out
    assert "start-grok-build=yes" in out
    assert "copilot-model=gpt-5.3-codex" in out
    assert "helo=yes" in out
    session = (HOST.parent / "SeatSession.cs").read_text(encoding="utf-8")
    wire = (HOST.parent / "SeatWire.cs").read_text(encoding="utf-8")
    assert "SeatModels.For" in session
    assert "composer-2.5" not in session
    assert "composer-2.5" not in wire
    assert "build=match" in out
    assert "bored=yes" in out
    assert "ack=yes" in out
    assert "reason=yes" in out
    assert "nack-reason=yes" in out
    assert "nack-bored=yes" in out
    assert "minute-bored=2" in out
    assert "digest-idle-before=yes" in out
    assert "digest-start=yes" in out
    assert "digest-remove=yes" in out
    assert "pool-first=yes" in out
    assert "pool-skip=yes" in out
    assert "pool-minute=yes" in out
    assert "pool-remaining=72" in out
    assert "reconcile-gone=yes" in out
    assert "not-run=no" in out
    assert "code=no" in out
    assert "python=no" in out
    assert "runtime=net8" in out


def test_workflow_scopes_the_seat_host():
    workflow = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "build-bob-ear-seat-host.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/seat-host/tests" in text
