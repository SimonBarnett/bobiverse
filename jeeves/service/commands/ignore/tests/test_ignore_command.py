import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Ignore.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'ignored: (none)' in out
    assert 'ignore: now ignoring SimonBarnett/bobiverse (purged 1 queued)' in out
    assert 'ignore: already ignoring SimonBarnett/bobiverse (purged 1 queued)' in out
    assert 'unignore: resumed SimonBarnett/bobiverse (new events only)' in out
    assert 'use !ignore, !ignore +owner/name, or !ignore -owner/name' in out
    assert 'ignore: denied (ops or halfops required)' in out
