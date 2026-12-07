"""MRB #13856: contiguous regex needles for Cloud MRB harvest routing (FR #13853)."""
from __future__ import annotations

from pathlib import Path

import intake


def test_mrb13856_cloud_mrb_needles_live_in_mrb_playbook_re_block():
    src = Path(intake.__file__).read_text(encoding="utf-8")
    start = src.index("_MRB_SKILL_PLAYBOOK_RE")
    end = src.index("\n\n", start)
    block = src[start:end]
    assert r"\bcloud\s+mrb\b" in block
    assert "prime_cloud_seat_config" in block
    assert "rebind_clone_after_install_fetch_failure" in block