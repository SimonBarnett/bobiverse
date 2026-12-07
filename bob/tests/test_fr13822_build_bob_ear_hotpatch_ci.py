"""FR #13822: build-bob-ear.yml hotpatch regression for FR #13626."""
from __future__ import annotations

import re
from pathlib import Path

from ear_ci_source_paths import ear_ci_source_paths
from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-ear.yml"

FR13626_TEST = "bob/tests/test_fr13626_bob_ear_host_dll_hotpatch_version.py"
FR13822_TEST = "bob/tests/test_fr13822_build_bob_ear_hotpatch_ci.py"
HOST_VERSION = "common/scripts/bob_ear_host_version.py"

HOTPATCH_STEP = "Hotpatch bob-ear.dll regression"


def _text() -> str:
    return WF.read_text(encoding="utf-8")


def _on_block(text: str) -> str:
    m = re.search(r"(?ms)^on:\n(.*?)(?=^permissions:|^jobs:)", text)
    assert m, "workflow missing on: block"
    return m.group(1)


def _path_set(on: str, event: str) -> set[str]:
    m = re.search(
        rf"(?ms)^  {re.escape(event)}:\n(.*?)(?=^  [a-z_]+:|\Z)",
        on,
    )
    assert m, f"on: missing {event} block"
    return set(re.findall(r"^      - (.+)$", m.group(1), re.M))


def test_fr13822_path_filters_track_hotpatch_sources():
    text = _text()
    on = _on_block(text)
    for event in ("pull_request", "push"):
        paths = _path_set(on, event)
        for rel in (FR13626_TEST, FR13822_TEST, HOST_VERSION):
            assert rel in paths, f"{event} path filter missing {rel}"
    for rel in (FR13626_TEST, FR13822_TEST, HOST_VERSION):
        assert rel in ear_ci_source_paths(), f"ear_ci_source_paths missing {rel}"


def test_fr13822_pytest_pin_includes_fr13626():
    text = _text()
    m = re.search(
        r"python -m pytest -q (.+)",
        text,
    )
    assert m, "workflow missing pytest pin command"
    pin = m.group(1).split("#", 1)[0].strip()
    assert FR13626_TEST in pin, "pytest pin must include FR #13626 hotpatch tests"
    assert FR13822_TEST in pin, "pytest pin must include FR #13822 workflow pins"


def test_fr13822_hotpatch_step_before_artifact_upload():
    text = _text()
    assert HOTPATCH_STEP in text
    hot_idx = text.index(f"- name: {HOTPATCH_STEP}")
    upload_idx = text.index("- uses: actions/upload-artifact@v4")
    publish_idx = text.index("- name: Publish bob-ear net8")
    assert publish_idx < hot_idx < upload_idx, "hotpatch step must run after publish and before upload"
    block = text[hot_idx:upload_idx]
    assert "ExistingEarExe" in block
    assert "bob-ear-hotpatch" in block
    assert "RUNNER_TEMP" in block
    assert "IncludeSourceRevisionInInformationalVersion" in block
    assert "ExistingEarExe missing" in block or "must be named bob-ear.exe" in block


def test_fr13822_hotpatch_refusal_uses_named_build_args_splat():
    """Array splat binds Build-BobEarNet params positionally (Version gets the exe path)."""
    text = _text()
    hot_idx = text.index(f"- name: {HOTPATCH_STEP}")
    upload_idx = text.index("- uses: actions/upload-artifact@v4")
    block = text[hot_idx:upload_idx]
    assert "[hashtable]$BuildArgs" in block
    assert "@BuildArgs" in block
    assert re.search(r"BuildArgs\s*@\{[^\n]*ExistingEarExe", block), (
        "hotpatch refusal probes must splat named Build-BobEarNet args"
    )
    assert "-Argv @" not in block, "use hashtable splat for hotpatch refusal probes"


def test_fr13822_hotpatch_success_paths_cover_fixture_and_ci_artifact():
    """CI must smoke both a synthetic fixture exe and the staged publish artifact."""
    text = _text()
    hot_idx = text.index(f"- name: {HOTPATCH_STEP}")
    upload_idx = text.index("- uses: actions/upload-artifact@v4")
    block = text[hot_idx:upload_idx]
    assert "-ExistingEarExe $fixtureExe" in block
    assert "-ExistingEarExe $artifactExe" in block
    assert "dll FileVersion mismatch on fixture hotpatch" in block
    assert "artifact dll ProductVersion" in block