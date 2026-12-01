"""FR #11278: gate harvest merge=union tips that stack duplicate harvest-tip anchors."""
from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "common" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import intake
import check_harvest_tip_anchors as chta

mrb_merge_gate = importlib.import_module("mrb_merge_gate")


TIP_A = "<!-- harvest-tip:intake-in_ens_a92c9df8cb5f -->"
BULLET = "- gitjobs identity lesson."
EOF = intake.HARVEST_LESSONS_EOF_MARKER
HEADING = intake.HARVESTED_LESSONS_HEADING


def _skill(*blocks: str) -> str:
    body = "\n".join(blocks) + "\n"
    return f"# harvest\n\n{HEADING}\n\n{body}{EOF}\n"


def test_fr11278_newly_duplicated_anchor_detected():
    base = _skill(f"{TIP_A}\n{BULLET}")
    head = _skill(f"{TIP_A}\n{BULLET}", f"{TIP_A}\n{BULLET}")
    assert intake.harvest_tip_anchors_newly_duplicated(base, head) == [
        "intake-in_ens_a92c9df8cb5f"
    ]


def test_fr11278_legacy_duplicate_on_base_does_not_trip():
    dup = _skill(f"{TIP_A}\n{BULLET}", f"{TIP_A}\n{BULLET}")
    assert intake.harvest_tip_anchors_newly_duplicated(dup, dup) == []


def test_fr11278_dedupe_keeps_first_block():
    head = _skill(f"{TIP_A}\n{BULLET}", f"{TIP_A}\n- second copy.\n")
    out = intake.dedupe_harvest_tip_blocks(head)
    assert out.count(TIP_A) == 1
    assert "- second copy." not in out
    assert BULLET in out


def test_fr11278_merge_gate_refuses_new_duplicate(monkeypatch):
    skill_path = "common/.grok/skills/harvest/SKILL.md"
    base = _skill(f"{TIP_A}\n{BULLET}")
    head = _skill(f"{TIP_A}\n{BULLET}", f"{TIP_A}\n{BULLET}")

    monkeypatch.setattr(
        mrb_merge_gate,
        "_fetch_pull_json",
        lambda *a, **k: {
            "head": {"sha": "headsha"},
            "base": {"sha": "basesha"},
        },
    )
    monkeypatch.setattr(
        mrb_merge_gate,
        "fetch_pr_changed_filenames",
        lambda *a, **k: [skill_path],
    )

    def _file(repo, path, ref, token=None):
        if ref == "basesha":
            return base
        if ref == "headsha":
            return head
        return ""

    monkeypatch.setattr(mrb_merge_gate, "fetch_file_at_ref", _file)
    ok, reason = mrb_merge_gate.evaluate_harvest_tip_anchor_merge_gate("o/r", "1", token="t")
    assert not ok
    assert "ens_a92c9df8cb5f" in reason


def test_fr11278_check_script_on_clean_tip_branch(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "fr11278@test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "fr11278"], cwd=repo, check=True)
    skill = repo / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(_skill(f"{TIP_A}\n{BULLET}"), encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, check=True)
    subprocess.run(["git", "branch", "-M", "main"], cwd=repo, check=True)
    subprocess.run(["git", "checkout", "-b", "tip"], cwd=repo, check=True)
    skill.write_text(
        _skill(f"{TIP_A}\n{BULLET}", "<!-- harvest-tip:intake-in_newonly -->\n- only here.\n"),
        encoding="utf-8",
        newline="\n",
    )
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "tip"], cwd=repo, check=True)
    assert (
        chta.main(["--root", str(repo), "--base-ref", "main", str(skill.relative_to(repo))])
        == 0
    )
    skill.write_text(_skill(f"{TIP_A}\n{BULLET}", f"{TIP_A}\n{BULLET}"), encoding="utf-8", newline="\n")
    assert (
        chta.main(["--root", str(repo), "--base-ref", "main", str(skill.relative_to(repo))])
        == 1
    )


def test_fr11278_harvest_skill_pins_union_merge_gate_lesson():
    text = (ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    tip = "<!-- harvest-tip:intake-in_b47b172f2e7c4048 -->"
    assert text.count(tip) == 1
    eof = text.index(EOF)
    assert text.index(tip) < eof
    assert "check_harvest_tip_anchors" in text
    assert "11278" in text