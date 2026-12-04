"""FR #13155: one FIX per failure, and the parent is not dispatched."""
from __future__ import annotations

import build_progress


def test_fr13155_one_fix_blocks_the_parent():
    row = {
        "code": "1.1.2",
        "name": "build-webhooks",
        "head_sha": "abc",
        "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/9",
        "conclusion": "failure",
        "fail_log": "assert 0 == 1",
    }
    opened: dict[tuple[str, str], int] = {}
    comments: list[int] = []
    parents: list[str] = []

    def _open(code, body):
        assert "assert 0 == 1" in body
        assert code == "1.1.2"
        return 55

    blocked = build_progress.one_fix([row], opened, _open, lambda n, _b: comments.append(n))
    assert blocked == ["1.1.2"]
    assert opened[("1.1.2", "abc")] == 55
    again = build_progress.one_fix([row], opened, _open, lambda n, _b: comments.append(n))
    assert again == ["1.1.2"]
    assert comments == [55]
    assert parents == []
