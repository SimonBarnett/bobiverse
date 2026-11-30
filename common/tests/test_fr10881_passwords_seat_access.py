"""FR #10881: seat preflight for C:\\passwords readability (priority live proofs)."""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import bob_passwords_seat as bps


def test_probe_ok_when_dir_listable(tmp_path: Path) -> None:
    (tmp_path / "placeholder.txt").write_text("not-a-secret", encoding="utf-8")
    report = bps.probe_passwords_dir(tmp_path)
    assert report["ok"] is True
    assert report["list_ok"] is True
    assert report["entry_count"] == 1
    assert report["error"] is None
    assert "FR #10881" in report["fr"]


def test_probe_missing_dir(tmp_path: Path) -> None:
    missing = tmp_path / "nope"
    report = bps.probe_passwords_dir(missing)
    assert report["ok"] is False
    assert report["exists"] is False
    assert report["error"] == "missing"


def test_probe_access_denied_unix_like(tmp_path: Path, monkeypatch) -> None:
    if sys.platform == "win32":
        import pytest

        pytest.skip("chmod 0 not reliable on Windows ACL tests")
    (tmp_path / "x").write_text("x", encoding="utf-8")
    tmp_path.chmod(0)
    report = bps.probe_passwords_dir(tmp_path)
    assert report["exists"] is True
    assert report["ok"] is False
    assert report["error"] == "access_denied"
    tmp_path.chmod(stat.S_IRWXU)


def test_seat_principal_uses_domain_user(monkeypatch) -> None:
    monkeypatch.setenv("USERDOMAIN", "NT AUTHORITY")
    monkeypatch.setenv("USERNAME", "SYSTEM")
    assert bps.seat_principal() == r"NT AUTHORITY\SYSTEM"


def test_main_exit_codes(tmp_path: Path, capsys) -> None:
    (tmp_path / "a").write_text("a", encoding="utf-8")
    assert bps.main(["--dir", str(tmp_path), "--json"]) == 0
    capsys.readouterr()
    assert bps.main(["--dir", str(tmp_path / "missing"), "--json"]) == 1


def test_docs_fr10881_in_fleet_ops() -> None:
    root = Path(__file__).resolve().parents[2]
    skill = root / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "10881" in text
    assert "Assert-BobiversePasswordsSeatAccess" in text