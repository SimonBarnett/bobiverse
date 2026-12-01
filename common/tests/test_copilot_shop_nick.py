"""<machine>-copilotN is a shop seat. !bored must not be ignored."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bobreport  # noqa: E402
import gitclaim  # noqa: E402
import shop_listen  # noqa: E402


def test_copilot_nick_is_shop_seat():
    assert bobreport.parse_copilot_seat_nick("marchhare-copilot1") == (
        "marchhare",
        "copilot1",
    )
    assert bobreport.parse_copilot_seat_nick("marchhare-cloud1") is None
    assert gitclaim.canonical_worker_nick("marchhare-copilot1") == "marchhare-copilot1"
    assert gitclaim.worker_shop_channel("marchhare-copilot1") == "#marchhare"
    assert shop_listen.is_shop_worker_nick("marchhare-copilot1", "#marchhare")
    assert not shop_listen.is_shop_worker_nick("marchhare-copilot1", "#flamingo")
