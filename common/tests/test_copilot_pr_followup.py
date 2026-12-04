"""A finished FR with no pull is one more task: open the PR. Then GIVEUP."""
from __future__ import annotations

import sys
from pathlib import Path

COMMON = Path(__file__).resolve().parents[1] / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_copilot_seat as ecs  # noqa: E402


def _parsed():
    return {"task": "FR", "repo": "SimonBarnett/bobiverse", "num": "13054"}


def test_fr_without_pull_followup_opens_pr(tmp_path, monkeypatch):
    monkeypatch.setattr(ecs, "pull_ref_from_github", lambda *a, **k: None)
    monkeypatch.setattr(ecs, "mark_pr_ready_for_review", lambda *a, **k: "already-ready")
    posts: list[dict] = []
    seen = {"n": 0}

    def post(path, body):
        posts.append(body)
        return {"id": f"t{len(posts)}", "status": 201}

    def get(path):
        seen["n"] += 1
        if seen["n"] == 1:
            return {
                "state": "completed",
                "html_url": "https://github.com/SimonBarnett/bobiverse/issues/13054",
            }
        return {
            "state": "completed",
            "pull_requests": [
                {"html_url": "https://github.com/SimonBarnett/bobiverse/pull/99"}
            ],
        }

    out = ecs.dispatch_copilot_job(
        _parsed(),
        nick="flamingo-copilot2",
        model="gpt",
        shop="#flamingo",
        install_root=tmp_path,
        post=post,
        get=get,
        sleep=lambda _s: None,
    )
    assert out["status"] == "done"
    assert out["url"].endswith("/pull/99")
    assert len(posts) == 2
    assert "previous run" not in posts[0]["prompt"]
    assert "Create a pull request that implements this FR" in posts[1]["prompt"]
    assert "Closes SimonBarnett/bobiverse#13054" in posts[1]["prompt"]


def test_second_run_without_pull_still_giveup(tmp_path, monkeypatch):
    monkeypatch.setattr(ecs, "pull_ref_from_github", lambda *a, **k: None)
    posts: list[dict] = []

    def post(path, body):
        posts.append(body)
        return {"id": f"t{len(posts)}", "status": 201}

    def get(path):
        return {
            "state": "completed",
            "html_url": "https://github.com/SimonBarnett/bobiverse/issues/13054",
        }

    out = ecs.dispatch_copilot_job(
        _parsed(),
        nick="flamingo-copilot2",
        model="gpt",
        shop="#flamingo",
        install_root=tmp_path,
        post=post,
        get=get,
        sleep=lambda _s: None,
    )
    assert out["status"] == "giveup"
    assert out["reason"] == "no-pull-url"
    assert len(posts) == 2


def test_followup_keeps_task_when_status_is_state_string(tmp_path, monkeypatch):
    monkeypatch.setattr(ecs, "pull_ref_from_github", lambda *a, **k: None)
    monkeypatch.setattr(ecs, "mark_pr_ready_for_review", lambda *a, **k: "already-ready")
    seen = {"n": 0}

    def post(path, body):
        if "previous run" in body["prompt"]:
            return {"id": "follow-1", "status": "queued", "state": "queued"}
        return {"id": "first", "status": 201}

    def get(path):
        seen["n"] += 1
        if seen["n"] == 1:
            return {
                "state": "completed",
                "html_url": "https://github.com/SimonBarnett/bobiverse/issues/13054",
            }
        return {
            "state": "completed",
            "pull_requests": [
                {"html_url": "https://github.com/SimonBarnett/bobiverse/pull/99"}
            ],
        }

    out = ecs.dispatch_copilot_job(
        _parsed(),
        nick="marchhare-copilot1",
        model="gpt",
        shop="#marchhare",
        install_root=tmp_path,
        post=post,
        get=get,
        sleep=lambda _s: None,
    )
    assert out["status"] == "done"
    assert path_was_polled(seen)


def path_was_polled(seen: dict) -> bool:
    return seen["n"] >= 2


def test_harvest_lesson_prompt_is_vision_triage(tmp_path):
    body = ecs.build_dispatch_body(
        {"task": "MRB", "repo": "SimonBarnett/bobiverse", "num": "13135"},
        nick="flamingo-copilot1",
        model="gpt",
        title="lesson(harvest): send username with the same login",
        home=tmp_path,
    )
    prompt = body["prompt"]
    assert "HARVEST LESSON TRIAGE" in prompt
    assert "VISION.md" in prompt
    assert "not-worth-it:" in prompt
    assert "Hostile" not in prompt
    assert "Closes SimonBarnett/bobiverse#13135" in prompt


def test_harvest_lesson_not_worth_it_does_not_invent_a_pull(tmp_path, monkeypatch):
    monkeypatch.setattr(ecs, "pull_ref_from_github", lambda *a, **k: None)
    posts: list[dict] = []

    def post(path, body):
        posts.append(body)
        return {"id": "t1", "status": 201}

    def get(path):
        return {"state": "completed", "summary": "not-worth-it: already covered by the vision"}

    out = ecs.dispatch_copilot_job(
        {"task": "MRB", "repo": "SimonBarnett/bobiverse", "num": "13135"},
        nick="flamingo-copilot1",
        model="gpt",
        shop="#flamingo",
        install_root=tmp_path,
        assign_tail="MRB SimonBarnett/bobiverse#13135 https://github.com/SimonBarnett/bobiverse/issues/13135 lesson(harvest): send username",
        post=post,
        get=get,
        sleep=lambda _s: None,
    )
    assert out["status"] == "giveup"
    assert out["reason"] == "not-worth-it"
    assert len(posts) == 1
    assert "HARVEST LESSON TRIAGE" in posts[0]["prompt"]
