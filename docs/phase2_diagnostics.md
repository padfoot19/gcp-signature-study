# Phase 2 Diagnostics

Running notes on under-specified points and design decisions encountered
while implementing `src/gcpsig/paths/`. Items here are *implementation-time*
clarifications; pre-registered protocol decisions live in
`docs/amendments.md` if and only if they alter §5.1 of the
pre-registration.

A separate file from `phase1_diagnostics.md` and `phase6_diagnostics.md`
because Phase 2 is a distinct module with its own design questions. All
three files use the same date-tagged entry convention.

## 2026-05-07 — First chunk: path-construction primitives

### Scope of this commit

Build the deterministic transforms (z-score, cumulative sum, time
augmentation, lead-lag, network average) and the `Window` glue that
turns a cleaned-parquet directory into the inputs of signature
computation. Signature computation itself is the next chunk.

Files added:

- `src/gcpsig/paths/transforms.py` — five vectorised primitives.
- `src/gcpsig/paths/window.py` — `Window` dataclass and `build_window`.
- `tests/paths/test_transforms.py`, `tests/paths/test_window.py`.

### Decisions made on under-specified points

1. **Null-trial handling inside a window: impute `z = 0` after z-scoring.**
   `docs/pre_registration.md` §5.1 specifies the path-construction
   pipeline and §4.2 specifies the gross window-level null policy
   (>30% null → exclude), but the per-second behaviour for the
   surviving (≤30%-null) windows is not pinned. Adopted the
   imputation `z_i(t) = 0` for any `(egg, second)` whose
   `trial_sum` is `NaN` — applied at the z-score level, not the
   trial-sum level. Reasoning:

   - **Uniform sampling is required downstream.** Time augmentation
     (`τ = k / T`) and the Morrill et al. 2021 lead-lag both assume
     a uniform per-second grid; dropping null seconds breaks that
     grid for every consumer.
   - **`z = 0` is the maximum-likelihood value under H₀.** The null
     model is `Binomial(200, 0.5)` with mean 100; subtracting that
     mean gives 0. Imputing 0 is therefore the value that adds no
     evidence in either direction.
   - **The choice is conservative w.r.t. signal.** A genuine
     non-null signal driving a non-zero `z` is *attenuated* by the
     imputation, never amplified. The pre-registered tests can
     therefore only under-detect under this policy, not over-detect.
   - **It matches Recipe #2 in `gcpsig.acquisition.validate`.** That
     module already uses `np.nan_to_num(z_block, nan=0.0)` for the
     15-minute Recipe #2 chi² (`validate.py:274`). Phase 2 inherits
     the same convention so the path layer and the validation layer
     do not disagree on the meaning of a null trial.

   The pre-registration's >30% null-window-exclusion threshold
   handles gross outage cases; this imputation governs the
   surviving ≤30%-null windows only.

2. **Network normalisation uses the *pre-imputation* count `N(t)`.**
   The network average is `Z_net(t) = (1/√N(t)) Σᵢ zᵢ(t)` where
   `N(t)` is the number of eggs whose `trial_sum` was non-null at
   second `t` *before* the NaN→0 imputation. If we used the post-
   imputation count we would dilute real measurements with
   imputed zeros wherever an egg dropped out, biasing `Z_net`
   towards zero in proportion to the dropout rate.
   `network_average` therefore takes a separate `valid_mask`
   argument so the count is faithful to the actual measurement
   record. Seconds with zero valid eggs (`N(t) = 0`) emit `0.0` —
   consistent with the imputation convention.

3. **Active-egg policy: ≥ 1 non-null second in the window.**
   `Window.egg_ids` is the sorted tuple of eggs whose `trial_sum`
   is non-null somewhere in the window. Eggs that are entirely
   null in the window are excluded from `egg_ids` and from
   `per_egg_paths()`. This matches the spirit of `pre_registration.md`
   §4.5 ("active-egg count" used for baseline matching) and
   avoids producing all-zero signature paths that would otherwise
   pollute Phase 5's pairwise kernel matrix.

4. **Time coordinate: `τ(k) = k / T` for `k ∈ {0, …, n−1}`.**
   With one sample per second over a window of duration `T`
   seconds the final time value is `(T−1)/T`, just under 1.
   Including `k = T` would alias onto the next window's first
   sample; excluding it keeps the path within the half-open
   interval `[0, 1)`. The convention is symmetric with the
   half-open `[t_start, t_start + T)` window definition used by
   `build_window`.

5. **Lead-lag formulation (Morrill et al. 2021 §3.2).**
   Of the several lead-lag variants in the literature, used the
   "twice-sampled" form: for a 1-D series `x = (x₀, …, x_{n−1})`,
   output a path of length `2n − 1` whose values at index
   `j ∈ {0, …, 2n−2}` are

   - `j = 2k` (even, `k = 0, …, n−1`): `(x_k, x_k)`
   - `j = 2k + 1` (odd, `k = 0, …, n−2`): `(x_{k+1}, x_k)`

   This is the form Morrill et al. recommend for finite-data
   feature extraction (their §3.2; they call it "lead-lag with
   matching endpoints"). It guarantees the first and last sample
   points coincide on the diagonal — `(x₀, x₀)` and `(x_{n−1},
   x_{n−1})` — so the lead-lag transform is endpoint-preserving,
   and the lifted path's signature picks up the quadratic
   variation of the original series at level 2. For a 2-D input
   of shape `(n, d)` (e.g. the time-augmented path) the transform
   is applied per channel and the columns are laid out in
   **Morrill's block form** — leads in columns `[0, d)`, lags in
   `[d, 2d)` — i.e. `(lead₀, lead₁, …, lead_{d−1}, lag₀, lag₁,
   …, lag_{d−1})`. (The original chunk-1 commit used a per-channel
   interleaved layout; this was switched to the block form on
   2026-05-07 in the reference-paper-verification round to match
   Morrill et al.'s `S(R^{2d})` notation byte-for-byte. Both
   layouts are permutation-equivalent for sig-MMD purposes; see
   the dated entry below.)

   The other common form (length `2n`, Lyons-Yam-Ni "Markov
   lead-lag") was not adopted: its endpoint structure makes the
   first-sample equality test in `tests/paths/test_transforms.py`
   harder to express, and the proposal does not require any
   property unique to it.

6. **Active-egg filter is permissive — Phase 5 may want to tighten it.**
   `Window.egg_ids` includes any egg with at least one non-null
   second in the window. That is the right policy for Phases 3 and
   4 (which collapse to a single network path that already
   re-weights via `valid_mask`), but it is **permissive for
   Phase 5's pairwise-kernel computation**: a near-fully-null egg
   contributes a path that is mostly imputed-zero increments and
   produces a small-norm signature whose pairwise kernels are
   dominated by the few real seconds. Forward-looking note for
   the Phase 5 chunk: consider gating per-egg participation on a
   density threshold computed from `valid_mask.mean(axis=0)`
   (e.g. require at least 50 % non-null seconds for an egg to
   enter the kernel matrix). The threshold is not pre-registered
   — it would be a Phase 5 design decision, documented here when
   that chunk lands. Phase 2 itself stays permissive so the
   blinding-relevant code path (Phase 4 anomaly scan) does not
   inherit Phase 5's egg-selection heuristics.

7. **Pipeline ordering for the network path: average → cumsum.**

## 2026-05-07 — Second chunk: signature computation

### Scope of this commit

Implement `truncated_signature`, `phi_scaled_signature`,
`signature_levels`, plus the `word_index` helper, in
`src/gcpsig/paths/signature.py`. Identity-based correctness checks
(Chen, time-reversal, shuffle, Brownian Lévy area) live in
`tests/paths/test_signature.py`.

### Decisions and notes

1. **Locked-depth gate is enforced at the API.**
   `truncated_signature`, `signature_levels`, and
   `phi_scaled_signature` all reject `depth ∉ {4, 5, 6}` with a
   `ValueError` referencing pre-reg §6.1. The mathematical-identity
   tests therefore use depth 4 or 5 even when the property they
   probe (e.g. shuffle at level 2) only requires depth ≥ 2 — they
   probe the property *inside* a locked-depth signature so the
   public API is exercised end-to-end.

2. **Level-block-size formula.** Verified empirically that
   `iisignature` orders the flat output as
   `[level 1 | level 2 | … | level L]` with level n contributing
   exactly `d^n` entries in lexicographic word order over
   `{1, …, d}^n`. `iisignature.siglength(d, L) = Σ d^n` is checked
   in `_level_offsets` and pinned in `test_level_offsets_formula`
   for `(d=2, L=5)`. The straight-line analytical signature (level
   2 = `(a²/2, ab/2, ab/2, b²/2)`) further pins the ordering.

3. **φ-scaling matches the literal pre-reg formula `c^n`.**
   Pre-reg §6.1: "weight signature level n by `c^n`". This is the
   natural interpretation of "φ-scaling" in the truncated-signature
   literature; some papers use `c^n / n!` to compensate for the
   factorial decay of signature components, and the
   `docs/papers/alden_2025_phi_signature_mmd.pdf` source could not
   be parsed in this environment to cross-check the exact form. If
   the Alden 2025 convention turns out to include the factorial
   denominator, the difference becomes a pre-registered-amendment
   item (`docs/amendments.md`); the implementation here matches
   `pre_registration.md` literally and is the binding spec until
   amended.

4. **Time-reversal identity tested in 1-D only.** For 1-D paths
   the level-`n` signature is `Δ^n / n!`, so reversal flips sign
   exactly by `(−1)^n`. For multivariate paths the analogous
   identity is the antipode in the shuffle Hopf algebra and is
   not the trivial component-wise `(−1)^n` flip. The 1-D test pins
   correctness against the analytical `v^n / n!` value
   (zero-error agreement); the multivariate test asserts the
   robust corollaries that survive (level-1 sign flip, level-2
   antisymmetric-part sign flip) and serves as documentation of
   what does and does not generalise. A full antipode test for
   the lead-lag-augmented paths is *not* implemented because the
   lead-lag transform itself swaps the lead and lag streams under
   reversal of the underlying series, complicating the identity in
   ways that would require encoding the Hopf-algebra antipode
   inline.

5. **Empirical numerical agreement (committed seeds).**
   - Chen's identity, `d ∈ {2, 3}`, `L ∈ {4, 5}`:
     `max |sigcombine(left, right) − sig(full)| ≈ 1–10 × 10⁻⁶`
     (limited by `iisignature`'s internal float summation, not by
     algebraic correctness).
   - Time-reversal, 1-D, `L = 4`: zero error vs analytical
     `v^n / n!`.
   - Shuffle product, 4 distinct word pairs at level 2 and 4:
     `≤ 4 × 10⁻¹⁴` (machine precision).
   - Brownian Lévy area, `N = 1000` paths of length `n = 300`:
     sample variance of `S^{(1,2)} − S^{(2,1)}` = 96 427 vs
     expected `n(n − 1) = 89 700` (relative error 7.5 %, well
     inside 5σ where σ ≈ 4 011 under the Gaussian SE
     approximation). The discrete formula `n(n − 1)` differs from
     the continuum BM value `T² = 90 000` by `1/n ≈ 0.3 %` —
     also pinned in the test.

## 2026-05-07 — Reference-paper verification (no code changes)

Read `docs/papers/alden_2025_phi_signature_mmd.pdf` (King's College
London arXiv:2506.01718v1) §2.3–2.5 and `docs/papers/morrill_2021
_generalised_signature_method.pdf` §3.1 to confirm the chunk-2
implementation matches the cited definitions. Findings:

### 1. Alden et al. 2025 — φ-scaling

Alden defines (page 9) the φ-signature kernel as

> `k^φ_Sig(x, y) := ⟨Φ_Sig(x), Φ_Sig(y)⟩_φ` for a weight function
> `φ: N ∪ {0} → R+`, where the inner product weights the level-`m`
> bilinear form by `φ(m)`.

and (page 10–11, Lemma 2.9 / Corollary 2.10) ties this to path
scaling:

> `k_Sig(√θ · x, √θ · y) = k^φ_Sig(x, y)` where `φ(m) = θ^m`.
> "If both paths are multiplied by the scalar √θ, the inner
> product ⟨·, ·⟩_m corresponding to level `m` is scaled by a
> factor of `θ^m`. ... scaling by √θ is equivalent to
> re-weighting the signature terms of level `m` by `θ^m`."

The pre-registration §6.1 says: "weight signature level n by `c^n`".
There are two consistent readings:

- **(A) Feature-vector reading:** multiply each level-`n` flat
  signature entry by `c^n` (what `phi_scaled_signature` does).
  The resulting linear sig-MMD weights level-`m` cross terms by
  `c^{2m}`. Mapped onto Alden's notation this is the φ-kernel with
  `φ(m) = c^{2m} = (c²)^m`, equivalently a path scaling by `c`.
- **(B) Kernel-weight reading:** Alden's `φ(m) = c^m` directly.
  In feature-vector terms this requires multiplying level-`n`
  entries by `c^{n/2}` (so that the linear-kernel cross term
  becomes `c^m`), equivalently a path scaling by `√c`.

Two pieces of evidence point to **(A)**:

1. Pre-reg §6.1 explicitly says "**linear kernel on the φ-weighted
   signature feature vectors**". The phrase "φ-weighted feature
   vectors" reads naturally as a feature-space multiplier — i.e.
   the vector itself has been scaled, then a plain linear inner
   product is taken.
2. The locked grid `c ∈ {1.0, 1.5, 2.0, 3.0}` matches Alden's
   experimental "scaling factor" range (her Fig. 5 uses up to
   ~3 for Brownian-motion experiments, up to ~6 for GARCH).
   Alden varies the *path-scaling factor*; reading (A) makes the
   pre-reg's `c` equal Alden's experimental scaling factor.

Conclusion: the implementation matches reading (A), which is the
natural reading of the pre-reg text and aligns with Alden's
empirical conventions. **No discrepancy and no code change.** A
diagnostic note worth writing down:

> The "φ" in the pre-reg is the *feature-vector multiplier*, not
> Alden's *kernel weight* `φ(m)` per se; the two differ by a
> square (`c^n` feature multiplier ⇒ `c^{2n}` kernel weight ⇒
> path scaling by `c`). Anyone trying to reproduce Alden's `θ^m`
> kernel-weight numbers from our `phi_scaled_signature` should
> use `θ = c²`, not `θ = c`.

**Paper-writing reminder.** When the methods section of the final
paper is drafted, state the `c²` ↔ `θ` correspondence explicitly
so that a reader who lifts a number from one of Alden's figures
can map it onto our `phi_scaled_signature(path, depth, c)`
without re-deriving the relationship. Recommended phrasing: "Our
φ-scaling parameter `c` is the path-scaling factor; in the
notation of Alden et al. (2025) §2.4 this corresponds to the
φ-signature kernel with weight function `φ(m) = c^{2m}`, or
equivalently `θ = c²` in their Lemma 2.9 / Corollary 2.10." This
is a paper-writing reminder, not a code change.

### 2. Morrill et al. 2021 — lead-lag

Morrill defines (page 4 and page 12, "single lag of a single
timestep") the lead-lag transform as

> `φ(x) = ((x₁,x₁), (x₂,x₁), (x₂,x₂), (x₃,x₂), (x₃,x₃), …,
> (xₙ,xₙ)) ∈ S(R^{2d})`

with each `x_k ∈ R^d` and the pair `(x_a, x_b)` interpreted as
the **concatenation** of two `d`-dimensional vectors into a
`2d`-vector — leads in the first `d` columns, lags in the last
`d`. Length `2n − 1`; even positions carry `(x_k, x_k)`, odd
positions carry `(x_{k+1}, x_k)`.

The implementation in `gcpsig.paths.transforms.lead_lag` follows
**Morrill's block ordering literally**: leads in columns
``[0, d)``, lags in columns ``[d, 2d)``. For `d = 1` this reduces
to columns `(lead, lag)` and is byte-identical to the
"per-channel interleaved" alternative; for `d ≥ 2` the two
orderings differ by a fixed column permutation (`σ = (0)(1, 2)(3)`
for `d = 2`, generalising). For `x_1 = (1, 100)`, `x_2 = (2, 200)`,
`x_3 = (3, 300)` the implementation now emits

| Row | Output                |
|-----|-----------------------|
| 0   | `[1, 100, 1, 100]`    |
| 1   | `[2, 200, 1, 100]`    |
| 2   | `[2, 200, 2, 200]`    |
| 3   | `[3, 300, 2, 200]`    |
| 4   | `[3, 300, 3, 300]`    |

— exactly Morrill's `R^{2d}` concatenation pattern.

### Does the column-ordering choice matter?

**Functionally, no, for any test in the pre-registered protocol.**
The locked sig-MMD pipeline applies a fixed coordinate permutation
to every path identically (event and baseline alike), and every
downstream operation in the pre-reg is invariant under such a
permutation:

- The level-`m` signature `S^{(i_1,…,i_m)}` is permuted to
  `S^{(π(i_1),…,π(i_m))}` — same multiset of values, reindexed.
- Linear MMD is invariant under any orthogonal feature
  transformation, including permutations.
- RBF MMD with the median-heuristic σ depends only on Euclidean
  distances, also permutation-invariant.
- L2-regularised logistic regression (Test C) is rotation-
  invariant; AUC is invariant.
- The level-block decomposition (Test B) sums squares within each
  level; permuting within a level leaves the per-level MMD²
  unchanged.

So all four tests (A, B, C, E plus Phase 4 / 5 downstream) yield
bit-identical numerical results between Morrill's block ordering
and the per-channel-interleaved alternative.

### Convention adopted: Morrill et al. 2021 §3.2 block ordering

We chose **block ordering** (leads in `[0, d)`, lags in `[d, 2d)`)
over the per-channel interleaved alternative for byte-fidelity to
the cited paper: anyone reading Morrill side-by-side with the
code now sees the same column layout. The change is a 4-line
edit in `lead_lag`; the multi-channel tests that previously
checked the interleaved layout were updated to read columns
`[c]` (lead) and `[d + c]` (lag) per channel rather than
`[2c]` and `[2c + 1]`.

**Tests updated** as part of this convention switch — every change
is a column-index reinterpretation, not a behaviour change:

- `tests/paths/test_transforms.py::TestLeadLag::test_multivariate_block_ordering_columns`
  — renamed from `test_multivariate_per_channel_columns_interleaved`;
  expected matrix rewritten as Morrill's `[lead_ch0, lead_ch1,
  lag_ch0, lag_ch1]`.
- `tests/paths/test_transforms.py::TestLeadLag::test_per_channel_independence`
  — column indices changed from `(2c, 2c + 1)` to `(c, d + c)`.
- `tests/paths/test_window.py::TestWindowPaths::test_time_coordinate_range`
  — `tau_lag` re-read from column 2 (was column 1; under block
  layout column 1 is `S_lead`).
- `tests/paths/test_window.py::TestWindowPaths::test_per_egg_path_endpoints_are_zero_at_start`
  — second-zero assertion moved from `p[0, 1]` (was `τ_lag`) to
  `p[0, 2]` (now `τ_lag` under block layout).
- `tests/paths/test_window.py::TestNullArchiveSanity::test_null_network_path_displacement_small`
  and
  `tests/paths/test_window.py::TestNullArchiveSanity::test_signal_archive_drifts_more_than_null`
  — `S_lead` re-read from column 1 (was column 2; column 2 is
  `τ_lag` under block layout).

No test asserted any fact that depended on the *contents* of the
lead-lag output beyond "column `j` carries channel `…`"; once the
column-index map was updated, all assertions still hold and the
suite is green (303 passed, 3 xfailed — unchanged from before
the switch).

## 2026-05-08 — Signature chunk: provenance and verification round

For project-history clarity: signature computation
(`src/gcpsig/paths/signature.py` and `tests/paths/test_signature.py`)
was implemented earlier in the development arc, before the
reference-paper-verification and lead-lag-block-ordering rounds.
A subsequent prompt re-issued the same signature-chunk spec from
scratch; rather than silently re-implementing, the existing chunk
was audited against the new spec text and the four small
deltas were reported back. Three of those deltas were
documentation-only (a comment distinguishing
`iisignature.sigjoin` from `sigcombine`, a comment explaining why
`rtol = atol = 1e-6` is the achievable Chen-product tolerance,
and a one-line parametrize extension covering `(d=3, depth=5)`
in the Chen test). The fourth was a generic shuffle-product
enumerator (`_shuffle_product`) plus a randomised-pair test
running the shuffle identity on 12 deterministic-seeded
`(I, J)` pairs in addition to the four hand-enumerated cases.

**No functional change to `signature.py`**; the verification
round left the production code byte-identical and added two
tests (the `(d=3, depth=5)` Chen parametrize case and the generic
shuffle test). Pinning this here so a future re-read of the
diagnostics file shows that the signature chunk reached its
final form via two passes — initial implementation, then a
later verification-only audit.

---

## 2026-08-04 — Cross-library check: pySigLib vs iisignature

`CLAUDE.md` had claimed since the initial scaffold that "if pySigLib is installed, an
optional cross-library check runs in CI." No such test existed, and there was no CI. The
sentence was first corrected to say so, then made true: `tests/paths/test_cross_library.py`,
the `crosslib` extra, and a dedicated CI job.

**What was measured.** iisignature 0.24 against pySigLib 3.1.0, over 48 configurations —
four path families (`gaussian`, `brownian`, `line`, `cumsum-drift`) × `d ∈ {2, 3, 4, 7}` ×
`L ∈ {4, 5, 6}`. Statistic: `max|reference − candidate| / max|reference|`.

| | worst scale-relative deviation |
|---|---|
| all 48 configurations | **2.646e-15** |
| Study 2 frozen config (`d=4, L=5`, dim 1364), gaussian | 1.18e-15 |
| same, `cumsum-drift` (largest magnitudes, max\|a\| ≈ 4e3) | 5.18e-16 |

Both libraries emit `sum(d**n for n in 1..L)` entries in the same word order with the
level-0 scalar dropped; pySigLib's `scalar_term=True` adds exactly one leading `1.0`.
So the two agree at float64 round-off, and `_TOL = 1e-11` (~4000× headroom) was set from
this rather than guessed.

**Why the statistic is not elementwise `np.allclose`.** Signature entries within one vector
span many orders of magnitude — level-`n` components decay roughly like `1/n!` — so an
elementwise relative tolerance is dominated by near-zero entries where relative error is
meaningless. Deviation relative to the vector's scale is the quantity that matters for a
feature vector consumed whole.

**Detection power, measured not assumed.** Against `d=4, L=5`:

| mutation | deviation | verdict at 1e-11 |
|---|---|---|
| agreement (baseline) | 6.32e-16 | pass |
| level-2 block reversed | 7.08e-02 | **fail** |
| two adjacent level-2 words transposed | 3.05e-02 | **fail** |
| one entry perturbed 1e-10 relative | 1.00e-10 | **fail** |
| one entry perturbed 1e-11 relative | 1.00e-11 | pass (at the boundary, as designed) |

Mutation-testing the check itself: forcing `scalar_term=True` (the level-0 convention bug)
fails **52 of 53** tests; widening `_TOL` to 1.0 to make the comparison vacuous fails
`TestCheckHasPower::test_tolerance_detects_realistic_faults`. The check cannot be quietly
neutered by loosening its own tolerance.

**What this does NOT establish.** It is a *secondary* guard and is documented as one. Two
libraries implementing the same textbook recursion can share a misreading of the
convention, in which case agreement confirms nothing — the mathematical identities (Chen,
shuffle, time-reversal, Brownian reference) remain the primary validation of iisignature,
exactly as `CLAUDE.md` "Cross-validation strategy" says. What the check *does* cover is the
hazard those identities structurally cannot: Study 1 computes `d=4, L=5` signatures on the
CPU via iisignature while Study 2 computes the same frozen configuration on the GPU via
pySigLib, so a word-ordering or level-0 disagreement would split the two studies silently.
It also does not test pySigLib's **CUDA** path — CI runs the CPU build, and the GPU build is
what Study 2 will actually use. Agreement on CPU is necessary, not sufficient, for that.

**Dependency note.** The `crosslib` extra pulls torch and the CUDA runtime (+27 packages in
`uv.lock`). Verified before adding: it moves no pinned version — numpy 2.4.6, pandas 3.0.3,
scipy 1.17.1, pyarrow 24.0.0, iisignature 0.24 all unchanged — and `uv sync --extra dev`
installs none of them. Nothing under `src/` imports pySigLib; the locked protocol is
untouched.
