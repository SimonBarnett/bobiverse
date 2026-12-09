"""FR #14236: MEF register minus confirm announces UNREGISTERED v1 <mid> (matches + REGISTERED v1)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CMD = ROOT / "jeeves" / "service" / "commands" / "register" / "Command.cs"


def test_unregister_confirm_announce_includes_v1():
    text = CMD.read_text(encoding="utf-8")
    assert 'api.Announce("UNREGISTERED v1 " + target.TrimStart' in text
    assert 'api.Announce("UNREGISTERED " + target.TrimStart' not in text