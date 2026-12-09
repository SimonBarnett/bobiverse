"""FR #12177: cmd_trace_stall and chair_progress on drive-root shallow installs."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
COMMON_SCRIPTS = REPO / "common" / "scripts"
MISSING_MSG = "chair_log_freshness_not_found"

CHECKS = ("cmd_trace_stall", "chair_progress")


def _run_monitor(
    monitor: Path,
    check: str,
    *,
    env: dict[str, str] | None = None,
    extra_argv: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    merged = {**os.environ, **(env or {})}
    merged.pop("PYTHONPATH", None)
    argv = [sys.executable, str(monitor / f"{check}.py"), *(extra_argv or [])]
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(monitor),
        env=merged,
    )


def _last_json(stdout: str) -> dict:
    line = stdout.strip().splitlines()[-1]
    return json.loads(line)


@pytest.mark.parametrize("check", CHECKS)
def test_source_no_parents_index(check: str):
    text = (MON / f"{check}.py").read_text(encoding="utf-8")
    assert "parents[3]" not in text
    assert "parents[2]" not in text
    assert "try_load_chair_log_freshness_module" in text


@pytest.mark.parametrize("check", CHECKS)
def test_shallow_dry_run_exit0(tmp_path: Path, check: str):
    monitor = tmp_path / "tools" / "monitor"
    monitor.mkdir(parents=True)
    shutil.copy2(MON / "_common.py", monitor / "_common.py")
    shutil.copy2(MON / f"{check}.py", monitor / f"{check}.py")
    r = _run_monitor(monitor, check, env={}, extra_argv=["--dry-run"])
    assert r.returncode == 0, (r.stderr, r.stdout)
    payload = _last_json(r.stdout)
    assert payload["ok"] is True
    assert payload.get("dry_run") is True


@pytest.mark.parametrize("check", CHECKS)
def test_shallow_non_chair_missing_helper_soft_ok(tmp_path: Path, check: str):
    """No helper staged; non-chair host must not IndexError (FR #12177)."""
    monitor = tmp_path / "tools" / "monitor"
    monitor.mkdir(parents=True)
    shutil.copy2(MON / "_common.py", monitor / "_common.py")
    shutil.copy2(MON / f"{check}.py", monitor / f"{check}.py")
    r = _run_monitor(
        monitor,
        check,
        env={
            "BOB_CHAIR_HOME": str(tmp_path / "chair"),
            "BOB_DIGEST_HOME": str(tmp_path / "digest"),
        },
    )
    assert r.returncode == 0, (r.stderr, r.stdout)
    payload = _last_json(r.stdout)
    assert payload["ok"] is True
    assert payload.get("skipped") in ("chair_not_local", "non_chair_overlay")
    assert payload.get("findings") == []
    notes = " ".join(str(n) for n in (payload.get("notes") or []))
    assert MISSING_MSG in notes


@pytest.mark.parametrize("check", CHECKS)
def test_shallow_non_chair_with_flat_scripts_helper(tmp_path: Path, check: str):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copy2(
        COMMON_SCRIPTS / "chair_log_freshness.py",
        scripts / "chair_log_freshness.py",
    )
    monitor = tmp_path / "tools" / "monitor"
    monitor.mkdir(parents=True)
    shutil.copy2(MON / "_common.py", monitor / "_common.py")
    shutil.copy2(MON / f"{check}.py", monitor / f"{check}.py")
    r = _run_monitor(
        monitor,
        check,
        env={
            "BOB_CHAIR_HOME": str(tmp_path / "chair"),
            "BOB_DIGEST_HOME": str(tmp_path / "digest"),
        },
    )
    assert r.returncode == 0, (r.stderr, r.stdout)
    payload = _last_json(r.stdout)
    assert payload["ok"] is True
    assert payload.get("skipped") == "chair_not_local"


def _import_check_module(name: str):
    import importlib.util

    path = MON / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_fr12177", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    if str(MON) not in sys.path:
        sys.path.insert(0, str(MON))
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("check", CHECKS)
def test_missing_helper_named_exit2_when_chair_marked_up(
    tmp_path: Path,
    check: str,
    monkeypatch: pytest.MonkeyPatch,
):
    """Local chair signals must surface named exit 2 when helper is absent."""
    mod = _import_check_module(check)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(mod, "_try_load_clf" if check == "cmd_trace_stall" else "_try_load_chair_log_freshness", lambda: None)
    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_port_listening", lambda *_a, **_k: True)
    if check == "chair_progress":
        monkeypatch.setattr(
            mod,
            "probe_local_health",
            lambda *a, **k: (True, {"ok": True}),
        )
    monkeypatch.setattr(mod, "non_chair_overlay", lambda *a, **k: None)

    class Args:
        chair_home = str(tmp_path / "chair")
        digest_home = str(tmp_path / "digest")

    with pytest.raises(FileNotFoundError) as exc:
        mod.check(Args())
    assert MISSING_MSG in str(exc.value)