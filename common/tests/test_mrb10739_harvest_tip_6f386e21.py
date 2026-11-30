"""MRB #10739 pin: AgentIrc MRB cloud dotnet probe harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "AgentIrc MRB on cloud: probe dotnet_sdk.has_dotnet_sdk(8); "
    "if false run AGENTIRC_MRB_PYTEST_FALLBACK not seat dotnet test"
)
TIP = "<!-- harvest-tip:intake-in_6f386e21d054405d -->"


def test_mrb10739_agentirc_mrb_cloud_dotnet_probe_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < text.index(NEEDLE)