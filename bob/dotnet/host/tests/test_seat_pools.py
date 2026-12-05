"""Bare !seats reads the cursor weekly percent and the copilot pool word."""
import subprocess
from pathlib import Path

CSPROJ = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"


def test_digest_pools_and_observation_fallback():
    subprocess.check_call(["dotnet", "build", str(CSPROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(CSPROJ), "-c", "Release", "--no-build", "--", "--self-check", "PoolChecks"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "cursor=97" in out
    assert "copilot=0 left 0% of 2343" in out
    assert "unlimited" not in out.split("copilot=", 1)[-1].splitlines()[0]
    assert "Available" not in out
    assert "bool-cursor=none" in out
    assert "exhausted=0 left" in out
    assert "missing-cursor=none" in out
    assert "missing-copilot=unknown" in out
    assert "observed=12 left 30% of 40" in out
