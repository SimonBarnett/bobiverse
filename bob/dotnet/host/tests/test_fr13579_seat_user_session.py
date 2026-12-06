"""FR #13579: net8 ear picks RDP session when console has no token."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"


def run(*args: str) -> str:
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "SeatUserChecks", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_session_selection_policy():
    out = run("select")
    assert "console-wins=yes" in out
    assert "rdp-fallback=yes" in out
    assert "no-token=yes" in out
    assert "skip-session0=yes" in out
    assert "skip-disconnected=yes" in out
    assert "wire-text=yes" in out
    assert "raw-wts-start=no" in out


def test_giveup_wire_reason():
    out = run("wire")
    assert "ack=yes" in out
    assert "giveup-reason=yes" in out
    assert "raw-win32=yes" in out
    assert "ack-before-giveup=yes" in out
    assert "bored-after=yes" in out