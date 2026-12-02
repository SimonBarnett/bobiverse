"""FR #11959: marchhare-cloud2 GetDynamicTools must see skill-dag after cloud seat wiring (FR #11954)."""
from __future__ import annotations

import ear_cloud_workers as ecw


def test_fr11959_intake_title_class_matches_join_delay_and_start_config():
    """Intake #11959 / #11895: missing skill-dag namespace on cloud Cursor — same fix as #11954."""
    prompt = ecw.job_prompt(
        "marchhare-cloud2: FR SimonBarnett/bobiverse#11959",
        "FR",
        "SimonBarnett/bobiverse",
        "11959",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud2\outbox.txt",
        "marchhare-cloud2",
    )
    assert "8 seconds" in prompt
    assert "4 times" in prompt
    assert ecw.DAG_MCP_URL == "https://bob-mcp.ntsa.uk/mcp"
    doc = ecw.cloud_seat_start_config_document()
    assert doc["mcpServers"][0] == {"name": "skill-dag", "url": ecw.DAG_MCP_URL}