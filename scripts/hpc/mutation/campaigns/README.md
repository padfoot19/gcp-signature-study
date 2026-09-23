# Chunk-campaign task scripts, as deployed

The per-stage PBS scripts each chunk mutation campaign actually ran, copied from Atlas
(`~/mutxfer_<name>/`, `~/mut_c2.pbs`) byte for byte on 2026-09-23. They are records, not
templates: each pins its own clone, commit and output directory.

They are committed because a campaign's rate depends on selection parameters — the coverage
map, `GCPSIG_MAX_COVERING_TESTS`, the budget — that until now lived only in prose, and the
prose was wrong at least once: `l2/` chunk 2's record did not say its mutants ran at the
default cap of 8 (`docs/study2_l2_diagnostics.md`, 2026-09-13 third entry, corrected
2026-09-23). `campaign_parallel.pbs` runs the three stages of one campaign as one job.

| campaign | commit | stages here | cap |
|---|---|---|---|
| `acq1` — Study-2 `acquisition/` chunk 1 | `f6656e4` | covmap, merge + baseline, mutants | lifted (`=0`) |
| `acq2` — Study-2 `acquisition/` chunk 2 | `e3e6591` | covmap, merge + baseline, mutants | lifted (`=0`) |
| `l2c2` — `l2/` chunk 2 | `9e8de70` | mutants only | **default 8** |

Not retained anywhere: `l2/` chunk 1's scripts (its record states the cap was lifted, and
every covering set there was 7, so the cap could not bite), and every campaign run on the
laptop — `alternatives/`, `audit/`, `network/`, `streaming/` chunks 1–2, Study-1
`acquisition/` chunk 3 — whose commands were not recorded.
