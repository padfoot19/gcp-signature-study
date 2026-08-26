"""Verify a frozen GPW v4.11 population-COUNT GeoTIFF against its locked spec.

Re-verification utility for the out-of-tree auxiliary raster frozen under
``data/auxiliary/`` (gitignored). The committed provenance record
``docs/auxiliary/gpw_v4_2015_unwpp_provenance.md`` pins the expected SHA-256 and
the spec this script checks, so a future reader can re-verify the raster they
fetch matches the one used at lock-in.

Usage::

    python scripts/verify_gpw_raster.py data/auxiliary/<raster>.tif

Exits ``0`` iff every check passes: CRS EPSG:4326, 8640 x 4320 at 2.5 arc-minute,
a single float32 band with a nodata sentinel, and a global valid-cell sum in the
world-population range — the population-COUNT vs density discriminator (a per-km²
density raster does not sum to world population). Non-zero, listing the failing
checks, otherwise. Prints the SHA-256 either way.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np
import rasterio

#: Locked spec for the GPW v4.11 2.5 arc-minute global grid.
EXPECTED_EPSG: int = 4326
EXPECTED_WIDTH: int = 8640
EXPECTED_HEIGHT: int = 4320
EXPECTED_RES_DEG: float = 2.5 / 60.0  # 2.5 arc-minute in degrees

#: 2015 world population is ≈ 7.3–7.4 billion; the UN-adjusted COUNT sums to it.
#: A generous band still excludes any per-km² density raster (orders smaller).
WORLD_POP_LOW: float = 6.5e9
WORLD_POP_HIGH: float = 8.0e9


def sha256(path: Path) -> str:
    """Return the hex SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


#: SHA-256 of the exact raster used at lock-in, from
#: ``docs/auxiliary/gpw_v4_2015_unwpp_provenance.md``. Checked, not merely printed:
#: every other check here — EPSG 4326, 8640x4320, one float32 band, a nodata sentinel,
#: 2.5 arc-minute resolution, a global sum in [6.5e9, 8.0e9] — is satisfied by the GPW
#: v4.11 **2010** (sum 6.9e9) and **2020** (7.8e9) count rasters as well as by the 2015
#: one. The digest is the only datum that discriminates the vintage, and until 2026-08-25
#: it was computed and discarded while the script printed "OK: all checks passed"
#: (`/code-review max`). Set to None only if the frozen raster is ever re-pinned, and
#: update the provenance record in the same commit.
EXPECTED_SHA256: str = "c5cfb61df2b783ef320e54c9ec2cccec9b023c245210e6b2d7d187e61f35ec96"


def verify(path: Path) -> list[str]:
    """Check ``path`` against the GPW v4.11 count spec; return failure messages.

    An empty list means every check passed.
    """
    failures: list[str] = []
    with rasterio.open(path) as ds:
        epsg = ds.crs.to_epsg() if ds.crs is not None else None
        if epsg != EXPECTED_EPSG:
            failures.append(f"CRS EPSG {epsg} != {EXPECTED_EPSG}")
        if (ds.width, ds.height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
            failures.append(
                f"dimensions {ds.width}x{ds.height} != {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}"
            )
        if ds.count != 1:
            failures.append(f"band count {ds.count} != 1")
        if ds.dtypes[0] != "float32":
            failures.append(f"dtype {ds.dtypes[0]} != float32")
        if ds.nodata is None:
            failures.append("nodata sentinel missing")
        if not all(abs(float(r) - EXPECTED_RES_DEG) < 1e-6 for r in ds.res):
            failures.append(f"resolution {ds.res} != {EXPECTED_RES_DEG} deg (2.5 arc-minute)")
        band = np.asarray(ds.read(1), dtype=np.float64)
        nodata = ds.nodata

    valid = band[np.isfinite(band)]
    if nodata is not None:
        valid = valid[valid != float(nodata)]
    valid = valid[valid >= 0.0]
    total = float(valid.sum())
    if not WORLD_POP_LOW <= total <= WORLD_POP_HIGH:
        failures.append(
            f"global valid-cell sum {total:,.0f} outside the world-population range "
            f"[{WORLD_POP_LOW:.1e}, {WORLD_POP_HIGH:.1e}] — not a population COUNT?"
        )
    return failures


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: print SHA-256, run the checks, return an exit code."""
    parser = argparse.ArgumentParser(description="Verify a frozen GPW v4.11 count GeoTIFF.")
    parser.add_argument("raster", type=Path, help="Path to the GeoTIFF to verify.")
    args = parser.parse_args(argv)
    path: Path = args.raster

    if not path.exists():
        print(f"ERROR: {path} does not exist", file=sys.stderr)
        return 2

    digest = sha256(path)
    print(f"SHA-256: {digest}")
    # Identity FIRST, before `verify` touches the file with rasterio. If this is the wrong
    # file, that is the answer, and it is also the only check that survives the file not
    # being a readable raster at all — `verify` raises on that rather than returning a
    # failure, so a later placement would simply never run.
    if digest != EXPECTED_SHA256:
        print(f"FAIL: {path}")
        print(
            f"  - SHA-256 {digest} != the frozen raster's {EXPECTED_SHA256} — this is a "
            "DIFFERENT file. The remaining checks are NOT discriminating: EPSG 4326, "
            "8640x4320, one float32 band, 2.5 arc-minute and a global sum in "
            "[6.5e9, 8.0e9] all pass for the GPW v4.11 2010 (6.9e9) and 2020 (7.8e9) "
            "count rasters too."
        )
        return 1
    failures = verify(path)
    if failures:
        print("FAIL — GPW raster does not match the locked spec:", file=sys.stderr)
        for message in failures:
            print(f"  - {message}", file=sys.stderr)
        return 1
    print("OK: all GPW v4.11 count-raster checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
