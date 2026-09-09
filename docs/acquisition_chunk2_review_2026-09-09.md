# `acquisition/` chunk 2 review — 2026-09-09

**Chunk:** `download.py`, `parse.py`, `_gcp_format.py` and their mirrored tests. 2,923 lines
at round start (`cdfa405`), ~4,900 at close (`1a8d583`) — the growth is tests.

Eight lenses run one at a time, plus the mutation harness. All eight fired; every
precondition was computed before spending anything.

## 0. Summary

**55 lens findings, plus 5 real gaps from the mutation harness.** The surface began with
**zero** registered commitments — as chunk 1's did — and closes with six, four of them open
protocol questions rather than fixes.

| # | lens | findings | of which against this round's own earlier fixes |
|---|---|---|---|
| 1 | `review-commitments` | 7 | — |
| 2 | `review-claims` | 7 | 1 |
| 3 | `review-invariants` | 8 | — |
| 4 | `review-seams` | 7 | 2 |
| 5 | `review-reuse` | 5 | 3 |
| 6 | `review-conformance` | 6 | 3 |
| — | mutation harness | 421 mutants, 320 detected (**77.1 %**) | 4 of 5 |
| 7 | `review-test-vacuity` | 7 | 7 |
| 8 | `review-linear` | 8 | 7 |

**23 of 55 — 42 % — are against fixes made earlier in the same round**, against chunk 1's
20 of 52 (38 %). The rate is not falling.

## 1. The findings that move something

Both axes per `review_process.md` §5a.

| # | finding | class |
|---|---|---|
| K2 | **A registry id cited before it existed.** `clean.py` and a test both name `s1-rotten-egg-exclusion`; `git log --all -S` shows it never existed. Added by chunk 1 eighteen hours earlier. The gate checks entries against code and has no way to check code against entries | `E2 · verdict · latent` + `E5 · record · actual` |
| K1/K5 | §4.1's span existed in no constant and bound no fetch (a 2020 request succeeded); and a whole missing year reported `n_failed = 0`, because `n_requested` counts what the manifests **enumerated** | `E2 · verdict · latent`, `E3 · verdict · latent` |
| I3 | **A mid-file epoch defeats the guard written for exactly that.** `_check_payload_matches_named_day` read type-11 *declared* span, not the type-13 rows — a two-element sample of the population it bounds | `E3 · number · latent` |
| I1/S2 | A total outage answering HTTP 200 reported `is_complete = True` over 6,362 days; and `.csv.gz` was a filename, not a check — a 1,055-byte "under repair" page cleared the byte floor and was stored under the canonical name | `E3 · verdict · latent` |
| S1 | **Round 3 closed the double-count direction of cross-listing and left the one that loses days** — two of three days vanished with every completeness signal reading clean | `E3 · verdict · latent` |
| L2 | **Round 5's consolidation was cosmetic**: `HTTPError` is a `RequestException`, so the retryable band decided nothing and 403/429 were retried as 500 | `E4 · none · latent` |
| L1 | Round 5 closed the write side of the gzip question and left the read side, so `resume` still skipped corrupt files on byte count | `E3 · verdict · latent` |
| I2, F1 | **Filed, not decided** — a trial sum outside `[0, 200]` moves the composite from Z = 1.51 to the 38.47 clamp, and §4.2 is silent on values the generator cannot produce; five leap seconds fall in the span and the code survives **neither** representation, the first costing the whole archive | `E1 · number · latent`, `E3 · none · latent` |

## 2. What this round is really about

**A fix that closes one side of a symmetric question is the modal defect here.** Round 3
guarded the write side of `min_size_bytes` after finding the read side guarded; round 5
guarded the write side of the gzip question and left the read side; round 5's dedup closed
the double-count direction of manifest cross-listing and left the data-losing one; round 6
fixed doc-comment *adjacency* and did not look at banner *scope*. Each fix was correct and
each left the mirror open — and in three cases the fix's own comment described the
remaining half in the past tense.

The second pattern is **anti-vacuity machinery that shares no code with what it guards.**
Both oracles found by round 7 re-typed the predicate they were validating rather than
calling it, so weakening the real assertion left the oracle green. The doc-comment guard
built in round 6 to prevent a recurring defect mechanically opened one file, while two of
the three incidents it cited had happened in another.

## 3. What this round did NOT do

- **The E1 surface is unchanged at 33.** §4.1/§4.2/§6.8 were opened, not reconciled.
- **Four open protocol questions filed, none decided** — `s1-trial-sum-support-bound`,
  `s1-leap-second-representation`, `s1-archive-acquisition-endpoint` (an amendment is
  owed), `s1-archive-span`'s missing driver.
- **Three seams recorded and not fixed** — the encoding asymmetry (hard-coded UTF-8 in,
  process locale out), `DAILY_URL_TEMPLATE`'s zero production references, silently-dropped
  manifest anchors.
- **`registry.py` is untouched** — chunk 3.

## 4. What this round got wrong

- **I destroyed three of my own fixes** by reverting a power-check mutation with
  `git checkout --` while `download.py` held uncommitted work. The `cp`-backup pattern used
  everywhere else restores the *working* state; `checkout` restores HEAD.
- **An interrupted agent left a mutation in the tree** (`DEFAULT_USER_AGENT = "MUTANT-UA/9.9"`),
  caught on the next `git status`. Every lens does apply-measure-revert on the live tree, so
  an interrupted one leaves a mutant that reads as ordinary uncommitted work.
- **A test written to kill a mutant was masked by a guard downstream of it** — a 403 with a
  nine-byte body is rejected by the content guards before the status check is reached.
- **A stale `__pycache__` reported a failure the source did not contain**, and I nearly
  reported a mutation regression that was an artefact of changing `--timeout` between runs.
- **Two string-escape slips** where a `\n` in a heredoc became a real newline and broke a
  literal; and my first fix for the doc-comment oracle did not kill its mutant, because the
  scenario was insensitive to the change.

## 5. Carried forward to chunk 3 (`registry.py`)

Verified: `_parse_include` is case-sensitive, so `"YES"` and `"yes"` raise where `"Yes"`
parses — the same defect round 3 of chunk 1 fixed on the *recipe* cell and not the *include*
cell, across ~500 hand-maintained rows. `registry_to_json` emits `schema_version: 2` that
nothing reads. `EventRecord.windows` documents "always at least one window", falsified three
ways by in-chunk work. `pred_formal.html` is the last of the five GCP sources absent from
`test_provenance_audit.md` §12.1, so `review-conformance` fires there too.

## 6. Measurements

`docs/phase1_diagnostics.md` 2026-09-09, fourth entry (the mutation campaign and its
survivor adjudications). The conformance round's eleven verified-conformant clauses and four
archive-gated ones are in the round-6 commit body.
