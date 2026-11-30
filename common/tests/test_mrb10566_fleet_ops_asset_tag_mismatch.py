"""MRB #10566 MOVED pin: asset-tag-mismatch belongs in fleet-ops, not harvest."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "When the Latest release tag is vX.Y.Z but the asset is product-N.N.N.msi with a different N, "
    "Update-BobiverseService logs asset-tag-mismatch and will not Apply. "
    "Verify the published .sha256 and install that MSI; do not wait on Check."
)
TIP = "<!-- harvest-tip:intake-in_8a58bb5bb3f84749 -->"


def test_mrb10566_asset_tag_mismatch_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    assert "asset-tag-mismatch" in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof