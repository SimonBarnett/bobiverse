"""FR #11426: bob MSI must stage the verified standalone producer artifact bytes."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

PACK = ROOT / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
RESOLVE = ROOT / "common" / "scripts" / "Resolve-BobMsiProducerArtifacts.ps1"
ASSERT = ROOT / "common" / "scripts" / "Assert-BobMsiStageProducerParity.ps1"
PARITY = ROOT / "bob" / "scripts" / "bob_msi_producer_parity.py"
WF = ROOT / ".github" / "workflows" / "build-bob-msi.yml"
WF_HANDOFF = ROOT / "bob" / "docs" / "fr-11426-build-bob-msi-workflow-handoff.yml"


def _msi_workflow_text() -> str:
    if WF_HANDOFF.is_file():
        return WF_HANDOFF.read_text(encoding="utf-8")
    return WF.read_text(encoding="utf-8")


def test_fr11426_scripts_exist():
    for p in (RESOLVE, ASSERT, PARITY):
        assert p.is_file(), f"missing {p}"


def test_fr11426_pack_accepts_ear_worker_and_require_switch():
    text = PACK.read_text(encoding="utf-8-sig")
    assert "EarArtifactDir" in text
    assert "WorkerArtifactDir" in text
    assert "RequireProducerArtifacts" in text
    assert "FR #11426" in text
    assert "Build-BobEar.ps1" in text  # non-CI fallback retained
    assert "Copy-BobPrebuiltExe -Dir $EarArtifactDir" in text


def test_fr11426_workflow_handoff_or_live_exists():
    assert WF_HANDOFF.is_file() or WF.is_file()


def test_fr11426_workflow_resolves_and_asserts_not_rebuilds():
    text = _msi_workflow_text()
    assert "Resolve-BobMsiProducerArtifacts.ps1" in text
    assert "Assert-BobMsiStageProducerParity.ps1" in text
    assert "RequireProducerArtifacts" in text
    assert "actions: read" in text
    assert "Build-BobDialogs.ps1" not in text
    assert "Build-BobWatcher.ps1" not in text
    assert "Build-BobEar.ps1" not in text
    assert "test_fr11426_bob_msi_producer_parity.py" in text


def test_fr11426_stage_spec_covers_six_shipped_exes():
    sys.path.insert(0, str(ROOT / "bob" / "scripts"))
    import bob_msi_producer_parity as bmp  # noqa: WPS433 — FR module under test

    paths = {s.stage_relpath for s in bmp.STAGE_EXE_SPECS}
    assert paths == {
        "scripts/bob-ear.exe",
        "worker/bob-worker.exe",
        "tools/bob-tray.exe",
        "tools/bob-about.exe",
        "tools/bob-status.exe",
        "Watch-AgentHealth/Watch-AgentHealth.exe",
    }


def test_fr11426_fixture_match_passes(tmp_path: Path):
    sys.path.insert(0, str(ROOT / "bob" / "scripts"))
    stage = tmp_path / "stage"
    stage.mkdir()
    ear_art = tmp_path / "ear"
    ear_art.mkdir()
    payload = b"ear-bytes-for-fr11426"
    (ear_art / "bob-ear.exe").write_bytes(payload)
    (ear_art / "provenance.txt").write_text(
        "exe_name=bob-ear.exe\nexe_sha256=" + ("a" * 64) + "\n",
        encoding="ascii",
    )
    real_hash = __import__("hashlib").sha256(payload).hexdigest()
    (ear_art / "provenance.txt").write_text(
        "exe_name=bob-ear.exe\nexe_sha256=%s\n" % real_hash,
        encoding="ascii",
    )
    (stage / "scripts").mkdir(parents=True, exist_ok=True)
    (stage / "scripts" / "bob-ear.exe").write_bytes(payload)

    bmp = __import__("bob_msi_producer_parity", fromlist=["STAGE_EXE_SPECS"])
    arts = {"ear": str(ear_art)}
    by_prod: dict[str, list] = {}
    for spec in bmp.STAGE_EXE_SPECS:
        by_prod.setdefault(spec.producer_id, []).append(spec)
    for pid, specs in by_prod.items():
        if pid == "ear":
            continue
        d = tmp_path / pid
        d.mkdir(exist_ok=True)
        arts[pid] = str(d)
        man_files: dict[str, str] = {}
        for spec in specs:
            payload_b = ("%s-%s" % (pid, spec.artifact_exe_name)).encode()
            exe = d / spec.artifact_exe_name
            exe.write_bytes(payload_b)
            h = __import__("hashlib").sha256(payload_b).hexdigest()
            man_files[spec.artifact_exe_name] = h
            rel = stage / Path(spec.stage_relpath)
            rel.parent.mkdir(parents=True, exist_ok=True)
            rel.write_bytes(payload_b)
        if len(specs) == 1:
            (d / "provenance.txt").write_text(
                "exe_name=%s\nexe_sha256=%s\n" % (specs[0].artifact_exe_name, man_files[specs[0].artifact_exe_name]),
                encoding="ascii",
            )
        else:
            (d / "MANIFEST.json").write_text(json.dumps({"files": man_files}), encoding="utf-8")

    art_json = tmp_path / "arts.json"
    art_json.write_text(json.dumps(arts), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, str(PARITY), "verify-stage", "--stage", str(stage), "--artifacts-json", str(art_json)],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, (r.stdout, r.stderr)


def test_fr11426_fixture_ear_mismatch_fails(tmp_path: Path):
    sys.path.insert(0, str(ROOT / "bob" / "scripts"))
    stage = tmp_path / "stage"
    stage.mkdir()
    ear_art = tmp_path / "ear"
    ear_art.mkdir()
    payload = b"producer-ear"
    (ear_art / "bob-ear.exe").write_bytes(payload)
    h = __import__("hashlib").sha256(payload).hexdigest()
    (ear_art / "provenance.txt").write_text(
        "exe_name=bob-ear.exe\nexe_sha256=%s\n" % h,
        encoding="ascii",
    )
    (stage / "scripts").mkdir(parents=True, exist_ok=True)
    (stage / "scripts" / "bob-ear.exe").write_bytes(b"stale-msi-ear")

    bmp = __import__("bob_msi_producer_parity", fromlist=["STAGE_EXE_SPECS"])
    arts: dict[str, str] = {"ear": str(ear_art)}
    by_prod: dict[str, list] = {}
    for spec in bmp.STAGE_EXE_SPECS:
        by_prod.setdefault(spec.producer_id, []).append(spec)
    for pid, specs in by_prod.items():
        if pid == "ear":
            continue
        d = tmp_path / pid
        d.mkdir(exist_ok=True)
        arts[pid] = str(d)
        man_files: dict[str, str] = {}
        for spec in specs:
            exe = d / spec.artifact_exe_name
            exe.write_bytes(b"x")
            man_files[spec.artifact_exe_name] = __import__("hashlib").sha256(b"x").hexdigest()
            rel = stage / Path(spec.stage_relpath)
            rel.parent.mkdir(parents=True, exist_ok=True)
            rel.write_bytes(b"x")
        if len(specs) == 1:
            (d / "provenance.txt").write_text(
                "exe_name=%s\nexe_sha256=%s\n"
                % (specs[0].artifact_exe_name, man_files[specs[0].artifact_exe_name]),
                encoding="ascii",
            )
        else:
            (d / "MANIFEST.json").write_text(json.dumps({"files": man_files}), encoding="utf-8")

    art_json = tmp_path / "arts.json"
    art_json.write_text(json.dumps(arts), encoding="utf-8")
    r = subprocess.run(
        [sys.executable, str(PARITY), "verify-stage", "--stage", str(stage), "--artifacts-json", str(art_json)],
        capture_output=True,
        text=True,
    )
    assert r.returncode != 0
    assert "scripts/bob-ear.exe" in (r.stdout + r.stderr)


@pytest.mark.skipif(sys.platform != "win32", reason="Resolve script is PowerShell")
def test_fr11426_resolve_script_has_commit_pin():
    text = RESOLVE.read_text(encoding="utf-8-sig")
    assert "FR #11426" in text
    assert "headSha" in text
    assert "no successful" in text
    assert "build-bob-ear.yml" in text


def test_fr11426_mrb_live_workflow_matches_producer_verify(tmp_path: Path):
    """Hostile: merged workflow must be the FR #11426 file, not handoff-only pins."""
    wf = ROOT / ".github" / "workflows" / "build-bob-msi.yml"
    text = wf.read_text(encoding="utf-8")
    assert "permissions:" in text and "actions: write" in text
    assert "Dispatch-BobMsiMissingProducers.ps1" in text
    assert "Resolve-BobMsiProducerArtifacts.ps1" in text
    assert "Assert-BobMsiStageProducerParity.ps1" in text
    assert "Build-BobEar.ps1" not in text
    assert "Build-BobDialogs.ps1" not in text


def test_fr11426_provenance_hash_used_when_present(tmp_path: Path):
    sys.path.insert(0, str(ROOT / "bob" / "scripts"))
    bmp = __import__("bob_msi_producer_parity")
    d = tmp_path / "art"
    d.mkdir()
    payload = b"payload-for-provenance"
    (d / "bob-status.exe").write_bytes(payload)
    from_hash = __import__("hashlib").sha256(payload).hexdigest()
    wrong = "f" * 64
    (d / "provenance.txt").write_text(
        "exe_name=bob-status.exe\nexe_sha256=%s\n" % wrong,
        encoding="ascii",
    )
    got = bmp.expected_exe_hash(d, "bob-status.exe")
    assert got == wrong
    assert got != from_hash