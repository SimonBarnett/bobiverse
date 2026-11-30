"""MRB #10950 hostile: ear_cloud_workers overlay must not widen sys.path shadowing."""
from __future__ import annotations

import irc_agent


def test_mrb10950_gitclaim_stays_off_frozen_overlay_allowlist():
    """Overlay is module-by-module; never whole scripts/ (FR #6282 / harvest gitclaim shadow)."""
    assert "gitclaim" not in irc_agent.FROZEN_SCRIPT_OVERLAY
    assert "ear_cloud_workers" in irc_agent.FROZEN_SCRIPT_OVERLAY
    assert len(irc_agent.FROZEN_SCRIPT_OVERLAY) == 4


def test_mrb10950_ear_cloud_workers_marker_not_provenance_disk_script():
    assert "ear_cloud_workers.py" not in irc_agent.EAR_RUNTIME_DISK_SCRIPTS
    assert irc_agent.EAR_CLOUD_WORKERS_OVERLAY_MARKER == "cloud_seats_suppressed_detail"