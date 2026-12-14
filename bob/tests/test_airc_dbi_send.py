"""FR #14732: Priority DBI procedure posts airc webhook kinds (static source gates)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from common.scripts import repo_layout

ROOT = repo_layout.REPO
SRC = ROOT / "airc" / "priority-dbi" / "BOBAIRC_SEND.w"
FR14732_TXT = ROOT / "bob" / "docs" / "airc-priority-send.txt"
INSTALL_PS1 = ROOT / "airc" / "scripts" / "Install-AircPriorityDbiSend.ps1"
BASE = "https://bob.ntsa.uk/bob/v1/airc/"
KINDS = (
    "procedure",
    "form",
    "interface",
    "report",
    "action",
    "include",
    "triggers",
    "columns",
    "steps",
    "links",
)


@pytest.fixture(scope="module")
def src_text() -> str:
    assert SRC.is_file(), f"missing {SRC}"
    return SRC.read_text(encoding="utf-8")


def test_procedure_source_present():
    assert SRC.is_file()
    assert FR14732_TXT.is_file()
    assert INSTALL_PS1.is_file()


@pytest.mark.parametrize("kind", KINDS)
def test_posts_kind_endpoint(kind: str, src_text: str):
    assert f"/{kind}" in src_text
    assert BASE in src_text


def test_wsclient_json_timeout(src_text: str):
    assert "WSCLIENT" in src_text
    assert "application/json" in src_text
    assert "30000" in src_text
    assert "'-method', 'POST'" in src_text


def test_response_error_field_parsed_to_par1(src_text: str):
    assert "XMLPARSE" in src_text
    assert "TAG = 'error'" in src_text
    assert "PAR1" in src_text
    assert "64 characters" in src_text


def test_send_id_on_envelopes(src_text: str):
    assert "SQL.GUID" in src_text
    assert "send_id" in src_text
    assert "ASCII SCREEN" in src_text


def test_linking_keys_on_posts(src_text: str):
    assert "installation_url" in src_text
    for key in ("exec", "form", "prog", "trig"):
        assert key in src_text


def test_no_5000_stack_cap(src_text: str):
    assert not re.search(r">\s*5000", src_text)
    assert not re.search(r"GOTO.*5000", src_text, re.I)


def _procedure_body(src_text: str) -> str:
    end = src_text.find("*/")
    return src_text[end + 2 :] if end >= 0 else src_text


def test_no_numbered_ascii_dump_file(src_text: str):
    body = _procedure_body(src_text).lower()
    assert "/airc/dump" not in body
    assert not re.search(r"ascii\s+addto.*numbered", body)
    assert "=== form ===" not in body
    assert "=== done ===" not in body


def test_stack2_local_work_list_not_posted(src_text: str):
    assert "STACK2" in src_text
    assert "UNLINK AND REMOVE STACK2" in src_text
    assert '"stack"' not in src_text


def test_tree_walk_uses_stack2_loops(src_text: str):
    assert "LOOP 10" in src_text
    assert "INSERT INTO STACK2" in src_text


def test_install_script_references_source():
    text = INSTALL_PS1.read_text(encoding="utf-8-sig")
    assert "BOBAIRC_SEND.w" in text
    assert "PriorityRoot" in text


def test_fr14732_deliverable_txt_matches_install_source(src_text: str):
    assert FR14732_TXT.read_text(encoding="utf-8") == src_text


def test_child_walk_uses_priority_link_columns(src_text: str):
    body = _procedure_body(src_text)
    assert re.search(r"\bSONFORM\b", body)
    assert re.search(r"\bFATFORM\b", body)
    assert re.search(r"\bTFORM\b", body)
    assert re.search(r"\bOFORM\b", body)
    assert "FORMTRIGTEXT" in body


def test_mrb14739_queue_seed_not_formlinks_exec(src_text: str):
    lower = _procedure_body(src_text).lower()
    assert "formlinks.exec" not in lower
    assert "formjoins.exec" not in lower
    assert "formlinks.form" not in lower


def test_wsclient_error_surfaces_errmsg(src_text: str):
    assert "ERRMSG 5 WHERE :PAR1" in src_text