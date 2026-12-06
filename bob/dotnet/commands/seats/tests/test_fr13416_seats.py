"""FR #13416: !seats lists loaded types and sets one pool."""
import subprocess
from pathlib import Path

DRIVER = Path(__file__).resolve().parent / "Driver" / "BobEar.Seats.Driver.csproj"
CSPROJ = Path(__file__).resolve().parents[1] / "BobEar.Command.Seats.csproj"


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


def test_plugin_does_not_reference_the_host():
    text = CSPROJ.read_text(encoding="utf-8")
    assert "BobEar.Host" not in text
    assert "BobEar.Contracts" in text


def test_bare_list_always_shows_both_pools():
    shown = run("must")
    lines = [line.strip() for line in shown.splitlines()]
    assert "cursor pool 97% left seats 0" in lines
    assert "copilot pool 0 left 0% of 2343 seats 0" in lines
    assert "Available" not in shown
    assert "unlimited" not in shown


def test_bare_list_and_single_type_changes():
    listed = run("list")
    lines = [line.strip() for line in listed.splitlines()]
    assert "cursor pool 40% left seats 1/2" in lines
    assert "copilot pool Available seats 0/1" in lines
    assert " | " not in listed
    changed = run("set")
    assert "ACK seats cursor max 1 draining redqueen-cursor10,redqueen-cursor2" in changed
    assert "copilot=0" in changed
    assert "cursor=1" in changed
    assert "ACK seats copilot max 0" in changed


def test_old_lines_unknown_and_off_shop_do_not_write():
    old = run("old")
    assert "usage: !seats | !seats <type> ON | !seats <type> OFF | !seats <type> <n>" in old
    assert "writes=0" in old
    silent = run("silent")
    assert "lines=0" in silent
    assert "writes=0" in silent
    unknown = run("unknown")
    assert "loaded: cursor" in unknown
    assert "writes=0" in unknown
    auth = run("auth")
    assert auth.count("NACK seats: not op") == 1
    assert "simon" not in auth
    assert "ACK seats cursor max 1 0/1" in auth


def test_on_restores_last_positive_and_help_export():
    on = run("on")
    assert "cursor=5" in on
    meta = run("meta")
    assert "!seats | !seats <type> ON" in meta
    assert "help=yes" in meta


def test_workflow_does_not_build_the_host():
    workflow = Path(__file__).resolve().parents[5] / ".github" / "workflows" / "build-bob-ear-cmd-seats.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/commands/seats" in text
    tail = text.split("pytest")[-1]
    assert "BobEar.Host" not in tail
