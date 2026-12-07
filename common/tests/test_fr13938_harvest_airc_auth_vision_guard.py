"""FR #13938: reject harvest tips that contradict airc/VISION control-channel auth."""
from __future__ import annotations

import harvest_lesson_stale_auto_close as hlsc
import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
AIRCS_SKILL = "airc/.grok/skills/bobiverse-airc/SKILL.md"

CONTRADICTS_VISION = (
    "Airc console auth must treat +o/+h/+a/+q on any joined channel as enough; "
    "shop-only ChannelMemberMap denies ops who are not in that channel."
)
CONTROL_CHANNEL_LESSON = (
    "Airc shell auth stays live +o/+h on the control channel only; "
    "ChannelMemberMap is control-channel scoped by design (FR #3639)."
)

VISION_CONTROL_ONLY = """
| S3 | Remote shell wire | ops/half-ops auth on control channel |
  auth: live +o/+h/+a/+q on control only (no operators.txt roster)
"""

VISION_ANY_JOINED = """
| S3 | Remote shell wire | ops/half-ops auth from any joined channel the console tracks |
  auth: live +o/+h/+a/+q on control only (stale architecture line)
"""


def test_fr13938_vision_mode_from_md():
    assert intake.airc_vision_auth_mode_from_md(VISION_CONTROL_ONLY) == "control_only"
    assert intake.airc_vision_auth_mode_from_md(VISION_ANY_JOINED) == "any_joined"


def test_fr13938_s3_any_joined_wins_over_stale_arch_line():
    combined = (
        "| S3 | Remote shell wire | ops/half-ops auth from any joined channel |\n"
        "  auth: live +o/+h/+a/+q on control only (no operators.txt roster)\n"
    )
    assert intake.airc_vision_auth_mode_from_md(combined) == "any_joined"


def test_fr13938_wrong_book_harvest_when_lesson_contradicts_live_vision():
    mode = intake.airc_vision_auth_mode_from_md(intake._default_airc_vision_md())
    wrong = intake._harvest_tip_bullet_wrong_book(
        CONTROL_CHANNEL_LESSON, HARVEST_SKILL
    )
    if mode == "any_joined":
        assert wrong is True
    elif mode == "control_only":
        assert (
            intake._harvest_tip_bullet_wrong_book(CONTRADICTS_VISION, HARVEST_SKILL)
            is True
        )


def test_fr13938_detects_off_vision_per_canonical_mode():
    assert intake.is_airc_auth_contradicts_vision_lesson(
        CONTRADICTS_VISION, vision_md=VISION_CONTROL_ONLY
    )
    assert not intake.is_airc_auth_contradicts_vision_lesson(
        CONTRADICTS_VISION, vision_md=VISION_ANY_JOINED
    )
    assert intake.is_airc_auth_contradicts_vision_lesson(
        CONTROL_CHANNEL_LESSON, vision_md=VISION_ANY_JOINED
    )
    assert not intake.is_airc_auth_contradicts_vision_lesson(
        CONTROL_CHANNEL_LESSON, vision_md=VISION_CONTROL_ONLY
    )


def test_fr13938_filter_drops_contradicting_lesson():
    out = intake.filter_vision_contradicting_lessons(
        [CONTRADICTS_VISION, CONTROL_CHANNEL_LESSON],
        vision_md=VISION_CONTROL_ONLY,
    )
    assert out == [CONTROL_CHANNEL_LESSON]


def test_fr13938_intake_skips_lesson_pr_for_off_vision_airc_auth(tmp_path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[AIRCS_SKILL] = "# airc\n\nThin.\n"
    filer.repo_files["airc/VISION.md"] = VISION_CONTROL_ONLY
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: airc console auth on any channel",
            "body": (
                "Session summary:\nwrong auth policy\n\n"
                f"Lessons:\n- {CONTRADICTS_VISION}\n"
            ),
            "source": {
                "skill_book": "harvest",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_13938_skip")
    assert rec["state"] == "lesson_already_covered"
    assert not filer.prs


def test_fr13938_stale_close_wrong_book_off_vision_airc_tip():
    main = (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    head = (
        "# harvest\n\n"
        + intake.HARVESTED_LESSONS_HEADING
        + "\n\n"
        + "<!-- harvest-tip:intake-in_ens_c9e8bb85c550 -->\n"
        + f"- {CONTRADICTS_VISION}\n"
        + intake.HARVEST_LESSONS_EOF_MARKER
        + "\n"
    )
    stale, reason = intake.harvest_lesson_pr_superseded_vs_main(
        main, head, HARVEST_SKILL
    )
    # Wrong-book only when the checkout's airc/VISION.md is still control-only.
    if intake.airc_vision_auth_mode_from_md(intake._default_airc_vision_md()) == (
        "control_only"
    ):
        assert stale is True
        assert "wrong_book" in reason
    else:
        assert stale is False


def test_fr13938_harvest_stale_auto_close_respects_vision(tmp_path):
    stale, _ = hlsc.pr_is_stale_harvest_lesson(
        REPO,
        {
            "title": f"lesson(harvest): {CONTRADICTS_VISION[:40]}",
            "labels": ["harvest-lesson"],
            "draft": False,
            "head": {"ref": "intake/in_ens_c9e8bb85c550"},
        },
        get_main=lambda _r, _p, _ref: (
            "# harvest\n\n"
            + intake.HARVESTED_LESSONS_HEADING
            + "\n\n"
            + intake.HARVEST_LESSONS_EOF_MARKER
            + "\n"
        ),
        get_head=lambda _r, _p, _ref: (
            "# harvest\n\n"
            + intake.HARVESTED_LESSONS_HEADING
            + "\n\n"
            + "<!-- harvest-tip:intake-in_ens_c9e8bb85c550 -->\n"
            + f"- {CONTRADICTS_VISION}\n"
            + intake.HARVEST_LESSONS_EOF_MARKER
            + "\n"
        ),
    )
    if intake.airc_vision_auth_mode_from_md(intake._default_airc_vision_md()) == (
        "control_only"
    ):
        assert stale is True