"""FR #14461: job-mrb Models MCP MOVED bullet cites weights_add_mcp handle_request pin."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"

TIP_MODELS = "<!-- harvest-tip:intake-in_ens_471293603943 MOVED from harvest PR #14284 -->"


def test_fr14461_models_mcp_bullet_cites_weights_add_mcp_before_fr14274_shard():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP_MODELS) == 1
    start = text.index(TIP_MODELS)
    window = text[start : start + 700]
    assert "test_weights_add_mcp" in window
    assert "test_put_get_keeps_extra_mcp_id" in window
    assert "handle_request" in window
    assert "test_fr14274_models_mcp_catalog" in window
    assert "FR #14461" in window or "PR #14457" in window
    assert "Do not park under" in window