"""FR #14270: merge preview must not drop harvest gates still on main."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "common" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_merge_preview_main_symbols as cm  # noqa: E402
import merge_preview_main_symbols as mpms  # noqa: E402

HARVEST_PS1 = "common/scripts/Invoke-BobiverseHarvest.ps1"
INTAKE_PY = "common/scripts/intake.py"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "fr14270@test")
    _git(repo, "config", "user.name", "fr14270")
    return repo


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel.replace("\\", "/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _commit_all(repo: Path, msg: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", msg)


def test_fr14270_clean_addition_passes(tmp_path: Path):
    repo = _init_repo(tmp_path)
    main_harvest = (
        "# harvest\nfunction Test-HarvestTwinDoneLoop { param($x); return $false }\n"
        "function Test-HarvestLessonPrBookMatches { return $true }\n"
    )
    _write(repo, HARVEST_PS1, main_harvest)
    _commit_all(repo, "main base")
    _git(repo, "branch", "-M", "main")
    _git(repo, "remote", "add", "origin", str(repo))
    _git(repo, "checkout", "-b", "tip")
    main_harvest += "function Test-HarvestLessonLineIsNoop { return $true }\n"
    _write(repo, HARVEST_PS1, main_harvest)
    _commit_all(repo, "noop helper")
    assert mpms.check_merge_preview(repo, base_ref="main", head_ref="HEAD") == []


def test_fr14270_stale_file_drops_main_test_harvest(tmp_path: Path):
    repo = _init_repo(tmp_path)
    old_harvest = "# harvest\nfunction Test-HarvestTwinDoneLoop { return $false }\n"
    new_harvest = (
        "# harvest\nfunction Test-HarvestTwinDoneLoop { return $false }\n"
        "function Test-HarvestLessonPrBookMatches { return $true }\n"
    )
    _write(repo, HARVEST_PS1, old_harvest)
    _commit_all(repo, "v1")
    _git(repo, "branch", "-M", "main")
    _git(repo, "checkout", "-b", "tip")
    _write(repo, HARVEST_PS1, old_harvest + "function Test-HarvestLessonLineIsNoop { return $true }\n")
    _commit_all(repo, "tip work")
    _git(repo, "checkout", "main")
    _write(repo, HARVEST_PS1, new_harvest)
    _commit_all(repo, "main adds gate")
    errs = mpms.check_merge_preview(repo, base_ref="main", head_ref="tip")
    assert any("Test-HarvestLessonPrBookMatches" in e for e in errs)
    assert any("stale base" in e or "conflict" in e for e in errs)


def test_fr14270_stale_intake_drops_routing(tmp_path: Path):
    repo = _init_repo(tmp_path)
    stale = (
        'SKILL_BOOK_OWNER_REPO = {"harvest": "SimonBarnett/bobiverse"}\n'
        "def rewrite():\n    return None\n"
    )
    main_ok = (
        'if re.search(r"(?i)harvest-priority-skills", low):\n'
        '    return "SimonBarnett/priority-mcp"\n'
        'SKILL_BOOK_OWNER_REPO = {"harvest-priority-skills": "SimonBarnett/priority-mcp"}\n'
        'SKILL_BOOK_PATHS = {"harvest-priority-skills": ".grok/skills/harvest-priority-skills/SKILL.md"}\n'
    )
    _write(repo, INTAKE_PY, stale)
    _commit_all(repo, "v1")
    _git(repo, "branch", "-M", "main")
    _git(repo, "checkout", "-b", "tip")
    _write(repo, INTAKE_PY, stale + "# tip\n")
    _commit_all(repo, "tip")
    _git(repo, "checkout", "main")
    _write(repo, INTAKE_PY, main_ok)
    _commit_all(repo, "main routing")
    errs = mpms.check_merge_preview(repo, base_ref="main", head_ref="tip")
    assert any("harvest-priority-skills" in e for e in errs)


def test_fr14270_cli_exit_on_fixture_repo(tmp_path: Path):
    repo = _init_repo(tmp_path)
    _write(repo, HARVEST_PS1, "# harvest\nfunction Test-HarvestA { }\n")
    _commit_all(repo, "a")
    _git(repo, "branch", "-M", "main")
    _git(repo, "checkout", "-b", "old")
    _write(repo, HARVEST_PS1, "# harvest\n")
    _commit_all(repo, "strip")
    _git(repo, "checkout", "main")
    _write(repo, HARVEST_PS1, "# harvest\nfunction Test-HarvestA { }\nfunction Test-HarvestB { }\n")
    _commit_all(repo, "b on main")
    rc = cm.main(["--root", str(repo), "--base-ref", "main", "--head-ref", "old"])
    assert rc == 1


def test_fr14270_guard_skips_unrelated_paths(tmp_path: Path):
    repo = _init_repo(tmp_path)
    _write(repo, "README.md", "a\n")
    _commit_all(repo, "main")
    _git(repo, "branch", "-M", "main")
    _git(repo, "checkout", "-b", "tip")
    _write(repo, "README.md", "b\n")
    _commit_all(repo, "readme")
    assert mpms.check_merge_preview(repo, base_ref="main", head_ref="HEAD") == []


def test_fr14270_harvest_skill_pins_merge_preview_check():
    text = (ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "check_merge_preview_main_symbols" in text
    assert "14270" in text