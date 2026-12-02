"""FR #11827: one hostile pin file for MRB #11797 harvest anchor in_ens_a4bd8420c6cc."""
from pathlib import Path

from repo_layout import ROOT

TESTS = ROOT / "airc" / "tests"
KEEP = TESTS / "test_mrb11797_harvest_airc_service_net_remote_lesson.py"
DROP = TESTS / "test_mrb11797_harvest_bob_ear_service_net_remote_lesson.py"


def test_fr11827_only_airc_service_net_mrb11797_pin():
    assert KEEP.is_file(), "keep airc_service_net hostile pin filename"
    assert not DROP.is_file(), "bob_ear twin must not duplicate the same anchor gate"