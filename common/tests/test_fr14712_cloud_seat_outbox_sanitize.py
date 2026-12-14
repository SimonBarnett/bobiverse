"""FR #14712: cloud seat IRC relay refuses polluted outbox lines and compacts files."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import ear_cloud_workers as ecw  # noqa: E402
from outbox_io import compact_outbox_wire_lines  # noqa: E402

DONE = (
    "PRIVMSG #redqueen :DONE FR SimonBarnett/bobiverse#14712 "
    "https://github.com/SimonBarnett/bobiverse/pull/1"
)
THINKING = "thinking The user wants me to read the failure output first."


def test_cloud_outbox_line_refuse_thinking():
    assert ecw.cloud_outbox_line_refuse(THINKING) == "non-wire bare line"
    assert ecw.cloud_outbox_line_refuse(DONE) is None


def test_compact_drops_thinking_keeps_privmsg(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    box.write_text("\n".join([DONE, THINKING, "Reading the job prompt."]) + "\n", encoding="utf-8")
    stats = compact_outbox_wire_lines(box)
    assert stats["rotated"] is True
    assert stats["dropped"] == 2
    assert stats["kept"] == 1
    assert DONE in box.read_text(encoding="utf-8")
    backups = list(tmp_path.glob("outbox.txt.polluted-*"))
    assert len(backups) == 1


def test_compact_skips_clean_small_file(tmp_path: Path):
    box = tmp_path / "outbox.txt"
    box.write_text(DONE + "\n", encoding="utf-8")
    stats = compact_outbox_wire_lines(box)
    assert stats["rotated"] is False
    assert stats["dropped"] == 0


def test_cloud_relay_and_assign_wire_compact_in_ear_cloud_workers():
    """Relay drain and post-assign paths must call the shared refuse gate (FR #14712)."""
    src = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")
    assert src.count("cloud_outbox_line_refuse(line)") >= 2
    assert "maybe_compact_seat_outbox(outbox, log, nick)" in src
    assert "outbox-refused" in src