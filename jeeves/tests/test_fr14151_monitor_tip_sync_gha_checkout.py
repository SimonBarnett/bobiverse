# -*- coding: utf-8 -*-
"""FR #14151: monitor tip blobs resolve when CI checkout has no origin/main ref."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import monitor_tip_sync as mts  # noqa: E402

_GIT = pytest.mark.skipif(not shutil.which("git"), reason="needs git")


@_GIT
def test_fr14151_tip_blob_falls_back_to_head_without_origin_main(tmp_path: Path):
    """actions/checkout ref=sha + depth=1 leaves no origin/main; HEAD still has tree."""
    sha = subprocess.check_output(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True
    ).strip()
    dest = tmp_path / "repo"
    subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            str(REPO),
            str(dest),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(dest), "fetch", "--depth", "1", "origin", sha],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(dest), "checkout", "FETCH_HEAD"],
        check=True,
        capture_output=True,
    )
    probe = subprocess.run(
        ["git", "-C", str(dest), "rev-parse", "origin/main:jeeves/tools/monitor/idle_seats.py"],
        capture_output=True,
        text=True,
    )
    assert probe.returncode != 0
    install = tmp_path / "flat"
    for name in mts.MONITOR_PROBE_FILES:
        target = install / "tools" / "monitor" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dest / "jeeves" / "tools" / "monitor" / name, target)
    mm, reason = mts.monitor_probe_mismatches(install, dest, fetch=False)
    assert reason is None, f"expected HEAD fallback, got {reason!r}"
    assert mm == []