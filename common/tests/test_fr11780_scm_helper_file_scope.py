"""FR #11780: SCM helper must be dot-sourced in file scope, not only inside a function."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_scm_helper_loaded_at_file_scope():
    text = (ROOT / "common" / "scripts" / "Register-BobiverseNativeOwnProcessService.ps1").read_text(
        encoding="utf-8-sig"
    )
    marker = "if ($MyInvocation.InvocationName -eq '.')"
    load = ". $scmPath"
    assert marker in text
    assert load in text
    # The file-scope load sits before the self-test early return.
    assert text.index(marker) < text.index("if ($SelfTest)")
    assert text.index(load) < text.index("if ($SelfTest)")
