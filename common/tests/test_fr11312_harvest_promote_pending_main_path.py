"""FR #11312: defer harvest-lesson promote until cited product scripts exist on main."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST_SKILL = "common/.grok/skills/harvest/SKILL.md"
EAR_CMD = "common/scripts/Invoke-JeevesEarCommand.ps1"
INTAKE_PY = "common/scripts/intake.py"


def test_fr11312_lesson_cited_product_script_paths_dedupes():
    blob = (
        f"Use {EAR_CMD} and `{EAR_CMD}` for chair relay; "
        f"see also {INTAKE_PY}."
    )
    got = intake.lesson_cited_product_script_paths(blob)
    assert got == [EAR_CMD, INTAKE_PY]


def test_fr11312_blocks_promote_while_cited_script_missing_on_main(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    filer.repo_files[INTAKE_PY] = "# intake\n"
    lesson = (
        f"Send one Jeeves command with {EAR_CMD}; "
        "do not hand-append PRIVMSG lines."
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: ear relay script",
            "body": f"Session summary:\nrelay\n\nLessons:\n- {lesson}\n",
            "source": {
                "skill_book": "bobiverse-jeeves-commands",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11312_gate")
    assert rec["state"] == "harvest_promote_pending_main_path"
    assert rec.get("pending_main_path") == EAR_CMD
    assert filer.prs == []


def test_fr11312_allows_promote_when_cited_script_on_main(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    jeeves_cmd_skill = "jeeves/.grok/skills/bobiverse-jeeves-commands/SKILL.md"
    filer.repo_files[jeeves_cmd_skill] = "# Commands\n\nThin.\n"
    filer.repo_files[EAR_CMD] = "param()\n"
    lesson = f"Chair relay via {EAR_CMD} with cmd-trace."
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: ear relay landed",
            "body": f"Session summary:\nrelay\n\nLessons:\n- {lesson}\n",
            "source": {
                "skill_book": "bobiverse-jeeves-commands",
                "agent": "Invoke-BobiverseHarvest",
            },
        }
    )
    assert err is None
    rec = intake.file_submission(tmp_path, norm, filer, intake_id="in_11312_ok")
    assert rec["state"] == "filed"
    assert filer.prs


def test_fr11312_ensure_helper_uses_main_path_gate(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    filer.repo_files[HARVEST_SKILL] = "# Harvest\n\nIntro.\n"
    skill = "jeeves/.grok/skills/bobiverse-jeeves-commands/SKILL.md"
    filer.repo_files[skill] = "# Commands\n"
    lesson = f"Run {EAR_CMD} for one deterministic !help probe."
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="bobiverse-jeeves-commands",
        skill_path=skill,
        lessons=[lesson],
        summary="ensure blocked on missing main script",
        filer=filer,
    )
    assert rec["state"] == "harvest_promote_pending_main_path"
    assert rec.get("pending_main_path") == EAR_CMD
    assert filer.prs == []