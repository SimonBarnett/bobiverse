"""FR #13153: the chair GETs /gitlocal and lists in-progress codes."""
from __future__ import annotations

import io
import json
from pathlib import Path

import build_progress


def test_fr13153_get_timer_and_no_sql_import():
    assert build_progress.POLL_S <= 60
    assert build_progress.poll_due(0, 59, True) is False
    assert build_progress.poll_due(0, 60, True) is True
    assert build_progress.poll_due(0, 120, False) is False
    src = Path(build_progress.__file__).read_text(encoding="utf-8")
    assert "import gitjobs_store" not in src
    assert 'method="GET"' in src


def test_fr13153_fixture_get_changes_the_list(monkeypatch):
    payload = json.dumps(
        {"builds": [{"code": "1.1.2", "name": "webhooks", "status": "in_progress"}]}
    ).encode()

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    seen = {}

    def _open(req, timeout=0):
        seen["method"] = req.method
        return _Resp(payload)

    monkeypatch.setattr(build_progress.urllib.request, "urlopen", _open)
    rows = build_progress.fetch_build_rows("http://127.0.0.1:7700/gitlocal/build")
    assert seen["method"] == "GET"
    assert build_progress.progress_lines(rows) == ["build: 1.1.2 webhooks in_progress"]
    assert build_progress.progress_lines([{"code": "1.1", "status": "completed", "conclusion": "success"}]) == []
