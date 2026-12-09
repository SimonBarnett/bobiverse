"""FR #14058: pytest temp install roots must not trip install_provenance_lag."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import install_provenance_lag as ipl  # noqa: E402


def test_ephemeral_install_root_soft_ok(tmp_path: Path, monkeypatch):
    root = (
        tmp_path
        / "pytest-of-runneradmin"
        / "pytest-0"
        / "test_fr10552_manifest_ear_drif0"
        / "bob"
    )
    (root / "worker" / "bob-worker.exe").parent.mkdir(parents=True)
    (root / "worker" / "bob-worker.exe").write_bytes(b"MZ")
    (root / "scripts").mkdir()
    ear = "b440803bdeadbeef00000000000000000000000"
    stale = "531ceb2212345678901234567890123456789ab"
    (root / "scripts" / "provenance.txt").write_text(
        f"source_commit={ear}\n", encoding="ascii"
    )
    (root / "MANIFEST.json").write_text(
        json.dumps({"source_commit": stale}), encoding="utf-8"
    )
    (root / "provenance.txt").write_text(
        f"source_commit={stale}\n", encoding="ascii"
    )
    monkeypatch.delenv("JEEVES_INSTALL_PROVENANCE_LAG_FIXTURE", raising=False)
    monkeypatch.delenv("BOB_INSTALL_PROVENANCE_ALLOW_EPHEMERAL", raising=False)
    monkeypatch.setenv("BOB_INSTALL_ROOT", str(root))
    monkeypatch.setenv("JEEVES_INSTALL_ROOT", str(tmp_path / "nojeeves"))
    monkeypatch.setenv("BOB_INSTALL_PROVENANCE_SKIP_FETCH", "1")
    payload, code = ipl.check(None)
    assert code == 0
    assert payload.get("soft_ok") is True
    assert payload.get("reason") == "ephemeral_install_root"


def test_file_install_skips_ephemeral_root(monkeypatch):
    monkeypatch.setattr(ipl, "intake_cooldown_ok", lambda *a, **k: True)
    out = ipl.file_install_provenance_lag_issue(
        "runnervmadfh8",
        product="bob",
        behind_n=1,
        threshold=50,
        fingerprint="install_manifest_ear_drift:runnervmadfh8",
        driver="bob:manifest_ear_drift",
        sources=[
            {
                "product": "bob",
                "root": r"C:\Users\runneradmin\AppData\Local\Temp\pytest-of-runneradmin\pytest-0\bob",
            }
        ],
    )
    assert out.get("skipped") == "ephemeral_install_root"