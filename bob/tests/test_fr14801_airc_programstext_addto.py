"""FR #14801: PROGRAMSTEXT /steps JSON envelope uses per-field ADDTO like #14797."""

from __future__ import annotations

import re

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def test_programstext_label_433_steps_use_addto_not_strcat():
    text = PROC.read_text(encoding="utf-8")
    m = re.search(r"(?ms)(LABEL 433;.*?GOTO 200;\nLABEL 435;)", text)
    assert m, "PROGRAMSTEXT /steps envelope block missing"
    block = m.group(1)
    assert 'SELECT \'{"send_id":"\' FROM DUMMY ASCII :BODY' in block
    assert "PROGRAMSTEXT.TEXT FROM PROGRAMS, PROGRAMSTEXT" in block
    assert block.count("ASCII ADDTO :BODY") >= 10
    assert "STRCAT" not in block