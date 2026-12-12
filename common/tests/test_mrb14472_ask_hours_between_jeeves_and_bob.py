"""MRB #14472: Ask and Hours sit on Grok Build between Jeeves and Bob in default catalog rows."""
from __future__ import annotations

import models_catalog as mc


def test_default_rows_ask_hours_order_and_cli():
    rows = mc.default_agent_rows()
    names = [r["agent"] for r in rows]
    slice_ = names[names.index("Jeeves") : names.index("Bob") + 1]
    assert slice_ == ["Jeeves", "Ask", "Hours", "Bob"]
    for agent in ("Ask", "Hours"):
        row = next(r for r in rows if r["agent"] == agent)
        assert row["cli"] == "Grok Build"