# `acquisition/` chunk 1 review — 2026-09-09

**Chunk:** `src/gcpsig/acquisition/clean.py`, `src/gcpsig/acquisition/validate.py` and their
mirrored tests. 3,284 lines at round start (`aafb649`), 4,594 at close (`c878529`) — the
growth is tests this round added.

**Eight lenses, one at a time, plus the mutation harness.** All eight fired; every
precondition was computed before spending anything.

## 0. Summary

**52 findings.** The surface began with **zero** registered commitments — a registry-keyed
sweep of Phase 1 would have returned an empty set and reported it clean, which is the exact
shape §6.7 was in when the `network/` round opened it. It closes with six.

Two findings move a reported number and one moves a verdict; the rest are split between
robustness on the §11 path and the record. **The dominant pattern of this round is
self-inflicted:** **20 of the 52 lens findings are against fixes made earlier in the same
round**, and the mutation harness caught three more.

| # | lens | findings | of which against this round's own earlier fixes |
|---|---|---|---|
| 1 | `review-commitments` | 7 | — |
| 2 | `review-claims` | 8 | 4 |
| 3 | `review-invariants` | 8 | — |
| 4 | `review-seams` | 8 | 1 |
| 5 | `review-reuse` | 5 | 2 |
| 6 | `review-conformance` | 1 | — |
| — | mutation harness | 296 mutants, 244 killed (**82.4 %**) | 3 of 8 newly-killed |
| 7 | `review-test-vacuity` | 7 | 7 |
| 8 | `review-linear` | 8 | 6 |

## 1. Tier 0 — the findings that move something

Both axes per `review_process.md` §5a. Rounds 1–3 predate that rule (it landed mid-round);
their stakes are assigned here from the registry entries and measurements they produced.

| # | finding | class | evidence |
|---|---|---|---|
| I1 | **Recipe #2 scores coverage, not deviation.** `W = Σz/√900` divides by the *nominal* 900 while the sum spans only the measured seconds, so `E[W²] = k/900`. chi²/df **1.02 / 0.92 / 0.49 / 0.11** at coverage 1.0 / 0.9 / 0.5 / 0.1, against Recipe #1's flat 1.00. All-NaN scores identically to perfect data. Priced at **+0.79 Z** against a ±0.05 gate band | `E1 · verdict · latent` | `[M]` |
| L1 | **`composite_z` returned a bare ±inf**, while the docstring written the same morning claimed a ±38.44 ceiling. Its sibling clamps both log routes at `5e-324`; this clamped neither — and the sibling *manufactures* the input, every floor-deflated event returning exactly `19.29972239093449`. At N = 388: 10 such events → −8.58, 20 → −17.31, **50 → −inf** | `E3 · verdict · latent` | `[M]` |
| S1 | **A day filed by filename, read by timestamp.** `clean_archive` partitions on the filename year; every reader partitions on the timestamp year; nothing checked the join. A day violating it does not fail — it *disappears*, counted by `days_processed` and reachable from neither reader | `E3 · verdict · latent` | `[M]` |
| K1/K3 | §11's gate has a trigger and a consequence; only the trigger is built. Its tolerance is unfixed by the protocol, and the implemented 0.05 is **ten times** the rounding tolerance of a three-sig-fig figure | `E1 · verdict · latent` | `[V]` |
| K2 | §4.2's *">30 % null trials → excluded from the formal analysis"* is implemented **nowhere** | `E2 · verdict · latent` | `[M]` |
| L2 | The Recipe-#2 **lower** tail collapses too, and only the upper one disclosed its onset: chi²/df ≤ 0.036 at df 600, ≤ **0.57** at 10800, ≤ 0.89 at 232800 | `E3 · number · latent` + `E5 · record · actual` | `[M]` |
| S6 | `"out_of_bound" in df.columns` read as *optional* for a column the schema declares unconditionally, collapsing the two §8 arms silently: 20 of 20 values retained where the schema-complete archive retained 15 | `E3 · number · latent` | `[M]` |
| S3/R1 | The §11 cut has **two** endpoints; round 1 pinned the one §11 leaves open and not the one it fixes verbatim, then the pins asserted the *signature default* while the only call sites overrode it with literals | `E2 · verdict · latent`, `E4 · verdict · latent` | `[M]` |

## 2. What the round is really about

**Fixes carrying defects is not an anecdote here; it is the modal outcome.** Round 2 found
four of round 1's own corrections undischarged. Round 4 found round 1 had pinned the wrong
endpoint. Round 5 found the spec block went stale *in the commit whose message celebrated
the other copy's gate catching exactly that*. The mutation campaign found round 4's guard
had both halves of its condition fired at once by a single test, so neither was pinned.
Round 7 found seven assertions that could not fail, all written in rounds 4–6. Round 8 found
two of round 7's *anti-vacuity* assertions were themselves vacuous, and that round 7's count
was wrong.

That is eight consecutive instruments each catching the previous one. The lesson the round
records is not "be more careful" — it is that **serial lenses with a mandatory verification
step are the mechanism that makes this recoverable**, and that a round's own write-up is the
least trustworthy artefact it produces.

## 3. What this round did NOT do

- **The E1 surface is unchanged at 33.** §4.2 and §11 were *opened*, not reconciled: this
  round registered six commitments where there were zero, but neither section was walked
  commitment-by-commitment. Claiming a burn-down here would be wrong.
- **Four open protocol decisions are filed, not settled** — `s1-recipe2-coverage-bias`,
  `s1-phase1-reproduction-tolerance`, `s1-high-null-event-exclusion`,
  `s1-clean-archive-output-scope`. All are §9-stage decisions; measuring a cut and moving it
  are two acts.
- **No real-archive number was produced or checked.** The §11 reproduction stays gated on the
  archive returning; the conformance work is a null-calibration argument about the
  composition, not a reproduction of Z = 7.31.
- **Chunks 2 and 3 are untouched** — `download.py` + `parse.py` + `_gcp_format.py` (2,923
  lines) and `registry.py` (2,020).

## 4. What this round got wrong

Kept because a round with no such section has not looked.

- **The precondition sweep I computed for `review-reuse` was wrong on both items.** I
  reported `PARQUET_SCHEMA` as re-typed in `controls/synthetic.py` and `_FILENAME_RE` as
  duplicated in Study 2. Neither is true — the first is an import, the second a different
  grammar. I had grepped symbol names, which counts importers as duplicates. The lens
  falsified both and found the real duplications one level over.
- **I reported "7 of 30 cells" for the vacuity finding; it is 6.** Round 8 recounted.
- **A test I wrote to close vacuity was a tautology** (`str.index(x) <= str.index(x, off)`),
  and another accepted `-inf == -inf` in 3 of 6 cells — including the exact value it was
  written to reject.
- **I introduced L7's defect while fixing L7**, putting `LOG_P_FLOOR` between
  `COMPOSITE_DF_PER_EVENT`'s doc-comment and its declaration.
- **L1's fix initially had no test** — the code was changed and the suite stayed green,
  which is the same failure the mutation campaign had caught hours earlier.
- Two verification steps were themselves wrong first time: `zip(..., strict=True)` on a
  deliberately ragged pairing, and a mutation that silently hit a docstring instead of the
  code line, which made a kill-check read as a survival.

## 5. Carried forward

To the **registry round** (`registry.py`, chunk 3): `_parse_include` is case-sensitive, so
`"YES"` raises where `"Yes"` parses — the same defect round 3 fixed on the *recipe* cell and
not the *include* cell, across ~500 hand-maintained rows (verified). `registry_to_json`
emits `schema_version: 2` that nothing reads (verified). `EventRecord.windows` documents
"always at least one window", falsified three times over by in-chunk work.

To the **raw-file round** (`parse.py`, chunk 2): `load_raw_day` checks first/last epochs and
the count but never contiguity, so a gapped day passes; `_gcp_format.BAD_DAYS_SHORT` is
declared and unread (verified); `clean_archive` silently `continue`s on a globbed file whose
name the regex rejects while `load_raw_day` raises on the same name.

## 6. Measurements

`docs/phase1_diagnostics.md` 2026-09-09, three entries: Recipe #2's coverage bias; the
`recipe.html` conformance audit and null calibration; the mutation campaign and its
survivor adjudications.
