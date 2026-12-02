"""A burst of missed !bored gets one answer, on the last line."""
from irc_agent import later_same_nick_bored


def _line(nick: str, body: str) -> bytes:
    return f":{nick}!u@h PRIVMSG #marchhare :{body}\r\n".encode()


def test_later_bored_from_same_nick():
    pending = _line("marchhare-cloud1", "!bored") + _line("flamingo-cloud1", "ACK")
    assert later_same_nick_bored(pending, "marchhare-cloud1") is True
    assert later_same_nick_bored(pending, "flamingo-cloud1") is False


def test_other_shop_text_is_not_a_later_bored():
    pending = _line("marchhare-cloud1", "ACK FR bobiverse #1")
    assert later_same_nick_bored(pending, "marchhare-cloud1") is False


def test_tagged_bored_counts():
    raw = b"@time=2026-12-01T00:00:00.000Z :marchhare-cloud1!u@h PRIVMSG #marchhare :!bored\r\n"
    assert later_same_nick_bored(raw, "MarchHare-cloud1") is True
