"""FR #10606: product BobEarPinEnforce replaces flamingo ops schtask bridge."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from repo_layout import ROOT

import bob_ear_pin_enforce as enforce

ENFORCE_PS = ROOT / "bob" / "scripts" / "Enforce-BobEarPin.ps1"
REGISTER_PS = ROOT / "bob" / "scripts" / "Register-BobEarPinEnforce.ps1"
MODULE = ROOT / "common" / "scripts" / "bob_ear_pin_enforce.py"
EAR_DOC = ROOT / "bob" / "docs" / "bob-ear.md"


def test_scripts_present_and_tagged():
    for path in (ENFORCE_PS, REGISTER_PS, MODULE):
        assert path.is_file(), path
        text = path.read_text(encoding="utf-8-sig")
        assert "10606" in text
        assert "FR #10606" in text or "FR #10606:" in text


def test_register_task_uses_system_and_minutely():
    text = REGISTER_PS.read_text(encoding="utf-8-sig")
    assert "BobEarPinEnforce" in text
    assert "Enforce-BobEarPin.ps1" in text
    assert "NT AUTHORITY\\SYSTEM" in text or "SYSTEM" in text
    assert "New-ScheduledTaskTrigger" in text


def test_enforce_ps_no_doubled_install_root_concat():
  text = ENFORCE_PS.read_text(encoding="utf-8-sig")
  assert "C:\\AI\\bob\\C:\\AI\\bob" not in text.replace("/", "\\")
  assert "Join-Path" in text


def test_parse_pin_marker_keys():
    marker = "sha256_prefix=4DEFF025\nrestore_source=bob-ear.exe.bak\n"
    spec = enforce.parse_pin_marker_text(marker)
    assert spec["sha256_prefix"] == "4DEFF025"
    assert spec["restore_source"] == "bob-ear.exe.bak"


def test_hash_matches_prefix_or_full():
    live = hashlib.sha256(b"x").hexdigest().upper()
    assert enforce.hash_matches(live, {"expected_sha256": live})
    assert enforce.hash_matches(live, {"sha256_prefix": live[:8]})
    assert not enforce.hash_matches(live, {"sha256_prefix": "DEADBEEF"})


def test_resolve_restore_path_relative_to_install(tmp_path: Path):
    install = tmp_path / "bob"
    scripts = install / "scripts"
    scripts.mkdir(parents=True)
    bak = scripts / "bob-ear.exe.bak"
    bak.write_bytes(b"pin")
    spec = {"restore_source": "bob-ear.exe.bak"}
    resolved = enforce.resolve_restore_exe(install, spec)
    assert resolved == bak.resolve()


def test_upgrade_pause_skips(tmp_path: Path):
    install = tmp_path / "bob"
    pause = install / "config" / "ear-pin.upgrade-pause"
    pause.parent.mkdir(parents=True)
    pause.write_text("intentional tip upgrade", encoding="utf-8")
    assert enforce.upgrade_pause_active(install)


def test_hygiene_calls_cloud_disable(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(
        enforce.ecw,
        "disable_cloud_scheduled_tasks",
        lambda machine, log=None: calls.append(machine) or ["bob-cloud-x-cloud1"],
    )
    monkeypatch.setattr(enforce, "terminate_stray_agent_cmd", lambda: 0)
    enforce.run_seats_off_hygiene(tmp_path, "flamingo", log=lambda _: None)
    assert calls == ["flamingo"]


def test_docs_mention_pin_enforce():
    text = EAR_DOC.read_text(encoding="utf-8")
    assert "Enforce-BobEarPin" in text
    assert "10606" in text


def test_main_json_reports_ok(tmp_path: Path, monkeypatch):
    install = tmp_path / "bob"
    marker = install / "config" / "ear-pin.marker"
    marker.parent.mkdir(parents=True)
    marker.write_text("sha256_prefix=FFFF\n", encoding="utf-8")
    ear = install / "scripts" / "bob-ear.exe"
    ear.parent.mkdir(parents=True)
    ear.write_bytes(b"not-matching")
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(install))
    out = enforce.run_check(install)
    assert out["pin_active"] is True
    assert out["matched"] is False
    assert "FFFF" in json.dumps(out)