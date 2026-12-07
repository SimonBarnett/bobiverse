"""FR #14056: install_provenance_lag intake must stamp needs-<machine> + require_machine."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import gitclaim  # noqa: E402
import install_provenance_lag_chair_file as iplc  # noqa: E402


def _row_12193() -> dict:
    return {
        "task": "FR",
        "repo": iplc.REPO,
        "id": "#12193",
        "title": "bob install on marchhare is 148 commits behind tip",
        "body": (
            "## What\ninstall_provenance_lag EXIT 1.\n\n"
            "## Evidence\nfingerprint install_sha_behind_tip:marchhare:148\n"
        ),
        "labels": ["feature-request", "via-intake"],
    }


def test_classifier_and_infer_machine():
    row = _row_12193()
    assert iplc.is_install_provenance_lag_install_fr(
        title=row["title"], body=row["body"], labels=row["labels"]
    )
    assert iplc.infer_machine(title=row["title"], body=row["body"]) == "marchhare"
    assert iplc.needs_machine_label("marchhare") == "needs-marchhare"


def test_ensure_row_pin_stamps_labels_and_require_machine():
    row = _row_12193()
    mid = iplc.ensure_row_pin(row)
    assert mid == "marchhare"
    assert row.get("require_machine") == "marchhare"
    assert "needs-marchhare" in [str(x).lower() for x in (row.get("labels") or [])]
    assert "require_machine: marchhare" in str(row.get("body") or "")


def test_gitclaim_enqueue_duplicates_stamps_pin():
    doc = {"unaccepted": [], "accepted": [], "done": [], "workers": {}}
    claim = gitclaim.GitClaim(
        repo=iplc.REPO,
        task="FR",
        id="#12193",
        event="issues",
        action="reopened",
        line="",
        title=_row_12193()["title"],
        body=_row_12193()["body"],
        labels=["feature-request", "via-intake"],
        state="open",
    )
    out = gitclaim._append_unaccepted(doc, claim)
    assert out == "added"
    row = doc["unaccepted"][0]
    assert row.get("require_machine") == "marchhare"
    assert any(str(x).lower() == "needs-marchhare" for x in (row.get("labels") or []))


def test_prepare_reopened_fr_row_repins_after_clear():
    row = _row_12193()
    row["require_machine"] = "any"
    claim = gitclaim.GitClaim(
        repo=iplc.REPO,
        task="FR",
        id="#12193",
        event="issues",
        action="reopened",
        line="",
        title=row["title"],
        body=row["body"],
        labels=row["labels"],
        state="open",
    )
    gitclaim.prepare_reopened_fr_row(row, claim, via="webhook", actor="Jeeves")
    assert row.get("require_machine") == "marchhare"
    assert "needs-marchhare" in [str(x).lower() for x in (row.get("labels") or [])]


def test_issue_body_includes_marker_and_machine_line():
    body = iplc.issue_body(
        machine="marchhare",
        product="bob",
        behind_n=148,
        threshold=50,
        fingerprint="install_sha_behind_tip:marchhare:148",
        driver="bob:manifest_behind",
        root=r"C:\ai\bob",
    )
    assert body.splitlines()[0] == "require_machine: marchhare"
    assert iplc.MARKER in body
    assert "install_sha_behind_tip:marchhare:148" in body