"""MRB #11502: workflow_dispatch must be a child of on: in build-bob-ear.yml.

Unindented workflow_dispatch breaks GitHub Actions YAML; FR #11426 producer parity
depends on a valid on: block for push/pull_request/dispatch.
"""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

EAR_WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"


def test_mrb11502_workflow_dispatch_indented_under_on():
    text = EAR_WF.read_text(encoding="utf-8")
    m = re.search(
        r"(?ms)^on:\n(  workflow_dispatch:\n.*?)(?=^permissions:|^jobs:)",
        text,
    )
    assert m, "on: block must include indented workflow_dispatch as first trigger"
    assert "  pull_request:" in m.group(1)