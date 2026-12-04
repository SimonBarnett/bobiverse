"""Open chair issues whose contract is a function, not a fleet incident."""
from __future__ import annotations

import socket
from types import SimpleNamespace

import chair_oper
import fr_digest_gate
import gitclaim


def test_fr13116_conftest_does_not_autouse_live_report_fixture():
    from repo_layout import REPO

    text = (REPO / "jeeves" / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "JEEVES_MONITOR_LIVE_REPORT_FIXTURE" not in text


def test_fr13117_intake_digest_parent_has_no_digest_label():
    labels = fr_digest_gate.ensure_digest_hold_labels(
        ["via-intake", "feature-request"],
        title="Digest: Jeeves offer webhooks",
        body="Kind: fr-digest\n",
    )
    assert "fr-digest" in labels
    assert "hold" in labels
    assert "digest" not in labels


def test_fr13113_closed_issue_and_giveup_receipt_are_not_offered():
    assert gitclaim.issue_skip_fr_reason(title="FR: real work", state="closed") == "closed"
    assert gitclaim.issue_skip_fr_reason(title="seat GIVEUP marchhare-cloud1 MRB #13125") == (
        "seat_wire_intake_receipt"
    )
    assert gitclaim.issue_skip_fr_reason(title="FR #12423 GIVEUP duplicate") == "giveup_receipt"


def test_fr13145_mode_echo_in_trailing_counts_as_op():
    got = chair_oper.mode_changes_for(["MODE", "#redqueen", "+o"], "Jeeves", "Jeeves")
    assert ("#redqueen", "o", True) in got


def test_fr13146_cleared_socket_is_timeout_not_assert():
    from irc_agent import Client

    client = Client.__new__(Client)
    client.sock = None
    client.stop = SimpleNamespace(is_set=lambda: False)
    client.dead = SimpleNamespace(is_set=lambda: False)
    try:
        Client._ssl_recv(client, 16)
    except socket.timeout as exc:
        assert "cleared" in str(exc)
    else:
        raise AssertionError("expected socket.timeout")
