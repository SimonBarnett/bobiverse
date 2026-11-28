"""FR #10152: role-aware instance mutex shares digest home across http + chair."""
from __future__ import annotations

import hashlib

import jeeves_locks


def _legacy_name(home) -> str:
    raw = str(home.resolve()).lower().encode("utf-8", errors="replace")
    digest = hashlib.sha256(raw).hexdigest()[:16]
    return f"Global\\BobiverseJeeves-{digest}"


def test_fr10152_empty_role_keeps_legacy_mutex_name(tmp_path):
    assert jeeves_locks.mutex_name_for_home(tmp_path) == _legacy_name(tmp_path)
    assert jeeves_locks.mutex_name_for_home(tmp_path, "") == _legacy_name(tmp_path)
    assert "-" not in jeeves_locks.mutex_name_for_home(tmp_path).split("-")[-1]


def test_fr10152_http_and_chair_roles_differ(tmp_path):
    legacy = jeeves_locks.mutex_name_for_home(tmp_path)
    http = jeeves_locks.mutex_name_for_home(tmp_path, "http")
    chair = jeeves_locks.mutex_name_for_home(tmp_path, "chair")
    assert http != chair != legacy
    assert http.endswith("-http")
    assert chair.endswith("-chair")


def test_fr10152_jeeves_main_resolves_roles_for_split_services():
    assert jeeves_locks.resolve_instance_mutex_role(
        http_only=True, chair=False, chair_only=False
    ) == "http"
    assert jeeves_locks.resolve_instance_mutex_role(
        http_only=False, chair=True, chair_only=False
    ) == "chair"
    assert jeeves_locks.resolve_instance_mutex_role(
        http_only=False, chair=False, chair_only=True
    ) == "chair"


def test_fr10152_dual_role_coexist_on_windows(tmp_path):
    if __import__("os").name != "nt":
        return
    home = tmp_path
    assert jeeves_locks.try_acquire_instance_mutex(home, "http") is True
    try:
        assert jeeves_locks.try_acquire_instance_mutex(home, "chair") is True
    finally:
        jeeves_locks.release_instance_mutex()
        jeeves_locks.release_instance_mutex()