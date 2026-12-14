"""MRB #14781: trigger links PAR EXEC and copies ENAME/TYPE (PR #14781 merged)."""

from __future__ import annotations

import re

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def test_mrb14781_link_exec_par_before_ename_select_and_unlink():
    text = PROC.read_text(encoding="utf-8")
    link = "LINK EXEC TO :$.PAR;"
    unlink = "UNLINK EXEC;"
    ename = "SELECT ENAME INTO :ENAME FROM EXEC WHERE EXEC <> 0;"
    assert link in text
    assert unlink in text
    assert ename in text
    assert text.index(link) < text.index(ename) < text.index(unlink)


def test_mrb14781_activation_include_docs_and_par_comment_contiguous():
    text = PROC.read_text(encoding="utf-8")
    assert "/* Activation: . then #INCLUDE func/ZMED_AIRC */" in text
    assert "/* PAR is the current EXEC line. */" in text
    assert "Install this text as trigger ZMED_AIRC on form func." in text


def test_mrb14781_link_exec_errmsgs_and_no_legacy_activation_setters():
    text = PROC.read_text(encoding="utf-8")
    assert "ERRMSG 901 WHERE :RETVAL <= 0;" in text
    assert "ERROR: EXEC record was not linked" in text
    assert "ERROR: linked EXEC has no ENAME" in text
    assert "ERROR: linked EXEC has no TYPE" in text
    assert "The activation sets :ENAME and :TYPE. This trigger does not." not in text
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("/*"):
            continue
        assert not re.match(r"^:ENAME\s*=\s*'ZMER_WWWSHOWSERIAL'", stripped)
        assert not re.match(r"^:TYPE\s*=\s*'P'\s*;?\s*$", stripped)