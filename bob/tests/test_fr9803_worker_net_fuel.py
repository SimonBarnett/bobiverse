"""FR #9803: .NET fuel cache + bounded provider reads source pins."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

DOTNET = ROOT / "bob" / "worker" / "dotnet"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr9803_fuel_modules_exist():
    for name in (
        "FuelService.cs",
        "FuelCache.cs",
        "FuelParse.cs",
        "FuelRules.cs",
        "AgentSelector.cs",
        "PowerShellFuelRunner.cs",
    ):
        p = DOTNET / name
        assert p.is_file(), f"missing {p.relative_to(ROOT)}"


def test_fr9803_bounded_parallel_and_cache_constants():
    svc = _t(DOTNET / "FuelService.cs")
    cache = _t(DOTNET / "FuelCache.cs")
    assert "Task.WhenAll" in svc
    assert "PerProviderSeconds" in svc
    assert "8.0" in svc
    assert "agent-list-fuel.json" in cache
    assert "45" in cache or "MaxAgeSeconds" in cache
    assert "65536" in cache or "MaxBytes" in cache


def test_fr9803_selection_order_grok_cursor_opencode():
    sel = _t(DOTNET / "AgentSelector.cs")
    assert "grok" in sel
    assert "cursor" in sel
    assert "opencode" in sel
    assert "SelectAutomatic" in sel


def test_fr9803_docs_mention_fuel_phase():
    assert DOCS.is_file()
    text = _t(DOCS)
    assert "9803" in text or "fuel" in text.lower()