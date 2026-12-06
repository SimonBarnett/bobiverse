"""FR #13730: Duplicates closed: owner/repo#N on header line poisons closingIssuesReferences."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

from fr_pr_body_gate import (  # noqa: E402
    check_fr_implementer_pr_body,
    duplicate_prose_poison_issue_numbers,
    format_duplicates_closed_bullet,
    neutralize_duplicates_closed_prose,
)

REPO = "SimonBarnett/bobiverse"

PR13729_DUPLICATES_LINE = (
    "Duplicates closed: SimonBarnett/bobiverse#13706 duplicate of #13725 "
    "(same stdout_stopped class; fixed by #13707 + this follow-up). "
    "none other (searched: stdout_stopped GIVEUP intake)"
)


def test_pr13729_shape_flags_poison_closes():
    nums = duplicate_prose_poison_issue_numbers(PR13729_DUPLICATES_LINE)
    assert 13706 in nums


def test_poison_not_triggered_for_none_line():
    body = "Duplicates closed: none (searched: stdout_stopped)\n"
    assert duplicate_prose_poison_issue_numbers(body) == []


def test_poison_not_triggered_for_refs_bullet():
    body = (
        "Duplicates closed:\n"
        "- Refs SimonBarnett/bobiverse#13706 (duplicate of #13725)\n"
    )
    assert duplicate_prose_poison_issue_numbers(body) == []


def test_checklist_fails_pr13729_duplicates_prose():
    body = (
        f"Closes {REPO}#13725\n\n"
        f"{PR13729_DUPLICATES_LINE}\n"
    )
    errs = check_fr_implementer_pr_body(body, repo=REPO, issue=13725)
    assert any("13730" in e or "Duplicates closed" in e for e in errs)
    assert any("13706" in e for e in errs)


def test_neutralize_moves_ref_to_refs_bullet():
    fixed = neutralize_duplicates_closed_prose(PR13729_DUPLICATES_LINE)
    assert "Duplicates closed:\n- Refs SimonBarnett/bobiverse#13706" in fixed
    assert duplicate_prose_poison_issue_numbers(fixed) == []


def test_format_duplicates_closed_bullet_helper():
    line = format_duplicates_closed_bullet(REPO, 13706, 13725)
    assert line.startswith("- Refs ")
    assert "13706" in line and "13725" in line
    assert duplicate_prose_poison_issue_numbers(f"Duplicates closed:\n{line}\n") == []