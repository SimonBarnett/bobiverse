"""FR #13150 / #13151: catalog codes select one workflow."""
from __future__ import annotations

import builds_catalog as bc
import bobiverse_build as bb
import chair_commands as cc
from repo_layout import ROOT

OWNER = cc.Principal("owner", "simon", "simon")


def _row(code: str, yml: str, dep: list[str]) -> bc.BuildCatalogEntry:
    entry, why = bc.validate_entry(
        {
            "name": code,
            "code": code,
            "yml": yml,
            "output": r"D:\Temp\bobiverse-build",
            "install": "fleet",
            "dep": dep,
            "version": "0.1.40",
            "ref": "main",
        }
    )
    assert why == "" and entry is not None
    return entry


def _tree() -> list[bc.BuildCatalogEntry]:
    return [
        _row("1", "SimonBarnett/bobiverse:.bobiverse/build.yml", ["1.1"]),
        _row("1.1", "SimonBarnett/bobiverse:.bobiverse/build-jeeves-msi.yml", ["1.1.1", "1.1.2"]),
        _row("1.1.1", "SimonBarnett/bobiverse:.bobiverse/build-jeeves.yml", []),
        _row("1.1.2", "SimonBarnett/bobiverse:.bobiverse/build-webhooks.yml", []),
    ]


def test_fr13150_codes_and_direct_children():
    rows = _tree()
    assert [e.code for e in rows] == ["1", "1.1", "1.1.1", "1.1.2"]
    assert bc.child_codes(rows, "1.1") == ["1.1.1", "1.1.2"]
    assert bc.entry_by_code(rows, "1.1.2").yml.endswith("build-webhooks.yml")
    bad, why = bc.validate_entry(
        {
            "name": "x",
            "code": "1.1",
            "yml": "SimonBarnett/bobiverse:.bobiverse/build.yml",
            "output": "D:\\Temp\\out",
            "install": "fleet",
            "dep": ["jeeves"],
        }
    )
    assert bad is None
    assert "free text" in why


def test_fr13151_build_code_is_one_workflow():
    rows = _tree()
    dec = bb.decide_build(
        who=OWNER,
        body="!build 1.1.2",
        may=cc.may,
        denied_line=cc.denied_line,
        recipe_loader=lambda r: bb.load_recipe(ROOT),
        catalog_entries=rows,
        new_build_id=lambda: "b-13151",
    )
    assert dec is not None
    assert dec.yml.endswith("build-webhooks.yml")
    assert "build-jeeves-msi.yml" not in dec.yml
    assert "1.1.1" not in (dec.deps or [])
    assert dec.reason in {"queued", "refused", "dry-run", "ok"}
