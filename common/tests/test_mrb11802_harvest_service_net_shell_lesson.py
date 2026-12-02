"""MRB #11802: pin service-net ShellVerb smoke harvest tip (intake in_ens_f9d6a3e674b1)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_f9d6a3e674b1 -->"
NEEDLE = (
    "When service-net ShellVerb is smoke-only, port airc_console parse_shell_request + "
    "run_shell_request before declaring .NET console parity"
)


def test_mrb11802_service_net_shell_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + max(360, len(NEEDLE) + 48)]
    assert NEEDLE in window