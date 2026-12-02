"""FR #11370: Copilot ear seats ACK and dispatch one addressed job per seat."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

import bob_copilot as bc
import copilot_dispatch as cd
import ear_copilot_seat as ecs
import ear_copilot_workers as ecw


MACHINE = "marchhare"
NICK = f"{MACHINE}-copilot1"
REPO = "SimonBarnett/bobiverse"
MODEL = "Copilot-MRB"
ASSIGN = (
    f"{NICK}: FR {REPO}#11370 https://github.com/{REPO}/issues/11370 "
    "FR-E: Copilot seats dispatch work to Copilot"
)


@pytest.fixture(autouse=True)
def _isolate_copilot_state():
    with ecw._CONNECTED_COPILOT_LOCK:
        ecw._CONNECTED_COPILOT.clear()
    with ecw._BUSY_COPILOT_LOCK:
        ecw._BUSY_COPILOT.clear()
    yield
    with ecw._CONNECTED_COPILOT_LOCK:
        ecw._CONNECTED_COPILOT.clear()
    with ecw._BUSY_COPILOT_LOCK:
        ecw._BUSY_COPILOT.clear()


def _install(tmp_path: Path, count: int = 1) -> tuple[Path, Path]:
    install = tmp_path / "install"
    home = tmp_path / "home"
    install.mkdir(parents=True)
    home.mkdir(parents=True)
    bc.store_copilot_count(install, count, home=home)
    (home / "copilot-allowance.json").write_text(
        json.dumps({"remaining": 10, "state": "ok", "unlimited": False}) + "\n",
        encoding="utf-8",
    )
    return install, home


def test_build_dispatch_body_carries_model_and_mcp(tmp_path: Path):
    install, home = _install(tmp_path)
    import ear_cloud_workers as ecw_cloud

    parsed = ecw_cloud.parse_assign(ASSIGN, NICK)
    assert parsed is not None
    body = ecs.build_dispatch_body(
        parsed,
        nick=NICK,
        model=MODEL,
        url=f"https://github.com/{REPO}/issues/11370",
        title="FR-E",
        home=home,
    )
    assert body["model"] == MODEL
    prompt = body["prompt"]
    assert ecw.COPILOT_SEAT_SKILL_MCP_URL in prompt
    assert "list_catalog" in prompt
    assert f"IRC seat nick={NICK}" in prompt
    assert "virtual seat nick=copilot" not in prompt


def test_one_job_dispatched_on_copilot1_after_seat_up(tmp_path: Path):
    install, home = _install(tmp_path)
    posts: list[tuple[str, dict]] = []
    lines: list[str] = []

    def fake_post(path: str, body: dict) -> dict:
        posts.append((path, body))
        query = str((body or {}).get("query") or "")
        if path == "graphql" and "mutation" in query:
            return {"data": {"markPullRequestReadyForReview": {"pullRequest": {"isDraft": False}}}}
        if path == "graphql":
            return {"data": {"repository": {"pullRequest": {"id": "PR_11499", "isDraft": True}}}}
        return {"id": "task-11370", "html_url": "https://github.com/tasks/11370", "status": 201}

    def fake_get(path: str) -> dict:
        return {
            "state": "completed",
            "pull_request": {"html_url": "https://github.com/SimonBarnett/bobiverse/pull/11499"},
        }

    def _models_ok() -> tuple[str, str]:
        return (MODEL, "")

    stop = threading.Event()

    sup = ecw.CopilotSupervisor(
        machine=MACHINE,
        install_root=install,
        home=home,
        sleep=lambda _s: None,
        models_fetcher=_models_ok,
        log=lines.append,
        launch_seat=lambda **kw: _test_launch(kw, fake_post, fake_get, stop, ASSIGN),
    )
    started = sup.tick()
    assert started == [NICK]
    assert posts[0][0] == cd.tasks_api_path(REPO)
    assert any(
        p == "graphql" and "markPullRequestReadyForReview" in str(b.get("query") or "")
        for p, b in posts
    )
    path, body = posts[0]
    assert path == cd.tasks_api_path(REPO)
    assert body.get("model") == MODEL
    assert ecw.COPILOT_SEAT_SKILL_MCP_URL in body.get("prompt", "")
    outbox = ecs.seat_outbox_path(install, NICK)
    text = outbox.read_text(encoding="utf-8")
    assert f"ACK FR {REPO}#11370" in text
    assert "DONE FR" in text
    assert ecw.is_copilot_busy(NICK) is False
    assert any("dispatch" in ln for ln in lines)


def _test_launch(
    kw: dict,
    post,
    get,
    stop: threading.Event,
    assign_line: str,
) -> threading.Thread:
    nick = str(kw.get("nick") or "")
    model = str(kw.get("model") or "")
    install_root = kw.get("install_root")
    home = kw.get("home")
    log = kw.get("log") or (lambda _l: None)

    def _run() -> None:
        ecw.note_copilot_connected(nick, True)
        parsed = __import__("ear_cloud_workers").parse_assign(assign_line, nick)
        assert parsed is not None
        ecs.dispatch_copilot_job(
            parsed,
            nick=nick,
            model=model,
            shop=f"#{MACHINE}",
            install_root=install_root,
            home=home,
            assign_tail=assign_line,
            post=post,
            get=get,
            sleep=lambda _s: None,
            stop=stop,
            log=log,
        )
        ecw.note_copilot_connected(nick, False)

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    th.join(timeout=5)
    return th


def test_completed_without_pull_giveup_not_done(tmp_path: Path):
    install, home = _install(tmp_path)
    import ear_cloud_workers as ecw_cloud

    parsed = ecw_cloud.parse_assign(ASSIGN, NICK)
    assert parsed is not None

    def ok_post(_path, _body):
        return {"id": "task-11370", "status": 201}

    def no_pull(_path):
        return {"state": "completed"}

    out = ecs.dispatch_copilot_job(
        parsed,
        nick=NICK,
        model=MODEL,
        shop=f"#{MACHINE}",
        install_root=install,
        home=home,
        post=ok_post,
        get=no_pull,
        sleep=lambda _s: None,
        log=lambda _l: None,
    )
    text = ecs.seat_outbox_path(install, NICK).read_text(encoding="utf-8")
    assert out["status"] == "giveup"
    assert out["reason"] == "no-pull-url"
    assert "DONE FR" not in text
    assert f"GIVEUP FR {REPO}#11370" in text
    assert "reason=no-pull-url" in text


def test_dispatch_failure_no_false_done(tmp_path: Path):
    install, home = _install(tmp_path)
    import ear_cloud_workers as ecw_cloud

    parsed = ecw_cloud.parse_assign(ASSIGN, NICK)

    def bad_post(_path, _body):
        return {"status": 500, "message": "boom"}

    sent: list[str] = []
    out = ecs.dispatch_copilot_job(
        parsed,
        nick=NICK,
        model=MODEL,
        shop=f"#{MACHINE}",
        install_root=install,
        home=home,
        post=bad_post,
        get=lambda _p: {},
        sleep=lambda _s: None,
        send=sent.append,
        log=lambda _l: None,
    )
    assert out["status"] == "error"
    blob = ecs.seat_outbox_path(install, NICK).read_text(encoding="utf-8")
    assert "DONE FR" not in blob
    nacks = [line for line in sent if line.startswith("NACK ")]
    assert len(nacks) == 1
    assert "reason=boom" in nacks[0]
    assert "\n" not in nacks[0]


def test_rejected_model_retries_without_model_and_acks_on_the_wire(tmp_path: Path):
    install, home = _install(tmp_path)
    import ear_cloud_workers as ecw_cloud

    parsed = ecw_cloud.parse_assign(ASSIGN, NICK)
    calls: list[dict] = []
    sent: list[str] = []

    def fake_post(_path: str, body: dict) -> dict:
        calls.append(dict(body))
        if body.get("model"):
            return {
                "status": 400,
                "message": 'model not found or not enabled for user: "claude-sonnet-4.6"',
            }
        return {"id": "task-auto", "status": 201}

    out = ecs.dispatch_copilot_job(
        parsed,
        nick=NICK,
        model=MODEL,
        shop=f"#{MACHINE}",
        install_root=install,
        home=home,
        post=fake_post,
        get=lambda _p: {"state": "completed"},
        sleep=lambda _s: None,
        send=sent.append,
        log=lambda _l: None,
    )
    assert out["status"] == "giveup"
    assert out["reason"] == "no-pull-url"
    assert calls[0].get("model") == MODEL
    assert "model" not in calls[1]
    assert any(line.startswith(f"ACK FR {REPO}#11370") for line in sent)
    assert any("reason=no-pull-url" in line for line in sent)
    assert not any(line.startswith("DONE FR") for line in sent)
    assert not any(line.startswith("NACK ") for line in sent)