"""FR #13927: tray Priority start resolves newer D:\\tools build vs SYSTEM vendor."""
from repo_layout import REPO

COMMON = REPO / "bob" / "tray" / "dialogs" / "BobDialogsCommon.cs"
TRAY = REPO / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = REPO / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"


def test_fr13927_common_resolve_priority_agent_exe():
    body = COMMON.read_text(encoding="utf-8-sig")
    assert "ResolvePriorityAgentExe" in body
    assert "PRIORITY_AGENT_EXE" in body
    assert r"D:\tools\PriorityAgent\PriorityAgent.exe" in body
    assert 'vendor", "priority", "PriorityAgent.exe"' in body
    assert "FileVersion" in body
    start = body.index("public static string ResolvePriorityAgentExe")
    end = body.index("public static string PriorityVersion", start)
    chunk = body[start:end]
    assert "ComparePriorityAgentFileVersion" in chunk


def test_fr13927_bob_tray_uses_resolve_helper():
    cs = TRAY.read_text(encoding="utf-8-sig")
    i = cs.index("void StartPriorityExe()")
    chunk = cs[i : i + 1400]
    assert "Common.ResolvePriorityAgentExe(root)" in chunk
    assert '"path", exe' in chunk


def test_fr13927_watch_ps_resolve_priority_path():
    ps = WATCH.read_text(encoding="utf-8-sig")
    assert "Get-BobTrayPriorityAgentExePath" in ps
    assert "PRIORITY_AGENT_EXE" in ps
    assert r"D:\tools\PriorityAgent\PriorityAgent.exe" in ps
    fn = ps.index("function Start-BobTrayPriorityExe")
    chunk = ps[fn : fn + 400]
    assert "Get-BobTrayPriorityAgentExePath -RepoRoot $RepoRoot" in chunk