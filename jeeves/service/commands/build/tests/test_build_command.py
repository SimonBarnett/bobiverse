import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Build.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'build catalog:' in out
    assert '1)' not in out
    assert 'install=' not in out
    assert 'ref=' not in out
    assert 'version=next:' not in out
    assert 'Bobiverse fleet MSI  SimonBarnett/bobiverse  version=?  DIRTY' in out
    assert 'build: run 3' in out
    assert 'build: run 3 1.2.3' in out
    assert 'build: tests-only 3' in out
    assert 'build: dry-run 3' in out
    assert 'build: preflight 3' in out
    assert 'build: status 3' in out
    assert 'build: cancel 3' in out
    assert 'build: installtest SimonBarnett/bobiverse 1.2.3' in out
    assert 'build: installtest dry-run SimonBarnett/bobiverse 1.2.3 tag' in out
    assert 'build: refused owner/name catalog form' in out
