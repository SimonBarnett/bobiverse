"""FR #13418: GIVEUP reasons are sentences, logged, and posted or queued."""
import subprocess
from pathlib import Path

HOST = Path(__file__).resolve().parents[2] / "BobEar.Host" / "BobEar.Host.csproj"


def test_slug_reasons_fail_and_a_sentence_is_captured_once():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        ["dotnet", "run", "--project", str(HOST), "-c", "Release", "--no-build", "--", "--self-check", "FailureChecks"],
        capture_output=True,
        text=True,
        check=False,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "slug=rejected" in out
    assert "type=rejected" in out
    assert "captured=yes" in out
    assert "GIVEUP FR SimonBarnett/bobiverse#9" in out
    assert "reason=cursor agent exited 1 after 221s" in out
    assert "log=sentence" in out
    assert "log=not-type-only" in out
    assert "deduped=yes" in out
    assert "comment=yes" in out
    assert out.split("posts=")[1].splitlines()[0] == "0"
    assert "posts=1" in out
    assert "queued=yes" in out
    assert "flushed=yes" in out
    assert "agent=bob-ear-intake" in out
    assert "kind=issue" in out


def test_workflow_scopes_failure():
    workflow = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "build-bob-ear-failure.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/failure/tests" in text
