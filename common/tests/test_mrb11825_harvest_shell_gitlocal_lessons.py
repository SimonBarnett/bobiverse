"""MRB #11825: pin ShellRunner + gitlocal allow_peer_ip harvest tips."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

# in_ens_e577ec2d7efa pinned on main via test_mrb11822 (PR #11822).
PINS = (
    (
        "<!-- harvest-tip:intake-in_ens_bc9e3b065f1c -->",
        "Pytest pins in airc/tests prevent ShellRunner.cs returning after OperatorShell merge",
    ),
    (
        "<!-- harvest-tip:intake-in_d7656ef9a45a4476 -->",
        "gate /gitlocal with allow_peer_ip not raw client_address",
    ),
)


def test_mrb11825_harvest_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor, needle in PINS:
        assert text.count(anchor) == 1, anchor
        start = text.index(anchor)
        assert start < eof, anchor
        window = text[start : start + max(400, len(needle) + 64)]
        assert needle in window, (anchor, needle)