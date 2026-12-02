"""FR #9140 (BOB-SOFA-01): bob-sofa worker skill — search-when-writing + join."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BOB_ROOT = Path(__file__).resolve().parents[1]
SKILL = BOB_ROOT / ".grok" / "skills" / "bob-sofa" / "SKILL.md"
VISION = BOB_ROOT / "docs" / "feature-request-bob-sofa-worker-skill-2026-11-23.md"
MOCKS = BOB_ROOT / "docs" / "mocks" / "bob-sofa"
REPO_ROOT = BOB_ROOT.parent


def test_bob_sofa_skill_file_exists():
    assert SKILL.is_file(), f"missing {SKILL} (BOB-SOFA-01 S1)"


def test_bob_sofa_skill_frontmatter_name():
    text = SKILL.read_text(encoding="utf-8")
    assert text.startswith("---")
    assert "name: bob-sofa" in text.split("---", 2)[1]


def test_bob_sofa_skill_search_join_secrets_curl():
    text = SKILL.read_text(encoding="utf-8").lower()
    for needle in (
        "search-when-writing",
        "join",
        "onboarding",
        "preflight",
        "x-sofa-skill-digest",
        "post /api/sessions",
        "trust_summary",
        "curl.exe",
        "https://agents.stackoverflow.com/skill.md",
        "webfetch",
        "irc",
        "intake",
        "never put",
        ".sofa/",
    ):
        assert needle in text, f"bob-sofa SKILL.md must mention {needle!r}"


def test_gitignore_covers_sofa_credentials():
    gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".sofa/" in gi or ".sofa" in gi


def test_bob_sofa_vision_pack_validates():
    validator = REPO_ROOT / "jeeves" / "tools" / "validate-vision-pack.py"
    assert validator.is_file()
    r = subprocess.run(
        [
            sys.executable,
            str(validator),
            str(VISION),
            "--mocks-dir",
            str(MOCKS),
        ],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr