"""FR #10663: ear-pin restore_source must not resolve to scripts\\scripts\\..."""
from __future__ import annotations

from pathlib import Path

import bob_ear_pin_enforce as enforce


def test_fr10663_restore_source_scripts_prefix_not_doubled(tmp_path: Path) -> None:
    install = tmp_path / "bob"
    scripts = install / "scripts"
    scripts.mkdir(parents=True)
    good = scripts / "bob-ear.exe.bak"
    good.write_bytes(b"pinned-tip")
    doubler = scripts / "scripts"
    doubler.mkdir(parents=True)
    (doubler / "bob-ear.exe.bak").write_bytes(b"wrong-doubled-path")
    spec = {"restore_source": r"scripts\bob-ear.exe.bak"}
    resolved = enforce.resolve_restore_exe(install, spec)
    assert resolved == good.resolve()


def test_fr10663_restore_source_bare_filename_under_scripts(tmp_path: Path) -> None:
    install = tmp_path / "bob"
    good = install / "scripts" / "bob-ear.exe.bak"
    good.parent.mkdir(parents=True)
    good.write_bytes(b"pin")
    resolved = enforce.resolve_restore_exe(install, {"restore_source": "bob-ear.exe.bak"})
    assert resolved == good.resolve()


def test_fr10663_hotpatch_tree_not_preferred_over_scripts_bak(tmp_path: Path) -> None:
    """Marker restore must use install scripts\\bob-ear.exe.bak, not _hotpatch side trees."""
    install = tmp_path / "bob"
    scripts = install / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "bob-ear.exe.bak").write_bytes(b"tip-with-10573-suppress")
    hot = install / "_hotpatch_ear-tip-suppress" / "new" / "bob-ear.exe"
    hot.parent.mkdir(parents=True)
    hot.write_bytes(b"side-hotpatch")
    spec = {
        "restore_source": str(hot),
        "sha256_prefix": "4DEFF025",
    }
    resolved = enforce.resolve_restore_exe(install, spec)
    assert resolved == hot.resolve()