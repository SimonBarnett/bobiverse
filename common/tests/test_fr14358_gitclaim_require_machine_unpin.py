"""FR #14358: offer-gap receipt stays unpinned in gitclaim (common service pin)."""
from __future__ import annotations

import gitclaim

_ISSUE_14358_BODY = (
    "what: Jeeves assigned FR SimonBarnett/bobiverse#14131 "
    "(require_machine: marchhare, jeeves install_provenance_lag on marchhare) "
    "to redqueen-cursor2 cloud seat. where: prompt assign line. "
    "evidence: issue body require_machine: marchhare; seat is redqueen not marchhare. "
    "fix: offer only to marchhare shop or walrus ops hand-off per FR #6229."
)


def test_fr14358_in_require_machine_issue_unpins():
    assert ("simonbarnett/bobiverse", "#14358") in gitclaim._REQUIRE_MACHINE_ISSUE_UNPINS


def test_fr14358_infer_require_machine_unpinned_despite_needs_marchhare_label():
    assert (
        gitclaim.infer_require_machine(
            title="offer gap FR #14131 offered to redqueen marchhare-pinned install",
            body=_ISSUE_14358_BODY,
            labels=("via-intake", "needs-marchhare"),
            repo="SimonBarnett/bobiverse",
            ident="#14358",
        )
        == ""
    )


def test_fr14358_row_require_machine_unpinned_after_operator_stamp():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#14358",
        "task": "FR",
        "title": "offer gap FR #14131 offered to redqueen marchhare-pinned install",
        "body": _ISSUE_14358_BODY,
        "labels": ["via-intake", "needs-marchhare"],
        "require_machine": "marchhare",
        "require_machine_operator": "1",
    }
    gitclaim._stamp_require_machine(row)
    assert str(row.get("require_machine") or "").strip().lower() in {"any", "none", "*", "-", ""}
    assert gitclaim.row_require_machine(row) == ""