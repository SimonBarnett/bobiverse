"""MRB #13904 hostile pins: roster engine refuses unregister on core #wonderland (FR #13898)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

ROSTER = ROOT / "jeeves" / "service" / "engines" / "roster" / "RosterEngine.cs"
PROGRAM = ROOT / "jeeves" / "service" / "engines" / "roster" / "Program.cs"
ROSTER_TEST = ROOT / "jeeves" / "service" / "engines" / "roster" / "tests" / "test_roster.py"


def test_mrb13904_core_unregister_channels_include_wonderland():
    src = ROSTER.read_text(encoding="utf-8")
    assert "CoreUnregisterChannels" in src
    assert '"#bobiverse"' in src
    assert '"#wonderland"' in src
    unreg = src[src.find("public string Unregister") : src.find("public bool IsOpped")]
    assert "CoreUnregisterChannels.Contains(chan)" in unreg
    assert 'chan.Equals("#bobiverse"' not in unreg


def test_mrb13904_self_check_exercises_wonderland_refusal():
    prog = PROGRAM.read_text(encoding="utf-8")
    t = ROSTER_TEST.read_text(encoding="utf-8")
    assert 'Unregister("wonderland"' in prog
    assert "unregister: refused core #wonderland" in t
    raw = ROSTER.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")