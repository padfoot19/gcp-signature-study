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
