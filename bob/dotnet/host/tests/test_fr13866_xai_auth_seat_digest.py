"""FR #13866: live shop seats and online digest survive dead xAI weekly refresh."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
DIGEST = HOST.parent / "SeatDigest.cs"
SESSION = HOST.parent / "SeatSession.cs"


def test_fr13866_remove_and_reconnect_source_pins():
    digest = DIGEST.read_text(encoding="utf-8")
    assert "digest remove skipped" in digest
    assert "ShopRoster.TryMembers" in digest.split("public static void Remove", 1)[1].split("public static bool PublishPool", 1)[0]
    session = SESSION.read_text(encoding="utf-8")
    assert "!owned || Volatile.Read(ref _running) == 0" in session


def test_fr13866_pool_still_online_on_auth_expired():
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
            "pool-weekly-error",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "pool-error-no-remaining-pct=yes" in out


def test_fr13866_remove_roster_guard_self_check():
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
            "remove-roster",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "remove-roster-guard=yes" in out


def test_fr13866_seat_reconnect_remove_self_check():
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
            "seat-reconnect-remove",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "seat-reconnect-remove=yes" in out