"""FR #11576: pytest-gitclaim must pin sticky-max clear regression (MRB #11574)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "pytest-gitclaim.yml"
PIN = (
    "jeeves/tests/test_fr2309_why_empty_sticky_offer.py"
    "::test_fr2309_sticky_max_clears_offer_for_other_seat"
)


def test_fr11576_pytest_gitclaim_pins_sticky_max_clear():
    text = WF.read_text(encoding="utf-8")
    assert PIN in text, f"missing pytest-gitclaim pin: {PIN}"