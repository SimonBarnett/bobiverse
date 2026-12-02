"""FR #11928: FakeChair with _maybe_shop_listen must stub _bored_bookkeeping (post-#11666)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

CHAIR_EVENTS = REPO / "jeeves" / "tests" / "test_chair_worker_events.py"
SHOP_MEMBERSHIP = REPO / "jeeves" / "tests" / "test_fr7186_shop_membership.py"


def _assert_fakechair_stub(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert "_maybe_shop_listen = irc_agent.Client._maybe_shop_listen" in text
    assert "def _bored_bookkeeping(self" in text
    assert "gitclaim.record_last_bored(self.home, src, now)" in text
    idx = text.index("def _bored_bookkeeping")
    tail = text[idx : idx + 800]
    assert "on_bored(src, target)" in tail


def test_fr11928_chair_worker_events_fakechair_bored_stub():
    _assert_fakechair_stub(CHAIR_EVENTS)


def test_fr11928_shop_membership_fakechair_bored_stub():
    _assert_fakechair_stub(SHOP_MEMBERSHIP)


def test_fr11928_fakechair_instance_bored_bookkeeping_callable(tmp_path, monkeypatch):
    import test_chair_worker_events as t

    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    c = t.FakeChair(tmp_path)
    assert callable(getattr(c, "_bored_bookkeeping", None))
    c._bored_bookkeeping("marchhare-1", "#marchhare", 1.0, chair=True)