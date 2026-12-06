"""FR #13635: csc4 dialog source scan must not false-positive on regex $ before closing quote."""
from __future__ import annotations

from test_tray_dialogs_828 import DIALOGS, find_csharp6_interpolation_openers


def test_worker_age_regex_line_is_not_interpolation():
    t = (DIALOGS / "BobStatus.cs").read_text(encoding="utf-8-sig")
    assert "WorkerAgeRe" in t
    assert find_csharp6_interpolation_openers(t) == []


def test_detects_real_interpolation_openers():
    line = 'var x = $"hello {name}";'
    assert find_csharp6_interpolation_openers(line) == [line.index('$"')]
    verbatim = 'var y = $@"{x}";'
    assert find_csharp6_interpolation_openers(verbatim) == [verbatim.index('$@"')]


def test_plain_regex_end_anchor_before_quote_not_flagged():
    anchors = (
        r'new Regex(@"^\s+(\d+)m\s*$", RegexOptions.CultureInvariant);',
        'new Regex("^bob-worker(-[0-9a-f]+)?$", RegexOptions.IgnoreCase);',
        'Regex.IsMatch(kv.Key, "^(BOB_)[A-Z]+$")',
    )
    for s in anchors:
        assert find_csharp6_interpolation_openers(s) == [], s


def test_mrb13657_quantifier_m_before_end_anchor_not_interpolation():
    # Regression: `\d+m$"` must not match as `$"` interpolation (alnum before $).
    s = r'new Regex(@"(\d+)m$", RegexOptions.None);'
    assert find_csharp6_interpolation_openers(s) == [], s