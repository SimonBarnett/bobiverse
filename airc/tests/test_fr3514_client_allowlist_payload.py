"""FR #3514: AIRC_PROFILE=client keep-only tree (allow-list, not workstation deny-list)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from repo_layout import ROOT

PACK = ROOT / "common/scripts/Pack-BobiverseRelease.ps1"
COMMON = ROOT / "common/scripts/Bobiverse-Common.ps1"
INSTALL = ROOT / "airc/scripts/Install-Airc.ps1"
POST = ROOT / "common/docs/post-install.md"
SKILL = ROOT / "airc/.grok/skills/bobiverse-airc/SKILL.md"

# Must survive client allow-list (install/uninstall/runtime + crash intake).
KEEP_SCRIPTS = (
    "Bobiverse-Common.ps1",
    "Install-Airc.ps1",
    "Install-AircConsole.ps1",
    "Uninstall-Airc.ps1",
    "Recover-BobiverseService.ps1",
    "Resolve-AircConsoleNssm.ps1",
    "Fetch-Nssm.ps1",  # FR #3899 / #3988 self-heal
    "Register-BobiverseNativeOwnProcessService.ps1",  # FR #9130
    "Invoke-BobiverseServiceScm.ps1",  # FR #9129
    "Invoke-AircServiceControl.ps1",  # FR #9129
    "Start-AircConsole.ps1",
    "Report-BobiverseIntakeIssue.ps1",
    "Report-AircInstallCmdFailure.ps1",
    "airc_console_service.py",
    "crash_report.py",
    "airc_priority.py",  # FR #5288 Priority Client module
    "airc_credman.py",  # FR #5526 native CredMan helper
    "airc_ws_transport.py",  # FR #7999 IRC-over-WebSocket transport
)

# Must be gone after client allow-list (union leftovers / docs).
GONE_SCRIPTS = (
    "jeeves_main.py",
    "gitclaim.py",
    "shop_listen.py",
    "bob_worker.py",
    "Install-Jeeves.ps1",
    "Install-Bob.ps1",
    "agent_control.py",
    "startworker.py",
    "Invoke-BobiverseHarvest.ps1",
    "Sync-BobiverseFromRepo.ps1",
)

# FR #3582 / #3685 / #3988 / #4216 / #4400 / #5283: exact remaining files after client purge when
# airc.exe + embedded config\ergo.password are present (30).
# SkipAircExe pack stages omit airc\airc.exe -> 29; both must exclude fleet-operators.txt.
# FR #3899 added scripts\Fetch-Nssm.ps1 to the client allow-list for nssm self-heal.
# FR #4216 airc pack embeds config\ergo.password; client purge must keep it (mrb3585).
# FR #5283 adds airc\priority-worker under the kept airc\ tree.
# FR #5288 keeps scripts\airc_priority.py on the client allow-list.
# FR #5366 keeps airc\priority-worker\fixtures\form_walk.json (airc\ keep-all).
# FR #5526 keeps scripts\airc_credman.py (native CredMan for PRIORITY/LEGION/EXTENSION).
# FR #5905 keeps airc\priority-worker\sdk\run-repprep-via-exec.mjs (Node REPPREP walk).
# FR #5948 keeps airc\priority-worker\sdk\run-formwalk-readonly.mjs (Node form walk).
# FR #5946 keeps airc\priority-worker\sdk\run-formprep-via-eform.mjs (Node FORMPREP walk).
# FR #7999 keeps scripts\airc_ws_transport.py on the client allow-list.
CLIENT_REMAINING_FILES = frozenset(
    {
        "BUILD.json",
        "VERSION",
        r"airc\airc.exe",
        r"config\ergo.password",  # FR #4216 / #4400 --- keep; never scrub for hermetic gate
        r"third_party\nssm\win64\nssm.exe",
        r"scripts\airc_console.py",
        r"scripts\airc_console_service.py",
        r"scripts\airc_jobs.py",
        r"scripts\Bobiverse-Common.ps1",
        r"scripts\crash_report.py",
        r"scripts\Install-Airc.cmd",
        r"scripts\Install-Airc.ps1",
        r"scripts\Install-AircConsole.cmd",
        r"scripts\Install-AircConsole.ps1",
        r"scripts\Recover-BobiverseService.cmd",
        r"scripts\Recover-BobiverseService.ps1",
        r"scripts\Report-AircInstallCmdFailure.ps1",
        r"scripts\Report-BobiverseIntakeIssue.ps1",
        r"scripts\Resolve-AircConsoleNssm.ps1",
        r"scripts\Fetch-Nssm.ps1",  # FR #3899 / #3988
        r"scripts\Register-BobiverseNativeOwnProcessService.ps1",  # FR #9130
        r"scripts\Invoke-BobiverseServiceScm.ps1",  # FR #9129
        r"scripts\Invoke-AircServiceControl.ps1",  # FR #9129
        r"scripts\Resolve-AircConsolePython.ps1",
        r"scripts\Start-AircConsole.cmd",
        r"scripts\Start-AircConsole.ps1",
        r"scripts\Start-AircConsole-Fleet.ps1",
        r"scripts\Uninstall-Airc.cmd",
        r"scripts\Uninstall-Airc.ps1",
        r"scripts\Update-BobiverseService.ps1",
        r"scripts\airc_priority.py",
        r"scripts\airc_credman.py",
        r"scripts\airc_ws_transport.py",
        r"airc\priority-worker\priority_worker.py",
        r"airc\priority-worker\README.md",
        r"airc\priority-worker\package.json",
        r"airc\priority-worker\fixtures\form_walk.json",
        r"airc\priority-worker\sdk\run-repprep-via-exec.mjs",
        r"airc\priority-worker\sdk\run-formwalk-readonly.mjs",
        r"airc\priority-worker\sdk\run-formprep-via-eform.mjs",
    }
)
assert len(CLIENT_REMAINING_FILES) == 40


def _ps(script: str, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(ROOT),
    )


def test_fr7999_allowlist_script_cap_matches_common():
    """FR #7999 / #11128: client script cap tracks Get-BobiverseAircClientAllowedScriptNames."""
    t = COMMON.read_text(encoding="utf-8-sig")
    block = re.search(
        r"function Get-BobiverseAircClientAllowedScriptNames\s*\{[\s\S]*?return @\(([\s\S]*?)\)\s*\}",
        t,
    )
    assert block, "Get-BobiverseAircClientAllowedScriptNames"
    names = re.findall(r"'([^']+)'", block.group(1))
    assert len(names) == 29, sorted(names)
    assert "airc_ws_transport.py" in names
    assert "airc_ws_transport.py" in KEEP_SCRIPTS
    assert r"scripts\airc_ws_transport.py" in CLIENT_REMAINING_FILES


def test_fr3514_common_defines_client_allowlist_helpers():
    t = COMMON.read_text(encoding="utf-8-sig")
    assert "function Remove-BobiverseAircClientExtraPayload" in t
    assert "function Get-BobiverseAircClientAllowedScriptNames" in t
    assert "FR #3514" in t
    assert "FR #3582" in t
    assert r"config\fleet-operators.txt" in t
    for name in KEEP_SCRIPTS:
        assert name in t, name
    # Deny-list workstation helper remains for non-client.
    assert "function Remove-BobiverseAircWorkstationAgentPayload" in t


def test_fr3582_client_purge_drops_fleet_operators(tmp_path: Path):
    """Synthetic stage: fleet-operators.txt must not survive client allow-list."""
    stage = tmp_path / "client-stage"
    (stage / "config").mkdir(parents=True)
    (stage / "scripts").mkdir()
    (stage / "airc").mkdir()
    (stage / "third_party" / "nssm" / "win64").mkdir(parents=True)
    (stage / "VERSION").write_text("0.0.0\n", encoding="utf-8")
    (stage / "BUILD.json").write_text("{}\n", encoding="utf-8")
    (stage / "config" / "fleet-operators.txt").write_text(
        "bob-example\n", encoding="utf-8"
    )
    # FR #4400 / #4216: install-generated Ergo PASS survives client purge (sibling of fleet-ops).
    (stage / "config" / "ergo.password").write_text(
        "FAKE_ergo_pass_fr4400\n", encoding="utf-8"
    )
    (stage / "airc" / "airc.exe").write_bytes(b"MZ")
    pw = stage / "airc" / "priority-worker"
    pw.mkdir()
    (pw / "priority_worker.py").write_text("# stub\n", encoding="utf-8")
    (pw / "README.md").write_text("stub\n", encoding="utf-8")
    (pw / "package.json").write_text("{}\n", encoding="utf-8")
    (pw / "fixtures").mkdir()
    (pw / "fixtures" / "form_walk.json").write_text("{}\n", encoding="utf-8")
    (pw / "sdk").mkdir()
    (pw / "sdk" / "run-repprep-via-exec.mjs").write_text("// stub\n", encoding="utf-8")
    (pw / "sdk" / "run-formwalk-readonly.mjs").write_text("// stub\n", encoding="utf-8")
    (pw / "sdk" / "run-formprep-via-eform.mjs").write_text("// stub\n", encoding="utf-8")
    (stage / "third_party" / "nssm" / "win64" / "nssm.exe").write_bytes(b"MZ")
    for name in KEEP_SCRIPTS:
        (stage / "scripts" / name).write_text("# stub\n", encoding="utf-8")
    # Extra allow-listed scripts from Get-BobiverseAircClientAllowedScriptNames.
    for name in (
        "Install-Airc.cmd",
        "Install-AircConsole.cmd",
        "Uninstall-Airc.cmd",
        "Recover-BobiverseService.cmd",
        "Resolve-AircConsolePython.ps1",
        "Start-AircConsole.cmd",
        "Start-AircConsole-Fleet.ps1",
        "Update-BobiverseService.ps1",
        "airc_console.py",
        "airc_jobs.py",
    ):
        (stage / "scripts" / name).write_text("# stub\n", encoding="utf-8")

    strip = (
        f". '{COMMON}'; "
        f"$null = @(Remove-BobiverseAircClientExtraPayload -InstallRoot '{stage}'); "
        f"if (Test-Path -LiteralPath (Join-Path '{stage}' 'config\\fleet-operators.txt')) "
        f"{{ Write-Output 'fleet_ops=present' }} else {{ Write-Output 'fleet_ops=gone' }}"
    )
    proc = _ps(strip, timeout=60)
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    assert proc.returncode == 0, text
    assert "fleet_ops=gone" in text, text
    assert not (stage / "config" / "fleet-operators.txt").exists()

    rels = {
        str(p.relative_to(stage)).replace("/", "\\")
        for p in stage.rglob("*")
        if p.is_file()
    }
    assert rels == CLIENT_REMAINING_FILES, sorted(rels)


def test_fr3514_install_uses_client_allowlist_not_only_deny():
    t = INSTALL.read_text(encoding="utf-8-sig")
    assert "Remove-BobiverseAircClientExtraPayload" in t
    assert "FR #3514" in t
    assert "prof -eq 'client'" in t
    # Workstation path still uses deny-list strip.
    assert "Remove-BobiverseAircWorkstationAgentPayload" in t


def test_fr3514_docs_skill_describe_client_allowlist():
    post = POST.read_text(encoding="utf-8")
    assert "FR #3514" in post
    assert "Remove-BobiverseAircClientExtraPayload" in post or "allow-list" in post.lower()
    assert "FR #3582" in post
    assert "fleet-operators" in post
    skill = SKILL.read_text(encoding="utf-8")
    assert "FR #3514" in skill
    assert "allow-list" in skill.lower() or "allowlist" in skill.lower() or "ClientExtra" in skill
    assert "FR #3582" in skill
    assert "fleet-operators" in skill


def test_fr3514_pack_then_client_allowlist_tree(tmp_path: Path):
    """Stage MSI payload, apply client allow-list; assert no Jeeves/Bob/docs leftovers."""
    out = tmp_path / "pack-out"
    out.mkdir()
    pack_cmd = (
        f"& '{PACK}' -Product airc -OutDir '{out}' -SkipMsi -SkipAircExe -SkipAircNetworkInstallerExe -SkipWorkerExe "
        f"-SkipEarExe -SkipJeevesExe"
    )
    proc = _ps(pack_cmd, timeout=300)
    out_text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    stages = list(out.glob("airc-*"))
    assert stages, out_text
    stage = stages[0]

    # Precondition: union payload still has foreign product scripts + docs.
    assert (stage / "docs").is_dir(), "stage should include docs before client purge"
    assert (stage / "scripts" / "Install-Jeeves.ps1").is_file() or (
        stage / "scripts" / "jeeves_main.py"
    ).is_file(), "stage should include Jeeves leftovers before purge"

    strip = (
        f". '{COMMON}'; "
        f"$r = @(Remove-BobiverseAircClientExtraPayload -InstallRoot '{stage}'); "
        f"Write-Output ('removed=' + $r.Count); "
        f"$scripts = @(Get-ChildItem -LiteralPath (Join-Path '{stage}' 'scripts') -File "
        f"| Select-Object -ExpandProperty Name); "
        f"Write-Output ('script_count=' + $scripts.Count); "
        f"$scripts | Sort-Object | ForEach-Object {{ Write-Output ('script:' + $_) }}"
    )
    proc2 = _ps(strip, timeout=120)
    text2 = (proc2.stdout or "") + "\n" + (proc2.stderr or "")
    assert proc2.returncode == 0, text2

    # Top-level keep / drop.
    assert (stage / "VERSION").is_file()
    assert (stage / "BUILD.json").is_file()
    assert (stage / "config").is_dir()
    assert (stage / "scripts").is_dir()
    assert (stage / "third_party" / "nssm").is_dir()
    assert not (stage / "docs").exists()
    assert not (stage / "src").exists()
    assert not (stage / "assets").exists()
    assert not (stage / "AGENTS.md").exists()
    assert not (stage / ".grok").exists()
    assert not (stage / ".cursor").exists()

    for name in KEEP_SCRIPTS:
        assert (stage / "scripts" / name).is_file(), f"missing keep {name}\n{text2}"

    for name in GONE_SCRIPTS:
        assert not (stage / "scripts" / name).exists(), f"still present {name}"

    # FR #3582: fleet roster must not remain on client; pin remaining-file set.
    assert not (stage / "config" / "fleet-operators.txt").exists(), text2
    rels = {
        str(p.relative_to(stage)).replace("/", "\\")
        for p in stage.rglob("*")
        if p.is_file()
    }
    assert r"config\fleet-operators.txt" not in rels
    expected = set(CLIENT_REMAINING_FILES)
    if not (stage / "airc" / "airc.exe").is_file():
        # Pack -SkipAircExe -SkipAircNetworkInstallerExe (unit stage) omits airc.exe (FR #3685 + FR #3988 Fetch-Nssm).
        expected.discard(r"airc\airc.exe")
    if not (stage / "config" / "ergo.password").is_file():
        # Pack without embed secret is rare; keep gate hermetic (FR #4400).
        expected.discard(r"config\ergo.password")
    # FR #5905: pack stages priority-worker node_modules + sdk; airc\ is keep-all on client,
    # so remaining files are a SUPERSET of the named allow-list (not an exact equality).
    missing = sorted(expected - rels)
    assert not missing, f"client missing required files: {missing}"
    assert r"airc\priority-worker\sdk\run-repprep-via-exec.mjs" in rels
    assert r"airc\priority-worker\sdk\run-formprep-via-eform.mjs" in rels
    assert r"airc\priority-worker\sdk\run-formwalk-readonly.mjs" in rels
    assert any(
        p.replace("/", "\\").startswith(r"airc\priority-worker\node_modules\priority-web-sdk")
        for p in rels
    ), "client remaining must include packed priority-web-sdk (FR #5905)"
    # FR #4400: when pack embedded Ergo PASS, client remaining set must include it.
    if (stage / "config" / "ergo.password").is_file():
        assert r"config\ergo.password" in rels

    # Allow-list size: only the named install/runtime set (no 45+ py / 69+ ps1).
    script_files = list((stage / "scripts").glob("*"))
    assert len(script_files) <= 29, (
        f"client scripts still too many ({len(script_files)}): "
        + ", ".join(sorted(p.name for p in script_files))
    )
    assert "script_count=" in text2
