"""MRB #14779: Priority send trigger is included from form activation (PR #14779)."""

from __future__ import annotations

import re

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def test_mrb14779_trigger_include_and_activation_docs_contiguous():
    text = PROC.read_text(encoding="utf-8")
    needle = "The activation sets :ENAME and :TYPE. This trigger does not."
    assert needle in text
    assert "#INCLUDE func/ZMED_AIRC" in text
    assert "Install this text as trigger ZMED_AIRC on form func." in text


def test_mrb14779_activation_sets_ename_type_not_in_trigger_body():
    lines = PROC.read_text(encoding="utf-8").splitlines()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("/*"):
            continue
        assert not re.match(r"^:ENAME\s*=\s*'ZMER_WWWSHOWSERIAL'", stripped)
        assert not re.match(r"^:TYPE\s*=\s*'P'\s*;?\s*$", stripped)


def test_mrb14779_errmsg_when_activation_missing_ename_or_type():
    text = PROC.read_text(encoding="utf-8")
    assert "ERRMSG 4 WHERE :ENAME = '' OR :ENAME = '\\0';" in text
    assert "ERRMSG 4 WHERE :TYPE = '' OR :TYPE = '\\0';" in text
    assert "ERROR: activation did not set :ENAME" in text
    assert "ERROR: activation did not set :TYPE" in text