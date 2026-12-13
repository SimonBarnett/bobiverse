"""FR #14570: mrb_twin_unaccepted_closes monitor + list/heal helpers."""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(REPO / "common" / "scripts"))

gitclaim = importlib.import_module("gitclaim")
import mrb_twin_unaccepted_closes as mtuc  # noqa: E402

REPO_NAME = "SimonBarnett/hours-mcp"


def _queue(*rows):
    return {"v": 1, "unaccepted": list(rows), "accepted": [], "done": []}


def _mrb_row(pr_id: str, ref: str, *, lesson: bool = False) -> dict:
    labels = ["harvest-lesson"] if lesson else []
    bare = pr_id.lstrip("#")
    return {
        "repo": REPO_NAME,
        "task": "MRB",
        "id": f"#{bare}",
        "refs": [ref],
        "labels": labels,
        "seq": int(bare) if bare.isdigit() else 0,
    }


def test_module_and_wrapper_exist():
    root = REPO / "jeeves"
    assert (root / "tools" / "monitor" / "mrb_twin_unaccepted_closes.py").is_file()
    assert (root / "scripts" / "Test-JeevesMonitorMrbTwinUnacceptedCloses.ps1").is_file()
    text = (root / "scripts" / "Invoke-JeevesMonitorCheck.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "mrb_twin_unaccepted_closes" in text


def test_list_twin_groups_duplicate_closes():
    doc = _queue(_mrb_row("71", "#1"), _mrb_row("72", "#1"), _mrb_row("80", "#2"))
    twins = gitclaim.list_twin_unaccepted_mrb_same_ref(doc)
    assert len(twins) == 1
    assert twins[0]["ref"] == "#1"
    assert twins[0]["ids"] == ["71", "72"]


def test_list_twin_ignores_harvest_lesson_pair_with_product():
    doc = _queue(_mrb_row("71", "#1"), _mrb_row("200", "#1", lesson=True))
    assert gitclaim.list_twin_unaccepted_mrb_same_ref(doc) == []


def test_monitor_finding_when_twins(tmp_path):
    qpath = tmp_path / "queue.json"
    qpath.write_text(
        json.dumps(_queue(_mrb_row("71", "#1"), _mrb_row("72", "#1"))),
        encoding="utf-8",
    )
    args = SimpleNamespace(
        chair_home=str(tmp_path),
        digest_home="",
        dry_run=False,
        heal=False,
    )
    payload, code = mtuc.check(args)
    assert code == 1
    assert payload["ok"] is False
    assert payload["twin_count"] == 1


def test_monitor_ok_single_row(tmp_path):
    qpath = tmp_path / "queue.json"
    qpath.write_text(json.dumps(_queue(_mrb_row("71", "#1"))), encoding="utf-8")
    args = SimpleNamespace(
        chair_home=str(tmp_path),
        digest_home="",
        dry_run=False,
        heal=False,
    )
    payload, code = mtuc.check(args)
    assert code == 0
    assert payload["ok"] is True
    assert payload["twin_count"] == 0


def test_heal_collapses_twins_on_disk(tmp_path, monkeypatch):
    qpath = tmp_path / "queue.json"
    qpath.write_text(
        json.dumps(_queue(_mrb_row("71", "#1"), _mrb_row("72", "#1"))),
        encoding="utf-8",
    )
    monkeypatch.setattr(gitclaim, "_lock", lambda home: _nullcontext())
    monkeypatch.setattr(gitclaim, "_root", lambda home: tmp_path)
    result = gitclaim.heal_twin_unaccepted_mrb_same_ref(tmp_path)
    assert result["ok"] is True
    assert result["collapsed"] == 1
    assert result["twins_after"] == 0
    doc = json.loads(qpath.read_text(encoding="utf-8"))
    mrb_ids = [
        str(r.get("id"))
        for r in doc["unaccepted"]
        if str(r.get("task")).upper() == "MRB"
    ]
    assert mrb_ids == ["#71"]


class _nullcontext:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False