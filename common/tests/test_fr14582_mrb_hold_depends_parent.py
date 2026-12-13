"""FR #14582: linked-FR hold gate includes Depends-on parent hold labels."""
from __future__ import annotations

import mrb_merge_gate as gate


def test_resolve_linked_fr_hold_blocks_when_depends_parent_held():
    """Class of MRB #14407: child Closes without hold; digest parent is held."""
    body = "Closes SimonBarnett/bobiverse#14404"
    repo = "SimonBarnett/bobiverse"

    bodies = {
        14404: "Depends-on: #14403\n\nChild FR under held digest.\n",
        14403: "Kind: fr-digest\nDigest batch.\n",
    }

    def fetch_body(r, n, token=None):
        return bodies.get(int(n), "")

    def held(r, n, token=None):
        return [{"name": "hold"}, {"name": "fr-digest"}] if int(n) == 14403 else []

    def open_only(r, n, token=None):
        return "open"

    checked, reason = gate.resolve_linked_fr_hold(
        repo,
        body,
        None,
        fetch_labels=held,
        fetch_state=open_only,
        fetch_body=fetch_body,
    )
    assert checked is True
    assert reason and "14403" in reason and "hold" in reason


def test_resolve_linked_fr_hold_passes_when_depends_parent_unheld():
    body = "Closes SimonBarnett/bobiverse#14404"
    repo = "SimonBarnett/bobiverse"

    def fetch_body(r, n, token=None):
        if int(n) == 14404:
            return "Depends-on: #14403\n"
        return ""

    def clear(_r, _n, token=None):
        return [{"name": "feature-request"}]

    def open_only(_r, _n, token=None):
        return "open"

    checked, reason = gate.resolve_linked_fr_hold(
        repo,
        body,
        None,
        fetch_labels=clear,
        fetch_state=open_only,
        fetch_body=fetch_body,
    )
    assert checked is True
    assert reason is None


def test_resolve_linked_fr_hold_ignores_stale_hold_on_closed_depends_parent():
    body = "Closes SimonBarnett/bobiverse#14404"
    repo = "SimonBarnett/bobiverse"

    def fetch_body(r, n, token=None):
        if int(n) == 14404:
            return "Depends-on: #14403\n"
        return ""

    def held(_r, n, token=None):
        return [{"name": "hold"}] if int(n) == 14403 else []

    def state(_r, n, token=None):
        return "closed" if int(n) == 14403 else "open"

    checked, reason = gate.resolve_linked_fr_hold(
        repo,
        body,
        None,
        fetch_labels=held,
        fetch_state=state,
        fetch_body=fetch_body,
    )
    assert checked is True
    assert reason is None