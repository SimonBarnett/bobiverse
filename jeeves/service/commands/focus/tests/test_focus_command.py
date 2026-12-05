import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Focus.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'focus strict: off' in out
    assert 'focus: (none)' in out
    assert 'focus: SimonBarnett/bobiverse priority=1 (high)' in out
    assert '1 (high) SimonBarnett/bobiverse' in out
    assert 'focus: SimonBarnett/jeeves-mcp priority=5 (medium)' in out
    assert 'focus: usage !focus [hi|mid|low] owner/repo' in out
