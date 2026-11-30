"""FR #10026: vendored priority-mcp WCF CLI pin, resolver, and owned launch gate."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import airc_console as ac
import airc_priority as ap
from repo_layout import ROOT

VENDOR_LEGACY = ROOT / "airc/priority-worker/vendor/priority-mcp"
VENDOR = Path(VENDOR_LEGACY)
PIN = VENDOR / "PIN.json"
WORKER = Path(ROOT / "airc/priority-worker/priority_worker.py")
PACK = Path(ROOT / "common/scripts/Pack-BobiverseRelease.ps1")
FORBIDDEN_SEGMENTS = frozenset({"scripts", ".grok", ".cursor"})
FORBIDDEN_NAMES = frozenset({"AGENTS.md", "CLAUDE.md", "GROK.md"})


def _stage_worker(tmp_path: Path) -> Path:
    pw = tmp_path / "airc" / "priority-worker"
    pw.mkdir(parents=True)
    (pw / "priority_worker.py").write_text(
        WORKER.read_text(encoding="utf-8"), encoding="utf-8"
    )
    dest = pw / "vendor" / "priority-mcp"
    dest.parent.mkdir(parents=True, exist_ok=True)
    import shutil

    shutil.copytree(VENDOR, dest)
    return pw


def test_fr10026_pin_integrity_and_classifier_safe_layout():
    assert PIN.is_file()
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    assert pin["repo"] == "SimonBarnett/priority-mcp"
    assert re.fullmatch(r"[0-9a-f]{40}", pin["commit"])
    assert pin["licence"] == "MIT"
    assert pin["runtime"] == "node"
    entry = VENDOR / str(pin["entry"]).replace("/", os.sep)
    assert entry.is_file()
    files = pin["files"]
    assert isinstance(files, dict) and files
    for rel, want in files.items():
        path = VENDOR / rel.replace("/", os.sep)
        assert path.is_file(), rel
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        assert got == want, rel
    on_disk = {
        p.relative_to(VENDOR).as_posix()
        for p in VENDOR.rglob("*")
        if p.is_file() and p.name != "PIN.json"
    }
    assert VENDOR.is_dir()
    assert on_disk == set(files.keys())
    for path in VENDOR.rglob("*"):
        rel = path.relative_to(VENDOR)
        if any(part in FORBIDDEN_SEGMENTS for part in rel.parts):
            raise AssertionError(f"classifier forbidden segment in {rel}")
        if path.is_file() and path.name in FORBIDDEN_NAMES:
            raise AssertionError(f"classifier forbidden name {rel}")
    assert (VENDOR / "credman" / "Read-CredmanTarget.ps1").is_file()


def test_fr10026_pin_entry_path_traversal_rejected(tmp_path):
    pw = _stage_worker(tmp_path)
    pin_path = pw / "vendor" / "priority-mcp" / "PIN.json"
    pin = json.loads(pin_path.read_text(encoding="utf-8"))
    pin["entry"] = "../priority_worker.py"
    pin_path.write_text(json.dumps(pin), encoding="utf-8")
    assert ap.resolve_priority_mcp_cli(pw)["reason"] == "priority_mcp_pin_invalid"


def test_fr10026_resolve_priority_mcp_cli_layouts(tmp_path, monkeypatch):
    pw = _stage_worker(tmp_path)
    monkeypatch.setenv("AIRC_INSTALL_ROOT", str(tmp_path))
    ok = ap.resolve_priority_mcp_cli(pw)
    assert ok.get("ok") is True
    assert ok["entry"].is_file()
    bad_pin = pw / "vendor" / "priority-mcp" / "PIN.json"
    bad_pin.write_text('{"commit":"bad","runtime":"node","entry":"bin/priority-wcf.mjs"}', encoding="utf-8")
    assert ap.resolve_priority_mcp_cli(pw)["reason"] == "priority_mcp_pin_invalid"
    bad_pin.write_text(
        json.dumps(
            {
                "commit": "a" * 40,
                "runtime": "node",
                "entry": "bin/missing.mjs",
            }
        ),
        encoding="utf-8",
    )
    assert ap.resolve_priority_mcp_cli(pw)["reason"] == "priority_mcp_cli_missing"
    (pw / "vendor" / "priority-mcp" / "PIN.json").unlink()
    assert ap.resolve_priority_mcp_cli(pw)["reason"] == "priority_mcp_pin_missing"


def test_fr10026_frozen_resolve(tmp_path, monkeypatch):
    pw = _stage_worker(tmp_path)
    exe = tmp_path / "airc" / "airc.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"MZ")
    monkeypatch.setenv("AIRC_INSTALL_ROOT", str(tmp_path))
    monkeypatch.setattr(ap.sys, "frozen", True, raising=False)
    monkeypatch.setattr(ap.sys, "executable", str(exe))
    monkeypatch.setattr(ap.sys, "_MEIPASS", str(tmp_path / "_MEIPASS"), raising=False)
    worker = ap.resolve_priority_worker_dir()
    assert worker is not None
    resolved = ap.resolve_priority_mcp_cli(worker)
    assert resolved.get("ok") is True


def test_fr10026_packer_requires_pin_weak():
    """Weak: Pack-BobiverseRelease.ps1 must reference vendor/priority-mcp/PIN.json."""
    pack = PACK.read_text(encoding="utf-8")
    assert "vendor/priority-mcp/PIN.json" in pack or "vendor\\priority-mcp\\PIN.json" in pack
    assert "FR #10026" in pack


def test_fr10026_wcf_cli_owned_gate(tmp_path, monkeypatch):
    pw = _stage_worker(tmp_path)
    py = sys.executable
    env = os.environ.copy()
    env.pop("AIRC_PRIORITY_OWNED", None)
    bare = subprocess.run(
        [py, str(pw / "priority_worker.py"), "wcf-cli", "--instance", "x"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        cwd=str(ROOT),
        env=env,
    )
    assert bare.returncode == 2
    assert "refuse" in (bare.stderr or "").lower() or "not_owned" in (bare.stdout or "")
    env_owned = dict(env)
    env_owned["AIRC_PRIORITY_OWNED"] = "1"
    still = subprocess.run(
        [py, str(pw / "priority_worker.py"), "wcf-cli", "--instance", "x"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        cwd=str(ROOT),
        env=env_owned,
    )
    assert still.returncode == 2


def test_fr10026_launch_not_owned_without_spawn():
    import importlib.util

    spec = importlib.util.spec_from_file_location("priority_worker", WORKER)
    assert spec and spec.loader
    pw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pw)

    calls: list[list[str]] = []

    def fake_run(argv, **_k):
        calls.append(list(argv))
        raise AssertionError("node should not run")

    result = pw.launch_priority_mcp_wcf_cli(
        cli_args=["dry-run"],
        from_airc=False,
        entry=VENDOR / "bin" / "priority-wcf.mjs",
        node_exe="node",
        node_runner=fake_run,
    )
    assert result["reason"] == "not_owned"
    assert not calls


def test_fr10026_console_helper_uses_from_airc(monkeypatch):
    def fake_launch(**_kw):
        assert _kw.get("from_airc") is True
        return {"ok": False, "reason": "cli_bad_json"}

    class _Mod:
        @staticmethod
        def launch_priority_mcp_wcf_cli(**kw):
            return fake_launch(**kw)

    monkeypatch.setattr(ac, "_load_priority_worker", lambda: _Mod())
    monkeypatch.setattr(
        ap,
        "resolve_priority_worker_dir",
        lambda *_a, **_k: ROOT / "airc" / "priority-worker",
    )
    out = ac.run_priority_mcp_wcf_cli(
        cli_args=["--help"],
        install_root=ROOT / "airc",
        cred_fetcher=lambda _t: "",
        node_runner=lambda **_k: None,
    )
    assert out.get("reason") in {"cli_bad_json", "node_missing", "worker_missing"}