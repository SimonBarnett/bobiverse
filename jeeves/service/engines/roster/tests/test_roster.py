import subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1] / "Jeeves.Engine.Roster.csproj"


def test_roster_ops_and_unregister():
    subprocess.check_call(["dotnet", "build", str(PROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(PROJ), "-c", "Release", "--no-build", "--", "--self-check"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "no-self-op" in out
    assert "names" in out
    assert "kept" in out
    assert "cleared-by-names" in out
    assert "cleared-by-mode" in out
    assert "unregister: refused core #bobiverse" in out
    assert "unregister: refused core #wonderland" in out
    assert "dry-run" in out
    assert "sent-unreg" in out
