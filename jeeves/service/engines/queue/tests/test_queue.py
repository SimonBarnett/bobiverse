import subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1] / "Jeeves.Engine.Queue.csproj"


def test_offer_gates_and_assign_skip():
    subprocess.check_call(["dotnet", "build", str(PROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(PROJ), "-c", "Release", "--no-build", "--", "--self-check"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "silent" in out
    assert "cleared" in out
    assert "offered" in out
    assert "join-hold" in out
    assert "assign: refused - Depends-on still open" in out
    assert "assign: next bored gets FR" in out
    assert "assign: skipped - nick not in shop" in out
    assert "mark-cleared" in out
    assert "later-offer" in out


def test_queue_sources_do_not_name_an_issue_host():
    text = "\n".join(p.read_text(encoding="utf-8") for p in Path(__file__).resolve().parents[1].glob("*.cs"))
    for word in ("github", "git.exe"):
        assert word not in text.lower()
