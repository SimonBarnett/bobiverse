import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def test_store_age_and_gap_intake():
    proj = HERE / "Jeeves.Engine.Webhooks.csproj"
    subprocess.check_call(["dotnet", "build", str(proj), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(proj), "-c", "Release", "--no-build", "--", "--self-check"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "SimonBarnett/bobiverse 90" in out
    assert "webhook gap" in out
    assert "webhook-gap:SimonBarnett/bobiverse" in out


def test_no_issue_host_client():
    text = "\n".join(p.read_text(encoding="utf-8") for p in HERE.glob("*.cs"))
    assert re.search(r"\bgit\b", text, re.I) is None
    assert re.search(r"\bgithub\b", text, re.I) is None
    assert "HttpClient" not in text
