"""MRB #14762: hostile pins for airc send_id / SQL.GUID (PR #14762 merged)."""

from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"
SQL = ROOT / "bob" / "sql" / "airc" / "001_airc.sql"


def test_mrb14762_procedure_stamps_send_id_on_every_envelope():
    text = PROC.read_text(encoding="utf-8")
    assert "SELECT SQL.GUID INTO :SEND FROM DUMMY" in text
    assert ":PAR1 = :SEND;" in text
    assert "WRNMSG 908;" in text
    assert "ERRMSG 906 WHERE :SEND = ''" in text
    for line in text.splitlines():
        if '{"installation_url":"' in line and "STRCAT" in line:
            assert '"send_id":"' in line and ":SEND" in line


def test_mrb14762_trigger_code_post_excludes_send_id():
    text = PROC.read_text(encoding="utf-8")
    body_starts = [ln for ln in text.splitlines() if 'STRCAT(\'{"trigger_code_id":"' in ln]
    assert body_starts, "expected trigger_code_id body STRCAT"
    for ln in body_starts:
        assert "send_id" not in ln


def test_mrb14762_sql_send_table_and_trigger_code_no_send_id():
    sql = SQL.read_text(encoding="utf-8")
    assert re.search(r"CREATE TABLE dbo\.send\s*\(", sql)
    assert "PK_airc_send PRIMARY KEY (send_id)" in sql
    trigger_block = sql.split("CREATE TABLE dbo.trigger_code", 1)[1].split("END;", 1)[0]
    assert "send_id" not in trigger_block
    assert "COL_LENGTH(N'dbo.exec', N'send_id')" in sql
    assert "COL_LENGTH(N'dbo.formtrigtext', N'send_id')" in sql