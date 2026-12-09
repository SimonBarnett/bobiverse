"""MRB #14226: coded catalog rows use the code label, not a second 1) index."""
from __future__ import annotations

import builds_catalog as bc


def test_mrb14226_format_catalog_coded_row_label_not_positional_index():
    entry, why = bc.validate_entry(
        {
            "name": "1.1 Jeeves MSI",
            "code": "1.1",
            "yml": "SimonBarnett/bobiverse:.bobiverse/build-jeeves-msi.yml",
            "output": r"D:\Temp\out",
            "install": "fleet",
            "dep": ["1.1.1", "1.1.2"],
            "version": "0.1.40",
            "ref": "main",
        }
    )
    assert why == "" and entry is not None
    row = bc.format_catalog_lines([entry])[1]
    assert row.startswith("    1.1 ")
    assert "1) 1.1" not in row
    assert "1) Jeeves" not in row


def test_mrb14226_format_catalog_deep_code_indents_by_dot_depth():
    entry, why = bc.validate_entry(
        {
            "name": "1.1.1 Jeeves exe",
            "code": "1.1.1",
            "yml": "SimonBarnett/bobiverse:.bobiverse/build-jeeves-exe.yml",
            "output": r"D:\Temp\out",
            "install": "walrus",
        }
    )
    assert why == "" and entry is not None
    row = bc.format_catalog_lines([entry])[1]
    assert row.startswith("      1.1.1 ")
    assert "1) 1.1.1" not in row


def test_mrb14226_format_catalog_uncoded_row_keeps_positional_index():
    entry, why = bc.validate_entry(
        {
            "name": "Legacy row",
            "yml": "SimonBarnett/bobiverse:.bobiverse/build.yml",
            "output": r"D:\Temp\out",
            "install": "walrus",
        }
    )
    assert why == "" and entry is not None
    row = bc.format_catalog_lines([entry])[1]
    assert row.startswith("  1) Legacy row ")