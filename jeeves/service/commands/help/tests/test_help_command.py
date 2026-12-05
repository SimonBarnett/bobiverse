import subprocess
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1] / 'Jeeves.Command.Help.csproj'
def test_reply():
    subprocess.check_call(['dotnet','build',str(PROJ),'-c','Release','-v','q'])
    proc = subprocess.run(['dotnet','run','--project',str(PROJ),'-c','Release','--no-build','--','--self-check'], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert '!list -> use !focus' in out
    assert '!filter -> use !focus' in out
    assert '!stuck -> use !status' in out
    assert '!unfocus -> use !focus -' in out
    assert '!unignore -> use !ignore -' in out
    assert '!ignored -> use !ignore' in out
    assert '!sweep -> use !resync' in out
    assert '!installtest -> use !build installtest' in out
    assert '!unpin -> use !pin -' in out
    assert '!unregister -> use !register -' in out
    assert 'that is a Bob ear command' in out
    assert 'unknown command; try !help' in out
