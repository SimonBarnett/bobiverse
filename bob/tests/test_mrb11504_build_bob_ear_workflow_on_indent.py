"""MRB #11504: workflow_dispatch must be a sibling under on:, not column-0 under on:."""
from __future__ import annotations

import re

from repo_layout import ROOT

EAR_WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"


def test_mrb11504_workflow_dispatch_indented_under_on():
    text = EAR_WF.read_text(encoding="utf-8")
    assert re.search(r"(?m)^on:\n  workflow_dispatch:", text), (
        "workflow_dispatch must be indented under on: (GitHub rejects column-0 workflow_dispatch)"
    )
    on = re.search(r"(?ms)^on:\n(.*?)(?=^permissions:|^jobs:)", text)
    assert on, "workflow missing on: block"
    body = on.group(1)
    assert "workflow_dispatch" in body
    assert re.search(r"(?m)^  pull_request:", body), "pull_request must be sibling under on:, not nested under workflow_dispatch"
    assert not re.search(r"(?m)^workflow_dispatch:", text), "column-0 workflow_dispatch breaks GitHub Actions YAML"