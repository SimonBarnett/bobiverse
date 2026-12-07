"""FR #13859: dead xAI refresh must still publish shop online and xai_weekly error."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SEAT_DIGEST = (
    Path(__file__).resolve().parents[1] / "dotnet" / "BobEar.Host" / "SeatDigest.cs"
)
HOST = SEAT_DIGEST.parent / "BobEar.Host.csproj"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr13859_publish_pool_merges_online_on_weekly_failure():
    text = _t(SEAT_DIGEST)
    fail = text.split("if (error != null || remaining is null)", 1)[1].split("var mid = machine.Trim()", 1)[0]
    assert "return false" not in fail
    assert "PublishWeeklyFailureMerge" in fail
    assert "return true" in fail


def test_fr13859_failure_merge_sets_grok_login_expired_and_action():
    text = _t(SEAT_DIGEST)
    body = text.split("static void PublishWeeklyFailureMerge", 1)[1].split(
        "static void StoreLiveBillingLocked", 1
    )[0]
    assert '["online"] = true' in body
    assert "XaiGrokLoginExpired" in body
    assert "error_action" in body
    assert "sign in once on" in body


def test_fr13859_pool_weekly_error_host_check_when_dotnet_sdk():
    if not shutil.which("dotnet"):
        return
    subprocess.check_call(
        ["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"],
        cwd=HOST.parent.parent.parent,
    )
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
            "pool-weekly-error",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "pool-error-merge=yes" in out
    assert "pool-error-online=yes" in out