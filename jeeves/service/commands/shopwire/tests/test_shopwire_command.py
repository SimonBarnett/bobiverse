import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Shopwire.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'empty=flamingo-1: nothing queued' in out
    assert 'flamingo-1: FR SimonBarnett/bobiverse#4 https://github.com/SimonBarnett/bobiverse/issues/4' in out
    assert 'ack=0' in out
    assert 'pm=0' in out
