"""MRB #10877: pin priority-mcp PIN follow-on harvest lesson (sdk_exec wiring)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "harvest-tip:intake-in_ens_f3a415262ab5"
PRIOR = "harvest-tip:intake-in_438317873982489c"
NEEDLE = (
    "After #10026 PIN lands, wire sdk_exec to launch_priority_mcp_wcf_cli; "
    "legacy suites need AIRC_PRIORITY_PREPARE_LEGACY=1 and WCF prepare tests "
    "need AIRC_PRIORITY_WCF_PREPARE=1."
)


def test_mrb10877_hostile_priority_mcp_sdk_exec_lesson():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(INTAKE) == 1
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(PRIOR) < text.index(INTAKE) < text.index(NEEDLE) < eof