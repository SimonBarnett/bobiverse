"""MRB #10858: dedupe bundled ens_566684 in #10850 must leave exactly one startworker purge tip."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE_ENS = "harvest-tip:intake-in_ens_566684a7e482"
INTAKE_FOLD = "harvest-tip:intake-in_0cb058627a80442f"
NEEDLE = (
    "Invoke-BobTrayStartWorkerQueue: purge stale kind=auto/empty-/undercap- reqs at tick start; "
    "intake only on direct Start-BobTrayWorkerExe/recycle refuse."
)
FOLD = (
    "exception_log_fields(exc) lesson belongs in harvest; "
    "fold main when intake bundles a bullet already merged"
)


def test_mrb10858_single_startworker_purge_tip_utf8():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(INTAKE_ENS) == 1
    assert NEEDLE in text
    assert INTAKE_FOLD in text
    assert FOLD in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(INTAKE_ENS) < text.index(INTAKE_FOLD) < eof