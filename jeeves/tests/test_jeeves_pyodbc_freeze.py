"""Frozen jeeves.exe must name pyodbc so /gitlocal can open MSSQL."""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_freeze_requirements_include_pyodbc():
    text = (REPO / "common" / "requirements-freeze.txt").read_text(encoding="utf-8")
    assert "pyodbc" in text


def test_build_jeeves_collects_pyodbc():
    text = (REPO / "jeeves" / "scripts" / "Build-Jeeves.ps1").read_text(encoding="utf-8")
    assert "'pyodbc'" in text
    assert "--collect-all', 'pyodbc'" in text or '--collect-all", "pyodbc"' in text
    assert "assert_jeeves_pyodbc_embed.py" in text
