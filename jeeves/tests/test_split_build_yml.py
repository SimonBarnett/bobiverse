"""Webhooks and Jeeves use different build recipes."""
from __future__ import annotations

import json

from repo_layout import ROOT

CATALOG = ROOT / "common" / "defaults" / "builds-catalog.example.json"
WEBHOOKS = ROOT / ".bobiverse" / "build-webhooks.yml"
CHAIR_WF = ROOT / ".github" / "workflows" / "build-jeeves.yml"
HOOKS_WF = ROOT / ".github" / "workflows" / "build-jeeves-webhooks.yml"


def test_webhooks_catalog_is_not_the_jeeves_workflow():
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    hooks = [r for r in rows if str(r.get("yml") or "").endswith(".bobiverse/build-webhooks.yml")]
    assert len(hooks) == 1
    assert hooks[0]["install"] == "flamingo"
    assert not (ROOT / ".bobiverse" / "build-jeeves.yml").exists()
    site = WEBHOOKS.read_text(encoding="utf-8")
    assert "Pack-BobWebhooksSiteKit.ps1" in site
    assert "Build-Jeeves.ps1" not in site
    assert "name: build-jeeves-webhooks" in HOOKS_WF.read_text(encoding="utf-8")
    assert "name: build-jeeves\n" in CHAIR_WF.read_text(encoding="utf-8")
