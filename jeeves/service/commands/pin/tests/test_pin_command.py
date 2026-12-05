import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Pin.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'pin: SimonBarnett/bobiverse#9 require_machine=flamingo queue_rows=1' in out
    assert 'pin: refused - not a machine' in out
    assert 'unpin: SimonBarnett/bobiverse#9 require_machine=any queue_rows=1' in out
    assert 'unpin: refused - needs-* still present (needs-walrus)' in out
    assert 'use !pin +owner/name#N machine or !pin -owner/name#N' in out
