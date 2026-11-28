"""FR #10430: Cursor submit-verify must not stop on turn_open without the prompt."""
from __future__ import annotations

import bob_worker as bw


class _Bored:
    def __init__(self) -> None:
        self._turn_open = True

    @property
    def turn_open(self) -> bool:
        return self._turn_open


def test_cursor_require_probe_ignores_turn_open():
    clock = {"t": 0.0}
    logs: list[str] = []
    enters = {"n": 0}
    bored = _Bored()

    def enter(*_a, **_k):
        enters["n"] += 1
        return True

    stop = bw.cursor_submit_verify_stop(bored, probe=lambda: False, require_probe=True)
    res = bw.run_submit_verify_loop(
        enter_fn=enter,
        probe_fn=lambda: False,
        clock=lambda: clock["t"],
        sleep=lambda dt: clock.__setitem__("t", clock["t"] + float(dt)),
        log=logs.append,
        verify_s=0.05,
        max_retries=1,
        backoffs=(0.05,),
        stop_fn=stop,
        t0=0.0,
    )
    assert res == "failed"
    assert enters["n"] >= 1
    assert not any("(stop/ACK)" in m for m in logs)


def test_cursor_require_probe_stops_when_prompt_seen():
    clock = {"t": 0.0}
    logs: list[str] = []
    bored = _Bored()
    stop = bw.cursor_submit_verify_stop(bored, probe=lambda: True, require_probe=True)
    res = bw.run_submit_verify_loop(
        enter_fn=lambda *_a, **_k: True,
        probe_fn=lambda: True,
        clock=lambda: clock["t"],
        sleep=lambda dt: clock.__setitem__("t", clock["t"] + float(dt)),
        log=logs.append,
        verify_s=1.0,
        max_retries=0,
        backoffs=(),
        stop_fn=stop,
        t0=0.0,
    )
    assert res == "ok"
    assert any("(probe)" in m for m in logs)


def test_inject_line_wires_cursor_require_probe():
    src = open(bw.__file__, encoding="utf-8").read()
    i = src.index("def _inject_line")
    j = src.find("\n    def ", i + 1)
    body = src[i:j] if j > i else src[i : i + 12000]
    assert "require_probe=is_cursor" in body
    assert "FR #10430" in body
