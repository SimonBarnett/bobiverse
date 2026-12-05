"""FR #13419: cursor seat MEF builds without the host and prefights before the model."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "Driver" / "BobEar.Cursor.Driver.csproj"
PROJECT = ROOT / "BobEar.Seat.Cursor.csproj"


def run(mode: str) -> str:
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(DRIVER), "-c", "Release", "-v", "q", "--", mode],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_project_does_not_reference_the_host():
    text = PROJECT.read_text(encoding="utf-8")
    assert "BobEar.Host" not in text
    subprocess.check_call(["dotnet", "build", str(PROJECT), "-c", "Release", "-v", "q"])


def test_preflight_miss_does_not_start_or_zero_the_pool():
    missing = run("missing")
    assert "miss" in missing.splitlines()[0]
    assert "CommandNotFoundException" in missing
    assert "agent.cmd" in missing
    assert "writes=0" in missing
    assert "started=no" in missing
    assert "workspace path was empty" in run("workspace")
    assert "model list was empty" in run("models")
    assert "skill-dag MCP was down" in run("skill")
    ok = run("ok")
    assert ok.splitlines()[0] == "ok"
    assert "started=yes" in ok


def test_empty_fuel_zeros_only_cursor_and_help_is_exported():
    fuel = run("fuel")
    assert "cursor=0" in fuel
    assert "copilot=1" in fuel
    meta = run("meta")
    assert "cursor" in meta.splitlines()[0]
    assert "{machine}-cursorNN" in meta
    assert "help=yes" in meta
    assert "identity=interactive-user" in meta
    src = (ROOT / "CursorSeat.cs").read_text(encoding="utf-8")
    assert "SYSTEM" not in src


def test_workflow_does_not_build_the_host():
    workflow = Path(__file__).resolve().parents[5] / ".github" / "workflows" / "build-bob-ear-seat-cursor.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/seats/cursor" in text
    assert "BobEar.Host" not in text.split("pytest")[-1]
