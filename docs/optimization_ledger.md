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

### What consumes the value (added 2026-08-13)

A claim class describes how much the *number* may move. It does not describe what happens
next, and that turns out to matter more than the class:

| consumer | effect of a ≤ULP change |
|---|---|
| **continuous** — a statistic, a moment, a kernel value | Bounded and tiny. Measured: the sweep's two discrete outcomes (the envelope count and the argmax) sit **7–13 orders of magnitude** away from a 10⁻¹³ perturbation, and the margin is *widest* on decisive detections. |
| **rank or threshold** — the salience ordering, a top-k% cut | **Not bounded by the perturbation.** One ULP on a tied salience value moves a whole bin across the cut — a change of order 1/a_k in the selected set, not 10⁻¹³. Several families produce exact ties by construction, so the cut routinely lands inside a tie group. |

So a ≤ULP row on a path that feeds the *ordering* (row 2, whose surge-sum arms produce
salience) is a materially different claim from one on a path that feeds a statistic
(rows 13–14). The tie rule is what makes the first case safe, and it is now named, tested
and registered (`s2-02e-tie-rule-at-the-threshold`) rather than resting on one sort keyword.
Its ties sit at exact zero, which survives a ≤ULP sum exactly — but that is an argument to
be checked per row, not assumed.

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
| 3 | 2026-07-26 | **accumulate / checkpoint / finalize split** (`c025a60`) — `assemble_l2_chunked = finalize_l2(accumulate_l2_chunked(...))`; geid maps freed before finalization; checkpoint drops the vocab and carries `n_names`. | byte-identical | `test_the_checkpoint_path_reproduces_the_frozen_golden_reference` — the 130-day golden corpus through accumulate → checkpoint → finalize(`consume=True`), against the 40 committed digests (2026-09-12). **The evidence this cell used to name was the round-trip fixture, and it could not see a value change:** 15 of its 20 salience columns are NaN on every row, and rounding the reloaded raw arrays through float32 passed it (`docs/study2_l2_diagnostics.md` 2026-09-12, second entry). | fixture (golden corpus) | Vocab-dropping relies on the surge pass reading ids only — true by construction, tested. |
| 4 | 2026-07-29 | **Array-backed geid maps** (`3ac4de1`) — `dict` → sorted arrays + `searchsorted`. | byte-identical | Stable sort preserves original row order within ties, so run-ends select exactly the winners `dict.update` would leave; verified against a real dict. | fixture | Null handling ("no entry") is explicit and tested. |
| 5 | 2026-07-29 | **Shared key column across the two geid maps** (`7450949`) — 24 → 16 B/key. | byte-identical | Re-verified against **two independent dicts** over interleaved duplicates and nulls; a test asserts the arrays are the *same object*, so a copy regresses loudly. | fixture | — |
| 6 | 2026-07-29 | **Array-backed name interner** (`bde0733`) — run-wide `dict[str,int]` → sorted 128-bit BLAKE2b digest table, 20 B/name. Measured 4.8×. | byte-identical **+ accepted-risk** | `test_intern.py`: ids vs the `dict.setdefault` reference over 25 merges; digests pinned to literals; two `test_attention.py` tests for id→name association and cross-chunk recurrence. | real-sub (6 real GKG weeks reproduced the prior baseline digit-for-digit) | **A 128-bit digest collision silently merges two names' reach.** p ≈ 10⁻²¹ at 5×10⁸ names. Within-batch collisions raise; new-vs-existing collisions are undetectable by construction. |
| 7 | 2026-08-01 | **`_finalize_reach` stays int32** (`b0aa1eb`) — drop the int64/float64 widening; `consume=` frees chunk arrays during concat; sort scratch `del`'d; `_searchsorted_matched` casts the needle not the haystack. | byte-identical | 18/18 column digests captured **before** the change and re-checked after. Four mutations each caught by exactly one purpose-written test. | fixture | Reduce path is dtype-agnostic via `float()` per element — verified, not assumed. |
| 8 | 2026-08-02 | **`NoveltyInputs` checkpoint** (`74a4ab3`) — persist the collapse so it is paid once. | byte-identical | 8 round-trip tests asserting **digests** (not `==`), incl. NaN and `-0.0` survival, mmap mode, meta-last refusal, dtype pinning. | fixture | Checkpoint is a new artifact; a stale one silently serves old inputs. Mitigated by `format` versioning, not by content hashing. |
| 9 | 2026-08-03 | **Loader peak reduction** — `del article_bins` once its int64 copy exists; walk the sort order in blocks instead of one `order.tolist()`. Full span **~210 → ~183 GB**, and **21.9 → 12.6 h**. | byte-identical | **All 7 `NoveltyInputs` digests identical on 5,897,163 real articles** (jobs 976712 / 976752, same 30-day span, only the loader differing). Plus parametrized over `_ORDER_BLOCK ∈ {1,2,3,7,10⁹}` vs the single-block reference; two mutations (short slice, wrong stride) each fail 4 of 5 cases. | **real-sub** | Block boundaries are where an off-by-one would corrupt CSR offsets **quietly** — arrays stay well-formed and the right length. Hence the parametrization. |
| 10 | 2026-08-04 | **Lazy package re-exports** (`e404ddb`) — all 18 package `__init__.py` files resolve re-exports on first access (PEP 562 `__getattr__`) instead of importing every submodule at load. | byte-identical | **626 exported names across 18 packages resolve to the identical object** before and after (module+qualname, addresses stripped, set order normalised). Golden reference unchanged; full suite 1,722 passed. | full | Changes *when* a submodule is imported. Import-time side effects would move — there are none, and the 626-name check would catch a resolution change. |
| 11 | 2026-08-04 | **`acquisition/span.py`** (`7fea6ee`) — `DEFAULT_START` / `DEFAULT_END` moved out of the acquisition *driver* into a dependency-free leaf, so `binning/grid.py` stops importing it. | byte-identical | `SPAN_START`, `SPAN_END`, `n_bins = 389,856`, `EXPECTED_N_BINS`, `BIN_SECONDS` all identical. Suite green. | full | `span.py` must stay a leaf: anything imported there is inherited by `binning.grid`, hence by nearly everything. |
| 12 | 2026-08-04 | ~~**`acquisition/streams.py`**~~ (`7fea6ee`, **REVERTED `83fbb88`**) — `Stream` / `SliceStatus` moved out of `schemas.py`. | n/a — backed out | — | — | Predicted −294 lines of closure; delivered **+34**. Reverted rather than kept: a change that does not do what it was built for should come out, not be worked around. |
| 13 | 2026-08-12 | **Shared-draw φ sweep** — `LevelMmdReducer` emits the per-level MMD² blocks and `run_phi_sweep_shared` collapses them per scale, so one permutation pass serves the whole c-grid instead of `len(c_grid)` passes. `run_sweep` refactored into `run_sweep_draws` + `verdict_from_curves`; `_null_curves` allocates from the emitted curve shape. | **≤ULP** on the statistic — see residual risk for the standardised curve | Raw `S(k)` agrees with the per-scale route to max rel dev **5.27×10⁻¹⁶ (2.4× float64 eps)**; **p-value and peak-k identical at every c in the frozen grid**. `test_weighted_level_blocks_reproduce_the_scaled_statistic` pins `blocks @ w(c)` against `MmdReducer` on φ-scaled features for all six scales; `test_level_blocks_sum_to_the_scalar_statistic` pins the split itself; `test_shared_draw_route_costs_one_pass_not_len_c_grid` counts provider calls (1 vs 6). Measured **4.89× speedup** against a 6× ceiling. | **full** (Atlas 979576) | **The standardisation amplifies.** `Z = (S−μ̂₀)/σ̂₀` divides by a null spread that is itself a difference of near-equal sums, so the ≤ULP agreement on `S` opens to max rel dev **2.34×10⁻¹²** on `Z`. **VERIFIED AT PRODUCTION SCALE 2026-08-13** — Atlas job 979576, n = 389,856, B = 500: `S(k)` agrees to **6.8 ULPs** (1.52×10⁻¹⁵), `Z(k)` to 1.57×10⁻¹², and **p-values and peak-k are identical**. The speed-up rose to **6.10×** from 4.89× at fixture scale, and peak RSS was 8.41 GB. `run_phi_sweep` is retained as the reference implementation and remains the authority where the two disagree. |
| 14 | 2026-08-13 | **Cut-sum sweep kernel** — `_cut_sums` replaces the per-draw `np.cumsum(objects, axis=0)`; the `StatisticReducer` contract narrows from the full `(n, *shape)` prefix array to the `K` selected-set sums it always sliced out; the permutation is applied *inside* the accumulation instead of via `objects[perm]`; and `total` is hoisted out of the draw loop as permutation-invariant. All eight reducer implementations updated (`MmdReducer`, `LevelMmdReducer`, `FixedReferenceMmdReducer`, `running_mean_matrices` + the five §15 reducers). | **≤ULP** on the statistic — see residual risk for the standardised curve | Landed engine vs a verbatim reproduction of the pre-change path on **identical permutation streams**: worst `S(k)` deviation **4.49×10⁻¹⁶ = 2.0× float64 eps**; **p-values and peak-k identical** at n = 1,500 and n = 4,000. Four purpose-written tests: cut-sums vs `cumsum[a_counts-1]` on identity and permuted orderings *including the repeated-count path* a log grid produces at small k; the same on a non-vector (n_egg, n_egg) object; a NaN-poisoning test proving the walk never reads past `max(a_counts)`; and permutation-invariance of `total`. Measured **9.8–11.8×** at n = 4k–12k and **33.8×** at the full 389,856 (Atlas job 979347: 110.21 → 3.26 core-hr per configuration), peak RSS **12.55 → 4.42 GB**. | **full** (Atlas 979574) | **The standardisation amplifies, as in row 13.** `Z = (S−μ̂₀)/σ̂₀` divides by a null spread that is itself a difference of near-equal sums, so 2 eps on `S` opens to ~10⁻¹² on `Z`. **VERIFIED AT PRODUCTION SCALE 2026-08-13** — Atlas job 979574, n = 200,000 and 389,856: `S(k)` agrees to **6.3 ULPs** (1.40×10⁻¹⁵), `Z(k)` to 1.15×10⁻¹², and **p-value and peak-k are identical at both**. One caution the measurement itself established: `dev_Z` has **no monotone trend in n** — across six values it ranges 518–5,801 eps with no clean scaling — so neither the fixture bound nor an extrapolation from it predicts the production figure, and an earlier reading of three declining points as a trend was wrong. Only the measurement settles it. Against the worst measured envelope margin (3.09×10⁻⁵, at p ≈ 0.09) a 1.15×10⁻¹² perturbation sits **7.4 orders** from flipping a verdict. Mitigating context: the sweep is archive-gated and **has never been run on real data**, so no existing result is disturbed — which is precisely why this landed now rather than after a result existed. |
| 15 | 2026-08-13 | **Shared-draw multi-statistic sweep** — `MultiReducer` fans several reducers over one accumulation (emitting `(K, R)` instead of `(K,)`), and `run_multi_sweep` splits the columns back apart before any standardisation. The §15 correlation arm's three inherited summaries — off-diagonal mean, spectral radius, participation ratio — each re-walked a 13 GB object stack to read 80 numbers off the *same* running-mean matrices. Reuses the `run_sweep_draws` / `verdict_from_curves` split that row 13 introduced. | **byte-identical** | Unlike rows 13 and 14 this changes only *when* the accumulation happens, not how anything is summed: every reducer receives the identical `cut_sums` array. `test_multi_sweep_reproduces_separate_runs_exactly` asserts `np.array_equal` on `s_obs`, `mu_null`, `z_obs` and exact equality on `sup_obs` / `p_value` against separate `run_sweep` calls on an identically seeded generator; `test_multi_sweep_keeps_distinct_statistics_distinct` pins each column against that reducer run alone, so a column mix-up cannot pass (the equal-reducer test alone would not catch one); a provider-call counter pins 1 pass against 3. Measured **2.50×** at n_egg=30/n=389,856 and **2.51×** at n_egg=65/n=150,000, columns bit-exact at both. | fixture (equivalence) + **full** (speed at n_egg=30) | Below 3× because the reduces are not free — spectral radius is 80 eigendecompositions per draw. The gain is bounded by the accumulation's share, so it **shrinks as the object shrinks**: worthwhile for the §15 matrices, near-nil for a one-reducer aggregate sweep. A statistical side effect, and a desirable one: the curves now share a single null ensemble, so a difference between two summaries is attributable to the summaries rather than to different draws — the same argument the φ axis makes for identical reseeding, obtained here for free. |
| 16 | 2026-08-14 | **Phase-4 variance-norm kernel hoisted** — `score_query` rebuilt `Z = C − q`, `W = Z@V` and `Z_proj = W@Vᵀ` inside every per-query call, at `2·n·m·k` flops *per query*, for 5.3 M queries. Since `(C−q)@V = C@V − q@V`, the corpus half is the same matrix every time: `corpus_projection`, `corpus_sq_norms` and `corpus_perp_sq_norms` are now computed once in `fit_variance_norm`. Per-query cost drops to `O(n·m + n·k)`. | **≤ULP + accepted-risk** | Checked against a verbatim reproduction of the pre-change kernel over four corpora chosen to stress the three branches (generic, rank-deficient, near-duplicate rows, collinear): **branch decisions identical**, finite values to rtol 1e-9. Measured **25×** (per-query 91.93 → 3.70 s at the production corpus), so one scoring pass falls **135,335 → 5,449 core-hr**. | fixture (equivalence) + derived (speed, from two measured corpus sizes) | **The identity form is unsafe exactly where the zero branch lives.** `‖C−q‖² = ‖C‖² − 2C·q + ‖q‖²` cancels catastrophically when the query sits *on* a corpus point, turning a true ~0 into ~sqrt(eps·‖C‖²) — which trips the out-of-subspace test and returns `+inf` where the answer is `0`. Mitigated by recomputing exactly for rows below a cancellation floor; the suspect set is the query's near-neighbours, so it costs nothing. **This was found by the existing suite, not by the adversarial fixture written for the change** — that fixture made the CORPUS near-duplicate but never placed a query near-coincident with a point. Memory doubles: `corpus_projection` is `(n, k)`, i.e. a second 5.8 GB beside the centred corpus at archive scale. |
| 17 | 2026-09-29 | **The §9 engine reads the §5.1 feature through the shared Window bridge** — `event_set_calibration._simulate_group` composed the feature itself (`z_score` → `network_average` → `subpath_expected_signature`); it now reads `paths.features.stack_window_features` over the chunk's `Window`s, and D⁽²⁾ reads the same `Window`s. Not a performance change: a single source for the feature behind §9.1, §9.2, §6.8.3, §6.8(v) and (iii)/(iv) (review, `controls/runners/` chunk 4, R1). | byte-identical | Features, M_b triples and D⁽²⁾ SHA-256-equal against the old composition on 45 cells (five injections incl. the null, chunk sizes 1/2/7, geometries up to T = 900, N = 30, L = 5, τ = 3); a full `_run_replicate` with Phase 5 and D⁽²⁾, and a `_run_replicate_level`, compare equal. The lens measured 60 cells, the same result. `TestTheFeatureIsTheSharedOne` pins that the engine now follows the bridge. | fixture | The retired whole-window echo keeps its own path, pinned separately (`TestSyntheticNetworkPathBitIdentity`). `scripts/study1_subpath_origin_defect.py` now patches `gcpsig.paths.features`; a patch on the engine's module would reach nothing. |
| 18 | 2026-11-12 | **The §9 linear fast path stands in for Test B (recorded late).** `event_set_calibration.fast_linear_level_permutation_test` computes Test B's per-level unbiased linear MMD² from sufficient sums (`‖Σx‖² − Σ‖x‖²`). Test B uses a pooled Gram instead. The fast path draws the same index stream. §9.2's share distributions, §7.6's lock check (`level_share_region_rate`) and the Test-B arm of the 2026-10-10 null rate all read it as Test B. It landed with the §9 engine and had no row. The `supervised/` round's reuse lens found that no CI test compared it with Test B (chunk 1, R1). | **≤ULP** | **Production geometry**, reproduced by the orchestrator: 450 null events against 4,500 null baselines, N = 30, T = 900, τ_s = 3, L = 5. Features from `_simulate_group`, `SeedSequence(20261112).spawn(2)`. Against an 80-bit `longdouble` reference on the same per-level statistic, at both c = 1 and c = 0.5, the largest relative error is **7.0e-12** for the fast path and **1.4e-11 for Test B itself**. The per-level unadjusted and family-wise p are identical. `TestTheFastPathIsProductionTestB` pins levels, p-values, shares and the §7.6 region bit against `run_test_b_on_features`, at c = 0.5 with sub-path features. It covers an explicit seed and `seed=None`. Revert checks: Test B taking a fresh permutation each draw fails it, and so does Test B's share read at c = 1. | **full** (statistic); fixture (p-values and shares) | **The identity form is the row 16 hazard:** a difference of near-equal sums. Measured at 1,364 dimensions it is no worse than Test B's own Gram route. The production run used B = 20, because Test B's per-permutation cost at 4,950 rows is the slow side. The permutation maxima there agree to 1.3e-9 relative, the largest gap falling on a maximum near zero. Under the null the total is negative, so the shares there are the zero-total convention and compare nothing; share agreement at an effect is pinned at fixture scale only. The probe is not committed; its construction is stated here. |
| 19 | 2026-11-14 | **§11's event reads take only the window's days** (lock-in reminder 23). `acquisition.validate._load_window_array` and `_no_statistic_reason` read the whole year file into pandas for every window, on the order of 2×10⁹ rows for a late year, which §11's check 2 cannot hold in memory. Both now go through `_read_year_span`: pyarrow `filters` with nanosecond bounds read only the day-level row groups `clean` writes that the window overlaps, and the exact `[start, end]` mask is applied again after the read. Not a speed change first: without it check 2 cannot run on the archive. | **byte-identical** | The old module from `dbc9151` against the new, on a synthetic archive in `clean`'s schema: two year files (the last 20 days of 2009, the first 20 of 2010), one row group a day, 18,688,569 rows, 6 eggs with 3% of cells dropped, an egg absent on some days, rotten and out-of-bound flags. 313 events: 300 random (1–3 windows of 1 s to 24 h, Recipes #1, #1.5 and #2), plus windows ending and starting at midnight, one across the year boundary, the first and last archived seconds, one outside the archive, and one event with no window; each under both `exclude_out_of_bound` settings. Every `evaluate_event` outcome equal (kind, χ², df, χ²₆₀₀, exclusion reason; 626 calls, covering all three recipes and both Recipe #2 exclusions), every `_load_event_arrays` array identical with NaN in place (624 of 624), and `_no_statistic_reason` equal wherever reached. The filter's bounds were checked against `ns`, `us` and `s` columns: a pandas `Timestamp` filter value is truncated to microseconds, so `pa.scalar(ts.value, ns)` is used. 4.9× faster at this size; one 1-hour event's peak RSS 194 MB against 568 MB (process, imports 165 MB). | fixture (synthetic, 1.9×10⁷ rows) | The identity holds by construction whatever the filter does at a bound, because the exact mask is re-applied; the filter can only cost speed, never rows, unless pyarrow dropped a row inside the bounds, which the three-unit check and the 626 comparisons did not see. At the archive's real size the saving grows with the year's length against the window's: about 365 day row groups to one. The probe is not committed; its construction is stated here. |
| 20 | 2026-11-14 | **The Phase-3 driver computes each window's feature once, at depth 6, and reads depths 4 and 5 as its leading levels** (`supervised.phase3.features`, `ContrastFeatures.at_depth`). §6.1 runs Test A at L ∈ {4, 5, 6}; computing each depth separately would build every window's sub-path signatures three times. Priced: the signatures are most of the feature cost, and a contrast holds about 4,960 windows at each of four T and two τ_s. | **byte-identical** | Before it was relied on, on 300 random series (T drawn from {60, 300, 900, 3600}, scale 0.5 to 3): the leading 340 and 1,364 coordinates of `truncated_signature(path, 6)` against `truncated_signature(path, 4)` and `(path, 5)` on the lifted whole-window path, and of `subpath_expected_signature(z, tau, 6, reported)` against the same at depths 4 and 5, at τ_s = 3 and 15 with 2% of seconds unreported: 1,800 comparisons, every one `np.array_equal`. `tests/supervised/phase3/test_features.py` pins each contrast row at depths 4, 5 and 6 against `window_feature` computed at that depth alone. | fixture | iisignature computes a level from the levels below it, so a truncation is the same arithmetic up to that level; the measurement, not that argument, is the evidence. It holds for the pinned iisignature; a change of library or version re-opens it, and the pinning test would fail first. The probe is not committed; its construction is stated here. |
| 21 | 2026-11-14 | **The MMD² event bootstrap is computed from sums, not from each replicate's Grams** (`gcpsig.mmd.bootstrap.event_bootstrap_statistics`, moved from `alternatives.day_of_week._bootstrap_ci`, which now calls it). With the baselines fixed, the baseline term (formed as `linear_mmd_squared` forms it), the event Gram G and each event row's inner product with the baseline sum are computed once; a replicate drawing row i c_i times has event sum cᵀGc − cᵀdiag(G), cross sum c·(XΣY) and trace term (cᵀdiag(G)/n − cᵀGc/n²)/n. Priced: §7.1's interval for Tests A and B at 10,000 resamples (amendment 2026-11-14, second entry) costs about 3 GFLOP a replicate the old way, hours a run. | **≤ULP** in the sense of row 18 (rounding-level, not bitwise) | **Production geometry**: 450 null event windows against 4,500 null baselines, N = 30, T = 900, τ_s = 3, L = 5, φ-weighted at c = 0.5 (‖μ_pooled‖ = 1.34), features from `stack_window_features`, `default_rng(2026111402)`. 200 replicates from the same `default_rng(7)` draws as the per-replicate loop: largest absolute difference 9.8e-15 on statistics spanning −1.4e-4 to 4.4e-4 (2.2e-11 of the largest); none bitwise equal. The interval's endpoints agree to 9e-15. 3.8 ms a replicate against 963 ms; 10,000 in 1.8 s. `tests/mmd/test_bootstrap.py` pins every replicate against the per-replicate definition (rtol 1e-9) on three geometries, and dropping the tie-bias term fails it; `tests/alternatives/test_day_of_week.py` passes unchanged. | **full** (statistic, interval) | Both forms are float64 evaluations of the same three sums in different orders, and neither is the more accurate by construction; no long-double reference was taken. The consumer is a threshold (§7.1 reads the lower bound against 0), so a reading flips only for a bound within about 1e-14 of zero. §6.9.5's exploratory strata move by the same rounding. The probe is not committed; its construction is stated here. |
| 20 | 2026-11-13 | **Array-backed novelty loader** (`families/novelty_io.py`) — each bundle slice is collapsed into arrays (each article's bin, id count, and sorted distinct prefix ids as `int16`, via one `np.unique` over `article × 176 + id` keys) instead of a Python list per article; the CSR is built by one stable argsort and a block-wise copy (100,000 articles a block, down from 1,000,000); the pooled baseline is one `np.add.at` per slice instead of a per-row loop. Motivated by fitting the hardware: the list form measured ~215 GB at the English span, and the two-feed union (`s2-r7c`) would be ~2.5–2.7× that, past every Atlas node. | byte-identical | Against the in-memory twin `inputs_from_tables`, which collapses article by article with `prefix_ids_of` and never touches the array path: the existing disk-vs-memory test, and a new edge test (repeats collapsing to one prefix, the overflow slot, codes without `_`, empty and null lists, all-empty and empty slices, a slice ending in an empty article, one bin across slices out of order) at block sizes 1, 2 and 1,000,000; 8 call-site mutants all killed. Old vs new on a seeded synthetic fold: every `NoveltyInputs` field identical at 0.5 M and 1.5 M articles. Old vs new on real data (2026-11-14, Atlas `1041554`): every field identical over a week and a month of June 2021 English (1.48 M and 4.05 M articles); peak ~86–94 B an article against ~312 B. Baseline sums are of whole-number counts, exact in `float64` in any order. | fixture + synthetic (1.5 M articles) + real-sub (4.05 M articles) | The full-span peak is extrapolated from one 2021 month (~125–150 GB for the union); Translingual bundles not yet read by either loader; real-data time unmeasured, I/O-bound on that run (`docs/study2_translation_b_measure_diagnostics.md` 2026-11-13, 2026-11-14). |
| 22 | 2026-11-19 | **The `gkg_breadth` reach held on disk** (`l2/chunked.py`, `families/attention.py`) — the accumulate writes each chunk's reach triples into the checkpoint as the chunk finishes (`reach/piece_NNNNN.npz`, checkpoint format 3) instead of holding them; the finalize runs the surge pass a time segment at a time (`gkg_breadth_arms_windowed`), each segment loading its own bins and the 90 days before them, optionally in several processes. Motivated by scheduling, not speed: the two-feed run asked 250gb and no `parallel` node had more than 109 GB free; the whole-reach finalize was estimated at 215–315 GB for two feeds. | byte-identical | The per-bin body is one function (`_surge_pass`) for both passes; a bin reads only its own triples and its names' reaches above `bin − window`, so any segment with that lookback gives it the same slices. Against the 40 frozen golden digests (130-day corpus) through accumulate → checkpoint → finalize: reach in memory or spilled × segments of 60 d, 1 d, and 7 d with 3 workers, all six equal. Against the obvious O(window) reference at segment lengths 1–10,000 bins, with a fixture shown to see the lookback edge (two bins short changes an arm). 17 call-site mutants, 16 killed; the survivor (the loader's edge trim) is value-neutral by design and now has a direct test. On real two-feed data (Atlas, 2026-11-19): June–August 2021 through 15-day spilled chunks and 7-day segments on 4 workers, against the in-memory path's output at 30-day chunks: all 49 columns byte-equal, and the files' MD5s equal. | fixture (golden 130 days) + **real-sub** (two feeds, 92 days, 147 M triples in 7 pieces; `docs/study2_l2_diagnostics.md` 2026-11-19) | Full span run 2026-11-19 → 25 on both feeds (accumulate peak 73.3 GB, finalize worker 19.2 GB, 9.50 × 10⁹ triples); no full-span oracle exists, so byte identity rests on the fixtures and the sub-span. The real sub-span is shorter than the 90-day window plus a segment, so no lookback cut inside its data: the trim is covered by the fixtures only. The densest stretch holds 3.55 M triples a day, so a 60-day segment can need ~21 GB a worker; the finalize's request is computed from the accumulate's piece counts. A worker re-imports the package, so it checks its code fingerprint against the reach's before loading. |
| 23 | 2026-12-04 | **Phase 5's kernel tests on a gathered pooled Gram** (`mmd.permutation.gram_permutation_test`; `network/phase5.py`'s nine tests) — σ and the pooled Gram of each test built once; each draw is `permutation_test`'s own shuffle, its statistic read off the Gram's three blocks gathered in the shuffled order through `unbiased_mmd_squared_from_grams`. The RBF hoist this file declined on price in its *Declined* table: re-priced for §6.9.9's validation (amendment 2026-12-03), about 1,400 Phase 5 reads at the battery geometry at roughly 14 core-hours each, and Phase 5's real run. The owner's decision of 2026-12-04, on the condition that the claim class be byte-identical or within ULP, measured at production scale. | **≤ULP** (byte-identical on the i7-9750H's kernels; *corrected 2026-12-04 from byte-identical*, below) | **On the CPU production runs on** (Vanda, Xeon Platinum 8452Y, OpenBLAS SkylakeX, job 1692948): at the same set and B = 40, eight of the nine tests bit-identical; the linear joint test (`joint_robustness`) differed on 8 of 40 draws at one BLAS thread and 7 at two, its observed statistic by one last place and any draw by at most two, every p unchanged, the nearest draw 3.8e13 times the largest difference from the observed statistic. **The correction:** CI's AVX-512 runner failed the bit-identity tests at one of three shapes, both kernels; no kernel the i7-9750H can run reproduced it. An AVX-512 kernel's last place of a Gram entry can depend on where its rows sit in the product, so a Gram gathered from the pool need not be the bits of one built on the permuted rows; the old engine is no more bit-reproducible across CPUs. Tests now pin the gathering bit for bit on integer-valued samples, exact under any kernel, and the ≤ULP claim on real-valued samples: p exactly, each statistic within 1e-12 of the draws' scale. **On the i7-9750H:** at 468 event and 4,680 baseline windows (one validation set at the battery geometry): σ recomputed on each permuted order equals the hoisted σ on 20 of 20; the joint headline's statistic equals the old engine's on 60 of 60 draws; and run_phase5 on both engines gives every one of the nine tests the same observed statistic, p and draws, bit for bit, at B = 40 (9 of 9). Tests pin both engines equal at three shapes, both kernels and two seeds (`tests/mmd/test_permutation.py`), and every field of run_phase5's nine tests (`tests/network/test_phase5.py`). The faster form, each draw from z'Kz and the Gram's row sums, agreed only to 5.5e-11 relative there (31 of 60 draws exact) and is not used: the estimator's numerics are a protocol decision (`mmd/statistic.py`). | full | A p moves only where a draw sits within the last places of the observed statistic; measured 3.8e13 times that difference away on Vanda's kernel, and no p moved at either thread count. The consumer is a comparison of draws with the observed statistic (a threshold), so the margin is what bounds it, not the ULP count. The bit-identity this row first claimed rested on each Gram entry depending only on its pair of rows, which holds under the i7-9750H's kernels and not under AVX-512's. The per-draw identity was read on 60 and 40 draws, not 10,000. The joint headline costs 0.133 s a draw against 1.437 s (10.8×); the whole of run_phase5 66 s against 196 s at B = 40. §6.9.4's `timing_archive` still calls `permutation_test` with the rebuilt RBF statistic and is unchanged. |
| 24 | 2026-12-06 | **A window's read unpacks only its own packed bytes** (`eventset.index.DayCells.valid`, `3648fb9e`). Each read unpacked the whole day, 10,800 bytes an egg; it now unpacks bytes `first // 8` to the one holding second `stop - 1`, cut by `count`. Any other request (a range outside the day or reversed, a `packed` that is not 2-D, a row too short to hold `stop - 1`) takes the whole-day unpack unchanged. Priced for §9.5's calibration of E, whose matching was priced at about 104,000 core-hours at G = 4; the owner's approval of 2026-12-06 was of the per-day cache in *Declined*, which this form replaced on measurement. | **byte-identical** | **At the main set's scale** (Vanda job 1703658, seed 2026120620): a synthetic index of the main set's 5,844 days, 25 to 65 eggs a day, with reporting gaps and outages. On 84 windows (§4.5's plain match at all four T, Phase 5's exact-set preference, §7.8-D2's era match, two contrasts with the occupancy carried), every `MatchedWindow` field, the stream's state and the occupancy left behind were equal before (the module at `03f9905e`, read from git) and after: 2,113,991 candidate reads. A spy showed the before reads unpacking 10,800 bytes a row and the after reads 113 or 114. `tests/eventset/test_index_unpack.py` pins the read against the cells before packing, an oracle independent of either unpack; every `WindowCells` and `MatchedWindow` field against the whole-day unpack, through `match_window` and `match_contrast`; the values and exception types outside the day; no aliasing; and, by a spy, at most `T // 8 + 2` bytes a row and one unpack a day piece. Call-site mutants: bypassing the new read dies only on the spy test, as it must, since it is equivalent for the identity tests; nine others die. Measured 6.4× a candidate at T = 900 (385 → 60 µs), 3.5× at T = 3,600 to 10.7× at T = 60. The ~15× expected was not reached (`docs/phase3_diagnostics.md` 2026-12-06). | **full** | Identity is by construction: each byte unpacks to its own eight bits, and the window's reductions are integer sums and boolean ors. The tests and the run confirm it, and neither depends on the CPU's kernels. **One numpy behaviour was found:** `np.unpackbits` of an empty cut with `count > 0` returns unzeroed memory (numpy 2.4.6), so a read past the end of a short row keeps the whole-day path. No built index has a short row. A mutant that drops that guard is killed only probabilistically, through the garbage. The measurement also found 2026-11-14's 2.0–2.3 ms a candidate four to five times high; the old read costs 0.33–0.57 ms on Vanda. |
| 25 | 2026-12-06 | **The era check builds each window's feature at depth 5, without the whole-window echo** (`supervised.phase3.features.contrast_feature_matrices`, called by `controls.era_freeze.epoch_replicate`; `d56e1b01`). Before, `epoch_replicate` built `contrast_features` (depth 6 and the echo) and read depth 5 off it (`at_depth`); §7.8-D2's check reads only depth 5. Priced for §9.5's calibration of E, 8,000 checks of about 1.03 M windows each at G = 4, R = 400; the owner's decision of 2026-12-06, applied to the era check in §9.5 and in the real check alike (design notes, fifth entry, item 3). | **byte-identical** | **At §9.5's own geometry on Vanda** (jobs 1705153 and 1705948, seed 2026120622, commit `c78cb7ee`): §9.5's clean and planted trial archives on a coverage of the main set's span (28 to 65 eggs, 600 gap days, a quarter of the windows starting at a gap), §9.5's E = 4 epochs (147, 127, 121 and 73 events, ten baselines each), 200 replicates an archive. "Before" was `features.py`, `era_freeze.py` and `era_check.py` at `9dec75c7`, read from git and run as modules of their own. All 3,200 event and baseline arrays of 1,600 epoch-replicates (2,035,976 windows, 76,752 with unreported seconds) were equal bit for bit. 16.9 ms a window against 81.5 (4.8×). `tests/supervised/phase3/test_features.py` pins the matrices against `contrast_features(...).at_depth(depth)` bit for bit at each locked depth, and by spies that no depth-6 window and no echo is built; `tests/controls/runners/test_era_check_driver.py`'s profile test that the run builds the matrices and not the echo. Call-site mutants: `era_freeze` back on the depth-6 build, and the matrices building the echo, both killed. | **full** (§9.5's geometry) | Identity rests on row 20's measurement: iisignature computes a level from the levels below it, so a depth-5 signature is depth 6's leading coordinates. It holds for the pinned iisignature; a change of library or version re-opens it, and row 20's pinning test fails first. Headline Test A and Test B still build depth 6 with the echo. `e_calibration.sizing_p` reaches the new build through `epoch_replicate`, which is the same arrays. |
| 26 | 2026-12-06 | **The era check scores Test A by sufficient sums** (`mmd.permutation.linear_sum_permutation_test`, called by `controls.runners.era_check.epoch_replicate_p`; `d56e1b01`). The linear unbiased MMD² of each draw is read from the groups' sums (‖t‖² − Σ‖x‖² within a group, ⟨t_x, t_y⟩ across), in O((n + m)·d) a draw, on `permutation_test`'s own index stream. A draw whose value lies within `SUM_ENGINE_GUARD · u · (d + 2(n + m) + 64) · S` of the observed statistic is re-evaluated by `linear_mmd_squared` on the permuted rows, so each comparison with the observed statistic is decided as production decides it. The observed statistic is `linear_mmd_squared(X, Y)`. The *Declined* table's O(n·d) sum form, re-priced: at §9.5's scale Test A on production's engine is about 1.15 M core-hours. The owner's decision of 2026-12-06 (design notes, fifth entry, item 3), on the era check alone: headline Test A, Test B and every other caller keep production's engine. *Extended 2026-12-07 (branch `s1-sizing-sum`; the owner's decision of 2026-12-06, design notes ninth entry, Q12):* §9.5's sizing in a real run, and in its synthetic stand-in, scores the headline's pooled Test A on this engine too (`controls.runners.e_calibration.sizing_p` with `engine="sum"`: the same φ-weighted depth-5 features, B and permutation seed as production's). The engine is fixed by the run's kind (`scripts/study1_e_calibration.py`'s `SIZING_ENGINE`) and written into the plan and every sizing record. The pilot's sizing, submitted before the decision, and headline Test A on the archive keep production's engine. | **≤ULP**, with no p changed. *The sizing (2026-12-07): ≤ULP, no p changed in 100 replicates at the sizing's geometry (Vanda `1710654`, seed 2026120634; `docs/phase6_diagnostics.md` 2026-12-07, third entry): every c, plants a = 0.5–4, largest draw difference 7.2e-16 of the scale, nearest distinct draw 191,569× that away; 8.9 s against 6,476 s a replicate* | **At production geometry on Vanda** (the same jobs, seed and commit as row 25), against `run_test_a_on_features` on the same features, seed and B = 10,000, c cycling over 0.5, 1 and 3. **Part B:** 260 replicates at nine geometries, from the E = 1 epoch (468 events, 4,597 to 4,651 baselines) down to the merge floor (2 events, 8 baselines: 45 labelings), 2.6 M draws. **Every p identical, every observed statistic bit-equal, no comparison with the observed statistic flipped.** The largest difference in a draw was 1.4e-15 of the terms' scale S (about 6 machine epsilons), at most 8.7e-6 of the band. The nearest distinct draw to the observed statistic sat at least 8.9e4 times the largest difference away. The band handed 8,085 draws back to `linear_mmd_squared`: the 8,075 redraws of the observed labelling at three events or fewer, 4,717 of which tie it bit for bit in production, and 10 distinct draws inside the band at 73 and 468 events. **Part A,** end to end at row 25's geometry: the old features on production's engine against the new features on this one on 160 replicate-epochs, and this engine on both feature sets on all 1,600: every p identical, and each archive's verdict (the clean passing, the planted failing every epoch at its provisional plant) the same both ways. 9.8 s a replicate against 6,646 s at 468 events; 0.16 s against 0.8 s at 2. `tests/mmd/test_permutation.py` (`TestTheSumEngineIsThePermutationEngine`) pins every draw bit for bit on integer samples (n < m and n > m), the p and each draw within 1e-12 of the draws' scale on real-valued ones, that the band keeps the p at 2 + 8 where the sum form alone moves it, and the refusals; `tests/controls/runners/test_era_check.py` the era check's p against production's at (2, 8), (2, 20), (3, 30) and (12, 120) × c, and by a spy that headline Test A never reaches it; `test_era_check_driver.py` and `test_e_calibration_driver.py` the same through both drivers' `main`. Call-site mutants: the era check back on production's engine, the band at zero, headline Test A on the sum engine, the observed statistic by sums, the band re-evaluating the observed rows, two n > m slicing errors, and the era check's B, c and depth refusals dropped, all killed; `gather_x` forced true survives, value-neutral by design. **The sizing, pending measurement (2026-12-07).** The evidence at the sizing's geometry is Part B's 20 replicates at 468 events, which the bench placed itself: events uniform over the span and baselines anywhere in it, not the size step's match. A measurement of 100 replicates at exactly the sizing's geometry is prepared and not run: the driver's plan on the pinned registry and egg-host snapshots, the size step's match, §9.5's archive at magnitudes on the bisection's path, c over the locked grid, B = 10,000, and a seed of its own, 2026120634 (`scripts/study1_era_engine_bench.py` part C; `scripts/hpc/bench/study1_sizing_engine_vanda.pbs`, about 210 core-hours). It reads each p three ways on the same features and seed: the sizing's entry, the engine with its band counted, and production's. Its result goes in `docs/phase6_diagnostics.md` and here. The wiring's tests: `test_e_calibration.py` (`TestTheSizingEngines`) pins the sum engine's sizing p equal to production's on the same draws at 2 + 8, 2 + 20, 3 + 30 and 8 + 80, three seeds each, B = 999; spies pin each engine's arguments and that the other engine is not reached; the refusals of an unknown engine and of c are pinned on both. `test_e_calibration_driver.py` (`TestTheSizingEngine`) runs through `main`: a real run on the sum engine at B = 10,000 and its seed, a stand-in at B = 39, and the pilot on production's engine, each recorded p equal to production's on features rebuilt from the records; `size` and `compose` refuse an engine that is not the kind's. Call-site mutants, 2026-12-07, on a copy of `863da545` (`PYTHONDONTWRITEBYTECODE=1`, every `__pycache__` cleared, an unmutated control exiting 0 on both test selections): the real run's engine reverted to production's (in `SIZING_ENGINE`, in `sizing_p`'s switch, and at `size`'s call), the sum engine's seed dropped and its B hard-coded to 10,000 (each in `sizing_p` and at `size`'s call), the pilot's engine flipped to the sum engine, `size`'s and `compose`'s plan checks bypassed, `compose`'s record check dropped, `sizing_p`'s unknown-engine and c refusals dropped, and the sum branch weighted at depth 4: all 14 killed (exit 1). The real run's and the pilot's engine mutants are killed again with the engine table's own test deselected, by the tests through `main`. | **full** | **Without the band the sum form moves p.** On Vanda it moved 53 of the 90 replicates at three events or fewer (3,561 comparisons flipped), where a redraw of the observed labelling ties it exactly in production and lands a last place off in the sum form; on the workstation 11 of 20 at 2 + 8 and 15 of 20 at 2 + 20. The band is what keeps the claim, and the band-at-zero mutant is killed. Relative differences reach 2.9e-5 on a draw near zero, where both forms cancel and neither is the more accurate; the consumer is the comparison with the observed statistic, so the margin, not the ULP count, bounds it. The pin of the band's width is an argument plus this measurement, not a proof for every input. Measured on Vanda's kernels (Xeon, OpenBLAS); the observed statistic and every handed-back draw are production's own arithmetic on any CPU. |
| 27 | 2026-12-10 | **The §5.1 feature at τ_s\* = 3 through its exact polynomial form, for the in-memory synthetic calibrations** (`gcpsig.paths.polynomial_feature.polynomial_features`, built on branch `s1-compute-cut-b`; amendment 2026-12-10, [G-2], drafted in `docs/drafts/amendments_2026-12-10_G.md` at `743930ee`, the owner's decision of 2026-12-10). Each coordinate of a sub-path's signature is an exact polynomial of degree ≤ L in its three one-second steps, so the feature is a fixed map applied to the mean of the complete sub-paths' monomials: 35, 56 or 84 monomials against 340, 1,364 or 5,460 coordinates. The map is derived exactly in integer arithmetic (Chen's identity over the lift's six linear pieces) and rounded once to float64; its rank (25, 44, 70) and digest are checked before any use. The same complete-sub-path mask, the same divide by the count kept and the same exception types as `subpath_expected_signature`. Phase 4's span (`feature_span`, `monomial_exponents`) moved into the same module, byte for byte. **Built, not yet routed:** no harness reads it until phase 2 of the build, and no lock-in run before the 20-replicate check of [G-2]. Priced by [G-2]: about 20,000 core-hours on the lock-in's period tiles beyond the byte-identical batching, and 2,000–4,000 more on the central windows. | **accepted-risk** | **The measured difference** (`docs/phase2_diagnostics.md` 2026-12-10; seed 2026121001; numpy 2.4.6, iisignature 0.24). Against production's `subpath_expected_signature` on 900 windows a depth (binomial networks of 10, 30 and 65 eggs, Gaussian series and a 3 × t₃ stress law; every second reported, null cells, outages; T ∈ {60, 300, 900, 901, 3600}) and 19,998 single sub-paths a depth: on the windows of the laws the harnesses draw, **absolute ≤ 1.15e-14, level-scale relative ≤ 3.7e-15, term-scale relative ≤ 2.9e-14** at every depth. Over every draw, the stress law included: absolute 5.5e-5 (on coordinates of order 1e12), level-scale ≤ 9.4e-15, term-scale ≤ 1.2e-13 on windows and ≤ 1.7e-11 on single sub-paths. The elementwise relative difference reaches 9.7, only on coordinates whose reference is below 2e-16, zero up to rounding. Against exact rational arithmetic the polynomial form is within 6.5e-16 term-scale everywhere measured, and iisignature within 8.2e-15 on windows and 1.5e-11 on its worst sub-paths: where the two disagree, iisignature is the one off. The fitted alternative (a least-squares fit, as Phase 4's span) was worse on every statistic, up to 7.7e-4 level-scale at L = 6, and was not taken. **Tests** (`tests/paths/test_polynomial_feature.py`, 204): agreement to 1e-11 term-scale across the laws, missing-data patterns, T ∈ {60, 300, 900, 3600} and L ∈ {4, 5, 6}, 350× the worst measured; `TestCheckHasPower` (a transposed word, reversed word order, lead and lag swapped, one coefficient off by 1e-9, each caught); identities on the exact map (level one, the lead-lag area, the time words' 1/n!, homogeneity, the shuffle product on 60 pairs); the digest and rank refusals through `polynomial_features`; exception types against iisignature's on eight bad inputs; Phase 4's span, monomials and simulated block scores byte-equal to the pre-move code at `8ed661db` (`tests/controls/test_phase4_knn_archives.py`). 13 hand mutants (the digest, rank, tau and dtype guards, the mask, the divide, the refusal order, the map, and the span's seed, source and monomial order) killed against an unmutated control. **Speed**, one core, the i7-9750H, a 65-egg 900-s tile: 0.077 ms batched against 12.85 ms through production's path at L = 5 (166×); 0.059 against 7.06 ms at L = 4, 0.121 against 36.7 ms at L = 6. The tile's draw (3.6 ms) is now most of a tile's cost. | **fixture** (the harnesses' laws, tile and window lengths, and depths, per window; no verdict compared) | **A verdict whose statistic sits within the difference of its cut could read differently under the two forms**, §9.1's choice of c and §9.2's threshold among them. The difference is bounded per coordinate here, not per verdict: [G-2]'s 20-replicate check through each harness's own entry point is what compares verdicts, and it has not run. Two forms of one feature now coexist (file-reading runs stay on iisignature), so a record must state which it read and the gate must refuse one that does not; neither exists yet (phase 2). The digest pins the map's bytes, not the evaluation's: the batched matrix products sum in an order set by the BLAS build, a difference of order ε between machines. A law whose steps differ by many orders of magnitude within one sub-path would see larger differences than measured, iisignature's by Table 3 of the entry. The speed is the laptop's; Vanda's is unmeasured. |
| 28 | 2026-12-10 | **§5.1's sub-path feature signs a window's complete sub-paths in one iisignature call** (`paths.features.subpath_expected_signature`, through the new `paths.transforms.lift_to_paths` and `paths.signature.truncated_signatures`; `lift_to_path` now routes through `lift_to_paths`; branch `s1-compute-cut-a`). Each complete sub-path was lifted and signed in a Python loop, 300 calls of each for a 900 s window at τ = 3. Now there is one stacked lift, by the same arithmetic, and one `iisignature.sig` call, and the rows are summed in sub-path order one at a time, not by `sum(axis=0)`. Every caller of the §5.1 feature reads it: Phase 3's windows, the period rule's tiles in §9.2, §6.8.6, §6.8.7 and §9.4, and the era check. The owner's compute cut of 2026-12-10, lever 1. | **byte-identical** | `tests/paths/test_subpath_batched.py` (151 cases) against the loop at `8ed661db`, copied into the test. The cases: 72 windows, each with its mask and without, over two draws, 10, 30 and 65 eggs, three gap patterns and (τ, L) at (3, 5), (3, 6), (15, 5) and (3, 4); windows τ does not divide; one-sub-path masks; float32 and NaN series; eleven refusals of the same type; the lift and the signature row by row. The harnesses: `period_floors.run_set` and `tile_readings`, `genuineness_validation_period.event_block_sums`, `period_reading.event_block`, `period_battery.read_tile`, and `window_feature` on the real 1998-08-21 fixture. iisignature is pinned at 0.24 by test. Call-site mutants: a pairwise sum (102 fail) and the mask dropped (47) are killed; `sum(axis=0)` survives, equivalent on numpy 2.4.6, and is not used. Production scale: `docs/phase2_diagnostics.md` 2026-12-10 (second entry). | **harness entry points** and the real fixture; production A/B in `docs/phase2_diagnostics.md` 2026-12-10 (second entry) | Rests on iisignature running its single-path routine on each path of a stack. A version change re-opens it, and the pin fails first, as for rows 20 and 25. The lift's checks are the old ones, shape and depth; neither function ever checked for finite values. |
| 29 | 2026-12-10 | **§6.8.6's and §6.8.7's period arms read the tile features without the floors' triples** (`controls.runners.period_floors.tile_features`, which `tile_readings` now calls; called by `genuineness_validation_period.event_block_sums` and `period_reading.event_block`). Both took `tile_readings(...)[0]`, so every tile's registered M_b triple (`network.phase5.registered_triple`) was computed and thrown away: 31 roster variants × 6 schedules × 23,235 tiles a §6.8.6 replicate. Lever 2.1. | **byte-identical** | `tests/controls/runners/test_period_tile_features.py`. `tile_features` equals the features of `tile_readings` as it stood at `8ed661db` (copied, `tobytes`) at three shapes. Both arms are run through their entry points with that body patched in, bytes equal, and call counts of 36 and 6. With `registered_triple` made to raise, neither arm computes a triple. Call-site mutants: each arm put back on `tile_readings(...)[0]` is killed. The features are one function's in both forms, so the identity is by construction. | unit and harness entry points; production A/B in `docs/phase2_diagnostics.md` 2026-12-10 (second entry) | None beyond row 28's. §9.2's floors still read both features and triples through `tile_readings`. |
| 30 | 2026-12-10 | **§9.4's period sizing reads a tile drawn the same at the cell's next grid point once** (`scripts/study1_period_battery_calibration.py`, `run_sizing` and `same_window`). A sizing replicate draws every event tile at each of the 12 grid points of each power cell. A cell injects only its events' tiles, so an event it does not inject (another category's, an event holding none of the family's eggs, one with no populated egg) is drawn the same at every point and was read at each. A tile is now read only where its window differs, in any field, from the one drawn at the cell's previous point; arrays are compared by shape, dtype and bytes. Otherwise that reading is reused. Every tile is still drawn, on the same seeds and in the same order. Lever 2.2(b). | **byte-identical** | `tests/controls/runners/test_period_battery_sizing_reads.py`. The oracle is `run_sizing` at `8ed661db`, copied, run on a 4-event geometry built so that each kind of power cell leaves an event uninjected, with and without a background, both halves, two replicates: JSON equal. Through `main` (`task --part size` twice, then `size`), both ways, every record is equal but its provenance, and `sized.json` is byte-equal. A spy counts reads against an independent count of the draws that differ from the cell's previous point. Mutants: reading every tile again is killed by the spy only, as it must be; reusing a reading without the equality check is killed by every equality test. `same_window` is tested field by field. | toy geometry through `main`; production A/B in `docs/phase2_diagnostics.md` 2026-12-10 (second entry) | A reading is reused only for a window equal in every field, so it cannot change a value. The draws are not saved, only the reads of unchanged tiles. The second, sign-flipping half's shared tasks draw and read the first half's shadows again (lever 2.2(a)); that repeat was **not** removed, because removing it changes the task table, `owed.txt` and what `gather` deposits. |
| 31 | 2026-12-10 | **Three job files' reservations sized to their use** (lever 3; no code changed). `scripts/hpc/lockin/study1_era_check.pbs`: the place step is one task of 12 cores at 30 h, not four of 50 at the header's 168 h, and its COST is re-priced from about 2,580 core-hours to about 77, from 2026-12-06's matcher and a re-timed index build. `scripts/hpc/lockin/study1_genuineness_validation_period.pbs`: stage 1 is four packs of 20 cores, not 24, so each fills 5 rounds; a stage-2 pack stays at 24. `scripts/hpc/calibration/study1_phase4_control_run.pbs`: 20 workers, not 12, since every task's count but the response task's 12 is a multiple of 20. | **byte-identical** | A placement record is seeded by its group and replicate, and the freeze is the same however the tasks split (`test_the_freeze_is_the_same_whichever_tasks_draw_it`). A §6.8.6 task is its own process. The Phase-4 control's values do not depend on the worker count (`test_a_task_returns_what_the_block_returns_for_any_worker_count`). Only provenance moves: workers, host and timing. The job-script audits (`test_calibration_guards.py`, `test_configs_held_to_k.py`, `test_shell_syntax.py`) and the jobs' own tests pass. The index build was re-timed (`docs/phase3_diagnostics.md` 2026-12-10). | reservations, not values | Reserved core-hours saved, estimated: the era place step about 230 at the new figures, with Vanda's start debit falling from 4 × 8,400 to 360. §6.8.6's stage 1 about 1,260 at the pilot's 15.7 h a replicate. The Phase-4 control's kNN tasks about 800 (7.4% of the 2026-10-10 run's 10,873). Every place, pilot and pack figure is still sized from its pilot before submission. |
| 32 | 2026-12-10 | **The in-memory synthetic calibrations routed through the polynomial form of row 27, and §9.4's unthinned nulls cut to their first 250** (branch `s1-compute-cut-b`, phase 2; amendment 2026-12-10, sixth entry [G-2] and fifth entry [G-1], lever 7). *Routing:* every in-memory harness computes its τ_s\* = 3 feature through one of three bridges that take the form (`gcpsig.paths.polynomial_feature.stack_features`, `window_feature_in`, `series_features`). These are §6.8.6's two arms, §6.8.7's period reading, §9.2's floors, §9.1–§9.2's event-set engine and the harnesses on its replicate (§6.8.3's routing and generators, §6.8.5's level-locus verification, §10's cells), §6.8.4's XOR ablation and §9.4's two batteries. Each lock-in entry point defaults to its module's `DEFAULT_FEATURE_FORM`, the polynomial form. Each engine function the file-reading runs share defaults to iisignature, so the form is chosen per caller. Any τ_s ≠ 3 and `tau=None` go through iisignature. Every record states `feature_form` and `feature_digest`, and the lock-in gate refuses one that states neither, another form or another digest: the aggregator's echo tables, §9.4's `verdict_failures` and `records_feature_form`, and the drivers' compose steps. *Lever 7:* §9.4's unthinned twin reads each null's first 250 with no second stage, and reports its count and its exact one-sided 99% upper bound beside the rate. `central_step_plans` draws the unthinned geometry's nulls to 250, and the period rule's unthinned design has `null_replicates` 250. The gate refuses an unthinned null read over any other count, on the verdict given and on the one its deposit recomposes to (`unthinned_null_failures`). | **accepted-risk** (routing); **scope** (lever 7) | *Routing:* row 27's per-coordinate bound, and [G-2]'s check, which compares verdicts: each harness's own entry point, 20 replicates both ways (`scripts/study1_polynomial_feature_check.py`; `docs/phase2_diagnostics.md` 2026-12-10, third entry, and the run's read, 2026-12-14: all eleven harnesses at the registered geometry, 201 tasks, every non-float leaf equal and 0 of 3,227 p-values apart, the feature within 4.9e-15 level-scale relative, the largest float differences two Test C AUCs at 0.43% and 0.30%). The iisignature branch of each bridge is production's function to the byte (`tests/paths/test_polynomial_feature_bridges.py`). Each harness agrees both ways at its test geometry, every non-float leaf equal (`tests/controls/runners/test_polynomial_feature_harnesses.py`). The file-reading runs are pinned to iisignature by the `iisignature_only` fixture on their 17 test modules, and seven call-site mutants routing one each through the form are killed. The dated measurement scripts are pinned to iisignature (s1-measure-pins; `tests/controls/runners/test_measurement_feature_pins.py`). The gate's refusals are tested through `aggregate_verdicts`, `verdict_failures`, the drivers' compose and `record_failures`. *Lever 7:* `tests/controls/runners/test_battery_lockin.py` (`TestTheUnthinnedNulls`, the bound against SciPy's exact interval) and `test_battery_lockin_driver.py` (the plans' task tables, the gate's refusal on both branches). | harness entry points at test geometry; the check at the registered geometry with the drivers' provisional upstream values | **Routing:** a verdict whose statistic sits within about 1e-12 relative of its cut could read differently in the two forms. So could a permutation that ties the observed statistic in exact arithmetic: rounding decides either form (`period_rule.run_period_test`'s notes), and the check found one at the period reading's five-block test geometry (p 0.33 against 0.32, the identity permutation); at the lock-in's 414 blocks the identity's probability is 6⁻⁴¹⁴. The check reads the drivers' provisional upstream values, not §9's. A harness that fails it flips its `DEFAULT_FEATURE_FORM` to iisignature. **Lever 7:** the unthinned report's nulls are read over 250 replicates, where they were read over the gate's count, to 2,000; their bound is wider and is reported with them, as the amendment states. They decide nothing. |
| 33 | 2026-12-26 | **The steps after K spread over a node's processes: matching, feature building and the period tiles** (branch `s1-many-core`, `f7235afc`, `e5d73696`; `gcpsig.many_core`, `gcpsig.paths.day_reader`, `gcpsig.eventset.match_ahead`, `gcpsig.supervised.phase3.many_core`, `gcpsig.network.many_core`, `gcpsig.alternatives.many_core`, `gcpsig.supervised.supplementaries_many_core`; the drivers' `--workers`). Every match, feature, statistic and p-value is computed by the registered function; the new code decides where and when. **One thing is new code's own: a window's arrays.** `gcpsig.paths.day_reader` decodes a day's rows once and cuts each window from them, where `build_window` decodes the row groups a window touches again for each window; it leaves to `build_window` whatever is not a plain grid. A first pass of the registered driver notes the inputs a registered function would be given, a spawn pool calls that function on them, and the registered driver is run again reading the answers, each stored under the exact bytes of its inputs, or under the tile, block or day it belongs to. A call that raised, or whose input was not noted, is made in place. The archive's index is built a file to a process and held once. `--workers 1`, the default, replaces nothing. | **byte-identical** | Each module's tests run the registered path and the shared one on the same synthetic archive and compare records byte for byte, and count the calls served from store so the comparison cannot pass by computing everything in place. Phase 3's, Phase 5's, the battery's and the supplementaries' whole scripts are run at one process and at more, record files equal but for their provenance. The day reader's windows are compared with `build_window`'s by bytes and memory order (`tests/paths/test_day_reader.py`), and **in every run on its own archive**: the first window a process cuts, and about one in a hundred of the others, chosen by the window alone, are built by `build_window` too, and a difference stops the run; Phase 4's run, which saves its chunks as it goes, then stays stopped (`READER_DIFFERS.txt`). No file a lock-in verdict imported is changed. | fixture through each script; production-scale timings on a made-up archive, `docs/phase3_diagnostics.md` 2026-12-26 | The pool refuses to start unless `OMP_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are 1. Results are compared on one processor type at a time: as before this change, a run is to stay on one type of node. |
| 34 | 2026-12-26 | **The permutation tests' shuffles shared out: Tests A, B and D, Test C's headline fits, Phase 5's nine tests an arm** (`7086ff61`; `gcpsig.mmd.permutations_ahead`, `gcpsig.supervised.tests_many_core`, and the two `many_core` modules above). `permutation_test` is run on row numbers, so its own shuffles say which rows each group holds. Each process runs the registered test in full on its own copy and computes the registered statistic only for its share of the shuffles; the registered test is then run once more reading those values. Every process also computes the observed statistic, and any difference in its bits stops the run. Phase 5's tests, small enough to stay whole, go one to a process. | **byte-identical** | `tests/mmd/test_permutations_ahead.py`, `tests/supervised/test_tests_many_core.py`: statistic, null distribution and p-value equal to the bit against the registered test, and a spy that the main process computed none of the shared values. At the main set's size on Vanda (job `1843518`): Test A at L = 4, 5 and 6 under both kernels, and Test B, equal to the bit, at 6 to 40 shuffles each. | **full** (sample sizes and feature lengths of the main set, made-up data; reduced shuffle counts) | The equality at full size was read on 6 to 40 shuffles, not 10,000: a shuffle's statistic depends on its own rows only. |
| 35 | 2026-12-26 | **The pseudorandom clone, Phase 1's cleanings and the day-of-year profile spread over processes** (`053ce11c`; `gcpsig.controls.many_core_archive`; `--workers` on Phase 4's `clone` and Phase 1's `clean` and `day-of-year`). A day's clone file, a year's cleaning and a day's statistics are each written or read by the registered function in a process of its own, in the registered order of results. | **byte-identical** | `tests/controls/test_many_core_archive.py`: every file and record equal at one process and at more, on synthetic daily files; failures in a day or a year raise as they did. Mutants of each guard are killed. | fixture; the main set's size is timed in `docs/phase3_diagnostics.md` 2026-12-26 | A cleaning uses at most one process a calendar year, so its largest year bounds its wall time. |
| 36 | 2026-12-26 | **Phase 4's holdout fit and scan read a day's rows once, over processes** (`053ce11c`; `gcpsig.controls.many_core_scan`; `--workers` on `fit`, `--read-by-day` on `scan`, for the primary run and §8's two arms). The scan decoded the row groups a window touches, up to a day's rows or more, again for each window; each window is now cut from its day's rows, decoded once (row 33's reader, and its check in the run). The fit's windows are built a day to a process and scored by the registered fit in the main one. The job files cut the scan into 28-day chunks in one block, where they had 92-day chunks in six; the scores do not depend on the cut. | **byte-identical** | `tests/controls/test_many_core_scan.py`: the fit's saved arrays and every chunk's scores equal at one process and at more, by year and by day, on synthetic archives with gaps and short windows, for the primary run and both arms. | fixture; the main set's size is timed in `docs/phase3_diagnostics.md` 2026-12-26 | The scan's pool is the registered `multiprocessing.Pool`, which waits for ever if a worker is killed from outside: the job's walltime bounds it, and a resubmitted scan resumes at the missing chunks. |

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
justification is recorded here. Six regenerations so far.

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

### 2026-09-11 — the corpus half now digests what the families read (not a performance change)

**Claim class: not applicable — this repairs the gate's diagnosis, and moves no output.**
Recorded here because the regeneration policy points at this file.

The gate's docstring promised a **two-part digest, so a failure is diagnosable**: a corpus
mismatch means the generator drifted, an output mismatch with the corpus intact means the
pipeline changed. The corpus half could not deliver that. It skipped every **nested** column —
which on the gkg table is all four fields the families score, `v15_tone`, `v1_counts`,
`v21_all_names` and `v21_enhanced_dates` — because a nested column comes back from
`to_numpy()` as an object array and `digest_array` refuses one. And for `bin_status` it hashed
only the row count, which is 3 × 389,856 for any full-grid table.

**Measured before the change** (`l2/` chunk 1, round 2, claims lens): one-token edits to the
generator in memory, each compared against the committed file.

| drift | corpus digests moved | L2 digests moved |
|---|---|---|
| none | 0 | 0 |
| tone draw `normal(0, 4)` → `normal(0, 5)` | **0** | 4 |
| KILL draw `integers(1, 90)` → `integers(1, 91)` | **0** | 2 |
| `bin_status` offset `+4` → `+5` | **0** | 23 |

Each would have read as a pipeline change, and under this section's own policy would have been
entered here as one.

**The change:** nested columns route through `digest_sequence(to_pylist())`, as strings already
did, and the corpus comprehension now covers `bin_status` alongside the three L1 tables.
`to_pylist()` renders a struct as a dict in field order and a float by its shortest round-trip
`repr`, so the rendering is deterministic — confirmed, not assumed: two processes under
different `PYTHONHASHSEED` values produced byte-identical digest files.

**The diff is purely additive, and that is the check that nothing else moved.** Corpus 10 → 19
digests: the four nested gkg columns and five `bin_status` content columns added, **all 10
existing corpus digests unchanged and none dropped**, and **all 49 L2 digests unchanged**. The
regenerated file matches the independently computed digests exactly.

**Power, both directions.** After: the same three drifts each move exactly one corpus field —
`gkg.v15_tone`, `gkg.v1_counts`, `bin_status.status` — and the unperturbed gate passes. Reverted
code against the new file fails with exit 1, naming the 9 new fields, so a revert of the fix
cannot pass silently.

### 2026-09-12 — the corpus gained commemorative GKG articles (not a performance change)

**Claim class: not applicable — this widens what the gate can see, and moves three outputs.**
Recorded here because the regeneration policy points at this file.

The 2026-08-04 entry above fixed exactly this hole on the **mentions** side of §4/§6. The **GKG**
side was left as it was: every row of the corpus carried an empty `v21_enhanced_dates`, so
`_dominant_enhanced_date` returned `None` for all 13,280 articles and the lag test never ran.
Measured by the `l2/` linear lens (2026-09-12) with the rule inverted
(`lag_days <= max_lag_days` → `>`, i.e. keep *only* commemorative articles): **0 of 13,280 rows
changed hands, and all five golden tests passed — the whole-load gate, the chunked producer and
the checkpoint path.** Coverage confirms it: `families/attention.py:375-384,403-404` — the body of
`_dominant_enhanced_date` and the lag comparison — were unexecuted by the golden run.

**The change.** 18 % of articles now carry a dominant fully-resolved ENHANCED date 400–4,000 days
before publication and 12 % carry a contemporaneous one, so both branches of the rule run. Drawn
from **its own generator** (`_SEED + 2`), as the mentions fix was, so no other draw moves.

**What moved, and that is the check that nothing else did.** Of 19 corpus digests, exactly
**one**: `gkg.v21_enhanced_dates`. Of 49 L2 digests, exactly **three**:
`sal_gkg_breadth`, `sal_gkg_breadth_topdecile_surge`, `sal_gkg_breadth_total_surge` — §6 is
numerator-only, so it moves the share and not which bins have a row, and the three `state_`
columns are unchanged.

**Power, after.** The same inverted rule now fails all three producer paths, 3 digests each
(37 verified unchanged). `test_the_corpus_actually_reaches_the_paths_it_claims_to` also asserts
directly that the filter drops some articles and changes a `gkg_breadth` value, so a future corpus
tweak that flattens this fails there rather than quietly reducing the gate's reach again.

### 2026-10-17 — families 2 and 5 apply the GKG anniversary filter (not a performance change)

**Claim class: not applicable. This is a correctness fix, and it moves twelve outputs.**
Recorded here because the regeneration policy points at this file.

App A.2 and A.5 of `proposal_study2.tex` give the emotion and human-impact families the GKG
anniversary filter. Neither applied it until amendment 2026-10-17 (the `clustering/` round's
lens 1, K1). The full-span effect is measured in `docs/study2_families_diagnostics.md`
2026-10-17. The corpus did not need to change, because the 2026-09-12 regeneration above
already put commemorative ENHANCED dates on 18 % of its articles. The L2 GKG projection gained
`v21_enhanced_dates` in `_CHUNK_COLUMNS`.

**What moved, and that is the check that nothing else did.**
- Of 19 corpus digests: **none**.
- Of 49 L2 digests: exactly **twelve**. These are `sal_` and `state_` for `emotion_polarity`,
  `emotion_polarity_dediurn`, `emotion_polarity_mean`, `emotion_polarity_sum`,
  `human_impact_max` and `human_impact_p95`.
- The `state_` columns move here, unlike in 2026-09-12. These two families drop the filtered
  article outright rather than only from a numerator. A corpus bin whose readings were all
  commemorative therefore loses its row. Measured on the corpus: 297 human-impact bins and
  194 emotion bins go from `defined` to `undefined_present`. One more human-impact bin goes
  there from `no_baseline`, and one goes from `defined` to `no_baseline`, since its baseline
  lost the rows. On the real span no bin loses its row
  (see the diagnostics entry).

**Revert check.** With `_contemporaneous_articles` replaced by keep-all in both modules, the
whole-load digests equal the pre-regeneration file **exactly**: 0 fields differ. Against the
committed file they differ in exactly those twelve. With the filter on, the digests match the
committed file. Regenerated under `NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR"`, as
the gate's docstring requires.

### 2026-10-18 — family 5 drops year-valued KILL tolls, and the corpus gains them (not a performance change)

**Claim class: not applicable. This is a protocol change, and on this corpus it moves no output.**
Recorded here because the regeneration policy points at this file.

Amendment 2026-10-18 (second entry; the `clustering/` round's lens 1, K8) has both human-impact
arms drop every KILL claim numbered 1900–2030. The full-span effect is measured in
`docs/study2_families_diagnostics.md` 2026-10-18. The corpus's KILL tolls are drawn from 1–89,
so the exclusion was a no-op here: with it built and the corpus unchanged, all 5 gate tests
passed. The corpus therefore gains a year-valued KILL claim, with no object type, on 3 % of its
articles, drawn from their own generator (`_SEED + 3`) so the earlier draws are untouched.

**What moved, and that is the check that nothing else did.**
- Of 19 corpus digests: exactly **one**, `gkg.v1_counts`.
- Of 49 L2 digests: **none**. Every added toll is a year, the build drops it, and a bin left with
  no other KILL claim was not KILL-bearing before. The chunked and checkpoint producers reproduce
  the committed `sal_` / `state_` digests on the new corpus too.

**Revert check.** With the exclusion disabled, the L2 digests differ from the committed file in
exactly four fields, on both the whole-load and the chunked producer: `sal_` and `state_` for
`human_impact_max` and `human_impact_p95`. The `state_` columns move because a bin whose only KILL
claim is a year becomes KILL-bearing. `test_the_corpus_actually_reaches_the_paths_it_claims_to`
now also asserts that contemporaneous articles carry year-valued tolls and that none sets a bin's
max; with the exclusion disabled, it fails. Regenerated under
`NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR"`.

### 2026-10-20 — family 5's 95th-percentile arm ranks distinct numbers, and the corpus repeats tolls (not a performance change)

**Claim class: not applicable. This is a protocol change, and on this corpus it moves no output.**
Recorded here because the regeneration policy points at this file.

Amendment 2026-10-20 (the `clustering/` round's lens 3, I1) has the 95th-percentile arm rank a
bin's distinct KILL numbers rather than its distinct claims. The full-span effect is measured in
`docs/study2_families_diagnostics.md` 2026-10-20. No bin of the corpus carried one number twice,
so the change was a no-op here: with it built and the corpus unchanged, all 5 gate tests passed.
The corpus therefore repeats the ordinary toll of 30 % of the KILL-bearing articles under another
object type and country, drawn from their own generator (`_SEED + 4`) so the earlier draws are
untouched.

**What moved, and that is the check that nothing else did.**
- Of 19 corpus digests: exactly **one**, `gkg.v1_counts`.
- Of 49 L2 digests: **none**. A repeated number adds no distinct number, so the arm as built
  reads the same bins as before. The chunked and checkpoint producers reproduce the committed
  digests on the new corpus too.

**Revert check.** With the arm put back to ranking claims, on a copy of the tree, the L2 digests
differ from the committed file in exactly one field, `sal_human_impact_p95`, on all three
producer paths. `test_the_corpus_actually_reaches_the_paths_it_claims_to` now also asserts that
the claims reading gives other values on this corpus, and it fails under the revert, as do the
two new unit tests. Regenerated under `NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR"`.

---

## Open items

1. **The mid-scale bridge run** (above) — the highest-value outstanding verification.
2. ~~**A frozen golden reference in CI.**~~ **Built 2026-08-03** —
   `tests/study2/gdelt/l2/test_golden_reference.py` + `golden/l2_reference.json`: 49 L2 column
   digests plus 19 corpus digests (10 until 2026-09-11 — see *Golden-reference regenerations*),
   over a deterministic 130-day synthetic corpus that reaches the perennial-baseline path,
   duplicate event geids and null country codes, and all four bin statuses. *(Corrected
   2026-09-11: this read "all three bin statuses" — there are four, and the corpus reaches all
   four — and "the geid maps' duplicate/null handling", which the gate resolves only through
   `assemble_l2`'s dict maps; the array-backed maps of rows 4 and 5 are not on its path.)*
   Regeneration is `GCPSIG_REGENERATE_GOLDEN=1` and is an auditable act, not a way to green a red
   test.

   **Since 2026-09-11 it holds both producers.** `test_the_chunked_producer_reproduces_the_frozen_golden_reference`
   runs `assemble_l2_chunked` — the producer that built the committed artifact — on the same corpus
   against the same 40 committed `sal_` / `state_` digests. It adds no digest and needs no
   regeneration; its spine columns are not compared, because the chunked producer conserves records
   against true counts that the golden `bin_status` does not carry. Measured in
   `docs/study2_l2_diagnostics.md` 2026-09-11 (third entry).

   **A correction to what this item originally claimed.** It said the existing suites had
   "demonstrably failed twice" on rows 6 and 7. That conflated two different things. Those two
   mutations are **output-neutral** — id order does not survive into any result because every
   `gkg_breadth` reduction is order-independent, and the widening is value-preserving — so an
   output gate *correctly* passes them, as measured. They are representation regressions, held
   by internal-invariant tests (`test_intern.py`, `test_reach_views_stay_narrow`, the
   allocation ceiling), not by this one.

   The gate's real value was demonstrated separately: perturbing the robust-z scale constant
   (`1.4826` → `1.4827`) in `families/base.py`, a helper **both** assembly paths call, left all
   10 L2 chunk-equivalence tests green while the golden failed. *(Corrected 2026-09-11 from
   "all 12": that was `test_chunked.py`'s total at `76d0ca8`, of which 10 were equivalence
   tests.)* That is the shared-cause blind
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

## Declined — measured, priced, and not taken (added 2026-08-24)

A ledger of changes taken is half the record. An optimisation that was *offered*, measured,
and refused belongs here too: without it the next reader finds a review recommending a 41%
speedup, no row explaining its absence, and reasonably assumes it was overlooked.

| offered | claimed | measured saving across the full span | outcome |
|---|---|---|---|
| `gcam._fill` prefix filter (`token.startswith(("c15.","c5.","v19.","wc:"))`) | 10.1% | 1.0–1.8 core-hr | **declined** |
| fuse `build_theme_table` / `build_bundle_table` into one prologue + split | 41% of the pair, ×3 passes | 3.19 core-hr | **declined**; its correctness half taken |
| hoist the duplicate `z_score(window.trial_sums)` out of `_second_moment_offdiag` (Phase 5) | 17.1% of per-window cost | 2.4 s at 5,000 windows | **declined** |
| replace `linear_mmd_squared`'s n×n Gram with the O(n·d) sum form | 34–150× per evaluation | ~25 core-hr across Test A's locked grid | **declined**; **taken 2026-12-06 for the era check** (row 26), re-priced for §9.5's calibration of E, and **2026-12-07 for §9.5's sizing in a real run** (row 26; Q12; its measurement at the sizing's geometry pending); headline Test A keeps the Gram |
| hoist the pool-invariant σ and pooled Gram out of `permutation_test`'s draw loop (RBF) | 22× per draw | 6.11 → 0.275 core-hr per configuration | **declined**; **taken 2026-12-04 for Phase 5** in the byte-identical gather form (row 23), re-priced for §6.9.9's validation |
| replace `pairwise_squared_distances`'s expansion with `scipy.spatial.distance.cdist` | "retires the cancellation site", accuracy | **negative** — 4.9× *slower* | **declined** |
| score Phase-4 queries in the 44 coordinates of the feature's exact span instead of the 1,364 ambient ones (`docs/phase4_diagnostics.md` 2026-09-18) | removes the `n·m` term of `score_query` | derived, not measured: at the real rank a pass already costs about half the recorded 547–808 core-hr, and this would save most of the rest — ~270–390 core-hr per pass (≈ $3–4) | **declined** — a changed float path on a verdict-bearing score for a few dollars |
| compute `_burst_window_fraction` from the burst intervals instead of per-second arrays (`docs/controls_review_2026-10-29.md`, chunk 2, lens 8) | 553 MB → 3.79 MB peak at 200 days; byte-identical on 200 of 200 draws there, at 10× the burst rate, not at production scale | about 61 of `all_1`'s 92 reserved core-hours per run, about $0.61; measured 6.4 GB at 3,000 days, 11.66 GB extrapolated to 5,479 | **declined** |
| a per-day unpack cache in §4.5's matcher, each day unpacked once a window (`docs/phase3_diagnostics.md` 2026-11-14, option 2; approved by the owner 2026-12-06) | ~15×, byte-identical by construction | measured beside row 24's read of the window's bytes alone: on the workstation 74, 119 and 245 µs a candidate against 64, 111 and 256 at T = 60, 900 and 3,600; at the main set's scale on Vanda 13.37 s against 12.12 s on 8 windows at T = 900, 10% slower, and equal on all 8. It holds whole unpacked days that a caller could alias, and needs a memory bound | **superseded by row 24** |
| draw the network sum instead of every egg's trials (amendment set H, 2026-12-10), in the synthetic harnesses that read only the network series: `Binomial(200·N(t), p_t)` for a second's sum, one Gaussian under the spread law. Audited harness by harness by a read-only builder (`.review-wip/compute_cut/sum_draw_audit.md`, gitignored) | about 100× on a tile's draw (0.033 ms against 3.88 ms at 65 eggs × 900 s, laptop). Exact in law only where every summed egg shares p_t and the mask does not depend on the values. Checked locally on 20,000 tiles at two seeds (KS and moments), with a negative control the check caught | about **300–480 core-hr** across the qualifying harnesses, on top of row 27, under 1% of the ~68k core-hr ask; about 90% of it §6.8.7's period reading. The large costs do not qualify: §6.8.6's period arm drops each egg in turn and pushes a one-egg carrier, §9.4's battery reads ⟨z²⟩, family columns and per-egg masks, §9.2's floors read the registered triple, and §6.9.9 loads egg columns | **declined** by the owner, 2026-12-10, on the audit: a new random stream, two pairs of harnesses that would have to switch together (the routing null arm with §9.1's Type-I arm, §6.8.7's central windows with the engine replicate), and about ten dated measurements no longer re-derivable seed for seed. Two by-products are kept apart: a scalar-p binomial draw, byte-equal and ~18% faster on null draws, is open for row 27's routing; §9.2's floors compute Test C and Phase 5 on 3,200 of 3,600 sets that appear never to be read, ~370–530 core-hr, unverified |
| draw each egg's binomial trial sum from a 201-entry inverse-CDF table (`searchsorted`) instead of numpy's binomial generator, in §9.4's battery (`study1_battery_calibration.event_trials`). Priced by a measurement agent after lever 8 (row 27), when the per-egg draw had become the battery's largest cost (`.review-wip/compute_cut/repricing_measurements.md`, gitignored) | 1.63× on the draw on the laptop (1.84 against 3.00 ms a 65-egg tile); builder C measured about 2× on a different harness | about **440–570 core-hr** on the expected battery and **1,000–1,300** on the worst, on Vanda after lever 8 and the K6 cap. That is 12–17% of the re-priced battery and 1–2% of the re-priced ask | **declined** by the owner, 2026-12-10, on its price. The per-egg law is the same, but the random stream is new, so every dated battery measurement drawn on the old stream could no longer be re-derived seed for seed. A scalar-p draw would save nothing here, because `event_trials` already draws with a scalar p; the array-p penalty belongs to `period_floors.draw_seconds` |

**The `cdist` row is the odd one out — it was offered as an accuracy fix, and measured as
neither.** `/code-review xhigh` (2026-08-27) proposed replacing the hand-rolled
`‖a‖²+‖b‖²−2⟨a,b⟩` with `scipy.spatial.distance.cdist(..., "sqeuclidean")`, which forms the
difference directly and carries no cancellation term. Measured at d = 1364, n = 60:

| | max rel. error vs a longdouble reference | 20 reps, 40×1364 |
|---|---|---|
| ours | 1.47e-15 (at ‖x‖ = 2.1e6), 1.27e-15 (at ‖x‖ = 10) | **0.005 s** |
| `cdist` | 3.52e-15, 3.27e-15 | 0.026 s |

So it is **4.9× slower and not more accurate** on this metric. The one thing it does change is
the self-distance diagonal, which `cdist` returns as exactly `0.0` while ours leaves positive
residue the `np.maximum(sq, 0.0)` clip cannot remove — the clip only kills *negative* residue.
That residue is real and grows as ‖x‖²: 1.99e-13 at ‖x‖ = 10, rising to 5.86e-3 at ‖x‖ = 2.1e6.

It reaches nothing, and the reason is worth writing down rather than rediscovering. σ comes
from the **median heuristic**, so it co-scales with ‖x‖; the RBF exponent is
`residue / (2σ²)`, and the two scalings cancel. Measured: the RBF diagonal is exactly
`1.000000000000` at ‖x‖ = 10, 1e3, 1e6 and 2.1e6 alike. A kernel with a *fixed* bandwidth
would not have that protection — which is the condition to re-open this row under, and the
reason it is recorded rather than dismissed.

**Together: about five cents** at $0.01/core-hr. That is the whole argument. CLAUDE.md is
explicit that compute here is "bounded only by the compute access NUS provides", and this
file's own framing is that *the compute was made to fit the frozen measure* — neither of
these makes anything fit, so nothing is owed to them.

Two findings from measuring them that generalise past these two cases:

**A speedup can be a property of the data, not of the change.** The prefilter measured
**+24.8%** at a 3% frozen-hit rate, **+11.6%** at 12%, and **−5.5% — slower** — at 40%. A
single-number claim hides that entirely. Worse, the real hit rate is **not recoverable**:
route A never persists the raw V2GCAM string, so the denominator is gone. The numerator is
measurable (117,168 real records, median 38 of 295 frozen dims populated), but pairing it
with the codebook gives ~10% only under uniform triggering, which is false. So the change's
*sign* on the real corpus is unknown, and no amount of re-benchmarking can settle it.

**"Faster" and "byte-identical" are separate claims and must be checked separately.** The
prefilter skips a token before `partition(":")`, so a malformed token stops being counted:
`n_malformed` differed on **300 of 300** records, while the matrix and `word_count` were
identical on all 300. A change that is byte-identical in the output you thought to check
can still move one you did not.

> **Rule.** Before implementing an offered optimisation, price it: measured saving ×
> occurrences × unit cost. Then check byte-identity of *every* output it touches, not the
> headline one. If the saving is negligible, decline it and record the measurement — a
> declined row is evidence the option was considered, which silence is not.

> **Rule.** An algebraic identity is not a numerical one. A reformulation that is exact in ℝ
> can lose most of its significant digits in float64, and the cancellation-prone form is
> usually the one that looks like the obvious win. `‖a‖² + ‖b‖² − 2⟨a,b⟩` has now cost this
> project twice: it turned a true `0` into `+inf` in the Phase-4 variance-norm hoist (row 16,
> caught by a test nobody wrote for the change), and it gives up four orders of agreement in
> the RBF pooled-Gram hoist — **1.7 × 10⁻¹¹**, against **6 × 10⁻¹⁵** for the cancellation-free
> linear form measured beside it the same afternoon. So: derive the claim class from a
> *measurement*, never from the algebra. `byte-identical` has to be shown, and `≤ULP` has to
> be shown at the scale the code will actually run — a hoist that is arithmetically obvious is
> not thereby numerically free.
>
> **Grep will not find this shape.** The form spreads over four lines and uses `einsum`, so a
> regex for `**2 + **2 - 2*` returns nothing — searching that way missed
> `mmd/kernels.py:29-33`, which had been computing `rbf_gram` this way all along, under Test
> A's reported RBF arm. Look for the *shape* (two self-inner-products and a cross term
> combined), not the spelling. A catalogue of the six other instability classes, each checked
> against an exact reference, is in `docs/phase3_diagnostics.md` (2026-08-20) — all clean,
> with the measured error terms recorded so the next reader inherits the numbers instead of
> re-deriving them.

The theme-builder fusion is the case worth studying, because declining it was not the whole
answer. Its real value was never speed: the two builders ran the **same record-selection
guard, hand-copied**, while one's docstring asserted it covered "the identical record set"
the other counts. That identity was prose over two loops. Taking the refactor
(`iter_binned_theme_records`, byte-identical, verified on a 4,000-record edge-case corpus)
and leaving the fusion captures the correctness benefit at no cost. An optimisation
proposal is sometimes a correctness finding wearing a stopwatch — read it for both.

**A base rate over the sites already opened is not evidence about the next one**
(2026-08-20). `docs/phase4_diagnostics.md` and the compute audit had found the same
recompute defect four times, and the audit's open items flagged Phase 5's network battery as
"the one remaining per-window loop that has never been opened", noting that three of the four
had been found by opening such loops. Opening it found one instance --- `_second_moment_offdiag`
(`phase5.py:172`) recomputes the `z_score(window.trial_sums)` its caller `_summarise_window`
already computed at `phase5.py:191`. Measured at the upper-bound roster (T = 900, N = 65):
`z_score` 478 µs against a 2,796 µs per-window total, so **17.1%** --- and **2.4 s at 5,000
windows, $0.000007**. Declined on the pricing rule above.

The more useful finding is why the prior did not hold. The four defects all had an expensive
object rebuilt *inside* a repeated loop; Phase 5 has none, because `_summarise_window` runs
once per window (`phase5.py:295-296`) and the B = 10,000 permutation tests then operate on the
`(n, 3)` summary triples --- the 1.8 ms of correlation-matrix and eigendecomposition work never
re-enters the loop. Phase 5 was already structured the way the other four had to be repaired
into. Three finds described the sites that had been opened, not the population.

**The loop the audit named was not the only loop** (same day, on pricing the phase rather
than only reading it). `run_phase5` spends **22.19 core-hr per configuration** at n_event =
500, n_baseline = 5,000, B = 10,000 — and 19.17 of that is the RBF arm, because
`permutation_test` calls the statistic afresh on every draw and `_rbf_statistic` therefore
rebuilds both the median-heuristic σ and the full pooled Gram 10,000 times. Neither can
change under a label permutation: `median_heuristic_sigma` is computed on `Z = X ∪ Y`, and
the docstring says so itself — *"recomputed per call, pool-invariant"*. `linear_mmd_squared`
compounds it by building an n×n Gram for a **linear** kernel, where the unbiased estimator
reduces to `‖Σx‖² − Σ‖x‖²` in O(n·d).

This is the shared Study 1 engine, not a Phase 5 defect: `supervised/test_a.py:340` — the
pre-registered primary — routes through the same two functions. Costed at Test A's real
shapes (d = 1364 at the headline depth): linear **1.54 core-hr** per configuration, RBF
**6.46**, so the ~550 core-hr planning line for Phases 1/2/5 and the remaining Phase-3 tests
is tight rather than wrong. Both fixes are declined above on price — together they save on
the order of a dollar — but the *reason for measuring* was never the dollar. Four defects
were found by measuring; this phase was skipped on the argument that being 2× wrong would
cost $5, and that argument prices the compute correctly while pricing the measurement at
zero. Twenty minutes of benchmarking a line nobody intended to measure found two more.

One caveat on the RBF hoist, recorded because it is the same trap as row 16: reading the
pooled Gram off `‖a‖² + ‖b‖² − 2⟨a,b⟩` agrees with the current statistic to only
**1.7 × 10⁻¹¹** relative, against **6 × 10⁻¹⁵** for the Gram-free linear form. The
cancellation-prone identity is exactly what turned a true 0 into `+inf` in the Phase-4
hoist. A hoist that is arithmetically obvious is not thereby numerically free.

## References

- `docs/study2_l2_diagnostics.md` — the dated measurement record for rows 1–7, 9.
- `docs/study2_translation_b_measure_diagnostics.md` — rows 8–9.
- `src/gcpsig/audit/byte_identity.py` — the capture-before / verify-after harness.
- `docs/freeze_provenance.md` — what was fixed before the outcome data could be seen, and
  the limits of that claim.
