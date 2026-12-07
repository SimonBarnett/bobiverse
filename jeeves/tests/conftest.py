"""FR #963: ensure ``repo_layout`` imports without root conftest / without common/tests in sparse trees.

Canonical module: ``common/scripts/repo_layout.py`` (present when ``common/scripts`` is checked out).
"""
from __future__ import annotations

import sys
from pathlib import Path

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


# ---------------------------------------------------------------------------
# FR #9382 pytest allowlist for synthetic UAT repos
#
# Production chair skips UAT when ``uat_release.repo_has_release_to_build`` is
# false (customer/plan-only repos). Legacy jeeves tests enqueue/offer UAT for
# short synthetic names like ``o/a``. Autouse below extends
# ``BOB_UAT_RELEASE_REPOS`` so those suites keep testing UAT gates; denial
# coverage stays on real non-release names (wetherby / obw) in
# ``test_fr9382_uat_release_to_build_only.py``.
# ---------------------------------------------------------------------------
import os

# Unit and CI runs have no webhooks listener on :7700. Keep claim-queue
# offers. A gitlocal test deletes BOB_GITLOCAL_OFF and still sees the default.
os.environ.setdefault("BOB_GITLOCAL_OFF", "1")

import pytest

# Short synthetic owner/name pairs used across jeeves UAT offer/enqueue tests.
_FR9382_SYNTHETIC_UAT_REPOS = (
    "o/a,o/b,o/c,o/d,o/q,o/r,o/y,o/z,a/b,other/x,other/tool,noise/repo,Own/bob,pull/7"
)


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "jeeves_empty_registry: skip FR #13430 fleet roster autoseed on tmp_path",
    )


@pytest.fixture(autouse=True)
def _fr13387_fleet_gate_synthetic_digest_bypass(monkeypatch):
    """FR #13387: synthetic digests default online=false; dedicated pins own the gate."""
    import bobreport
    import gitclaim

    monkeypatch.setattr(gitclaim, "fleet_shops_block_offer", lambda *_a, **_k: False)
    monkeypatch.setattr(bobreport, "fleet_shops_offline_for_offer", lambda *_a, **_k: False)


@pytest.fixture(autouse=True)
def _clear_shared_github_lookup_caches():
    """FR lookup caches are process-global. A prior test must not close the next offer."""
    import gitclaim

    gitclaim.ISSUE_OPEN_SHARED_CACHE.clear()
    gitclaim.PR_EXISTS_SHARED_CACHE.clear()
    gitclaim.IS_PULL_SHARED_CACHE.clear()
    gitclaim.REPO_MISSING_SHARED_CACHE.clear()
    gitclaim.clear_issue_open_backoff()
    gitclaim.clear_pr_exists_backoff()
    yield


@pytest.fixture(autouse=True)
def _fr9382_allow_synthetic_uat_repos(monkeypatch):
    """Ensure synthetic test repos remain release-eligible under FR #9382."""
    import uat_release

    cur = (os.environ.get(uat_release.UAT_RELEASE_REPOS_ENV) or "").strip()
    parts = [p.strip() for p in cur.replace(";", ",").split(",") if p.strip()]
    for piece in _FR9382_SYNTHETIC_UAT_REPOS.split(","):
        if piece and piece not in parts:
            parts.append(piece)
    monkeypatch.setenv(uat_release.UAT_RELEASE_REPOS_ENV, ",".join(parts))


_JEEVES_TEST_FLEET_MACHINES = frozenset(
    {
        "marchhare",
        "flamingo",
        "walrus",
        "ionos",
        "win-mpre8vi4u6u",
        "ce-priority-dev1",
    }
)


@pytest.fixture(autouse=True)
def _fr13430_jeeves_pid_seat_roster(tmp_path, request):
    """FR #13430: legacy ``<machine>-<pid>`` offer tests need registry ids in the digest home.

    Seed only pytest's ``tmp_path`` (most suite tests set ``BOB_DIGEST_HOME`` there).
    Do not set ``BOB_DIGEST_HOME`` globally — ear digest and registry isolation tests need a clean env.
    """
    import bobreport
    import registered_machines as rm

    if request.node.get_closest_marker("jeeves_empty_registry"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        return

    cur = rm.load_registered(tmp_path)
    merged = set(cur) | set(_JEEVES_TEST_FLEET_MACHINES)
    if merged != set(cur):
        rm.save_registered(tmp_path, merged)
    bobreport._SEAT_ROSTER_CACHE["key"] = None

