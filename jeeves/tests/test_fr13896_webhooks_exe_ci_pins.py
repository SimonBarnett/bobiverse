"""FR #13896: build-webhooks-exe uses explicit pytest pins, not test_*webhook* glob."""
from __future__ import annotations

import re

from repo_layout import ROOT

from webhooks_exe_ci_pins import (
    WEBHOOKS_EXE_CI_EXCLUDED_GLOB_HITS,
    WEBHOOKS_EXE_CI_PYTEST_PATHS,
    pytest_argv,
)

WF = ROOT / ".github" / "workflows" / "build-webhooks-exe.yml"


def test_fr13896_workflow_does_not_glob_webhook_tests():
    text = WF.read_text(encoding="utf-8")
    assert "name: build-webhooks-exe\n" in text
    assert "test_*webhook*" not in text
    assert "Get-ChildItem" not in text or "-Filter 'test_*webhook*'" not in text
    assert "webhooks_exe_ci_pins" in text


def test_fr13896_pin_paths_exist_and_exclude_monitor_heal():
    argv = pytest_argv()
    assert len(argv) == len(WEBHOOKS_EXE_CI_PYTEST_PATHS)
    excluded = set(WEBHOOKS_EXE_CI_EXCLUDED_GLOB_HITS)
    for rel in WEBHOOKS_EXE_CI_PYTEST_PATHS:
        assert rel not in excluded
        assert (ROOT / rel).is_file(), rel


def test_fr13896_workflow_invokes_pin_helper():
    text = WF.read_text(encoding="utf-8")
    block = text.split("- name: Pin tests", 1)[1].split("- name: Build webhooks.exe", 1)[0]
    assert "webhooks_exe_ci_pins" in block
    assert re.search(r"pytest_argv|webhooks_exe_ci_pins", block)