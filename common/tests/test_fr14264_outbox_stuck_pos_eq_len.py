"""FR #14264: digest-online false positive when outbox pos~EOF but body is huge / ear-deaf."""
from __future__ import annotations

from pathlib import Path

import irc_agent


def _write_outbox(path: Path, body: str, *, pos: int | None = None) -> None:
    data = body.encode("utf-8")
    path.write_bytes(data)
    if pos is None:
        pos = len(data)
    irc_agent.save_outbox_pos(path, pos)


def test_outbox_stuck_pos_eq_len_when_large_body_at_eof(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BOB_OUTBOX_STUCK_POS_EQ_LEN_MIN_BYTES", "100")
    monkeypatch.setenv("BOB_OUTBOX_STUCK_POS_EQ_LEN_TAIL", "32")
    out = tmp_path / "outbox.txt"
    junk = ("PRIVMSG #redqueen :seat error foo TypeError\n" * 40) + "tail\n"
    _write_outbox(out, junk)
    assert irc_agent.outbox_stuck_pos_eq_len_detected(out)


def test_outbox_stuck_pos_eq_len_not_when_pending_tail(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BOB_OUTBOX_STUCK_POS_EQ_LEN_MIN_BYTES", "50")
    monkeypatch.setenv("BOB_OUTBOX_STUCK_POS_EQ_LEN_TAIL", "8")
    out = tmp_path / "outbox.txt"
    body = "A" * 200 + "PENDING\n"
    irc_agent.save_outbox_pos(out, 50)
    out.write_bytes(body.encode("utf-8"))
    assert not irc_agent.outbox_stuck_pos_eq_len_detected(out)


def test_heal_outbox_stuck_resets_pos_and_drops_assign_spam(tmp_path: Path) -> None:
    out = tmp_path / "outbox.txt"
    lines = ["PRIVMSG #x :!assign seat FR SimonBarnett/bobiverse#1\n"] * 20
    lines.append("PRIVMSG #x :keep-me\n")
    _write_outbox(out, "".join(lines))
    res = irc_agent.heal_outbox_stuck_pos_eq_len(
        out, channel="#redqueen", ping_text="PRIVMSG #redqueen :ping\n"
    )
    assert res["healed"] is True
    assert res["backup"]
    assert Path(res["backup"]).is_file()
    text = out.read_text(encoding="utf-8")
    assert "!assign" not in text
    assert "ping" in text
    assert irc_agent.load_outbox_pos(out) == 0


def test_announce_seat_error_skips_when_outbox_stuck(tmp_path: Path, monkeypatch) -> None:
    import ear_cloud_workers as ecw

    monkeypatch.setenv("BOB_OUTBOX_STUCK_POS_EQ_LEN_MIN_BYTES", "500")
    install = tmp_path / "bob"
    (install / "home").mkdir(parents=True)
    out = install / "home" / "outbox.txt"
    junk = "PRIVMSG #rq :seat error\n" * 80
    _write_outbox(out, junk)
    calls: list[str] = []

    def _fake_write(_path, text, **kwargs):
        calls.append(text)
        return None

    import irc_agent as ia

    monkeypatch.setattr(ia, "write_outbox_line", _fake_write)
    ecw.announce_seat_error(install, "redqueen-cursor1", "TypeError", "ref")
    assert calls == []