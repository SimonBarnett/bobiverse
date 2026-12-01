"""FR #11070 S3/S4: cloud shop seats honour run/seats-drain markers (hostile pin)."""
from __future__ import annotations

from repo_layout import ROOT

EAR_CLOUD = ROOT / "common" / "scripts" / "ear_cloud_workers.py"


def test_fr11070_run_one_seat_checks_drain_on_idle_timeout():
    text = EAR_CLOUD.read_text(encoding="utf-8")
    assert "is_drain_requested(install_root, nick)" in text
    assert 'log_line("drain-exit"' in text
    assert "seats-shrink" in text
    assert "clear_drain(install_root, nick)" in text


def test_fr11070_run_one_seat_nacks_new_assign_while_draining():
    text = EAR_CLOUD.read_text(encoding="utf-8")
    assert 'log_line("drain-nack"' in text
    idx = text.index('log_line("drain-nack"')
    assert "nack_line(offer" in text[:idx] or "nack_line(offer" in text[idx : idx + 400]