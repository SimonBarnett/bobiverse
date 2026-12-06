# -*- coding: utf-8 -*-
"""FR #13219: Start-Bob must not bind Test-Path -LiteralPath with an empty path."""

from __future__ import annotations

from pathlib import Path

START_BOB = Path(__file__).resolve().parents[1] / "scripts" / "Start-Bob.ps1"


def test_fr13219_invoke_bob_start_timed_script_skips_empty_filepath():
    text = START_BOB.read_text(encoding="utf-8-sig")
    block = text.split("function Invoke-BobStartTimedScript", 1)[1].split("function ", 1)[0]
    assert "IsNullOrWhiteSpace($FilePath)" in block
    assert block.index("IsNullOrWhiteSpace($FilePath)") < block.index("Test-Path -LiteralPath $FilePath")