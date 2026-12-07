"""FR #13841: MRB pull-head fetch rebounds off fleet install on FETCH_HEAD contention."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import opencode_seat_contract as c


def test_fetch_pr_head_rebinds_clone_on_fetch_head_permission(tmp_path: Path):
    install = tmp_path / "bob"
    (install / ".git").mkdir(parents=True)
    bare = tmp_path / "bare" / "bobiverse.git"
    bare.mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    want = "a" * 40
    calls: list[list[str]] = []

    def fake_git_run(run, args, *, timeout=120.0):
        calls.append(list(args))
        rc = 1 if len(calls) == 1 else 0
        stderr = (
            "error: cannot open .git/FETCH_HEAD: Permission denied"
            if len(calls) == 1
            else ""
        )
        return type("P", (), {"returncode": rc, "stderr": stderr, "stdout": ""})()

    def fake_rebind(repo, env, install_root, current, stderr, *, run=None, provision=True):
        assert "fetch_head" in stderr.lower()
        return str(bare), True

    def fake_rev(run, clone, ref):
        if ref == f"origin/pr-head":
            return ""
        if ref == "FETCH_HEAD" and len(calls) >= 2:
            return want
        return ""

    with patch.object(c, "_git_run", side_effect=fake_git_run):
        with patch.object(c, "_rev_parse_oid", side_effect=fake_rev):
            with patch(
                "repo_clone_store.rebind_clone_after_install_fetch_failure",
                side_effect=fake_rebind,
            ):
                oid, err, eff = c._fetch_pr_head_oid(
                    None,
                    str(install),
                    branch="pr-head",
                    number="99",
                    want_oid=want,
                    cross=False,
                    fatal_fetch=True,
                    install_root=str(install),
                    repo="SimonBarnett/bobiverse",
                )
    assert Path(eff) == bare
    assert oid == want
    assert not err
    assert str(bare) in calls[-1][2]