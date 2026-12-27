"""FR #14896: idle agent-host must not suppress grok usage --json indefinitely."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
GROK_LIVE = HOST.parent / "GrokLiveSession.cs"


def test_fr14896_grok_live_session_idle_agent_host_pins():
    src = GROK_LIVE.read_text(encoding="utf-8")
    assert "FR #14896" in src
    assert 'GetProcessesByName("agent-host")' not in src
    assert "only grok.exe blocks" in src


def test_fr14896_pool_grok_usage_idle_agent_host_self_check():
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
            "pool-grok-usage-idle-agent-host",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "pool-grok-idle-agent-host=yes" in out
    assert "pool-grok-idle-agent-host-skip=no" in out