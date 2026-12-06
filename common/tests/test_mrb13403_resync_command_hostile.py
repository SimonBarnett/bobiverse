"""MRB #13403: hostile pins for jeeves/service/commands/resync Command.cs wiring."""
from pathlib import Path

CMD = (
    Path(__file__).resolve().parents[2]
    / "jeeves"
    / "service"
    / "commands"
    / "resync"
    / "Command.cs"
)


def test_mrb13403_resync_command_wires_roster_not_chanserv():
    text = CMD.read_text(encoding="utf-8")
    refresh = text.index("api.Roster.Refresh()")
    replan = text.index("api.Roster.Replan(channel)")
    may = text.index('api.Auth.May("resync"')
    assert may < refresh < replan
    assert "ChanServ" not in text
    assert 'Name => "resync"' in text
    assert "github_resync:" not in text  # IRC line comes from GithubResyncAsk helper