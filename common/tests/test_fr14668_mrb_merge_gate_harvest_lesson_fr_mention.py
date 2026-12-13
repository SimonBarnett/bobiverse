"""FR #14668: harvest-lesson FR# prose must not Depends-on-walk to held digests."""
from __future__ import annotations

import mrb_merge_gate as gate


def test_linked_fr_hold_refs_ignore_body_fr_mention_depends_walk():
    """Class of MRB #14623: lesson cites FR #14404; only Closes #14623 on the PR."""
    repo = "SimonBarnett/bobiverse"
    body = (
        "Closes SimonBarnett/bobiverse#14623\n\n"
        "harvest lesson: FR #14404 pins held digest parent via mrb_merge_gate.\n"
    )

    bodies = {
        14404: "Depends-on: #14403\nChild under digest.\n",
        14403: "Kind: fr-digest\n",
    }

    def fetch_body(r, n, token=None):
        return bodies.get(int(n), "")

    refs = gate.linked_fr_hold_check_refs(repo, body, None, fetch_body=fetch_body)
    nums = {n for _r, n in refs}
    assert 14623 in nums
    assert 14404 not in nums
    assert 14403 not in nums


def test_resolve_linked_fr_hold_passes_harvest_lesson_citing_held_chain():
    repo = "SimonBarnett/bobiverse"
    body = "Closes SimonBarnett/bobiverse#14623\n\nLesson: see FR #14404 for prior gate.\n"

    bodies = {
        14404: "Depends-on: #14403\n",
    }

    def fetch_body(r, n, token=None):
        return bodies.get(int(n), "")

    def held(_r, n, token=None):
        return [{"name": "hold"}] if int(n) == 14403 else []

    def open_only(_r, _n, token=None):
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
    assert reason is None


def test_comment_fr_mention_still_scanned_without_depends_walk():
    """FR #9114 / #11510: seat comment FR cite still links for hold-label scan."""
    repo = "SimonBarnett/bobiverse"
    body = "Closes SimonBarnett/bobiverse#8677\n"
    comments = [
        {
            "body": "HOLD until FR #9000 clears.",
            "author_association": "OWNER",
        }
    ]
    refs = gate.linked_fr_hold_check_refs(repo, body, comments)
    nums = {n for _r, n in refs}
    assert 8677 in nums
    assert 9000 in nums