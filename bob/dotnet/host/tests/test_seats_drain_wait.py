"""!seats drain waits until the current task finishes."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"


def test_drain_waits_for_the_current_task():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "HostChecks", "drain"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "drain-order=wait-then-stop" in out
    assert "busy=yes" in out
    assert "pong-while-task=yes" in out
    assert "still-on-task=yes" in out
    assert "no-bored-while-task=yes" in out
    assert "stopped-after-task=yes" in out
    assert "finished-then-stop=yes" in out
    assert "no-bored-after=yes" in out
