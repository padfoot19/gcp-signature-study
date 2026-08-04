# Optimization ledger — every performance change, and what certifies it

**Status: live record. Add a row when a performance change lands, not later.**

Study 2's full-span assembly did not fit the available hardware, and closing that gap took
a sequence of representation changes to code that computes pre-committed quantities. This
file collects them in one place, with the *class* of claim each makes and the evidence that
backs it.

## Why this file exists

The methodological pitch of this project is that the analysis is fixed in advance and not
steered toward an answer. A sceptic reading a long history of "we changed the code so it
would fit" is entitled to ask whether the numbers moved. The answer is stronger than a
promise about conduct:

> **A change that provably cannot alter output cannot have been steered toward an answer.**

That is a claim about mathematics, not about intentions — but it only carries weight if it
is *verified and collected*. Spread across eight dated diagnostics sections and thirty
commit messages, it reads as assertion. That is the gap this file closes.

The companion rule, which the whole arc has followed and which should stay explicit:
**the compute was made to fit the frozen measure; the measure was never changed to fit the
compute.** Every entry below changes *representation* — container type, dtype width,
when memory is freed, what is held versus streamed. None changes what is computed. Where
one changes a *numerical realisation* (row 2), it is labelled as such and is not silent.

## How to read the claim class

| class | meaning |
|---|---|
| **byte-identical** | Output bytes are unchanged. Verified, not argued — the evidence column says how. |
| **≤ULP** | Values may differ in the last floating-point unit. A real numerical change; must be justified and disclosed. |
| **accepted-risk** | Introduces a new, quantified failure mode that did not exist before. |
| **scope** | Changes *what is computed* (e.g. a series excluded from a run), not how. Not an equivalence claim at all. |

And the evidence *scale*, which matters more than it looks — see "The honest gap" below:

| scale | meaning |
|---|---|
| **fixture** | Verified on synthetic data, typically hundreds of bins. |
| **real-sub** | Verified on real archive data over a sub-span. |
| **full** | Verified at the scale the result is actually computed at. |

---

## The ledger

| # | date | change | claim | evidence | scale | residual risk |
|---|---|---|---|---|---|---|
| 1 | 2026-07-23 | **Chunked L2 assembly** (`c0a6044`) — iterate time-chunks instead of loading the span; a chunk owns a `bin_index` range and reads a 1-day halo. | byte-identical | Per-phase equivalence vs `assemble_l2`; order-sensitive `N_eff` entropy sum reproduced exactly; prebuilt geid maps passed to families verbatim. | fixture | Chunk-boundary spillover is tiny-but-nonzero (guard ≤5%; measured 0.0000%). |
| 2 | 2026-07-24 | **`gkg_breadth` aggregate rework** (`a08b7c9`) — O(k) order-statistic baseline replacing per-window-bin `np.median`; surges computed once for all three arms; reach as int32 COO triples + `name→int` vocab. | byte-identical **for `max_share`**; **≤ULP** for the two surge-sum arms | `test_gkg_breadth.py` pins the perennial-baseline path against an independent O(window) reference for all three arms. Sorted-sum measured 0 difference on the fixture. | fixture | See "Row 2 in full" below — this is the one row that is not a pure equivalence. |
| 3 | 2026-07-26 | **accumulate / checkpoint / finalize split** (`c025a60`) — `assemble_l2_chunked = finalize_l2(accumulate_l2_chunked(...))`; geid maps freed before finalization; checkpoint drops the vocab and carries `n_names`. | byte-identical | Round-trip through disk for all 20 series + reach; stub-vocab reload reproduces the arms. | fixture | Vocab-dropping relies on the surge pass reading ids only — true by construction, tested. |
| 4 | 2026-07-29 | **Array-backed geid maps** (`3ac4de1`) — `dict` → sorted arrays + `searchsorted`. | byte-identical | Stable sort preserves original row order within ties, so run-ends select exactly the winners `dict.update` would leave; verified against a real dict. | fixture | Null handling ("no entry") is explicit and tested. |
| 5 | 2026-07-29 | **Shared key column across the two geid maps** (`7450949`) — 24 → 16 B/key. | byte-identical | Re-verified against **two independent dicts** over interleaved duplicates and nulls; a test asserts the arrays are the *same object*, so a copy regresses loudly. | fixture | — |
| 6 | 2026-07-29 | **Array-backed name interner** (`bde0733`) — run-wide `dict[str,int]` → sorted 128-bit BLAKE2b digest table, 20 B/name. Measured 4.8×. | byte-identical **+ accepted-risk** | `test_intern.py`: ids vs the `dict.setdefault` reference over 25 merges; digests pinned to literals; two `test_attention.py` tests for id→name association and cross-chunk recurrence. | real-sub (6 real GKG weeks reproduced the prior baseline digit-for-digit) | **A 128-bit digest collision silently merges two names' reach.** p ≈ 10⁻²¹ at 5×10⁸ names. Within-batch collisions raise; new-vs-existing collisions are undetectable by construction. |
| 7 | 2026-08-01 | **`_finalize_reach` stays int32** (`b0aa1eb`) — drop the int64/float64 widening; `consume=` frees chunk arrays during concat; sort scratch `del`'d; `_searchsorted_matched` casts the needle not the haystack. | byte-identical | 18/18 column digests captured **before** the change and re-checked after. Four mutations each caught by exactly one purpose-written test. | fixture | Reduce path is dtype-agnostic via `float()` per element — verified, not assumed. |
| 8 | 2026-08-02 | **`NoveltyInputs` checkpoint** (`74a4ab3`) — persist the collapse so it is paid once. | byte-identical | 8 round-trip tests asserting **digests** (not `==`), incl. NaN and `-0.0` survival, mmap mode, meta-last refusal, dtype pinning. | fixture | Checkpoint is a new artifact; a stale one silently serves old inputs. Mitigated by `format` versioning, not by content hashing. |
| 9 | 2026-08-03 | **Loader peak reduction** — `del article_bins` once its int64 copy exists; walk the sort order in blocks instead of one `order.tolist()`. Full span **~210 → ~183 GB**, and **21.9 → 12.6 h**. | byte-identical | **All 7 `NoveltyInputs` digests identical on 5,897,163 real articles** (jobs 976712 / 976752, same 30-day span, only the loader differing). Plus parametrized over `_ORDER_BLOCK ∈ {1,2,3,7,10⁹}` vs the single-block reference; two mutations (short slice, wrong stride) each fail 4 of 5 cases. | **real-sub** | Block boundaries are where an off-by-one would corrupt CSR offsets **quietly** — arrays stay well-formed and the right length. Hence the parametrization. |
| 10 | 2026-08-04 | **Lazy package re-exports** (`e404ddb`) — all 18 package `__init__.py` files resolve re-exports on first access (PEP 562 `__getattr__`) instead of importing every submodule at load. | byte-identical | **626 exported names across 18 packages resolve to the identical object** before and after (module+qualname, addresses stripped, set order normalised). Golden reference unchanged; full suite 1,722 passed. | full | Changes *when* a submodule is imported. Import-time side effects would move — there are none, and the 626-name check would catch a resolution change. |
| 11 | 2026-08-04 | **`acquisition/span.py`** (`7fea6ee`) — `DEFAULT_START` / `DEFAULT_END` moved out of the acquisition *driver* into a dependency-free leaf, so `binning/grid.py` stops importing it. | byte-identical | `SPAN_START`, `SPAN_END`, `n_bins = 389,856`, `EXPECTED_N_BINS`, `BIN_SECONDS` all identical. Suite green. | full | `span.py` must stay a leaf: anything imported there is inherited by `binning.grid`, hence by nearly everything. |
| 12 | 2026-08-04 | ~~**`acquisition/streams.py`**~~ (`7fea6ee`, **REVERTED `83fbb88`**) — `Stream` / `SliceStatus` moved out of `schemas.py`. | n/a — backed out | — | — | Predicted −294 lines of closure; delivered **+34**. Reverted rather than kept: a change that does not do what it was built for should come out, not be worked around. |

---

## Rows 10–12 — a different motivation, and one that did not pay

**These are the first rows here not motivated by fitting the hardware.** Rows 1–9 existed
because the full-span assembly did not fit the cluster. Rows 10–12 exist because no subset of
this codebase could be *imported in isolation*, which forced review branches to ship as
non-runnable reading surfaces, and because every CLI invocation paid ~1.4 s of eager imports.
That is tooling convenience, not science. It is recorded here under the same rules because the
files touched compute pre-committed quantities, and a reader is entitled to the same
byte-identity evidence regardless of why a change was made.

**What they bought.** `import gcpsig.study2.gdelt.sweep.lattice` went from **78 modules /
1.39 s to 5 modules / 0.16 s**; `binning.grid`'s import cost from 2,175 lines to 701; and the
Study 2 sweep review closure from **16,973 → 3,907 lines**, which is what made that review
surface importable rather than read-only.

**Row 12 did not pay, and was reverted (`83fbb88`).** I predicted the enum extraction would
save ~294 lines of closure. It cost **34** (3,873 → 3,907): `streams.py` adds a module while
`schemas.py` still arrives by a route I had not traced — `sweep.universe → l2.schema →
binning.bin_manifest → acquisition.cache → acquisition.schemas`. I checked which modules
imported the enums, not what else those modules pulled. That is the same one-hop reasoning
behind the 496 GB loader estimate (row 9's entry) and the "runtime will be unchanged"
prediction: **check the transitive consequence, not the direct one.**

Breaking the next layer needs `ManifestRow` extracted too (12 importers), which would reveal
whatever `cache.py` pulls after that. That is the one-more-layer trap, and it was stopped here.

**It was first kept anyway, on "design merit", and that was the wrong call.** The Study 2
review surface then came to 8,004 changed lines against an 8,000 limit, and the reflex was to
trim *elsewhere* to make room — which would have cost coverage of another module to
accommodate one that bought nothing. Backing row 12 out fixed both problems at once. The rule
worth keeping: **a change that does not deliver what it was built for comes out; it does not
get worked around.**

The surface is still fitted by excluding `sweep/roster.py` and `sweep/analytic.py`, which
leaves those two **unreviewed** — a real coverage gap rather than a formality.

## Row 2 in full — the one deliberate numerical change

`total_surge_sum` and `top_decile_surge_sum` now sum their surges in **sorted order**. This
is a real ≤1 ULP change and is recorded as a **documented re-freeze** rather than an
equivalence.

It is defensible in the direction that matters. The *previous* order was the iteration
order of a Python `set`, which is hash-seed dependent — so the old behaviour was **not
reproducible across processes**. Sorting made a non-deterministic quantity deterministic.
Measured impact on the fixture was exactly 0, because the surges are small integer and
half-integer values that sum exactly regardless of order.

The measure itself — "sum of positive surges / A(b)" — is unchanged; only its numerical
realisation is. That was judged not to warrant a `proposal_study2` amendment
(`docs/study2_l2_diagnostics.md`, 2026-07-24). **That judgement should be re-examined
before any write-up**, since it is the single place where a pre-committed statistic's
computed value could differ from what the pre-registration's plain reading implies.

---

## Row 9 measured — and two predictions that missed, in opposite directions

The reduction was verified on real data by running the *same* 30-day span through the old and
new loaders as two cluster jobs (976712, 976752), with only the deployed loader differing:

| | before | after | |
|---|---|---|---|
| all 7 `NoveltyInputs` digests | — | **identical** | byte-identity holds on 5.9 M real articles |
| peak RSS | 2.336 GB | **2.057 GB** | −12 % |
| loader wall | 802.9 s | **464.4 s** | −42 % |

**Runtime: predicted "essentially the same", actual 1.73× faster.** The reasoning was that
neither change touches the per-article read loop, which dominates. True, but it missed that
`order.tolist()` *allocates 5.9 M Python int objects*, and that allocation is expensive
enough to be a large fraction of the total. Materialising a big list is not free just because
it is one line.

**Memory: predicted 15–20 %, actual 12 %.** ``del`` frees *live* bytes, but CPython's
allocator retains arenas rather than returning them to the OS, so RSS falls by less than the
live-memory saving — about 66 % of it here. RSS is nonetheless the right number to plan
against, because it is what the cgroup limit measures.

**Full-span projection, refit.** Two real points (5.9 M articles → 2.336 GB; 23.9 M →
8.88 GB) separate the fixed cost from the per-article cost: **363.5 B/article + 0.193 GB
fixed** before, **316.2 B/article** after. At 578 M articles that is **~210 → ~183 GB**, and
**21.9 → 12.6 h**. The earlier "~213 → ~171 GB" understated the post-fix figure by ~12 GB
because it assumed the full live-memory saving reached RSS.

Recorded because the pattern is now three-for-three: every extrapolation in this ledger that
rested on a single measurement or an unmeasured assumption has missed. The ones that held
were fitted to two or more real points.

---

## The honest gap — verification scale

Look down the **scale** column: almost every row says *fixture*.

We proved old == new on hundreds of bins, then ran on 389,856. The equivalences are
**structural** — dtype width, container type, iteration order — and structural equivalences
hold independent of *n*. But the failure modes that *are* scale-dependent are exactly the
ones a fixture cannot show:

- **Integer overflow.** Guarded where identified: `MAX_NAME_ID` in the interner, int64
  `article_offsets` (values reach 5.4×10⁹ > 2³¹), int32 bins against a 389,856-row spine.
  These guards were added case by case; they have **not** been systematically enumerated.
- **Float accumulation length.** Longer sums accumulate differently. Row 2 is the only
  place a summation order changed, and it is disclosed.

And there is a sharper problem underneath:

> **We can never re-run the unoptimized code at full span** — it does not fit, which is why
> it was optimized. So "the optimization did not change the full-span result" is currently
> **unfalsifiable**.

A sceptic can say that fairly, and the answer should not be a shrug. The cheap remedy is a
**mid-scale bridge run**: one span large enough to be non-trivial and small enough that
*both* implementations fit — say six months of L2 — compared byte-for-byte. That converts an
extrapolation from ~300 bins to 389,856 bins into two measured points with a defensible
interpolation between them. Row 6 has a partial version of this already (6 real GKG weeks);
doing it deliberately and once, across the pipeline, would close the gap.

---

## Golden-reference regenerations

The gate's policy is that regenerating `golden/l2_reference.json` is an auditable act and the
justification is recorded here. One regeneration so far.

### 2026-08-04 — corpus gained commemorative mentions (not a performance change)

**Claim class: not applicable — this is a correctness fix, not an optimization.** Recorded here
because the gate's regeneration policy points at this file, and a golden that moves without a
written reason is worth nothing.

An external review found the §4 anniversary filter missing from `coverage_volume_salience`, the
shared `attention_substrate` (hence velocity / persistence / surprise) and
`material_conflict_share_salience` — full account in `docs/study2_families_diagnostics.md`
(2026-08-04). Two changes moved the golden:

1. **The corpus.** Every mention previously had `event_time_date == mention_time_date`, making
   the filter a no-op and the gate structurally blind to the bug class it had just missed for
   three weeks. ~12% of mentions are now commemorative, drawn from a **separate generator** so
   the GKG side is untouched — verified: of 10 corpus digests only `mentions.event_time_date`
   moved.
2. **The code fix**, which on a corpus of purely contemporaneous mentions is a no-op. Confirmed
   before the corpus changed: the fix alone left all 49 digests green.

Net: **8 of 49 L2 digests changed** — `sal_attn_volume`, `sal_attn_breadth`, `sal_geo_neff`,
`sal_severity_matconf`, `sal_severity_matconf_dediurn` and the three `state_` companions. The
other 41 are unchanged, which is the check that the corpus edit was surgical.

**A limit of the gate, and its repair.** `sal_attn_substrate_a`, `sal_attn_velocity` and
`sal_surprise` were all-NaN on the old corpus and `sal_attn_persistence` all-zero — four digests
that could not respond to any code change. Cause: **constant input**, not sparsity. Every bin
held a near-identical ~3 records, so the trailing robust z had MAD = 0 and the substrate was
undefined; the three operators are pure functions of it. The corpus now runs 32 contiguous bins
a day with records cycling 1–5 and a two-day burst, and `test_every_salience_column_can_respond`
asserts no salience column is all-NaN or all-zero. Assemble cost 19.0 s → 26.3 s.

**Verified end to end:** with the source fix reverted, the gate now reports **14 fields changed,
35 unchanged** — the seven affected series and their `state_` companions, with `attn_breadth`,
`geo_neff` and the three `gkg_breadth` arms correctly unmoved. The same experiment against the
old corpus moved 3.

---

## Open items

1. **The mid-scale bridge run** (above) — the highest-value outstanding verification.
2. ~~**A frozen golden reference in CI.**~~ **Built 2026-08-03** —
   `tests/study2/gdelt/l2/test_golden_reference.py` + `golden/l2_reference.json`: 49 L2 column
   digests plus 10 corpus digests, over a deterministic 130-day synthetic corpus that reaches
   the perennial-baseline path, the geid maps' duplicate/null handling, and all three bin
   statuses. Regeneration is `GCPSIG_REGENERATE_GOLDEN=1` and is an auditable act, not a way
   to green a red test.

   **A correction to what this item originally claimed.** It said the existing suites had
   "demonstrably failed twice" on rows 6 and 7. That conflated two different things. Those two
   mutations are **output-neutral** — id order does not survive into any result because every
   `gkg_breadth` reduction is order-independent, and the widening is value-preserving — so an
   output gate *correctly* passes them, as measured. They are representation regressions, held
   by internal-invariant tests (`test_intern.py`, `test_reach_views_stay_narrow`, the
   allocation ceiling), not by this one.

   The gate's real value was demonstrated separately: perturbing the robust-z scale constant
   (`1.4826` → `1.4827`) in `families/base.py`, a helper **both** assembly paths call, left all
   12 L2 chunk-equivalence tests green while the golden failed. That is the shared-cause blind
   spot, and it is genuine — just not the example originally cited.
3. **Enumerate the scale-dependent risks per row** rather than guarding them ad hoc.
4. **Re-examine row 2's no-amendment judgement** before any write-up.
5. **Audit sizing claims in docstrings.** `novelty_io` asserted "~10⁷ articles, ~30 MB"
   against a real 5.8×10⁸ and 10.8 GB — a 58× error that licensed a design. That one was
   caught and corrected (`74a4ab3`); the others have not been checked.
6. ~~**The cluster environment is not the pinned environment.**~~ **Closed 2026-08-03.**
   Recorded at `docs/environments/cluster-atlas-gcpsig-env.md` rather than rebuilt — rebuilding
   would have destroyed the provenance of a 66 h result. It is functionally complete: no module
   under `src/gcpsig/study2/` imports any absent package, and five of the "missing" declared
   deps (`rasterio`, `matplotlib`, `seaborn`, `tqdm`, `rich`) are imported nowhere in `src/` at
   all — a `pyproject.toml` accuracy issue, still open. The real defect was **version drift**:
   every equivalence here was verified on numpy 2.4.4 while the results were computed on 2.4.6.
   Development is now aligned to the cluster, and the drift was *measured* — all three
   `gkg_breadth` arms at two baseline windows give **6/6 identical digests** across the two
   numpy versions, so nothing in this ledger moves because of it.

## References

- `docs/study2_l2_diagnostics.md` — the dated measurement record for rows 1–7, 9.
- `docs/study2_translation_b_measure_diagnostics.md` — rows 8–9.
- `src/gcpsig/audit/byte_identity.py` — the capture-before / verify-after harness.
- `docs/freeze_provenance.md` — what was fixed before the outcome data could be seen, and
  the limits of that claim.
