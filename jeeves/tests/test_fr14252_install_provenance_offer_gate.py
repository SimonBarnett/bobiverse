"""FR #14252: install_provenance_lag marchhare FRs must not offer to other shops."""
from __future__ import annotations

import sys

from repo_layout import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402

_ISSUE_14131_BODY = (
    "require_machine: marchhare\n\n"
    "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
    "## What\n"
    "install_provenance_lag EXIT 1. jeeves on marchhare is behind origin/main.\n\n"
    "## Where\n"
    "Check install_provenance_lag (FR #10551). Machine marchhare. Product jeeves.\n\n"
    "## Evidence\n"
    "fingerprint install_sha_behind_tip:marchhare:51. behind_n=51 threshold=50 "
    "driver=jeeves:monitor_behind.\n\n"
    "## Fix\n"
    "Fleet install/update of jeeves on marchhare to tip once the install gate allows. "
    "Do not install from a non-target cloud seat.\n"
)


def test_fr14252_hard_pin_14131():
    assert (
        gitclaim.infer_require_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body="",
            labels=(),
            repo="SimonBarnett/bobiverse",
            ident="14131",
        )
        == "marchhare"
    )


def test_fr14252_resync_stamp_maybe_pins_row():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": "",
        "labels": ["feature-request", "via-intake"],
        "require_machine": "",
    }
    claim = gitclaim.GitClaim(
        repo="SimonBarnett/bobiverse",
        task="FR",
        id="#14131",
        event="issues",
        action="opened",
        line="",
        title=row["title"],
        body=_ISSUE_14131_BODY,
        labels=row["labels"],
        state="open",
    )
    gitclaim._stamp_require_machine(row, claim)
    assert row.get("require_machine") == "marchhare"
    assert gitclaim.row_require_machine(row) == "marchhare"
    assert any(
        str(x).lower() == "needs-marchhare"
        for x in (row.get("labels") or [])
    )


def test_fr14252_truncated_queue_body_keeps_provenance_pins():
    truncated = gitclaim._body_for_queue(_ISSUE_14131_BODY, limit=480)
    assert "bob_fr14056_install_provenance_lag_chair" in truncated
    assert "install_sha_behind_tip:marchhare" in truncated
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body=truncated,
        )
        == "marchhare"
    )


def test_fr14252_redqueen_seat_blocked():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14131",
        "task": "FR",
        "title": "jeeves install on marchhare is 51 commits behind tip",
        "body": gitclaim._body_for_queue(_ISSUE_14131_BODY),
        "labels": ["feature-request", "via-intake"],
    }
    gitclaim._maybe_pin_install_provenance_lag_row(row)
    gitclaim._stamp_require_machine(row)
    assert gitclaim.row_blocked_for_machine(row, "redqueen-cursor2") is True
    assert gitclaim.row_blocked_for_machine(row, "marchhare-cloud1") is False