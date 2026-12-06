"""Hostile pins for merged PR #13399 / FR #13344 Jeeves !status command."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATUS_DIR = ROOT / "jeeves" / "service" / "commands" / "status"


def _read(name: str) -> str:
    return (STATUS_DIR / name).read_text(encoding="utf-8")


def test_status_command_no_separate_stuck_part():
    assert not (ROOT / "jeeves" / "service" / "commands" / "stuck").exists()
    cmd = _read("Command.cs")
    assert 'Name => "status"' in cmd
    assert "StuckLines" in cmd
    assert "stuck: (none)" in cmd or 'stuck: "' in cmd


def test_status_command_format_age_and_next_line_wiring():
    cmd = _read("Command.cs")
    assert "FormatAge" in cmd
    assert "NextLine" in cmd
    assert "api.Queue.Pending" in cmd or "Pending is" in cmd
    assert "NextJob.Describe" in cmd


def test_status_mef_export_and_ci_scoped():
    cmd = _read("Command.cs")
    assert "[Export(typeof(IJeevesCommand))]" in cmd
    wf = (ROOT / ".github" / "workflows" / "build-jeeves-cmd-status.yml").read_text(
        encoding="utf-8"
    )
    assert "jeeves/service/commands/status/tests" in wf
    assert "commands/stuck" not in wf