"""FR #11531: foreign-FR harvest lessons dedupe to on-main harvest-tip incident class."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
BOOK = Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP_GIVEUP = "intake-in_083b6b5151a84db3"
TIP_NACK = "intake-in_01cc07c997574e62"

# MRB #11530 paraphrase: same incident class as tip #11526, different wording.
PARAPHRASE_POST_ACK_GIVEUP = (
    "Foreign FR with no GitHub repo/issue for the product: ACK then GIVEUP "
    "product_repo_missing; never DONE with invented URL when gh cannot see the repo"
)
PARAPHRASE_PRE_ACK_NACK = (
    "Cloud seat foreign FR repo missing on GitHub: NACK product_repo_missing "
    "on 404/410 before ACK; never workspace bob install_root for foreign FR"
)
NOVEL_LESSON = (
    "FR-11531-only: queue dedupe stamps foreign_fr_incident class on "
    "covered_tip_markers when intake id differs from on-main tip anchor"
)


def _main_harvest_md() -> str:
    text = BOOK.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    return text[:eof]


def test_foreign_fr_post_ack_paraphrase_cites_giveup_tip(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_md()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: foreign FR GIVEUP paraphrase",
            "body": (
                "Session summary:\ndedupe paraphrase\n\n"
                f"Lessons:\n- {PARAPHRASE_POST_ACK_GIVEUP}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
                "machine": "redqueen",
                "seat": "redqueen-11531",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(
        tmp_path, norm, filer, intake_id="in_da1f2887a3624e26"
    )
    assert rec["state"] == "lesson_already_covered"
    assert rec.get("lesson_count", 1) == 0
    markers = rec.get("covered_tip_markers") or []
    assert TIP_GIVEUP in markers
    assert filer.prs == []


def test_foreign_fr_pre_ack_paraphrase_cites_nack_tip(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_md()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: foreign FR NACK paraphrase",
            "body": (
                "Session summary:\npre-ACK\n\n"
                f"Lessons:\n- {PARAPHRASE_PRE_ACK_NACK}\n"
            ),
            "source": {"skill_book": "harvest", "agent": "Invoke-BobiverseHarvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_test_pre_ack")
    assert rec["state"] == "lesson_already_covered"
    assert TIP_NACK in (rec.get("covered_tip_markers") or [])
    assert TIP_GIVEUP not in (rec.get("covered_tip_markers") or [])


def test_pre_ack_tip_does_not_cover_post_ack_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_md()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: post-ACK only",
            "body": f"Lessons:\n- {PARAPHRASE_POST_ACK_GIVEUP}\n",
            "source": {"skill_book": "harvest"},
        }
    )
    assert err is None
    marker = intake.foreign_fr_covered_tip_marker_for_lesson(
        _main_harvest_md(), PARAPHRASE_POST_ACK_GIVEUP
    )
    assert marker == TIP_GIVEUP
    assert (
        intake.foreign_fr_covered_tip_marker_for_lesson(
            _main_harvest_md(),
            "Foreign FR: NACK product_repo_missing before ACK only",
        )
        == TIP_NACK
    )


def test_mixed_bundle_promotes_novel_line(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_md()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: mixed foreign FR bundle",
            "body": (
                "Lessons:\n"
                f"- {PARAPHRASE_POST_ACK_GIVEUP}\n"
                f"- {NOVEL_LESSON}\n"
            ),
            "source": {"skill_book": "harvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_mixed_11531")
    assert rec["state"] == "filed"
    assert filer.prs
    content = filer.repo_files.get(HARVEST_SKILL, "")
    assert "FR-11531-only" in content
    assert PARAPHRASE_POST_ACK_GIVEUP not in content


def test_intake_public_fields_include_covered_tip_markers(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_md()
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: HTTP response markers",
            "body": f"Lessons:\n- {PARAPHRASE_POST_ACK_GIVEUP}\n",
            "source": {"skill_book": "harvest"},
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_http_11531")
    pub = intake._intake_public_fields(rec)
    assert pub["state"] == "lesson_already_covered"
    assert TIP_GIVEUP in (pub.get("covered_tip_markers") or [])


def test_ensure_skill_pr_paraphrase_no_pr(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = _main_harvest_md()
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST_SKILL,
        lessons=[PARAPHRASE_POST_ACK_GIVEUP],
        summary="foreign FR dedupe ensure path",
        filer=filer,
        intake_id="in_ens_11531",
    )
    assert rec["state"] == "lesson_already_covered"
    assert TIP_GIVEUP in (rec.get("covered_tip_markers") or [])
    assert filer.prs == []