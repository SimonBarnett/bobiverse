"""FR #10716 / FR #11226: detect .NET SDK on Bob seats; MRB pytest fallback when SDK is absent."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

AGENTIRC_MRB_PYTEST_FALLBACK: tuple[str, ...] = (
    "bob/tests/test_fr9973_agentirc_scaffold_ci.py",
    "bob/tests/test_fr9974_agentirc_session_ci.py",
    "bob/tests/test_fr9975_agentirc_listen_ci.py",
    "bob/tests/test_fr9976_agentirc_notbusy_ci.py",
    "bob/tests/test_fr9977_bob_worker_agentirc_ci.py",
    "bob/tests/test_fr9978_agentirc_consumer_ci.py",
    "bob/tests/test_mrb10515_agentirc_listen_hostile.py",
)

JEEVES_MCP_MRB_PYTEST_FALLBACK: tuple[str, ...] = (
    "tests/test_fr5_monitor_skills.py",
    "tests/test_fr8_legacy_redirect_docs.py",
    "tests/test_mrb13_list_skills.py",
    "tests/test_mrb19_hostile_monitor_start_legacy_contiguous.py",
    "tests/test_mrb62_hostile_launcher_bob_mcp_alignment.py",
)

JEEVES_MCP_DOTNET_TEST_PROJECTS: tuple[str, ...] = (
    "launcher/Launcher.Tests/Launcher.Tests.csproj",
    "launcher/Lifecycle.Tests/Lifecycle.Tests.csproj",
    "launcher/SeatCheck.Tests/SeatCheck.Tests.csproj",
)

_DOTNET_EXE_CANDIDATES = (
    os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "dotnet", "dotnet.exe"),
    os.path.join(
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        "dotnet",
        "dotnet.exe",
    ),
)


def resolve_dotnet_exe() -> str:
    """Return dotnet.exe path when present on a typical Windows seat."""
    import shutil

    which = shutil.which("dotnet")
    if which:
        return which
    for path in _DOTNET_EXE_CANDIDATES:
        if path and Path(path).is_file():
            return path
    return ""


def has_dotnet_sdk(min_major: int = 8) -> bool:
    """True when ``dotnet --list-sdks`` reports an SDK at or above *min_major*."""
    exe = resolve_dotnet_exe()
    if not exe:
        return False
    try:
        proc = subprocess.run(
            [exe, "--list-sdks"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return False
    for line in (proc.stdout or "").splitlines():
        m = re.match(r"(\d+)\.", line.strip())
        if m and int(m.group(1)) >= min_major:
            return True
    return False


def mrb_dotnet_extra_lines(task: str, repo: str) -> str:
    """Cloud job_prompt appendix for .NET MRB carve-outs (bobiverse AgentIrc + jeeves-mcp)."""
    parts = [
        mrb_agentirc_dotnet_lines(task, repo),
        mrb_jeeves_mcp_dotnet_lines(task, repo),
    ]
    return "\n".join(p for p in parts if p)


def mrb_agentirc_dotnet_lines(task: str, repo: str) -> str:
    """Extra cloud-seat prompt text for AgentIrc-related MRB on bobiverse (FR #10716)."""
    if (task or "").upper() != "MRB":
        return ""
    if (repo or "").strip().casefold() != "simonbarnett/bobiverse":
        return ""
    py_paths = " ".join(AGENTIRC_MRB_PYTEST_FALLBACK)
    if has_dotnet_sdk(8):
        return (
            "AgentIrc MRB (FR #10716): this seat has a .NET 8 SDK. "
            "Run `dotnet test bob/dotnet/AgentIrc/AgentIrc.Tests/AgentIrc.Tests.csproj -c Release "
            "--verbosity minimal` before PASS, plus targeted pytest below.\n"
            f"Also: python -m pytest {py_paths} -q\n"
        )
    return (
        "AgentIrc MRB (FR #10716): this seat has no .NET 8 SDK (`dotnet --list-sdks` missing 8.x). "
        "Do not FAIL the PR solely because seat `dotnet test` cannot run. "
        "Run pytest CI pins instead and say so on the MRB board:\n"
        f"python -m pytest {py_paths} -q\n"
        "Fleet fix: Install-BootstrapTools.ps1 optional Microsoft.DotNet.SDK.8, "
        "or `winget install Microsoft.DotNet.SDK.8` on the cloud box.\n"
    )


def mrb_jeeves_mcp_dotnet_lines(task: str, repo: str) -> str:
    """Extra cloud-seat prompt text for jeeves-mcp MRB (FR #11226)."""
    if (task or "").upper() != "MRB":
        return ""
    if (repo or "").strip().casefold() != "simonbarnett/jeeves-mcp":
        return ""
    py_paths = " ".join(JEEVES_MCP_MRB_PYTEST_FALLBACK)
    dotnet_parts = "\n".join(
        f"dotnet test {p} -c Release --verbosity minimal"
        for p in JEEVES_MCP_DOTNET_TEST_PROJECTS
    )
    lifecycle = (
        "dotnet run --project launcher/JeevesAgent.csproj -- --self-test-lifecycle"
    )
    if has_dotnet_sdk(8):
        return (
            "JeevesAgent MRB (FR #11226): this seat has a .NET 8 SDK. "
            f"Run seat checks before PASS:\n{dotnet_parts}\n"
            f"{lifecycle}\n"
            f"Also: python -m pytest {py_paths} -q\n"
        )
    return (
        "JeevesAgent MRB (FR #11226): this seat has no .NET 8 SDK "
        "(`dotnet --list-sdks` missing 8.x). "
        "Do not FAIL the PR solely because seat `dotnet test` cannot run. "
        "Run pytest CI pins in the jeeves-mcp worktree and say so on the MRB board:\n"
        f"python -m pytest {py_paths} -q\n"
        "CI still owns full `dotnet test` via `.github/workflows/test-jeeves-agent.yml`. "
        "Fleet fix: Install-BootstrapTools.ps1 optional Microsoft.DotNet.SDK.8, "
        "or `winget install Microsoft.DotNet.SDK.8` on the cloud worker host.\n"
    )