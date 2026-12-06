"""MRB #13649: seat children inherit writable bobiverse clone pin (FR #13581)."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw


def test_seat_env_extra_primes_bobiverse_clone_no_provision(monkeypatch, tmp_path: Path):
    seen: list[tuple[object, bool]] = []

    def fake_prime(env, install_root, *, provision=True, run=None):
        seen.append((install_root, provision))

    monkeypatch.setattr(
        "repo_clone_store.prime_bobiverse_repo_clone_env",
        fake_prime,
        raising=False,
    )
    import repo_clone_store as rcs

    monkeypatch.setattr(rcs, "prime_bobiverse_repo_clone_env", fake_prime)

    monkeypatch.setattr(bw, "resolve_install_root", lambda: tmp_path / "bob")
    bw.seat_env_extra(tmp_path / "run", "redqueen", "redqueen-cursor2")
    assert seen
    assert seen[0][1] is False


def test_seat_env_extra_source_mentions_bob_repo_clone_env():
    src = Path(bw.__file__).read_text(encoding="utf-8")
    chunk = src[src.index("def seat_env_extra(") : src.find("def ", src.index("def seat_env_extra(") + 1)]
    assert "prime_bobiverse_repo_clone_env" in chunk
    assert "provision=False" in chunk


def test_job_prompt_mentions_repo_clone_for_worktree_add(tmp_path: Path):
    text = Path(bw.__file__).read_text(encoding="utf-8")
    assert "BOB_REPO_CLONE_bobiverse" in text
    assert "FR #13581" in text
    tpl = (
        Path(bw.__file__).resolve().parent / "worker_prompt_template.txt"
    ).read_text(encoding="utf-8")
    assert "BOB_REPO_CLONE_bobiverse" in tpl