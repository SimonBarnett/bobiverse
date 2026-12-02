"""FR #11899: cloud seat agent_stall must GIVEUP and release the shop row, not spin forever."""
from __future__ import annotations

import ear_cloud_workers as ecw


def test_agent_stall_giveup_wire():
    line = ecw.agent_stall_giveup_line("FR", "SimonBarnett/bobiverse", "11899")
    assert line == "GIVEUP FR SimonBarnett/bobiverse#11899 reason=agent_stall"
    assert ecw.is_terminal_payload(line)
    assert ecw.job_terminal(line, "FR", "SimonBarnett/bobiverse", "11899")


def test_cloud_intake_why_maps_stall_giveup():
    assert ecw.cloud_intake_why("GIVEUP", ecw.agent_stall_giveup_line("FR", "SimonBarnett/bobiverse", "1")) == "agent_stall"


def test_run_one_seat_stall_block_giveups_and_terminates():
    text = open(ecw.__file__, encoding="utf-8").read()
    idx = text.index("finish = agent_stall_giveup_line(")
    nxt = text.find("\ndef ", idx + 1)
    window = text[idx : nxt if nxt > idx else idx + 800]
    assert "finished = True" in window
    assert "proc.terminate()" in window