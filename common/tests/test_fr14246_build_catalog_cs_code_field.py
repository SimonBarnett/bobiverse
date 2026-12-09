"""FR #14246: BuildCatalog.cs Parse reads JSON code field for list indent."""
from __future__ import annotations

import subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parents[2] / "jeeves" / "service" / "commands" / "build" / "Jeeves.Command.Build.csproj"


def _run_catalog_code_check() -> subprocess.CompletedProcess[str]:
    subprocess.check_call(["dotnet", "build", str(PROJ), "-c", "Release", "-v", "q"])
    return subprocess.run(
        [
            "dotnet",
            "run",
            "--project",
            str(PROJ),
            "-c",
            "Release",
            "--no-build",
            "--",
            "--catalog-code-check",
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_fr14246_parse_reads_code_field_for_list_label():
    proc = _run_catalog_code_check()
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "parse-code-ok" in out
    assert "  1 Fleet root" in out
    assert "    1.1 Jeeves MSI" in out