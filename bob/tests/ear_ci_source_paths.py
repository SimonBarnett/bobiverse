"""Shared ear CI path-filter allowlist (FR #7179 / #7202 / #13672 net8 publish)."""
from __future__ import annotations

import ast
from pathlib import Path

from repo_layout import ROOT

SCRIPTS = ROOT / "common" / "scripts"
IRC_AGENT = SCRIPTS / "irc_agent.py"

# FR #13672: ircBob runs the net8 publish from Build-BobEarNet.ps1.
EAR_CI_STATIC_PATHS = [
    ".github/workflows/build-bob-ear.yml",
    "bob/scripts/Build-BobEarNet.ps1",
    "bob/scripts/Install-BobEarNetHostHotpatch.ps1",
    "bob/scripts/BobEarNet-PublishAssert.ps1",
    "bob/scripts/Assert-BobEarNetPublishFolder.ps1",
    "bob/tests/test_fr14482_bob_ear_net_self_contained_hotpatch.py",
    "bob/scripts/Install-BobEarExe.ps1",
    "bob/scripts/Start-Bob.ps1",
    "bob/scripts/Select-BobEarLaunch.ps1",
    "bob/docs/deploy-pool-monitor-manifest.txt",
    "bob/dotnet/BobEar.Host/**",
    "bob/dotnet/BobEar.Contracts/**",
    "bob/dotnet/commands/**",
    "bob/dotnet/seats/**",
    "bob/tests/test_fr10707_ear_cloud_workers_ci_path.py",
    "bob/tests/test_fr11363_bob_copilot.py",
    "bob/tests/test_fr11366_ear_copilot_seats.py",
    "bob/tests/test_fr11368_copilot_digest_seats.py",
    "bob/tests/test_fr11369_ear_copilot_seat_mcp.py",
    "bob/tests/test_fr11370_ear_copilot_seat_dispatch.py",
    "bob/tests/test_mrb11417_hostile_ear_copilot_startup_wiring.py",
    "bob/tests/test_mrb11482_build_bob_ear_workflow_fold.py",
    "bob/dotnet/Directory.Build.props",
    "bob/tests/test_bob_ear_net_400_build.py",
    "bob/tests/test_fr13672_build_bob_ear_net_ci.py",
    "bob/tests/test_fr13626_bob_ear_host_dll_hotpatch_version.py",
    "bob/tests/test_fr13822_build_bob_ear_hotpatch_ci.py",
    "bob/tests/test_fr14542_bob_ear_net_hotpatch_deps.py",
    "bob/tests/test_mrb14596_hostile_ear_net_hotpatch_rollback_bundle.py",
    "common/scripts/bob_ear_host_version.py",
    "bob/tests/test_fr6254_ear_build_provenance_align.py",
    "bob/tests/test_fr7179_ear_tray_ci_main_push.py",
    "bob/tests/test_fr7202_ear_ci_frozen_imports.py",
    "bob/tests/test_fr7586_ear_provenance_fr_list.py",
    "bob/tests/test_fr7390_ear_artifact_launchers.py",
    "bob/tests/test_fr7394_ear_artifact_common.py",
    "bob/tests/ear_ci_source_paths.py",
    "common/scripts/Bobiverse-Common.ps1",
]


def _module_file(name: str) -> Path | None:
    if not name or name.startswith("."):
        return None
    top = name.split(".", 1)[0]
    cand = SCRIPTS / (top + ".py")
    if cand.is_file():
        return cand
    pkg = SCRIPTS / top / "__init__.py"
    if pkg.is_file():
        return pkg
    return None


def frozen_common_script_paths(entry: Path = IRC_AGENT) -> list[str]:
    """``common/scripts/*.py`` modules reachable from irc_agent (PyInstaller freeze)."""
    seen: set[Path] = set()
    stack = [entry.resolve()]
    while stack:
        path = stack.pop()
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError):
            continue
        names: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
        for name in names:
            found = _module_file(name)
            if found is None:
                continue
            resolved = found.resolve()
            try:
                resolved.relative_to(SCRIPTS.resolve())
            except ValueError:
                continue
            if resolved not in seen:
                stack.append(resolved)
    rels = []
    for p in seen:
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith("common/scripts/"):
            rels.append(rel)
    return sorted(set(rels))


def ear_ci_source_paths() -> list[str]:
    """Workflow path filters for the net8 build-bob-ear.yml job."""
    return sorted(set(EAR_CI_STATIC_PATHS))