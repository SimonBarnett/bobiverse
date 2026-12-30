"""FR #14732 / #14785: static gates for bob/docs/airc-priority-send.txt."""

from __future__ import annotations

import re

import pytest

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"
INSTALL_SRC = ROOT / "airc" / "priority-dbi" / "BOBAIRC_SEND.w"
INSTALL_PS1 = ROOT / "airc" / "scripts" / "Install-AircPriorityDbiSend.ps1"
BASE = "https://bob.ntsa.uk/bob/v1/airc"
KINDS = (
    "/procedure",
    "/form",
    "/interface",
    "/report",
    "/action",
    "/include",
    "/triggers",
    "/columns",
    "/steps",
    "/links",
)


@pytest.fixture(scope="module")
def proc_text() -> str:
    assert PROC.is_file(), f"missing deliverable {PROC}"
    return PROC.read_text(encoding="utf-8")


def test_deliverable_procedure_source_present():
    assert PROC.is_file()
    assert INSTALL_SRC.is_file()


def test_install_pack_matches_deliverable():
    assert INSTALL_SRC.read_text(encoding="utf-8") == PROC.read_text(encoding="utf-8")


@pytest.mark.parametrize("kind", KINDS)
def test_posts_airc_kind(kind: str, proc_text: str):
    assert f":KIND = '{kind}'" in proc_text
    assert BASE in proc_text
    assert "SELECT STRCAT('https://bob.ntsa.uk/bob/v1/airc', :KIND)" in proc_text


def test_wsclient_json_post_timeout(proc_text: str):
    assert "EXECUTE WSCLIENT" in proc_text
    assert "application/json" in proc_text
    assert "30000" in proc_text
    assert "'-method', 'POST'" in proc_text


def test_response_error_field_parsed_to_par1(proc_text: str):
    assert "XMLPARSE" in proc_text
    assert "TAG = 'error'" in proc_text
    assert "ERRMSG 910 WHERE :PAR1" in proc_text


def test_send_id_on_envelopes(proc_text: str):
    assert "SELECT SQL.GUID INTO :SEND FROM DUMMY" in proc_text
    assert "send_id" in proc_text
    for line in proc_text.splitlines():
        if '{"installation_url":"' in line and "STRCAT" in line:
            assert '"send_id":"' in line and ":SEND" in line


def test_no_5000_stack_cap(proc_text: str):
    assert not re.search(r">\s*5000", proc_text)
    assert not re.search(r"GOTO.*5000", proc_text, re.I)
    assert "5000" not in proc_text


def test_no_numbered_ascii_dump_file(proc_text: str):
    lower = proc_text.lower()
    assert "/airc/dump" not in lower
    assert not re.search(r"ascii\s+addto.*numbered", lower)
    assert "=== form ===" not in lower
    assert "=== done ===" not in lower


def test_stack2_local_work_list_not_posted(proc_text: str):
    assert "STACK2" in proc_text
    assert "UNLINK AND REMOVE STACK2" in proc_text
    assert '"stack"' not in proc_text


def test_tree_walk_uses_stack2_loops(proc_text: str):
    assert "LOOP 10" in proc_text
    assert "INSERT INTO STACK2" in proc_text


def test_trigger_code_posts_exclude_send_id(proc_text: str):
    body_starts = [
        ln for ln in proc_text.splitlines() if 'STRCAT(\'{"trigger_code_id":"' in ln
    ]
    assert body_starts, "expected trigger_code_id body STRCAT"
    for ln in body_starts:
        assert "send_id" not in ln


def test_install_script_references_source():
    text = INSTALL_PS1.read_text(encoding="utf-8-sig")
    assert "BOBAIRC_SEND.w" in text
    assert "PriorityRoot" in text