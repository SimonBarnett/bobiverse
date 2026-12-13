"""FR #14642: net bob-ear polls outbox while IRC is quiet and captures airc-replies.jsonl."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host"
CSPROJ = HOST / "BobEar.Host.csproj"
WSS = HOST / "WssIrcSession.cs"
AIRC = HOST / "AircReplies.cs"


def run_host_check(*args: str) -> str:
    subprocess.check_call(["dotnet", "build", str(CSPROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        [
            "dotnet",
            "run",
            "--project",
            str(CSPROJ),
            "-c",
            "Release",
            "--no-build",
            "--",
            "--self-check",
            "HostChecks",
            *args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    return out


def test_wss_session_starts_outbox_poll_loop_after_join():
    text = WSS.read_text(encoding="utf-8")
    assert "OutboxPollSeconds" in text
    assert "StartOutboxLoop" in text
    assert "ERROR outbox-loop" in text
    assert "joinedForOutbox" in text
    assert "AircReplies.Append" in text


def test_overlong_console_drop_writes_airc_replies_jsonl():
    out = run_host_check("outbox")
    assert "dropped=1" in out
    assert "airc-replies=yes" in out


def test_airc_replies_append_round_trip():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        blob = AIRC.read_text(encoding="utf-8")
        assert "airc-replies.jsonl" in blob
        # Exercise via HostChecks outbox (uses NoteOverlongConsoleDrop on long console line).
        proc = subprocess.run(
            [
                "dotnet",
                "run",
                "--project",
                str(CSPROJ),
                "-c",
                "Release",
                "--no-build",
                "--",
                "--self-check",
                "HostChecks",
                "outbox",
                str(home),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        path = home / "airc-replies.jsonl"
        assert path.is_file()
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(rows) >= 2
        assert rows[0]["from"].endswith("_console")
        assert "too_long" in rows[0]["body"]


def test_transcript_airc_reply_body_matches_python_contract():
    out = run_host_check("transcript")
    assert "airc=yes" in out
    transcript = run_host_check("transcript")
    assert "airc-stray=no" in transcript