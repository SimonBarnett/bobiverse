"""FR SimonBarnett/priority-mcp#1229: open hours row accepts project/description on same-key replay."""
from __future__ import annotations

from pathlib import Path

import bobhours


def _create_body(**kwargs):
    base = {
        "idempotency_key": "k1",
        "agent": "Haitch",
        "username": "SimonB",
        "on_behalf_of": "SimonB",
        "start": "2026-10-08T09:00:00+01:00",
        "customer": "example-customer",
        "project": "SC100001",
        "repo_url": "https://github.com/SimonBarnett/example-customer",
        "description": "First description",
        "source": "marchhare",
    }
    base.update(kwargs)
    return base


def test_replay_updates_open_project_and_description(tmp_path: Path):
    code1, e1 = bobhours.create_entry(
        tmp_path,
        _create_body(idempotency_key="fr1229-open", project="SC100001", description="First"),
    )
    code2, e2 = bobhours.create_entry(
        tmp_path,
        _create_body(
            idempotency_key="fr1229-open",
            project="SC100002",
            description="Consultant-equivalent effort: 2 hours. Revised folder.",
        ),
    )
    assert code1 == 201
    assert code2 == 200
    assert e1["id"] == e2["id"]
    assert e2["status"] == "open"
    assert e2["project"] == "SC100002"
    assert e2["description"] == "Consultant-equivalent effort: 2 hours. Revised folder."
    assert len(list((tmp_path / "hours" / "entries").glob("*.json"))) == 1


def test_replay_does_not_change_closed_project(tmp_path: Path):
    bobhours.create_entry(
        tmp_path,
        _create_body(
            idempotency_key="fr1229-closed",
            project="SC100001",
            end="2026-10-08T10:00:00+01:00",
        ),
    )
    _, e2 = bobhours.create_entry(
        tmp_path,
        _create_body(
            idempotency_key="fr1229-closed",
            project="SC100002",
            description="should not apply",
        ),
    )
    assert e2["status"] == "closed"
    assert e2["project"] == "SC100001"
    assert e2["description"] == "First description"