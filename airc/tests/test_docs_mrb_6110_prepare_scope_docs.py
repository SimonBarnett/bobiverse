"""docs/mrb-6110: FR #6108 docs no longer advertise VIA_EFORM/VIA_EXEC SDK opt-ins."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_docs_mrb_6110_priority_client_winrun_only():
    """FR #7726 / #7130 / #10027: CLI default prepare; Session 0 uses prepare-form."""
    text = (ROOT / "docs" / "airc-priority-client.md").read_text(encoding="utf-8")
    assert "AIRC_PRIORITY_PREPARE_LEGACY=1" in text
    assert "AIRC_PRIORITY_WCF_PREPARE=1" in text
    assert "PRIORITY prepare-form" in text


def test_docs_mrb_6110_remote_control_no_via_optin():
    text = (ROOT / "docs" / "airc-remote-control.md").read_text(encoding="utf-8")
    assert "FR #6108: no VIA_EFORM/VIA_EXEC SDK opt-in" in text


def test_docs_mrb_6110_priority_worker_readme():
    text = (ROOT / "priority-worker" / "README.md").read_text(encoding="utf-8")
    assert "FR #10027" in text
    assert "AIRC_PRIORITY_PREPARE_LEGACY=1" in text
    assert "exactly one EFORM row" in text
