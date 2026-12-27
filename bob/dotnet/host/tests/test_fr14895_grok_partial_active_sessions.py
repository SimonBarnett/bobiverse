"""FR #14895: partly written active_sessions.json must still skip grok usage --json."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
GROK_LIVE = HOST.parent / "GrokLiveSession.cs"


def test_fr14895_grok_live_session_pins_partial_json_handling():
    src = GROK_LIVE.read_text(encoding="utf-8")
    assert "FR #14895" in src
    assert "JsonException" in src
    assert "AnyLivePidInPartialSessionsJson" in src


def test_fr14895_pool_grok_usage_partial_sessions_self_check():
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
            "pool-grok-usage-partial-sessions",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "pool-grok-partial-sessions=yes" in out
    assert "pool-grok-partial-listed-pid=yes" in out
    assert "pool-grok-partial-inflight=yes" in out