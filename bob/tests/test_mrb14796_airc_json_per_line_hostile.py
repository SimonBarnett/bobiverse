"""MRB #14796 / merged #14797: Priority ASCII JSON envelopes split per field (FR #14732)."""

from __future__ import annotations

import re

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def _slice_after_label(text: str, label: str) -> str:
    m = re.search(rf"^LABEL {re.escape(label)};\n", text, re.M)
    assert m, f"missing LABEL {label}"
    return text[m.end() :]


def test_exec_envelope_label_210_uses_addto_not_strcat():
    block = _slice_after_label(PROC.read_text(encoding="utf-8"), "210")
    chunk = block.split("/* POST", 1)[0]
    assert 'SELECT \'{"send_id":"\' FROM DUMMY ASCII :BODY' in chunk
    assert "SELECT :SEND FROM DUMMY ASCII ADDTO :BODY" in chunk
    assert "SELECT ITOA(EXEC) FROM EXEC WHERE EXEC = :CUR ASCII ADDTO :BODY" in chunk
    assert 'SELECT \'"}' in chunk and "ADDTO :BODY" in chunk
    assert "STRCAT" not in chunk


def test_progparam_steps_block_uses_addto_lines():
    text = PROC.read_text(encoding="utf-8")
    m = re.search(
        r"(?ms)(:PREV = :POS;\nSELECT SQL\.TMPFILE INTO :BODY FROM DUMMY;\n.*?GOTO 200;\nLABEL 432;)",
        text,
    )
    assert m, "PROGPARAM /steps envelope block missing"
    block = m.group(1)
    assert block.count("ASCII ADDTO :BODY") >= 8
    assert "STRCAT" not in block


def test_repclmns_columns_split_per_field():
    text = PROC.read_text(encoding="utf-8")
    m = re.search(
        r"(?ms)(LABEL 470;.*?GOTO 200;\nLABEL 472;)",
        text,
    )
    assert m, "REPCLMNS /columns block missing"
    block = m.group(1)
    assert "REPCLMNS WHERE EXEC = :CUR AND POS = :POS ASCII ADDTO :BODY" in block
    assert "STRCAT" not in block