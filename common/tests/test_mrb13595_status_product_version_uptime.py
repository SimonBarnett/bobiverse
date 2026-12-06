"""Hostile pins for PR #13595: running jeeves-service version and uptime= HmMs."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATUS_FACTS = ROOT / "jeeves" / "service" / "Jeeves.Host" / "StatusFacts.cs"
STATUS_CMD = ROOT / "jeeves" / "service" / "commands" / "status" / "Command.cs"


def test_read_version_prefers_running_product_version():
    text = STATUS_FACTS.read_text(encoding="utf-8")
    idx = text.index("public static string ReadVersion()")
    chunk = text[idx : text.index("public static (int Unaccepted", idx)]
    assert "RunningProductVersion()" in chunk
    assert chunk.index("RunningProductVersion()") < chunk.index("JEEVES_VERSION")


def test_running_product_version_targets_jeeves_service_binary():
    text = STATUS_FACTS.read_text(encoding="utf-8")
    assert "jeeves-service" in text
    assert "FileVersionInfo.GetVersionInfo" in text


def test_status_command_emits_formatted_uptime_not_raw_seconds():
    cmd = STATUS_CMD.read_text(encoding="utf-8")
    assert "uptime={FormatAge(api.UptimeSeconds)}" in cmd
    assert "uptime_s=" not in cmd


def test_format_age_hms_shape():
    cmd = STATUS_CMD.read_text(encoding="utf-8")
    assert "internal static string FormatAge(int seconds)" in cmd
    assert '"h "' in cmd or "'h '" in cmd or '+ "h "' in cmd