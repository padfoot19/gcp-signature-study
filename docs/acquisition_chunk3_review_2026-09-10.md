# `acquisition/` chunk 3 — review round, 2026-09-09/10

**Surface:** `src/gcpsig/acquisition/registry.py` (862 lines at open, 1,382 at close),
`src/gcpsig/acquisition/__init__.py` (135), `tests/acquisition/test_registry.py` (56 tests at
open, 89 at close), `configs/event_window_overrides.json`, `tests/fixtures/registry_sample.{html,json}`.

**Commits:** `cd16e4f` … `a05b4cb`, eight of them, one per lens plus the mutation harness.
Opened at `fda110c` (chunk 2 close).

**60 findings.** 23 of them — **38%** — were against code or prose a *chunk-3* commit had
introduced or last edited. See §2 for why that number is not comparable to the ones chunks 1
and 2 reported.

---

## 1. The headline

**An override could inject events into a registry where nothing failed to parse.** Round 1's
K1 fix wrote the §5.2 admissibility rule as *"it left a `ParseError`, **or** no record with
that id is present at all"*. Absent is not failed: an id in neither `events` nor
`parse_errors` did not fail to parse, it is simply not in the document. Measured through the
production entry point with the production default overrides path, a registry page whose
`<tbody>` was **empty** loaded as **two accepted events** — ids 25 and 351, one spanning 30
days, one carrying eleven windows, `parse_errors=()` — and `reproduce_stouffer_z` scored
them. A total parse outage was indistinguishable from a healthy small registry, in the
direction that fabricates events (finding I1, round 3).

That defect has four quadrants and this chunk closed them one at a time, in four separate
rounds, each round finding the previous round's blind spot:

| id in `events`? | matching `ParseError`? | before the chunk | closed by |
|---|---|---|---|
| yes | no | rewrote a cleanly-parsed window **719×** | K1, round 1 |
| no | yes | injects — the intended §5.2 route | correct throughout |
| yes | yes | rewrote the clean row and deleted the real failure | I3, round 3 |
| no | no | **injected into a document that never had the row** | I1, round 3 |
| — | two failed rows sharing an id | repaired one, cleared **both** errors | **L1, round 8** |

The last row is the one worth dwelling on. K6 (round 1) counts id collisions among *parsed*
rows; I3 (round 3) added the cross-stage case. Neither counted collisions among the *failed*
rows — and `_maybe_int` deliberately maps both `25` and `25*` to id 25, which is the mapping
finding I5 pinned and the premise K6 argues from. So the guard built to refuse an ambiguous
repair had a fourth quadrant nobody enumerated until the last lens of the round.

## 2. What this round got wrong

Recorded first, because the write-up's "what this round fixed" is a claim about the
repository and is checked by nobody (`review_process.md`).

- **The self-inflicted counts in the per-round commit messages are looser than this
  document's, and the cross-chunk trend is not trustworthy.** Chunk 1 reported 38%, chunk 2
  42%, and the round commit bodies here would total 43% — but no chunk wrote down its
  counting rule, and the rounds of this chunk did not all use the same one. Round 2's body
  says "four are against round 1's own comments"; four round-1 claims were *audited* and
  three became findings. Round 4's "five" counts a chunk-1 fix landed the same day.

  Fixing the rule to **"the finding's target was introduced or last edited by a commit in
  this chunk"** gives **23 of 60 = 38%**: rounds 2–8 contributing 3, 3, 4, 4, 1, 3 and 5.
  Under the looser "written during today's work" reading it is 26 of 60 = 43%. Both are
  reported because neither can be checked against chunks 1 and 2, whose figures were produced
  without a stated rule. **The honest claim is that the rate is high and stable around
  two-fifths, not that it is rising** — and the mechanism is visible in the table above: a fix
  that closes one quadrant of a guard leaves the others looking closed.
- **Round 4's commit message states a false count.** It says the window-ordering guard was
  "reached by all four constructors". It counted three — the two text parsers share one
  helper — and `_event_from_override` reached none of the three checks hoisted that day
  (finding R2). The test whose docstring claimed "a fifth one cannot be added and quietly
  miss both checks" enumerated three of four.
- **Round 3 asserted `download.py:422` uses `end <= start`.** It uses `<`, because its range
  is inclusive exactly like the registry's — so `_check_window_order`'s comparison follows a
  precedent one module over rather than dissenting from two (R6). The same paragraph also
  called #48's 20-minute epoch "1,199 s", which is `end - start`; the inclusive reading gives
  1,200 one-second rows.
- **Round 2 wrote the I1 defect into the config file as a rule.** The `_comment` rewritten
  that round offered "supplements an event absent from the registry" as an admissibility
  condition — which is the defect, not the contract (S6, then L2).
- **Round 4 added a labelling helper that could never fire.** `_named` caught
  `AssertionError`; a failing `pytest.raises` raises `_pytest.outcomes.Failed`, which is not
  an `AssertionError` and not even an `Exception`, and `with A, B:` closes B before A raises
  anyway. Its `# pragma: no cover` suppressed the always-zero branch that would have shown it
  (V5).
- **Round 6's own diagnostics entry named the wrong mechanism.** It said no fixture puts
  `<br>` in a Recipe cell; the fixture has 29 `<br/>`, 20 of them in Recipe/Statistic cells.
  The real reason no fixture could catch the dropped substitution is *source indentation*
  (V4). The wrong mechanism mattered: it invites deleting the synthetic test as redundant.
- **Three of four `validate.py:NNN` citations were broken by this chunk's own commits** —
  one round added 7 lines to that file and another removed 5. Round 5 audited one of those
  very paragraphs for its *operator* and did not re-resolve the ordinal beside it (L5).
- **Process failure.** In round 7 a scratchpad path was computed wrongly and two `cp`
  restores silently failed, leaving the working tree mutated. The next `git status` caught
  it; the diff was exactly the two mutations and the backup was byte-identical to `HEAD`, so
  nothing was lost. The rule already said `cp` back — it now also says *verify the restore by
  md5 before moving on*, which round 8 did.

## 3. Per-lens yield

| # | lens | findings | target last edited by a chunk-3 commit |
|---|---|---|---|
| 1 | commitments | 8 | — (first lens) |
| 2 | claims | 9 | 3 |
| 3 | invariants | 8 | 3 |
| 4 | seams | 8 | 4 |
| 5 | reuse | 7 | 4 |
| 6 | conformance | **did not fire** | — |
| — | mutation harness | 6 | 1 |
| 7 | vacuity | 6 | 3 |
| 8 | linear | 8 | 5 |
| | **total** | **60** | **23 (38%)** |

**`review-conformance` did not fire, and the precondition is recorded rather than stretched.**
`registry.py` cites no external work — its `References` block names two internal documents —
and its entire import set is `json`, `logging`, `re`, `collections.abc`, `dataclasses`,
`datetime`, `pathlib`, `typing` and `bs4`. There is no numerical method code for the lens to
audit. Chunks 1 and 2 fired it against `recipe.html` and `basket_CSV_v2.html` because those
surfaces had published methods behind them; this one does not. That is the lens's precondition
working, not the lens failing.

## 4. The mutation campaign, and how it was being read

199 mutants over `registry.py` at `--timeout 300` (chunk 1's value; chunk 2's 120 once faked a
regression). Two errors, 197 evaluable. Full record in `docs/phase1_diagnostics.md`.

The first thing the campaign found was a defect in *its own reading*. For all 199 mutants the
harness selected exactly one file — the module's mirror test, which is what `select_tests`
falls back to when no coverage map is passed. *(Corrected 2026-09-23, claims lens C8: this read "`run_slice.py`'s `_cap` selects only the mirror". `_cap` keeps the nearest eight covering files; mirror-only selection is what `select_tests` falls back to when a run passes no `--covmap` — or a map naming only the mirror; the campaign's command was not recorded.)* So `survived` meant *survived its mirror*, not *survived its
package*. Re-running every survivor against the whole `tests/acquisition` tree flipped one
immediately: inverting `check_include_status_consistency` was reported survived and in fact
fails **14** tests, because it is exercised by its consumers' tests in `test_validate.py`.

| basis | detected |
|---|---|
| mirror file only (as the campaign ran) | 157 / 197 = 79.7% |
| whole package, before new tests | 158 / 197 = 80.2% |
| whole package, after | **193 / 197 = 98.0%** |

The consequential gap: **the pipe-delimited parser's column mapping was entirely unpinned.**
Six mutants moved the Description / Resolution / Recipe / Statistic indices and every one
survived the whole package. That parser is the documented restore route for the real ~512-row
registry, and `validate.route_recipe(event.recipe)` selects which GCP analysis recipe an event
receives — a transposed Recipe column would silently re-route every event's analysis.

Four survivors remain and none is a gap: three are message-text indices, and
`zip(..., strict=True) → False` is provably equivalent, because a length check three lines
above already guarantees the two sequences are the same length.

## 5. Protocol surface

Seven registry entries added; the registry went **77 → 84**, `absent` 24 → 29.

Round 1 found §5.2 — the densest commitment on the acquisition surface — carrying **zero**
entries, the third chunk in a row to open that way.

Four open questions were filed and deliberately **not decided**:

- `s1-registry-representation-independence` — §4.1 names one source but no representation, and
  the module implements two acquisition routes whose error semantics disagreed (507 events vs
  0 on the real registry). The parsers were made symmetric; the commitment is still open.
- `s1-continuation-token-midnight-wrap` — whether a `[+]HH:MM:SS` continuation earlier in the
  day than its anchor means the same date or the next. §5.2 says only "with no modification".
- `s1-hedged-include-verdict` — `Yes?` is a real value in the scraped fixture and is
  byte-indistinguishable from `Yes`; it drives `is_excluded` and therefore §4.2 admissibility.
- `s1-unspecified-event-exclusion` — §4.2's fourth bullet has no predicate implementing it.

Each is recorded as open because deciding it at the keyboard is exactly what the
pre-registration discipline forbids.

## 6. Reaching outside the chunk

Two fixes landed in `src/gcpsig/anomaly/enrichment.py`, which is not on this chunk's file
list, and the reason is stated rather than buried. `from_event_registry` filtered on
`is_excluded` — the convenience copy `EventRecord` documents as **not** an invariant — where
chunk 1 had closed the same divergence in `validate.py` and not swept the other consumer. On
one hand-curated sidecar `reproduce_stouffer_z` refused to run while this adapter silently
emitted the **complement** of the intended event set (S3). It is the sole unblinder, feeding
the §6.6 enrichment statistic and Outcome 5. The second fix (S5) converts the registry's
closed `[start, end]` to the half-open `[start, end + 1s)` that module documents.

A file-list boundary is a review budget, not a licence to leave a known verdict-bearing defect
in place.

## 7. State at close

- `tests/acquisition/test_registry.py`: 56 → 89 tests, 92 collected including one **strict
  xfail** that now carries the Phase-1 509/3 target. That target had lived in a test *name*
  with no assertion behind it, and the deferral it offered named a file that has never existed
  (V2). An absent gate now reads as owed rather than met.
- `registry.py`: 862 → 1,382 lines. `_merge_override` deleted — closing the two forbidden
  quadrants left it with zero callers, because `events` and `parse_errors` are disjoint per
  row by construction.
- Gates at close: `ruff` clean, `mypy` 318 files clean, **894 passed / 6 skipped / 5 xfailed**
  across `tests/acquisition`, `tests/audit` and `tests/anomaly`.

## 8. What the next chunk should carry forward

1. **Enumerate the quadrants before writing the guard.** Four rounds of this chunk each closed
   one cell of the same two-by-two and left the others. Writing the table first would have
   cost minutes.
2. **A `survived` verdict from the mutation harness is `survived its mirror file`** until
   re-run against the package. Say which basis a rate is quoted on.
3. **Verify a `cp` restore by md5 before moving on** — not just at the end of the session.
4. **When a fix moves lines in another file, re-resolve every line-number citation into it.**
   Three of four broke this way inside one day.
