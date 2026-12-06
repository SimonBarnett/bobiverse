"""FR #13626: derive MSBuild Version for bob-ear.dll host hotpatch from bob-ear.exe."""

from __future__ import annotations

import re

_FILE_VERSION_RE = re.compile(
    r"^(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)(?:[.-].*)?$"
)


def normalize_exe_product_version(raw: str) -> str:
    """Strip whitespace and +source metadata (matches SeatWire.EarProductVersion)."""
    product = (raw or "").strip()
    plus = product.find("+")
    if plus >= 0:
        product = product[:plus].strip()
    return product


def msbuild_file_version(msbuild_version: str) -> str:
    """Windows FileVersion x.y.z.0 for an SDK Version string (prerelease allowed)."""
    base = (msbuild_version or "").strip()
    m = _FILE_VERSION_RE.match(base)
    if not m:
        raise ValueError(f"invalid msbuild version for file version: {msbuild_version!r}")
    return f"{m.group('major')}.{m.group('minor')}.{m.group('patch')}.0"