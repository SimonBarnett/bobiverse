"""Pin the net8 bob-ear 4.0.0 publish. The PyInstaller freeze stays a separate workflow."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "build-bob-ear-net.yml"
BUILD = ROOT / "bob" / "scripts" / "Build-BobEarNet.ps1"
HOST = ROOT / "bob" / "dotnet" / "BobEar.Host" / "BobEar.Host.csproj"
PROGRAM = ROOT / "bob" / "dotnet" / "BobEar.Host" / "Program.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_bob_ear_net_publish_is_version_4_0_0():
    text = _t(BUILD)
    assert "Version = '4.0.0'" in text
    assert "'publish'" in text
    assert "PublishSingleFile=false" in text
    assert "--self-contained" in text
    assert "BobEar.Command.Seats.csproj" in text
    assert "BobEar.Command.Help.csproj" in text
    assert "BobEar.Seat.Cursor.csproj" in text
    assert "BobEar.Seat.Copilot.csproj" in text
    assert "Build-BobEar.ps1" not in text
    host = _t(HOST)
    assert "commands" not in host
    assert "seats" not in host
    assert '--version' in _t(PROGRAM)


def test_bob_ear_net_workflow_publishes_4_0_0():
    text = _t(WF)
    assert "name: build-bob-ear-net" in text
    assert "runs-on: windows-latest" in text
    assert "setup-dotnet@v4" in text
    assert "8.0.x" in text
    assert "-Version 4.0.0" in text
    assert "Build-BobEarNet.ps1" in text
    assert "upload-artifact@v4" in text
    assert "name: bob-ear" in text
    assert "Build-BobEar.ps1" not in text
