"""Command throw files one intake, one log line per hit, and an announce."""
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "Jeeves.Host" / "Jeeves.Host.csproj"


def test_command_throw_intake_log_announce():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "failure"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "logs=" in out
    assert out.count("command:InvalidOperationException:boom") == 1
    assert "announces=" in out
    assert "service-stop" in out
