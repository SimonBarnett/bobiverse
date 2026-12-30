"""FR #14733: bob/sql/airc/001_airc.sql creates the airc snapshot tables."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import REPO

SQL = REPO / "bob" / "sql" / "airc" / "001_airc.sql"

# Names as listed in FR #14733 deliverables (schema-qualified in the script).
AIRC_TABLES = (
    "installation",
    "exec",
    "formlinks",
    "formjoins",
    "formclmns",
    "catalog",
    "columns",
    "progparam",
    "programs",
    "programstext",
    "repclmns",
    "repclmnstext",
    "menu",
    "triggers",
    "trigger_code",
    "formtrigtext",
    "formcltrigtext",
)

SNAPSHOT_TABLES = tuple(t for t in AIRC_TABLES if t not in ("installation", "trigger_code"))


def _sql_text() -> str:
    assert SQL.is_file(), f"missing install script: {SQL}"
    return SQL.read_text(encoding="utf-8")


def _create_table_block(text: str, table: str) -> str:
    """Return the CREATE TABLE … ); segment for one airc table."""
    if table in ("exec", "columns"):
        pat = rf"CREATE TABLE airc\.\[{table}\]\s*\("
    else:
        pat = rf"CREATE TABLE airc\.{re.escape(table)}\s*\("
    m = re.search(pat, text, flags=re.IGNORECASE)
    assert m, f"no CREATE TABLE for airc.{table}"
    start = m.start()
    end = text.find(");", m.end())
    assert end != -1, f"unterminated CREATE TABLE for airc.{table}"
    return text[start : end + 2]


def test_fr14733_install_script_present_and_idempotent_guards():
    text = _sql_text()
    assert "CREATE SCHEMA [airc]" in text
    assert "IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'airc')" in text
    assert "IF OBJECT_ID" in text
    assert text.count("GO\n") >= len(AIRC_TABLES)


def test_fr14733_install_script_creates_all_airc_tables():
    text = _sql_text()
    for table in AIRC_TABLES:
        assert f"OBJECT_ID(N'airc.{table}', N'U')" in text, table
        _create_table_block(text, table)


def test_fr14733_trigger_code_shared_without_installation_url():
    text = _sql_text()
    block = _create_table_block(text, "trigger_code")
    assert "trigger_code_id" in block
    assert "body" in block
    assert "installation_url" not in block


def test_fr14733_snapshot_tables_carry_installation_url_and_metadata():
    text = _sql_text()
    for table in SNAPSHOT_TABLES:
        block = _create_table_block(text, table)
        assert "installation_url" in block, table
        assert "snapshot_at" in block, table
        assert "taken_by" in block, table


def test_fr14733_trigtext_tables_reference_trigger_code_id():
    text = _sql_text()
    for table in ("formtrigtext", "formcltrigtext"):
        block = _create_table_block(text, table)
        assert "trigger_code_id" in block
        assert "REFERENCES airc.trigger_code (trigger_code_id)" in block


def test_mrb14748_installation_table_uses_url_registry_only():
    """Hostile: installation is the url registry; not a per-snapshot table."""
    block = _create_table_block(_sql_text(), "installation")
    assert " url " in block or "\n        url " in block
    assert "installation_url" not in block
    assert "snapshot_at" not in block
    assert "taken_by" not in block


def test_mrb14748_deliverable_table_count_is_seventeen():
    assert len(AIRC_TABLES) == 17