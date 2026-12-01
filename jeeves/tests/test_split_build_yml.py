"""The builds catalog lists separate Jeeves and webhooks recipes."""
from __future__ import annotations

import json

from repo_layout import ROOT

CATALOG = ROOT / "common" / "defaults" / "builds-catalog.example.json"
JEEVES = ROOT / ".bobiverse" / "build-jeeves.yml"
WEBHOOKS = ROOT / ".bobiverse" / "build-webhooks.yml"


def test_build_endpoint_catalog_splits_jeeves_and_webhooks():
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    ymls = [str(row.get("yml") or "") for row in rows]
    jeeves = [y for y in ymls if y.endswith(".bobiverse/build-jeeves.yml")]
    hooks = [y for y in ymls if y.endswith(".bobiverse/build-webhooks.yml")]
    assert jeeves == ["SimonBarnett/bobiverse:.bobiverse/build-jeeves.yml"]
    assert hooks == ["SimonBarnett/bobiverse:.bobiverse/build-webhooks.yml"]
    chair = JEEVES.read_text(encoding="utf-8")
    site = WEBHOOKS.read_text(encoding="utf-8")
    assert "Build-Jeeves.ps1" in chair
    assert "Pack-BobWebhooksSiteKit.ps1" not in chair
    assert "ergo.exe" not in chair
    assert "Pack-BobWebhooksSiteKit.ps1" in site
    assert "Build-Jeeves.ps1" not in site
