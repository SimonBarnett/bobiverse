"""FR #13946: intake.py must not drop merge-base imports (stale seat full-file replace)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "common" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import intake_py_merge_guard as guard  # noqa: E402

INTAKE = ROOT / "common" / "scripts" / "intake.py"

pytestmark = pytest.mark.skipif(
    not INTAKE.is_file(),
    reason="intake.py missing",
)


def test_fr13946_module_import_lines_stable():
    src = INTAKE.read_text(encoding="utf-8")
    names = guard.module_import_lines(src)
    assert "import intake_gitjobs" in names
    assert "import harvest_lesson_tip" in names


def test_fr13946_dropped_import_detected():
    base = "import intake_gitjobs\nimport harvest_lesson_tip\n"
    tip = "import harvest_lesson_tip\n"
    dropped = guard.dropped_imports(base, tip)
    assert dropped == ["import intake_gitjobs"]


def test_fr13946_unchanged_tip_ok_on_repo():
    code, missing = guard.check_repo(ROOT, "origin/main")
    assert code == 0, missing


@pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("git"),
    reason="git integration",
)
def test_fr13946_git_simulated_stale_full_file(tmp_path: Path):
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    rel = Path("common/scripts/intake.py")
    targets = repo / rel.parent
    targets.mkdir(parents=True)
    full = INTAKE.read_text(encoding="utf-8")
    stale = "import harvest_lesson_tip\n# stale seat copy without gitjobs\n"
    path = repo / rel
    path.write_text(full, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-m", "base"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    base_sha = (
        subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    subprocess.run(
        ["git", "update-ref", "refs/remotes/origin/main", base_sha],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    path.write_text(stale, encoding="utf-8")
    subprocess.run(["git", "add", str(rel)], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-m", "stale tip"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    code, missing = guard.check_repo(repo, "origin/main")
    assert code == 1
    assert any("intake_gitjobs" in m for m in missing)


def test_fr13946_assert_script_exists():
    ps1 = SCRIPTS / "Assert-BobiverseIntakePyMerge.ps1"
    text = ps1.read_text(encoding="utf-8")
    assert "intake_py_merge_guard.py" in text
    assert "FR #13946" in text


def test_fr13946_workflow_wires_guard():
    wf = ROOT / ".github" / "workflows" / "check-intake-py-merge.yml"
    assert wf.is_file()
    body = wf.read_text(encoding="utf-8")
    assert "intake_py_merge_guard.py" in body
    assert "fetch-depth: 0" in body