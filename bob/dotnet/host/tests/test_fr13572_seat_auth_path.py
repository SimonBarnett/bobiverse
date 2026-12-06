"""FR #13572: net8 ear weekly auth follows install stamp before Administrator fallback."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"


def run(*args: str) -> str:
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_stamp_precedence_and_utf16_marker():
    out = run("HostChecks", "authpath")
    assert "stamp-wins=yes" in out
    assert "missing-stamp-fallthrough=yes" in out
    assert "stamp-literal=yes" in out
    assert "stamp-utf16=yes" in out