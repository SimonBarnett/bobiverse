"""FR #14732: Priority DBI procedure posts airc webhook kinds (static source gates)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from common.scripts import repo_layout

ROOT = repo_layout.REPO
SRC = ROOT / "airc" / "priority-dbi" / "BOBAIRC_SEND.w"
FR14732_TXT = ROOT / "bob" / "docs" / "airc-priority-send.txt"
POST_SRC = ROOT / "airc" / "priority-dbi" / "BOBAIRC_SEND_POST.w"
INSTALL_PS1 = ROOT / "airc" / "scripts" / "Install-AircPriorityDbiSend.ps1"
QUEUE_SQL = ROOT / "airc" / "priority-dbi" / "BOBAIRC_SEND_QUEUE.sql"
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
    assert POST_SRC.is_file()
    assert INSTALL_PS1.is_file()
    assert QUEUE_SQL.is_file()


@pytest.mark.parametrize("kind", KINDS)
def test_posts_kind_endpoint(kind: str, src_text: str):
    assert f"'{kind}'" in src_text
    post = POST_SRC.read_text(encoding="utf-8")
    assert BASE in post


def test_wsclient_json_timeout():
    post = POST_SRC.read_text(encoding="utf-8")
    assert "WSCLIENT" in post
    assert "application/json" in post
    assert "30000" in post
    assert "'-method', 'POST'" in post or '"-method", "POST"' in post


def test_response_error_field_max_64():
    post = POST_SRC.read_text(encoding="utf-8")
    assert "XMLPARSE" in post
    assert "error" in post
    assert "64" in post


def test_linking_keys_on_posts(src_text: str):
    assert "installation_url" in src_text
    for key in ("exec", "form", "prog", "trig"):
        assert key in src_text


def test_no_5000_stack_cap(src_text: str):
    assert not re.search(r">\s*5000", src_text)
    assert not re.search(r"GOTO.*5000", src_text, re.I)


def test_tree_walk_uses_loop_not_numbered_dump(src_text: str):
    assert "LOOP 1" in src_text
    lower = src_text.lower()
    assert "numbered dump" not in lower
    assert "/airc/dump" not in lower
    assert '"stack"' not in src_text
    assert "one dump" not in lower


def test_install_script_references_source():
    text = INSTALL_PS1.read_text(encoding="utf-8-sig")
    assert "BOBAIRC_SEND.w" in text
    assert "PriorityRoot" in text


def test_fr14732_deliverable_txt_matches_install_source(src_text: str):
    assert FR14732_TXT.is_file(), f"missing {FR14732_TXT}"
    assert FR14732_TXT.read_text(encoding="utf-8") == src_text


def test_child_walk_uses_priority_link_columns(src_text: str):
    assert "FORMLINKS.SONFORM" in src_text
    assert "FORMLINKS.FATFORM" in src_text
    assert "FORMJOINS.TFORM" in src_text
    assert "FORMJOINS.OFORM" in src_text
    assert "FORMTRIGTEXT" in src_text


def test_fr14758_queue_seed_not_formlinks_exec(src_text: str):
    """MRB #14739: queue walk must not seed QEXEC from FORMLINKS/FORMJOINS EXEC."""
    lower = src_text.lower()
    assert "formlinks.exec" not in lower
    assert "formjoins.exec" not in lower


def test_mrb14746_label30_queue_walk_inserts(src_text: str):
    """Hostile pin: LABEL 30 child enqueue uses Priority link exec ids only."""
    m = re.search(
        r"LABEL 30;(.*?)UPDATE BOBAIRC_SEND_QUEUE SET DONE = 'Y'",
        src_text,
        re.S,
    )
    assert m, "LABEL 30 queue-walk block missing"
    block = m.group(1)
    assert "SELECT FORMLINKS.SONFORM" in block
    assert "SELECT FORMJOINS.TFORM" in block
    bl = block.lower()
    assert "formlinks.exec" not in bl
    assert "formjoins.exec" not in bl