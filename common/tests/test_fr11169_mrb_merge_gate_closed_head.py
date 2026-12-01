"""FR #11169: mrb_merge_gate refuses merge when the pull is not OPEN."""
from __future__ import annotations

import importlib

import pytest

mrb_merge_gate = importlib.import_module("mrb_merge_gate")


def test_fr11169_pull_is_open_states(monkeypatch):
    assert mrb_merge_gate.pull_is_open("o/r", "1", token="") is None

    monkeypatch.setattr(
        mrb_merge_gate,
        "_fetch_pull_json",
        lambda *a, **k: {"state": "closed", "merged": False},
    )
    assert mrb_merge_gate.pull_is_open("o/r", "2", token="t") is False

    monkeypatch.setattr(
        mrb_merge_gate,
        "_fetch_pull_json",
        lambda *a, **k: {"state": "open"},
    )
    assert mrb_merge_gate.pull_is_open("o/r", "3", token="t") is True


def test_fr11169_assert_merge_refused_when_closed(monkeypatch):
    monkeypatch.setattr(
        mrb_merge_gate,
        "pull_is_open",
        lambda *a, **k: False,
    )

    with pytest.raises(RuntimeError) as exc:
        mrb_merge_gate.assert_mrb_merge_allowed("SimonBarnett/bobiverse", "11163")
    assert "FR #11169 merge refused" in str(exc.value)


def test_fr11169_main_exit_2_on_closed_head(monkeypatch):
    monkeypatch.setattr(
        mrb_merge_gate,
        "pull_is_open",
        lambda *a, **k: False,
    )

    rc = mrb_merge_gate.main(["SimonBarnett/bobiverse", "11163"])
    assert rc == 2