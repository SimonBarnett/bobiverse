"""FR #13120: ircbob_ear prints one JSON line through the monitor emitter."""
from __future__ import annotations

from repo_layout import REPO


def test_fr13120_ircbob_main_emits_one_json_line():
    ear = (REPO / "jeeves" / "tools" / "monitor" / "ircbob_ear.py").read_text(encoding="utf-8")
    common = (REPO / "jeeves" / "tools" / "monitor" / "_common.py").read_text(encoding="utf-8")
    assert "def main" in ear
    assert "return run_check(" in ear
    assert "json.dumps(payload" in common
    assert 'sys.stdout.write(json.dumps(payload, separators=(",", ":"), sort_keys=True) + "\\n")' in common
