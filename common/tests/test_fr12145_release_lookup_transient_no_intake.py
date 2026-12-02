"""FR #12145: release-lookup-failed kind=rate-limited must not file FR #5279 intake.

MarchHare product=bob filed via-intake #12145 on 403 Forbidden while the updater
already classified kind=rate-limited; transient API limits should not open issues.
"""
from __future__ import annotations

from repo_layout import ROOT

UPD = ROOT / "common/scripts/Update-BobiverseService.ps1"
COMMON = ROOT / "common/scripts/Bobiverse-Common.ps1"
SKILL = ROOT / "airc/.grok/skills/bobiverse-airc-troubleshooting/SKILL.md"
FAIL_INTAKE = ROOT / "airc/scripts/airc_fail_intake.py"


def test_fr12145_transient_release_lookup_skips_intake():
    t = UPD.read_text(encoding="utf-8")
    assert not UPD.read_bytes().startswith(b"\xef\xbb\xbf")
    assert "FR #12145" in t
    block_start = t.index("try { $rel = Get-LatestRelease } catch {")
    block = t[block_start : block_start + 1200]
    assert "intake=skipped-transient" in block
    assert "rate-limited" in block and "offline-or-error" in block
    # Permanent failures still file intake.
    after = block[block.index("intake=skipped-transient") :]
    assert "Write-CheckFailIntake -Result 'release-lookup-failed'" in after


def test_fr12145_update_fail_title_uses_product_not_airc():
    ps1 = COMMON.read_text(encoding="utf-8")
    py = FAIL_INTAKE.read_text(encoding="utf-8")
    assert not COMMON.read_bytes().startswith(b"\xef\xbb\xbf")
    assert '"{0} UPDATE fail {1}" -f $Product, $Result' in ps1
    assert 'f"{_sanitize(product)} UPDATE fail {res}"' in py
    assert "airc UPDATE fail" not in ps1
    assert 'f"airc UPDATE fail' not in py


def test_fr12145_docs_name_transient_skip():
    skill = SKILL.read_text(encoding="utf-8")
    assert "12145" in skill
    assert "skipped-transient" in skill or "do **not** file" in skill


def test_fr12145_permanent_kinds_not_in_transient_skip():
    """http-N and no-matching-release must still open FR #5279 intake (else branch)."""
    t = UPD.read_text(encoding="utf-8")
    block_start = t.index("try { $rel = Get-LatestRelease } catch {")
    block = t[block_start : block_start + 1200]
    skip_if = block[block.index("FR #12145") : block.index("} else {")]
    assert "no-matching-release" not in skip_if
    assert "http-" not in skip_if