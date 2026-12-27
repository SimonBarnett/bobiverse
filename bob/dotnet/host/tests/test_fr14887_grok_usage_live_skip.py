"""FR #14887: skip grok usage --json while an interactive Grok CLI session is live."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"


def test_fr14887_pool_grok_usage_live_skip_self_check():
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
            "pool-grok-usage-live-skip",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "pool-grok-usage-live-skip=yes" in out
    assert "pool-grok-live-skip-log=yes" in out
    assert "pool-grok-live-carry=yes" in out