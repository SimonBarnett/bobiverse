import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Assign.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'assign: usage !assign <owner/name> <FR|MRB|UAT|FIX> <number>' in out
    assert 'assign: next bored gets FR SimonBarnett/bobiverse#9' in out
    assert 'marked' in out
    assert 'assign: refused - Depends-on still open' in out
