"""FR #10551: install_provenance_lag monitor check + Invoke wiring."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
SCRIPTS = REPO / "jeeves" / "scripts"
sys.path.insert(0, str(MON))

import install_provenance_lag as ipl  # noqa: E402

_GIT = pytest.mark.skipif(not __import__("shutil").which("git"), reason="needs git")


def test_module_and_invoke_wired():
    assert (MON / "install_provenance_lag.py").is_file()
    assert (SCRIPTS / "Test-JeevesMonitorInstallProvenanceLag.ps1").is_file()
    invoke = (SCRIPTS / "Invoke-JeevesMonitorCheck.ps1").read_text(encoding="utf-8-sig")
    assert "install_provenance_lag" in invoke
    start = (
        REPO / "jeeves" / ".grok" / "skills" / "monitor-start" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "`install_provenance_lag`" in start


def test_fingerprint_shape():
    fp = ipl.fingerprint_for("flamingo", 2506)
    assert fp == "install_sha_behind_tip:flamingo:2506"


def test_fixture_finding(tmp_path, monkeypatch):
    fixture = tmp_path / "lag.json"
    fixture.write_text(
        json.dumps({"machine": "flamingo", "behind_n": 2506, "threshold": 50}),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", str(fixture))
    payload, code = ipl.check(None)
    assert code == 1
    assert payload["fingerprint"] == "install_sha_behind_tip:flamingo:2506"
    assert payload["findings"]


def test_fixture_ok(tmp_path, monkeypatch):
    fixture = tmp_path / "lag.json"
    fixture.write_text(
        json.dumps({"machine": "flamingo", "behind_n": 3, "threshold": 50}),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", str(fixture))
    payload, code = ipl.check(None)
    assert code == 0
    assert payload["ok"] is True


def test_non_install_host_soft_ok(tmp_path, monkeypatch):
    monkeypatch.delenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", raising=False)
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(tmp_path / "nomark"))
    monkeypatch.setenv("JEEVES_INSTALL_ROOT", str(tmp_path / "nojeeves"))
    payload, code = ipl.check(None)
    assert code == 0
    assert payload.get("soft_ok") is True
    assert payload.get("reason") == "non_install_host"


@_GIT
def test_commits_behind_git(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    subprocess.check_call(["git", "init", "-q", str(repo)], env=env)
    subprocess.check_call(["git", "-C", str(repo), "commit", "--allow-empty", "-m", "a", "-q"], env=env)
    old = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    subprocess.check_call(["git", "-C", str(repo), "commit", "--allow-empty", "-m", "b", "-q"], env=env)
    tip = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    assert ipl.commits_behind(repo, old, tip=tip) == 1
    assert ipl.commits_behind(repo, tip, tip=tip) == 0


@_GIT
def test_agents_md_fr10551_row():
    agents = (REPO / "jeeves" / "AGENTS.md").read_text(encoding="utf-8")
    assert "FR #10551" in agents
    assert "install_provenance_lag" in agents
    assert "install_sha_behind_tip" in agents
    assert "JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE" in agents


def test_parse_provenance_and_manifest_commits(tmp_path: Path):
    prov = tmp_path / "provenance.txt"
    prov.write_text("source_commit=AbCdEf0123456789\n", encoding="utf-8")
    assert ipl.parse_provenance_source_commit(prov) == "abcdef0123456789"
    manifest = tmp_path / "MANIFEST.json"
    manifest.write_text('{"source_commit":"fedcba9876543210"}', encoding="utf-8")
    assert ipl.parse_manifest_source_commit(manifest) == "fedcba9876543210"


def test_lag_threshold_env(monkeypatch):
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_LAG_THRESHOLD", "12")
    assert ipl.lag_threshold() == 12
    monkeypatch.delenv("BOB_INSTALL_PROVENANCE_LAG_THRESHOLD", raising=False)
    assert ipl.lag_threshold() == 50


def test_max_behind_picks_driver():
    sources = [
        {"product": "bob", "worktree_behind": 3, "manifest_behind": 99},
        {"product": "jeeves", "ear_behind": 50},
    ]
    n, driver = ipl.max_behind(sources)
    assert n == 99
    assert driver == "bob:manifest_behind"


@_GIT
def test_collect_sources_reports_worktree_behind(tmp_path: Path):
    install = tmp_path / "install"
    (install / "worker" / "bob-worker.exe").parent.mkdir(parents=True)
    (install / "worker" / "bob-worker.exe").write_bytes(b"MZ")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    subprocess.check_call(["git", "init", "-q", str(install)], env=env)
    subprocess.check_call(
        ["git", "-C", str(install), "commit", "--allow-empty", "-m", "a", "-q"],
        env=env,
    )
    old = subprocess.check_output(
        ["git", "-C", str(install), "rev-parse", "HEAD"], text=True
    ).strip()
    (install / "MANIFEST.json").write_text(
        json.dumps({"source_commit": old}),
        encoding="utf-8",
    )
    subprocess.check_call(
        ["git", "-C", str(install), "commit", "--allow-empty", "-m", "b", "-q"],
        env=env,
    )
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("BOB_INSTALL_PROVENANCE_SKIP_FETCH", "1")
        src = ipl.collect_sources(install, "bob")
    assert src.get("worktree_behind") == 0
    assert src.get("manifest_behind") == 1


def test_fr10552_manifest_ear_drift_fingerprint():
    assert ipl.fingerprint_manifest_ear_drift("flamingo") == "install_manifest_ear_drift:flamingo"


def test_fr10552_manifest_ear_drift_check(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    (install / "worker" / "bob-worker.exe").parent.mkdir(parents=True)
    (install / "worker" / "bob-worker.exe").write_bytes(b"MZ")
    (install / "scripts").mkdir()
    ear = "b440803bdeadbeef00000000000000000000000"
    stale = "531ceb2212345678901234567890123456789ab"
    (install / "scripts" / "provenance.txt").write_text(
        f"source_commit={ear}\n", encoding="ascii"
    )
    (install / "MANIFEST.json").write_text(
        json.dumps({"source_commit": stale}), encoding="utf-8"
    )
    (install / "provenance.txt").write_text(
        f"source_commit={stale}\n", encoding="ascii"
    )
    monkeypatch.delenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", raising=False)
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(install))
    monkeypatch.setenv("JEEVES_INSTALL_ROOT", str(tmp_path / "nojeeves"))
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_SKIP_FETCH", "1")
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_ALLOW_EPHEMERAL", "1")
    payload, code = ipl.check(None)
    assert code == 1
    assert payload.get("fr") == 10552
    assert payload.get("fingerprint", "").startswith("install_manifest_ear_drift:")