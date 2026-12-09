import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Register.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert 'ERR !register denied (+o/+h required)' in out
    assert 'ACK registered #shop' in out
    assert 'dry-run #shop consoles none seen' in out
    assert 'REGISTERED v1 shop' in out
    assert 'UNREGISTERED v1 shop' in out
    assert 'sent=2' in out
