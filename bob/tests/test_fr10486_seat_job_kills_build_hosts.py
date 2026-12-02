"""FR #10486: seat kill-on-close job covers build hosts (git/python/dotnet grandchildren)."""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from repo_layout import ROOT

BOB_WORKER = ROOT / "bob" / "scripts" / "bob_worker.py"
DOCS = ROOT / "bob" / "docs" / "fr-10486-seat-job-build-hosts-evidence.md"
SCRIPTS = str(ROOT / "bob" / "scripts")
WIN = pytest.mark.skipif(os.name != "nt", reason="needs Windows job objects")


def _worker_src() -> str:
    return BOB_WORKER.read_text(encoding="utf-8")


def test_fr10486_source_pins_seat_root_job_and_spawn_hook():
    src = _worker_src()
    assert "FR #10486" in src
    assert "def ensure_seat_kill_job" in src
    assert "def assign_current_process" in src
    assert "ensure_seat_kill_job()" in src
    spawn = src[src.index("def default_spawn") : src.index("def kill_tree")]
    assert "ensure_seat_kill_job()" in spawn
    assert "seat kill-job root assigned (FR #10486)" in src
    owned = src[src.index("class OwnedJob") : src.index("_JOB:")]
    assert "0x2000" in owned  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    assert "BREAKAWAY" not in owned
    assert DOCS.is_file()


@WIN
def test_fr10486_kill_parent_job_reaps_nested_python_children(tmp_path: Path):
    """Probe: closing the seat job handle ends a sleeping grandchild python."""
    gc_stamp = tmp_path / "grandchild.pid"
    stamp_s = gc_stamp.as_posix()
    helper = textwrap.dedent(
        f"""
        import os, subprocess, sys, time
        sys.path.insert(0, {SCRIPTS!r})
        import bob_worker as bw

        bw.ensure_seat_kill_job()
        mid = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import subprocess,sys,time;"
                "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(300)']);"
                "open({stamp_s!r},'w',encoding='utf-8').write(str(p.pid));"
                "time.sleep(300)",
            ],
            close_fds=True,
        )
        bw.owned_job().assign(mid)
        time.sleep(0.8)
        os._exit(0)
        """
    )
    proc = subprocess.Popen([sys.executable, "-c", helper])
    assert proc.wait(timeout=15) == 0
    assert gc_stamp.is_file(), "grandchild pid stamp missing"
    text = gc_stamp.read_text(encoding="utf-8").strip()
    gc_pid = int(text)
    for _ in range(40):
        try:
            out = subprocess.check_output(
                ["tasklist", "/FI", f"PID eq {gc_pid}", "/NH"],
                timeout=8,
                stderr=subprocess.DEVNULL,
                text=True,
            )
        except subprocess.CalledProcessError:
            return
        if str(gc_pid) not in out:
            return
        time.sleep(0.25)
    pytest.fail(f"grandchild pid {gc_pid} still alive after seat job closed")