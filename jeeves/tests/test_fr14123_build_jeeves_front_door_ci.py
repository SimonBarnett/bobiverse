"""FR #14123: build-jeeves front-door pins stay green on shallow CI checkouts."""

from __future__ import annotations

from test_fr_front_door_downloads import _index_html_from_git


def test_fr14123_index_html_git_reader_accepts_head():
    html = _index_html_from_git(("HEAD",))
    assert "margin-top:2rem" in html