"""FR #12027 / #12270: vendored JeevesAgent must ship jeeves-mcp >= v1.0.1 (bob-mcp + soft doctor)."""

from __future__ import annotations

# bob-mcp.ntsa.uk default URL and non-fatal bob doctor landed after v1.0.0.
JEEVES_AGENT_MIN_RELEASE_TAG = "v1.0.1"
# Sync-BobiverseFromRepo calls this when install vendor tag is older (FR #12270).
JEEVES_AGENT_SYNC_REFRESH_FN = "Update-BobiverseJeevesAgentVendorIfStaleFr12270"

# Pytest pins on SimonBarnett/jeeves-mcp that prove launcher MCP behaviour (no seat dotnet).
JEEVES_MCP_LAUNCHER_MCP_PINS: tuple[str, ...] = (
    "tests/test_mrb62_hostile_launcher_bob_mcp_alignment.py",
)