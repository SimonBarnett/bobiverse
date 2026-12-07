"""FR #13840: QUIT after ACK must release the bored offer pin."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "Jeeves.Host"
STATUS_FACTS = HOST / "StatusFacts.cs"
IRCLINK = HOST / "IrcLink.cs"


def _disk_queue_region(src: str) -> str:
    match = re.search(
        r"sealed class DiskQueue : IQueueEngine\s*\{(.*)\n    sealed class DiskRoster",
        src,
        re.DOTALL,
    )
    assert match, "DiskQueue region not found"
    return match.group(1)


def test_fr13840_accept_does_not_clear_pending_before_quit():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    disk = _disk_queue_region(src)
    accept = re.search(r"public string Accept\(SeatView seat.*?\n        \}", disk, re.DOTALL)
    assert accept, "DiskQueue.Accept not found"
    body = accept.group(0)
    assert "NoteAck" not in body
    assert "ClearPending" not in body
    assert "Pending.Remove" not in body
    assert "public static void NoteAck" not in src
    assert "public static void ClearPending(string nick)" in src
    finish = re.search(r"public string Finish\(SeatView seat.*?\n        \}", disk, re.DOTALL)
    assert finish, "DiskQueue.Finish not found"
    assert "ClearPending(seat.Nick)" in finish.group(0)
    drop = src.split("public static bool DropPending", 1)[1].split("public static void KeepIssued", 1)[0]
    assert "ReleaseOffer(row.Repo, row.Kind, row.Number)" in drop
    irc = IRCLINK.read_text(encoding="utf-8")
    assert "StatusFacts.DropPending(gone)" in irc


def test_fr13840_quit_after_ack_releases_offer_self_check():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "bored-reply"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = proc.stdout
    assert "quit-release=true" in out
    assert "quit-pinned=" in out
    # FR #14016: NextFromWork may heal InFlight pins and surface the held row before DropPending.
    assert "quit-after-release=FR SimonBarnett/bobiverse#3" in out