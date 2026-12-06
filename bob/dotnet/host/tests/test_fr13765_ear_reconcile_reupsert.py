"""FR #13765: ear reconcile re-posts last worker-work when IRC seat is missing from digest."""

import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"
DIGEST = HOST.parent / "SeatDigest.cs"


def test_fr13765_source_tracks_last_worker_post():
    text = DIGEST.read_text(encoding="utf-8")
    assert "LastWorkerPost" in text
    reconcile_body = text.split("public static void Reconcile", 1)[1].split("public static IEnumerable<string> LiveNicks", 1)[0]
    assert "digest reconcile missing" in reconcile_body
    assert "re-upsert" in reconcile_body


def test_fr13765_reconcile_reupsert_self_check():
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
            "reconcile-reupsert",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "reconcile-reupsert=yes" in out
    assert "doing-reupsert=yes" in out
    assert "idle-reupsert=yes" in out
    assert "invented-job=no" in out