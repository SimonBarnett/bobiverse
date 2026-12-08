"""FR #14092: BUILD v1 accept uses route ref/recipe_rel, not only local default build.yml."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import bobiverse_build as bb
from repo_layout import ROOT


_REMOTE_YML = (
    "machine: walrus\n"
    "suites:\n"
    "  - name: airc\n"
    "    cmd: python -m pytest -q airc/tests\n"
    "pack:\n"
    "  cmd: echo pack\n"
    "release:\n"
    "  target: github-prerelease\n"
)


def _cp(rc=0, out="", err=""):
    return SimpleNamespace(returncode=rc, stdout=out, stderr=err)


def test_fr14092_load_recipe_for_build_v1_route_fetches_ref(tmp_path: Path):
    empty = tmp_path / "install"
    empty.mkdir()
    calls: list[list[str]] = []

    def gh(args, **k):
        calls.append(list(args))
        return _cp(0, _REMOTE_YML)

    route = bb.parse_build_v1_route(
        "BUILD v1 repos=SimonBarnett/bobiverse version=4.0.0 ref=main id=b-14092"
    )
    assert route is not None
    recipe = bb.load_recipe_for_build_v1_route(
        [empty],
        route,
        gh_runner=gh,
    )
    assert recipe.machine == "walrus"
    assert calls, "expected remote fetch when install has no local recipe"
    joined = " ".join(calls[0]).lower()
    assert "ref=main" in joined


def test_fr14092_load_recipe_for_build_v1_route_honors_recipe_rel(tmp_path: Path):
    empty = tmp_path / "install"
    empty.mkdir()
    calls: list[list[str]] = []

    def gh(args, **k):
        calls.append(list(args))
        return _cp(0, _REMOTE_YML)

    route = bb.parse_build_v1_route(
        "BUILD v1 repos=SimonBarnett/bobiverse version=2.0.0 ref=main id=b-14092 "
        "recipe=.bobiverse/build-jeeves-msi.yml"
    )
    assert route is not None
    bb.load_recipe_for_build_v1_route([empty], route, gh_runner=gh)
    joined = " ".join(calls[0]).lower()
    assert "build-jeeves-msi.yml" in joined


def test_fr14092_irc_agent_runner_uses_route_loader():
    src = (ROOT / "common" / "scripts" / "irc_agent.py").read_text(encoding="utf-8")
    assert "load_recipe_for_build_v1_route" in src
    block = src.split("def _maybe_start_build_runner", 1)[1].split("def _spawn_build_runner", 1)[0]
    assert "parse_build_v1_route" in block
    assert "load_recipe_from_candidates" not in block