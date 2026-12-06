"""FR #13641: .NET seat ends a dead IRC link and reconciles digest from NAMES only."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
SESSION = HOST.parent / "SeatSession.cs"
DIGEST = HOST.parent / "SeatDigest.cs"


def test_fr13641_seat_transport_and_digest_reconcile():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    session = SESSION.read_text(encoding="utf-8")
    assert "TransportWhy" in session
    assert "BOB_EAR_SEAT_RECV_IDLE_S" in session
    assert "pendingHandback" in session
    digest = DIGEST.read_text(encoding="utf-8")
    reconcile_body = digest.split("Reconcile", 1)[1].split("public static IEnumerable<string> LiveNicks", 1)[0]
    assert "foreach (var nick in LiveNicks())" not in reconcile_body
    assert "present.Add" not in reconcile_body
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
            "seat-link",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "recv-idle-default=150" in out
    assert "digest-roster-only=yes" in out
    assert "transport-silent=yes" in out
    assert "reconcile-local-ghost=yes" in out