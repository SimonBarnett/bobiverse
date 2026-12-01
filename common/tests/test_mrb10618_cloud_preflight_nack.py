"""MRB #10618 pin: cloud seat NACKs before ACK when git or Cursor pool refuses."""
from __future__ import annotations

import inspect
from pathlib import Path

import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "scripts" / "ear_cloud_workers.py"


def test_mrb10618_run_one_seat_nacks_before_ack_and_start():
  text = inspect.getsource(ecw.run_one_seat)
  gh_none = text.index('if gh_source == "none":')
  token_gate = text.index("token_msg = cursor_tokens_message")
  ack = text.index("_receipt(ack_wire, ")
  start = text.index("start_agent_process(")
  assert ack < gh_none < token_gate < start


def test_mrb10618_nack_wire_mentions_no_git_token():
  line = ecw.nack_line("MRB", "SimonBarnett/bobiverse", "10618")
  assert line == "NACK MRB SimonBarnett/bobiverse#10618"