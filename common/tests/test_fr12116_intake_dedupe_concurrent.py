"""FR #12116: in-process lock prevents twin issues on concurrent same dedupe_key."""
from __future__ import annotations

import threading
from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
DKEY = "a" * 32


def _payload(idem: str, title: str) -> dict:
    return {
        "kind": "issue",
        "repo": REPO,
        "title": title,
        "body": "evidence",
        "idempotency_key": idem,
        "dedupe_key": DKEY,
    }


def test_concurrent_same_dedupe_key_one_issue(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    barrier = threading.Barrier(2)
    results: list[intake.IntakeResult] = []
    lock = threading.Lock()

    def worker(idem: str, title: str) -> None:
        barrier.wait()
        res = intake.process_intake(
            tmp_path,
            _payload(idem, title),
            filer=filer,
            rate=intake.RateLimiter(per_min=60),
            client_ip="127.0.0.1",
        )
        with lock:
            results.append(res)

    t1 = threading.Thread(target=worker, args=("c1", "stall redqueen a"))
    t2 = threading.Thread(target=worker, args=("c2", "stall redqueen b"))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert len(results) == 2
    actions = {str(r.body.get("action") or "") for r in results}
    assert "filed" in actions
    assert len(filer.issues) == 1
    assert "commented" in actions or any(r.body.get("duplicate") for r in results)