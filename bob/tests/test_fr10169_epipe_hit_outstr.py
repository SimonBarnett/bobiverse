"""FR #10169: epipeHit must not strcat stderr/stdout (op_Addition on some types)."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw


def test_fr10169_epipe_hit_uses_outstr_not_stderr_plus(tmp_path: Path):
    spec = bw.build_launch(
        "opencode",
        "agent",
        str(tmp_path / "cwd"),
        "hello",
        str(tmp_path / "opencode.exe"),
        tmp_path / "run",
        None,
    )
    ps1 = next(v for k, v in spec.files.items() if str(k).endswith("launch-opencode.ps1"))
    assert "$epipeHit" in ps1
    assert "[string]$stderr + [Environment]::NewLine + [string]$stdout) -match 'EPIPE" not in ps1
    assert "$outStr -match '(?i)EPIPE|broken pipe'" in ps1


def test_fr10169_external_directory_match_uses_outstr(tmp_path: Path):
    spec = bw.build_launch(
        "opencode",
        "agent",
        str(tmp_path / "cwd"),
        "hello",
        str(tmp_path / "opencode.exe"),
        tmp_path / "run",
        None,
    )
    ps1 = next(v for k, v in spec.files.items() if str(k).endswith("launch-opencode.ps1"))
    assert "($stderr + [Environment]::NewLine + $stdout) -match '(?i)permission requested:" not in ps1
    assert "$outStr -match '(?i)permission requested:" in ps1