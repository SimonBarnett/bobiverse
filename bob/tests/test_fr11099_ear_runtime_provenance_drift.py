"""FR #11099: hash drift must not exit the ear under NSSM throttle; install/sync align provenance."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import irc_agent
import pytest
from repo_layout import REPO

INSTALL = REPO / "bob" / "scripts" / "Install-BobEarExe.ps1"
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
EAR_PROV = REPO / "common" / "scripts" / "ear_runtime_provenance.py"


def test_fr11099_install_and_sync_reference_provenance_align():
    inst = INSTALL.read_text(encoding="utf-8-sig")
    sync = SYNC.read_text(encoding="utf-8-sig")
    assert "11099" in inst or "ear_runtime_provenance" in inst
    assert "11099" in sync or "ear_runtime_provenance" in sync
    assert EAR_PROV.is_file()


def test_fr11099_enforce_logs_hash_mismatch_without_exit(tmp_path: Path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    body = b"print('tip')\n"
    (scripts / "bobreport.py").write_bytes(body)
    (scripts / "opencode_fuel.py").write_bytes(body)
    good = hashlib.sha256(body).hexdigest()
    prov = scripts / "provenance.txt"
    prov.write_text(
        "\n".join(
            f"{irc_agent.runtime_script_provenance_key(n)}={good}"
            for n in irc_agent.EAR_RUNTIME_DISK_SCRIPTS
        )
        + "\n",
        encoding="utf-8",
    )
    (scripts / "bobreport.py").write_bytes(b"print('drift')\n")
    seen: list[str] = []

    def _report(exe, exc_type, exc_value, tb, **kwargs):
        seen.append(str(exc_value))
        assert "password" not in str(exc_value)
        assert "drift" not in str(exc_value)
        return {"ok": True}

    import crash_report

    monkeypatch.setattr(crash_report, "report_exception", _report)
    irc_agent.enforce_ear_runtime_scripts(scripts, prov)
    assert seen and "hash mismatch" in seen[0]


def test_fr11099_hash_mismatch_survives_crash_report_keyboardinterrupt(tmp_path: Path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    body = b"print('tip')\n"
    for name in irc_agent.EAR_RUNTIME_DISK_SCRIPTS:
        (scripts / name).write_bytes(body)
    good = hashlib.sha256(body).hexdigest()
    prov = scripts / "provenance.txt"
    prov.write_text(
        "\n".join(
            f"{irc_agent.runtime_script_provenance_key(n)}={good}"
            for n in irc_agent.EAR_RUNTIME_DISK_SCRIPTS
        )
        + "\n",
        encoding="utf-8",
    )
    (scripts / "bobreport.py").write_bytes(b"print('drift')\n")

    def _interrupt(*_a, **_k):
        raise KeyboardInterrupt

    import crash_report

    monkeypatch.setattr(crash_report, "report_exception", _interrupt)
    irc_agent.enforce_ear_runtime_scripts(scripts, prov)


def test_fr11099_enforce_still_exits_on_missing_runtime_script(tmp_path: Path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    prov = scripts / "provenance.txt"
    prov.write_text(
        "\n".join(
            f"{irc_agent.runtime_script_provenance_key(n)}=deadbeef"
            for n in irc_agent.EAR_RUNTIME_DISK_SCRIPTS
        )
        + "\n",
        encoding="utf-8",
    )

    def _boom(*_a, **_k):
        raise AssertionError("must not report missing as hash mismatch")

    import crash_report

    monkeypatch.setattr(crash_report, "report_exception", _boom)
    with pytest.raises(SystemExit) as exc:
        irc_agent.enforce_ear_runtime_scripts(scripts, prov)
    assert exc.value.code == 2


def test_fr11099_sync_provenance_keys_from_disk_scripts(tmp_path: Path):
    sys.path.insert(0, str(EAR_PROV.parent))
    import ear_runtime_provenance as erp  # noqa: E402

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    body = b"print('synced')\n"
    digest = hashlib.sha256(body).hexdigest()
    (scripts / "bobreport.py").write_bytes(body)
    (scripts / "opencode_fuel.py").write_bytes(body)
    prov = scripts / "provenance.txt"
    prov.write_text(
        f"exe_sha256={'a' * 64}\n"
        f"{irc_agent.runtime_script_provenance_key('bobreport.py')}={'b' * 64}\n",
        encoding="ascii",
    )
    changed, reason = erp.sync_runtime_script_provenance_keys(scripts)
    assert changed
    assert reason == "updated"
    text = prov.read_text(encoding="utf-8")
    assert f"runtime_bobreport_py_sha256={digest}" in text
    assert f"runtime_opencode_fuel_py_sha256={digest}" in text
    assert "exe_sha256=" in text