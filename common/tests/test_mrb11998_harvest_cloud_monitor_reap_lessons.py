"""MRB #11998: pin cloud skill-dag, non-chair monitor, and reap receipt harvest tips."""
from __future__ import annotations

from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR_SKILL_DAG = "<!-- harvest-tip:intake-in_ens_f18352568fdb -->"
NEEDLE_SKILL_DAG = (
    "Cloud seat FR: if skill-dag MCP missing, GIVEUP skill-dag-mcp-down before coding"
)

ANCHOR_MONITOR = "<!-- harvest-tip:intake-in_ens_b5974e5051e8 -->"
NEEDLE_MONITOR = (
    "Non-chair monitor: ear-relay !assign only; if flamingo !bored has no Jeeves reply "
    "check walrus stdout for DigestLockBusy/socket closed and Restart-Service ircJeeves "
    "(never Ergo)."
)

ANCHOR_REAP = "<!-- harvest-tip:intake-in_ba6e111dd6a9458a -->"
NEEDLE_REAP = (
    "reap: silent Start-Bob receipts are audit-only; ticket_closure CLOSE_COMMENT "
    "should cite PR11989 after NSSM exempt ships."
)


def _assert_tip_before_eof(text: str, anchor: str, needle: str) -> None:
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(anchor) == 1, anchor
    start = text.index(anchor)
    assert start < eof, anchor
    window = text[start : start + max(600, len(needle) + 64)]
    assert needle in window, (anchor, needle)


def test_mrb11998_cloud_skill_dag_giveup_before_coding_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    _assert_tip_before_eof(text, ANCHOR_SKILL_DAG, NEEDLE_SKILL_DAG)


def test_mrb11998_non_chair_monitor_digest_lock_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    _assert_tip_before_eof(text, ANCHOR_MONITOR, NEEDLE_MONITOR)


def test_mrb11998_reap_silent_start_bob_receipt_lesson_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    _assert_tip_before_eof(text, ANCHOR_REAP, NEEDLE_REAP)