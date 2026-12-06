"""FR #13431: !help reads Syntax and Help exports only in the ear's own channel."""
import shutil
import subprocess
import tempfile
from pathlib import Path

DRIVER = Path(__file__).resolve().parent / "Driver" / "BobEar.Help.Driver.csproj"
HELP = Path(__file__).resolve().parents[1] / "BobEar.Command.Help.csproj"
SEATS = Path(__file__).resolve().parents[3] / "commands" / "seats" / "BobEar.Command.Seats.csproj"


def run(*args: str) -> str:
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(DRIVER), "-c", "Release", "-v", "q", "--", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_help_project_does_not_reference_the_host():
    text = HELP.read_text(encoding="utf-8")
    assert "BobEar.Host" not in text


def test_shop_replies_come_from_exports():
    listed = run("list")
    assert "!help !help | !help <command>" in listed
    assert "!seats !seats | !seats <type> ON" in listed
    assert "Seat Types: grok | copilot | cursor" in listed
    source = HELP.read_text(encoding="utf-8")
    assert '"cursor"' not in source
    assert '"copilot"' not in source
    assert "{machine}-cursorNN" not in listed
    assert "blank" not in listed
    one = run("one")
    assert "!seats | !seats <type> ON | !seats <type> OFF | !seats <type> <n>" in one
    assert "Sets one seat pool." in one
    seat = run("seat")
    assert "{machine}-cursorNN" in seat
    assert "Ear maintains the cursor seat." in seat
    unknown = run("unknown")
    assert unknown.startswith("usage: !help | !help <command>")
    assert "!seats" in unknown
    silent = run("silent")
    assert "lines=0" in silent
    pm = run("pm")
    assert "lines=0" in pm
    assert "!help !help | !help <command>" not in pm


def test_real_command_dll_exports_are_listed():
    subprocess.check_call(["dotnet", "build", str(HELP), "-c", "Release", "-v", "q"])
    subprocess.check_call(["dotnet", "build", str(SEATS), "-c", "Release", "-v", "q"])
    with tempfile.TemporaryDirectory() as tmp:
        for project in (HELP, SEATS):
            dll = next((project.parent / "bin").rglob(project.stem + ".dll"))
            shutil.copy(dll, Path(tmp) / dll.name)
        out = run("from-dll", tmp)
    assert "!seats !seats | !seats <type> ON" in out
    assert "!help !help | !help <command>" in out


def test_workflow_scopes_help_only():
    workflow = Path(__file__).resolve().parents[5] / ".github" / "workflows" / "build-bob-ear-cmd-help.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/commands/help" in text
    assert "BobEar.Host" not in text.split("pytest")[-1]
