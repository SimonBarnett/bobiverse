import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Resync.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'resync: roster refresh requested;' in out
    assert 'queue unaccepted=4 accepted=1 purged_ignored=2' in out
    assert 'GitHub FR/MRB re-sync' in out
    assert 'sweep: #shops re-planned; 3 grant/revoke sent' in out
    assert 'sweep: #flamingo re-planned; 3 grant/revoke sent' in out
    assert 'LIST,REPLAN all,LIST,REPLAN #flamingo' in out
