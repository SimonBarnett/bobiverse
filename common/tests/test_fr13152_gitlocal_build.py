"""FR #13152: workflow_run is stored on /gitlocal and served by GET."""
from __future__ import annotations

import json

import build_gitlocal
import gitjobs_http


def test_fr13152_post_then_get_and_no_chair_post(monkeypatch):
    build_gitlocal.reset()
    build_gitlocal.set_catalog(
        [{"code": "1.1.2", "yml": "SimonBarnett/bobiverse:.github/workflows/build-webhooks.yml"}]
    )
    posted: list[str] = []

    def _boom(*_a, **_k):
        posted.append("post")
        raise AssertionError("chair POST")

    monkeypatch.setattr("urllib.request.urlopen", _boom)
    body = json.dumps(
        {
            "workflow_run": {
                "path": ".github/workflows/build-webhooks.yml",
                "name": "build-webhooks",
                "status": "completed",
                "conclusion": "failure",
                "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
                "head_sha": "abc",
                "fail_log": "pytest failed",
            }
        }
    )
    code, raw = gitjobs_http.handle_git_http("POST", "/gitlocal/build", body)
    assert code == 200
    got_code, got_raw = gitjobs_http.handle_git_http("GET", "/gitlocal/build?code=1.1.2", b"")
    assert got_code == 200
    row = json.loads(got_raw)["build"]
    assert row["build_id"] == "1.1.2"
    assert row["fail_log"] == "pytest failed"
    assert posted == []
    assert "gitjobs_store" not in open(build_gitlocal.__file__, encoding="utf-8").read()
