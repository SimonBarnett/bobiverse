"""FR #13719: cloud prepare_seat_workspace fetch uses seat git + bridge rebound."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import ear_cloud_workers as ecw


def test_fr13719_cloud_fetch_main_rebinds_on_fetch_head_permission(tmp_path: Path):
    install = tmp_path / "bob"
    (install / ".git").mkdir(parents=True)
    bare = tmp_path / "bridge" / "repos" / "bobiverse.git"
    bare.mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()

    calls: list[list[str]] = []

    def fake_run_seat_git(args, **_kw):
        calls.append(list(args))
        stderr = ""
        rc = 0
        if len(calls) == 1:
            rc = 1
            stderr = "error: cannot open .git/FETCH_HEAD: Permission denied"
        return type(
            "P",
            (),
            {"returncode": rc, "stderr": stderr, "stdout": ""},
        )()

    def fake_rebind(repo, env, install_root, current, stderr, *, run=None, provision=True):
        assert "fetch_head" in stderr.lower()
        return str(bare), True

    with patch("seat_git.run_seat_git", side_effect=fake_run_seat_git):
        with patch(
            "repo_clone_store.rebind_clone_after_install_fetch_failure",
            side_effect=fake_rebind,
        ):
            out = ecw._cloud_fetch_main(
                install, "SimonBarnett/bobiverse", install, env={}
            )
    assert Path(out) == bare
    assert len(calls) == 2
    assert str(bare) in calls[1][2]


def test_fr13719_ear_cloud_workers_documents_cloud_fetch_helpers():
    text = Path(ecw.__file__).read_text(encoding="utf-8")
    assert "FR #13719" in text
    assert "_cloud_fetch_main" in text
    assert "rebind_clone_after_install_fetch_failure" in text