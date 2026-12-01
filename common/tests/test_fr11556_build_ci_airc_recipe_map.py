"""FR #11556: .bobiverse/build.yml is Airc MSI only; CI status must not map bob/jeeves MSI."""
from __future__ import annotations

import build_ci_status as bcs
import builds_catalog as bc

_AIRC_RECIPE = "SimonBarnett/bobiverse:.bobiverse/build.yml"


def _entry_no_dep(**kw) -> bc.BuildCatalogEntry:
    return bc.BuildCatalogEntry(
        name=kw.get("name", "Airc MSI"),
        yml=kw.get("yml", _AIRC_RECIPE),
        output=r"D:\Temp\airc",
        install="fleet",
        dep=[],
        ref="main",
    )


def test_workflows_for_airc_build_yml_without_deps():
    names = bcs.workflows_for_entry(_entry_no_dep())
    assert names == ["build-airc-msi", "build-airc"]
    assert "build-bob-msi" not in names
    assert "build-jeeves-msi" not in names


def test_recipe_workflows_map_pins_airc_only_build_yml():
    assert bcs.RECIPE_WORKFLOWS[".bobiverse/build.yml"] == (
        "build-airc-msi",
        "build-airc",
    )