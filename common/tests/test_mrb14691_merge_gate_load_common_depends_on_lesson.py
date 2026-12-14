"""MRB #14691: playbook for mrb_merge_gate Depends-on path load lives in bobiverse-bob-job-mrb."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = "mrb_merge_gate Depends-on load (intake in_4be3d835b73e476d"


def test_mrb14691_load_common_depends_on_lesson_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    start = text.index(NEEDLE)
    window = text[start : start + 360]
    assert "_load_common_depends_on()" in window
    assert "never bare `import depends_on`" in window
    assert "sys.path" in window


def test_mrb14691_lesson_not_in_harvest_skill():
    harvest = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE not in harvest