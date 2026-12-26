# Phase 3 Diagnostics

Running notes on under-specified points and design decisions encountered
while implementing `src/gcpsig/mmd/` and (subsequently) `src/gcpsig/supervised/`.
Items here are *implementation-time* clarifications; pre-registered protocol
decisions live in `docs/amendments.md` if and only if they alter §6 of
the pre-registration.

A separate file from `phase1_diagnostics.md`, `phase2_diagnostics.md`,
and `phase6_diagnostics.md`, following the same date-tagged entry
convention.

## 2026-05-07 — First chunk: shared MMD + permutation harness

### Scope of this commit

Build the statistic-agnostic MMD + permutation harness that Tests
A, B, D, E (Phase 3) and the Phase 6 controls all consume. No
signature-specific or supervised-specific code in this chunk;
the consumer side lands in the next chunk (Tests A + B together).

Files added:

- `src/gcpsig/mmd/__init__.py` — package surface.
- `src/gcpsig/mmd/kernels.py` — linear and RBF Gram matrices,
  pairwise squared distances, median-heuristic σ.
- `src/gcpsig/mmd/statistic.py` — `linear_mmd_squared`,
  `rbf_mmd_squared` (unbiased, quadratic-time).
- `src/gcpsig/mmd/permutation.py` — `permutation_test`,
  `PermutationResult`, `B_PREREG`.
- `tests/mmd/test_kernels.py`, `tests/mmd/test_statistic.py`,
  `tests/mmd/test_permutation.py`, `tests/mmd/test_calibration.py`.

### Estimator chosen and provenance

We use the **unbiased quadratic-time MMD² estimator** of
Gretton et al. (2012, JMLR 13, eq. 3):

```
MMD²_u(X, Y) =   1/(n(n-1)) · Σ_{i ≠ i'} k(X_i, X_{i'})
              + 1/(m(m-1)) · Σ_{j ≠ j'} k(Y_j, Y_{j'})
              − 2/(n m)    · Σ_{i, j}    k(X_i, Y_j).
```

This is the estimator referenced by both pre-registration
companions:

- **Chevyrev & Oberhauser (2022) §7.1.** "The unbiased
  (quadratic complexity) estimator from (Gretton et al., 2009,
  2012) turns (19) into a test statistic T(X, Y)…" — the
  paper's headline two-sample-test estimator.
- **Alden, Horvath, Issa (2025) §2.2 eq. 5.** Spells the same
  formula out explicitly for the sig-MMD.

The pre-registration §6.1 reads "standard unbiased estimator"
without naming the formula. Both companion papers agree; we
adopt theirs.

The estimator can produce **negative finite-sample values** —
this is the expected behaviour of an unbiased estimator of a
non-negative quantity, and the headline test in
`docs/pre_registration.md` §6.1 makes inference via the
permutation distribution, not via the sign of the statistic.
We do not clip and do not square. The unit tests record this
behaviour explicitly so a future reader does not "fix" it.

### Permutation procedure

Per `docs/pre_registration.md` §6.1: pool `X ∪ Y` into
`Z ∈ R^{(n+m) × d}`; for each of `B` draws, sample a uniform
permutation of `{1, …, n + m}` and split it into the first `n`
and the remaining `m`; recompute the statistic on the new
partition. The empirical p-value is

```
ĥp = (1 + #{T_perm[b] ≥ T_obs}) / (B + 1).
```

Numerator and denominator both add 1 per Phipson & Smyth (2010);
this is the same formula in Chevyrev & Oberhauser §7.1 and
Alden §3.1. The `+1` term ensures `ĥp` is super-uniform under
the null and never exactly zero, which keeps the test exact
for any `B` rather than only in the limit.

### Decision: φ-MMD vs. linear-kernel-on-φ-features

There is a notational discrepancy between the two reference
papers worth flagging — it does **not** alter the implementation,
but a future reader may be confused by it.

- **Pre-registration §6.1.** "Apply φ-scaling to the truncated
  signature: weight signature level n by φ_n." Then "MMD test
  statistic: standard unbiased estimator on the φ-weighted
  truncated signature as a finite-dimensional feature vector.
  Both linear and RBF (σ from median heuristic) inner-product
  kernels are computed". **This is φ-scaling at the feature
  level, followed by a vanilla MMD with the kernel applied to
  the φ-weighted feature vector.**
- **Alden §2.4 / §3.** Defines the *φ-MMD* as a sum of
  `φ(m) · Λ_m` contributions, i.e. φ-weighting at the
  level-contribution level: `MMD²_φ = Σ_m φ(m) · Γ_m`.

The two formulations **coincide for the linear kernel** when
the natural φ-feature scaling is `c^n` and the φ-level weight
is `c^{2n}` (square the feature weight to get the
inner-product-level weight): in both cases the level-`n`
contribution carries a factor `c^{2n}`. The pre-registration
spells out feature-level `c^n`, which under linear-kernel MMD
gives the same numerical answer as Alden's φ-MMD with
`φ(n) = c^{2n}`.

For the RBF kernel the two formulations are not equivalent —
exponentiating a φ-weighted Euclidean distance is not the same
as Alden's level-additive RBF construction. The pre-registration
takes the former (vanilla RBF on φ-weighted features); the
harness implements that, and the headline test is the
linear-kernel result anyway, where the equivalence holds.

The `gcpsig.mmd` harness is statistic-agnostic and operates on
arbitrary feature vectors — it does not bake in φ-scaling. The
caller (Test A wrapper, next chunk) supplies already-φ-scaled
signature features. This keeps the pre-registration §6.1
choice of "feature-level φ then vanilla MMD" the contract,
and avoids a more fragile literal Alden-style implementation.

### Median heuristic and permutation invariance

The pre-registered RBF σ-rule (`docs/pre_registration.md` §6.1):
"σ from median heuristic". `median_heuristic_sigma(X, Y)`
implements this as the median of pairwise Euclidean distances
on the **pooled** sample `Z = X ∪ Y`, matching the convention
in Chevyrev & Oberhauser §7.1 and Gretton et al. (2012).

Because the pooled sample `Z` is invariant under the
permutation procedure (only the partition into the first `n`
and remaining `m` rows changes), recomputing σ inside each
permuted statistic call gives the same value as fixing σ once
on the original `(X, Y)` pair. The harness allows callers
either: pass `sigma=None` to recompute (cheap, since `Z` is
small in our regime), or compute σ once externally and pass
it in via a closure / partial. The two are numerically
identical and the unit tests assert this
(`test_default_sigma_uses_median_heuristic`).

### Seeding policy

`permutation_test(..., *, seed=None)`:

- **Explicit seed.** Any integer is routed straight to
  `numpy.random.default_rng(seed)`. Same seed + same input ⇒
  byte-identical permutation distribution
  (`test_same_seed_byte_identical`).
- **Default seed.** `seed=None` derives a child seed from
  `gcpsig.config.RNG_SEED` via
  `numpy.random.SeedSequence(entropy=[RNG_SEED, n, m])`.
  Two calls with identical input shapes produce identical
  permutation streams; this is what *reproducibility from
  config alone* requires. Callers that want statistically
  independent streams across calls (e.g. the Type-I uniformity
  calibration that runs many null pairs) must pass distinct
  explicit seeds — `test_calibration.py::_null_p_values`
  spawns one per pair via `SeedSequence.spawn`.

We deliberately did **not** introduce a global call-counter:
that would make output depend on call order, breaking
reproducibility under any reordering of code.

### Calibration result: Type-I uniformity (load-bearing)

Run on 200 null pairs of i.i.d. `N(0, I_3)` samples
(`n = m = 20`), with `B = 1000` permutations per pair, against
`scipy.stats.kstest(p_vals, 'uniform')`:

| Kernel | K-S statistic | K-S p-value |
|--------|---------------|-------------|
| Linear | 0.1016        | 0.0299      |
| RBF    | 0.0673        | 0.3116      |

The linear-kernel K-S p (0.0299) is below the pre-registered
α = 0.05 used by the §6.8.1 production control, but well above
the 0.01 threshold used by this unit-test calibration (see
the `KS_ALPHA` docstring). Under correct calibration the K-S
p is itself U[0, 1], so a p ≈ 0.03 is well within the expected
span of the null. The RBF K-S p (0.31) is comfortably uniform.

The pre-registered Phase 6 control (`docs/pre_registration.md`
§6.8.1) re-runs the same K-S check at α = 0.05 with production
`B = B_PREREG = 10_000` and a much larger pair count; that
production-scale check is the gate for the real-archive run.
The unit-test version exists to catch *gross* miscalibration
(off-by-one bugs, missing diagonal exclusion, mis-indexing in
the permutation loop), and α = 0.01 here is calibrated against
that goal rather than against the pre-registration's α = 0.05
which is calibrated for tuning-set scale.

**Note on the linear-kernel K-S p-value.** The linear-kernel
calibration test K-S p-value at the chosen sample size
(N_PAIRS = 200, B_UNIT = 1000) sits empirically near 0.03 — well
above the α = 0.01 unit-test threshold but closer to the
boundary than the RBF result (~ 0.31). This is consistent with
correct calibration (under the null the K-S p is itself U[0, 1]
and 0.03 is a perfectly normal draw), but worth flagging. The
production Phase 6 §6.8.1 control at B = 10,000 with many more
pairs provides much tighter evidence and is the actual gate.

### Things this chunk deliberately does not do

- **No φ-scaling, signature, or path concerns.** The harness is
  signature-blind. φ-scaling and `truncated_signature` are
  applied by the consumer (Test A wrapper, next chunk) before
  calling `linear_mmd_squared` or `rbf_mmd_squared`.
- **No level decomposition.** Test B's per-level statistic
  shape lives in the next chunk.
- **No Test A / B / D / E entry points.** Same reason: this
  chunk is the harness only.
- **No event-registry or label-aware code.** The harness can
  be safely imported by `gcpsig.anomaly` once Phase 4 starts;
  the structural blinding rule (`CLAUDE.md` "Do-not list") is
  intact.

## 2026-05-08 — Second chunk: Tests A and B

### Scope of this commit

Build the two pre-registered Phase 3 entry points that consume
the harness from the previous chunk: Test A (truncated-signature
MMD, §6.1) and Test B (level-decomposed MMD with max-statistic
FWER, §6.2). Test C is independent of the MMD harness and lands
last; Test D (window perturbation) and Test E (experimenter
selection) are wrappers around Test A and ship as separate
chunks.

Files added:

- `src/gcpsig/supervised/__init__.py` (re-exports) and
  `test_a.py`, `test_b.py`.
- `tests/supervised/conftest.py` —
  `make_paths_from_generator` helper that runs the Phase 2
  pipeline on a Phase 6 generator without going through parquet.
- `tests/supervised/test_test_a.py`,
  `tests/supervised/test_test_b.py`.

In `gcpsig.mmd.statistic` the previously-private
`_unbiased_mmd_squared_from_grams` was renamed to public
`unbiased_mmd_squared_from_grams` and re-exported from
`gcpsig.mmd`. Test B's max-statistic permutation reuses a single
pooled Gram matrix per level across all permutation draws, and
needs the Gram-matrix entry point to do that cleanly.

### φ-scaling at the feature level — algebraic identity

The pre-registration §6.1 places φ-scaling on the truncated
signature **feature vector** (level-`n` block multiplied by
`c^n`) and §6.2 specifies the level decomposition uses the
*linear-kernel* MMD². Together these give the algebraic identity

```
Σ_{n=1}^{L}  MMD²_(n)(P, Q)  ==  MMD²_{≤L}(P, Q)
```

where the LHS is Test B's per-level sum and the RHS is Test A's
linear-kernel MMD² on the same φ-weighted features. The
identity holds because `⟨x_stacked, y_stacked⟩` = `Σ_n
⟨x_level_n, y_level_n⟩` and the unbiased-MMD² estimator is
linear in the kernel. Empirically verified at float64
precision: relative difference `≈ 2.5 × 10⁻¹⁶` on the smoke-test
data, asserted across `c_phi ∈ {1.0, 0.5, 0.05}` and three
seeds in `tests/supervised/test_test_b.py::TestAlgebraicIdentity`.

This identity is **load-bearing** for Test B's interpretation:
without it, the level decomposition is not a decomposition. A
failure here would invalidate every level-decomposition number
the project reports. The test's failure message is wired to
flag the mismatch loudly.

### Max-statistic FWER: shared permutation index across levels

The pre-registration §6.2 uses max-statistic permutation across
levels (Bonferroni is the §10 fallback). Concretely:

1. Pool each level's features into `Z_n = E_n ⊔ B_n`.
2. Compute the pooled level-`n` Gram once: `K_n = Z_n @ Z_n.T`.
3. For each of `B` permutations, **draw one shuffled index pair
   `(ix, iy)` and apply it at every level**. Per-level
   permutation MMD is computed by indexing into `K_n` and
   running the Gram-form unbiased estimator
   (`unbiased_mmd_squared_from_grams`).
4. The max-statistic null is `max_n MMD²^perm_(n)` per draw.
5. FWER-adjusted per-level p:
   `(1 + #{max_perm ≥ T_obs_(n)}) / (B + 1)`.

Sharing the index pair across levels is what makes the
max-statistic null the joint distribution under H₀; computing
each level's permutation independently would mis-specify the
FWER null and return invalid corrected p-values. The unit-test
calibration `TestFwerCalibration` checks that the empirical
family-wise rejection rate at α = 0.05 stays at or below ~ α
under the null.

The pooled-Gram precomputation matters at production scale:
without it, every permutation rebuilds the Gram from scratch at
every level, wasting `O(B × L × (n+m)² × Σ d^k)` flops vs the
one-time `O(L × (n+m)² × Σ d^k)` of the precomputed-Gram form.

### Decision: linear kernel only for Test B

Test B is linear-kernel only. The pre-registration §6.2
explicitly relies on the level-additive identity, which is a
linear-kernel property. The RBF kernel does not decompose
additively across levels — applying `exp(−‖·‖²/(2σ²))` to a
stacked feature vector produces a single non-additive number.
A "level-decomposed RBF MMD" would require either Alden's
level-additive φ-MMD construction (which is a different test)
or a per-level RBF on each slice (which is a different test
again). Neither is pre-registered, so neither is implemented.

### XOR-ablation in synthetic form: literal vs idealised

Pre-registration §6.8.4 specifies the XOR-ablation control as:

> Synthetic data with (i) pure marginal bias and (ii) pure
> temporal correlation. Required: level-1 MMD detects (i) but
> is null on (ii); level-2+ MMD detects (ii).

The pre-reg's strict "level-1 detects (i) AND is null on (ii); level-2+ is
null on (i) AND detects (ii)" reads as a four-way XOR table, but only the
two **detects** entries are robust under our locked path-construction
pipeline (§5.1). The two **null** entries are idealisations that don't
hold for two distinct, mechanically explainable reasons. **Both
mechanisms are faithful encoding by the truncated signature, not bugs in
the implementation.** They are not artefacts to remove; they are
properties of the representation the pre-registration commits us to.

#### Mechanism 1 — marginal bias propagates to every signature level

`MarginalBiasGenerator` produces independent per-second trial sums with
``E[X_t] = 100 + δ`` for some bias ``δ ≠ 0``. Apply the locked Phase 2
pipeline (`docs/pre_registration.md` §5.1):

1. **z-score** ``z_t = (X_t − 100) / √50`` — z-scores have non-zero
   mean ``δ/√50``.
2. **cumulative sum** ``S_k = Σ_{t ≤ k} z_t`` — the cumsum has a
   *deterministic linear trend* ``S_k ≈ k · δ/√50`` plus mean-zero
   diffusive noise.
3. **lead-lag + time augmentation** preserves that trend.

The truncated signature of a path with linear trend ``X(t) = v · t``
(``v ∈ R^d``) is exactly

```
S^{(n)}(X) = v^{⊗ n} / n!
```

— level-`n` contribution is ``v^{⊗ n}/n!``. Every level carries
information about the drift; the level-1 signature is the path
displacement, the level-2 signature picks up drift × cross-channel
spread, level-3 picks up drift³ tensorial structure, and so on. The
pre-event vs baseline cohorts have *different* drift vectors ``v``, so
the unbiased MMD² distinguishes them at *every* level — not just at
level 1.

This is the truncated signature behaving correctly. Mathematically: a
path that is shifted everywhere along its trajectory has a different
signature everywhere along the tensor algebra. The level-1 component
is the most directly interpretable expression of "mean shift", but
the higher levels are not "pollution" — they are the rest of the
faithful representation. Removing them would require a special-case
projection that is not in the pre-registration.

The empirical consequence: under (i), all four levels' unadjusted
p-values saturate at the harness floor ``1/(B+1)``. The literal pre-reg
claim "level-1 detects (i)" is correct; the implicit "only level-1
detects (i)" is too strong, but the directional claim survives:
**level-1 always rejects under (i)**.

#### Mechanism 2 — AR(1) inflates the cumsum's level-1 variance

`TemporalCorrelationGenerator` produces zero-mean innovations
``Y_t = ρ Y_{t−1} + ε_t`` with ``Var(Y_t) = 50`` (matching the null's
per-second marginal). After the same Phase 2 pipeline:

1. **z-score** has the same per-second variance as the null (the
   generator was constructed to match).
2. **cumulative sum** has variance

   ```
   Var(S_T) = T · σ² · (1 + ρ) / (1 − ρ)   (large-T limit)
   ```

   *not* ``T · σ²``. The factor ``(1+ρ)/(1−ρ)`` is the AR(1) cumsum
   inflation; for ρ = 0.5 it is exactly 3, so the cumsum's terminal
   variance is roughly tripled relative to the null at the same `T`.

Level 1 of the signature is the path displacement ``S_T``. The two
cohorts therefore have different *variances* of their level-1
signatures — even though their per-second marginal distributions
match. The unbiased MMD² is sensitive to **any** distributional
difference, not only mean shifts, so level-1 MMD² *can* reject under
(ii) when ρ is large enough to make the variance inflation dominate
the harness's null SE.

> *Correction (2026-09-26):* the paragraph above and the one below do not hold. Test B's kernel
> is linear, so level-1 MMD² estimates the squared **mean** difference, and the AR(1) substrate is
> mean-matched; the variance inflation is real but invisible to it. Measured: the level-1 rate
> on (ii) sits at α (0.03–0.09), flat from 20 + 20 to 320 + 320 windows
> (`docs/phase6_diagnostics.md` 2026-09-26, third entry; amendment 2026-09-26, sixth entry).
> The spread of p below is what a uniform null p looks like.

Empirically with ρ = 0.5, n_paths = 25, B = 500, the level-1 unadjusted
p sits between roughly 0.03 and 0.25 across seeds — sometimes
rejecting at α = 0.05, sometimes not. The strict "level-1 null on (ii)"
is an idealisation; it would require either a generator with
cumsum-variance matched to the null (innovation variance rescaled by
``(1 − ρ)/(1 + ρ)``) or a moments-matched normalisation step in the
path-construction pipeline. Neither is pre-registered.

The directional claim survives: **at least one level n ≥ 2 always
rejects under (ii)**, with level-2 unadjusted p saturating at
``1/(B+1)`` across all tested seeds.

#### Implication for §7.6 (level-1-share interpretation rule)

Pre-registration §7.6 reads:

> Level 1 contributes > 60% of MMD²_{≤5} → consistent with field-
> consciousness mean-shift model […] Level 1 contributes < 40% →
> consistent with temporal-structure model surviving XOR.

The 60% / 40% thresholds are taken as if level-1 share cleanly
separates "mean shift" from "temporal structure". The two mechanisms
above show that the truncated-signature representation does not
support that clean separation:

- **Mechanism 1** says marginal-bias signal can leak into higher-level
  shares whenever ``c_phi`` weights higher levels enough — and
  empirically the level-1 share under marginal bias is observed as
  low as 1e-4 (see the smoke-test table below) at ``c_phi = 0.05``,
  far below the 40% threshold despite the underlying signal being
  *purely* a mean shift.
- **Mechanism 2** says temporal correlation can register at level 1
  through cumsum variance inflation, lifting level-1 share above
  what a "pure temporal structure" interpretation would predict.

The §7.6 thresholds are therefore directional heuristics, not
unambiguous diagnostics. They likely need empirical recalibration
during the §9.2 tuning-set calibration phase, when actual effect-size
distributions will be available and the level-share distribution
under known-mechanism injections (mean shift, AR(1), and combinations)
can be measured directly. Until then we treat §7.6 as part of the
locked protocol but flag this caveat in the Phase 6 controls
re-evaluation log (`docs/phase6_diagnostics.md`).

#### Unit tests assert directional claims only

- `test_marginal_bias_detected_at_level_one`:
  asserts `level-1 unadj p < 0.05`. **No claim about other levels**;
  the test allows levels 2–4 to also reject (they typically do).
- `test_temporal_correlation_detected_at_higher_levels`:
  asserts `min over levels 2–4 unadj p < 0.05`. **No claim about
  level 1**; the test allows level 1 to also reject (it sometimes
  does and sometimes does not, depending on seed).

Neither test asserts the strict "null on the other levels" half of
the pre-reg's idealised XOR. If a future regression starts violating
either directional claim, that is a real bug worth investigating; if
a regression starts violating the strict idealisation, that is
expected behaviour of the path-construction pipeline and not a bug.

For reference, on the smoke-test seed used to lock the literal
"detects" assertions (depth = 4, c_phi = 0.05, B = 500):

| Case                    | level 1 | level 2 | level 3 | level 4 |
|-------------------------|---------|---------|---------|---------|
| Marginal bias (i)       | 0.002   | 0.002   | 0.002   | 0.002   |
| AR(1) ρ = 0.5 (ii)      | 0.186   | 0.002   | 0.263   | 0.002   |

At this seed (ii) happens to show the clean idealised XOR pattern; at
other seeds level-1 under (ii) rejects too. The unit tests do not rely
on which side of α = 0.05 the level-1 p-value happens to land.

### `TestAResult` / `TestBResult` and pytest discovery

The result dataclass names `TestAResult` and `TestBResult`
match the pre-registration's "Test A / Test B" naming
literally. They collide with pytest's default class-discovery
pattern `Test*` (configured in `pyproject.toml`). Both
dataclasses set `__test__ = False` to opt out of collection;
the alternative — renaming to `_TestAResult` or
`PhaseAResult` — would diverge from the pre-registration's
naming for no benefit.

## 2026-05-09 — Third chunk: Test D (window robustness)

### Scope of this commit

Implement the §6.4 window-robustness perturbation analysis. Test D
re-runs Test A under 12 systematic boundary perturbations of the
registered event windows and reports decision-zone consistency.

Files added:

- `src/gcpsig/supervised/test_d.py` — `run_test_d`, `TestDResult`,
  `_decision_zone`, `PERTURBATION_LABELS`, `DecisionZone`.
- `tests/supervised/test_test_d.py` — 8 tests including the
  load-bearing fragility-detection case.
- `tests/supervised/conftest.py` — `NarrowSignalDayGenerator`
  test-only generator that injects marginal bias in a narrow
  per-day band (used by the fragility test).

Files modified:

- `src/gcpsig/paths/window.py` — `Window` dataclass gains an
  optional `parquet_dir` attribute; `Window.with_start_offset`
  and `Window.with_duration_scale` perturbation helpers added.
  `build_window` now sets `parquet_dir`. Hand-constructed
  Windows (some unit tests) keep `parquet_dir = None` and
  raise from the perturbation helpers — explicit "this Window
  doesn't know its archive" rather than silent failure.
- `src/gcpsig/supervised/test_a.py` — extracted
  `_run_test_a_unchecked_window_size` so Test D can call Test A
  with perturbed durations (e.g. 450 s, 1350 s) that lie outside
  `LOCKED_WINDOW_SIZES_SECONDS`. The public `run_test_a`
  retains the locked-window-size validation.

### Pre-registration "9 perturbations" off-by-three

Pre-registration §6.4 prose reads "the p-value remains in the same
decision zone (§7.1) under all 9 perturbations", but the listed
set of perturbations sums to 12: ``±1, ±5, ±15, ±30 minutes`` (eight
start shifts) plus ``±25%, ±50%`` (four duration changes). The
implementation enumerates the listed set literally, which is the
more conservative reading; the "9" appears to be a counting error
in the prose. No amendment is required since the explicit listing
is the binding specification, but flagging here so a future reader
isn't confused.

### Decision-zone classification deferred effect-size threshold

`_decision_zone(p_value)` classifies by p-value alone. Pre-reg
§7.1's "clean rejection = p < 0.005 AND effect size > threshold"
condition awaits the §9.2 effect-size threshold calibration on the
tuning set. Until that threshold is locked, the implementation
treats all `p < 0.005` results as `clean_rejection`. This is the
same simplification Test A makes — see "Decision zones" entry
above. When §9.2 lands, both Test A and Test D will pick up the
threshold from `configs/registered.yaml` simultaneously.

### Per-event baseline factory: avoid duplicate paths in pool

`run_test_d`'s contract is that the user supplies a
`baseline_windows_factory(event_window) -> list[Window]` callable;
the function calls it once per event per perturbation and
concatenates the result into the baseline cohort. Discovered in
testing: a factory that returns the **same** baseline list for
every event (a tempting closure for unit tests) creates duplicate
paths in the concatenated pool. With 12 events × 12 baselines per
factory call, the pool became 144 entries with each unique path
appearing 12 times — the duplicates broke the i.i.d. assumption
underlying the permutation test and the harness over-rejected
under the null (spurious p ≈ 1/(B+1)).

The unit tests now construct factories that return a **unique**
singleton baseline per event keyed on the event's UTC date. In
production, §4.5 matching guarantees disjoint per-event baseline
sets by construction (each event's baselines are sampled from
different non-event periods on the same archive day) so the bug
does not arise. Documented here so the Test E unit tests don't
trip on the same shape.

*(Note, 2026-11-10: §4.5 does not guarantee disjoint sets. It matches within ±1 h of
time-of-day, the day of week, ±2 active eggs and ±45 days of season, so two events' pools can
share windows. Measured by the `supervised/` round's chunk 1 invariants lens on null §5.1
features at 20 events against 200 baselines (B = 200, its own seed 20261111): with every
baseline appearing twice, P(p < 0.05) moved from 0.040 to 0.062 ± 0.010, within about two
standard errors. The over-rejection
above was at 12×. The unit tests' factories are also no longer singletons of the registered
window: they re-slice each baseline with the window, as the next note says.)*

### Test D fragility-detection synthetic setup

The fragility test exercises the whole point of Test D: a window
where the signal is **window-fragile** (concentrated in a narrow
slice of the registered window) should produce decision-zone
inconsistency under wide perturbations.

Setup:

- **Event archive.** `NarrowSignalDayGenerator(p_offset=0.05,
  signal_start_second=50000, signal_duration_seconds=100)`.
  Each day is `Binomial(200, 0.5)` everywhere except seconds
  ``[50000, 50100)`` which are `Binomial(200, 0.55)`.
- **Baseline archive.** `BinomialNullGenerator()` — pure null.
- **Event windows.** 900 s starting at 13:46:40 UTC (= second
  49600 of each day), one per day for 12 days. Signal at
  relative seconds [400, 500).
- **Perturbations** (relative-second locations of signal):

  | Perturbation       | Window seconds | Signal at relative | In window? |
  |--------------------|----------------|---------------------|------------|
  | unperturbed        | [49600, 50500) | [400, 500)          | yes        |
  | start-60s          | [49540, 50440) | [460, 560)          | yes        |
  | start+60s          | [49660, 50560) | [340, 440)          | yes        |
  | start-300s         | [49300, 50200) | [700, 800)          | yes        |
  | start+300s         | [49900, 50800) | [100, 200)          | yes        |
  | start-900s         | [48700, 49600) | (after window)      | **no**     |
  | start+900s         | [50500, 51400) | (before window)     | **no**     |
  | start-1800s        | [47800, 48700) | (after window)      | **no**     |
  | start+1800s        | [51400, 52300) | (before window)     | **no**     |
  | duration\*0.5      | [49600, 50050) | [400, 450) partial  | partial    |
  | duration\*0.75     | [49600, 50275) | [400, 500)          | yes        |
  | duration\*1.25     | [49600, 50725) | [400, 500)          | yes        |
  | duration\*1.5      | [49600, 50950) | [400, 500)          | yes        |

  *(Note, 2026-11-10: the four duration rows describe the start-anchored geometry this entry
  measured. Since amendment 2026-10-07 (third entry) the durations keep the window's centre,
  second 50050, so ×0.5 runs over [49825, 50275), ×0.75 over [49713, 50388), ×1.25 over
  [49488, 50613) and ×1.5 over [49375, 50725), and each holds the whole signal band. The rows
  are superseded; the entry's verdict, robustness lost to the far start shifts, is not, and the
  amendment re-ran its tests under the centred durations. Found by the `supervised/` round,
  chunk 1, K7.)*

Empirical result at depth = 4, c_phi = 0.05, B = 300, seed = 42:

| Perturbation       | T (s) | p-value | Zone               | Consistent? |
|--------------------|-------|---------|--------------------|-------------|
| unperturbed        | 900   | 0.0033  | clean_rejection    | —           |
| start-60s          | 900   | 0.0033  | clean_rejection    | yes         |
| start+60s          | 900   | 0.0033  | clean_rejection    | yes         |
| start-300s         | 900   | 0.0033  | clean_rejection    | yes         |
| start+300s         | 900   | 0.0033  | clean_rejection    | yes         |
| start-900s         | 900   | 0.0631  | indeterminate      | **no**      |
| start+900s         | 900   | 0.0332  | marginal           | **no**      |
| start-1800s        | 900   | 0.7907  | clean_null         | **no**      |
| start+1800s        | 900   | 0.0797  | indeterminate      | **no**      |
| duration\*0.5      | 450   | 0.0033  | clean_rejection    | yes         |
| duration\*0.75     | 675   | 0.0033  | clean_rejection    | yes         |
| duration\*1.25     | 1125  | 0.0033  | clean_rejection    | yes         |
| duration\*1.5      | 1350  | 0.0033  | clean_rejection    | yes         |

`is_robust == False`. The four start-shift perturbations whose
windows lie entirely outside the signal band are exactly the four
that flip decision zone — Test D correctly identifies the
fragility, and the duration scales (which preserve `t_start`)
keep the signal in view and stay consistent.

*(Note, 2026-11-10: the four duration rows compared windows of 450–1350 s with the 900-s
baselines of the registered window, because the factory returned those for every perturbation.
Test D checked nothing of a baseline's duration. Measured by the `supervised/` round's chunk 1
invariants lens (I1) at 20 events against 200 baselines on null features, ×0.5 against 900-s
baselines rejected at p < 0.05 in 14.3 % of draws (4.7 % against matched ones), and ×1.5 in
2.3 % (6.0 %). The rows' p-values are therefore not those of the analysis §6.4 describes. The
entry's verdict, fragility under the far start shifts, rests on rows that keep the duration, and
stands. Test D now refuses a baseline of another duration or §8 arm, and the tests re-slice each
baseline with the window; under matched baselines the synthetic fragility test still finds the
far start shifts inconsistent.)*

This is the behaviour pre-registration §6.4 calls for: a
"genuine signal produces a smooth, slowly-varying curve centred
on the registered window; sharp sensitivity is flagged as
window-fragility". The test asserts the literal §6.4 criterion
(decision-zone-consistency under all 12 perturbations) on a
synthetic case where the sharp sensitivity is mechanically
guaranteed.

### Open questions deferred to a later chunk

- Whether to expose a `streaming` mode (compute MMD² without
  materialising the full Gram matrix). For Phase 3 the sample
  sizes are small enough that the dense-Gram path is cheap;
  the streaming variant would matter only for Phase 4
  signature-feature-space anomaly scans, and it is cleaner to
  add it then.
- Whether to expose a `levels` argument that returns per-level
  MMD² alongside the total. Test B needs that, but the
  cleanest implementation is a thin wrapper around
  `linear_mmd_squared` over `signature_levels(...)` slices —
  no harness changes required. Defer until the consumer chunk
  actually needs it.

## 2026-05-13 — Fourth chunk: Test E (experimenter-selection replication)

### Scope of this commit

Implement the §6.5 / §7.4 Outcome 5 experimenter-selection
replication test. Test E partitions the event set by attribution
(Nelson vs other), runs Test A on each subset under the locked
parameters, computes the effect-size difference
``Δ = MMD²_Nelson − MMD²_other`` with a 95 % bootstrap CI over
events, and applies a power-adequacy guard before reporting a
selection-effect verdict.

Files added:

- `src/gcpsig/supervised/test_e.py` — `run_test_e`,
  `TestEResult`, `TestEEventInput`, `TestEInterpretation`,
  `POWER_THRESHOLD`, `POWER_ALPHA`.
- `tests/supervised/test_test_e.py` — 17 tests, including the
  load-bearing underpowered-null case and a coarse coverage
  spot-check on the bootstrap CI.

### Statistic substitution: MMD² vs Stouffer Z

May & Spottiswoode (2011) report Stouffer Z = 5.91 for 234
Nelson-attributed events vs Z = 1.26 for 66 other-attributed
events, with a closed-form Z-of-difference Z_diff = 3.29
(p = 4.97 × 10⁻⁴). Our Test E investigates **the same
hypothesis** — do Nelson-attributed events show stronger signal? —
but with the locked Phase 3 test statistic (truncated signature
MMD² under a permutation null, §6.1) substituted for the per-event
Stouffer-Z combination.

The substitution matters in several ways:

1. **No closed-form difference statistic.** Stouffer Z is
   asymptotically standard-normal under H0, so
   Z_diff = (Z_Nelson − Z_other) / √2 has a clean closed form.
   MMD² has no analogous decomposition: the difference of two
   permutation-calibrated MMD²s does not have a known parametric
   null. Hence the bootstrap-over-events CI in §6.5 (and the
   pre-reg specifies bootstrap rather than parametric inference
   for exactly this reason).
2. **No per-event statistic combination.** Stouffer Z assumes
   each event contributes an independent normally-distributed
   z-score, combined as `Z = Σ z_i / √n`. The truncated signature
   MMD² does not factor into a per-event sum; it is computed once
   on the full event vs full baseline path-feature matrices. The
   "size" of the test scales with the joint geometry of the path
   distributions, not with the number of events directly. This is
   why Test E's bootstrap resamples events (the natural sampling
   unit) rather than per-event z-scores.
3. **Bootstrap interpretation.** The 95 % bootstrap CI on Δ is a
   percentile CI over the empirical sampling distribution of the
   *difference of MMD²s*, generated by clustered resampling of
   events with their baselines. ``delta_significant`` is the
   one-sided exclusion of zero on the observed side; the
   pre-registered direction in §7.4 Outcome 5 is positive (Nelson
   > other) but the implementation does not enforce the sign so
   callers can audit the direction in the result.

### Why cluster-bootstrap (events drag their baselines)

Pre-reg §6.5 prose says "resample event indices with replacement
(Nelson and other independently)" without specifying baseline
behaviour under resampling. Two readings are possible:

(a) **Fixed baselines**: the baseline pool stays constant across
bootstrap iterations; only event indices are resampled.

(b) **Clustered bootstrap**: each event carries its matched
baseline block per §4.5; resampling event ``i`` re-includes that
event's baselines (with multiplicity if sampled twice).

The implementation uses (b) for three reasons:

1. **Faithfulness to §4.5 matching structure.** Pre-reg §4.5
   builds per-event matched baselines using time-of-day,
   day-of-week, active-egg count, and season. Pulling an event
   out of the bootstrap sample without also removing its matched
   baselines breaks the matching that §4.5 was designed to
   establish. Cluster-bootstrap preserves the (event, baselines)
   coupling at every resample.
2. **Standard statistical practice.** When the unit of
   independence is a cluster (here: an event plus its baselines),
   bootstrap of cluster identities (Field & Welsh 2007, JSPI 137)
   is the textbook approach.
3. **Variance honesty.** Fixed-baseline resampling
   under-estimates the variance of Δ because the bootstrap fails
   to propagate baseline-sample variability that is tied to event
   identity. Cluster-bootstrap captures both sources.

### Power-adequacy guard: implementation vs §9.2 calibration

Pre-reg §6.5 mandates an underpowered-null branch:

> A sub-sample power adjustment is applied: if the other-subset
> Test A is null but its sample size yields < 80% power to detect
> an effect of magnitude MMD²_Nelson, the result is reported as
> **underpowered null**, not as evidence of selection effect.

The right-hand side ("80 % power to detect an effect of
magnitude MMD²_Nelson") requires a power curve: the function
mapping effect magnitude to detection probability at the
other-subset's sample size and α = 0.05. The pre-reg's §9.2
synthetic-injection calibration is the canonical source of that
curve, but §9.2 has not yet been run.

The implementation uses a **plug-in power estimator** as a
stand-in:

1. Estimate the null critical value at α = 0.05 directly from
   the other-subset's permutation distribution
   (right-tail (1 − α)-quantile).
2. Approximate the alternative-hypothesis sampling distribution
   at sample size ``n_other`` by **cluster-bootstrap-resampling
   the Nelson subset at ``n_other`` events**. Each resample asks:
   "if the other subset had been drawn from the same population
   as Nelson, what MMD² would n_other events produce?"
3. Report power = fraction of alt-distribution exceeding the
   critical value.

This is defensible because:

- The critical value comes from the actual null this test would
  face (the other subset's permutation distribution), not a
  parametric approximation.
- The alternative distribution is built from the only data we
  have for the "Nelson-strength" population — the Nelson subset
  itself.
- The cluster-bootstrap respects the §4.5 matching structure,
  same as the Δ-CI bootstrap.

It is **not** a substitute for the §9.2 calibrated power curve:
the estimator conflates "true effect ≈ observed Nelson effect"
with "sample variance at smaller n", and it inherits any
hyperparameter-specific quirks of the Nelson subset's signature
geometry. When §9.2 lands, the power estimator should be swapped
to read from the calibrated power curve indexed by
``(n_other, MMD²_Nelson)``. The current `_estimate_other_subset_power`
helper is a drop-in replacement candidate — the public
`run_test_e` signature stays the same.

Empirically across the depth = 4, c_phi = 0.05, B = 200,
bootstrap_B = 300 regime:

| Nelson δ (σ) | n_other | Nelson p | Other p | MMD²_N    | power | interpretation             |
|--------------|---------|----------|---------|-----------|-------|----------------------------|
| 0.05         | 3       | 0.164    | 0.328   | 4.4 × 10⁻² | 0.17  | inconclusive               |
| 0.10         | 2       | 0.005    | 0.592   | 0.99      | 0.56  | underpowered_null          |
| 0.10         | 3       | 0.005    | 0.328   | 0.99      | 0.72  | underpowered_null          |
| 0.10         | 4       | 0.005    | 0.532   | 0.99      | 0.79  | underpowered_null          |
| 0.15         | 3       | 0.005    | 0.328   | 2.45      | 0.90  | selection_effect_isolated  |
| 0.20         | 3       | 0.005    | 0.328   | 5.48      | 0.99  | selection_effect_isolated  |
| 0.50         | 3       | 0.005    | 0.328   | 326       | 1.00  | selection_effect_isolated  |

The power transition between underpowered_null and
selection_effect_isolated lies near δ ≈ 0.13 σ at n_other = 3 for
this configuration. The May & Spottiswoode 2011 effect size at
the cumulative-Stouffer level (Z = 5.91 on 234 events) does not
translate directly into a per-event MMD² magnitude, so this
calibration curve is for unit-test setup only — production
behaviour depends on the actual data.

### Interpretation rules and overlap with §7.4

The four interpretations and their guards:

| Interpretation              | Pattern                                                                 |
|-----------------------------|-------------------------------------------------------------------------|
| `selection_effect_isolated` | Nelson `clean_rejection` ∧ other `clean_null` ∧ Δ-CI excludes 0 ∧ power ≥ 0.80 |
| `underpowered_null`         | Nelson `clean_rejection` ∧ other `clean_null` ∧ power < 0.80            |
| `no_selection_effect`       | same decision zone, **or** Δ-CI includes 0 with power ≥ 0.80, **or** (Nelson rejects ∧ other null ∧ Δ-CI includes 0 ∧ power ≥ 0.80) |
| `inconclusive`              | anything else                                                            |

The third row's "Nelson rejects ∧ other null ∧ Δ-CI includes 0"
sub-branch is the case where Nelson clearly has a signal, the
other subset clearly does not, the other-subset power is
adequate, **and yet** the bootstrap CI on Δ straddles zero. This
is statistically tense (adequate-power null vs. apparent
asymmetry) but interpretable: the bootstrap, which is the actual
inferential procedure for Δ in §6.5, is the binding test.

### Attribution metadata: a Phase 1 deferral

Pre-reg §6.5 reads "events whose registry attribution is to
Roger Nelson". The current `EventRecord` dataclass
(`src/gcpsig/acquisition/registry.py`) does not carry an
`attributor` field — Phase 1 spec
(`docs/phase1_acquisition_spec.md` line 170) lists `attributor`
as a future column but the registry HTML at
`https://global-mind.org/pred_formal.html` does not expose this
information in the canonical table. The "submitted by" column
May & Spottiswoode 2011 used appears in some GCP-internal
artifacts and is one of the open Phase 1 questions
(`docs/phase1_diagnostics.md` line 91).

Rather than block Test E on this Phase 1 deferral, the
implementation accepts a `is_nelson_attributed: Callable[[EventRecord], bool]`
parameter. Production wiring will read this from
`EventRecord.attributor` once that field lands; tests supply the
classifier directly. The function shape — caller-supplied
classifier vs Test E owning the partition logic — mirrors Test
D's `baseline_windows_factory` pattern (the §4.5 matching is
caller-supplied for the same separation-of-concerns reason).

### Methodological notes from May & Spottiswoode 2011 worth flagging

These are observations from the paper that informed the
implementation or are differences our writeup should
acknowledge:

1. **Asterisked-event removal.** May & Spottiswoode (2011 p. 8)
   remove 13 asterisk-flagged events (numbers 2, 10, 18, 19, 20,
   30, 33, 34, 38, 44, 66, 81, 116) from all analyses. **TODO at
   Phase 1 real-archive validation:** verify whether all 13 of
   these specific event ids are also flagged as excluded by our
   registry parser (`include_status != "accepted"` or
   `asterisk == True`). If every M-S-dropped id is excluded by
   our pipeline, our inclusion rule is consistent with M-S and
   the paper can cite that directly. If any id is *not* excluded
   by our pipeline (or vice versa), the divergence must be
   documented in the paper's methods section. Our
   pipeline routes the asterisk flag through `EventRecord.asterisk`
   and the include_status field; whether to drop asterisked
   events is a Phase 1 / pre-reg choice tracked in
   `phase1_diagnostics.md`. Test E inherits whatever inclusion
   rule the event-loading layer applies — it does not re-filter.
2. **Z-of-difference, not bootstrap.** Their inference is
   closed-form: Z_diff = 3.29 (p = 4.97 × 10⁻⁴). They do not
   compute a confidence interval on the difference, do not apply
   a power-adequacy guard, and do not adjust for multiple
   comparisons (the Nelson / other split was the only partition
   considered). Our Test E differs on all three counts: bootstrap
   CI, explicit power guard, and a single partition by design
   (so multiple-comparisons is not load-bearing).
3. **No per-event independence assumption.** Stouffer Z's
   asymptotic normality requires per-event independence and
   equal-precision (or known-precision-weighted) z-scores. Our
   MMD² does not assume per-event independence at the path level
   — the test statistic is a property of the joint distribution.
   Where May & Spottiswoode's analysis is sensitive to per-event
   non-independence (e.g., events near in time, or events
   sharing eggs), Test E in principle is more robust; in
   practice, the bootstrap-over-events still treats events as
   exchangeable clusters, so heavy temporal clustering of events
   would still bias the CI.
4. **Effect size at the cumulative level.** May & Spottiswoode
   report a per-event mean effect size around 1/3 σ
   (consistent with the cumulative Z = 5.91 on 234 events) but
   do not give per-event MMD² or any path-space quantity. The
   pre-reg's §9.1 / §9.2 calibration will produce the per-event
   effect-size landscape Test E's interpretation rules implicitly
   depend on; until then we work in the synthetic-injection
   regime only.
5. **Date range.** Their 9 November 2009 cutoff gives 300 events
   post-asterisk-filtering. Our archive runs through 2015, so
   the Nelson-vs-other count balance may differ; the absolute
   numbers in the §6.5 specification (234 vs 66) are May &
   Spottiswoode's, not ours, and the actual counts under our
   inclusion rules need to be measured during Phase 1
   validation.

### Open questions deferred to a later chunk

- **Sign-aware Δ inference.** The pre-reg's §7.4 Outcome 5
  language ("Δ effect-size CI excludes zero") is two-sided. The
  hypothesis is one-sided (Nelson > other) per §2 H₀ᵉˣᵖ. The
  current implementation flags `delta_significant` on the
  observed side, which is one-sided. Whether to expose both a
  two-sided and a one-sided flag is a §7 reporting question.
- **Block bootstrap for temporally clustered events.** If
  events cluster temporally (e.g., multiple events near 9/11),
  the i.i.d. cluster-bootstrap may under-estimate Δ-CI width.
  §9.3 has block-bootstrap infrastructure for Phase 4; whether
  to mirror it here is a §6.5 amendment question, not Test E's
  to answer.
- **Multi-subgroup partition.** May & Spottiswoode considered
  only Nelson vs other. If future analyses partition by other
  experimenter identities, the same MMD²-difference framework
  generalises, but the multiple-comparisons correction does
  become load-bearing. Out of scope here.

## 2026-05-13 — Fifth chunk: Test C (signature feature classification)

### Scope of this commit

Implement the §6.3 / §7.4 signature-feature classification test —
the only Phase 3 test that does *not* run through the MMD harness.
Test C uses φ-weighted truncated signatures as features for
L2-regularised logistic regression, scored by AUC under nested 5 × 5
cross-validation, with the same per-level breakdown Test B reports
for MMD².

Files added:

- `src/gcpsig/supervised/test_c.py` — `run_test_c`, `TestCResult`,
  `C_GRID`, internal helpers (`_stack_signatures`,
  `_stack_level_signatures`, `_per_fold_auc_via_nested_cv`,
  `_summary_ci`).
- `tests/supervised/test_test_c.py` — 20 tests covering API,
  reproducibility, null/signal behaviour, per-level XOR-ablation
  pattern, nested-CV correctness, and a structural assertion that
  `test_c.py` does not import from `gcpsig.mmd.*`.

### φ-scaling on Test C features — **removed 2026-08-21**

**Current state: Test C uses the raw §5.1 feature vectors. There is no `c_phi`
parameter.** What follows is the superseded reasoning and why it fell.

Pre-reg §6.3 reads "The §5.1 feature vectors at L = 5 … are used as features for
L2-regularised logistic regression" without mentioning φ-scaling. Test A (§6.1)
does mandate φ-scaling of the signature features. Two readings were possible:

(a) φ-scaling is part of the locked feature representation that
all of Phase 3 shares — Test C inherits it implicitly.

(b) φ-scaling is specifically a §6.1 / Test A construction;
§6.3 means the raw truncated signature.

**The implementation followed (a). Reading (b) is correct, and (a) rested on three
grounds of which one was refuted by measurement, one was vacuous, and one was
irrelevant.**

1. **Numerical conditioning — refuted.** The ground conceded the invariance held
   "in principle" and defended φ-scaling because "in practice the StandardScaler
   is fit per CV-fold and tiny per-feature variance under the null is a numerical
   hazard; φ-scaling pre-conditions the level structure before standardisation."
   Measured: `run_test_c` on identical paths returned a **bit-identical**
   `full_signature_auc`, CI and every `per_level_auc` at `c ∈ {0.25, 0.5, 1.0,
   1.5, 2.0, 3.0}` — the whole locked grid — and at 7.5 and −1.0 besides. Not
   close; equal to the last digit (0.64444444444444449 throughout).
   Standardising a column exactly absorbs a constant rescaling of it,
   `(w·x − w·μ)/(w·σ) = (x − μ)/σ`, and L2 logistic regression is equivariant
   under a column sign flip, which is why even a negative `c` is absorbed. The
   "in practice" hazard reaches nothing Test C reports.

2. **Per-level interpretability — vacuous.** Per-level AUC is invariant to `c` for
   the same reason, so consistency with Test B's φ-scaled levels held whether or
   not the levels were scaled. It was a reason the choice was *harmless*, never a
   reason to make it.

3. **Lock-in cost is zero — true, and now cuts the other way.** If the parameter
   costs nothing to carry, it also costs nothing to drop; and an inert parameter
   recorded on `TestCResult` invites a reader to believe it did something.

**What settled it was not the inertness but §5.1.** The measurement showed the
scaling did nothing; the *document* shows it was never called for. §5.1 defines
the per-window feature vector as "the **mean truncated signature** over its m
sub-paths" — raw, dimension 1364 at L = 5, no φ anywhere in the definition. §6.3
then says Test C uses "the §5.1 feature vectors". So reading (b) is the literal
one, and removing φ-scaling brings the implementation **into** conformance with
the pre-registration rather than away from it. Ground (a)'s premise — that
φ-scaling is part of the shared locked representation — is contradicted by §5.1.

**Consequences.** None numerically: every Test C output is unchanged, because the
parameter was inert. The §9.2 AUC floor recorded in `pre_registration.md` §6.3
(provisional 0.558) is unaffected in value; what changes is its *description*, as
it is no longer reported "at c = 0.5". `run_test_c` and `run_test_c_on_features`
no longer accept `c_phi`, and `TestCResult` no longer carries it. Test A and Test
B are untouched — φ-scaling remains theirs, per §6.1.

Found by the mutation audit: all four φ-weighting mutants in `test_c.py` survived
the whole suite, because none of them could change an output
(`docs/test_provenance_audit.md` §3.9).

### AUC CI construction: per-fold t-CI

Pre-reg §6.3 says "95% CI of AUC contains 0.5" without specifying
how the CI is computed. Three reasonable constructions exist:

1. **Per-fold mean ± t-CI**: `mean ± t(0.975, K − 1) · sd / √K`
   over the `K` outer-fold AUCs. This is the standard
   cross-validated estimate and captures between-fold
   variability — which is precisely what nested CV is designed
   to expose.
2. **DeLong's parametric CI** on the pooled (y_true, y_pred)
   pairs from all outer folds. The CI is tighter (uses within-
   fold information), but the closed form assumes a single ROC
   estimate, not a cross-validated one — slightly
   misapplied here.
3. **Bootstrap CI** on the pooled predictions. Robust but
   ignores the fold-to-fold structure; also conflates resampling
   noise with the CV variance the pre-reg is implicitly asking
   about.

The implementation uses (1) — it most directly reflects the nested
CV's between-fold variance. The Student-t with `K − 1` degrees of
freedom (`t = 2.776` at `K = 5`) is the small-sample-correct
multiplier; clipping to `[0, 1]` handles the AUC range.

Trade-off observed in unit tests: at `n = 30` (15 events + 15
baselines) with 5 × 5 CV, per-level CIs are wide enough that
individual per-level CIs under matched null can miss 0.5 by chance
(roughly one in every four levels at α = 0.10 two-sided). The
**per-level claim is therefore inherently noisier than the
full-signature claim**, and the unit test for "per-level under null
is near chance" is necessarily a softer across-level-average
assertion rather than a strict per-level CI-contains-0.5.

### Per-level XOR-ablation: same directional discipline as Test B

The Test B 2026-05-08 entry establishes that the strict
XOR-ablation idealisations from §6.8.4 do not hold under the locked
Phase 2 pipeline, for two mechanisms:

- **Mechanism 1** (marginal bias propagates to every level): a
  marginal-bias generator produces a linear trend in the cumsum,
  whose truncated signature is `v^{⊗ n}/n!` at every level — so
  every level discriminates.
- **Mechanism 2** (AR(1) inflates level-1 cumsum variance):
  matched per-second variance still gives a different cumsum
  terminal variance, which lives at level 1 of the signature.

Test C inherits both mechanisms because AUC is sensitive to any
distributional difference, not just MMD²-style differences. The
unit tests therefore assert only the **directional halves**:

- `test_marginal_bias_detected_at_level_one`: asserts
  `per_level_auc[1] > 0.5` **and** `per_level_auc_ci[1][0] > 0.5`.
  No claim about levels 2+.
- `test_temporal_correlation_detected_at_higher_levels`: asserts
  `∃ n ∈ {2, …, L}` such that `per_level_auc[n] > 0.5` **and**
  `per_level_auc_ci[n][0] > 0.5`. No claim about level 1.

Empirically at depth = 4, `c_phi = 0.05`:

| Generator                                         | n_paths | Full AUC | Level 1 | Level 2 | Level 3 | Level 4 |
|---------------------------------------------------|---------|----------|---------|---------|---------|---------|
| BinomialNull (matched)                            | 15+15   | 0.62 (CI ⊃ 0.5) | 0.61    | 0.19    | 0.59    | 1.00    |
| MeanShift(δ=0.5σ) vs BinomialNull                 | 15+15   | 1.00     | 1.00    | 1.00    | 1.00    | 1.00    |
| MarginalBias(p_offset=0.05) vs BinomialNull       | 15+15   | 1.00     | 1.00    | 1.00    | 1.00    | 1.00    |
| TemporalCorrelation(ρ=0.5) vs BinomialNull        | 25+25   | 0.78     | 0.50    | 0.46    | 0.83    | 0.66    |

The null-table illustrates the noisiness of per-level AUC at
`n = 30`: level 2's AUC drops to 0.19 and level 4's hits 1.0
purely from sampling variability, while the full-signature AUC
sits near 0.5 with a wide CI. The MarginalBias row is identical to
the MeanShift row (mechanism 1 — both generators produce a linear
cumsum trend; the truncated signature looks the same at every
level). The TemporalCorrelation row at `n = 25` clearly elevates
levels 3 and 4 with level 1 sitting at chance — mechanism 2's
"level 1 ambiguous" behaviour. (At `n = 15` the higher-level CIs
are not always tight enough to exclude 0.5; `n = 25` was chosen for
the unit test to match Test B's 2026-05-08 smoke-table sample size
and give the CI room to commit one way.)

### MMD-independence as a structural property

Test C is the only Phase 3 test that runs without the MMD harness:
its inference is logistic-regression AUC, not a permutation null
on a kernel statistic. The structural separation matters for
several reasons:

1. **Diversity of evidence.** §7.2 combines results across Tests
   A–E into named verdicts. If every test shared the MMD harness,
   they would all share the same null-calibration failure modes;
   Test C provides an independent route via scikit-learn's
   stratified CV machinery.
2. **Future replacement of the test stack.** If the MMD harness is
   ever replaced (e.g., with a different permutation scheme or a
   kernel quadrature method), Test C is unaffected.
3. **Auditability.** A reviewer checking "do all Phase 3 tests
   share infrastructure?" can run `grep -r 'gcpsig.mmd'
   src/gcpsig/supervised/test_c.py` and see no matches.

The unit test `TestMmdIndependence.test_no_import_from_gcpsig_mmd`
walks `test_c.py`'s AST and asserts no `import gcpsig.mmd.*`
appears, anywhere. Same shape as the blinding test
(CLAUDE.md "Do-not list") that protects `gcpsig.anomaly`'s
event-registry-freeness — a structural property checked by a
unit test rather than enforced by convention.

### Sample-size lower bounds and validation

Stratified `K`-fold CV requires at least `K` samples per class.
Test C validates:

- `min(n_event, n_baseline) ≥ n_outer_folds`
  (the outer CV would fail otherwise).
- `min_class * (n_outer_folds − 1) / n_outer_folds ≥ n_inner_folds`
  (the inner CV operates on the outer training fold; the outer
  training set has roughly `(K − 1)/K` of each class).

Failing either constraint raises ``ValueError`` with a message
naming the failing fold count, so callers get a clear message
rather than a cryptic sklearn ``NotFittedError`` deeper in the
pipeline. Unit tests
(``TestApi.test_minimum_class_size_for_outer_folds``,
``TestApi.test_minimum_inner_fold_count_validated``) lock the
two boundary conditions.

### Open questions deferred to a later chunk

- **Threshold for "evidence above chance".** Pre-reg §6.3 says
  chance-level CI containing 0.5 is the H₀ˢᵘᵖ-consistent verdict;
  it does not say what threshold for *positive* evidence to
  combine with the other Phase 3 tests in §7.2. The current
  result reports the AUC and CI faithfully and lets the §7.2
  combination logic interpret. If §7.2 ever needs a Test C
  decision zone analogous to the §7.1 zones for Tests A/B/D/E,
  it will need to be defined explicitly (Test C has no p-value).
- **Effective sample size and CV instability.** With `n ~ 30` and
  5 × 5 nested CV, the inner-loop best-`C` choice can flip
  between adjacent grid values across re-runs with different
  seeds, producing AUC variability that is *not* purely
  classification-signal-driven. The pre-reg's 5 × 5 lock is
  honoured; a robustness check varying the CV repetition count
  (e.g., ``RepeatedStratifiedKFold``) is exploratory and not
  pre-registered.
- **Multi-class AUC.** The current API is binary
  (event vs baseline). If §6.5's Nelson / other partition is ever
  extended to a three-way classification (Nelson / other /
  baseline), the AUC metric would have to switch to one-vs-rest
  or pairwise, which is a separate amendment.

## 2026-08-20 — Floating-point stability catalogue across the pre-committed statistics

Prompted by the second appearance of `‖a‖² + ‖b‖² − 2⟨a,b⟩` in one afternoon (Phase-4
variance-norm hoist, `optimization_ledger.md` row 16; and the RBF pooled-Gram hoist declined
the same day). The question was whether the form is present elsewhere in code computing
pre-committed quantities. It is — once, in shipped code — and the sweep also cleared five
other classes. Recorded here so nobody re-derives it; the rule it produced is in
`optimization_ledger.md`.

**Scope.** `mmd/`, `network/`, `anomaly/`, `paths/`, and Study 2's `sweep/structure/`. Each
item verified by measurement against an exact or cancellation-free reference, not by reading.

| class | verdict | measurement |
|---|---|---|
| squared-distance expansion | **1 unguarded** | `mmd/kernels.py:29-33`, below |
| variance as `E[X²] − E[X]²` | clean | no occurrence |
| `log`/`exp` on small arguments | clean | no occurrence; `log1p` already used where it belongs |
| `sqrt` of a difference | clean | all are `sqrt(1−ρ)` / `sqrt(p(1−p)/n)`, bounded in [0,1] |
| naive summation over n² | clean | `np.sum` vs `math.fsum` on a 6,400-entry Gram: **1.2 × 10⁻¹⁶** relative (naive O(n) accumulation would be ~1.4 × 10⁻¹²; NumPy's pairwise summation is doing its job) |
| spectral summaries | clean | `participation_ratio` works from traces, not an eigendecomposition — its docstring already says this is for steadiness; `spectral_radius` uses `eigvalsh` |
| near-zero denominators | clean by guard | `cosine_normalise` raises on a non-positive diagonal; `correlation_matrix` delegates to `np.corrcoef` (two-pass) |
| Study 2 structure reducers | clean | no arithmetic of their own — all four summaries imported from `network.statistics`, so they inherit exactly the above |

### The one finding: `pairwise_squared_distances`

`mmd/kernels.py:29-33` computes `sq = xx[:,None] + yy[None,:] − 2·XYᵀ`, clipped at zero. It
feeds `rbf_gram` → `rbf_mmd_squared` → **Test A's RBF robustness arm**, a reported
pre-registered result. Unlike the two `variance_norm.py` sites it carries no cancellation
guard.

Measured on real Study-1 objects — 60 sub-path expected signatures, `τ_s = 3`, depth 5,
d = 1364, with `‖x‖² ∈ [54, 168]` and median true distance² of 11.1:

| quantity | value |
|---|---|
| diagonal, true value **0** | **6.25 × 10⁻¹³** (the cancellation-free form gives exactly `0.0`) |
| off-diagonal, max relative error | **2.26 × 10⁻¹³** |

**Not acted on.** Roughly 10³ × machine epsilon, against a target of 7.31σ — there is no
reading of this that changes a verdict. Two things are recorded rather than fixed:

- the diagonal is **not exactly zero**, and the unbiased MMD subtracts `trace(K)`. Harmless at
  this magnitude, but it is a silent assumption rather than an identity;
- the error scales as **‖x‖² / ‖x−y‖²**, so it grows as points approach each other. Here that
  ratio is ~15. In a near-duplicate regime it diverges — which is precisely where the Phase-4
  `+inf` lived. Anyone reusing this kernel where the samples can nearly coincide should
  re-measure rather than inherit this verdict.

### `offdiagonal_mean` — a real cancellation, quantified and benign here

`network/statistics.py` computes `(A.sum() − trace(A)) / (n(n−1))`. For a correlation matrix
the trace is exactly N while the off-diagonal sum is `N(N−1)ρ`, so the two are near-equal
**exactly when ρ is small** — the regime under test. Depth of cancellation is
`log₁₀(trace / off-diagonal sum)`. Measured at N = 65 against a reference that sums only the
off-diagonal entries with `math.fsum`:

| true ρ | relative error | digits lost |
|---|---|---|
| 10⁻² | 1.7 × 10⁻¹⁶ | 0.2 |
| 10⁻⁴ | 7.7 × 10⁻¹⁵ | 2.2 |
| 10⁻⁶ | 1.1 × 10⁻¹¹ | 4.2 |
| 10⁻⁹ | 1.1 × 10⁻⁸ | 7.2 |
| 10⁻¹² | 1.4 × 10⁻⁵ | 10.2 |

At the inter-egg correlations this project is powered to detect the error is 10⁻¹⁵–10⁻¹¹, so
it is not acted on. It becomes marginal below ρ ≈ 10⁻⁹, which is far under what N = 65 and
these sample sizes can resolve. The row is here so that a future arm at larger N, smaller ρ,
or a longer effective sample knows the error term is `ε · trace / (off-diagonal sum)` and can
check whether it still has the digits it needs.

### What this does not cover

Conditioning of the *leading eigenvector* in `leading_eigenvector_participation` — that is
ill-posed when the top two eigenvalues are near-degenerate, which is a property of the
quantity rather than of its formulation, and is not a cancellation question. Unmeasured.

## 2026-10-07 — Test D's "same decision zone": the p-value bands and the full §7.1 zones differ only at the lengthened windows

All synthetic plus two recorded artifacts. Code: `scripts/study1_test_d_band_reading.py` (seed
2026100701). Local workstation, 16 s. It decided §6.4's reading (amendment 2026-10-07, third entry).

**The question.** §6.4 calls Test A window-robust "if the p-value remains in the same decision zone
(§7.1) under all 12 perturbations". §7.1's zones are not p-only: a clean rejection needs p < 0.005
and an effect above the §9.2 threshold, and p ≥ 0.20 splits on the effect's bootstrap CI. Test D
compared p bands under the zone names, calling the effect size deferred. Which reading is §6.4's?

**Method.** Under the null the unbiased linear MMD² is approximately
`(1/n + 1/m) · Σ λ_k (Z_k² − 1)`, with `λ_k` the eigenvalues of the φ-weighted (c = 0.5) feature
covariance. Those were estimated from 1,200 null windows drawn by the production generator at
production geometry (N = 30, T = 900 s, τ_s = 3, L = 5), and the quadratic form was sampled
200,000 times at n = 450 and m = 4,500. The feature's covariance has rank **44**, as the §5.1 span
requires (`docs/phase4_diagnostics.md` 2026-09-18). The effects at ρ_w are the 400 per-replicate
set-level MMD² at c = 0.5 of the 2026-08-31 tail run (`results/level_share_tail_2026-08-31`). The
threshold is the 2026-08-24 record's, 2.5866×10⁻⁴ at ρ\* = 4.11×10⁻⁴
(`results/study1_sec9_2026-08-24/threshold.json`).

| quantity | value |
|---|---|
| Test A's p = 0.05 cut (null 95th percentile) | 1.108×10⁻⁴ |
| Test A's p = 0.005 cut (null 99.5th percentile) | 2.460×10⁻⁴ |
| §9.2 threshold | 2.587×10⁻⁴ |
| power at ρ_w at α = 0.05, implied | 0.99 (recorded: 1.00) |
| at ρ_w: p leaves the < 0.005 band | 0.1275 |
| at ρ_w: the effect falls below the threshold | 0.1425 |
| at ρ_w: the full zone leaves clean rejection | 0.1425 |

**1. At T = 900 the two readings are nearly one rule.** The threshold sits on the p = 0.005 cut.
That is structural rather than a coincidence: the threshold is the median effect at ρ\*, the
80%-power crossing, and the median of an 80%-power alternative lands near the null's 99.4th
percentile. At ρ_w the readings disagree on 1.5% of replicates, those with p under 0.005 and the
effect below the threshold, and agree on every other. This covers the eight start shifts, which
keep T.

**2. The duration perturbations move the p cut, and the threshold stays.** The feature is a mean
over T′/3 sub-paths, so the null quantiles scale as 900/T′:

| perturbation | p = 0.005 cut | against the threshold |
|---|---|---|
| ×0.5 (450 s) | 4.92×10⁻⁴ | above: p < 0.005 already implies the effect clears it |
| ×0.75 (675 s) | 3.28×10⁻⁴ | above: the same |
| ×1.25 (1125 s) | 1.97×10⁻⁴ | below: p < 0.005 can sit beside an effect under it |
| ×1.5 (1350 s) | 1.64×10⁻⁴ | below: the same |

So the readings differ only at the two lengthenings. There, the full zone applies a threshold
calibrated at 900 s to a longer window. For an effect uniform over the event, whose expected MMD²
does not depend on T, it flags about 14% of draws at ρ_w as fragile with no window sensitivity
behind it. For an effect concentrated in the registered window, lengthening dilutes the expected
MMD² by 1/s², a smooth decline rather than the "sharp sensitivity" §6.4 names.

**The decision.** The owner chose the bands (amendment 2026-10-07, third entry): Test D compares
§7.1's p bands, and the effect-size conjunct and CI split stay with the unperturbed Test A in §7.2.

**Honest caveats (what this does not establish).**
- The null is a Gaussian quadratic-form approximation from 1,200 windows, not a permutation null.
  Its checks: power at ρ_w of 0.99 against the recorded 1.00, and a 95th percentile within about
  15% of where the ρ\* replicates cross α = 0.05 (normal approximation from the recorded IQR).
- The perturbations are modelled by the 900/T′ rescaling, not run; real archive windows add
  roster changes the rescaling does not see.
- The ρ_w effects are one recorded run's 400 replicates at one magnitude.
- The p = 0.005 cut at T = 900 uses n = 450 against m = 4,500, the nominal main set; the exact M
  moves it slightly.

## 2026-11-10 — Test D's baselines and admission: a perturbed window's baselines must share its duration, and no pinned event straddles a set boundary

Three measurements by the `supervised/` round's chunk 1 invariants lens
(`docs/supervised_review_2026-11-10.md`, I1 and I3). Each steered a decision, so each is
recorded here. The probes ran from the review's scratch directory, outside the repository; the
model, geometry and seed of each are given in full so it can be rebuilt. Local workstation.

### 1. Baselines of the registered duration beside a perturbed window (finding I1)

**Model.** Null network z-series, i.i.d. N(0, 1) per second, through
`paths.features.subpath_expected_signature` at τ_s = 3, depth 5. Linear Test A
(`run_test_a_on_features`), c = 0.5, B = 200, at §4.5's 1:10 ratio: 20 events against 200
baselines, drawn without replacement from pools built once per duration. 300 replicates per row.
Seed 20261110, fixed in the probe before any replicate.

| events vs baselines | P(p < 0.005) | P(p < 0.05) | P(p < 0.20) | median p |
|---|---|---|---|---|
| 900 s vs 900 s (the registered window) | 0.007 ± 0.005 | 0.050 ± 0.013 | 0.193 ± 0.023 | 0.560 |
| 450 s vs 450 s (×0.5, matched) | 0.007 ± 0.005 | 0.047 ± 0.012 | 0.203 ± 0.023 | 0.453 |
| **450 s vs 900 s (×0.5, registered baselines)** | **0.033 ± 0.010** | **0.143 ± 0.020** | **0.323 ± 0.027** | 0.498 |
| 1350 s vs 1350 s (×1.5, matched) | 0.000 | 0.060 ± 0.014 | 0.213 ± 0.024 | 0.515 |
| **1350 s vs 900 s (×1.5, registered baselines)** | 0.000 | **0.023 ± 0.009** | **0.137 ± 0.020** | 0.510 |

**Reading.** The §5.1 feature is a mean over T/τ_s sub-paths, so its spread scales with τ_s/T.
Shorter windows beside longer baselines are more dispersed than their comparison set, and the
test reads the dispersion as a difference. Longer windows are less dispersed, and the test is
conservative. Each moves its perturbation's p, and with it the §7.1 band Test D compares.

**Decision it steered.** Test D now refuses a baseline whose duration or §8 arm differs from its
window's. Every test factory had supplied the registered window's baselines, and they now re-slice
each baseline with its window. The 2026-05-09 entry's duration rows ran this way and carry a
dated note.

The lens also measured the signal side, a uniform 0.02/s shift with 300 replicates: at ×0.5 the
median p was 0.116 matched against 0.061 with registered baselines, and at ×1.5 it was 0.010
against 0.026. That run is recorded from its report, not re-run.

### 2. A baseline drawn by two events (cut, not a finding)

**Model.** As in §1, at T = 300 s, 20 events against 10 baselines each (200 slots), B = 200,
600 replicates per row. Some baseline slots hold a window another event also drew, and the slots
are concatenated as-is. Seed 20261111.

| baseline slots holding a window another event drew | P(p < 0.05) | P(p < 0.005) | median p |
|---|---|---|---|
| 0 % | 0.040 ± 0.008 | 0.000 | 0.527 |
| 10 % (10 windows twice) | 0.040 ± 0.008 | 0.007 ± 0.003 | 0.507 |
| 50 % (50 windows twice) | 0.053 ± 0.009 | 0.005 ± 0.003 | 0.502 |
| 100 % (100 windows twice) | 0.062 ± 0.010 | 0.007 ± 0.003 | 0.408 |

**Reading.** At 2× multiplicity the rate is within about two standard errors of its nominal
value; the 2026-05-09 entry's over-rejection was at 12×. Re-run on 2026-11-10, with the same
numbers as the lens reported. No guard is added. That entry's claim that §4.5 guarantees disjoint
sets is false, since §4.5 matches across ±45 days, and it now carries a dated note.

### 3. No pinned event's window or perturbation reaches another §4.3 set (finding I3)

**Method.** The pinned registry snapshot `data/registry/pred_formal_2026-09-26.html`, whose
sha256 equals the pin in `scripts/study1_phase4_control_sizing.py`, with
`configs/event_window_overrides.json` applied. All 498 accepted events, of every date. For each
event, at T ∈ {60, 300, 900, 3600}, the window is placed by `paths.window.centred_window_start`
(§5.3). For each of the twelve §6.4 perturbations, the span is computed as Test D computes it,
and each window's §4.3 sets are read with `supervised.test_d._sets_read`.

**Result.** For every event, every T and every perturbation, the window reads only its
registered window's set or sets, and no registered window reads two.

**Decision it steered.** The owner recorded the straddling case as unreachable and made no rule
(I3). The count holds for this snapshot only. A different snapshot would need it re-run.

## 2026-11-11 — A second no egg reports: read as a zero increment it makes an outage look like an effect; left out, it costs precision alone

One measurement, run for the `supervised/` round's chunk 1 seams lens
(`docs/supervised_review_2026-11-10.md`, S1) and the amendment that answers it
(`docs/amendments.md` 2026-11-11, fourth entry). Script
`scripts/study1_empty_second_feature.py`, seed 20261111, fixed in the script before any
replicate. Local workstation, 11 processes, 107 minutes.

**What is compared.** Two constructions of the §5.1 feature on the same draws:

- **old:** every sub-path, a second no egg reports read as a zero increment
  (`subpath_expected_signature(window.network_z_series())`). The feature until the amendment.
- **new:** the complete sub-paths only (`paths.features.window_feature`). The feature since.

### 1. Test A under the null, with data missing from one arm

**Model.** Each replicate draws 40 event and 80 baseline windows of Binomial(200, ½) trials,
20 eggs, T = 900 s, nothing planted. An arm removes 8% of each affected window's data in one
shape: `cells`, 8% of the (second, egg) cells at random, which empties no second; `block`, 72
consecutive seconds of every egg; `scattered`, 72 single seconds of every egg at random. The
same draws serve every arm. Test A at L = 5 through `run_test_a_on_features`, B = 200, 400
replicates. Each cell is the share of replicates with p < 0.05; the nominal rate is 0.05 and
its standard error 0.011.

Linear kernel, c = 0.5:

| missing data | old, τ_s = 3 | new, τ_s = 3 | old, τ_s = 15 | new, τ_s = 15 |
|---|---|---|---|---|
| none | 0.062 | 0.062 | 0.062 | 0.062 |
| cells, baselines | 0.062 | 0.062 | 0.052 | 0.052 |
| **block, baselines** | **1.000** | 0.062 | 0.152 | 0.050 |
| **scattered, baselines** | **1.000** | 0.062 | 0.480 | 0.043 |
| **block, events** | **1.000** | 0.055 | 0.147 | 0.060 |
| block, both | 0.055 | 0.055 | 0.055 | 0.058 |
| **scattered, events** | **1.000** | 0.058 | 0.395 | 0.083 |
| scattered, both | 0.050 | 0.050 | 0.072 | 0.065 |

Linear kernel, c = 1.0:

| missing data | old, τ_s = 3 | new, τ_s = 3 | old, τ_s = 15 | new, τ_s = 15 |
|---|---|---|---|---|
| none | 0.065 | 0.065 | 0.068 | 0.068 |
| cells, baselines | 0.068 | 0.068 | 0.060 | 0.060 |
| block, baselines | 0.720 | 0.065 | 0.075 | 0.052 |
| scattered, baselines | 0.988 | 0.052 | 0.142 | 0.048 |
| block, events | 0.690 | 0.065 | 0.072 | 0.065 |
| block, both | 0.055 | 0.058 | 0.055 | 0.055 |
| scattered, events | 0.988 | 0.062 | 0.098 | 0.080 |
| scattered, both | 0.060 | 0.058 | 0.062 | 0.055 |

RBF kernel, c = 0.5:

| missing data | old, τ_s = 3 | new, τ_s = 3 | old, τ_s = 15 | new, τ_s = 15 |
|---|---|---|---|---|
| none | 0.050 | 0.050 | 0.052 | 0.052 |
| cells, baselines | 0.048 | 0.048 | 0.055 | 0.055 |
| block, baselines | 1.000 | 0.060 | 0.200 | 0.060 |
| **scattered, baselines** | 1.000 | 0.085 | 0.733 | **0.973** |
| block, events | 1.000 | 0.058 | 0.182 | 0.065 |
| block, both | 0.048 | 0.050 | 0.055 | 0.048 |
| **scattered, events** | 1.000 | 0.087 | 0.672 | **0.980** |
| scattered, both | 0.055 | 0.040 | 0.045 | 0.052 |

RBF kernel, c = 1.0:

| missing data | old, τ_s = 3 | new, τ_s = 3 | old, τ_s = 15 | new, τ_s = 15 |
|---|---|---|---|---|
| none | 0.055 | 0.055 | 0.050 | 0.050 |
| cells, baselines | 0.048 | 0.048 | 0.052 | 0.052 |
| block, baselines | 0.805 | 0.052 | 0.115 | 0.050 |
| **scattered, baselines** | 0.995 | 0.092 | 0.420 | **0.855** |
| block, events | 0.818 | 0.052 | 0.090 | 0.050 |
| block, both | 0.045 | 0.050 | 0.055 | 0.045 |
| **scattered, events** | 0.995 | 0.095 | 0.362 | **0.892** |
| scattered, both | 0.060 | 0.058 | 0.050 | 0.055 |

**Reading.**

- **The old feature rejects a null when one arm holds empty seconds and the other does not.**
  It does so in every replicate at τ_s = 3 and c = 0.5, and less at τ_s = 15 and at c = 1.0,
  down to 0.072 against a reference of 0.068 for a block on the linear kernel. Both arms sit
  inside §4.5's ±0.10 coverage tolerance, at 0.92 against 1.00. With the same seconds missing
  from both arms, or with the same 8% missing as scattered cells, it holds its level. So the
  fault is the empty second, not the missing data: a zero is not a draw of the network
  increment, and it shrinks the second moment of the sub-path that holds it.
- **The new feature holds its level for an outage.** With the seconds in one block, every cell
  reads 0.045 to 0.065, against 0.050 to 0.068 with nothing missing.
- **The linear headline at τ_s = 3 holds its level in every arm,** 0.050 to 0.068.
- **What is left is precision, and it shows when the empty seconds are scattered.** 72 single
  seconds leave 78% of a window's 3-second sub-paths and 28% of its 15-second ones, so the
  affected arm's features are noisier. The RBF kernel reads dispersion: it rejects in 0.085 to
  0.095 at τ_s = 3 and in 0.855 to 0.980 at τ_s = 15. The linear statistic at τ_s = 15 reads
  0.080 to 0.083 when the events are the thinner and smaller arm and 0.043 to 0.048 when the
  baselines are. With the scattered seconds in both arms every cell is at its level.
- **The reference rows sit above 0.05 on the linear kernel,** 0.062 to 0.068, one to two
  standard errors. Every arm shares their draws, so the arms are compared with these rows and
  not with 0.05.

### 2. The level-2 scale against coverage

**Model.** 30 eggs, T = 900 s, cells missing independently, 200 windows a cell, τ_s = 3, L = 5.
The quantity is the squared norm of the mean level-2 coordinates on the two path channels,
relative to full coverage. Amendment 2026-08-25 recorded 1.05×, 1.01×, 1.01× and 0.61× at
coverage 0.80, 0.50, 0.20 and 0.05, and §4.5 quotes the last two. That measurement's script is
not in the repository, so the model here is this entry's own.

| coverage | seconds with no egg | complete 3-s sub-paths | old | new | windows with no feature |
|---|---|---|---|---|---|
| 1.00 | 0.000 | 1.000 | 1.00 | 1.00 | 0 |
| 0.80 | 0.000 | 1.000 | 1.01 | 1.01 | 0 |
| 0.50 | 0.000 | 1.000 | 1.01 | 1.01 | 0 |
| 0.20 | 0.001 | 0.996 | 1.02 | 1.02 | 0 |
| 0.05 | 0.214 | 0.486 | 0.61 | 0.99 | 0 |

**Reading.** The old column reproduces the 2026-08-25 figures: flat until seconds empty, then
0.61× where 21% of them are. The new column stays at 0.99×. §4.5's "precision, not scale" now
holds for whole seconds too.

### What it steered, and what it does not establish

**Decision.** The owner chose to leave the empty second out of the feature, project-wide
(amendment 2026-11-11, fourth entry). The seams lens's own probe, 40 replicates at depth 4, read
40 of 40 for the block in baselines and 2 of 40 scattered over cells; this entry supersedes it.

**Not established.**

- **How often the archive holds an empty second, and in what shape.** The archive is unread.
  An outage is a block. A single empty second needs every egg silent at once, which independent
  dropouts rarely give in a network of tens of eggs: 0.1% of seconds at coverage 0.20 with 30
  eggs, in the table above.
- **Whether §4.5 should match the share of complete sub-paths.** Its coverage criterion bounds
  the cell fraction, and the scattered rows show that this does not bound precision. Not decided
  by the amendment.
- **§6.6's scan.** A window with fewer complete sub-paths is a noisier feature, and a
  nearest-neighbour score may rank it high. Not measured.
- **Other sizes.** One geometry: 40 against 80 windows, 20 eggs, T = 900 s, 8% missing.

## 2026-11-12 — Test B's family-wise p: c decides which level owns the null maximum, and a per-level p tests exchangeability, not equal means

**Why.** The `supervised/` round, chunk 1, lens 6 (conformance), findings F1 and F4 (`docs/supervised_review_2026-11-10.md`). §6.2 calls for "max-statistic permutation across levels", and §7.2 zones Test B on that p. Test B takes the maximum of the raw c-weighted MMD²ₙ, which is Westfall and Young's single-step maxT. Level n carries c^{2n}, so which level the maximum follows depends on c. §10's domination trigger (lock-in reminder 2) asks the same question and had not been measured. The lens wrote the designs, seeds and predictions in each script's header before any replicate. The orchestrator re-read both record sets and reproduced every figure below.

**Run 1, the §9 geometry.**
- 450 events against 4,500 baselines, N = 30, T = 900 s, L = 5, τ_s = 3, with features from `event_set_calibration._simulate_group`.
- B = 10,000 permutations through `fast_linear_level_permutation_test`, which `TestTheFastPathIsProductionTestB` pins to Test B. One permutation pass serves every c.
- Three arms on shared baselines: the null; generator (ii) at ρ* = 4.11×10⁻⁴; generator (i) at 0.0009 σ a egg.
- Seed `SeedSequence([20261112, r])`.
- R was planned at 120 and cut to 60 by count, on wall time, before any replicate past r = 0 was read. The cut is recorded with the script.
- Workstation, 2026-11-12, code at `372bb6f`.

| arm | rate at p < 0.005 | Test A, c = 0.5 | raw maxT, c = 0.5 | minP | standardised maxT | Bonferroni | raw maxT, c = 1 |
|---|---|---|---|---|---|---|---|
| null | (at p < 0.05) | 0.083 | 0.083 | 0.067 | 0.067 | 0.050 | 0.050 |
| (ii) at ρ* | | 0.517 | 0.583 | 0.733 | 0.717 | 0.717 | 0.083 |
| (i) at 0.0009 σ | | 0.533 | 0.517 | 0.450 | 0.500 | 0.433 | 0.150 |

- **Who owns the top 5% of the null maximum.** At c = 0.5 it is shared: level 3 0.497, level 1 0.238, level 2 0.136, level 4 0.126, level 5 0.003. At c = 1 it is level 5's: 0.956.
- **The null SDs, relative to level 1:** [1.00, 0.85, 1.24, 0.82, 0.56] at c = 0.5, and [1, 3.4, 19.9, 52.3, 143] at c = 1.
- **Paired, raw maxT against minP at c = 0.5.** On (ii), −0.150 (SE 0.046): minP alone rejects in 9 replicates, raw maxT alone in none. On (i), +0.067 (SE 0.032).
- **What reaches a verdict.** Given a clean Test A, §7.2 reads Test B clean exactly when its p < 0.005, since its effect measure is Test A's statistic.
  - At c = 0.5, on (ii), raw maxT, minP and Bonferroni all read B clean in 31 of 31. On (i) they read 30, 27 and 26 of 32.
  - At c = 1, with Test A at c = 1 as well, raw maxT reads B clean in 5 of 15 (ii) replicates and 9 of 11 (i). minP and Bonferroni read every one.
- **The p moves with c alone.** On one constructed sample, at c = 0.25, 0.5, 1 and 2, the unadjusted p's are bit-identical and the max-statistic p reads 0.0075, 0.0005, 0.0020 and 0.0055.

**Run 2, exchangeability at 10:1.**
- Generator (ii) leaves level 1's mean at zero and widens its spread in events by 1 + 29ρ.
- 45 events against 450 baselines, and against the first 45 of them. N = 30, T = 900 s, L = 5, τ_s = 3, B = 1,000, 200 replicates, seed `SeedSequence([20261113, r])`.
- The table gives level 1's rate at α = 0.05. The adjusted column is raw maxT at c = 0.5; the Bonferroni column is 5 · p₁, §10's fallback.

| ρ (× ρ_w) | design | unadjusted p₁ | adjusted p₁ | Bonferroni |
|---|---|---|---|---|
| 0.01 (18×) | 1:1 | 0.020 | 0 | 0.010 |
| | 10:1 | 0.065 | 0 | 0.010 |
| 0.05 (92×) | 1:1 | 0.040 | 0 | 0.005 |
| | 10:1 | 0.110 | 0 | 0.050 |

At α = 0.01 and 10:1, the ρ = 0.05 cell rejects at 0.050. The joint permutation itself is correct: one index stream, with c commuting with it. A per-level p tests exchangeability of the windows, and with unequal sizes and a wider event spread at that level it is anti-conservative. The adjusted p is protected only because levels 2 and 4 rise too and lift the maximum. At GCP scale the variance factor is 1.012 and the effect is negligible.

**What this does not establish.**
- **60 replicates, two injections, two values of c.** Rates carry an SE of about 0.06, and paired differences 0.03–0.05. Generators (iii), (iv) and (v), bursts, τ_s = 15 and L ∈ {4, 6} were not run.
- **§10's trigger, which is per level.** The per-level adjusted p's at the §9 geometry were not recorded, so that the trigger fires at c = 1 is inferred from the global p, not measured.
- **B's effect-size conjunct when Test A is marginal.** The observed total was not recorded, so it is unmeasured.
- **The sources.** Westfall and Young (1993) and Phipson and Smyth (2010) are not on disk; minP, standardised maxT and step-down are their standard definitions.
- **The scripts are not committed.** `measure.py`, `analyse.py`, `pivot.py` and both record sets are kept outside the repository with the session's job files. Each is stated above: geometry, seed, arms, B and R.
- **No registered value moves.** The choice of procedure is with the owner.

## 2026-11-13 — Test B's family-wise p over the generators and the c grid: standardised maxT leads the pre-fixed rule; raw maxT's worst case is 0.35

**Why.** The owner chose to measure before choosing the scale Test B's maximum is taken over (2026-11-12; the `supervised/` round, chunk 1, lens 6, F1). The design, the seed and the rule were fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-12).

**Run.**
- **Driver and seed.** `scripts/study1_test_b_fwer.py` at `d408b00`, run from a clean worktree of that commit with `PYTHONPATH` on its `src/`. Seed 2026111202, 200 replicates.
- **Where and when.** The workstation, eight tasks at a time, 2026-11-12 18:13 to 21:30 +08:00. Median 474 s a replicate; peak RSS 0.37 GB a task.
- **Records.** Every record names the one commit. `compose` wrote `fwer.json` (md5 `75097dff…`). Records and composition are kept outside the repository, with the session's job files.

**Under the null**, every procedure holds: its share of p < 0.05 is at most 0.080 at every c.

| procedure | p < 0.05 by c (0.25, 0.5, 1, 1.5, 2, 3) |
|---|---|
| Test A | 0.030, 0.040, 0.045, 0.060, 0.065, 0.065 |
| raw maxT | 0.025, 0.045, 0.065, 0.065, 0.065, 0.065 |
| standardised maxT, minP | 0.050 at every c |
| Bonferroni | 0.040 at every c |

**Who owns the top 5% of the null maximum under raw maxT:**
- c = 0.25: level 1 alone;
- c = 0.5: shared, level 3 0.49, level 1 0.24, levels 2 and 4 0.13;
- c = 1: level 5 0.95;
- c ≥ 1.5: level 5 alone.

**Test B clean given a clean Test A** (both at p < 0.005, at the same c). Each cell gives the count of replicates with Test A clean, then how many of those each procedure reads clean (raw maxT / standardised maxT / minP / Bonferroni). The rule reads only cells with at least 20 clean-Test-A replicates.

| c | (i) | (ii) | (iii) |
|---|---|---|---|
| 0.25 | 126: 126 / 102 / 97 / 89 | 8 | 3 |
| 0.5 | 96: 91 / 91 / 87 / 82 | 97: 88 / 93 / 94 / 92 | 81: 79 / 80 / 80 / 79 |
| 1 | 24: 16 / 24 / 22 / 22 | 49: 21 / 48 / 48 / 47 | 46: 23 / 43 / 43 / 42 |
| 1.5 | 18 | 20: 7 / 19 / 19 / 18 | 20: 8 / 17 / 17 / 17 |
| 2 | 18 | 12 | 14 |
| 3 | 17 | 8 | 11 |

Generator (v) at 9ρ_w is all but invisible to every procedure. Test A is clean on at most 11 of 200 at any c, and each procedure's unconditional rate is about 0.06.

**Unconditional power at p < 0.005.**
- **c-invariant procedures:**
  - standardised maxT 0.510, 0.630 and 0.635 on (i), (ii) and (iii);
  - minP 0.485, 0.630 and 0.590 on the same three;
  - Bonferroni 0.445, 0.610 and 0.590.
- **raw maxT at c = 0.5:** 0.510, 0.535 and 0.515.
- **raw maxT at c = 1:** 0.085, 0.105 and 0.115.

**The rule's reading.**
- Every procedure is eligible.
- **Worst cells:**
  - raw maxT 0.35, (ii) at c = 1.5, 7 of 20;
  - standardised maxT 0.81, (i) at c = 0.25, 102 of 126;
  - minP 0.77, at the same cell;
  - Bonferroni 0.71, at the same cell.
- **The result.** Standardised maxT leads and is the recommendation.
- **At the provisional c = 0.5**, standardised maxT reads at least as many clean-A replicates clean as raw maxT on every generator: 91 against 91, 93 against 88, and 80 against 79.
- **Where raw maxT wins.** It reads every clean (i) replicate at c = 0.25, where level 1 owns the null maximum and generator (i) is a level-1 effect. That is the same dependence on c, in the direction that happens to suit (i).

**What this does not establish.**
- τ_s = 15, L ∈ {4, 6}, another T, and generator (iv).
- §10's per-level trigger.
- Test B's effect-size conjunct when Test A is marginal.
- Fifteen of the 24 generator cells had fewer than 20 clean-Test-A replicates and are not read by the rule. They are listed above as counts.
- The choice is the owner's, as its own amendment. No registered value moves here.

## 2026-11-14 — §4.5's matcher at archive scale: about 23,600 candidates a window at about 2 ms each, so about 50 s a window and 110 core-hours a run, most of it inside the record step

**Why.** Lock-in reminder 29's driver. The matcher reads every candidate's cells from the archive index, unpacking a day each time (`gcpsig.eventset.matching`). It was built without a price at the archive's size.

**What ran** (seed 2026111401, fixed before the run; `~/.claude/jobs/51a79513/tmp/matcher_price/price.py`, output `run/price.json`):
- **Candidates per window**, from `candidate_starts` over the main set's span (2000-01-01 to 2014-12-31), for 451 dates drawn across it at noon, at each T.
- **Cost per candidate**: one full `match_window` on a synthetic 7-day index of 65 eggs (the late-era roster) at 97% reporting, at each T. Its 121 candidates are one day's grid.

**Results.**
- **Candidates:** median 23,595 a window (23,474 to 23,716), the same at every T. Criteria 1, 2 and 4 admit one weekday within ±45 days of the anniversary in each of 15 years, about 195 days, times the 121-point minute grid.
- **Cost:** 2.0–2.3 ms a candidate, so about 50 s a window.
- **Index:** 23 s to build for 7 days at 65 eggs. The main set's 5,479 days is then at most about 5 hours, since early years have fewer eggs.

**What it means for a run** (451 main-set events):
- **Windows matched:** about 7,700. That is four T at τ_s = 3, the headline at τ_s = 15, and Test D's 12 perturbations, each its own contrast.
- **Cost:** about 107 core-hours, roughly $1 at the allocation's rate.
- **Wall time:** a contrast matches in order, since its baselines share no second, so one takes about 451 × 50 s ≈ 6.3 h on one core. `prepare` matches five contrasts, about 31 h. `record` prepares again, about 31 h, then Test D's twelve, about 76 h. So `record` runs about 4.5 days single-threaded.
- **The job script:** `scripts/hpc/phase3/study1_phase3_run.pbs` carries 24 h as a placeholder, which this entry shows is too short for `record`.

**Options, not taken here** (the owner's):
1. Run as built with a walltime of about 168 h.
2. A per-day unpack cache in the matcher, byte-identical by construction. A window's candidates fall on about 195 days, so the unpack runs once a day, not once a candidate. It saves about 100 core-hours, a dollar, which the ledger's pricing rule calls not worth any risk to exactness. It is worth it only for wall time.

   *(2026-12-06: built in another form, a read of only the window's own packed bytes, which was as fast as the cache and holds no state; the cache was measured beside it and not taken. Measured at the main set's scale it is byte-identical and 6.4 times faster a candidate at T = 900, not about 15 times. This entry's 2.0–2.3 ms a candidate does not reproduce: the old read cost 0.33–0.57 ms a candidate on Vanda, and 0.39–0.62 ms when this entry's own probe was re-run on the same workstation. See 2026-12-06.)*
3. Have `record` load the contrasts `prepare` saved rather than preparing again, which saves about 31 h of wall time. Test C's blocks are already checked against them by fingerprint.

*(Decided 2026-11-28 by the owner: option 1, a walltime of about 168 h, with `record` unchanged. Option 3 proved larger than stated here: `prepare` saves only Test C's contrasts, so `record` reading its state would mean saving every contrast, the matched headline windows, §8's arms and the period rule's blocks, and proving the record byte-identical either way, to save about 31 h of one job's wall time. The job file's submit lines carry the walltime.)*

**Caveats.**
- The per-candidate cost is one synthetic week's. The archive's day files differ in size and in reporting gaps.
- The candidate count reads criteria 1, 2 and 4 only. Criteria 3 and 5 and the sub-path check are part of the measured per-candidate cost, not of the count.

## 2026-11-17 — §6.1's robustness grid under a true effect: depth and kernel repeat the headline, the window decides, and an effect of the claimed size makes all 24 combinations reject in 3% of sets

**Why.** §6.1 reports Test A at 24 combinations and reads one. Power was measured for that one alone, so nothing said what a true effect puts in the other 23, and the table could be read either way after the fact. The six cells and the reading are fixed in `scripts/study1_robustness_grid.py`'s docstring (`f845228`) before any replicate. This entry is the result.

**Run.** Vanda, `personal-e1353371`, the 400 tasks of the full plan, one replicate set each, through `scripts/hpc/calibration/study1_robustness_grid_vanda.pbs` as committed at `b6c124e`. The clone `~/gcpsig-grid` was at `b6c124e`, whose `src/` and drivers are `f845228`'s, and every record names `b6c124e`.

- Job `1563814` ran tasks 360–399 on 40 cores, 2026-11-16 15:46 to 17:05 +08. The five packs of 72 (`1563813[0-4]`) found no free node in seven hours. By the owner's instruction they gave way to nine packs of 40 from the same file (`1567512[0-8]`, tasks 0–359), the first started 2026-11-16 22:19 +08 and the last ended 2026-11-17 02:37 +08. Seven nodes, every pack exit 0, 400 records, no task failed.
- The array of five was held, since Vanda's `qdel` takes no array id, then shrunk and released on 2026-11-17 once the 400 records existed. Each of its packs skipped its recorded sets and ended in 30 s, and the records' digest was the same before and after.
- Seed 2026111602. Plan sha256 `37f09030…`, design digest `7892c149…`, composed `grid.json` sha256 `db952608…`.
- Cost: 472 core-hours of process time and 505 charged; 4,249 core-seconds a set, against the workstation pilot's 3,735. The longest task took 1.31 h and the largest peak RSS was 2.0 GB.
- Set 0 has the pilot's 144 p-values exactly, and its statistics to a relative 1.7 × 10⁻¹⁰.
- The records, the plan and `grid.json` are in `results/study1_robustness_grid_2026-11-16/vanda/`, outside the repository, and in `~/robustness_grid` on Vanda.

**Result 1: each combination's rejections at p < 0.05.** Counts of 400. The first number is the linear kernel at L = 5; the range in brackets is over the six depth-by-kernel combinations at that window.

| cell | the effect | T = 60 s | 300 s | 900 s | 3,600 s |
|---|---|---|---|---|---|
| `null` | none | 22 (17–22) | 25 (21–28) | 24 (24–34) | 36 (30–36) |
| `window_1` | ρ_w in the analysed 900 s and nowhere else | 44 (44–57) | 213 (213–234) | 395 (395–396) | 149 (149–167) |
| `event_1` | the claimed per-event total over the registered seconds | 23 (22–25) | 30 (30–38) | 36 (36–43) | 102 (102–115) |
| `span_1` | ρ_w at every second drawn | 43 (43–54) | 218 (218–254) | 396 (396–399) | 400 (400–400) |
| `span_1.5` | 1.5 ρ_w there | 109 (109–126) | 380 (380–390) | 400 (400–400) | 400 (400–400) |
| `span_2` | 2 ρ_w there | 186 (186–206) | 400 (400–400) | 400 (400–400) | 400 (400–400) |

At p < 0.005, the p half of §7.1's clean-rejection zone:

| cell | T = 60 s | 300 s | 900 s | 3,600 s |
|---|---|---|---|---|
| `null` | 3 (3–4) | 2 (2–2) | 1 (1–3) | 3 (2–4) |
| `window_1` | 7 (6–9) | 77 (77–97) | 353 (353–373) | 39 (39–50) |
| `event_1` | 3 (0–3) | 6 (4–7) | 7 (5–9) | 21 (21–27) |
| `span_1` | 7 (6–8) | 70 (70–94) | 357 (357–368) | 400 (400–400) |
| `span_1.5` | 15 (15–26) | 274 (274–302) | 400 (400–400) | 400 (400–400) |
| `span_2` | 49 (49–69) | 387 (387–393) | 400 (400–400) | 400 (400–400) |

**Result 2: beside a rejecting headline.** Among the sets whose headline has p < 0.05, the count of each window's combinations that reject too, as a range over them.

| cell | sets whose headline rejects | T = 60 s | 300 s | the other five at 900 s | 3,600 s |
|---|---|---|---|---|---|
| `null` | 24 | 3–4 | 4–5 | 21–23 | 5 |
| `window_1` | 395 | 44–57 | 213–233 | 394–395 | 148–166 |
| `event_1` | 36 | 1–2 | 8–12 | 26–35 | 18–21 |
| `span_1` | 396 | 43–53 | 217–253 | 396 | 396 |
| `span_1.5` | 400 | 109–126 | 380–390 | 400 | 400 |
| `span_2` | 400 | 186–206 | 400 | 400 | 400 |

**Result 3: how many of the 24 reject.** Sets of 400.

| cell | none | at least one | median | 18 or more | all 24 | all 24, 95% Wilson |
|---|---|---|---|---|---|---|
| `null` | 288 | 112 | 0 | 3 | 0 | [0.000, 0.010] |
| `window_1` | 3 | 397 | 12 | 93 | 11 | [0.015, 0.049] |
| `event_1` | 207 | 193 | 0 | 3 | 0 | [0.000, 0.010] |
| `span_1` | 0 | 400 | 18 | 208 | 22 | [0.037, 0.082] |
| `span_1.5` | 0 | 400 | 18 | 378 | 83 | [0.171, 0.250] |
| `span_2` | 0 | 400 | 21 | 400 | 164 | [0.363, 0.459] |

**What the tables say.**

- **Depth and kernel repeat the headline.** At a given window the six combinations agree on every set in 82–100% of sets, in every cell. Their rates differ by at most 36 sets in 400 (`span_1` at 300 s), and in the effect cells RBF is ahead of linear and L = 4 ahead of L = 5 wherever they differ. Under the null a rejecting headline carries the other five 900-s combinations with it in 21–23 of 24 sets. So agreement across depth and kernel at 900 s does not tell an effect from a false positive: the six are close to one test.
- **The window decides.** For §6.8.7's anchor as defined (`window_1`) the linear L = 5 rates are 0.11, 0.53, 0.99 and 0.37 at 60, 300, 900 and 3,600 s. A window shorter than the effect holds less of it; the longer one dilutes it with 2,700 null seconds.
- **A true effect of the claimed size leaves most of the grid not rejecting.** The median count is 12 of 24 for `window_1` and 18 for ρ_w held at every second. All 24 reject in 11 sets of 400 for the first and 22 for the second, and in 164 of 400 at twice ρ_w. The 60-s row is the limit: 0.11 at ρ_w, 0.27 at 1.5 times it, 0.47 at twice.
- **One rejecting combination means little.** Under the null at least one of the 24 rejects in 112 sets of 400, 0.28 [0.24, 0.33].
- **For an effect spread over the registered period the 3,600-s row is the strongest.** `event_1` reads 102 of 400 there against the headline's 36.

**Against predictions fixed beforehand.** The scratch Gaussian model's rates for the linear L = 5 combinations were written on 2026-11-16 at 15:15 +08, before the first pack started (`results/scratch_tree_model_2026-11-16/predictions_for_robustness_grid.json`). Ten of the 48 were predicted at 1.000 and read 400 of 400. Of the other 38, 35 fall inside the measured 95% Wilson interval. The three outside: the null cell at 3,600 s (below), and the 0.005 cut at 900 s for `window_1` and `span_1`, where the model said 0.84 and the run read 0.88 and 0.89. The model made no prediction for RBF or for L = 4 and 6.

### The null cell at 3,600 s, followed up before this was recorded

- **What was read.** The driver's control is the headline's null rate, 24 of 400, 0.060 [0.041, 0.088], and `compose` passed it. But at 3,600 s the null cell reads 36 of 400 at linear L = 5, an exact binomial upper tail of 0.0006 against 0.05, and 30–36 over the six combinations there. The RBF combinations at 900 s read 28, 32 and 34 beside the linear ones' 25, 24 and 26. At p < 0.005 the null cell is nominal at every window, 1–4 of 400 against 2 expected. A Kolmogorov–Smirnov test of the 400 linear L = 5 p-values against uniform gives 0.043 at 3,600 s and 0.41–0.74 at the others.
- **How many tests that is.** The six combinations at a window agree in 95–97% of null sets, so the 24 null rates are about four tests' worth. One of four at a tail of 0.0006, found after looking, is about a 1-in-400 reading for the family.
- **Why the test should be exact here.** Both samples are the binomial null, each window from its own seed, and the engine computes the observed and the permuted statistics by one function of the same sums. The one thing that differs between the samples is that an event's window is cut from a 4,500-s draw and a baseline's is drawn at its own length. On one draw of the check's windows at the run's size (450 against 4,500 at 3,600 s, L = 5, B = 200, one seed) the engine and production's `run_test_a_on_features` give the same p, 0.1443, and the same statistic to ten digits.
- **The check** (scratch, seed 2026111701, design and reading fixed in its docstring before any window was drawn: `results/scratch_grid_null_T3600_2026-11-17/exchangeability_T3600.py`, output `exchangeability_T3600.json` and `run.log` beside it). With the run's functions at its geometry, 45,000 null event windows of 3,600 s cut as the run cuts them, against 45,000 null baselines of 3,600 s, features at depth 5. The run's linear statistic at c = 0.5 with B = 2,000 gives **p = 0.64 at L = 4 and 0.66 at L = 5**. The fixed reading called p < 0.01 a defect in the draw. Descriptively: of 1,364 coordinates four are constant and equal in both samples; over the other 1,360 the standardised mean differences have root mean square 0.99, 5.4% beyond 1.96 and a maximum of 2.65; the variance ratio has median 1.0000 and 1st to 99th percentiles 0.978 to 1.016; and the 90,000 windows are all distinct.
- **Reading.** The cut windows and the drawn windows are the same at 100 times the run's resolution on the event side. With the engine's symmetry that leaves no mechanism, and the 36 read as a fluctuation. That is an inference from the check, not a fresh count: **no new null sets were run at 3,600 s.** (They were run the same day: the second entry of this date.) The headline window has a second count: the tree run's null cell read 18 of 400 there (`docs/phase6_diagnostics.md` 2026-11-16, second entry), 42 of 800 with this run's.

**What it steers, and options not taken here** (the owner's). It gates nothing and moves no registered value.

1. §6.1 says the 24 are reported and does not say how they are read. These tables are what an effect of the claimed size and no effect each put there. A reading rule fixed before the archive is read is an option; so is leaving the table as a report beside these rates.
2. Fresh null sets at 3,600 s at the run's geometry would settle the null cell by count. The check's draws took about 600 core-seconds for one set's worth at depth 5 (4,500 baselines 510 s, 450 events 27 s), so 400 sets with the linear kernel alone are about 70 core-hours; the driver has no mode for sets beyond its 400.

**What this does not establish.**

- The effect is generator (ii), an inter-egg correlation fresh each second, with Gaussian events against binomial baselines. Another mechanism would fill the grid differently.
- c = 0.5 and N = 30 are §9's provisional values.
- A set's six cells share their baselines at each window, so differences between cells are paired; each cell's own rates are what baselines of its own would give.
- The τ_s = 15 s rung, Tests B and C off the headline, and the archive were not measured.

## 2026-11-17 (second entry) — the robustness grid's null cell on 800 fresh sets: 46 reject at 3,600 s where 56 would have read as the excess recurring, so the first run's 36 of 400 was a fluctuation

**Why.** The entry above read the null cell at 36 of 400 at T = 3,600 s, linear, L = 5, found no mechanism in the draw, and said that was an inference and not a count. The owner asked for the count on 2026-11-17. The design and the reading are fixed in `scripts/study1_robustness_grid.py`'s docstring (`a5a52b6`) before any fresh set: the null cell alone, at 900 and 3,600 s, at the three depths and both kernels, on sets 400 to 1,199 of the same design, each seeded as the whole set is. **56 or more of the 800 with p < 0.05 at T = 3,600 s, linear, L = 5, an exact binomial upper tail below 0.01, reads as the excess recurring.** A true rate of 0.09 gives that with probability 0.98, one of 0.05 with probability 0.008.

**Run.** Vanda, `personal-e1353371`, the 800 tasks of `plan --follow-up`, through `scripts/hpc/calibration/study1_robustness_grid_vanda.pbs` as committed at `b22f6cc`. The clone `~/gcpsig-grid` was at `b22f6cc`, whose `src/` and drivers are `a5a52b6`'s, and every record names `b22f6cc`.

- Before the run, the follow-up's code path at full size on the measurement's set 0 gave the twelve values the Vanda record of that set holds for the null cell (workstation, 1,504 core-seconds, 1.5 GB).
- Array `1574305[0-19]`, twenty packs of 40, submitted 2026-11-17 at 12:18 +08. Packs 0–5 ran 15:46 to 16:30 +08, exit 0: sets 400–639.
- Pack 6 failed to launch 21 times at 16:15 ("too many failed attempts to run", exit status −3, no node recorded), before any task of it ran, and PBS put a system hold on the array, which a user cannot release. Packs 6–19 were resubmitted from the same file as fourteen separate jobs (`1579451`–`1579464`, `qsub -v PACK=i`), 19:44 to 20:42 +08, every one exit 0. The held array is still in the queue; every set it would run is recorded.
- 800 records on twelve nodes, no task failed. Seed 2026111602, the measurement's. Plan sha256 `32a08d3d…`, design digest `80a174be…`, composed `null.json` sha256 `f4e89d54…`.
- Cost: 258 core-hours of process time and 267 charged; 1,162 core-seconds a set. The longest task took 0.35 h and the largest peak RSS was 1.45 GB.
- The records, the plan and `null.json` are in `results/study1_robustness_grid_null_2026-11-17/vanda/`, outside the repository, and in `~/robustness_grid_null` on Vanda.

**Result.** Counts of the 800 fresh sets with p < 0.05, by depth L = 4, 5, 6.

| window | linear | exact upper tail against 0.05 | RBF | exact upper tail |
|---|---|---|---|---|
| 900 s | 47, 45, 43 | 0.15, 0.23, 0.34 | 41, 40, 42 | 0.46, 0.52, 0.40 |
| 3,600 s | 47, **46**, 47 | 0.15, **0.18**, 0.15 | 40, 37, 37 | 0.52, 0.71, 0.71 |

- **The reading: 46 of 800 at T = 3,600 s, linear, L = 5.** That is 0.058, 95% Wilson interval [0.043, 0.076], tail 0.18, and ten sets short of the 56 fixed beforehand. The excess did not recur, and the first run's 36 of 400 read as a fluctuation.
- The interval holds 0.05 and does not hold the first run's 0.090.
- The other eleven combinations read 37 to 47, with tails of 0.15 to 0.71. The RBF combinations at 900 s, which the first run read at 28 to 34 of 400, read 40 to 42 of 800.
- At p < 0.005 the twelve read 1 to 6 of 800, against 4 expected.
- The 800 linear L = 5 p-values at 3,600 s give a Kolmogorov–Smirnov p of 0.94 against uniform, and 0.25 at 900 s.
- The two ways the sets were run agree: 15 of the 240 the array ran and 31 of the 560 the separate jobs ran.

**Beside the earlier counts.**

- Pooled with the first run, 3,600 s reads 82 of 1,200, 0.068, tail 0.003. That pool holds the count that prompted the follow-up, so it is not a test of anything; it is stated because a reader can compute it.
- The headline has four counts now: 24 of 400 in the measurement, 45 of 800 here and 18 of 400 in the tree run (`docs/phase6_diagnostics.md` 2026-11-16, second entry), 87 of 1,600, 0.054.

**What it steers.** Nothing is gated and no registered value moves. The first entry's tables stand as recorded; its null row at 3,600 s and its RBF null counts at 900 s were the high end of sampling. The first entry's option 1, how §6.1's table is read, is still the owner's.

**What this does not establish.**

- It is this harness's null: binomial events against binomial baselines, at N = 30, c = 0.5 and τ_s = 3 s. It says nothing of the archive's baselines.
- The 60-s and 300-s windows were not drawn again; the first run read them at 17 to 28 of 400.

## 2026-11-18 — §4.5's sixth criterion, its tolerance at production size: the linear tests hold at every imbalance tried, the RBF report fails from 3/60 at τ_s = 3, so the rule's bound is 1/60 and the choice goes to the owner

**Why.** Lock-in reminder 26. Amendment 2026-11-11 (fourth entry) left precision as the residual of the §5.1 feature: a window with fewer complete sub-paths is a noisier estimate, which §4.5's coverage criterion does not bound. The owner decided on 2026-11-12 to add a sixth matching criterion on the share of complete sub-paths, with its tolerance checked at production size before the amendment is written.
- **The design:** the measurement, the seed and the rule were fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-12, "§4.5's sixth criterion").

**What ran.**
- **The job:** Atlas array `1040557[]`, 200 one-replicate tasks in 9 packs of 24 cores, through `scripts/study1_share_tolerance.py`.
- **The code:** from a clone at `f93ccc5`, the pin being `1810238`.
- **The draws:** seed 2026111201; 450 binomial event windows against 4,500 binomial baselines; N = 30, T = 900 s, L = 5, c = 0.5, B = 200.
- **The tests:** Test A on the linear and RBF kernels, at τ_s = 3 and 15 s.
- **The arms:** thinning blanks one block of 1/60, 3/60 or 6/60 of the window, in which no egg reports. It is applied to every event against complete baselines, or to every baseline against complete events, or at 6/60 to the first 5% or 20% of the events.
- **When:** records finished on 2026-11-16.
- **The composition:** on the Atlas login node on 2026-11-18, giving `/hpctmp/e1353371/s1_share_tolerance/tolerance.json`, md5 `2f668225c6a0250ff59880cc6f0cb4dd`.
- **Cost:** about 3.8 core-hours a replicate (13,670 s), about 760 in all, against the 2.4 estimated from a multithreaded workstation timing.

**Results.** The share of the 200 replicates with p < 0.05, with its Wilson 95% interval. Bold marks a cell above the rule's 0.08.

| Arm | Linear, τ_s = 3 | Linear, τ_s = 15 | RBF, τ_s = 3 | RBF, τ_s = 15 |
|---|---|---|---|---|
| reference | 0.055 (0.031–0.096) | 0.065 (0.038–0.108) | 0.075 (0.046–0.120) | 0.060 (0.035–0.102) |
| events thinned 1/60 | 0.050 (0.027–0.090) | 0.075 (0.046–0.120) | 0.070 (0.042–0.114) | 0.065 (0.038–0.108) |
| baselines thinned 1/60 | 0.045 (0.024–0.083) | 0.065 (0.038–0.108) | 0.075 (0.046–0.120) | 0.065 (0.038–0.108) |
| events thinned 3/60 | 0.055 (0.031–0.096) | 0.060 (0.035–0.102) | **0.090 (0.058–0.138)** | 0.060 (0.035–0.102) |
| baselines thinned 3/60 | 0.035 (0.017–0.070) | 0.055 (0.031–0.096) | **0.100 (0.066–0.149)** | 0.070 (0.042–0.114) |
| events thinned 6/60 | 0.065 (0.038–0.108) | 0.080 (0.050–0.126) | **0.225 (0.173–0.288)** | **0.140 (0.099–0.195)** |
| baselines thinned 6/60 | 0.035 (0.017–0.070) | 0.060 (0.035–0.102) | **0.210 (0.159–0.272)** | **0.150 (0.107–0.206)** |
| 5% of events thinned 6/60 | 0.050 (0.027–0.090) | 0.050 (0.027–0.090) | 0.080 (0.050–0.126) | 0.045 (0.024–0.083) |
| 20% of events thinned 6/60 | 0.060 (0.035–0.102) | 0.070 (0.042–0.114) | **0.105 (0.070–0.155)** | 0.055 (0.031–0.096) |

No cell's share of replicates with p < 0.005 exceeds 0.025.

**The rule's reading.**
- **Every statistic holds** in the reference arm and at 1/60.
- **At 3/60** the RBF report at τ_s = 3 does not hold, in either direction (0.090 and 0.100).
- **At 6/60** neither RBF report holds (0.14 to 0.225).
- **The bound** is therefore 1/60, and by step 3 the choice goes back to the owner, with the prevalence arms beside it. At 6/60 the 5% arm holds and the 20% arm does not (RBF at τ_s = 3, 0.105).

**What it means.**
- **The headline holds without the criterion.** Linear Test A at τ_s = 3 reads at most 0.065 under every imbalance tried, up to every event or every baseline missing 6/60 of its window. Linear at τ_s = 15 reads at most 0.080.
- **What the criterion would protect is the RBF report,** chiefly at τ_s = 3. There, an imbalance of 3/60 in either direction roughly doubles the nominal rate, and 6/60 multiplies it about four times.
- **This agrees with the 40-against-80 result of 2026-11-11** (an imbalance of 0.22 raised the RBF report to about 0.09), now at the production size.

**Options for the owner** (none taken here; the choice is its own amendment, and a choice against the rule is stated as one):
1. **±1/60, the bound the rule found.** Every statistic is protected at the levels tried. It is close to exact matching on the share: an event whose window holds an outage of more than about 15 seconds is matched only to baselines with nearly the same loss, so its pool shrinks. How many events that leaves with fewer than ten baselines needs the archive; the design note says this measurement cannot establish it.
2. **±0.05, the 3/60 step.** The headline and both τ_s = 15 reports hold. RBF at τ_s = 3 can run at about 0.09–0.10 under an imbalance of that size, which would be disclosed beside the RBF cells of §6.1's table.
3. **±0.10, criterion 5's own tolerance and the note's proposal.** RBF at τ_s = 3 can reach about 0.2, and at τ_s = 15 about 0.15, under total imbalance at that size. At a prevalence of 5% of events every statistic held.
4. **No sixth criterion.** The share is unbounded. The 2026-11-11 run broke the RBF report at an imbalance of 0.72, and the linear tests are not measured beyond 6/60.

**What this does not establish** (as the design note stated):
- The bound at another T, N or number of events.
- Arrangements of empty seconds that give the two scales different shares.
- Power under an effect.
- How many baselines a tolerance leaves an event, which needs the archive.
- §6.6's scan, which matches nothing.

Also, at 200 replicates the 0.08 bar is about two standard errors above 0.05, and the reference arm's RBF report at τ_s = 3 itself reads 0.075.

*(Note 2026-11-18, later. The Study 1 stress run (`docs/phase6_diagnostics.md` 2026-11-18) measured the linear headline at one point beyond this entry's largest dose, in another shape. It thinned the events only, with 8% of each event's seconds reported by no egg, scattered singly. That gives a share of complete 3-s sub-paths of about 0.78 against 1.00, an imbalance of 0.22, while the cell coverage of 0.92 sits inside criterion 5. Run at B = 10,000 on 2,000 replicates, the headline did not hold. Test A rejected at 0.05 in 0.069 of replicates, against the same driver's no-effect benchmark of 0.054, and read p above 0.95 in 0.167 against 0.046. Its statistic stayed centred, but its spread was 1.205 times the benchmark's. That run's own reading, a calculation and not an experiment, puts the spread ratio at about 1.09 at this entry's 6/60, which 200 replicates would not resolve, and makes baselines-thinner conservative.*

*What it changes in the options above:*
- *"The headline holds without the criterion" holds only within this entry's range: one block of up to 6/60.*
- *Option 4, no criterion, now leaves the headline exposed to imbalances of the size the stress run drew.*
- *Option 3, ±0.10, bounds the imbalance near this entry's largest dose, where a small spread inflation of the headline is possible and unresolved here.*
- *Option 2, ±0.05, keeps the imbalance inside the range measured to hold.*
- *No option's own figures move.)*

## 2026-11-19 — the robustness grid counted one window at a time: the counts §6.1's reading rule cites

**Why.** The owner asked on 2026-11-19 for a reading rule for §6.1's table of 24. The rule reads one combination a window, and the entry of 2026-11-17 counts by combination. This is the same run counted by window. No set was drawn.

**What ran.** `results/scratch_grid_reading_rule_2026-11-19/recount.py` over the 400 records of the measurement (`results/study1_robustness_grid_2026-11-16/vanda/records`), output `recount.json` beside it (sha256 `cf684554…`). A window's reading is its linear, L = 5 combination at p < 0.05.

**The four readings.** Counts of 400 sets.

| cell | 60 s | 300 s | 900 s | 3,600 s | at least one window | all four | all four at p < 0.005 |
|---|---|---|---|---|---|---|---|
| `null` | 22 | 25 | 24 | 36 | 90 | 1 | 0 |
| `window_1` | 44 | 213 | 395 | 149 | 396 | 13 | 1 |
| `event_1` | 23 | 30 | 36 | 102 | 145 | 0 | 0 |
| `span_1` | 43 | 218 | 396 | 400 | 400 | 35 | 5 |
| `span_1.5` | 109 | 380 | 400 | 400 | 400 | 107 | 13 |
| `span_2` | 186 | 400 | 400 | 400 | 400 | 186 | 49 |

**Beside the headline.** The other windows are the readings at 60, 300 and 3,600 s. A window's six split when some of its six combinations reject and some do not.

| cell | headline silent | of those, another window rejects | headline rejects | of those, sets with 0, 1, 2, 3 other windows rejecting | the six at 900 s split | of those, beside a rejecting headline |
|---|---|---|---|---|---|---|
| `null` | 376 | 66 | 24 | 15, 5, 3, 1 | 16 | 3 |
| `window_1` | 5 | 1 | 395 | 115, 168, 99, 13 | 3 | 1 |
| `event_1` | 364 | 109 | 36 | 9, 23, 4, 0 | 32 | 12 |
| `span_1` | 4 | 4 | 396 | 0, 171, 190, 35 | 3 | 0 |
| `span_1.5` | 0 | 0 | 400 | 0, 18, 275, 107 | 0 | 0 |
| `span_2` | 0 | 0 | 400 | 0, 0, 214, 186 | 0 | 0 |

**What the counts say.**

- **All four windows rarely reject together.** With ρ_w in the analysed 900 s they do in 13 sets of 400 at 0.05 and in 1 at 0.005; with ρ_w at every second, in 35 and 5.
- **A window that rejects beside a silent headline does not tell a spread effect from none.** It happens in 109 of 364 sets with the claimed total spread over the registered seconds and in 66 of 376 with no effect.
- **With no effect at least one of the four readings rejects in 90 sets of 400.**
- **A split at 900 s beside a rejecting headline is rare with the claimed effect** (1 of 395) and less rare among chance rejections (3 of 24).

**What it steers.** Amendment 2026-11-19 (third entry) prints these beside the counts of 2026-11-17 in §6.1. This entry gates nothing and moves no registered value.

**Caveats.**

- The run's own: generator (ii), Gaussian events against binomial baselines, c = 0.5 and N = 30 provisional, one seed, a set's cells sharing their baselines.
- The chance-rejection rows rest on the 24 null sets whose headline rejects.
- The null cell's 36 at 3,600 s was read at 46 of 800 on further sets (2026-11-17, second entry); these counts are the first run's.

## 2026-11-20 — a second window rule, Test A over the registered periods: on 1,200 synthetic sets it holds its level, finds 92.5% of effects spread over the registered periods where the central window finds 12%, and keeps 97% of those in the window

**Why.** §5.3's central window reads 116 of the main set's 5,824 registered hours, so an effect
spread over the registered periods is almost invisible to Test A, and Outcome 13's reading rests
on that. On 2026-11-20 the owner chose to add a second rule, Test A on every 15-minute tile of
the registered periods decided with the central rule by min-p, measured before any amendment
(the owner's decisions "Add a second rule", "Two readings, test
decides", "Shifted schedules, by event", "Build and submit").

**The design, fixed in the driver before any replicate** (`scripts/study1_period_rule.py`,
`53783d2`; job file `b65df50`, sizes from the pilot `1ed430e`):

- *Tiles.* Each registered window of L s holds max(1, ⌊L/900⌋) tiles of 900 s, centred.
- *Baselines.* Shadow schedules: the event's whole schedule shifted by whole weeks. The candidate
  reads the five near shadows, within six weeks either side; two and all ten are compared.
- *Null.* Which schedule of a block (the event and its shadows) is the event is permuted,
  B = 10,000. The tile-level permutation is computed beside it, as the null not taken.
- *Statistic.* The unbiased linear MMD² at L = 5, c = 0.5, under two weightings: every tile
  equal, and every event equal (a tile weighs 1/√ its event's tiles).
- *Combination.* p = min(1, 2 · min(p_central, p_period)).
- *Lines.* (1) Level: every rule's rejection rate on `null`, and the period rule's on
  `null_structured`, passes an exact binomial upper-tail test at 0.01. (2) Spread: the
  combination detects ≥ 0.80 of `spread_1`. (3) Window: it keeps ≥ 0.95 of `window_1`. (4) The
  weighting is the one with the higher lower rate over `spread_1` and `field_65`, tile unless
  event's exceeds it by more than 2 SE.
- *Sets.* 600 `plain` (eight cells), 400 `structured` (year terms and bursts, two cells), 200 at
  65 eggs (one cell), on the main set's 465-event calendar. Seed 2026112001.

**The run.** Vanda, six whole-node packs, 2026-11-20: `1597787`–`1597790`, `1597792`, and pack 4
as `1598218` (its first submission, `1597791`, never started: 21 failed launches, exit −10, a
node that could not resolve the user, then a system hold). All exit 0, 1,200 records, about
1,544 core-hours against 1,580 planned, peak 1.75 GB.

**Checks.**
- The composition on Vanda and the one on the workstation from the copied records are byte-
  identical (SHA-256 `a50fad74…`).
- The pilot's three sets (`1597310`) equal the full run's replicate 0 in every cell; only the
  timing differs.
- Rates recounted from the records' p-values, without the driver's composition, equal the table.
- Records and the composition: `results/study1_period_rule_2026-11-20/vanda/full/`.

**Result: rejection rate at α = 0.05** (near shadows; the second figure in each pair at 0.005).

| cell | sets | central | period, tile | period, event | combination, tile | combination, event |
|---|---|---|---|---|---|---|
| null | 600 | 0.047 / 0.005 | 0.043 / 0.005 | 0.053 / 0.003 | 0.045 / 0.002 | 0.040 / 0.002 |
| spread_0.5 | 600 | 0.055 | 0.253 | 0.328 | 0.182 | 0.247 |
| spread_0.75 | 600 | 0.080 | 0.578 | 0.730 | 0.452 | 0.625 |
| spread_1 | 600 | 0.122 / 0.017 | 0.883 | 0.962 | 0.803 / 0.447 | 0.925 / 0.680 |
| spread_1.5 | 600 | 0.215 | 0.998 | 1.000 | 0.998 | 1.000 |
| window_1 | 600 | 0.985 / 0.863 | 0.062 | 0.093 | 0.970 / 0.798 | 0.970 / 0.798 |
| hour_1 | 600 | 0.498 | 0.102 | 0.228 | 0.383 | 0.437 |
| field_30 | 600 | 0.057 | 0.455 | 0.327 | 0.330 | 0.217 |
| null_structured | 400 | 0.115 | 0.055 | 0.068 | 0.102 | 0.095 |
| spread_1_structured | 400 | 0.233 | 0.637 | 0.833 | 0.600 | 0.787 |
| field_65 | 200 | 0.095 | 1.000 | 0.985 | 1.000 | 0.960 |

**The lines.** All four held.
1. *Level.* Every rule on `null` lies between 0.040 and 0.053, upper tails 0.38 to 0.89. On
   `null_structured` the period rule reads 0.055 (tile) and 0.068 (event, 27 of 400, upper tail
   0.073), the highest rate the line passes.
2. *Spread.* 0.925 (555 of 600, Wilson 0.901–0.943) under the adopted weighting.
3. *Window.* 0.970 (582 of 600, Wilson 0.953–0.981).
4. *Weighting: event.* Its lower rate is 0.925 against tile's 0.803, 0.122 apart at an SE of
   0.019.

**What it says.**
- **The rule finds what the central window cannot, and costs it little.** An effect spread at the
  claimed total over the registered periods is found in 92.5% of sets against the central
  window's 12.2%. An effect in the window is kept in 97.0% against 98.5%; an hour-long one in
  43.7% against 49.8%.
- **The near shadows are the right baselines.** On the structured background, all ten shadows,
  reaching other years, put the combination at 0.292 under no effect; the near five at 0.095.
- **The block null is needed.** The tile-level permutation null rejects 0.138 of
  `null_structured`, the clustering the design predicted.
- **The structured background's excess is the central rule's.** Under no effect the central rule
  reads 0.115 there and the combination 0.095, while the period rule holds. That is §7.8-D2's
  exposure of the central rule's baselines to other years' terms, known before this run and not
  this rule's, and the level line was written for the period rule there for that reason.
- **The field model at 30 eggs favours the tile weighting** (0.330 against 0.217 for the
  combination); at 65 eggs both pass 0.96. The weighting line read the two cells it names.

**What this does not establish.**
- **Stage 2.** Test D, the genuineness gate and Phase 5 on the rule are not measured, and the
  outcome tree's rates under it are unknown.
- **The archive.** Synthetic sets from `scripts/study1_tree_power.py`'s generator on the
  registered calendar; real per-egg variance, missingness and rosters are not modelled.
- **Another rule.** One tile length, one shadow distance, one combination rule.

**What follows.** Nothing is amended. The lines, the weighting and stage 2's sizing go to the
owner (`docs/simulation_assumptions_register.md` R27).

## 2026-11-21 — the registered-period rule's stage 2a: each period reading's own floor, measured at its own 80%-power point, sits at 6.84e-6 for Test A, 38 times below the central window's

**Why.** Stage 2 runs the confirmatory tree with Test A read by the central rule and the period
rule together (the owner's decisions of 2026-11-21: "adopt the candidate rule and size stage 2",
"go with the period Test C and build stage 2"). §9.2 sets an effect-size floor as the median of a
reading's statistic at its test's 80%-power point. The central floor, 2.587e-4, was set that way
for the central window; stage 1 found the period rule's statistic never reaches it under an
effect spread at the claimed total (median 1.06e-5, 2026-11-20 entry). The owner decided each
period reading gets its own floor by the same rule, measured before the tree is run, so the tree
reads floors fixed by a stage of their own.

**The design, fixed in the driver before any replicate** (`scripts/study1_period_tree.py`,
`16f2178`, fixed `c9f7aea`; job file `cd0420f`):

- *Where the floors are read.* The period rule's own 80%-power point. Stage 1 put the event-
  weighted period rule at 0.730 at 0.75× the claimed total and 0.962 at 1×; interpolated, 0.80
  at 0.825×, so 200 sets of an effect spread over the registered periods at 0.825×
  (`FLOOR_MULTIPLE`, `FLOOR_REPLICATES`), on the 465-event calendar, seed 2026112101.
- *The floors.* For each period reading, the median over the 200 sets of its statistic: Test A's
  unbiased linear MMD² over the tiles (event weighting, near shadows), Test C's AUC on one row a
  schedule with folds grouped by event, and Phase 5's linear block statistic on pooled-
  standardised tile triples.
- *A check on the point.* The period rule's rejection rate at α = 0.05 on the same sets, which
  should sit near 0.80 if the interpolation put the sets at its 80%-power point.

**The run.** Two pilots on Vanda first. The first (`1599670`, two sets; `1599671`, one tree set)
failed in Phase 5's period reading: `schedule_stats` kept Phase 5's triples one array a
registered window, so an event of several windows gave the block statistic more rows than
events. The smoke run and the tests had used single-window events only. Fixed in `c9f7aea` with
a test on three multi-window events that fails on the old code. The second floors pilot
(`1599750`) ran clean, about 37 CPU-minutes a set. The full stage (`1599822`, one whole node):
exit 0, 200 records, 133 core-hours, two hours' wall time, peak 111 GB over 72 processes.

**Checks.**
- The composition on Vanda and the one on the workstation from the copied records are byte-
  identical (SHA-256 `942ca036…`).
- Records and the composition: `results/study1_period_tree_2026-11-21/vanda/floors/`; the
  pilot's two sets and their composition in `…/vanda/floors_pilot/`.

**Result.**

| reading | period floor (stage 2a) | central floor (§9.2) |
|---|---|---|
| Test A, MMD² | 6.843e-6 | 2.587e-4 |
| Test C, AUC | 0.5358 | 0.540 |
| Phase 5, block statistic | 1.9375e-3 | 2.239e-3 |

At 0.825× the claimed total the period rule rejects 166 of 200 sets (0.83, Wilson 0.77–0.88),
consistent with the 0.80 the point was chosen for. The central rule rejects 18 (0.09, Wilson
0.06–0.14), and its statistic's median is −6.5e-6.

**What it says.**
- **The period Test A floor is 38 times below the central one.** An effect spread over the
  registered periods dilutes the per-tile statistic by the tiles' number, so a floor set for the
  central window would refuse every period-carried rejection, as stage 1 found.
- **Test C's and Phase 5's period floors sit close to the central ones.** Both statistics are
  normalised (an AUC; a block statistic on standardised triples), so the dilution does not carry
  into them.
- **The floors went into stage 2b's plan unchanged** (`results/study1_period_tree_2026-11-21/
  plan_tree.json`, md5 `ca1467fe…`, 2,000 sets, the first 400 holding all five cells). Stage 2b
  is recorded in its own entry when it has run.
- **The pilots earned their cost.** Both first pilots failed on the one defect, in their first
  40 minutes, before any full run; the second tree pilot (`1599751`) exercises stage 2b's whole
  path on the fixed code before its 2,000 sets are submitted.

## 2026-11-22 — the registered-period rule's stage 2b: through the whole tree the combination holds its level, gives a positive verdict on 71% of effects spread over the registered periods against the central rule's 1%, and fails both of its other lines

**Why.** Stage 2 reads the confirmatory tree with Test A decided by the central rule and the
period rule together, every set read twice on the same draws: by the central rule alone, and by
the combination (the owner's decisions of 2026-11-21). Stage 2a fixed each period reading's floor
(2026-11-21 entry); this is stage 2b, the tree itself.

**The design, fixed in the driver before any replicate** (`scripts/study1_period_tree.py`,
`16f2178`, fixed `c9f7aea`; job file `cd0420f`; floors from stage 2a, plan md5 `ca1467fe…`):

- *Readings.* As stage 2a's entry states them. Test D moves the central window and every event and
  shadow tile by §6.4's four smallest perturbations and reads the combined p at each; the gate and
  §7.6's locus read the rule that carried the rejection; Phase 5 and Test C are each read by both
  rules and combined by min-p ×2. A set's verdict is positive when it is a strong rejection or a
  suggestive confirmation.
- *Sets.* 2,000 under no effect; 400 each of `spread_1` and `spread_2` (an effect spread over the
  registered periods at the claimed total and twice it), `window_1` (in the central window) and
  `hour_1` (over an hour), the effect cells sharing the first 400 sets' baselines and shadows. Seed
  2026112101.
- *Lines.* (1) Level: the combination's positive-verdict rate under no effect passes an exact
  binomial upper-tail test at 0.01 against 0.05. (2) Spread: the combination is positive on
  ≥ 0.80 of `spread_1`. (3) Window: of `window_1`'s sets, at most 0.05 are positive under the
  central rule alone and not under the combination.

**The run.** A pilot set holding all five cells (`1599751`, 9.3 core-hours, 3.7 GB). Then six
whole-node packs, `1601491`–`1601496`, 2026-11-21 to 22: all exit 0, 2,000 records, about 4,870
core-hours, 14.7 to 15.3 hours' wall time each.

**Checks.**
- The composition on Vanda and the one on the workstation from the copied records are byte-
  identical (SHA-256 `e68997f7…`).
- Records and the composition: `results/study1_period_tree_2026-11-21/vanda/tree/`.

**Result: positive verdicts** (Wilson 95%).

| cell | sets | central rule alone | combination |
|---|---|---|---|
| null | 2,000 | 0.0010 (0.000–0.004) | 0.0015 (0.001–0.004) |
| spread_1 | 400 | 0.010 (0.004–0.025) | 0.7125 (0.666–0.755) |
| spread_2 | 400 | 0.070 (0.049–0.099) | 1.000 (0.990–1.000) |
| window_1 | 400 | 0.870 (0.833–0.899) | 0.810 (0.769–0.845) |
| hour_1 | 400 | 0.110 (0.083–0.144) | 0.1175 (0.090–0.153) |

Paired, set by set: on `window_1` the combination loses 24 of the central rule's positive
verdicts and gains none; on `spread_1` it gains 282 and loses 1; under no effect it gains 2 and
loses 1.

**The lines.**
1. *Level: held.* 3 of 2,000, upper tail 1.0.
2. *Spread: failed.* 285 of 400, 0.7125, against 0.80.
3. *Window: failed.* 24 of 400 lost, 0.060, against 0.05.

**The diagnosis, made after the lines were read and before anything moves.**
- **The window loss is the doubling, reached through Test D.** 21 of the 24 lost sets hold Test D
  under the central rule and fail it under the combination, 14 of them strong rejections under the
  central rule at p 0.0001 to 0.0035. At each perturbation the combination doubles the better of
  the two p's, so a perturbation the central rule passes with p between 0.025 and 0.05 fails once
  doubled. The duration ×0.75 and ×1.25 perturbations are the failing ones in 15 of the 21. In all,
  29 `window_1` sets fail Test D only through the doubling.
- **The spread shortfall is mostly the period rule's own.** Of the 115 sets not positive: 69
  fragile under Test D, 22 not rejecting at Test A, 24 left in marginal zones. Of the 69, 28 fail
  only through the doubling, and the other 41 because the period rule itself loses p < 0.05 at a
  perturbation, most often when every tile is shortened (duration ×0.75 is the worst perturbation
  in 47 of the 69). The marginal zones are about the share the floor rule implies: the floor is
  the median statistic at 0.825× the claimed total, and at the claimed total the period statistic's
  median is 1.40× the floor, so some sets fall under it by construction (65 of the 378 that
  reject).
- **For scale: the central rule on its own home ground loses about as much.** On `window_1`,
  where the effect sits in its window, the central rule alone is positive in 0.870, not 1.

**A pointer, post hoc, on these same records.** Read with Test D taking the carrying rule's own p
at each perturbation, no doubling, the combination would be positive on 0.7475 of `spread_1`
(0.703–0.788), on 0.8575 of `window_1` (5 lost), and on 0.0025 under no effect. So that reading
would bring the window loss under its line and leave the spread line failed. It was chosen after
seeing the answer, so it is a pointer to a decision and not a measurement of it: a reading taken
up would be measured on fresh sets before anything rests on it.

**What it says.**
- **The combination is still most of what it was built for.** An effect spread over the
  registered periods at the claimed total gets a positive verdict in 71% of sets against the
  central window's 1%, and at twice that total in all of them against 7%.
- **The lines fixed before the run are not met**, and by the margins above. Neither failure is a
  defect found in the code: each conjunct reads as the owner's decisions say.

**What this does not establish.** The archive; a structured background (stage 1 measured the
rule's level there, not the tree's); egg counts other than the calendar's model; any reading of
Test D or of the floors other than the one fixed.

**What follows.** Nothing is changed. Whether to adopt the rule as it stands with both failures
disclosed, to change how Test D reads the combination and measure that on fresh sets, or to leave
§5.3's central window alone, is the owner's.

## 2026-11-23 — stage 2b's records read again: no reading of the tree's conjuncts clears the spread line, and three quarters of Test A's null variance sits on coordinates a direction-free effect cannot reach

**Why.** After stage 2b missed its spread line (2026-11-22 entry) the owner asked, on 2026-11-23,
what else could raise the registered-period rule's power. Everything below was computed that day
to answer, after the lines had been read. Each reading was chosen knowing the result, so each is
a pointer to a decision and none is a measurement of one. They steered one thing: the owner's
instruction the same day to measure the parity reading of Test A on fresh sets before deciding
anything (`scripts/study1_parity_rule.py`, fixed before any replicate at `e580089`).

**The code.** `scripts/study1_period_tree_pointers.py`, four steps. `readings` and `levels` read
stage 2b's 2,000 records and draw nothing. `halves` and `push` draw windows of their own, 4,000 a
kind, 900 s and thirty eggs, by stage 2's generators (seeds 2026112301 and 2026112302, fixed in
the script before the windows were drawn). Workstation, 2026-11-23.

**1. The tree under other readings of its conjuncts** (`readings`; positive verdicts on stage
2b's own draws).

| reading | null, of 2,000 | `spread_1`, of 400 | `window_1`, of 400 | window sets lost |
|---|---|---|---|---|
| as run | 3 | 285 (0.7125) | 324 | 24 |
| Test D reads the carrying rule's own p, no doubling | 5 | 299 (0.7475) | 343 | 5 |
| the same, the period rule skipping duration ×0.75 | 7 | 316 (0.790) | 343 | 5 |
| the same, the period rule reading the two shifts only | 8 | 322 (0.805) | 343 | 5 |
| no Test D at all | 9 | 322 (0.805) | 368 | 5 |
| no floor on the period reading | 5 | 300 (0.750) | 324 | 24 |
| Test C's two readings not doubled | 4 | 290 (0.725) | 326 | 22 |
| no Test D, no period floor, Test C not doubled | 15 | 361 (0.9025) | 375 | 1 |
| the level shared 0.2 central, 0.8 period | 3 | 294, and 1 unknown | 263 | 86 |
| the same, Test D on the carrying rule's own p | 4 | 300, and 1 unknown | 333 | 15 |

A window set is lost when it is positive under the central rule alone and not under the reading.
An unknown set rejects under the reading and has no Test D value in the records. The second row
is the 2026-11-22 entry's pointer, recounted.

Where `spread_1`'s 400 sets sit, as run: 378 reject at the combination, 375 of them carried by
the period rule. Of the 375, 311 have the statistic above its floor. All four perturbations stay
under 0.05 in 306 on the combined p and in 332 on the period rule's own; duration ×0.75 alone in
320 and 337.

**2. The statistic level by level** (`levels`; the records hold each rule's level statistics at
c = 0.5). The *deflection* of a statistic is its mean under the effect, less its mean under no
effect, over its SD under no effect, each taken over sets.

| | level 1 | level 2 | level 3 | level 4 | level 5 | the sum |
|---|---|---|---|---|---|---|
| period rule on `spread_1`: deflection | 0.02 | 11.59 | 1.72 | 10.87 | 1.92 | 6.62 |
| its share of the sum's null variance | 0.255 | 0.177 | 0.352 | 0.142 | 0.074 | |
| central rule on `window_1`: deflection | 0.02 | 16.00 | 2.08 | 14.27 | 2.36 | 8.49 |
| its share of the sum's null variance | 0.241 | 0.151 | 0.390 | 0.135 | 0.083 | |

Over the grid of c the sum's deflection is 2.36, 6.62, 4.86, 3.39, 2.78 and 2.31 for the period
rule (c = 0.25 to 3) and 3.09, 8.49, 6.04, 4.18, 3.41 and 2.84 for the central rule. Read against
the null cell's own quantiles over its 2,000 sets, at 0.005 the period rule's sum rejects 0.718
of `spread_1` and its level 2 alone 0.955; the central rule's 0.873 and 0.993 of `window_1`. The
recorded permutation p's give 0.745 and 0.865 for the sums, so the null cell's quantiles read
close to each set's own permutation null.

**3. The two sign halves** (`halves`). The records do not hold the statistic by coordinate. For
the linear MMD² at c, the set-level deflection is proportional to μᵀWμ / √tr((ΣW)²), with μ a
window's mean shift, Σ its covariance under no effect and W the level weights; a mask on the
coordinates changes both, and its ratio to the unmasked value depends on neither the set's size
nor its weighting. μ and Σ were estimated from 4,000 null windows and 4,000 at four times ρ_w.

| coordinates | count | share of the signal | share of the null variance | deflection, over the whole's |
|---|---|---|---|---|
| level 1 | 4 | 0.001 | 0.099 | 0.00 |
| level 2 | 16 | 0.447 | 0.063 | 1.78 |
| level 3 | 64 | 0.094 | 0.142 | 0.25 |
| level 4 | 256 | 0.407 | 0.057 | 1.71 |
| level 5 | 1,024 | 0.051 | 0.028 | 0.31 |
| sign-flipping (odd) | 682 | −0.001 | 0.742 | 0.00 |
| sign-keeping (even) | 682 | 1.001 | 0.258 | 1.97 |

Over the grid of c the whole reads 0.35, 1.00, 0.77, 0.54, 0.44 and 0.37 of its value at 0.5, and
the even half 1.92, 1.97, 1.86, 1.86, 1.88 and 1.90.

*The check.* Step 2 holds ten of these ratios at the set level, from records this calculation
never read: each level alone over the sum is 0.00, 1.75, 0.26, 1.64 and 0.29, against 0.00, 1.78,
0.25, 1.71 and 0.31 here; each c over c = 0.5 is 0.36, 0.73, 0.51, 0.42 and 0.35, against 0.35,
0.77, 0.54, 0.44 and 0.37. The largest gap is 7%.

**4. A consistent push** (`push`; 4,000 windows of each of the null, four times ρ_w, and every
egg's mean raised so that the window's mean network z is four times Z₀). At one multiple the
push's deflection of the whole is 2.77 times the correlation's. All of it is on the odd half
(share 1.000), which alone has 1.19 times the whole's deflection. Its level shares are 0.435,
0.115, 0.341, 0.047 and 0.062; the 2026-09-18 verification's push at Z₀ recorded 0.431, 0.113,
0.342, 0.045 and 0.061 (`docs/phase6_diagnostics.md`). With step 2's set-level deflections for
the correlation, the whole's predicted deflection for a push is 23.5 times the multiple squared
for the central rule in its window and 18.3 for the period rule over the registered seconds.

**What it says.**
- **No reading of the tree's conjuncts clears the line with room.** With Test D removed
  altogether the rate is 0.805. Three conjuncts bind together: 22 sets miss Test A's doubled p,
  64 of the 375 period-carried rejections sit under the floor, and 43 lose a perturbation on the
  period rule's own p.
- **Duration ×0.75 is a quarter of the data removed.** §5.1's feature is a mean over 3-second
  sub-paths, so a shorter tile changes how many it averages and nothing else. For an effect near
  the rule's 80%-power point that perturbation is a second test at lower power.
- **The sum's noise is mostly on levels that carry little of this signal.** Levels 1 and 3 hold
  61% of the period statistic's null variance and about a tenth of the signal (step 3); level 2
  alone has 1.75 times the sum's deflection.
- **§7.6's identity places it exactly.** The coordinates that flip sign with the network z-series
  carry none of a direction-free effect's signal and 74% of the null variance. The other half
  alone has 1.97 times the whole's deflection, which is what an effect 1.40 times larger would
  give, and it is nearly indifferent to c.
- **c is not a lever.** 0.5 is the best of the grid for the whole statistic under both rules.
- **A push is all on the odd half**, so reading the two halves separately and doubling the
  smaller p costs a push the doubling against a gain of 1.19 in deflection.

**What this does not establish.**
- **Anything, as a measurement.** Every reading was chosen after the result. The counts in step 1
  are exact recounts of stage 2b's records; they are not what fresh sets would give.
- **The set level, for the halves.** Step 3 is a window-level calculation. It reproduces ten
  set-level ratios within 7%, and no set has been read by half.
- **The level under any of these readings**, beyond the null cell's counts in step 1.
- **Power against anything but generator (ii)**, whose correlation has no direction by
  construction, and the one push of step 4.

**What follows.** Nothing is amended and no cut moves. The parity reading is measured on fresh
sets: Test A alone first (`scripts/study1_parity_rule.py`, seed 2026112303, its four lines fixed
in the driver), its push cells at 0.4 and 0.45 of Z₀, where step 4 puts the whole's deflection at
3.8 and 3.7 and a deflection of 3.4 read 0.8 in step 2. The tree under the reading is a second
stage. Registered as R33 (`docs/simulation_assumptions_register.md`).

## 2026-11-23 (second entry) — Test A read by sign parity, on 1,000 fresh sets: the level holds and a direction-free effect on a plain background is found far more often, the gain is gone on the structured background, and the direction line fails

**Why.** The first entry of this date pointed at the sign-flipping half of §5.1's feature as where
Test A's noise sits, and the owner asked for the measurements before any decision. This is the
first: Test A alone, on both window rules, on fresh sets.

**The design, fixed in the driver before any replicate** (`scripts/study1_parity_rule.py`,
`e580089`; job file `bc6cfab`; seed 2026112303):

- *The reading.* Each rule's statistic is split into its sign-keeping (even) and sign-flipping
  (odd) halves, each read on the whole's own permutations. A rule's p is twice the smaller half's
  (the *pair*); the two rules are combined as stage 1 combined them. Recorded beside it on every
  set: the whole (Test A as registered), each half alone, and the two halves by Test B's
  standardised max-statistic.
- *Sets.* 600 plain, 30 eggs, on the 465-event calendar: no effect; an effect spread over the
  registered periods at 0.5, 0.625, 0.75 and 1 times the claimed total; one in §5.3's window at
  the same four multiples of ρ_w; the hour; and two cells of a consistent push, in the window at
  0.4 of Z₀ and spread at 0.45, sized by the first entry's step 4. 400 structured (stage 1's year
  terms and bursts at 1×): no effect, and the spread effect at 1.
- *Lines.* (1) Level: under the pair, each rule and the combination on `null`, and the period
  rule on `null_structured`, pass an exact binomial upper-tail test at 0.01 against 0.05. (2)
  Spread: the combination under the pair rejects ≥ 0.80 of `spread_1`. (3) Window: ≥ 0.95 of
  `window_1`. (4) Direction: on each push cell the pair is no more than 0.05 below the whole, for
  the rule the cell is built for and for the combination.

**The run.** A pre-flight on the workstation, one set a family on 32 of the calendar's schedules
(every event of more than one window, the two longest, four under 900 s). A pilot on Vanda
(`1611580`, one set a family: exit 0, a plain set 4,677 s, a structured one 2,023 s, 1.0 GB).
Then six whole-node packs, `1611819`–`1611824`, 2026-11-23: all exit 0, 1,000 records, 1,065
core-hours (825 plain, 240 structured), 2.5 to 4.2 hours' wall time. Packs 0, 2 and 4 held every
plain set of replicates 0 to 399 and ran longest: a stride of six over a table that alternates
two families keeps them apart, where the job file's comment said it mixed them.

**Checks.**
- The composition on Vanda and the one on the workstation from the copied records are
  byte-identical (SHA-256 `3afb9f39…`).
- The pilot's two sets equal the run's replicate 0 in every cell.
- The whole reading agrees with stage 1's on its own sets: the combination rejects 0.920 of
  `spread_1` here and 0.925 there, 0.972 and 0.970 of `window_1`.
- Records and the composition: `results/study1_parity_rule_2026-11-23/vanda/full/`.

**Result: the combination's rejection rate**, at 0.05 and at 0.005.

| cell | sets | whole, as registered | pair |
|---|---|---|---|
| null | 600 | 0.053 / 0.003 | 0.063 / 0.007 |
| spread_0.5 | 600 | 0.227 / 0.042 | 0.342 / 0.105 |
| spread_0.625 | 600 | 0.388 / 0.095 | 0.537 / 0.228 |
| spread_0.75 | 600 | 0.655 / 0.250 | 0.803 / 0.497 |
| spread_1 | 600 | 0.920 / 0.658 | 0.980 / 0.847 |
| window_0.5 | 600 | 0.307 / 0.065 | 0.425 / 0.153 |
| window_0.625 | 600 | 0.527 / 0.162 | 0.687 / 0.367 |
| window_0.75 | 600 | 0.757 / 0.387 | 0.868 / 0.605 |
| window_1 | 600 | 0.972 / 0.803 | 0.990 / 0.945 |
| hour_1 | 600 | 0.452 / 0.117 | 0.603 / 0.268 |
| push_window | 600 | 0.560 / 0.278 | 0.497 / 0.237 |
| push_spread | 600 | 0.667 / 0.347 | 0.607 / 0.298 |
| null_structured | 400 | 0.105 / 0.020 | 0.138 / 0.035 |
| spread_1_structured | 400 | 0.790 / 0.482 | 0.777 / 0.475 |

**Each rule on the cells built for it**, at 0.05.

| rule, cell | whole | even half | odd half | pair |
|---|---|---|---|---|
| period, null | 0.050 | 0.050 | 0.045 | 0.060 |
| period, null_structured | 0.043 | 0.048 | 0.050 | 0.040 |
| period, spread_0.75 | 0.757 | 0.922 | 0.043 | 0.868 |
| period, spread_1 | 0.960 | 0.997 | 0.065 | 0.990 |
| period, spread_1_structured | 0.840 | 0.873 | 0.062 | 0.805 |
| period, push_spread | 0.728 | 0.068 | 0.773 | 0.692 |
| central, null | 0.053 | 0.055 | 0.045 | 0.060 |
| central, null_structured | 0.155 | 0.195 | 0.048 | 0.172 |
| central, window_0.75 | 0.847 | 0.950 | 0.065 | 0.915 |
| central, window_1 | 0.990 | 0.997 | 0.057 | 0.995 |
| central, push_window | 0.678 | 0.048 | 0.710 | 0.620 |

The multiple at which a reading reaches 0.80, by §6.8.7's interpolation: the period rule on the
spread cells at 0.797 as registered, 0.708 under the pair and 0.657 on the even half alone; the
central rule on the window cells at 0.717, 0.661 and 0.587; the combination at 0.878 and 0.748 on
the spread cells and 0.795 and 0.700 on the window cells. The two halves read by the
max-statistic are within 0.012 of the pair in every cell, at every level read.

**The lines.**
1. *Level: held.* Under the pair the central rule rejects 36 of 600 on `null` (upper tail 0.152),
   the period rule 36 (0.152), the combination 38 (0.084); the period rule 16 of 400 on
   `null_structured` (0.850).
2. *Spread: held.* 588 of 600, 0.980 (Wilson 0.965–0.989).
3. *Window: held.* 594 of 600, 0.990 (0.978–0.995).
4. *Direction: failed.* The pair is below the whole by 0.058 for the central rule on
   `push_window` and by 0.063 for the combination there; by 0.037 for the period rule on
   `push_spread`, which is inside the line, and by 0.060 for the combination. 0.05 was allowed.

**Read after the lines**, from the same records and chosen knowing the result.
- **The halves at the set level.** On the plain null the even half holds 0.30 of the period
  statistic's variance and the odd half 0.75 (0.32 and 0.66 for the central rule). On `spread_1`
  the period rule's whole has a deflection of 6.78 and its even half 12.29, a ratio of 1.81; the
  central rule's on `window_1` are 7.78 and 13.77, 1.77. The first entry's window-level
  calculation gave 1.97.
- **Why the gain is smaller than that ratio.** Under the effect the statistic's spread is the
  signal's own and the reading does not touch it: on `spread_1` the period statistic's SD is
  5.0e-6 for the whole and 4.7e-6 for the even half, against null SDs of 1.59e-6 and 0.87e-6. So
  halving the null SD moves the 80%-power point by a factor of 1.21 for the even half alone
  (0.797 to 0.657), and by 1.13 for the pair, where the deflection alone suggested 1.40.
- **Why the gain is gone on the structured background.** Year terms and bursts are variance
  structure, which has no direction, so all of it lands on the even half. The period statistic's
  even half has a null SD of 1.71e-6 there against 0.87e-6 on the plain background, and its odd
  half 1.30e-6 against 1.38e-6. The even half then holds 0.71 of the null variance, its
  deflection on the spread effect is 6.43 against the whole's 5.50, and the pair's doubling costs
  more than that buys: the period rule reads 0.805 under the pair against 0.840 as registered.
- **The central rule's excess on the structured null is the even half's.** It rejects 62 of 400
  as registered (§7.8-D2's exposure, known since stage 1), 78 on the even half, 19 on the odd
  half and 69 under the pair. The combination goes from 42 to 55: 18 sets gained and 5 lost
  (exact sign test, two-sided 0.011).
- **The plain null.** Each half's p is uniform for both rules (Kolmogorov–Smirnov p 0.47 to
  0.98) and the two halves are independent (Spearman +0.03 and +0.01). Of the rates looked at,
  one is out: the central rule's even half under 0.025 in 25 of 600 (upper tail 0.010).

**A pointer, post hoc, on these same records.** With the period rule read by the pair and the
central rule left as registered, the combination rejects 0.057 of `null` (upper tail 0.251) and
0.110 of `null_structured` (0.105 as registered), 0.980 of `spread_1` (0.847 at 0.005), 0.972 of
`window_1`, 0.562 of `push_window`, 0.603 of `push_spread` (0.667 as registered) and 0.772 of
`spread_1_structured` (0.790). It was chosen after seeing the answer: a pointer to a decision,
not a measurement of it.

**What it says.**
- **On a plain background the reading finds a direction-free effect far more often.** At the
  claimed total the combination's rate at §7.1's clean cut goes from 0.658 to 0.847 for a spread
  effect and from 0.803 to 0.945 for one in the window, and its 80%-power point moves from 0.878
  to 0.748 of the claimed spread total.
- **That gain needs a background with no variance structure of its own.** With the year terms and
  bursts at 1× there is none, and the pair is a point or two below the registered reading.
- **It sharpens the central rule's known exposure.** The pair concentrates the central rule's
  excess on the structured null, and the combination's false-rejection rate there rises from
  0.105 to 0.138.
- **A consistent push pays about six points** where the registered reading sits near 0.6 to 0.7,
  one point more than the line allowed. The odd half alone reads above the whole, as the first
  entry's 1.19 said; the doubling costs more than that.
- **The first entry overstated the size, twice over**: the deflection ratio is 1.8 at the set
  level, not 1.97, and a deflection ratio is not a power ratio when the statistic's spread under
  the effect is the signal's own.

**What this does not establish.** The tree under any reading. The archive: how much variance
structure it has decides which of these two backgrounds it is nearer, and nothing here measures
that. Structure at sizes other than 1×, or a variance that drifts between an event and its
shadows. A push whose sign differs by event.

**What follows.** Nothing is amended and no cut moves. Whether to go on to the tree, and under
which reading, is the owner's. Registered as R34.

## 2026-11-23 (third entry) — the parity tree's floors: each half's own floor at its own 80%-power point, 4.53e-6 for the sign-keeping half and 7.40e-6 for the sign-flipping one, where the period rule's pair rejects 0.775 and 0.750 of sets

**Why.** On 2026-11-23 the owner chose to run the tree with the period rule read by its pair,
the central rule as §5.3 registers it, Test D on the carrying rule's own p, and a structured
background in the run (option 2, after the second entry of this date). A period-carried rejection
is judged on the half that carried it, against that half's floor, and §9.2 sets a floor as the
median of a reading's statistic at its test's 80%-power point. Stage 2a measured the whole
statistic's floor (2026-11-21); each half needs its own. This is the run's first stage; the tree
is its second, and is recorded in its own entry when it has run.

**The design, fixed in the driver before any replicate** (`scripts/study1_parity_tree.py`,
`6ec047a`; job file `ec41dbd`; seed 2026112304):

- *Where the floors are read.* The sign-keeping half on an effect spread over the registered
  periods at 0.708 of the claimed total, where the period rule's pair crossed 0.80 on the parity
  run's spread cells (second entry). The sign-flipping half on a consistent push spread over the
  registered seconds at 0.493 of Z₀: the parity run's push cell read 0.692 at 0.45 of Z₀, which
  its spread cells reach at 0.646, so 0.45 · 0.708 / 0.646.
- *The floors.* Over 200 sets, each holding both cells: the median of the even half's statistic
  on the spread cell and of the odd half's on the push cell, and of the period Test C's AUC and
  Phase 5's block statistic on the spread cell.
- *A check on the points.* Stated before the composition was read, though not in the driver: at
  each point the pair's rejection rate at 0.05 should have a 95% Wilson interval containing 0.80.

**The run.** A pre-flight on the workstation on 20 of the calendar's schedules (every event of
more than one window, the shortest and the longest), effects at six times their size and B = 199,
ran a floors set and a tree set of each family through Test D and both gates; with B = 199 it
checks the paths, not the verdicts. A pilot on Vanda (`1615783`: one set, 3,039 s on two cores,
2.8 GB). Then three whole-node packs, `1615941`–`1615943`, 2026-11-23: all exit 0, 200 records,
184 core-hours, 57 minutes' wall time, peak 2.79 GB.

**Checks.**
- The composition on Vanda and the one on the workstation from the copied records are byte-
  identical (SHA-256 `e5589581…`).
- The pilot's set equals the run's set 0 in every cell.
- Records and the composition: `results/study1_parity_tree_2026-11-23/vanda/floors/`.

**Result.**

| reading | floor | stage 2a's, the whole statistic at 0.825× | the central rule's (§9.2) |
|---|---|---|---|
| Test A, sign-keeping half, spread at 0.708× | 4.528e-6 | 6.843e-6 | 2.587e-4 |
| Test A, sign-flipping half, push at 0.493 Z₀ | 7.403e-6 | | |
| Test C, AUC, spread | 0.5241 | 0.5358 | 0.540 |
| Phase 5, block statistic, spread | 1.437e-3 | 1.9375e-3 | 2.239e-3 |

At its point the pair rejects 155 of 200 spread sets (0.775, Wilson 0.712–0.827) and 150 of 200
push sets (0.750, 0.686–0.805). The carrying half is the sign-keeping one in 194 of the 200
spread sets and the sign-flipping one in 194 of the 200 push sets.

**What it says.**
- **Both points pass the check.** The push point reads 0.750, 1.8 standard errors under 0.80, so
  its floor is the median a little below its 80% point and, if anything, low.
- **Each half carries the effect it was built for,** in 97% of sets.

**What follows.** The tree's plan is written from this composition
(`results/study1_parity_tree_2026-11-23/plan_tree.json`, md5 `ed1bb0ad…`, 2,000 sets). Its pilot
`1616151`, one set of each family, is running; the seven packs, `1616152`–`1616158`, wait on the
pilot and start only if it exits cleanly. Registered as R35.

## 2026-11-25 — the tree with the period rule read by its sign halves, on 2,000 fresh sets: all four lines hold, an effect spread over the registered periods gets a positive verdict in 87% of sets where stage 2b's reading gives 69%, and on the structured background no reading reaches half

**Why.** On 2026-11-23 the owner chose option 2 (after that date's second entry): the tree with
the period rule read by its pair, the central rule as §5.3 registers it, Test D on the carrying
rule's own p, and a structured background in the run. The third entry of that date measured each
half's floor. This is the tree.

**The design, fixed in the driver before any replicate** (`scripts/study1_parity_tree.py`,
`6ec047a`; job file `ec41dbd`; seed 2026112304; plan from the floors' composition, md5
`ed1bb0ad…`). The candidate reading, the four readings of every set (`central`, `stage2b`,
`whole_d`, `candidate`), the cells and the lines are as the driver's docstring states them:

- *Sets.* `plain`: 1,200 under no effect; the first 400 also hold `spread_1`, `window_1`, `hour_1`
  (stage 2's cells, at the claimed size) and `push_spread` (a consistent push spread over the
  registered seconds at 0.45 of Z₀). `structured`: 800 under no effect; the first 400 also hold
  `spread_1_structured`. The structured background is year terms and bursts at 1× (R34).
- *Lines, read on the candidate.* (1) Level: its positive-verdict rate on `null` and on
  `null_structured` each pass an exact binomial upper-tail test at 0.01 against 0.05. (2) Spread:
  positive on at least 0.80 of `spread_1`. (3) Window: of `window_1`'s sets, at most 0.05 are
  positive under the central rule alone and not under the candidate. (4) Direction: on
  `push_spread`, no more than 0.05 of the sets below `whole_d`.

**The run.** A pilot of one set a family (`1616151`, two cores, 8 h 52 min, 3.6 GB a set). Then
seven whole-node packs, `1616152`–`1616158`, 2026-11-24 to 25, chained on the pilot's clean exit:
all exit 0, 2,000 records, 16.2 to 16.9 hours' wall time a pack (the seventh waited for
`batch_cpu`'s limit of six running jobs a user and started when the first of the six finished).
6,131 core-hours of process time (plain 4,005, structured 2,126) against the 6,400 estimated;
8,365 charged, since a whole node is billed until its slowest set ends. A set holding all five
plain cells took 8.9 hours on one core at the median and 13.9 at most; a structured one 5.2 and
8.4; a set under no effect alone 0.6. Peak 3.65 GB a set.

**Checks.**
- The composition on Vanda and the one on the workstation from the copied records are byte-
  identical (SHA-256 `0ca9b40a…`).
- The pilot's two sets equal the run's set 0 of each family in every cell (timings aside).
- Records and the composition: `results/study1_parity_tree_2026-11-23/vanda/tree/`.

**Result: positive verdicts** (Wilson 95%).

| cell | sets | central rule alone | `stage2b` | `whole_d` | candidate |
|---|---|---|---|---|---|
| null | 1,200 | 0.0008 (0.000–0.005) | 0.0017 (0.000–0.006) | 0.0025 (0.001–0.007) | 0.0017 (0.000–0.006) |
| spread_1 | 400 | 0.0075 (0.003–0.022) | 0.690 (0.643–0.733) | 0.7625 (0.718–0.802) | 0.870 (0.833–0.899) |
| window_1 | 400 | 0.8825 (0.847–0.910) | 0.7925 (0.750–0.829) | 0.875 (0.839–0.904) | 0.875 (0.839–0.904) |
| hour_1 | 400 | 0.095 (0.070–0.128) | 0.090 (0.066–0.122) | 0.125 (0.096–0.161) | 0.130 (0.101–0.167) |
| push_spread | 400 | 0.0025 (0.000–0.014) | 0.325 (0.281–0.372) | 0.3775 (0.331–0.426) | 0.340 (0.295–0.388) |
| null_structured | 800 | 0.0163 (0.010–0.028) | 0.0125 (0.007–0.023) | 0.0213 (0.013–0.034) | 0.0188 (0.011–0.031) |
| spread_1_structured | 400 | 0.0525 (0.035–0.079) | 0.4475 (0.400–0.496) | 0.4825 (0.434–0.531) | 0.465 (0.417–0.514) |

Paired, set by set, the candidate against `whole_d`: on `spread_1` it gains 44 positive verdicts
and loses 1; on `window_1` the two agree on every set; on `push_spread` it loses 17 and gains 2;
on `spread_1_structured` it loses 8 and gains 1; under no effect it loses 1 (plain) and 2
(structured) and gains none. Against `stage2b` on `spread_1`: 74 gained, 2 lost.

**The lines.**
1. *Level: held.* 2 of 1,200 on `null` (upper tail 1.0); 15 of 800 on `null_structured`, 0.019
   (upper tail 1.0).
2. *Spread: held.* 348 of 400, 0.870 (0.833–0.899), against 0.80.
3. *Window: held.* 3 of 400 lost against the central rule alone, none gained: 0.0075, against
   0.05.
4. *Direction: held.* 0.340 against `whole_d`'s 0.3775, 0.0375 below, against 0.05.

**Read after the lines**, from the same records and chosen knowing the result.
- **Where the spread gain comes from.** `stage2b` → `whole_d` is Test D read on the carrying
  rule's own p (0.690 → 0.7625; stage 2b's post hoc pointer said 0.7475 on its own sets);
  `whole_d` → candidate is the pair (0.7625 → 0.870). `stage2b` on these fresh sets, 0.690,
  repeats stage 2b's 0.7125 within its interval.
- **What the candidate still misses on `spread_1`** (52 sets): 7 where Test A's combined p is not
  under 0.05; 33 where it sits between 0.005 and 0.05 (§7.1's marginal zone), 9 of them failing
  Test D too; 12 rejected cleanly and lost at a Test D perturbation. No rejection fell under its
  half's floor. Under `stage2b` the same count was 124: 28, 64 and 32.
- **Which half carries.** On `spread_1` the period rule carries 396 of 400 sets, the sign-keeping
  half 395 of them; on `push_spread` it carries 355, the sign-flipping half 343. Under no effect
  the period rule carries 506 of 1,200 sets, the halves 240 and 266.
- **The structured background caps every reading near half.** On `spread_1_structured` 99 of 400
  sets do not reach 0.05 at Test A under any reading, and 103 to 111 more sit in the marginal zone.
  The tree's other conjuncts are not what fails there. The candidate is a little below `whole_d`
  (8 lost, 1 gained; exact sign test, two-sided, 0.039), as the parity run's second entry
  predicted: the variance structure lands on the sign-keeping half and the pair's doubling costs
  more than the half buys.
- **The structured null at Test A.** At 0.05, Test A rejects 0.146 of `null_structured` under the
  central rule alone and 0.117 under the candidate (§7.8-D2's exposure, known since stage 1);
  the positive-verdict rates stay between 0.0125 and 0.0213, held by the clean cut, Test D and the
  gate.
- **The direction cost** is 15 sets net in 400 on the push, where the line allowed 20 (exact sign
  test on 17 against 2, two-sided, 0.0007: real, and inside the line).

**What it says.**
- **The candidate passes every line fixed before the run.** On a plain background an effect
  spread over the registered periods at the claimed total gets a positive verdict in 87% of sets,
  against 69% under stage 2b's reading on the same draws and under 1% for the central window
  alone. It gives up 3 in 400 of the central rule's in-window verdicts, and holds its level on
  both backgrounds.
- **The gain is a plain-background gain.** With year terms and bursts at 1× no reading of the
  tree reaches 0.5 on the spread effect, and the candidate sits 0.0175 below the whole there.
  Which background the archive is nearer is not measured here.
- **Reading by halves costs a consistent push about four points**, inside the line.

**What this does not establish.** The archive, and how much variance structure it has. Effect
sizes other than the claimed one (one point a shape). Structure at sizes other than 1×, or a
variance that drifts between an event and its shadows. A push whose sign differs by event. Egg
counts other than the calendar's model. Anything about §9's choice of c or §6.8.7, which this run
leaves as they are.

**What follows.** Nothing is amended and no cut moves. Whether Phase 3 adopts the registered-
period rule under this reading, by a dated amendment to the sections the driver reads, is the
owner's; so is how the structured-background result is reported if it is. Registered as R35.

## 2026-11-25 (second entry) — the period rule's shadow weeks on the registered calendar: within six weeks either side, 464 of 465 events admit five whole shadow schedules, and the one that does not recurs weekly

**Why.** Amendment 2026-11-25 left open which five weeks an event's shadows use on the archive and what admits one (its item (a)). It quoted the stage 1 driver's count, five shadows fitting 89% of events and two 99%, made while that driver was designed and never recorded. This counts, from the calendar and the archive's list of files alone, how many weeks each event admits under the rule then put to the owner, and under two others.

**What was read.** The pinned main-set calendar (sha256 `6fac79fc…`: 465 accepted events in 520 windows, and the 3 its calendar step rejected, whose windows are registered time too) and the main set's days the archive does not hold (27 with no file, and 2014-01-01, served at 46 bytes; `docs/phase1_diagnostics.md` 2026-11-07). No archive file was opened and no trial value read.

**The rule counted.** A week k in ±1 to ±6 is admissible if every tile of the event's schedule moved by k weeks lies in the main set, overlaps no registered window of any of the 468 events, and touches no day the archive lacks. An event's shadows are its five admissible weeks nearest it, the earlier first at equal distance. Script `scripts/study1_shadow_weeks.py`, tests `tests/controls/runners/test_shadow_weeks.py` (14; 13 faults planted in a scratch copy, all caught). Its tiles agree, event by event, with the counts in the parity tree's plan (`results/study1_parity_tree_2026-11-23/plan_tree.json`, 23,291 in all), checked once outside the script.

**Result.**

| rule | events with five shadows | tiles of the events without |
|---|---|---|
| the five nearest admissible within six weeks | 464 of 465 | 56 of 23,291 |
| a fixed five: −1, +1, −2, +2, −3 | 319 | 10,636 |
| weeks within three either side only | 437 | 4,413 |

Under the first rule 180 events admit all twelve weeks, 170 eleven, 73 ten, 20 nine, 8 eight, 7 seven, 2 six and 4 exactly five. The one with none is #223: 14 one-hour windows on seven consecutive Saturdays, 29 July to 9 September 2006, so every shift within six weeks lands on its own registered time.

**What it says.**
- **The calendar leaves almost no shortfall to decide.** With twelve candidate weeks, nearest first, every event but one has its five.
- **A fixed set would cost a third of the events**, 146 of them.
- **The stage 1 driver's figure does not reproduce** under any rule tried: 319, 437 and 464 of 465 against its 89%. Its docstring keeps the figure, since the driver is pinned to its run; this entry is the record.

**What this does not establish.** Which tiles fail §4.2's null bar or lack a complete sub-path on the archive: that needs the data. Power or level under the rule: the measurements drew every shadow whole, as the calendar now gives every event but one.

**What follows.** The owner chose, on this count: the five nearest admissible weeks; a failing tile's position taken out of its whole block; #223 read by the central rule alone. Amended the same day (`docs/amendments.md` 2026-11-25, second entry).

## 2026-11-25 (third entry) — the period rule under Test D's perturbations on the registered calendar: moved shadow tiles reach registered time at no more than 27 of 23,235 positions at the four perturbations that decide, and refusing every moved event tile that touches another event's time would cost about 3,100

**Why.** Amendment 2026-11-25 left open what admits a moved tile under Test D (its item (b)). Under each of §6.4's perturbations every tile of a block, the event's and its five shadows', moves the same way. This counts, from the calendar and the archive's list of files, how many block positions three candidate rules would drop.

**What was read.** As the second entry: the pinned calendar and the main set's missing days, with each event's shadows by the adopted rule, so 464 events and 23,235 positions. No trial value.

**The rules counted.** A position is kept at a perturbation if every moved tile of its block lies in the main set and on days the archive holds (A); if also no moved shadow tile overlaps registered time (B); and if also the moved event tile overlaps no other event's registered time (C). A start shift moves a tile; a duration change rescales it about its centre by §6.4's whole-second rule, which a test checks against `Window`'s. `scripts/study1_shadow_weeks.py --perturbations`; 22 tests, and 22 faults planted in a scratch copy, all caught. Counts in `results/study1_shadow_weeks_2026-11-25/counts_test_d.json`.

**Result: positions dropped, of 23,235.**

| perturbation | A | B | C |
|---|---|---|---|
| start −60 s | 216 | 230 | 3,152 |
| start +60 s | 220 | 233 | 3,143 |
| duration ×0.75 | 216 | 216 | 3,118 |
| duration ×1.25 | 220 | 247 | 3,178 |
| the other eight | 212 to 224 | 216 to 252 | 3,118 to 3,178 |

**What it says.**
- **Rule A's 216 are not the perturbations'.** They are the event tiles that already lie on days the archive lacks, those of events 387, 388, 473 and 474 (216 tiles unperturbed), which §4.2's null bar drops at every reading. A perturbation adds at most 8.
- **Rule B costs at most 27 positions beyond A at the four that decide**: 14, 13, 0 and 27.
- **Rule C is not about the perturbations.** Unperturbed, 2,994 event tiles of 45 events already overlap another event's registered time, since registered events overlap one another (473 and 474, a mean and a variance registration of one New Year, share their window). C would drop them at every perturbation.
- Under A and B two events keep no position at the four that decide, 387 and 388, whose windows hold no trial.

**What this does not establish.** Which moved tiles fail §4.2's null bar or lack a complete sub-path: that needs the data. Test D's rates under the rule: the tree moved every tile, and the rule keeps at most 27 fewer positions at the four that decide.

**What follows.** The owner chose rule B with the data rules, and, for item (c), the permutation shift as the period reading's interval. Amended the same day (`docs/amendments.md` 2026-11-25, third entry).

## 2026-12-04 — §7.8's supplementaries' post-lock run priced: A1's lagged nulls cost about three times Phase 5's standardised triple a window, 7 to 22 core-hours on the main set; A2's scan is 0.15 s a window; the run is about 53 to 69 core-hours, Phase 3's prepare most of it

**Status of analysis at time of measurement:** none on the archive. Synthetic windows only; no archive file read. **This entry measures; it moves no registered value.** It sizes the job `scripts/hpc/supplementaries/study1_supplementaries_run.pbs` (`gcpsig.supervised.supplementaries_run`, registry `s1-section-7-8-supplementaries`).

**What was run.** At the worktree's tree on 2026-12-04 (the driver uncommitted), on the workstation, one thread (OMP, OpenBLAS and MKL at 1), seed 2026120401 fixed before any draw: binomial 900-second windows with every second valid, at 10, 30, 65, 100 and 138 eggs, three windows each, the median taken. Each window was read by A1's construction, `gcpsig.network.lagged.lag_augmented_triple` at §6.7's 1,000 null draws; by Phase 5's `gcpsig.network.phase5.standardised_triple` as a yardstick; and by A2's `gcpsig.supervised.supplementary.sub_window_profile` at c = 0.5. The workstation was shared with other sessions' suites: Phase 5's triple read 1.69 s at 65 eggs against the 1.25 s recorded on 2026-11-27 (`docs/phase5_diagnostics.md`, second entry), so these are about 1.35 times an idle core's.

| eggs | A1 lagged triple | Phase 5 standardised triple | A2 profile |
|---|---|---|---|
| 10 | 1.01 s | 0.28 s | 0.151 s |
| 30 | 2.11 s | 0.67 s | 0.142 s |
| 65 | 4.96 s | 1.69 s | 0.149 s |
| 100 | 10.78 s | 3.36 s | 0.130 s |
| 138 | 15.64 s | 4.39 s | 0.124 s |

The two prepare steps were timed on the 14-event pseudo-archive of `tests/network/test_phase5_run.py` (four eggs, six weeks): `prepare_phase3` 134 s, `prepare_phase5` 2.1 s. They are priced at archive scale from their own jobs, not from this.

**The run on the main set.** 465 events with ten matched baselines each, so 5,115 central windows for A1 (Phase 5's) and 5,115 for A2 (Test A's at T = 900).
- **A1:** 5,115 × 4.96 s ≈ 7.0 core-hours at 65 eggs a window, 22.2 at 138 (every egg with a host period open, the bracket's top). About 3.0 to 3.6 times Phase 5's triple, as its 1,000 draws each search nine lags.
- **A2:** 5,115 × 0.15 s ≈ 13 minutes, flat in the egg count (it reads the network Z series).
- **Phase 3's prepare** (the five contrasts, the period blocks, the index): about 36 h single-threaded as the Phase-3 job prices it (2026-11-14), about 39.7 h with the 2015 fold's 7% and the period tiles' 1.2 h.
- **Phase 5's prepare:** the matcher's 50 s a window over 465 events, about 6.5 h.
- **Window builds** for A1 and A2 (10,230 windows read from the archive) are not measured at archive scale and are not in the total.

So about 53 core-hours at 65 eggs and about 69 at 138, single-threaded; the job's walltime is 168 h. Memory: A1's and A2's windows are each held whole, about 0.3 MB a window at 65 eggs (1.5 GB) and 0.6 MB at 138 (3.2 GB), beside Phase 3's prepared features; the job's 32 GB is a placeholder to replace from a first run's peak.

**What this does not establish.** The window builds' cost; the archive's own egg counts window by window; whether any main-set window makes A1's construction refuse (an egg with no valid second on a lag-shifted span), which the driver records as A1 not run rather than leaving the window out.

**What follows.** The job file exists beside the Phase-3 and Phase-5 jobs, guarded as they are (`PRECOMMIT_SHA` unset, so it refuses to run). Nothing was submitted.

## 2026-12-05 — §7.8-A1 on both window sets, priced from two recorded measurements: about 135 to 340 workstation core-hours, the period tiles nearly all of it; the owner chose both

**Status of analysis at time of measurement:** none on the archive. **Nothing was run for this entry.** It combines two recorded measurements and moves no registered value. It priced the fork `gcpsig.supervised.supplementaries_run.A1_WINDOWS` (registry `s1-section-7-8-supplementaries`), and the owner decided the fork on it the same day (`docs/preregistration_design_notes.md` 2026-12-05). A1 reads Phase 5's central windows always. When Phase 5's period reading carries, it also reads Phase 5's period tiles against their shadow schedules.

**The two inputs.**
- **A1's lagged triple against Phase 5's standardised triple, window for window** (this file, 2026-12-04): 2.9 to 3.6 times, by egg count (3.61 at 10 eggs, 3.15 at 30, 2.93 at 65, 3.21 at 100, 3.56 at 138). Both were timed on one loaded workstation in one session, so the load factor of about 1.35 cancels in the ratio.
- **Phase 5's standardised triple summed over the main set's calendar and rosters** (`docs/phase5_diagnostics.md` 2026-11-27, second entry):
  - 1.7 to 3.4 workstation core-hours on the 5,115 central windows;
  - 44.9 to 91.2 on the period reading's tiles: 23,291 event tiles, each in six schedules, so 139,746 tiles, about 27 times the central windows.

  The range runs from the `main_thinned` rosters (at most 65 eggs a year) to `main_upper` (every egg with a host period open, up to 138). Every tile is counted, which is an upper bound on the kept positions.

**The price (workstation core-hours, one core).**

| A1 on | Phase 5's triple | times A1's ratio | A1 |
|---|---|---|---|
| the central windows (in the run as built) | 1.7 to 3.4 | 2.9 to 3.6 | about 5 to 12 |
| the period tiles and their shadows (the addition) | 44.9 to 91.2 | 2.9 to 3.6 | about 130 to 330 |
| both | | | about 135 to 340 |

On Vanda this is about 1.4 times these figures, the factor `docs/phase5_diagnostics.md` 2026-11-27 (second entry) applies to the same load: about 190 to 480 core-hours, more if charged by pack. The supplementaries' run was priced at 53 to 69 workstation core-hours (2026-12-04), most of it Phase 3's prepare. A1 on both multiplies it by about three to six.

*(Added at the build's review the same day.)* The central row, about 5 to 12 core-hours, is below 2026-12-04's 7 to 22 for the same 5,115 windows. The two place the windows' egg counts differently. 2026-12-04 puts every window at 65 or at 138 eggs, timed on a loaded workstation. `docs/phase5_diagnostics.md` 2026-11-27 (second entry), which this entry scales, sums over each window's own roster. The supplementaries' job header keeps 2026-12-04's figure, the larger.

**What this does not establish.**
- **The period half's cost is the worst case.** It runs only when Phase 5's period reading carries, and the kept positions on the archive are fewer than every tile.
- **Reading the 139,746 tiles from the archive is not priced.** Phase 3's prepare builds the period tiles in about 1.2 hours (2026-12-04), so it is likely small.
- **What the build owes at this size.**
  - The run is single-threaded with a 168-hour walltime. 130 to 330 core-hours is 5.5 to 14 days on one core, so the period half is split into tasks.
  - The driver holds each window whole, about 0.3 to 0.6 MB a window. Over every tile that is 42 to 84 GB, so the period half streams its tiles.
  - How an event's tiles against its shadows become one reading follows Phase 5's period reading. It is unbuilt.
- **No synthetic check of the period half's behaviour under the null is priced.** The protocol owes none for an exploratory supplementary.

## 2026-12-06 — §4.5's matcher reads only a window's own packed bytes: identical on 84 windows at the main set's scale, 6.4 times faster a candidate at T = 900, not the 15 times expected; 2026-11-14's 2 ms a candidate does not reproduce

**Status of analysis at time of measurement:** none on the archive. Synthetic indexes only; no archive file read. **This entry measures; it moves no registered value.** It records the speed-up of `gcpsig.eventset.index.DayCells.valid` (commit `3648fb9e`; `docs/optimization_ledger.md` row 24), which the owner approved on 2026-12-06 to re-price §9.5 (`docs/preregistration_design_notes.md` 2026-12-06, fourth entry, item 7).

**Why.** §9.5's calibration of E was priced at about 104,000 core-hours at G = 4, almost all of it §4.5's matcher at 50 s a window. That price rests on this file's 2026-11-14 entry, 2.0–2.3 ms a candidate, and its option 2 was a per-day unpack cache.

**The profile first.** Run on the workstation (i7-9750H, idle, seed 2026120601), on a 120-day synthetic index of 65 eggs at 97% reporting, for one match at T = 900 with 1,573 candidates. Under cProfile the match took 0.83 s:
- the whole-day `np.unpackbits` in `DayCells.valid`: 0.50 s, about 0.32 ms a read;
- the window's reductions: 0.10 s;
- `ArchiveIndex.window`'s own loop: 0.06 s;
- `complete_subpaths`: 0.05 s;
- `Fraction` arithmetic: about 0.03 s.

So the unpack was the hot spot, at about three quarters of a candidate's cost. The 2026-11-14 entry's "saves about 100 core-hours" of 107 implied about 93%.

**What was built, and why not the cache.** Three forms, each byte-identical, were prototyped on that index (µs a candidate, best of three):

| T | whole-day unpack | per-day cache (4 days, read-only) | the window's bytes only |
|---|---|---|---|
| 60 | 399 | 74 | 64 |
| 900 | 447 | 119 | 111 |
| 3,600 | 586 | 245 | 256 |

The read of only the window's bytes is as fast as the cache. It holds no state that a caller could alias, needs no memory bound, and serves every caller of `ArchiveIndex.window`, not only the matcher. It is the form built. A fourth form, a `window()` working on packed bytes throughout (a popcount per egg and an OR-reduce across eggs), saved 0–4% more at T ≤ 900 and was not taken.

**The run.** Vanda job 1703658, on node IN-001 (Intel Xeon Gold 6438N), one core, free queue, at commit `3648fb9e`. The seed is 2026120620, `MEASUREMENT_SEED` in `scripts/study1_matcher_unpack_bench.py`, fixed before any replicate.
- **Before:** `gcpsig.eventset.index` as it stood at `03f9905e`, read from git by the job (`scripts/hpc/bench/study1_matcher_unpack_vanda.pbs`) and patched onto the classes.
- **After:** the commit.
- **The index:** every day of the main set, 2000-01-01 to 2015-12-31. Of its 5,844 days, 5,812 are held, with 25 to 65 eggs a day (median 62). Per-egg reporting runs from 95% to 100%, with egg gaps, network outages and missing days as the script states. It is 3.44 GB packed.
- **The windows:** each starts at a uniformly drawn second of the main set, so some sit near midnight and most sit off the byte grid. Its own interval is occupied, as a registered window's is.

**Identity.** Before and after were compared on 84 windows, field by field: every field of every `MatchedWindow`, the stream's state after the draw, and the occupancy left behind. All were equal. The windows:
- 48 in §4.5's plain match, 12 at each T, at τ_s = 3 for T = 60 and 900 and τ_s = 15 for T = 300 and 3,600;
- 8 with Phase 5's exact active-egg-set preference at T = 900, drawing 5 to 10 baselines;
- 8 under §7.8-D2's era match, on a calendar of four equal epochs;
- two contrasts of 10 windows at T = 900 and τ_s = 15, through `match_contrast` with the occupancy carried, one of them with the preference.

That is 2,113,991 candidate reads. A spy on `np.unpackbits` confirmed the switch on one probe window at T = 900: before, each of its 24,777 reads unpacked 10,800 bytes a row; after, 113 or 114. The cache prototype matched on its own 8 windows too.

**Cost.** Each window had 25,168 candidates. Times are single-threaded, with numpy's default dispatch, in µs a candidate:

| T | windows | before | after | ratio | a window, median, before → after |
|---|---|---|---|---|---|
| 60 | 12 | 334.6 | 31.2 | 10.7 | 8.45 s → 0.70 s |
| 300 | 12 | 352.0 | 42.0 | 8.4 | 8.88 s → 1.15 s |
| 900 | 12 | 385.3 | 59.9 | 6.4 | 9.73 s → 1.38 s |
| 3,600 | 12 | 569.7 | 161.9 | 3.5 | 14.25 s → 4.15 s |
| all 84 | | 371.8 | 64.3 | 5.8 | |

- The exact-set windows cost 63.1 µs a candidate after.
- The era windows read fewer candidates, so their 16.6 µs is counted against all candidates.
- The per-day cache took 13.37 s against 12.12 s on its 8 windows at T = 900, 10% slower.
- Peak resident memory was 3.59 GB, of which the index is 3.44 GB: the read adds none.
- The job took 18 min 21 s of wall time and 1,059 s of user time.

**Against the 15 times expected.** The saving is 6.4 times at the headline T = 900, falling from 10.7 at T = 60 to 3.5 at T = 3,600. It is not about 15 times, because a candidate's read is not only its unpack. One after-match at T = 900 took 2.0 s under cProfile on Vanda:
- `ArchiveIndex.window`'s own per-egg loop: 0.62 s, 1.4 million dict lookups, about 56 a read;
- the two reductions over the window's cells, a sum per egg and an any per second: 0.70 s;
- the unpack itself: now 0.26 s.

The first two grow with T, which is why the ratio falls as T grows.

**2026-11-14's price does not reproduce.** Before the change, a candidate cost 0.33–0.57 ms at the main set's scale on Vanda, not 2.0–2.3 ms. The 2026-11-14 entry's own probe was re-run on the same workstation, idle (load 0.05): seed 2026111401, its 7-day archive of 65 eggs written to parquet and indexed, the window at noon, the old read. It gave 0.39–0.62 ms a candidate over three repetitions, the first included. The recorded figure is four to five times that. Its cause cannot be recovered, because the record did not note the workstation's load. So §9.5's 104,000 core-hours was about five times too high before this change, and the change takes off about another factor of seven.

**What it means.**
- **§9.5's matching.** The design note counts 10 E × G placement sets × 2 draws × 468 pseudo-events × 200 placements, at T = 900. At 1.38 s a window for the plain draw and 1.59 s for the exact-set draw (63.1 µs × 25,168), that is about 2,900–3,100 core-hours at G = 4 and 720–770 at G = 1. The note had 104,000 and 26,000. The old code, at 9.73 s a window as measured here, would have cost about 20,000 and 5,100.
- **What the change does not touch.** §9.5's trial side: 8,000 checks of features and Test A permutations, which the design note leaves unmeasured ("about 4,600 core-h plus Test A's permutations"). Also the sizing's Test A replicates and the synthetic index's build. Matching is no longer the larger part of §9.5.
- **Phase 3's run.** 2026-11-14 priced its 17 contrasts once at about 107 core-hours. At the after-costs measured here, they take about 3.3 core-hours of matching for 465 events; Test D's perturbed durations (450 s to 1,350 s) are interpolated between the measured T. A contrast of 465 events at T = 900 matches in about 11 minutes, against about 6.3 hours. The Phase-3 job's 168-hour walltime (decided 2026-11-28) was sized on the old price and is not changed here.

**What this does not establish.**
- **The index is neither §9.5's nor the archive's.** §9.5's has every egg report every second of its host period. A candidate's cost follows its egg count and T, which are matched here. It also follows how many candidates pass criterion 3 to reach criteria 5 and 6, which the real index decides.
- **One node type was measured** (Xeon Gold 6438N). Atlas's nodes and the workstation at production scale were not.
- **84 windows were compared, not a run.** The identity holds by construction, since each byte unpacks to its own eight bits, and the tests pin it on ranges and packings no window produces.
- **One numpy behaviour bounds the construction.** `np.unpackbits` of an empty cut with `count > 0` returns unzeroed memory (numpy 2.4.6), so a read past the end of a short row keeps the whole-day path. No built index has such a row. The tests found this.

## 2026-12-09 — the event bootstrap's n ≥ 8 floor under the constant tie correction: on §9's null windows the 95% interval excludes 0 from above in 6.3–6.9% of nulls at n = 4 and 1.6–2.2% at n = 8, and by 2026-09-07's criterion the floor reads 6 to 8 across the c grid, 8 at c = 0.5 and c = 1; the old form, re-read on the same resamples, reads 10

**Status of analysis at time of measurement:** none on the archive. Synthetic data only; no archive file read. **This entry measures; it moves no cut.** `MIN_N_FOR_CI` stays 8. Whether it moves is the owner's decision, as an amendment of its own (amendment draft [A-6], item 3).

**Why.** `MIN_N_FOR_CI = 8` (`gcpsig.mmd.bootstrap`) was set by amendment 2026-09-07, Decision 1, on null coverage from above at n = 4 / 8 / 20: 27.7 / 16.0 / 7.0% uncorrected and 10.0 / 2.0 / 2.0% corrected, against a nominal 2.5%. Those corrected rates were read under the per-replicate correction: each replicate less its own rows' trace at divisor n. The owner's decision of 2026-12-08, item 6(a), made the correction one constant from the sample, its `tr(Σ̂)/n` at divisor n − 1 (Efron's bias correction; built at `37fd4d07` on `s1-integrate-split`). [A-6]'s item 3 owes the floor a re-measurement under it. The 2026-09-07 harness, its replicate count and its seed were never recorded.

**Where this sits.** The 2026-09-07 numbers are in `docs/amendments.md` 2026-09-07, Decision 1, in `docs/roster_power_test_2026-09-07.md` P1, and in §6.9.5's history note. None of these is a diagnostics file. The floor's constant lives in `gcpsig.mmd`, the shared MMD harness whose measurements this file has held since 2026-05-07, and Phase 3's interval (§7.1) is its headline reader. So the entry is here.

**The harness.** `scripts/study1_bootstrap_floor.py` at `e5c6c6a8`; its tests are `tests/mmd/test_bootstrap_floor_driver.py`. The job is `scripts/hpc/calibration/study1_bootstrap_floor_vanda.pbs` at `18a3183f`, pinned to `e5c6c6a8`; its tests are `tests/mmd/test_bootstrap_floor_job.py`. The design was fixed in the module docstring before any replicate:
- **Seed:** 2026120901 (`SEED`). Each replicate's event stream, baseline stream and bootstrap seed are spawned from `SeedSequence(SEED, spawn_key=(model, n, replicate))`.
- **Grid:** n ∈ {4, 5, 6, 7, 8, 10, 12, 20}, against m = 10n baselines.
- **Counts:** 3,900 null replicates a cell, the replicate-count rule's floor for a rate read against p₀ = 0.025 (§6.8, "Replicate counts"). B = 10,000 resamples (`BOOTSTRAP_RESAMPLES`).
- **What is read:** the share of replicates whose 95% percentile interval lies wholly above 0 (**from above**) and wholly below 0 (**from below**). Wilson 95% intervals are given on each rate.
- **Three forms, on one set of resamples:**
  - **constant**: production's `event_bootstrap_statistics`, called.
  - **per-replicate**: the form until 2026-12-09, a labelled local reimplementation. Its test holds it to the bit against `f2ffaa8b`'s `event_bootstrap_statistics`, read from git.
  - **uncorrected**: the same loop's value before its correction.
  - A replicate whose production replicates were not the local uncorrected ones less a single constant would have been refused. None was.
- Each interval is read as `event_bootstrap_interval` reads production's, the 2.5th and 97.5th percentiles. That includes n < 8, where that function withholds it. The test checks the two agree at n = 8 and 12.
- **Two feature models:**
  - **Gaussian:** independent standard normal rows at d = 1,364.
  - **Production-shaped:** §5.1's feature on §9's binomial null windows (`event_set_calibration._simulate_group` at ρ = 0: N = 30 eggs, T = 900 s, τ_s = 3, L = 5, every second reported). It is φ-weighted at each c of the registered grid {0.25, 0.5, 1.0, 1.5, 2.0, 3.0}, since §9 has not selected c. The windows are drawn once a replicate and read at every c, on the same resamples.

**The run.** Vanda job 1727748:
- **Where:** node CN-149, batch_cpu (submitted fresh to `auto`), 16 cores, charged to CFP05-SF-180.
- **When:** 12:01:48 to 13:26:17 SGT. The run step took 5,045 s.
- **Cost:** 22.32 core-hours of CPU by PBS's `cput`. That splits as 22.19 summed over the units: Gaussian 1.64, production-shaped 20.56.
- **Memory:** peak 0.20 GB a process, 0.72 GB for the job.
- **Exit:** 0; all 62,400 units at commit `18a3183f`, 10,000 resamples each.
- **Price:** set before submission at 29.9 core-hours, from two replicates of every cell on the workstation (`price --replicates 2`: 0.27–0.31 s a Gaussian unit, 2.3–5.0 s a production-shaped one).
- **Launches:** PBS recorded `run_count = 12`, so 11 launch attempts failed before the job ran. Whether any of them left a debit on CFP05-SF-180 needs the owner's `amgr login` to read.
- **Outputs:** `summary.json` sha256 `0c22b3d2…`, `rows_gaussian.jsonl` `337bb9c2…`, `rows_production.jsonl` `c14e9913…`, kept under `results/study1_bootstrap_floor_2026-12-09/` (not committed) and on Vanda at `/scratch/e1353371/s1_bootstrap_floor`.

**From below: no interval excluded 0 from below.** That holds in any cell, model or form: 0 of 3,900 everywhere (Wilson upper bound 0.10%). Every miss is from above, the direction that asserts an effect, as on 2026-09-07. The tables below give the from-above rates, in %, with Wilson 95% intervals.

**Table 1: production-shaped features at c = 0.5** (the provisional c of the §9.5 and routing prices):

| n | m | uncorrected | per-replicate | constant |
|---|---|---|---|---|
| 4 | 40 | 22.92 [21.63, 24.27] | 10.46 [9.54, 11.46] | 6.77 [6.02, 7.60] |
| 5 | 50 | 17.36 [16.20, 18.58] | 6.49 [5.76, 7.30] | 4.54 [3.93, 5.24] |
| 6 | 60 | 13.54 [12.50, 14.65] | 4.18 [3.60, 4.85] | 2.79 [2.32, 3.36] |
| 7 | 70 | 12.26 [11.26, 13.32] | 3.59 [3.05, 4.22] | 2.59 [2.14, 3.14] |
| 8 | 80 | 10.62 [9.69, 11.62] | 2.67 [2.21, 3.22] | 1.67 [1.31, 2.12] |
| 10 | 100 | 8.38 [7.56, 9.30] | 2.03 [1.63, 2.52] | 1.44 [1.11, 1.86] |
| 12 | 120 | 8.03 [7.21, 8.92] | 1.56 [1.22, 2.00] | 1.51 [1.17, 1.95] |
| 20 | 200 | 4.85 [4.22, 5.57] | 0.51 [0.33, 0.79] | 0.49 [0.31, 0.76] |

**Table 2: production-shaped features, the constant form at every c:**

| n | c = 0.25 | c = 0.5 | c = 1.0 | c = 1.5 | c = 2.0 | c = 3.0 |
|---|---|---|---|---|---|---|
| 4 | 6.90 [6.14, 7.74] | 6.77 [6.02, 7.60] | 6.38 [5.66, 7.20] | 6.59 [5.85, 7.41] | 6.46 [5.73, 7.28] | 6.33 [5.61, 7.14] |
| 5 | 4.72 [4.10, 5.43] | 4.54 [3.93, 5.24] | 4.59 [3.98, 5.29] | 4.51 [3.90, 5.21] | 4.56 [3.95, 5.27] | 4.59 [3.98, 5.29] |
| 6 | 3.26 [2.74, 3.86] | 2.79 [2.32, 3.36] | 2.51 [2.07, 3.05] | 2.64 [2.18, 3.19] | 2.49 [2.04, 3.02] | 2.56 [2.11, 3.11] |
| 7 | 2.26 [1.84, 2.77] | 2.59 [2.14, 3.14] | 2.62 [2.16, 3.16] | 2.49 [2.04, 3.02] | 2.28 [1.86, 2.80] | 2.23 [1.81, 2.74] |
| 8 | 1.64 [1.29, 2.09] | 1.67 [1.31, 2.12] | 2.23 [1.81, 2.74] | 2.10 [1.70, 2.60] | 2.03 [1.63, 2.52] | 1.97 [1.58, 2.46] |
| 10 | 1.38 [1.06, 1.80] | 1.44 [1.11, 1.86] | 1.56 [1.22, 2.00] | 1.41 [1.09, 1.83] | 1.33 [1.02, 1.74] | 1.31 [1.00, 1.72] |
| 12 | 1.38 [1.06, 1.80] | 1.51 [1.17, 1.95] | 1.33 [1.02, 1.74] | 1.31 [1.00, 1.72] | 1.26 [0.95, 1.66] | 1.18 [0.89, 1.57] |
| 20 | 0.54 [0.35, 0.82] | 0.49 [0.31, 0.76] | 0.56 [0.37, 0.85] | 0.56 [0.37, 0.85] | 0.59 [0.39, 0.88] | 0.51 [0.33, 0.79] |

**Table 3: production-shaped features, the per-replicate form at every c:**

| n | c = 0.25 | c = 0.5 | c = 1.0 | c = 1.5 | c = 2.0 | c = 3.0 |
|---|---|---|---|---|---|---|
| 4 | 9.97 [9.07, 10.95] | 10.46 [9.54, 11.46] | 9.85 [8.95, 10.82] | 9.95 [9.05, 10.93] | 9.92 [9.02, 10.90] | 9.54 [8.66, 10.50] |
| 5 | 6.21 [5.49, 7.01] | 6.49 [5.76, 7.30] | 6.79 [6.05, 7.63] | 7.10 [6.34, 7.95] | 7.15 [6.39, 8.01] | 7.08 [6.31, 7.92] |
| 6 | 4.51 [3.90, 5.21] | 4.18 [3.60, 4.85] | 3.62 [3.07, 4.25] | 3.74 [3.19, 4.39] | 4.08 [3.50, 4.74] | 4.00 [3.43, 4.66] |
| 7 | 3.28 [2.77, 3.89] | 3.59 [3.05, 4.22] | 3.92 [3.36, 4.58] | 3.64 [3.10, 4.28] | 3.56 [3.03, 4.19] | 3.49 [2.96, 4.11] |
| 8 | 2.13 [1.72, 2.63] | 2.67 [2.21, 3.22] | 3.13 [2.63, 3.72] | 2.92 [2.44, 3.50] | 2.92 [2.44, 3.50] | 2.92 [2.44, 3.50] |
| 10 | 1.67 [1.31, 2.12] | 2.03 [1.63, 2.52] | 2.10 [1.70, 2.60] | 2.00 [1.61, 2.49] | 1.82 [1.45, 2.29] | 1.79 [1.42, 2.26] |
| 12 | 1.59 [1.24, 2.03] | 1.56 [1.22, 2.00] | 1.62 [1.26, 2.06] | 1.46 [1.13, 1.89] | 1.49 [1.15, 1.92] | 1.49 [1.15, 1.92] |
| 20 | 0.59 [0.39, 0.88] | 0.51 [0.33, 0.79] | 0.77 [0.54, 1.10] | 0.74 [0.52, 1.07] | 0.67 [0.46, 0.98] | 0.67 [0.46, 0.98] |

The uncorrected form reads 16.2–24.2% at n = 4, 5.2–12.0% at n = 8 and 1.95–5.74% at n = 20 across the grid; c = 0.25 is the lowest at every n. Each c's full row is in `summary.json`.

**Table 4: Gaussian features at d = 1,364:**

| n | m | uncorrected | per-replicate | constant |
|---|---|---|---|---|
| 4 | 40 | 49.69 [48.12, 51.26] | 0.00 [0.00, 0.10] | 0.00 [0.00, 0.10] |
| 5 | 50 | 49.74 [48.18, 51.31] | 0.00 [0.00, 0.10] | 0.00 [0.00, 0.10] |
| 6 | 60 | 100.00 [99.90, 100.00] | 0.00 [0.00, 0.10] | 0.00 [0.00, 0.10] |
| 7 to 20 | 10n | 100.00 [99.90, 100.00] in each | 0.00 [0.00, 0.10] in each | 0.00 [0.00, 0.10] in each |

**The Gaussian model is degenerate for this question, and says nothing about where the floor lies.** With 1,364 independent coordinates the tie shift tr(Σ̂)/n is about d/n: a median of 341 at n = 4 and 68 at n = 20. The statistic's own null standard deviation is √(2d[1/(n(n − 1)) + 1/(m(m − 1)) + 2/(nm)]), 16.2 at n = 4. The uncorrected interval's lower end there is θ̂ itself (below), and its standard deviation across these replicates is 16.1. So each resample's value is set by how many ties it drew, not by the data:
- **Uncorrected, n ≤ 5.** A resample with no tie is a permutation of the sample, whose unbiased statistic is θ̂ itself. Such resamples have probability n!/nⁿ, 9.4% at n = 4 and 3.8% at n = 5, above 2.5%. So the interval's lower end is θ̂, positive in half the nulls: 49.7%.
- **Uncorrected, n ≥ 6.** No-tie resamples fall below 2.5% (1.5% at n = 6), so the lower end is a one-tie resample, inflated far above 0: 100%.
- **Corrected.** Either correction spreads the replicates over about ±tr(Σ̂)/n around θ̂. The constant interval's median runs from −341 to 386 at n = 4. No interval excludes 0 in either direction.

So the Gaussian rows confirm the corrections remove the upward bias where ties dominate, and the floor is read off the production-shaped rows. In those rows the constant interval is about 4.4–4.6 times the tie shift wide at c = 0.5 and c = 1, so the tie term is comparable to the statistic there, not overwhelming.

**Against 2026-09-07.** That geometry was not recorded, so the comparison is of shapes, not numbers.

| n | 2026-09-07, uncorrected | here, uncorrected (production, by c) | 2026-09-07, per-replicate | here, per-replicate | here, constant |
|---|---|---|---|---|---|
| 4 | 27.7 | 16.2–24.2 | 10.0 | 9.5–10.5 | 6.3–6.9 |
| 8 | 16.0 | 5.2–12.0 | 2.0 | 2.1–3.1 | 1.6–2.2 |
| 20 | 7.0 | 1.95–5.7 | 2.0 | 0.5–0.8 | 0.5–0.6 |

- **The per-replicate form reproduces 2026-09-07's 10.0% at n = 4** on every c, 9.5–10.5%.
- **At n = 8 it reads 2.1–3.1%,** against 2026-09-07's 2.0%. It is above the nominal at five of the six c, all but c = 0.25, and at c = 1.0 its Wilson interval [2.63, 3.72] excludes 2.5%.
- **At n = 20 it reads 0.5–0.8%,** against 2.0%.
- 2026-09-07's count is unrecorded, but 300 replicates fits every rate it reported (27.7% = 83/300, 12.7% = 38/300). At 300, its corrected 2.0% is 6 misses, with a Wilson interval of 0.92–4.29%. That cannot separate 2% from 3%.

**The floor under 2026-09-07's criterion.** The criterion is the smallest n from which every larger n's from-above rate is at most 2.5% (`floor_under_2026_09_07`). On 2026-09-07's own three points it gives 8.

| c | constant | per-replicate | uncorrected |
|---|---|---|---|
| 0.25 | 7 | 8 | 20 |
| 0.5 | **8** | 10 | none |
| 1.0 | **8** | 10 | none |
| 1.5 | 7 | 10 | none |
| 2.0 | 6 | 10 | none |
| 3.0 | 7 | 10 | none |
| Gaussian | 4 (degenerate) | 4 (degenerate) | none |

"First n at or below 2.5%", read without the larger n, gives the same n in every row.

- **Under the constant correction the floor this criterion reads is 6 to 8 across the registered c grid,** and 8 at the c's where it is largest (0.5 and 1.0). That is the floor in force.
- **Under the retired per-replicate form the same criterion reads 10** at five of the six c, and 8 at c = 0.25. At c = 1.0 that form's n = 8 rate excludes 2.5% (Wilson [2.63, 3.72]), so on these windows 2026-09-07's floor was short for the form it was set on.

**How finely the run resolves the cut.** At 3,900 replicates a rate's standard error at 2.5% is 0.25 points, the rule's tenth of the cut.
- **n ≤ 5:** above the nominal at every c. Wilson lower bounds are 5.61–6.14 at n = 4 and 3.90–4.10 at n = 5.
- **n = 6:** above at c = 0.25 (lower bound 2.74). At the other five c the interval includes 2.5%.
- **n = 7:** every c's interval includes 2.5%.
- **n = 8:** below at c ≤ 0.5 and c = 3.0 (upper bounds 2.09, 2.12 and 2.46). It includes 2.5% at c = 1.0, 1.5 and 2.0 (upper bounds 2.74, 2.60 and 2.52).
- **n ≥ 10:** below at every c (upper bounds at most 2.00).

So the criterion's point reading at n = 6 to 8 sits within the run's resolution of the cut. Where it reads 6 or 7 rather than 8, that is not a separation from 8.

**What this does not establish.**
- **The floor's decision.** This entry reads rates against the 2026-09-07 criterion and recommends nothing. Whether the criterion should read point estimates or an interval, or a worst case over c or the selected c, is the owner's to decide, with the amendment.
- **The RBF twin** (Phase 5's interval, `rbf_event_bootstrap_interval`), which takes the same floor, was not measured. Its coverage has never been measured under either form.
- **§6.9's stratified bootstrap** (`alternatives/stratified.py`) has its own constant on its matched arm, at the cluster level. Not measured here.
- **The archive's own windows.** Roster churn, outages, partial reporting and diurnal structure are absent from §9's binomial null windows. The floor binds in practice only on §6.9.5's small strata.
- **m = 10n throughout.** A stratum whose events carry fewer baselines was not read.
- **The 2026-09-07 geometry.** It cannot be recovered, so its numbers are compared by shape only.

## 2026-12-09 (second entry) — the period rule read once, counted on the pinned registry: 52 of the main set's 466 blocks and one of the tuning set's 40 are left with no position, 5,359 of 23,317 positions go, and three quarters of those go for shadow tiles alone

**Status of analysis at time of measurement:** none on the archive. Registry metadata only: the pinned snapshot's events, no trial value, no archive file. **This entry counts; it moves no registered value.** The owner decided on 2026-12-09 (question 21, option (b)) that the period rule reads shared tiles once. This counts what the rule drafted for it costs (amendment draft [D-7]), before the text is applied.

**What was run.**
- **The script:** `docs/drafts/study1_period_read_once_count.py`, on the workstation, with `src/` at `25f71c00` first on `PYTHONPATH`.
- **The registry:** `data/registry/pred_formal_2026-09-26.html`, sha256 `ee5479c1…`.
- **The output:** md5 `1fd2e240…`.
- **What it reads.** The event plan's events at T = 900 s, a window two events register identically read once (amendment draft [A-9]). For each, its schedule and its five shadow weeks, as production builds them (`supervised.period_rule`).
- **Which positions.** A position is kept where every schedule's tile lies in its set. Every day of the set is taken as held. Production reads the archive's list of days held, which can only take a block out before this rule reads it.

**The rule counted.** The blocks are taken in registry order, and a block's positions in time order. A position leaves its block when any of its six tiles starts at the same second as a tile at a position already kept, an earlier block's or an earlier one of its own block.

| set | events | blocks | positions | taken out | for a shared event tile | for shared shadow tiles only | blocks left with none |
|---|---|---|---|---|---|---|---|
| tuning | 41 | 40 | 608 | 109 | 69 | 40 | 1: #43 |
| main | 467 | 466 | 23,317 | 5,359 | 1,326 | 4,033 | 52 |

After the rule, no tile is read twice in either set.

**Which blocks lose most.** On the main set:
- #84 loses 357 of its 431 positions;
- #79 loses 228 of 802;
- #51 loses 220 of 892;
- #348 loses 112 of 288;
- the shorter event of each of the fourteen New-Year pairs registered from 31 December 09:30, 27 and 26 hours long (108 and 104 tiles), loses all of its 104: #65, #98, #126, #163, #191, #232, #257, #284, #318, #357, #405, #439, #474 and #495.

The seven blocks of 200 positions or more lose 1,021 positions, all for shadow tiles alone. Of the 52 blocks left with none, 16 are New-Year registrations (the fourteen above, #66 and #358); the other 36 are short registrations of 4 to 96 positions.

**The 52 blocks left with none:** #56, 65, 66, 75, 81, 83, 95, 98, 100, 126, 130, 163, 172, 185, 191, 198, 232, 251, 257, 265, 273, 284, 289, 299, 309, 318, 331, 339, 341, 349, 350, 352, 357, 358, 363, 395, 396, 405, 414, 427, 433, 434, 439, 460, 468, 474, 477, 481, 493, 495, 497 and 504.

**The mechanism counted beside it.** A shadow week whose moved schedule holds a tile already read is not admissible, and the block takes its next admissible week. A block left with fewer than five free weeks within six either side leaves the rule. Then positions whose tiles were already read leave, as above.

| set | blocks lost | for want of five free weeks | left with no position | positions kept |
|---|---|---|---|---|
| tuning | 3: #17, #42, #43 | 3 | 0 | 373 of 384 |
| main | 44 | 37 | 7 | 16,788 of 17,428 |

Under the drafted rule the main set keeps 17,958 positions.

### What it establishes
- **The drafted rule reads every tile once.** It costs 11% of the main set's period blocks and 23% of its positions.
- **Three quarters of the positions go for shadow tiles alone,** 4,033 of 5,359: a tile another block reads as a shadow, or as its event tile.
- **Substituting free weeks does not save the blocks.** It loses 44 and keeps fewer positions.

### What it does not establish
- The period reading's power under the rule.
- Its null rate under the rule. §6.8.1's arm is re-measured under it in the lock-in run (amendment draft [D-7]).
- The counts on the archive's held days.

## 2026-12-09 (third entry) — the period rule reads a tile once, as decided (amendment draft [D-7]): the geometry reproduces the drafted count exactly (5,359 of the main set's 23,317 positions and 52 of its 466 blocks; 109 of the tuning set's 608 and #43's block), and on the review lens's own null simulation P(p ≤ 0.05) reads 0.0505, 0.0465 and 0.0620 against 0.0805, 0.0645 and 0.0920 before; that harness cannot see the partial overlaps the rule keeps, and an exact linear model of them reads no excess at 0.05 (0.0509 against 0.0513 drawn independently, on 20,000 tuning replicates) but a null slightly liberal in its body (the pair p's mean 0.011 and 0.022 low, t ≈ −3.2), the near-duplicates carrying little of it on the main set; a variant measured first, built to another reading of the decision, is kept below, labelled

**Status of analysis at time of measurement:** none on the archive. The pinned registry's event metadata was read for the geometry (`data/registry/pred_formal_2026-09-26.html`, with `configs/event_window_overrides.json`); no trial value, no archive file. Synthetic features only. **This entry measures a construction the owner decided; it moves no cut.**

**Why.** Review round 12 (protocol lens K1, behaviour lens I1) found that the period rule (§5.3) read some seconds twice in one statistic. The tiles of New-Year pairs registered an hour apart overlapped. #42 and #43 were cut to byte-identical blocks at the tuning set's end. Events registered whole weeks apart at one clock time took one another's shadow tiles. The tuning set's null p's ran hot. The owner decided item 21 (b) on 2026-12-09, and its text is amendment draft [D-7]: "The blocks are taken in registry order, and a block's positions in time order. A position takes its position out of the whole block, as a failing tile does, when any of its six tiles holds the same 900 seconds as a tile at a position already kept, an earlier block's or an earlier one of its own block. So no two blocks read one tile. A tile that only partly overlaps one already read is kept. This is read on the schedules alone, before §4.2's bar and the sub-path admission, so it reads no trial value."

**What is built.** `gcpsig.supervised.period_rule.read_once` makes the pass, and `gcpsig.supervised.phase3.period.prepare_period_blocks` calls it, so every caller of that function reads it (Phase 3's and Phase 5's drivers, the gate, the battery, §6.8.1's substrate, §6.8.2's shuffled study). §9.2's floors (`controls.runners.period_floors.read_once_tiles`), §6.8.6's period arm and §6.8.7's period reading (`period_reading.event_layouts`, `scripts/study1_genuineness_validation_period.py`) call the same pass on the calendar.
- **Identical means the same start.** A position leaves where one of its six tiles starts at the same second as a tile at a position already kept. **A shadow tile counts,** as it did.
- **On the schedules alone.** The pass reads a position whose every schedule's tile lies in the set (`period_rule.positions_in_span`). A position it keeps claims its tiles whether or not §4.2's bar or the sub-path admission later drops it, and those apply afterwards to what it keeps. A block the pass leaves with no position leaves as `tiles_read_once`; one the bar or admission empties leaves as `no_kept_position`, as before.
- **The record** (`window_sharing["period_tiles"]`, in the substrate's and the shuffled study's records too): `read_once`, each position taken out with the blocks that read its tile first, whether its event tile was one, and how many shadow tiles; and `partial_overlaps`, each pair of blocks whose kept tiles share seconds, with the tile pairs and the seconds.
- **A reading the text leaves open, taken here and stated:** the partial overlaps are counted on the pass's kept tiles, which read no trial value, and so include a position the bar or admission later drops. Two pairs in the main set are a block with itself (#96, 174 tile pairs; #110, 6), whose own tiles partly overlap; the text speaks of pairs of blocks, and these are listed with them.

**The variant measured first, and how it departed from the decided text.** The rule was first built (`6340c323`) to another reading of the decision, and this entry first recorded it. It departed on two points, both corrected:
1. **What "shared" means.** It took a position out where any of its tiles shared *any second* with a tile already read (|t − u| < 900 s). The decided text takes out only a tile *identical* to one read, and keeps a partial overlap, disclosed.
2. **When it is read.** It ran after §4.2's bar and the sub-path admission, on the positions they admitted. The decided text runs it on the schedules alone, before both, so a position claims its tiles whether or not it is later admitted.

Its figures are kept in the tables below, labelled. Under it the main set kept 17,246 positions and lost 64 events, the tuning set kept 482 and lost #18, #40 and #43.

**The geometry against the drafted count.** On the pinned registry, every day of each set taken as held, through production's pass (`gcpsig.supervised.phase3.period._blocks_read_once`), by `~/.claude/jobs/d23-period/tmp/oracle_d7.py` (sha256 `21bcc34b123e…`, output md5 `abb5460a…`):

| | drafted ([D-7], `docs/drafts/study1_period_read_once_count.py`) | built |
|---|---|---|
| main: positions in the set | 23,317 | 23,317 |
| main: taken out (kept) | 5,359 (17,958) | 5,359 (17,958) |
| main: for a shared event tile / for shadow tiles alone | 1,326 / 4,033 | 1,326 / 4,033 |
| main: blocks left with no position | 52 of 466 | 52 of 466, the same 52 |
| main: New-Year registrations among them | 16 | 16, the same 16 |
| main: the seven blocks of 200+ positions lose | 1,021, all for shadow tiles alone | 1,021, all for shadow tiles alone |
| tuning: taken out of 608 (event tile / shadows alone) | 109 (69 / 40) | 109 (69 / 40) |
| tuning: blocks left with no position | #43 | #43 |
| tile rows read twice after the pass | 0 | 0 in both sets |

Beside the count: 4 of the main set's positions taken out were read first by two blocks, and 278 were read first at an earlier position of their own block; none of either in the tuning set.

**§9.2's floors' calendar.** On the pinned calendar (sha256 `6fac79fc6905…`), `period_floors.read_once_tiles` admits 414 events and 17,958 tiles, where the rule read 464 and 23,235 before. 51 events leave: #223 for want of five shadow weeks, as before, and 50 as `tiles_read_once`. They are the drafted count's 52 less #66 and #81, which the calendar does not hold. §6.9's cap on a calendar year now reads 2011's 43 events of 414 (0.104; 47 of 464, 0.101, before), so the same year is capped, and the sliver bound is ⌊138/10⌋ = 13.

**The null simulation, re-run under the decided rule.** The harness is the lens's own and is unchanged from this entry's first version in arms, models, seeds, counts and B; none of it is committed:
- **Lens files:** `~/.claude/jobs/R12-behaviour/tmp/geometry.py` (sha256 `8184e762226d…`) and `f1_arm.py` (`c549836d8e60…`), with the production-feature bank `bank_9000.npy` (`8bcfaf73609b…`).
- **The simulation:** `~/.claude/jobs/d23-period/tmp/sim.py` (`44d3d8ddd9da…`), its geometry now production's `_blocks_read_once` with the admission applied after, as built (`geom_prod.py`, `f7c80c7c642e…`).
- **The arms:** *shared* draws one feature per distinct tile start, and every row holding that start reads it, as production reads the same seconds; *independent* draws every row on its own.
- **The reading:** `run_period_test` at B = 999, exploratory.
- **The feature models:** *i.i.d.*, standard normal coordinates at depth 2; *production*, §5.1's tile feature of an i.i.d. normal 900 s series at τ_s = 3, L = 5 and c = 0.5, drawn without replacement from the bank.
- **Replicates:** 2,000 on the tuning set and 1,000 on the main set.
- **The arm reading:** `f1_arm.py` reads §6.8.1's Test-A arm, the period halves' part, from 4,000 arms of 200 drawn without replacement from each pool.
- **The tree the run read is pinned.** `run_decided.sh` (`1dc0909eae28…`) copies `src/` and `configs/` into a snapshot laid out as the repository is, and refuses to run unless the snapshot reproduces the drafted count and the simulation's geometry keeps 17,958 positions in 414 blocks. Pools: md5 `b4b10cbe…` (tuning, i.i.d.), `a4b5b1cc…` (tuning, production), `bd5de69c…` (main).
- **A first run was void and is not reported.** Its snapshot held `src/` without `configs/`, and the registry loader then reads no window overrides, silently: the main set read 463 blocks and kept 18,510 positions, and the tuning set's shared pool differed too. It was discarded and the pinned run above made.

**The geometry's cost.**

| set | positions before → variant measured first → decided | blocks leaving (variant / decided) | tile rows, decided |
|---|---|---|---|
| tuning | 608 → 482 → 499 | 3 / 1 (#43) | 2,994 |
| main | 23,317 → 17,246 → 17,958 | 64 / 52 | 107,748 |

**P(p_pair ≤ 0.05), shared arm** (independent arm in brackets; MC se 0.0049 at 2,000 and 0.0069 at 1,000):

| pool | before | variant measured first | decided |
|---|---|---|---|
| tuning, i.i.d., 2,000 | 0.0805 [0.0520] | 0.0540 [0.0455] | 0.0505 [0.0410] |
| tuning, production features, 2,000 | 0.0645 [0.0480] | 0.0520 [0.0490] | 0.0465 [0.0520] |
| main, i.i.d., 1,000 | 0.0920 [0.0570] | 0.0490 [0.0500] | 0.0620 [0.0480] |

The decided rule's keep and flip halves read 0.0535 and 0.0520, 0.0525 and 0.0500, and 0.0560 and 0.0550.

**§6.8.1's Test-A arm, keep-or-flip failing** (independent arm in brackets; exactly uniform independent streams read 0.058):

| pool | before | variant measured first | decided |
|---|---|---|---|
| tuning, i.i.d. | 0.797 | 0.053 | 0.054 [0.038] |
| tuning, production features | 0.194 | 0.071 | 0.050 [0.035] |
| main, i.i.d. | 0.887 | 0.027 | 0.051 [0.033] |

**What this harness cannot see.** After the pass no tile start repeats, so the shared arm draws every row on its own: under the decided rule it *is* the independent arm in law, and the two columns differ by sampling alone. The main set's 0.0620 is 1.7 standard errors from 0.05 and is that. The harness draws one feature per distinct start, so it reads a tile that partly overlaps another as independent of it, and the partial overlaps [D-7] keeps cannot show in it:

| set | pairs of blocks (with itself) | tile pairs | seconds shared | offsets between the two starts |
|---|---|---|---|---|
| tuning | 3 (0) | 168 | 75,600 | 60 s: 80 (#39/#40 48, #40/#42 32); 450 s: 8 (#17/#18); 840 s: 80 |
| main | 44 (2) | 3,705 | 1,667,473 | 23 distinct; 1 s: 552 (#305/#306 352, #298/#300 200); 60 s: 800 (#51/#53 752); 300 s: 226; others fewer |

All the pairs at 1 s or 60 s are between shadow rows, but 2 of #50/#51's, which hold an event tile. **The 1-s pairs share 899 of 900 seconds.** #305's and #298's windows are registered from a second before a quarter hour (01:59:59, 08:29:59), and #306's and #300's, less than a week later, on the quarter hour. Where their shadow weeks fall on the same days, their tiles start one second apart. The decided text keeps them, as partial overlaps.

**An exact model of the partial overlaps** (`sim_seg.py`, sha256 `ff1989f56cbe…`; i.i.d. model only). The timeline is cut at every kept tile's start and end, each elementary segment of length ℓ draws N(0, ℓ I_D), and a tile's feature is the sum of its segments over √900. Each tile is N(0, I_D), as in the harness. Two tiles sharing s seconds correlate s/900, which is exact for a linear feature of i.i.d. seconds; identical tiles are one feature, as in the harness's shared arm. The independent arm is the harness's. Same B, same reading. The script's option to draw near pairs apart, added between the tuning and main runs, is off in every run here and moves no draw: the final script reproduces the first pool byte for byte.

| pool | replicates (seeds from) | shared: p_pair (keep, flip) | independent: p_pair | §6.8.1's arm, shared [independent] |
|---|---|---|---|---|
| tuning, decided | 2,000 (10,000) | 0.0550 (0.0570, 0.0570) | 0.0410 | 0.088 [0.038] |
| tuning, decided | 2,000 (50,000) | 0.0620 (0.0485, 0.0630) | 0.0485 | 0.094 [0.041] |
| tuning, decided | 20,000 (100,000) | 0.0509 (0.0513, 0.0526) | 0.0513 | 0.070 [0.071] |
| tuning, before the rule (control) | 2,000 (10,000) | 0.0965 (0.0945, 0.0955) | 0.0520 | 0.986 [0.056] |
| main, decided | 1,000 (10,000) | 0.0480 (0.0410, 0.0560) | 0.0480 | 0.054 [0.033] |
| main, decided | 5,000 (100,000) | 0.0488 (0.0502, 0.0518) | 0.0490 | 0.070 [0.051] |

MC se at 0.05: 0.0049 at 2,000, 0.0015 at 20,000, 0.0069 at 1,000, 0.0031 at 5,000. Exactly uniform independent streams read the arm at 0.057 to 0.059. Pools: md5 `68c9b2e2…`, `5d8e0182…`, `746c8fba…`, `7d3adfe2…`, `1c6f002a…`, `2e48a1aa…`.

- **On the tuning set the partial overlaps leave no excess that 20,000 replicates resolve.** At 2,000 the shared arm read above the independent one on two seeds (0.0550 and 0.0620; arms 0.088 and 0.094). A pool of 2,000 cannot settle that. Re-sampling a pool of 2,000 with replacement and reading the arm again spreads it with a standard deviation of 0.03 to 0.06 on the three pools read (the two above and the harness's tuning pool; `arm_boot.py`, sha256 `7ec143a5e439…`; the re-sampled pools hold repeated values, which lift the arm's centre, so only the spread is read). On 20,000 fresh replicates the two arms agree, 0.0509 against 0.0513 and 0.070 against 0.071. Their common distance from the uniform streams' 0.059 is the same for both arms, so it is not the overlaps'.
- **The model sees sharing where there is some.** On the geometry before the rule it reads 0.0965 and fails the arm in 0.986 of arms, above the harness's 0.0805 and 0.797 there, because it also correlates the partial overlaps the harness drew apart.
- **On the main set** 5,000 replicates read 0.0488 against 0.0490, and the halves 0.0502 and 0.0518 against 0.0460 and 0.0500. The arm reads 0.070 against 0.051; at 2,000 a pool's arm spreads by 0.03 to 0.06, so at 5,000 that difference lies within the pool's error.
- **The body of the null distribution moves, a little, and the tail does not resolve.** On both sets and both halves the shared arm's mean p sits below the independent arm's: 0.4946 and 0.4946 against 0.5007 and 0.4993 on the tuning set's 20,000, 0.4912 and 0.4896 against 0.5055 and 0.5066 on the main set's 5,000. The pair p's mean sits 0.0109 low on the tuning set and 0.0222 low on the main set (Welch t −3.17 and −3.22; two-sample K-S p 0.0035 and 0.0119). At 0.25 the pair reads 0.2422 against 0.2326 and 0.2522 against 0.2246; the halves on the tuning set 0.2571 and 0.2607, against 0.25. So the partial overlaps make the test slightly liberal across the body of its null. At 0.05 the excess is below what these counts resolve: 0.0509 against 0.0513 (se 0.0015) and 0.0488 against 0.0490 (se 0.0031), the halves 0.0513 and 0.0526 on the tuning set.
- **Which overlaps carry it, diagnosed by pairing.** The same replicates were re-run, seed for seed, with the later tile of every pair starting within 60 s of another drawn on its own (`NEAR=60`; 80 tiles on the tuning set, 1,352 on the main set: the 1-s and 60-s near-duplicates). The paired difference in the mean p is the near-duplicates' share:
  - tuning: 0.0026 and 0.0023 on the halves and 0.0035 on the pair (se 0.0001 to 0.0002), about a third of the gap;
  - main: 0.0010 and 0.0006 on the halves and 0.0011 on the pair (se 0.0003 to 0.0004), about a twentieth of the gap.
  The rest is carried by the other partial overlaps, the main set's 2,353 tile pairs offset by more than 60 s. Pools: md5 `39ba6223…` (tuning) and `8e2ded17…` (main); the independent arms are byte-identical to the unpaired runs'. A rule that also took out near-duplicates would therefore remove little of the main set's shift. Only a rule that took out partial overlaps generally (the variant measured first) removes it, at that variant's cost.

A half-tile model tried first (each tile as two 450 s halves) saw only 8 shared halves on the tuning set, since the offsets are not 450 s, and read 0.0475 and an arm of 0.058. It is superseded by the segment model.

**What it shows.**
- **The decided rule removes the excess this fix was for.** Every repeated tile is gone, and on the harness that saw the excess (0.0805, 0.0645 and 0.0920 before, §6.8.1's arm failing on the tuning set) every pool now reads within 2 standard errors of 0.05 and the arm within its pool's error of the uniform reference.
- **The variant measured first and the decided rule read alike on this harness.** The variant took 712 more of the main set's positions and 12 more events. On the harness's terms the decided rule gives nothing up for keeping them.
- **The partial overlaps the decided rule keeps leave no excess at 0.05 that the exact linear model resolves:** 0.0509 against 0.0513 on 20,000 tuning replicates, 0.0488 against 0.0490 on 5,000 main-set ones. They do make the null slightly liberal in its body: the pair p's mean is 0.011 and 0.022 low (t ≈ −3.2 on each set), and the pair reads 0.2522 against 0.2246 at 0.25 on the main set. The near-duplicates among them carry a third of that on the tuning set and a twentieth on the main set; they are 552 main-set tile pairs a second apart, which share 899 of their 900 seconds, and 800 a minute apart, which share 840. Whether the shift reaches §6.8.1's arm on production features is what the lock-in run measures.
- **The rule matches its drafted count in every figure,** on the same registry, by production's own pass.

**What it does not establish.**
- The rule's null rate on the archive's held days, or for features that are not linear in the seconds; the segment model is exact only for the i.i.d. model's linear features.
- The body shift's size under production features.
- The period reading's power under the rule.
- §6.8.1's arms under the rule: the lock-in run measures them (amendment draft [D-7]).

**What it disturbs.** [D-7]'s own "Measurements affected" field gives the dispositions, and this entry proposes none beyond it. On the code side:
- §9.2's floors (`period_floors`), §6.8.6's period arm and §6.8.7's period reading now apply the rule, so the lock-in run reads them under it.
- `controls.runners.level_locus_followup` (`phase6_diagnostics.md` 2026-12-08) and `scripts/study1_phase5_period_v.py` (`phase5_diagnostics.md` 2026-12-05) keep the geometry their recorded runs measured, stated in their docstrings, so their plans and records still read together. Both stay **unmeasured** under the rule, as [D-7] lists them.
- `scripts/study1_null_streams_size.py` and `scripts/study1_phase5_coverage.py` feed no floor, arm or reading. Their docstrings state the geometry they read; where one sizes a draw on the event tiles, the old count is an upper bound on the rule's.
- This entry's first version proposed `phase5_diagnostics.md` 2026-11-26 (second entry) as unaffected; [D-7] lists it as unmeasured, and that stands.

## 2026-12-10 — §4.5's archive index builds in 5.2 s for 7 days at 65 eggs, not 23 s: the main set's index takes at most about 1.2 h, and §7.8-D2's place step is sized to one task of 12 cores

**Status of analysis at time of measurement:** none on the archive. A synthetic archive only; no archive file read. **This entry measures; it moves no registered value.** It re-times the one figure of 2026-11-14 that 2026-12-06 left standing, the index's build, which `scripts/hpc/lockin/study1_era_check.pbs` priced at "about 5 h at most" and reserved 50 cores through.

**Why.** 2026-12-06 found 2026-11-14's cost a candidate four to five times too high and could not recover the cause, since that record did not note the workstation's load. The same probe timed `build_archive_index` at 23 s for 7 days at 65 eggs. The era check's place step builds the main set's index once a task, single-threaded, before its workers start, so the build sets how much of each task's reservation idles (the owner's compute cut of 2026-12-10, lever 3).

**The run.** The workstation (i7-9750H; load average 0.65 when the builds began), one process, one BLAS thread, at branch `s1-compute-cut-a`, whose `src/gcpsig/eventset/` and `src/gcpsig/acquisition/` are `8ed661db`'s. The seed is 2026121001, fixed before the run. The construction is 2026-11-14's probe's, re-seeded:
- 7 days, 2010-03-01 to 2010-03-07, of 65 eggs (ids 1–65), each egg-second reported with probability 0.97;
- one parquet file under `gcpsig.acquisition.clean.PARQUET_SCHEMA`, a row group a day, `trial_sum` binomial(200, 0.5) as float32, `out_of_bound` and `rotten` false;
- `gcpsig.eventset.index.build_archive_index` on it three times, after the file was written.

**Result.** 5.24, 5.18 and 5.18 s of wall time (5.19, 5.13 and 5.26 s of CPU time); 0.39 GB peak resident memory.

**What it means.**
- **The main set's index.** 0.74 s a day at 65 eggs, so the main set's 5,844 days take at most about 4,330 s, about 1.2 h; the early years' rosters are smaller. 2026-11-14's 23 s is 4.4 times this, the factor its candidate cost was off by, which fits a loaded machine.
- **The place step's work.** At 2026-12-06's 1.38 s a window for Test A's plain draw and 1.59 s for Phase 5's exact-set draw, both at T = 900, the main set's ~465 events placed 200 times are about 77 core-hours, before redraws and merged groups. The job file priced them at about 2,580.
- **The reservation.** As four tasks of 50 cores, each task built the index again with 49 cores idle: about 320 core-hours reserved for 77 of work at these figures, 1,080 at the old ones. Vanda also debits ncpus × requested walltime when a job starts: 50 × 168 h = 8,400 core-hours a task. As one task of 12, the index is built once and the matching takes about 77 / 12 = 6.4 h: about 7.6 h and 91 core-hours, of which the build idles 11 cores for at most 1.2 h. The job file's place line is now that, at 30 h of walltime; its run step, unmeasured, keeps the header's 50 cores. A placement record is seeded by its group and replicate, so the split changes no record (`tests/controls/runners/test_era_check_driver.py`, `test_the_freeze_is_the_same_whichever_tasks_draw_it`).

**What this does not establish.**
- **The real cleaned archive's files** were not read. Their row groups, day sizes and gaps differ from the probe's one file of seven full days.
- **One machine was timed.** Vanda's nodes were not, and the build is I/O as well as CPU.
- **The place step's own cost** is priced from 2026-12-06's windows, not measured: a placement matches its group's events twice, redraws an event with no baseline and matches the whole group again, and a merged group is placed again. The pilot (`PILOT=2`) times it before the full submission.

## 2026-12-18 — §9.2's period floors at lock-in: both points pass on their first run of 400, with no refinement; the sign-keeping floor is 6.110×10⁻⁶ and the sign-flipping floor 1.029×10⁻⁵

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic sets only, on the main-set events the period rule reads; the plan reads the event-set verdict and the registry snapshot, and no archive file.

**Why.** §9.2: "Whatever c §9 locks, the floors are measured at lock, at the locked c and N_cal (30 eggs, §6.8.7), before a main-set file is read, and K registers what that run measures". §9 locked c = 0.5 (2026-12-16). This is that run.

**What ran.**
- **Code.** The clone `~/gcpsig-floors` on Vanda at `2acecc6a`, whose `src/` and driver equal R′'s. The job file `scripts/hpc/lockin/study1_period_floors.pbs` has three working-copy edits:
  - `PRECOMMIT_SHA` is set to R′ `b38e5a44`;
  - the log name uses `${RUN_NAME:-…}`;
  - the run step passes `--name "$RUN_NAME"` when `RUN_NAME` is set, and `--index $PBS_ARRAY_INDEX` otherwise. The edit's comment reads: "Working-copy edit 2026-12-18 (after R): RUN_NAME names the run, so a subjob that starts after another run finished cannot read a shifted index."

  The header asks for project `CFP05-SF-180`, 36 cores, 160 GB and 48 h. The recipe runs plan and compose at 1 core.
- **Plan.** `1776852`, GN-A40-074, 2026-12-18 13:03:33–13:04:26. c = 0.5, N = 30, 414 events read. 53 events are left: 52 whose tiles are read once by another event, and event 223 with fewer than five weeks. `plan.json` sha256 `e944941159a8dba970f2847a71ddbab711b66b701f4c55659f9961fab9308819`.
- **Search.** Seven multiples an injection, log-spaced from half to twice the provisional point, 200 sets each. All 14 runs exit 0, each "0 recorded, 200 to draw", at 36 cores.

  | job | run | wall |
  |---|---|---|
  | `1776853[0]` | spread −3 | 36 min |
  | `1776853[1]` | spread −2 | 38 min |
  | `1777224[2]` | spread +1 | 49 min |
  | `1777224[3]` | spread +2 | 37 min |
  | `1777224[4]` | spread +3 | 39 min |
  | `1777224[5]` | push −3 | 49 min |
  | `1777224[6]` | push −2 | 48 min |
  | `1777224[7]` | push −1 | 48 min |
  | `1777224[8]` | push +1 | 49 min |
  | `1777224[9]` | push +3 | 51 min |
  | `1779214` | spread −1 (by name) | 36 min |
  | `1779215` | spread +0 (by name) | 36 min |
  | `1779216` | push +0 (by name) | 49 min |
  | `1779217` | push +2 (by name) | 48 min |

  Subjobs `1777224[10–13]` were refused in about 5 s each, exit 1: "--index N is outside the 9/7 runs due". The four runs they would have reached were submitted by name (the third edit). Each of the 14 runs ran once.
- **Finals.** 400 fresh sets at each point: `1779506` (spread), 1 h 12 min; `1779507` (push), 1 h 28 min. Both exit 0.
- **Compose.** `1780060`, GN-A40-074, 2026-12-18 22:20:02–22:20:16, exit 0. Nothing was left due.
- **Peak memory.** 1.96 GB a process at most.
- **Cost.** About 464 core-hours, charged to `CFP05-SF-180`, at 36 cores a job: 367 for the search and 96 for the finals. The refused subjobs, the plan and the compose are under a core-hour together.
- **Outputs.** At `2acecc6a`, import manifest clean (86 files). Nothing is copied into a repository path.
  - `~/s1_period_floors/period_floors.json`, sha256 `688e63f5de0a0abe05b32c61068e19c547ba90e4524bfb8e98265dfc67e80a22`.
  - `~/s1_period_floors/final_spread_+0.jsonl`, sha256 `2e0698e53c86b3b484e6a0bbc699544f7a22db89765be9e0573c4e58302b0e29`.
  - `~/s1_period_floors/final_push_+0.jsonl`, sha256 `86e533e5ba091371a9554b9b0aaf5432627f1092e977c56d0c4f1e41bbee4790`.

**Result.**
- **Geometry.** c = 0.5, N = 30, L = 5, τ_s = 3 s, B = 10,000, α = 0.05, target 0.80, seed 20260506, stream 9201, polynomial features (digest `67d2b0fe…`). Provisional points: spread 0.708, push 0.493.
- **The search curves** (sets of 200 in which the period rule's pair rejects at 0.05).

  | spread multiple | rejections | push multiple | rejections |
  |---|---|---|---|
  | 0.354 | 38 | 0.2465 | 41 |
  | 0.446 | 71 | 0.3106 | 57 |
  | 0.562 | 91 | 0.3913 | 96 |
  | 0.708 | 150 | 0.493 | 133 |
  | 0.892 | 190 | 0.6211 | 173 |
  | 1.124 | 198 | 0.7826 | 193 |
  | 1.416 | 200 | 0.986 | 200 |

- **The points.**

  | injection | point | rejections of 400 | 95% Wilson | median rule | |
  |---|---|---|---|---|---|
  | spread | 0.7501 | 311 (0.7775) | [0.734, 0.816] | met | passes |
  | push | 0.5762 | 329 (0.8225) | [0.782, 0.857] | met | passes |

  Neither point was refined and neither grid was extended. The verdict records no failure reason.
- **The floors.**

  | floor | value | relative SE | provisional |
  |---|---|---|---|
  | sign-keeping half (on the spread) | 6.110×10⁻⁶ | 0.047 | 4.528×10⁻⁶ |
  | Test C's period AUC (on the spread) | 0.5268 | 0.003 | 0.5241 |
  | Phase 5's period block statistic (on the spread) | 1.666×10⁻³ | 0.034 | 1.437×10⁻³ |
  | sign-flipping half (on the push) | 1.029×10⁻⁵ | 0.042 | 7.403×10⁻⁶ |

**Limits.**
- **Synthetic sets only.** The floors are Monte Carlo medians on synthetic sets at the period rule's geometry. None is a statement about the archive.
- **The provisional values were measured on the 465-event calendar** (§9.2). This run reads the 414 events the period rule reads of the event set's 467.
- **The by-name resubmission was a working-copy edit.** It changes which run a job draws, not what a run computes. Each run's records name their run.

**Decides.** §9.2: "A point passes if 0.80 lies in the 95% Wilson interval of the pair's rate over its 400 sets and each median meets §6.8's median rule." Both points pass on their first run, so no refinement is owed, and §9.2's "If the refinement fails, lock-in is refused under §10 until an amendment resolves it" does not arise. K registers the four floors above.

---

## 2026-12-26 — the steps after K on one 72-core node: Phase 3's record in hours where one process takes about ten days, and every score of a 5,844-day Phase-4 scan the same as the registered code wrote

**Status of analysis at time of measurement:** after K (`c88065ad`), before any main-set analysis. Made-up archives only. No file of the main set was read for any number here.

**Why.** The steps after K were priced one at a time as they were built, most of them in one process. Added up on the main set they come to weeks, and Phase 3's record step alone to about ten days, which was not known until this measurement: its Test A grid rebuilds each sample's Gram matrix on every one of 10,000 shuffles. This entry times the same steps with their work shared between processes (`docs/optimization_ledger.md` rows 33 to 36).

**What ran.** Branch `s1-many-core`, at the commits named. Vanda, `CFP05-SF-180`, one node of 72 cores a job (Intel, AVX-512), one thread a process. Two made-up cleaned archives of the main set's 5,844 days and, where a step reads events, the registry snapshot's 467 main-set events:
- **A25:** 25 eggs a day, written on 2026-12-15 for §6.8.5's re-run (replicate 3 of its shared-coin arm, a plant at ten times ρ_w for ten hours in all). 19 GB.
- **A65:** 65 eggs a day, fair draws alone, written on 2026-12-26 (`1844292`). The real archive's days hold up to about this many, and the cost and memory of the steps that read each egg grow with the count.

| step | one process | 72 processes, A25 | 72 processes, A65 | job |
|---|---|---|---|---|
| the pseudorandom clone, 5,844 days | about 13 h (8.1 s a day, nine 65-egg days timed) | – | about 17 min (scaled from 144 days in 25 s) | `1844287` |
| its cleaning, 16 years | about 3.3 h (2.0 s a day) | – | about 16 min (scaled: a year to a process, 2.5 s a day) | `1844287` |
| the archive's index | up to 1.2 h (2026-12-10) | 2.1 min | 6.1 min | `1843531`, `1844295` |
| Phase 3's preparation, after the index | about 40 h (2026-12-04) | 9 min | 10 min | `1843531`, `1844295` |
| Phase 3, six Test C headline fits | – | 1.9 min | 1.7 min | `1843531`, `1844295` |
| Phase 3's record, after those two | about 10 days, if the 72 processes were all busy | 3.3 h: Test A's 24 cells 87 min, Test B 8 min, Test D's 13 perturbations and the two genuineness gates 82 min, the rest 21 min | about 4 h: 1.8 h with 500 shuffles, its shuffled tests scaled to 10,000 by A25's | `1843531`, `1844295` |
| Test C, one block of 100 permutations | 8 to 13 h on Atlas (2026-11-14) | 4.8 h (central contrast), 3.1 h (period), 72 blocks at once | the same: it reads features | `1844126` |
| Phase 5, set-up and match | – | 5 min | 10 min | `1843548`, `1844294` |
| Phase 5, an arm's nine tests | – | 22 min | 39 min | `1843548`, `1844294` |
| Phase 5, an arm's period tiles | 45 to 91 core-hours (2026-11-27) | 14 min | over 31 min: the trial's 80 minutes ended first | `1843548`, `1844294` |
| §6.9's battery, after both matches | – | 11 min | 20 min | `1843272`, `1844293` |
| §7.8 A2 | – | 20 s | 27 s | `1843272`, `1844293` |
| §7.8 A1's central half | 7 to 22 h | 3 min | 8 min | `1843272`, `1844293` |
| §7.8 A1's period half | 130 to 330 core-hours (2026-12-05) | 55 min (scaled from 18,918 of 107,568 tiles) | 2.7 h (scaled from 20,808 of 107,748) | `1843272`, `1844293` |
| Phase 4's holdout fit, 168,307 windows | 6.3 h (2026-12-15, the same archive) | 1.9 min | about 2.5 min | `1843600`, `1844296` |
| Phase 4's scan, 1,514,763 windows | 164 core-hours, on 12 processes a job (2026-12-15 to 2026-12-17, the same archive) | 2.3 h (209 chunks of 28 days) | not run to its end | `1843600` |

Phase 4's scan costs as many core-hours as before (163): nearly all of it is the 50 nearest neighbours of each window, which this change does not touch. It is one job of one node where it was six jobs of twelve cores.

**Same bits at the main set's size.** On samples of the main set's sizes and feature lengths, made up (`1843518`):
- **Test A** at L = 4, 5 and 6 under both kernels, 6 to 40 shuffles each, shared out and run whole: the same bits.
- **Test B**, the same.
- **Phase 4, whole** (`1843600`): A25 had been fitted and scanned by the registered code at `4eab5aa5`, on other nodes, on 2026-12-15 to 2026-12-17. The new scan's 1,514,763 windows have the same starts, the same scores and the same flags, to the bit. The two fitted scorers are the same but for the path of the file the holdout draw is kept in.
- **The clone and its cleaning** (`1844287`): nine days' clone files and the cleaned year, by SHA-256, the same from 72 processes as from one.
- Each step's own tests make the comparison whole on small archives: `docs/optimization_ledger.md` rows 33 to 36.

**A difference found and removed.** The review of the branch found that the reader which decodes a day once (`gcpsig.paths.day_reader`) could lay a window out by row where the registered reader lays it out by column. The values are equal, but a sum over eggs is then added in another order.
- **When:** an egg that delivers no trial in the window, and the others' first trials in exactly descending order of egg number.
- **How much:** at 10 eggs, 341 of 900 seconds of the network series differed, by at most 8.9 × 10⁻¹⁶.
- **The fix** (`fd0384f0`): such a window is left to the registered reader. A search of small random windows, a quarter of them built to begin in descending order, found 212 differences in 2,852 before it and none in 4,842 after.
- **A check in every run since** (`4d013475`, `b09281d6`): the first window each process cuts, and about one in a hundred of the others, are built by the registered reader too. A difference stops the run, and a Phase-4 run stays stopped. The timings above are of the code before that check, which adds the registered reader's time for one window in a hundred.

**Memory.** Peak use of the node, of about 500 GB given to a 72-core job: at A65, 400 GB (Phase 3's record, below), 148 GB (the battery and the supplementaries), 70 GB (Phase 5), 56 GB (Phase 4's fit); at A25, 47 GB (Phase 4's scan). A process that is killed for memory ends the step.

Phase 3's peak is §6.8.6's genuineness gate at one egg left out at a time: each process holds the archive's index without its egg, about 4 GB at 65 eggs, and 54 ran at once. At A25 the copies are 1.6 GB, so the smaller archive did not show it. Each process keeps its copy, and the tests after the gate add about 80 GB: 400 GB at the peak. The real archive can fill all 72 processes with a copy, for about 470 GB of a node's 500, so the record step is submitted with 60 processes, for about 390 GB. The time above is for 72.

**What it does not establish.**
- **Phase 5 and Phase 4's scan to their end at 65 eggs,** and Phase 3 there with its full count of shuffles: its trial drew 500 where the run draws 10,000. That trial was made twice in one job, and its limit of 3 hours ended the second. The cost of a shuffle does not depend on the eggs.
- **The real archive's own times.** Its days hold from about 30 to about 65 eggs, with gaps; its year files differ in size.
- **Sameness across processor types.** Every comparison here is between processes on one node. A floating-point sum can end in different bits on another type of processor, as it could before.
- **Anything about the data.** Both archives are made up.
