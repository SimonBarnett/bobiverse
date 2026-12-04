"""Pin Jeeves fixes that landed while the issues stayed open."""
from __future__ import annotations

from repo_layout import REPO, ROOT

WORKFLOW = ROOT / ".github" / "workflows" / "build-jeeves.yml"
CONFTEST = REPO / "jeeves" / "tests" / "conftest.py"
PACK = ROOT / "scripts" / "Pack-BobiverseRelease.ps1"
ASK = ROOT / "common" / "scripts" / "ask_webhook.py"


def test_build_jeeves_pytest_step_imports_get_filehash():
    text = WORKFLOW.read_text(encoding="utf-8")
    step = text.split("Pytest jeeves/tests", 1)[1].split("- name:", 1)[0]
    assert "Get-FileHash" in step
    assert step.index("Get-FileHash") < step.index("python -m pytest")


def test_conftest_does_not_autouse_live_report_fixture():
    text = CONFTEST.read_text(encoding="utf-8")
    assert "JEEVES_MONITOR_LIVE_REPORT_FIXTURE" not in text


def test_pack_stages_monitor_start_for_jeeves():
    text = PACK.read_text(encoding="utf-8")
    assert "monitor-start" in text
    assert "jeeves" in text


def test_ask_webhook_paths_exist():
    text = ASK.read_text(encoding="utf-8")
    assert 'ASK_PATH = "/bob/v1/ask"' in text
    assert "/bob/v1/ask/health" in text
