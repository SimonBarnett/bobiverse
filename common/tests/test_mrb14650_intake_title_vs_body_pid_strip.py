"""MRB #14650 hostile pin: FR #14644 title/body pid strip split in normalize_message_for_dedupe."""
from __future__ import annotations

import intake


def test_mrb14650_title_keeps_trailing_pid_body_strips():
    """Title hyphen-suffix digits stay; same pattern in body is still normalized away."""
    title = "probe-host-99999"
    body = "error on probe-host-99999"
    norm = intake.normalize_message_for_dedupe(title, body)
    assert "99999" in norm, "title pid must remain in fingerprint"
    # Body-only machine-pid strip removes the trailing run from the body line.
    assert norm.count("99999") == 1