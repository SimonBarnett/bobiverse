"""FR #13759: outbox append must not glue PRIVMSG lines when the file lacks a trailing newline."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "common" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(ROOT / "bob" / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "bob" / "scripts"))

import bob_worker as bw
import ear_cloud_workers as ecw
import irc_agent
import outbox_io

HELPER = SCRIPTS / "Add-BobiverseOutboxLine.ps1"
REPO = "SimonBarnett/bobiverse"


def test_outbox_io_detects_missing_trailing_newline(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    assert not outbox_io.outbox_needs_leading_newline(box)
    box.write_bytes(b"PRIVMSG #marchhare :DONE FR o/r#1 https://example/pull/1")
    assert outbox_io.outbox_needs_leading_newline(box)
    box.write_bytes(b"line\n")
    assert not outbox_io.outbox_needs_leading_newline(box)


def test_append_outbox_line_splits_glued_done_lines(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    box.write_text(
        f"PRIVMSG #marchhare :DONE FR {REPO}#13705 https://github.com/pull/1",
        encoding="utf-8",
    )
    bw.append_outbox_line(
        box, f"PRIVMSG #marchhare :DONE FR {REPO}#13632 https://github.com/pull/2"
    )
    text = box.read_text(encoding="utf-8")
    assert "pull/1\nPRIVMSG" in text
    assert "pull/1PRIVMSG" not in text


def test_write_outbox_line_splits_glued_lines(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    box.write_bytes(b"PRIVMSG #flamingo :DONE FR o/r#1 https://x/pull/1")
    irc_agent.write_outbox_line(box, "PRIVMSG #flamingo :DONE FR o/r#2 https://x/pull/2")
    text = box.read_text(encoding="utf-8")
    assert "pull/1\nPRIVMSG" in text


def test_append_seat_outbox_splits_glued_lines(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    box.write_text(
        f"PRIVMSG #marchhare :DONE FR {REPO}#13705 https://github.com/pull/1",
        encoding="utf-8",
    )
    ecw.append_seat_outbox(box, "#marchhare", f"DONE FR {REPO}#13632 https://github.com/pull/2")
    text = box.read_text(encoding="utf-8")
    assert "pull/1\nPRIVMSG" in text


def test_drain_unsent_adds_newline_before_glued_prev_tail(tmp_path: Path):
    """Reconnect flush must not re-glue a partial tail left in outbox.txt during drain."""
    path = tmp_path / "outbox.txt"
    path.write_text(
        f"PRIVMSG #marchhare :DONE FR {REPO}#1 https://example/pull/1\n",
        encoding="utf-8",
    )
    orig_ensure = bw.ensure_outbox

    def ensure_with_partial_tail(p: Path) -> Path:
        out = orig_ensure(p)
        if p == path and p.read_bytes() == b"":
            p.write_bytes(b"PRIVMSG #marchhare :PARTIAL_NO_NL")
        return out

    bw.ensure_outbox = ensure_with_partial_tail  # type: ignore[method-assign]

    class FailSay:
        shop = "#marchhare"

        def say(self, target, text):
            return False

    try:
        n = bw.drain_outbox(path, FailSay(), lambda m: None)
    finally:
        bw.ensure_outbox = orig_ensure  # type: ignore[method-assign]
    assert n == 0
    text = path.read_text(encoding="utf-8")
    assert "pull/1\nPRIVMSG" in text
    assert "PARTIAL_NO_NL\n" in text or "PARTIAL_NO_NL\nPRIVMSG" in text
    assert "PARTIAL_NO_NLPRIVMSG" not in text.replace("\n", "")


def test_ps_helper_splits_glued_lines(tmp_path: Path):
    assert HELPER.is_file()
    box = tmp_path / "outbox.txt"
    box.write_bytes(b"PRIVMSG #marchhare :DONE FR o/r#13705 https://example/pull/1")
    line = "PRIVMSG #marchhare :DONE FR o/r#13632 https://example/pull/2"
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(HELPER),
            "-Path",
            str(box),
            "-Line",
            line,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    text = box.read_text(encoding="utf-8")
    assert "pull/1\nPRIVMSG" in text