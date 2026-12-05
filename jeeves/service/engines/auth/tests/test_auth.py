import subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1] / "Jeeves.Engine.Auth.csproj"


def test_auth_matrix():
    subprocess.check_call(["dotnet", "build", str(PROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(PROJ), "-c", "Release", "--no-build", "--", "--self-check"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "owner" in out
    assert "ear" in out
    assert "none" in out
    assert "monitor" in out
    assert "ear-yes" in out
    assert "stranger-no" in out
    assert "focus-yes" in out
    assert "assign: denied (simon or bob-* ops only)" in out
    assert "reg-no" in out
    assert "reg-op" in out
