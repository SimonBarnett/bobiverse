"""FR #13981: pin install_provenance_lag live-install FRs to the named fleet host."""
from __future__ import annotations

import sys

from repo_layout import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import gitclaim  # noqa: E402

_ISSUE_12193_BODY = (
    "## What\n"
    "install_provenance_lag EXIT 1. bob on marchhare is behind origin/main.\n\n"
    "## Where\n"
    "Check install_provenance_lag (FR #10551). Machine marchhare. Product bob. "
    "Root C:\\ai\\bob.\n\n"
    "## Evidence\n"
    "fingerprint install_sha_behind_tip:marchhare:148.\n\n"
    "## Fix\n"
    "Fleet install/update of bob on marchhare to tip once the install gate allows. "
    "Do not install from this non-chair monitor.\n"
)


def test_fr13981_hard_pin_bobiverse_12193():
    assert (
        gitclaim.infer_require_machine(
            title="bob install on marchhare is 148 commits behind tip",
            body="short",
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="12193",
        )
        == "marchhare"
    )


def test_fr13981_install_provenance_intake_body_pins_marchhare():
    assert (
        gitclaim.infer_require_machine(
            title="bob install lag on marchhare",
            body=_ISSUE_12193_BODY,
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#99991",
        )
        == "marchhare"
    )
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="bob install lag", body=_ISSUE_12193_BODY
        )
        == "marchhare"
    )


def test_fr13981_offer_gap_13981_unpinned():
    assert (
        gitclaim.infer_require_machine(
            title="FR #12193 offered to redqueen monitor; live install is marchhare-only",
            body=(
                "What: Chair offered FR #12193 to redqueen-cursor2. "
                "Where: intake issue body says Machine marchhare and Fix line says "
                "do not install from non-chair monitor."
            ),
            labels=("via-intake",),
            repo="SimonBarnett/bobiverse",
            ident="#13981",
        )
        == ""
    )


def test_fr13981_stamp_persists_on_12193_row():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#12193",
        "title": "bob install on marchhare is 148 commits behind tip",
        "body": _ISSUE_12193_BODY,
        "require_machine": "",
    }
    gitclaim._stamp_require_machine(row)
    assert row["require_machine"] == "marchhare"
    assert gitclaim.row_require_machine(row) == "marchhare"


def test_fr13981_install_provenance_without_monitor_line_unpinned():
    body = _ISSUE_12193_BODY.replace(
        "Do not install from this non-chair monitor.", "Operator installs from shop only."
    )
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="bob install lag", body=body
        )
        == ""
    )


def test_fr13981_offer_gap_title_blocks_inference_without_hard_unpin():
    assert (
        gitclaim.infer_bobiverse_install_provenance_machine(
            title="offer-gap: FR #12193 offered to redqueen monitor",
            body=_ISSUE_12193_BODY,
        )
        == ""
    )


_ISSUE_14131_BODY = (
    "require_machine: marchhare\n\n"
    "<!-- bob_fr14056_install_provenance_lag_chair -->\n\n"
    "## What\n"
    "install_provenance_lag EXIT 1. jeeves on marchhare is behind origin/main.\n\n"
    "## Where\n"
    "Check install_provenance_lag (FR #10551). Machine marchhare. Product jeeves. "
    "Root C:\\pt\\p4152\\test\\j.\n\n"
    "## Evidence\n"
    "fingerprint install_sha_behind_tip:marchhare:51. behind_n=51 threshold=50 "
    "driver=jeeves:monitor_behind.\n\n"
    "## Fix\n"
    "Fleet install/update of jeeves on marchhare to tip once the install gate allows. "
    "Do not install from a non-target cloud seat.\n"
)


def test_fr14132_chair_auto_file_jeeves_body_pins_marchhare():
    """FR #14132 class: FR #14056 chair body must gate offers to the install host."""
    assert (
        gitclaim.infer_require_machine(
            title="jeeves install on marchhare is 51 commits behind tip",
            body=_ISSUE_14131_BODY,
            labels=("feature-request", "via-intake"),
            repo="SimonBarnett/bobiverse",
            ident="#14131",
        )
        == "marchhare"
    )
    assert gitclaim.row_require_machine(
        {
            "repo": "SimonBarnett/bobiverse",
            "id": "#14131",
            "task": "FR",
            "title": "jeeves install on marchhare is 51 commits behind tip",
            "body": _ISSUE_14131_BODY,
            "labels": ["feature-request", "via-intake"],
            "require_machine": "",
        }
    ) == "marchhare"