"""FR #13420: copilot seat MEF is its own project and only zeros its own target."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "tests" / "Driver" / "BobEar.Copilot.Driver.csproj"
PROJECT = ROOT / "BobEar.Seat.Copilot.csproj"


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


def test_off_does_not_change_cursor_and_project_skips_the_host():
    text = PROJECT.read_text(encoding="utf-8")
    assert "BobEar.Host" not in text
    subprocess.check_call(["dotnet", "build", str(PROJECT), "-c", "Release", "-v", "q"])
    off = run("off")
    assert "copilot=0" in off
    assert "cursor=2" in off


def test_preflight_and_help():
    empty = run("empty")
    assert "miss" in empty.splitlines()[0]
    assert "copilot fuel is empty" in empty
    assert "writes=0" in empty
    assert run("ok").splitlines()[0] == "ok"
    meta = run("meta")
    assert "{machine}-copilotNN" in meta
    assert "help=yes" in meta
    assert "identity=interactive-user" in meta


def test_workflow_does_not_compile_the_host():
    workflow = Path(__file__).resolve().parents[5] / ".github" / "workflows" / "build-bob-ear-seat-copilot.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/seats/copilot" in text
    assert "BobEar.Host" not in text.split("pytest")[-1]
