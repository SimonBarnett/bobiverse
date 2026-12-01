"""FR #11435 dual-path doc superseded: FR #11492 / MRB #11443 single POST /bob/v1/git."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEBHOOKS = ROOT / "jeeves" / "docs" / "webhooks.md"


def test_fr11435_dual_path_paragraph_removed_after_single_path_merge():
    doc = WEBHOOKS.read_text(encoding="utf-8")
    assert "`/bob/v1/github`" not in doc