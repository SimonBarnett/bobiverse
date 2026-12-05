"""FR #963 path bootstrap + FR #4315 digest-home isolation for common/tests.

When ``BOBIVERSE_BUILD_SUITE`` is set (!build #4183), ``bob_home._admin_profile`` already
redirects to USERPROFILE. This autouse fixture still pins ``BOB_DIGEST_HOME`` /
``BOB_HOME`` to a per-test tmp dir whenever the caller has not set them, so a local
``pytest common/tests`` on a box with a live ``~/.bobiverse`` cannot rewrite queue.json.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_repo = Path(__file__).resolve().parents[2]
for _p in (
    _repo / "common" / "scripts",
    _repo / "common" / "tests",
    _repo / "airc" / "scripts",
    _repo / "bob" / "scripts",
    _repo / "jeeves" / "scripts",
):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


@pytest.fixture(autouse=True, scope="session")
def _fr7315_winps51_psmodulepath():
    """FR #7315: powershell.exe 5.1 children of pytest-under-pwsh7 keep Get-FileHash."""
    import winps51

    winps51.apply_winps51_module_path(os.environ)
    yield


@pytest.fixture(autouse=True)
def _fr4315_isolate_digest_home(tmp_path_factory, monkeypatch):
    """Pin digest/chair homes away from the operator profile when unset."""
    import chan_workers

    chan_workers.clear_remembered_shop_irc_nicks()
    if (os.environ.get("BOB_DIGEST_HOME") or "").strip():
        # !build / an explicit test already redirected — leave alone.
        yield
        chan_workers.clear_remembered_shop_irc_nicks()
        return
    root = tmp_path_factory.mktemp("fr4315-digest")
    digest = root / ".bobiverse"
    chair = root / ".jeeves"
    digest.mkdir(parents=True)
    chair.mkdir(parents=True)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    monkeypatch.setenv("BOB_HOME", str(chair))
    yield
    chan_workers.clear_remembered_shop_irc_nicks()


@pytest.fixture
def isolated_xai_selection(monkeypatch):
    """Opt-in hermetic xAI weekly log/auth selection (FR #6699).

    !build seats inherit BOB_GROK_EXE / interactive-home / LocalSystem discovery.
    Clear selectors and disable LocalSystem auto-pick so handoff-skip pins stay
    about the claimed path. ``BOB_GROK_WEEKLY_USER_HOME`` still works when a test
    sets it after this fixture (honoured inside ``_interactive_grok_user_home``).
    Not autouse — keep FR #6270 live-discovery cases free to opt in.
    """
    import bobreport

    for key in (
        "BOB_WEEKLY_LOG",
        "BOB_GROK_WEEKLY_USER_HOME",
        "BOB_GROK_EXE",
        "BOB_GROK_AUTH_PATH",
        "GROK_AUTH_PATH",
        "GROK_HOME",
        "BOB_WEEKLY_FORCE_SYSTEM_PROFILE",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("USERNAME", "tester")
    monkeypatch.setattr(bobreport, "_is_local_system_process", lambda: False)

    def _home_override_only():
        override = (os.environ.get("BOB_GROK_WEEKLY_USER_HOME") or "").strip().rstrip("\\/")
        return Path(override) if override else None

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", _home_override_only)
    bobreport._last_xai_acquisition = {}
    yield
