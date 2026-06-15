# Auxiliary data provenance — GPW v4.11 UN WPP-Adjusted Population Count (2015, 2.5′)

Frozen lock-in record for the §6.9.2 population-density confound raster — the
GCAM-codebook-style freeze: the raster itself is large and lives **out-of-tree**
under gitignored `data/auxiliary/`, and *this committed record* is the in-repo
anchor (SHA-256-pinned, re-verifiable). Captured manually from NASA SEDAC
(Earthdata-authenticated; not fetchable by tooling) on **2026-06-15**.

## Product identity

| field | value |
|---|---|
| Collection | Gridded Population of the World, v4 (GPWv4), CIESIN/SEDAC |
| Data set | **UN WPP-Adjusted Population Count, Revision 11** |
| Year | **2015** |
| Resolution | 2.5 arc-minute (0.0416667°) |
| Format | GeoTIFF (single-file, CRS embedded — no `.prj` sidecar) |
| DOI | **10.7927/H4PN93PB** — UN WPP-Adjusted Population Count, v4.11 *(confirm against the SEDAC landing page; the in-download readme is generic and carries no DOI. NB the base/unadjusted Population Count is a different product, DOI 10.7927/H4JW8BX5 — **not** this file.)* |
| SEDAC set | https://sedac.ciesin.columbia.edu/data/set/gpw-v4-population-count-adjusted-to-2015-unwpp-country-totals-rev11 |
| Documentation | https://sedac.ciesin.columbia.edu/data/collection/gpw-v4/documentation |

## Frozen file (out-of-tree)

| field | value |
|---|---|
| Path | `data/auxiliary/gpw_v4_population_count_adjusted_to_2015_unwpp_country_totals_rev11_2015_2pt5_min.tif` (gitignored — `data/` is not committed; no git-lfs in this repo) |
| Filename | canonical SEDAC name, kept verbatim |
| Size | 27,940,879 bytes |
| **SHA-256** | `c5cfb61df2b783ef320e54c9ec2cccec9b023c245210e6b2d7d187e61f35ec96` |
| Downloaded zip | `gpw-v4-population-count-adjusted-to-2015-unwpp-country-totals-rev11_2015_2pt5_min_tif.zip` (also contained a generic `…_tif_readme.txt`, kept alongside, out-of-tree) |

## Verification (the freeze gate — all passed)

Run with `rasterio 1.4.4` on 2026-06-15:

| check | observed | verdict |
|---|---|---|
| driver | `GTiff` | ✓ valid GeoTIFF |
| CRS | EPSG:4326 (WGS84) | ✓ |
| dimensions | 8640 × 4320 | ✓ 2.5′ global (not 30″ = 43200×21600, nor 15′ = 4320×2160) |
| bands / dtype | 1 band, float32 | ✓ single float band |
| nodata | −3.4028230607370965e+38 | ✓ float32 sentinel |
| bounds | [-180, 180] × [-90, 90] | ✓ global |
| resolution | 0.0416667° (= 2.5′) | ✓ |
| valid cells | 9,040,759 | — |
| value range | min 0.0, max 1,415,991.5 (per 2.5′ cell) | ✓ per-cell totals |
| **count-vs-density** | **global valid-cell sum = 7,349,320,704 ≈ 7.35 billion = UN WPP 2015 world population** | ✓ population **COUNT** (a per-km² density raster does not sum to world population) |

**Re-verification:** `python scripts/verify_gpw_raster.py data/auxiliary/gpw_v4_population_count_adjusted_to_2015_unwpp_country_totals_rev11_2015_2pt5_min.tif` (committed; exits 0 iff the spec above and the COUNT global-sum check pass). Compare the printed SHA-256 against this record.

## Deviations from the currently-locked protocol (recorded, not silently applied)

- **Year.** Pre-registration §6.9.2 and Appendix A lock the **year-2000** snapshot
  (`data/auxiliary/gpw_v4_2000.tif`). This freeze is **2015**, per operator
  decision; the §6.9.2 year (and the `gpw_v4_2000.tif` filename in Appendix A)
  are to be reconciled in the **pending §6.9.2 amendment** (a future chunk). The
  pre-reg's own rationale — "rank-order of egg-site population is stable across
  the archive period, so a fixed snapshot suffices; per-year is a documented
  robustness option" — supports either year for the proximity regressor.
- **Product variant.** §6.9.2 says only "GPW v4 raster"; the operator chose the
  **UN WPP-Adjusted** Population Count (rescaled to UN national totals) over the
  base Population Count. For a log-population-within-100 km *proximity* regressor
  the two differ only by modest per-country multipliers; recorded for the
  amendment.
- **Dependency.** `rasterio` was added to `[project] dependencies` for raster
  I/O (this verification + the §6.9.2 per-egg extraction). It is pipeline-relevant;
  the formal dependency-amendment line rides with the §6.9.2 amendment.

## Not captured this chunk

The companion **data-quality layer** and the **documentation PDF/xlsx** are
separate SEDAC downloads; they were not supplied and are not frozen here. The
per-egg 100 km population extraction (§6.9.2 proper) waits on the locked egg
roster from the restored archive and is out of scope.
