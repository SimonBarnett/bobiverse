"""FR #11000: docs/skills for SQL gitjobs, JSON-only Jeeves, ephemeral seats."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

COMMANDS = REPO / "jeeves" / "docs" / "jeeves-commands.md"
CMD_SKILL = REPO / "jeeves" / ".grok" / "skills" / "bobiverse-jeeves-commands" / "SKILL.md"
JOB_IRC = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-irc" / "SKILL.md"
PLAYBOOK = REPO / "jeeves" / "docs" / "empty-offer-playbook.md"
DISPATCH = (
    REPO
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-agent-seat-dispatch"
    / "SKILL.md"
)
CONN = REPO / "jeeves" / "docs" / "gitjobs-connection.md"
VISION = REPO / "jeeves" / "docs" / "feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md"
WEBHOOK_JOBDB = REPO / "jeeves" / "docs" / "feature-request-jeeves-webhook-jobdb-2026-11-25.md"

ARCH_NEEDLES = (
    "11000",
    "10992",
    "gitjobs",
    "JSON-only",
    "offer path",
    "ephemeral",
    "#10006",
)


def _read(path: Path) -> str:
    assert path.is_file(), path
    return path.read_text(encoding="utf-8-sig")


def _assert_arch_doc(path: Path) -> str:
    text = _read(path)
    low = text.lower()
    for needle in ARCH_NEEDLES:
        assert needle.lower() in low or needle in text, f"{needle!r} missing from {path}"
    assert "sql" in low
    assert "require_machine" in low or "no machine pin" in low or "unpinned" in low
    assert "gitjobs-connection" in low or "gitjobs-connection.md" in low
    assert "preplan" in low or "feature-request-jeeves-sql-gitjobs-preplan" in low
    return text


def test_fr11000_jeeves_commands_architecture():
    text = _assert_arch_doc(COMMANDS)
    assert "SqlClient" in text or "sql driver" in text.lower()
    assert "queue.json" in text.lower() or "json" in text.lower()


def test_fr11000_jeeves_commands_skill_parity():
    _assert_arch_doc(CMD_SKILL)


def test_fr11000_bob_job_irc_ephemeral_json_only():
    text = _assert_arch_doc(JOB_IRC)
    assert "self-mrb" in text.lower() or "self mrb" in text.lower()


def test_fr11000_empty_offer_playbook_sql_json_theme():
    text = _assert_arch_doc(PLAYBOOK)
    assert "nothing queued" in text.lower()


def test_fr11000_seat_dispatch_preplan_json():
    text = _assert_arch_doc(DISPATCH)
    assert "offer" in text.lower()


def test_fr11000_webhook_jobdb_supersedes_10006_no_sql():
    body = _read(WEBHOOK_JOBDB)
    assert "10006" in body
    assert "supersed" in body.lower()
    assert "queue.json" in body.lower()
    assert "mssql" in body.lower() or "sql" in body.lower()
    assert "no new db product" in body.lower() or "no new sql" in body.lower()


def test_fr11000_architecture_links_connection_doc():
    cmds = _read(COMMANDS)
    assert "gitjobs-connection.md" in cmds
    conn = _read(CONN)
    assert "JSON-only" in conn or "json-only" in conn.lower()
    vision = _read(VISION)
    assert "unpinned" in vision.lower() or "no require_machine" in vision.lower()


def test_fr11000_self_mrb_retirement_cites_fr10999_not_10997():
    """FR #10997 is reorder-only; scrap self-MRB is FR #10999 (theme index)."""
    import re

    for path in (COMMANDS, CMD_SKILL, JOB_IRC, PLAYBOOK, DISPATCH):
        text = _read(path)
        low = text.lower()
        if "self-mrb" not in low and "self mrb" not in low:
            continue
        assert "10999" in text, f"self-MRB retirement must cite #10999 in {path}"
        assert not re.search(r"self[- ]mrb.{0,96}#10997", text, re.I | re.DOTALL), (
            f"#10997 is reorder FR-5; do not cite it for self-MRB scrap in {path}"
        )