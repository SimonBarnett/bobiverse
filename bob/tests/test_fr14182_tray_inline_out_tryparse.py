"""FR #14182: BobDialogsCommon must compile under .NET Framework 4 csc (C# 5)."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import REPO

COMMON_CS = REPO / "bob" / "tray" / "dialogs" / "BobDialogsCommon.cs"

# C# 7+ inline out declarations in expressions break Framework 4 csc (CS1525).
_INLINE_OUT_IN_TRY_PARSE = re.compile(
    r"TryParse\s*\([^)]*,\s*out\s+int\s+\w+\)",
)


def test_fr14182_no_inline_out_int_in_try_parse_expressions():
    text = COMMON_CS.read_text(encoding="utf-8-sig")
    hits = _INLINE_OUT_IN_TRY_PARSE.findall(text)
    assert not hits, f"inline out int in TryParse is not csc4-safe: {hits}"