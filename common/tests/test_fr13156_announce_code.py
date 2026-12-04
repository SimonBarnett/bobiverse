"""FR #13156: a successful GET announces the catalog code once."""
from __future__ import annotations

import build_progress


def test_fr13156_success_line_has_the_code():
    rows = [{
        "code": "1.1",
        "name": "jeeves-msi",
        "conclusion": "success",
        "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/3",
    }]
    line = build_progress.announce_line("1.1", rows)
    assert line is not None
    assert "1.1" in line
    assert "jeeves-msi" in line
    assert build_progress.announce_line("1.1", [{"code": "1.1", "name": "jeeves-msi"}]) is None
