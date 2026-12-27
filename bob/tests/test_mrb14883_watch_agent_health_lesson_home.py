"""MRB #14883: Watch-AgentHealth harvest lesson lives in bobiverse-bob-worker, not harvest."""
from __future__ import annotations

import importlib.util
from unittest import mock

from repo_layout import ROOT

WATCH_PY = ROOT / "bob" / "agentwatcher" / "watch_agent_health.py"
WORKER_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = "in_e61cb47a30e14a12"
LESSON = "subprocess.call is not reached when resolve returns None"


def test_mrb14883_lesson_in_bob_worker_skill_contiguous():
    text = WORKER_SKILL.read_text(encoding="utf-8")
    i = text.index(NEEDLE)
    window = text[i : i + 400]
    assert NEEDLE in window
    assert LESSON in window


def test_mrb14883_lesson_not_in_harvest_skill():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert NEEDLE not in text


def test_mrb14883_main_never_calls_subprocess_when_no_powershell():
    spec = importlib.util.spec_from_file_location("wah_mrb14883", WATCH_PY)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with mock.patch.object(mod, "resolve_powershell", return_value=None):
        with mock.patch.object(mod.subprocess, "call") as call:
            code = mod.main()
    assert code == 127
    call.assert_not_called()