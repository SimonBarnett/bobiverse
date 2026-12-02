"""FR #11703: update-hover-engine LocalOnly must not run gh subprocess (45s budget)."""

from pathlib import Path

HOVER = Path(__file__).resolve().parents[1] / "tray" / "src" / "Public" / "Get-BobTrayHover.ps1"


def _get_bob_tray_hover_body(body: str) -> str:
    fn = body.index("function Get-BobTrayHover {")
    nxt = body.find("\nfunction ", fn + 10)
    return body[fn : nxt if nxt != -1 else None]


def _get_cursor_pools_body(body: str) -> str:
    fn = body.index("function Get-BobCursorPoolsForTray {")
    nxt = body.find("\nfunction ", fn + 10)
    return body[fn : nxt if nxt != -1 else None]


def test_fr11703_doc_mentions_local_only_gh_budget():
    body = HOVER.read_text(encoding="utf-8-sig")
    doc = body[body.index("function Get-BobTrayHover") : body.index("$skipGitJobs = [bool]$LocalOnly") + 200]
    assert "FR #11703" in doc
    assert "Get-BobGhPostingReadiness" in doc


def test_fr11703_local_only_skips_gh_posting_readiness():
    body = HOVER.read_text(encoding="utf-8-sig")
    fn = _get_bob_tray_hover_body(body)
    anchor = fn.index("$ghLine = $null")
    window = fn[anchor : anchor + 220]
    assert window.index("if (-not $LocalOnly)") < window.index("Get-BobGhPostingReadiness")


def test_fr11703_local_only_skips_moot_roster():
    body = HOVER.read_text(encoding="utf-8-sig")
    fn = _get_bob_tray_hover_body(body)
    anchor = fn.index("$moot = $null")
    window = fn[anchor : anchor + 120]
    assert window.index("if (-not $LocalOnly)") < window.index("Get-BobMootRoster")


def test_fr11703_cursor_pools_receive_local_only_switch():
    body = HOVER.read_text(encoding="utf-8-sig")
    fn = _get_bob_tray_hover_body(body)
    call_at = fn.index("Get-BobCursorPoolsForTray")
    window = fn[max(0, call_at - 400) : call_at + 220]
    assert "if ($LocalOnly)" in window
    assert "hoverPcentRows = @()" in window
    assert "-LocalOnly:$LocalOnly" in window


def test_fr11703_cursor_pools_local_only_skips_digest_pcent_loop():
    body = HOVER.read_text(encoding="utf-8-sig")
    pools = _get_cursor_pools_body(body)
    anchor = pools.index("FR #11703: -LocalOnly engine paint must not fill")
    window = pools[anchor : anchor + 200]
    assert window.index("if (-not $LocalOnly)") < window.index("foreach ($pc in @($PcentRows))")