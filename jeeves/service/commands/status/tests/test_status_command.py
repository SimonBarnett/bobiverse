import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Status.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'Jeeves status: version=1.2.3 uptime=0h 0m 9s' in out
    assert 'queue: unaccepted=0 accepted=0' in out
    assert 'workers: busy=0' in out
    assert 'roster: machines=1 (walrus)' in out
    assert 'last_resync: roster 0h 0m 8s ago' in out
    assert 'age=2h 3m 8s' in out
    assert 'next: MRB SimonBarnett/bobiverse#3' in out
    assert 'webhooks: SimonBarnett/bobiverse 12s ago' in out
    assert 'stuck: (none)' in out
