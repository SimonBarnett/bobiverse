# -*- coding: utf-8 -*-
"""FR #14734: IIS rewrite ^bob/v1/airc to bobcallback on 127.0.0.1:7700."""
from __future__ import annotations

import re

from repo_layout import REPO

INSTALL = REPO / "jeeves" / "scripts" / "Install-BobWebhooks.ps1"
BACKEND_PORT = "7700"


def _airc_rule_blocks(text: str) -> list[str]:
    return re.findall(
        r'<rule\s+name="BobAircWebhook"[^>]*>.*?</rule>',
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )


def test_fr14734_airc_iis_rewrite_rule_reaches_port_7700():
    """Public /bob/v1/airc/* must rewrite to bobcallback, not static www."""
    text = INSTALL.read_text(encoding="utf-8-sig")
    assert not INSTALL.read_bytes().startswith(b"\xef\xbb\xbf")
    assert "FR #14734" in text
    assert "'BobAircWebhook'" in text
    assert "^bob/v1/airc" in text

    blocks = _airc_rule_blocks(text)
    assert len(blocks) >= 2, "fresh template and Get-BobOwnedRuleXml repair path both need BobAircWebhook"

    for block in blocks:
        assert re.search(r'match url="\^bob/v1/airc\(\.\*\)"', block, re.IGNORECASE)
        assert 'type="Rewrite"' in block
        assert "/bob/v1/airc{R:1}" in block

    # Owning list + PS $rules table must pin backend :7700 path shape.
    assert "$Backend/bob/v1/airc" in text
    assert "$BackendUrl/bob/v1/airc{R:1}" in text
    assert BACKEND_PORT in text
    assert "BobAircWebhook" in text
    for kind in ("procedure", "form", "interface", "report"):
        assert f"/bob/v1/airc/{kind}" not in text or "bob/v1/airc(.*)" in text