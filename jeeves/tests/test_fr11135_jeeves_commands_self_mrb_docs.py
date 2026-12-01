"""FR #11135: jeeves-commands Self-MRB bullet matches FR #10999 (worker skill, not chair gate)."""
from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "jeeves-commands.md"


def _self_mrb_bullet() -> str:
    text = DOC.read_bytes()
    assert text[:3] != b"\xef\xbb\xbf"
    body = text.decode("utf-8")
    start = body.index("* **Self-MRB")
    end = body.index("\n* **", start + 1)
    return body[start:end]


def test_fr11135_self_mrb_bullet_matches_fr10999_worker_boundary():
    bullet = _self_mrb_bullet()
    assert "FR #10999" in bullet
    assert "bobiverse-bob-job-mrb" in bullet
    low = bullet.lower()
    assert "informational" in low
    assert "giv" in low and "up" in low  # GIVEUP
    assert "worker" in low


def test_fr11135_self_mrb_bullet_no_stale_chair_sibling_gates():
    bullet = _self_mrb_bullet()
    low = bullet.lower()
    assert "same-machine siblings are blocked" not in low
    assert "exact author" not in low or "chair" in low  # no bare "Exact author/FIX seats never"
    assert "never self-mrb" not in low.replace("worker", "")
    assert "machine-id sibling block" not in low


def test_fr11135_mrb_pull_url_no_stale_self_mrb_tail():
    text = DOC.read_text(encoding="utf-8")
    assert "Author-seat / same-machine self-MRB blocking is unchanged" not in text