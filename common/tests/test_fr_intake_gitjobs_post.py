"""FR #13605: POST intake stores a row and returns before GitHub.

Intake is not rate limited. A 1/minute limiter must not turn later posts into 429.
"""
from __future__ import annotations

import json

import bobcallback
import intake


REPO = "SimonBarnett/bobiverse"


def _post(home, filer, title: str, rate: intake.RateLimiter) -> tuple[int, dict]:
    raw = json.dumps(
        {
            "kind": "issue",
            "repo": REPO,
            "title": title,
            "body": "stored before github",
        }
    ).encode("utf-8")
    code, payload = bobcallback.handle_request(
        "POST",
        "/bob/v1/intake",
        {"Content-Type": "application/json"},
        raw,
        "127.0.0.1",
        home,
        set(),
        filer=filer,
        intake_rate=rate,
    )
    return code, json.loads(payload.decode("utf-8"))


def test_post_stores_pending_and_does_not_create_issue(tmp_path):
    filer = intake.FakeGitHubFiler()
    code, body = _post(tmp_path, filer, "disk full on the shop", intake.RateLimiter(per_min=1))
    assert code == 202
    assert body.get("number") is None
    assert body.get("state") == "pending"
    assert filer.issues == []
    rec = intake.load_record(tmp_path, str(body["intake_id"]))
    assert rec is not None
    assert rec.get("state") == "pending"


def test_intake_http_is_not_rate_limited(tmp_path):
    filer = intake.FakeGitHubFiler()
    rate = intake.RateLimiter(per_min=1)
    codes = []
    for i in range(4):
        code, body = _post(tmp_path, filer, f"unlimited intake row {i}", rate)
        codes.append(code)
        assert body.get("state") == "pending"
    assert codes == [202, 202, 202, 202]
    assert filer.issues == []
