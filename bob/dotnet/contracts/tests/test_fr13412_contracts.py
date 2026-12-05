"""FR #13412: contract assembly has no sockets and plugins build without the host."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "BobEar.Contracts"
SAMPLE_CMD = ROOT / "samples" / "BobEar.SampleCommand"
SAMPLE_SEAT = ROOT / "samples" / "BobEar.SampleSeat"


def _build(project: Path) -> None:
    subprocess.check_call(["dotnet", "build", str(project), "-c", "Release", "-v", "q"])


def test_samples_build_without_host_reference():
    for project in (SAMPLE_CMD, SAMPLE_SEAT):
        text = (project / (project.name + ".csproj")).read_text(encoding="utf-8")
        assert "BobEar.Host" not in text
        assert "BobEar.Contracts" in text
        _build(project)


def test_contract_assembly_has_no_socket_stack():
    _build(CONTRACTS / "BobEar.Contracts.csproj")
    dll = next((CONTRACTS / "bin").rglob("BobEar.Contracts.dll"))
    blob = dll.read_bytes()
    for banned in (b"WebSocket", b"TcpClient", b"System.Net.Sockets"):
        assert banned not in blob
    source = (CONTRACTS / "EarContracts.cs").read_text(encoding="utf-8")
    for name in ("IIrcSession", "IEarCommand", "ISeatType", "CommandName", "Syntax", "Help", "SeatType"):
        assert name in source


def test_contracts_workflow_does_not_build_the_host():
    workflow = Path(__file__).resolve().parents[4] / ".github" / "workflows" / "build-bob-ear-contracts.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "bob/dotnet/contracts/tests" in text
    assert "BobEar.Host" not in text.split("pytest")[-1]
