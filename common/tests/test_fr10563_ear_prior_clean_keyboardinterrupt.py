# -*- coding: utf-8 -*-
"""FR #10563: bob-ear must not PYI-crash when NSSM stops during prior-clean."""

from __future__ import annotations

from pathlib import Path
import types

import pytest

IRC_AGENT = Path(__file__).resolve().parents[1] / "scripts" / "irc_agent.py"


def test_fr10563_clean_crashed_priors_swallows_keyboardinterrupt(monkeypatch):
  import importlib.util

  spec = importlib.util.spec_from_file_location("irc_agent", IRC_AGENT)
  assert spec and spec.loader
  mod = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(mod)

  logs: list[str] = []
  monkeypatch.setattr(mod, "info", lambda msg: logs.append(str(msg)))

  def _boom(*_a, **_k):
    raise KeyboardInterrupt()

  fake_prior = types.SimpleNamespace(clean_priors=_boom, is_bob_builder_nick=lambda _n: False)
  monkeypatch.setitem(
    __import__("sys").modules,
    "prior_irc",
    fake_prior,
  )

  mod.clean_crashed_priors("bob-flamingo", "C:/ai/bob/home", once=False)
  assert any("FR #10563" in line for line in logs)


def test_fr10563_main_keyboardinterrupt_handlers_pinned():
  text = IRC_AGENT.read_text(encoding="utf-8")
  assert "FR #10563" in text
  main_block = text.split("def main", 1)[1].split('if __name__ == "__main__"', 1)[0]
  assert "except KeyboardInterrupt" in main_block
  tail = text.split('if __name__ == "__main__"', 1)[1]
  assert "except KeyboardInterrupt" in tail
  prior = text.split("def clean_crashed_priors", 1)[1].split("def main", 1)[0]
  assert "except KeyboardInterrupt" in prior