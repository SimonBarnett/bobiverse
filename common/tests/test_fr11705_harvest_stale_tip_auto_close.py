"""FR #11705: auto-close harvest-lesson tips whose only delta vs main is stale."""
from __future__ import annotations

from pathlib import Path

import harvest_lesson_stale_auto_close as hlsc
import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
TIP_MERGED = "<!-- harvest-tip:intake-in_ens_623dcc22b8f3 -->"
BULLET_MERGED = (
    "- When BOB_GITJOBS_SERVER is set, GET /bob/v1/models must answer from "
    "gitjobs.AgentModel and CliModel."
)
TIP_FORBIDDEN = "<!-- harvest-tip:intake-in_ens_315df22e82b5 -->"
BULLET_MRB_WRONG = (
    "- When MRB follow-up PR fixes an FR nit, close the intake FR against the "
    "fixing PR---no second implementation PR."
)
TIP_OPEN_ONLY = "<!-- harvest-tip:intake-in_open_only -->"
BULLET_OPEN_ONLY = "- Novel lesson only on this open tip."


def _main_after_sibling_merge() -> str:
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + TIP_MERGED
        + "\n"
        + BULLET_MERGED
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def _stale_open_pr_head() -> str:
    """Open tip rebundles on-main anchor + forbidden wrong-book anchor (#11692 class)."""
    return (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + TIP_MERGED
        + "\n"
        + BULLET_MERGED
        + "\n"
        + TIP_FORBIDDEN
        + "\n"
        + BULLET_MRB_WRONG
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )


def test_fr11705_detects_stale_open_pr_vs_main():
    main = _main_after_sibling_merge()
    head = _stale_open_pr_head()
    stale, reason = intake.harvest_lesson_pr_superseded_vs_main(
        main, head, HARVEST_SKILL
    )
    assert stale is True
    assert "duplicate_anchor" in reason or "wrong_book" in reason


def test_fr11705_keeps_pr_with_net_new_lesson():
    main = _main_after_sibling_merge()
    head = (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + TIP_MERGED
        + "\n"
        + BULLET_MERGED
        + "\n"
        + TIP_OPEN_ONLY
        + "\n"
        + BULLET_OPEN_ONLY
        + "\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    stale, _ = intake.harvest_lesson_pr_superseded_vs_main(main, head, HARVEST_SKILL)
    assert stale is False


def test_fr11705_drop_mrb_playbook_and_superseded_after_overlay():
    """After overlay, patch that only rebundles main + wrong-book tips is superseded."""
    main = _main_after_sibling_merge()
    head = _stale_open_pr_head()
    scrubbed = intake.drop_new_mrb_playbook_harvest_tips(main, head)
    stale, reason = intake.harvest_lesson_pr_superseded_vs_main(
        main, scrubbed, HARVEST_SKILL
    )
    assert stale is True
    assert reason


def test_fr11705_resync_reconcile_closes_stale_open_pr():
    closed: list[tuple[str, int, str]] = []

    def list_open_pulls(repo: str):
        assert repo == REPO
        return [
            {
                "number": 11692,
                "title": "lesson(harvest): stale bundle",
                "labels": ["harvest-lesson"],
                "draft": False,
                "head": {"ref": "intake/in_stale"},
            }
        ]

    def get_main(repo: str, path: str, _ref: str) -> str:
        return _main_after_sibling_merge()

    def get_head(repo: str, path: str, ref: str) -> str:
        assert ref == "intake/in_stale"
        return _stale_open_pr_head()

    def close_pull(repo: str, number: int, comment: str) -> None:
        closed.append((repo, number, comment))

    rows = hlsc.reconcile_open_harvest_lesson_stale_tips(
        REPO,
        list_open_pulls=list_open_pulls,
        get_file_main=get_main,
        get_file_head=get_head,
        close_pull=close_pull,
    )
    assert len(closed) == 1
    assert closed[0][1] == 11692
    assert rows == [{"action": "closed", "repo": REPO, "number": 11692, "reason": rows[0]["reason"]}]


def test_mrb11695_forbidden_tip_not_in_main_on_branch():
    """Hostile pin from MRB #11695: wrong-book anchor must stay off main."""
    root = Path(__file__).resolve().parents[2]
    text = (root / "common" / ".grok" / "skills" / "harvest" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert TIP_FORBIDDEN not in text