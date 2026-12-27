"""FR #14902: heal-refile closed path uses class-specific still-active probes."""

from __future__ import annotations

from unittest.mock import patch

import intake


def test_fr14902_heal_refile_dispatch_calls_missing_queue_healed_for_missing_queue_title():
    title = intake.MONITOR_IDLE_SEATS_MISSING_QUEUE_TITLE
    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=True
    ) as open_probe:
        with patch(
            "idle_seats_missing_queue_receipt.missing_queue_monitor_healed", return_value=True
        ) as mq_healed:
            assert intake.monitor_heal_receipt_incident_still_active_for_intake(title) is False
    open_probe.assert_not_called()
    mq_healed.assert_called_once()


def test_fr14902_heal_refile_dispatch_uses_open_work_probe_for_idle_with_open_title():
    title = intake.MONITOR_IDLE_OPEN_WORK_TITLE
    with patch.object(
        intake, "monitor_idle_open_work_starve_still_active_for_intake", return_value=True
    ) as open_probe:
        with patch(
            "idle_seats_missing_queue_receipt.missing_queue_monitor_healed", return_value=False
        ) as mq_healed:
            assert intake.monitor_heal_receipt_incident_still_active_for_intake(title) is True
    open_probe.assert_called_once()
    mq_healed.assert_not_called()