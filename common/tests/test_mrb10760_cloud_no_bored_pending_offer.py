"""MRB #10760: cloud seat must not !bored before draining a buffered assign after DONE."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_mrb10760_no_say_bored_immediately_after_job_finishes():
    text = inspect.getsource(ecw.run_one_seat)
    marker = "Do not !bored here"
    assert marker in text
    idx = text.index(marker)
    tail = text[idx - 160 : idx + len(marker)]
    assert "has_work = False" in tail
    assert "_say_bored()" not in tail


def test_mrb10760_idle_bored_still_on_socket_timeout():
    text = inspect.getsource(ecw.run_one_seat)
    timeout = text.index("except socket.timeout:")
    chunk = text[timeout : timeout + 220]
    assert "_say_bored()" in chunk