"""Dispatchable work must stay offerable.

Product lesson PRs are not lesson-of-lesson just because the playbook mentions
harvest-lesson MRB, a moved harvest tip, or "Closed duplicate" in the title.
An MRB whose title mentions BobCallback 502 is a code review, not a chair-host pin.
"""
from __future__ import annotations

import gitclaim


def test_product_lesson_mentioning_harvest_mrb_playbook_stays_offerable():
    title = "lesson(bobiverse-bob-job-mrb): MRB diff shrinks after vision on main"
    body = (
        "CAST IRON: harvest SKILL forbids harvest-lesson MRB playbooks; "
        "home is bobiverse.\n"
    )
    assert not gitclaim.is_lesson_of_lesson_pr(
        title=title, body=body, labels=("harvest-lesson",), head_ref="lesson/job-mrb"
    )


def test_moved_from_closed_harvest_tip_is_a_product_lesson():
    assert not gitclaim.is_lesson_of_lesson_pr(
        title="lesson(job-mrb): pin hostile slice to whole tail def",
        body="Honesty-box lesson. Moved from closed harvest tip #10740.\n## Lesson\n",
        labels=(),
        head_ref="lesson/job-mrb-pin",
    )


def test_closed_duplicate_title_is_a_product_lesson():
    assert not gitclaim.is_lesson_of_lesson_pr(
        title="lesson(harvest): Closed duplicate/twin intake -> NACK before gh pr create",
        body="When intake says the twin is already closed, NACK before opening a PR.\n",
        labels=("via-intake", "harvest-lesson"),
        head_ref="intake/in_example",
    )


def test_hyphenated_closed_duplicate_verdict_still_meta():
    assert gitclaim.is_lesson_of_lesson_pr(
        title="lesson(harvest-agent-skills): Harvest tip restating mrb4661",
        body="CLOSED-duplicate; DONE PASS\nRefs SimonBarnett/a-search#4683",
        labels=("harvest-lesson",),
        head_ref="intake/in_x",
    )


def test_mrb_502_title_is_not_a_chair_host_pin():
    title = "FR #10728: monitor soft-ok when BobCallback gateway 502"
    assert gitclaim.infer_require_machine(
        title=title, repo="SimonBarnett/bobiverse", ident="#10851", task="MRB"
    ) == ""
    assert gitclaim.infer_require_machine(
        title=title, repo="SimonBarnett/bobiverse", ident="#10728", task="FR"
    ) == gitclaim.fold_chair_host("walrus")
    row = {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "id": "#10851",
        "title": title,
        "require_machine": "walrus",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/10851",
    }
    assert gitclaim.row_require_machine(row) == ""
