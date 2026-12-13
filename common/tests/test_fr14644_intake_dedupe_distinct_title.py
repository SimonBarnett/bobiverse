"""FR #14644: msgfp dedupe must not fold different intake titles into one issue."""
from __future__ import annotations

from pathlib import Path

import intake


REPO = "SimonBarnett/medatech"


def _process(home: Path, payload: dict, filer: intake.FakeGitHubFiler) -> intake.IntakeResult:
    return intake.process_intake(
        home,
        payload,
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )


def test_fr14644_title_key_keeps_distinct_zmed_alive_titles():
    import intake_gitjobs

    a = intake_gitjobs.intake_title_key("zmed-alive-1612", "")
    b = intake_gitjobs.intake_title_key("zmed-alive-140211", "")
    assert a != b


def test_fr14644_normalize_keeps_distinct_zmed_alive_titles():
    a = intake.normalize_message_for_dedupe("zmed-alive-1612", "up")
    b = intake.normalize_message_for_dedupe("zmed-alive-140211", "up")
    assert a != b
    assert "1612" in a
    assert "140211" in b


def test_fr14644_different_title_same_body_files_separate_issue(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    r1 = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "zmed-alive-140211",
            "body": "up",
            "idempotency_key": "fr14644-a",
        },
        filer,
    )
    r2 = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "zmed-alive-1612",
            "body": "up",
            "idempotency_key": "fr14644-b",
        },
        filer,
    )
    assert r1.body.get("action") == "filed"
    assert r2.body.get("action") == "filed"
    assert r1.body.get("number") != r2.body.get("number")
    assert len(filer.issues) == 2