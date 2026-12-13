"""One open MRB per Closes issue. A second pull must not join the offer queue."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

gitclaim = importlib.import_module("gitclaim")

REPO = "SimonBarnett/hours-mcp"


def _mrb(num: str, ref: str, *, lesson: bool = False) -> "gitclaim.GitClaim":
    labels = ("harvest-lesson",) if lesson else ()
    return gitclaim.GitClaim(
        repo=REPO,
        task="MRB",
        id=num,
        event="pull_request",
        action="opened",
        line=f"https://github.com/{REPO}/pull/{num}",
        refs=(ref,),
        title="Phase 0 list",
        body=f"Closes {ref}",
        labels=labels,
        harvest_lesson=lesson,
    )


def _ids(doc: dict) -> list[str]:
    return [
        str(row.get("id"))
        for row in doc["unaccepted"]
        if str(row.get("task")) == "MRB"
    ]


def test_second_mrb_for_same_issue_is_skipped_and_dropped():
    doc = gitclaim._empty_queue()
    assert gitclaim._append_unaccepted(doc, _mrb("71", "#1")) == "added"
    assert gitclaim._append_unaccepted(doc, _mrb("72", "#1")) == "skipped"
    assert _ids(doc) == ["71"]


def test_lower_pr_replaces_higher_duplicate():
    doc = gitclaim._empty_queue()
    assert gitclaim._append_unaccepted(doc, _mrb("90", "#1")) == "added"
    assert gitclaim._append_unaccepted(doc, _mrb("70", "#1")) == "added"
    assert _ids(doc) == ["70"]


def test_different_issue_still_enqueues():
    doc = gitclaim._empty_queue()
    assert gitclaim._append_unaccepted(doc, _mrb("70", "#1")) == "added"
    assert gitclaim._append_unaccepted(doc, _mrb("80", "#2")) == "added"
    assert _ids(doc) == ["70", "80"]


def test_accepted_mrb_blocks_further_unaccepted_for_that_issue():
    doc = gitclaim._empty_queue()
    doc["accepted"] = [
        {
            "repo": REPO,
            "task": "MRB",
            "id": "71",
            "refs": ["#1"],
        }
    ]
    assert gitclaim._append_unaccepted(doc, _mrb("72", "#1")) == "skipped"
    assert _ids(doc) == []


def test_harvest_lesson_citing_same_issue_is_not_collapsed():
    doc = gitclaim._empty_queue()
    assert gitclaim._append_unaccepted(doc, _mrb("71", "#1")) == "added"
    assert gitclaim._append_unaccepted(doc, _mrb("200", "#1", lesson=True)) == "added"
    assert _ids(doc) == ["71", "200"]


def test_collapse_existing_pile_on_refresh_of_keeper():
    doc = gitclaim._empty_queue()
    for num in ("71", "72", "73"):
        doc["unaccepted"].append(
            {
                "repo": REPO,
                "task": "MRB",
                "id": num,
                "refs": ["#1"],
                "seq": int(num),
            }
        )
    assert gitclaim._append_unaccepted(doc, _mrb("71", "#1")) == "duplicate"
    assert _ids(doc) == ["71"]
