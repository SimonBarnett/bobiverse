"""FR #13872: ear pool falls back to grok usage --json when billing refresh fails."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"


def test_fr13872_pool_grok_usage_self_check():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        [
            "dotnet",
            "run",
            "--project",
            str(HOST),
            "-c",
            "Release",
            "--no-build",
            "--",
            "--self-check",
            "HostChecks",
            "pool-grok-usage",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "pool-grok-usage=yes" in out
    assert "pool-grok-remaining=68" in out
    assert "pool-grok-source=yes" in out