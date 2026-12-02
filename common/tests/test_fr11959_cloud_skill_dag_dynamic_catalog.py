"""FR #11959: marchhare-cloud2 GetDynamicTools must see skill-dag after cloud seat wiring (FR #11954)."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw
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


def test_fr11959_stale_flat_install_tip_without_join_delay_uses_builtin(tmp_path: Path):
    """marchhare-cloud2 class: old worker_prompt_template.txt must not beat builtin join-delay prose."""
    install = tmp_path / "bob"
    worker = install / "worker"
    scripts = install / "scripts"
    worker.mkdir(parents=True)
    scripts.mkdir(parents=True)
    stale = (
        "You are a NEW Bobiverse worker agent (fresh session - never resume or continue an older one). "
        "Your working folder is @@WORKER_DIR@@. FIRST use the MCP server skill-dag at "
        f"{bw.BOB_SKILL_MCP_URL}. "
        "If GetDynamicTools does not list the skill-dag namespace yet, wait and call GetDynamicTools again "
        "before treating the MCP as down. You are on IRC as @@NICK@@ in #@@MACHINE@@ only."
    )
    (scripts / "worker_prompt_template.txt").write_text(stale, encoding="utf-8")
    home = str(tmp_path / "home")
    prompt = bw.worker_prompt(str(worker), home, "marchhare", "marchhare-cloud2")
    assert "8 seconds" in prompt
    assert "4 times" in prompt
    assert bw.skill_dag_join_delay_prose() in prompt