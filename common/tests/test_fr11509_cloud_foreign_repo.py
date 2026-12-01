"""FR #11509: cloud seats must not use bob install for missing product repos."""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import ear_cloud_workers as ecw
import pytest
import urllib.error


def test_workspace_for_repo_does_not_use_bob_install_for_foreign_repo(tmp_path: Path):
    bob = tmp_path / "bob"
    (bob / ".git").mkdir(parents=True)
    assert (
        ecw.workspace_for_repo("SimonBarnett/zz-wh-probe", install_root=bob) == ""
    )


def test_workspace_for_repo_still_uses_install_root_for_bobiverse(tmp_path: Path):
    bob = tmp_path / "bob"
    (bob / ".git").mkdir(parents=True)
    assert ecw.workspace_for_repo("SimonBarnett/bobiverse", install_root=bob) == str(bob)


def test_fr_assign_github_missing_true_on_404():
    err = urllib.error.HTTPError(
        "https://api.github.com/x", 404, "not found", {}, None
    )

    def _open(_req, timeout=0):
        raise err

    with mock.patch("urllib.request.urlopen", _open):
        assert ecw.fr_assign_github_missing(
            "SimonBarnett/zz-wh-probe", "99999901", token="t"
        )


def test_fr_assign_github_missing_false_on_200():
    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with mock.patch("urllib.request.urlopen", lambda *_a, **_k: _Resp()):
        assert not ecw.fr_assign_github_missing(
            "SimonBarnett/bobiverse", "11509", token="t"
        )


def test_fr_assign_github_missing_skips_without_token():
    assert not ecw.fr_assign_github_missing("o/r", "1", token="")