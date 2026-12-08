"""MRB #14083 hostile: FR #14073 reconcile playbook stays contiguous in bob-ear.md."""
from pathlib import Path

from repo_layout import REPO

DOC = REPO / "bob" / "docs" / "bob-ear.md"


def test_mrb14083_fr14073_monitor_only_seat_phrase():
    text = DOC.read_text(encoding="utf-8")
    assert "FR #14073" in text
    window = text[text.index("FR #14073") : text.index("FR #14073") + 800]
    assert "Sync-BobInstallRootIdentityFromEar.ps1" in window
    assert "not from a monitor-only seat" in window
    assert "auto-hotpatch hook" in window