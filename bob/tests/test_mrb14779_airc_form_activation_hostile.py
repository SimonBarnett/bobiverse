"""MRB #14779: Priority send trigger is included from form activation (PR #14779).

PR #14781 moved ENAME/TYPE copy into the trigger via LINK EXEC; see test_mrb14781_*.
"""

from __future__ import annotations

import re

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"


def test_mrb14779_form_activation_include_documented():
    text = PROC.read_text(encoding="utf-8")
    assert "#INCLUDE func/ZMED_AIRC" in text
    assert "/* Activation: . then #INCLUDE func/ZMED_AIRC */" in text
    assert "Install this text as trigger ZMED_AIRC on form func." in text


def test_mrb14779_activation_sets_ename_type_not_in_trigger_body():
    lines = PROC.read_text(encoding="utf-8").splitlines()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("/*"):
            continue
        assert not re.match(r"^:ENAME\s*=\s*'ZMER_WWWSHOWSERIAL'", stripped)
        assert not re.match(r"^:TYPE\s*=\s*'P'\s*;?\s*$", stripped)


def test_mrb14779_no_link_eform_par_in_executable_body():
    text = PROC.read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("/*"):
            continue
        assert "LINK EFORM TO PAR" not in stripped.upper()