"""MRB #11237: after drain victims, fill uses shrunk headcount not zero IRC snapshot."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import bob_seats as bs


def test_fill_skipped_when_drain_brings_count_to_target(tmp_path: Path):
  install = tmp_path / "install"
  (install / "run" / "startworker").mkdir(parents=True)
  live = ["flamingo-cloud1", "flamingo-cloud2"]

  with patch.object(bs, "live_agent_nick_list", return_value=live):
    with patch.object(bs, "count_running_agents", return_value=0):
      with patch.object(bs, "apply_shrink", return_value=["flamingo-cloud2"]) as shrink:
        with patch.object(bs, "_fill_agent_seats") as fill:
          d = bs.decide(
            body="!seats 1",
            nick="simon",
            account="simon",
            channel="#flamingo",
            local_machine="flamingo",
            install_root=install,
            machine_of_nick=lambda n: None,
            owners={"simon"},
            write=True,
            env={"BOB_BRIDGE_HOME": str(tmp_path / "bridge")},
          )
  assert d is not None and d.ok
  assert d.line == "ACK seats max 1 draining flamingo-cloud2"
  shrink.assert_called_once()
  fill.assert_not_called()