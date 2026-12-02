"""FR #11703: update-hover-engine LocalOnly must not run gh subprocess (45s budget)."""

from pathlib import Path

HOVER = Path(__file__).resolve().parents[1] / "tray" / "src" / "Public" / "Get-BobTrayHover.ps1"


def _get_bob_tray_hover_body(body: str) -> str:
    fn = body.index("function Get-BobTrayHover {")
    nxt = body.find("\nfunction ", fn + 10)
    return body[fn:nxt if nxt != -1 else None]


def test_fr11703_doc_mentions_local_only_gh_budget():
    body = HOVER.read_text(encoding="utf-8-sig")
    doc = body[body.index("function Get-BobTrayHover") : body.index("$skipGitJobs = [bool]$LocalOnly") + 200]
    assert "FR #11703" in doc
    assert "Get-BobGhPostingReadiness" in doc


def test_fr11703_local_only_skips_gh_posting_readiness():
    body = HOVER.read_text(encoding="utf-8-sig")
    fn = _get_bob_tray_hover_body(body)
    gh_at = fn.index("try { $ghPosting = Get-BobGhPostingReadiness")
    window = fn[max(0, gh_at - 120) : gh_at + 20]
    assert "if (-not $LocalOnly)" in window


def test_fr11703_local_only_skips_moot_roster():
    body = HOVER.read_text(encoding="utf-8-sig")
    fn = _get_bob_tray_hover_body(body)
    moot_at = fn.index("try { $moot = Get-BobMootRoster")
    window = fn[max(0, moot_at - 80) : moot_at + 10]
    assert "if (-not $LocalOnly)" in window


def test_fr11703_cursor_pools_receive_local_only_switch():
    body = HOVER.read_text(encoding="utf-8-sig")
    assert "Get-BobCursorPoolsForTray" in body
    assert "-LocalOnly:$LocalOnly" in body