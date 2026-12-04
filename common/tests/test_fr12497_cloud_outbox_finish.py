"""FR #12497: recover shop DONE from the seat outbox when stdout is empty."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def test_seat_outbox_text_empty_when_missing(tmp_path):
    assert ecw.seat_outbox_text(tmp_path / "outbox.txt") == ""


def test_finish_recovers_done_from_outbox_only(tmp_path):
    repo = "SimonBarnett/bobiverse"
    box = tmp_path / "outbox.txt"
    pr = f"https://github.com/{repo}/pull/12498"
    box.write_text(
        f"PRIVMSG #flamingo :ACK FR {repo}#12497\n"
        f"PRIVMSG #flamingo :DONE FR {repo}#12497 {pr}\n",
        encoding="utf-8",
    )
    blob = ecw.seat_outbox_text(box)
    assert ecw.seat_finish_line([blob], "FR", repo, "12497") == (
        f"DONE FR {repo}#12497 {pr}"
    )
    assert ecw.seat_finish_line([], "FR", repo, "12497").startswith("GIVEUP FR")


def test_run_one_seat_finish_appends_seat_outbox():
    src = Path(ecw.__file__).read_text(encoding="utf-8")
    assert "def seat_outbox_text(" in src
    assert "seat_outbox_text(outbox)" in src


def test_no_shop_done_is_infra_soft():
    import gitclaim

    assert gitclaim.is_agent_exit_giveup_reason("reason=no_shop_done")
    assert gitclaim.is_infra_soft_giveup_reason("reason=no_shop_done")