"""FR #14185: Roslyn VBCSCompiler exempt between SilentReapExempt and TryReadActivity in Tick."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr14185_reaper_roslyn_exempt_between_silent_reap_and_activity():
    t = REAPER.read_text(encoding="utf-8")
    tick = t.index("internal static void Tick()")
    block = t[tick : tick + 3500]
    sr = block.index("SilentReapExempt(cmd)")
    roslyn = block.index("RoslynVbcsCompilerServerExempt")
    act = block.index("TryReadActivity")
    assert sr < roslyn < act