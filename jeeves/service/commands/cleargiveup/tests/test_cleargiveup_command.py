import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Cleargiveup.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'cleargiveup: SimonBarnett/bobiverse#9 cleared 1' in out
    assert 'cleargiveup: SimonBarnett/bobiverse#9 cleared 1 seat flamingo-1' in out
