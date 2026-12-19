"""MRB #14786 hostile: success GUID warning and POST hub wiring."""

from __future__ import annotations

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def test_mrb14786_empty_guid_errmsg_before_posts():
    text = PROC.read_text(encoding="utf-8")
    assert "ERRMSG 906 WHERE :SEND = '' OR :SEND = '\\0'" in text
    assert "SELECT SQL.GUID INTO :SEND FROM DUMMY" in text
    idx = text.index("SELECT SQL.GUID INTO :SEND")
    assert "ERRMSG 906" in text[idx : idx + 400]


def test_mrb14786_success_warning_stamps_par1_with_send_guid():
    text = PROC.read_text(encoding="utf-8")
    assert ":PAR1 = :SEND" in text
    assert "WRNMSG 908" in text
    idx = text.index(":PAR1 = :SEND")
    tail = text[idx : idx + 120]
    assert "WRNMSG 908" in tail


def test_mrb14786_label_200_posts_json_via_wsclient():
    text = PROC.read_text(encoding="utf-8")
    start = text.index("LABEL 200")
    end = text.find("\nLABEL ", start + 1)
    chunk = text[start:end] if end != -1 else text[start:]
    assert "EXECUTE WSCLIENT" in chunk
    assert ":ASKURL" in chunk
    assert "SELECT STRCAT('https://bob.ntsa.uk/bob/v1/airc', :KIND)" in chunk