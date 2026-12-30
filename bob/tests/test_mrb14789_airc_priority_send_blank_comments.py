"""MRB #14789: Priority procedure must not leave raw blank lines (comment swallow hazard)."""

from __future__ import annotations

from repo_layout import ROOT

PROC = ROOT / "bob" / "docs" / "airc-priority-send.txt"

# Net-new empty-comment rows from PR #14789 (Priority treats blank lines as comment continuations).
ANCHORS = (
    "UPDATE STACK2 SET TYPE = 5 WHERE ELEMENT = :ROOT AND TYPE = 1;\n/* */\nLABEL 10;",
    "GOTO 210;\n/* */\nLABEL 40;",
    "GOTO 210;\n/* */\nLABEL 43;",
    "GOTO 60;\n/* */\nLABEL 45;",
    "LABEL 92;\n/* */\n/* Build the exec envelope",
    "'\"}') FROM DUMMY ASCII ADDTO :BODY;\n/* */\n/* POST :BODY",
)


def test_mrb14789_no_raw_blank_lines_in_procedure():
    text = PROC.read_text(encoding="utf-8")
    for i, line in enumerate(text.splitlines(), 1):
        assert line.strip() != "", f"raw blank line at {i} in {PROC.name}"


def test_mrb14789_empty_comment_placeholders_at_section_breaks():
    text = PROC.read_text(encoding="utf-8")
    for chunk in ANCHORS:
        assert chunk in text, f"missing empty-comment anchor:\n{chunk!r}"