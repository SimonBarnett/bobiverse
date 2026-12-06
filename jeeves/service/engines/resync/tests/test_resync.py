import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PROJ = HERE / "Jeeves.Engine.Resync.csproj"


def test_resync_purges_ignored_without_outbound():
    subprocess.check_call(["dotnet", "build", str(PROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(PROJ), "-c", "Release", "--no-build", "--", "--self-check"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "purged=1" in out
    assert "purged-ok" in out


def test_no_issue_host_client():
    text = "\n".join(p.read_text(encoding="utf-8") for p in HERE.glob("*.cs"))
    assert re.search(r"\bgit\b", text, re.I) is None
    assert re.search(r"\bgithub\b", text, re.I) is None
    assert "HttpClient" not in text
    assert "ProcessStart" not in text


def test_fr13585_resync_prunes_redundant_item_focus_with_empty_labels():
    subprocess.check_call(["dotnet", "build", str(PROJ), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(PROJ), "-c", "Release", "--no-build", "--", "--self-check"],
        capture_output=True, text=True, check=False)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "focus-prune-ok" in out
