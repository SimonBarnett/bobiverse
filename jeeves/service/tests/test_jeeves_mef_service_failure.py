"""Service stop and a host fault each log and file one intake."""
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "Jeeves.Host" / "Jeeves.Host.csproj"
SRC = Path(__file__).resolve().parents[1] / "Jeeves.Host" / "FailurePath.cs"


def test_service_stop_and_fault_are_deduped():
    text = SRC.read_text(encoding="utf-8")
    assert "Intake" in text
    assert "Log" in text
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "failure"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert out.count("service-stop") == 1
    assert "service:reader:IOException" in out
