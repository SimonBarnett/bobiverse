"""FR #14021: chair offer-pins/OfferBored lessons route to jeeves-troubleshooting."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
TROUBLE_SKILL = "jeeves/.grok/skills/bobiverse-jeeves-troubleshooting/SKILL.md"

LESSON_14018 = (
    "!bored nothing-queued with unaccepted MERGEABLE: check offer-pins/Handed vs empty "
    "offered_to; pin only blocks in-flight offered_to; PickBest must skip Digest/hold."
)
LESSON_13839 = (
    "A chair that says nothing queued while /gitlocal/work is non-empty is a stuck Handed "
    "set plus offer-pins.json left after ACK then QUIT."
)


def test_fr14021_resolve_offer_pins_lesson_to_troubleshooting():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: MRB #14018 bored offer-pins",
        body=f"Lessons:\n- {LESSON_14018}\n",
    )
    assert book == "bobiverse-jeeves-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr14021_resolve_handed_offer_pins_lesson_to_troubleshooting():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: chair Handed stale",
        body=f"Lessons:\n- {LESSON_13839}\n",
    )
    assert book == "bobiverse-jeeves-troubleshooting"
    assert path == TROUBLE_SKILL


def test_fr14021_generic_harvest_without_chair_cue_stays_harvest():
    book, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: session",
        body="Lessons:\n- generic harvest process tip with no jeeves chair cue\n",
    )
    assert book == "harvest"
    assert path == HARVEST_SKILL


def test_fr14021_intake_lesson_pr_targets_troubleshooting_not_harvest(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[TROUBLE_SKILL] = "# Troubleshooting\n\nIntro.\n"
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: FR #14016 bored offer-pins",
            "body": f"Session summary:\nchair\n\nLessons:\n- {LESSON_14018}\n",
            "source": {
                "skill_book": "harvest",
                "agent": "Ensure-BobiverseHarvestSkillPr",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_fr14021")
    assert rec["state"] == "filed"
    pr = filer.prs[-1]
    assert str(pr["title"]).startswith("lesson(bobiverse-jeeves-troubleshooting):")
    paths = [f.get("path") for f in pr.get("files") or []]
    assert TROUBLE_SKILL in paths
    assert HARVEST_SKILL not in paths