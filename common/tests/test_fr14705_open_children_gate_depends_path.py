"""FR #14705: open_children_gate must not bare-import monitor depends_on."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "scripts" / "open_children_gate.py"


def test_fr14705_open_children_gate_source_uses_path_loader():
    src = GATE.read_text(encoding="utf-8")
    assert "from depends_on import parse_depends_on" not in src
    assert "from fr_digest_auto_close import parse_depends_on" in src


def test_fr14705_open_children_gate_import_under_monitor_shadow(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monitor = root / "jeeves" / "tools" / "monitor"
    monkeypatch.syspath_prepend(str(monitor))
    sys.modules.pop("depends_on", None)
    import depends_on as shadowed  # noqa: F401

    assert not hasattr(shadowed, "parse_depends_on")
    name = "open_children_gate_fr14705_reload"
    sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(name, GATE)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.parse_depends_on("Depends-on: #1", repo="SimonBarnett/bobiverse") == (
        ("SimonBarnett/bobiverse", 1),
    )