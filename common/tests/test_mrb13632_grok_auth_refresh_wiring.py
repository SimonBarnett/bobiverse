"""MRB #13632: FR #13422 OAuth refresh must publish via DACL-preserving helper."""

from __future__ import annotations

from pathlib import Path


def _bobreport_src() -> str:
    root = Path(__file__).resolve().parents[2]
    return (root / "common" / "scripts" / "bobreport.py").read_text(encoding="utf-8")


def test_mrb13632_atomic_write_calls_dacl_preserving_replace():
    src = _bobreport_src()
    start = src.index("def _atomic_write_grok_auth_json")
    end = src.find("\ndef ", start + 1)
    block = src[start:end] if end != -1 else src[start:]
    assert "_replace_preserving_destination_dacl(tmp, path)" in block
    assert "_replace_with_retry(tmp, path)" not in block


def test_mrb13632_windows_publish_uses_copyfile_not_replace_on_existing():
    src = _bobreport_src()
    start = src.index("def _replace_preserving_destination_dacl")
    end = src.find("\ndef _replace_with_retry", start)
    block = src[start:end]
    assert "shutil.copyfile(src, dst)" in block
    assert 'if os.name == "nt" and dst.is_file()' in block


def test_mrb13632_seat_provision_windows_copy_not_link():
    root = Path(__file__).resolve().parents[2]
    src = (root / "bob" / "scripts" / "skill_dag_bound.py").read_text(encoding="utf-8")
    start = src.index("def provision_seat_grok_auth")
    end = src.find("\ndef _try_auth_lock", start)
    block = src[start:end]
    assert "FR #13422" in block
    assert 'if os.name == "nt":' in block
    assert "shutil.copy2(src, dest)" in block
    assert 'result["method"] = "copy"' in block