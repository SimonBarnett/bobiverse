"""Shared pytest hooks for common/tests."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _fr13387_fleet_gate_synthetic_digest_bypass(request, monkeypatch):
    """FR #13387: only test_fr13387 exercises fleet_shops_block_offer on synthetic digests."""
    if request.module.__name__.endswith("test_fr13387_fleet_shops_offline_offer_gate"):
        yield
        return
    import gitclaim

    monkeypatch.setattr(gitclaim, "fleet_shops_block_offer", lambda *_a, **_k: False)
    yield