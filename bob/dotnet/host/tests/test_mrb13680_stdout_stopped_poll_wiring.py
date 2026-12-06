"""MRB #13680: PollAgent must detect quiet agent.log and return stdout_stopped for GIVEUP."""

from pathlib import Path

SESSION = Path(__file__).resolve().parents[2] / "BobEar.Host" / "SeatSession.cs"


def test_mrb13680_poll_agent_calls_stdout_stopped_before_idle_return():
    text = SESSION.read_text(encoding="utf-8")
    poll = text.split("Task<string?> PollAgent", 1)[1].split("string ExitCode", 1)[0]
    assert "StdoutStopped(logPath)" in poll
    assert 'return Task.FromResult<string?>("stdout_stopped")' in poll
    idle = poll.split("if (!agent.HasExited)", 1)[1]
    assert idle.index("StdoutStopped") < idle.index("return Task.FromResult<string?>(null)")


def test_mrb13680_finish_stdout_stopped_reaches_giveup():
    text = SESSION.read_text(encoding="utf-8")
    loop = text.split("if (poll != null && poll.IsCompleted)", 1)[1].split("catch (OperationCanceledException)", 1)[0]
    assert "SeatWire.GiveUp(_job, finish)" in loop
    assert "stdout_stopped" in text