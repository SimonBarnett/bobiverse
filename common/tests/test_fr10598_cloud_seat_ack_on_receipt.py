"""FR #10598: cloud seat ACK/NACK on assign is owned by the ear program, not agent.cmd."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_fr10598_job_prompt_forbids_agent_ack():
    prompt = ecw.job_prompt(
        "marchhare-cloud2: FR SimonBarnett/bobiverse#10598 https://github.com/x",
        "FR",
        "SimonBarnett/bobiverse",
        "10598",
        shop="#marchhare",
        nick="marchhare-cloud2",
    )
    assert "Do not write ACK" in prompt
    assert "program already wrote ACK" in prompt


def test_fr10598_run_one_seat_program_ack_on_assign_before_agent():
    text = inspect.getsource(ecw.run_one_seat)
    decide = text.index('if decide_assign(parsed) != "ack":')
    ack = text.index("_receipt(ack_wire, ")
    resolve = text.index("exe, profile = resolve_agent_cmd")
    start = text.index("start_agent_process(")
    assert decide < ack < resolve < start


def test_fr10598_run_one_seat_skips_agent_when_outbox_ack_missing():
    text = inspect.getsource(ecw.run_one_seat)
    guard = text.index('if not outbox_has_ack(outbox, parsed["task"], parsed["repo"], parsed["num"]):')
    launch = text.index("start_agent_process(", guard)
    assert "continue" in text[guard:launch]