"""FR #14092: GitHub release download URLs need the v in the tag."""
from __future__ import annotations

from repo_layout import ROOT


def test_fr14092_resolve_release_tag_prepends_v_for_semver():
    text = (ROOT / "common" / "scripts" / "Bobiverse-FetchHelpers.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "FR #14092" in text
    assert "bare semver tags" in text
    assert "'v' + $tagNorm" in text or '"v" + $tagNorm' in text


def test_fr14092_save_release_verified_builds_download_url_with_v_norm():
    text = (ROOT / "common" / "scripts" / "Bobiverse-FetchHelpers.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "Resolve-BobiverseGhReleaseTag" in text
    assert 'releases/download/$tagNorm' in text