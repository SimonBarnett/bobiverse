"""FR #14006: cloud-seat agent-error intake one keeper per machine+fingerprint."""
from __future__ import annotations

import json
from pathlib import Path

import cloud_seat_receipt as csr
import ear_cloud_workers as ecw
import gitclaim
import intake
import intake_receipt_roll


REPO = "SimonBarnett/bobiverse"
BODY = (
    "what: cloud seat agent error\n"
    "where: marchhare-cloud1 job SimonBarnett/bobiverse#14006\n"
    "evidence: GIVEUP reason=agent_stall\n"
    "agent log: home/cloud-seats/marchhare-cloud1/agent.log\n"
)


def test_fr14006_fingerprint_class_per_machine_and_why():
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat marchhare-cloud1 agent_stall")
        == "cloud_seat_agent:marchhare:agent_stall"
    )
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat marchhare-cloud2 agent_stall")
        == "cloud_seat_agent:marchhare:agent_stall"
    )
    assert (
        intake_receipt_roll.receipt_class_for_title("cloud seat redqueen-cloud1 ModuleNotFoundError")
        == "cloud_seat_agent:redqueen:ModuleNotFoundError"
    )


def test_fr14006_report_agent_error_dedupe_key_is_machine_fingerprint(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ecw, "flush_queued_intake", lambda *_a, **_k: 0)
    sent: dict[str, str] = {}

    class _Resp:
        status = 202

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def _open(request, timeout=0):
        sent["body"] = request.data.decode()
        return _Resp()

    ecw.report_agent_error(
        nick="marchhare-cloud1",
        job="FR SimonBarnett/bobiverse#14006",
        reason="GIVEUP",
        detail="GIVEUP FR SimonBarnett/bobiverse#14006 reason=agent_stall",
        install_root=tmp_path,
        log=lambda _line: None,
        opener=_open,
    )
    doc = json.loads(sent["body"])
    assert doc["dedupe_key"] == "cloud-agent:marchhare:agent_stall"
    assert doc["idempotency_key"].startswith("cloud-agent:marchhare-cloud1:")


def test_fr14006_skip_fr_cloud_seat_agent_receipt():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="cloud seat marchhare-cloud1 no_tokens_remaining",
            labels=("via-intake",),
            body=BODY,
        )
        == "cloud_seat_agent_receipt"
    )


def test_fr14006_intake_rolls_second_post_to_keeper(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    keeper_title = "cloud seat marchhare-cloud1 agent_stall"
    filer.issues.append(
        {
            "repo": REPO,
            "number": 14006,
            "title": keeper_title,
            "body": "keeper\n",
            "labels": ["via-intake"],
            "state": "open",
            "url": f"https://github.com/{REPO}/issues/14006",
        }
    )

    def search_oldest_open_receipt_keeper(repo: str, class_id: str):
        return intake_receipt_roll.find_oldest_open_keeper(
            [{**filer.issues[0], "repo": repo}], repo, class_id
        )

    filer.search_oldest_open_receipt_keeper = search_oldest_open_receipt_keeper  # type: ignore[method-assign]

    r = intake.process_intake(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": keeper_title,
            "body": BODY.replace("#14006", "#14007"),
            "dedupe_key": "cloud-agent:marchhare:agent_stall",
            "idempotency_key": "fr14006-roll",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    assert r.body.get("action") == "duplicate_closed"
    assert r.body.get("keeper") == 14006


def test_fr14006_gh_filer_search_query_uses_machine_and_why(monkeypatch):
    """Hostile: live gh search must target machine+why, not only cloud1 vs cloud2 nick."""
    from types import SimpleNamespace

    import gh_filer

    queries: list[str] = []

    def _fake_run(*args, **_kwargs):
        idx = args.index("--search")
        queries.append(str(args[idx + 1]))
        return SimpleNamespace(returncode=0, stdout="[]", stderr="")

    monkeypatch.setattr(gh_filer, "ensure_gh_token_env", lambda: "env:GH_TOKEN")
    monkeypatch.setattr("shutil.which", lambda _bin: "gh")
    filer = gh_filer.GhCliFiler(gh_bin="gh")
    monkeypatch.setattr(filer, "_run_issue", _fake_run)
    filer.search_oldest_open_receipt_keeper(
        REPO,
        "cloud_seat_agent:marchhare:agent_stall",
    )
    assert queries == ["cloud seat marchhare agent_stall in:title"]


def test_fr14006_reconcile_closes_duplicates_then_keepers():
    closed: list[tuple[str, int, str]] = []
    issues = [
        {
            "number": 100,
            "title": "cloud seat marchhare-cloud1 ConnectionError",
            "state": "open",
            "labels": ["via-intake"],
            "body": BODY,
        },
        {
            "number": 200,
            "title": "cloud seat marchhare-cloud2 ConnectionError",
            "state": "open",
            "labels": ["via-intake"],
            "body": BODY,
        },
        {
            "number": 99,
            "title": "FR: real work",
            "state": "open",
            "body": "",
        },
    ]

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    out = csr.reconcile_cloud_seat_agent_receipts(
        list_open=lambda _repo: issues,
        close_issue=close_issue,
    )
    closed_nums = {n for _r, n, _c in closed}
    assert 200 in closed_nums
    assert 100 in closed_nums
    assert 99 not in closed_nums
    assert any(r.get("action") == "closed_duplicate" for r in out)
    assert any(r.get("action") == "closed" for r in out)


def test_fr14006_product_intake_title_not_receipt():
    """Hostile: prose titles must not roll or auto-close as agent receipts (MRB #14013)."""
    title = "cloud seat launch fails on Windows"
    assert intake_receipt_roll.cloud_seat_agent_fingerprint(title) is None
    assert intake_receipt_roll.receipt_class_for_title(title) is None
    issue = {
        "title": title,
        "state": "open",
        "labels": ["via-intake"],
        "body": "feature-request body",
    }
    assert csr.is_cloud_seat_agent_receipt(issue) is False


def test_fr14006_hyphenated_cursor_machines_distinct_fingerprints():
    assert (
        intake_receipt_roll.cloud_seat_agent_fingerprint(
            "cloud seat win-alpha-cursor1 agent_stall"
        )
        == "win-alpha:agent_stall"
    )
    assert (
        intake_receipt_roll.cloud_seat_agent_fingerprint(
            "cloud seat win-beta-cursor1 agent_stall"
        )
        == "win-beta:agent_stall"
    )