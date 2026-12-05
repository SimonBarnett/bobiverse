"""FR #13415: classic MEF loader is lazy, drops blank help, and does not register !bored."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "BobEar.Host" / "BobEar.Host.csproj"
FIXTURE = ROOT / "loader" / "fixtures" / "FixtureParts.csproj"


def test_catalog_is_lazy_and_rejects_blank_and_bored():
    text = HOST.read_text(encoding="utf-8")
    assert "commands/" not in text.replace("\\", "/")
    assert "seats/" not in text.replace("\\", "/")
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    subprocess.check_call(["dotnet", "build", str(FIXTURE), "-c", "Release", "-v", "q"])
    dll = next((ROOT / "loader" / "fixtures" / "bin").rglob("BobEar.FixtureParts.dll"))
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(dll, Path(tmp) / dll.name)
        mark = Path(tmp) / "mark.txt"
        env = os.environ.copy()
        env["BOB_EAR_LAZY_MARK"] = str(mark)
        proc = subprocess.run(
            ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "CatalogChecks", tmp, str(mark)],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "commands=1" in out
    assert "seats=1" in out
    assert "names=lazy" in out
    assert "bored" in out.split("rejected=")[1].splitlines()[0]
    assert "blank" in out.split("rejected=")[1].splitlines()[0]
    assert "mark=absent" in out.splitlines()
    assert "reply=ran" in out
    assert out.strip().splitlines()[-3 if False else -1].startswith("unknown=") or "unknown=usage: !seats" in out
    assert "usage: !seats" in out


def test_workflow_scopes_the_loader():
    workflow = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "build-bob-ear-loader.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/loader/tests" in text
    assert "BobEar.Host" not in text.split("pytest")[-1]
