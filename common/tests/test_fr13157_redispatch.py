"""FR #13157: a closed FIX re-dispatches once; failure does not release the parent."""
from __future__ import annotations

import build_progress


def test_fr13157_closed_fix_then_success_or_failure():
    sent: set[tuple[str, str]] = set()
    closed = [{"code": "1.1.2", "head_sha": "abc", "fix_state": "closed", "conclusion": ""}]
    assert build_progress.redispatch_closed(closed, sent) == ["1.1.2"]
    assert build_progress.redispatch_closed(closed, sent) == []
    assert build_progress.parent_held(["1.1.2"], closed) is True
    ok = [{"code": "1.1.2", "head_sha": "def", "conclusion": "success", "fix_state": "closed"}]
    assert build_progress.parent_held(["1.1.2"], ok) is False
    failed = [{"code": "1.1.2", "head_sha": "eee", "conclusion": "failure", "fail_log": "again"}]
    assert build_progress.parent_held(["1.1"], failed) is True
    opened: dict[tuple[str, str], int] = {}
    blocked = build_progress.one_fix(failed, opened, lambda _c, _b: 9, lambda *_a: None)
    assert blocked == ["1.1.2"]
    assert "1.1" not in blocked
