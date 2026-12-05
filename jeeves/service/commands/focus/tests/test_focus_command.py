import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Focus.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert '0 unaccepted (showing 0)' in out
    assert 'strict: off' in out
    assert 'focus: added SimonBarnett/bobiverse' in out
    assert 'focus: strict on' in out
    assert 'focus: build-jeeves off' in out
    assert 'focus: removed SimonBarnett/bobiverse#1' in out
    assert 'focus: cleared' in out
    assert 'use !focus, !focus +, or !focus -' in out
