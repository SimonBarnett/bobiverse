"""MRB #11203: PowerShell -match needles pinned with literal in, not Python re [^)]."""
from __future__ import annotations

from repo_layout import ROOT

MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
FR11051 = ROOT / "common" / "tests" / "test_fr11051_airc_hide_system_status_guard.py"


def test_mrb11203_job_mrb_skill_playbook_contiguous():
    raw = MRB_SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8")
    assert "PowerShell -match hostile pins (MRB #11170 / harvest tip #11203 MOVED)" in t
    assert 'not Python `re.search(r"\\(D;;[^)]*;;;BA\\)")`' in t


def test_mrb11203_harvest_skill_no_duplicate_playbook():
    harvest = (ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "harvest-tip:intake-in_c165dcd1a7a04446" not in harvest


def test_mrb11203_fr11051_pins_ps_match_literals_not_re_search():
    raw = FR11051.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8")
    assert "re.search" not in t
    assert r"\(D;;[^)]*;;;BA\)" in t
    assert r"\(D;;[^)]*;;;SU\)" in t
    assert r"\(D;;[^)]*LC[^)]*;;;SY\)" in t