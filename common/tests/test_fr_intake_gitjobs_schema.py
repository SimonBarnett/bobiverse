"""FR #13604: gitjobs.Intake is schema 17. No second Intake table."""
from __future__ import annotations

from pathlib import Path


def test_schema_17_pins_intake_columns():
    sql_dir = Path(__file__).resolve().parents[2] / "jeeves" / "sql" / "gitjobs"
    text = (sql_dir / "017_intake.sql").read_text(encoding="utf-8")
    for needle in ("TitleKey", "IssueNumber", "State", "PayloadJson", "Version = 17"):
        assert needle in text, needle
    creators = []
    for path in sorted(sql_dir.glob("*.sql")):
        body = path.read_text(encoding="utf-8")
        if "CREATE TABLE gitjobs.Intake" in body:
            creators.append(path.name)
    assert creators == ["017_intake.sql"]
    assert not (sql_dir / "018_intake.sql").exists()
