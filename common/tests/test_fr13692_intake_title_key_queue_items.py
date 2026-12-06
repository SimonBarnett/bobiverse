"""FR #13692: title-key dedupe must not collapse distinct queued outbox rows."""
from __future__ import annotations

import intake_gitjobs


def test_fr13692_distinct_queued_item_suffixes_stay_separate():
    for i in range(3):
        key = intake_gitjobs.intake_title_key(f"FR #5359 queued item {i}", "")
        assert key != intake_gitjobs.intake_title_key("FR #5359 queued item 0", "") or i == 0


def test_fr13692_stall_title_still_collapses_across_machines():
    a = intake_gitjobs.intake_title_key("queue stall redqueen 44", "redqueen")
    b = intake_gitjobs.intake_title_key("queue stall walrus 99", "walrus")
    assert a == b == "queue stall"