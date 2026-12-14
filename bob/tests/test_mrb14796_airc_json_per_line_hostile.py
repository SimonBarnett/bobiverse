"""MRB #14796 / merged #14797: Priority ASCII JSON envelopes split per field (FR #14732)."""

from __future__ import annotations

import re

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def _slice_after_label(text: str, label: str) -> str:
    m = re.search(rf"^LABEL {re.escape(label)};\n", text, re.M)
    assert m, f"missing LABEL {label}"
    return text[m.end() :]


def _no_multifield_json_strcat(block: str) -> None:
    """One STRCAT per line; reject legacy multi-key STRCAT blobs that wrap in Priority."""
    for line in block.splitlines():
        if "STRCAT" not in line:
            continue
        # Old bad pattern: one STRCAT building send_id + installation_url + ... in one SELECT.
        assert line.count('","') <= 1, f"multi-field JSON STRCAT on one line: {line[:120]!r}"


def test_exec_envelope_label_210_uses_per_field_addto_lines():
    block = _slice_after_label(PROC.read_text(encoding="utf-8"), "210")
    chunk = block.split("/* POST", 1)[0]
    assert "ASCII :BODY" in chunk.split("ASCII ADDTO", 1)[0]
    assert chunk.count("ASCII ADDTO :BODY") >= 6
    _no_multifield_json_strcat(chunk)


def test_progparam_steps_block_uses_addto_lines():
    text = PROC.read_text(encoding="utf-8")
    m = re.search(
        r"(?ms)(:PREV = :POS;\nSELECT SQL\.TMPFILE INTO :BODY FROM DUMMY;\n.*?GOTO 200;\nLABEL 432;)",
        text,
    )
    assert m, "PROGPARAM /steps envelope block missing"
    block = m.group(1)
    assert block.count("ASCII ADDTO :BODY") >= 8
    _no_multifield_json_strcat(block)


def test_repclmns_columns_split_per_field():
    text = PROC.read_text(encoding="utf-8")
    m = re.search(
        r"(?ms)(LABEL 470;.*?GOTO 200;\nLABEL 472;)",
        text,
    )
    assert m, "REPCLMNS /columns block missing"
    block = m.group(1)
    assert "REPCLMNS WHERE EXEC = :CUR AND POS = :POS ASCII ADDTO :BODY" in block
    assert block.count("ASCII ADDTO :BODY") >= 4
    _no_multifield_json_strcat(block)