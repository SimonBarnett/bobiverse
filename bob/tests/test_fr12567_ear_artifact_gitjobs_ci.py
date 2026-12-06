"""FR #12567: Install-BobEarArtifact gitjobs.Ci verified offline bundle."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

ART = ROOT / "bob" / "scripts" / "Install-BobEarArtifact.ps1"
PS = pytest.importorskip("shutil").which("powershell") or "powershell.exe"
WIN = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")

SHA = "50ae4f594e8d75a1d051cc6af9c247800d482769"
RUN_ID = "19998887766"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _write_min_artifact(art: Path, commit: str = SHA) -> dict[str, str]:
    art.mkdir(parents=True, exist_ok=True)
    companions = {
        "bob-ear.exe": b"MZ-ear-test",
        "Start-Bob.ps1": b"# start\n",
        "Select-BobEarLaunch.ps1": b"# select\n",
        "Bobiverse-Common.ps1": b"# common\n",
        "bobreport.py": b"# bobreport\n",
        "opencode_fuel.py": b"# fuel\n",
    }
    hashes: dict[str, str] = {}
    for name, body in companions.items():
        p = art / name
        p.write_bytes(body)
        hashes[name] = _sha256_bytes(body)
    prov_lines = [
        f"source_commit={commit}",
        f"workflow_commit={commit}",
        f"exe_sha256={hashes['bob-ear.exe']}",
        f"start_bob_ps1_sha256={hashes['Start-Bob.ps1']}",
        f"select_bob_ear_launch_ps1_sha256={hashes['Select-BobEarLaunch.ps1']}",
        f"bobiverse_common_ps1_sha256={hashes['Bobiverse-Common.ps1']}",
        f"runtime_bobreport_py_sha256={hashes['bobreport.py']}",
        f"runtime_opencode_fuel_py_sha256={hashes['opencode_fuel.py']}",
    ]
    prov_text = "\n".join(prov_lines) + "\n"
    (art / "provenance.txt").write_text(prov_text, encoding="ascii")
    (art / "manifest.txt").write_text(prov_text, encoding="ascii")
    return hashes


def _ci_record(prov_sha: str, commit: str = SHA, run_id: str = RUN_ID) -> dict:
    return {
        "repo": "SimonBarnett/bobiverse",
        "workflow_path": ".github/workflows/build-bob-ear.yml",
        "source": "workflow_run",
        "run_id": str(run_id),
        "head_sha": commit,
        "status": "completed",
        "conclusion": "success",
        "artifact_name": "bob-ear",
        "provenance_sha256": prov_sha,
    }


def _run_installer(
    tmp_path: Path,
    *,
    artifact_dir: Path | None = None,
    record_path: Path | None = None,
    commit: str = SHA,
    run_id: str = RUN_ID,
    apply: bool = False,
    install_root: Path | None = None,
    fake_gh_dir: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if fake_gh_dir is not None:
        env["PATH"] = str(fake_gh_dir) + os.pathsep + env.get("PATH", "")
    args = [
        PS,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(ART),
        "-Commit",
        commit,
        "-InstallRoot",
        str(install_root or (tmp_path / "install")),
    ]
    if artifact_dir is not None:
        args.extend(["-ArtifactDir", str(artifact_dir)])
    if run_id:
        args.extend(["-RunId", str(run_id)])
    if record_path is not None:
        args.extend(["-CiRunRecordPath", str(record_path)])
    if apply:
        args.append("-Apply")
    return subprocess.run(args, capture_output=True, text=True, timeout=120, env=env)


def test_fr12567_installer_pins():
    t = ART.read_text(encoding="utf-8-sig")
    assert "FR #12567" in t
    assert "CiRunRecordPath" in t
    assert "gitjobs_ci_artifact_dir" in t
    assert "gh_retry_after" in t


@WIN
def test_fr12567_offline_dryrun_json(tmp_path):
    art = tmp_path / "art"
    _write_min_artifact(art)
    prov_sha = _sha256_file(art / "provenance.txt")
    record = tmp_path / "record.json"
    record.write_text(json.dumps(_ci_record(prov_sha)), encoding="utf-8")
    fake = tmp_path / "fakegh"
    fake.mkdir()
    (fake / "gh.cmd").write_text("@echo off\necho should-not-run\nexit 1\n", encoding="ascii")

    p = _run_installer(tmp_path, artifact_dir=art, record_path=record, fake_gh_dir=fake)
    assert p.returncode == 0, p.stderr + p.stdout
    assert "should-not-run" not in (p.stdout + p.stderr)
    out = json.loads(p.stdout.strip())
    assert out["status"] == "dry-run"
    assert out["artifact_src"] == "gitjobs_ci_artifact_dir"
    assert out["run_id"] == RUN_ID
    assert out["commit"] == SHA


@WIN
def test_fr12567_rejects_bad_record(tmp_path):
    art = tmp_path / "art"
    _write_min_artifact(art)
    prov_sha = _sha256_file(art / "provenance.txt")
    bad = _ci_record(prov_sha)
    bad["conclusion"] = "failure"
    record = tmp_path / "bad.json"
    record.write_text(json.dumps(bad), encoding="utf-8")
    p = _run_installer(tmp_path, artifact_dir=art, record_path=record)
    assert p.returncode != 0
    assert "not green" in (p.stdout + p.stderr).lower() or "12567" in p.stdout + p.stderr


@WIN
def test_fr12567_rate_limit_message_includes_hint(tmp_path):
    fake = tmp_path / "fakegh"
    fake.mkdir()
    (fake / "gh.cmd").write_text(
        "@echo off\nif \"%1\"==\"api\" if \"%2\"==\"rate_limit\" "
        "(echo 0& echo 2000000000) & exit /b 0\nexit /b 1\n",
        encoding="ascii",
    )
    p = _run_installer(tmp_path, artifact_dir=None, run_id="", fake_gh_dir=fake)
    assert p.returncode != 0
    blob = p.stdout + p.stderr
    assert "rate-limited" in blob or "preflight" in blob
    assert "CiRunRecordPath" in blob or "verified offline" in blob


@WIN
def test_fr12567_apply_blocked_before_service(tmp_path, monkeypatch):
    art = tmp_path / "art"
    _write_min_artifact(art)
    prov_sha = _sha256_file(art / "provenance.txt")
    bad = _ci_record(prov_sha)
    bad["provenance_sha256"] = "0" * 64
    record = tmp_path / "bad.json"
    record.write_text(json.dumps(bad), encoding="utf-8")
    install = tmp_path / "install"
    install.mkdir()
    (install / "home").mkdir(parents=True)
    depart = install / "home" / "depart-request.txt"
    p = _run_installer(
        tmp_path,
        artifact_dir=art,
        record_path=record,
        apply=True,
        install_root=install,
    )
    assert p.returncode != 0
    assert not depart.exists()