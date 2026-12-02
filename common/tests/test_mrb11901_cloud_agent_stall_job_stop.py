"""MRB #11901 hostile pin: stall path must stop the reader before exit (FR #11899)."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_mrb11901_stall_block_sets_job_stop_before_terminate():
    text = inspect.getsource(ecw.run_one_seat)
    assert "stall_reported = False" in text
    idx = text.index("finish = agent_stall_giveup_line(")
    nxt = text.find("\n                        if code is None and not finished:", idx)
    window = text[idx : nxt if nxt > idx else idx + 1200]
    assert "job_stop.set()" in window
    assert "finished = True" in window
    assert "proc.terminate()" in window
    assert window.index("job_stop.set()") < window.index("proc.terminate()")