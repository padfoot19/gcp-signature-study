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

---

## 2026-08-24 — The origin restart reached one of four implementations of the §5.1 lift

Basis for `docs/amendments.md` 2026-08-24 (second entry). Surfaced by the external code
review of `src/gcpsig/paths/` (`review/study1-paths-signature`, finding F1), verified
independently before adoption. Everything below was measured in the pinned environment
(numpy 2.4.6, iisignature 0.24, Python 3.11).

### What was measured, and why these numbers and not others

The 2026-08-19 entry recorded that the origin restart changed "one implementation" and that
"every consumer routes through it". Four implementations of §5.1 steps 3–5 existed. The
question this record answers is therefore two-part: **how much does the un-restarted lift
discard**, and **is the whole-window echo the `m = 1` case the binding documents call it**.

Geometry: the locked `T = 900` s window, headline depth `L = 5`, `N = 30` eggs — the §5.3
production geometry, not a reduced fixture, because the quantity of interest scales with
`1/T` and a short window would overstate it. Null trial sums, `Binomial(200, 0.5)` moments.
**12 seeds**, reported as median with range, because the relative gap is draw-dependent and a
single seed would read as a constant.

Perturbation: **second 0 of every egg set to 200**, the maximum attainable trial sum. This is
deliberately extreme. The claim under test is *exact invariance*, not sensitivity — an
absurd perturbation that moves the feature by float noise is the evidence, and a realistic
one would leave the reader unable to distinguish "discarded" from "small".

### Result 1 — the window's first second was discarded exactly

Signature scale for reference: median `max|S| = 2.1×10⁶`.

| construction | ‖Δsig‖ pre-restart | range | ‖Δsig‖ post-restart |
|---|---|---|---|
| `Window.network_path` | 1.9×10⁻⁸ | 9×10⁻⁹ – 8×10⁻⁸ | 3.7×10⁸ |
| `Window.per_egg_paths` (one egg) | 7.2×10⁻⁹ | 3×10⁻⁹ – 2×10⁻⁷ | 3.7×10⁶ |

Sixteen orders of magnitude. This is float noise against a 2.1×10⁶-scale feature, i.e. exact
invariance — the same signature the 2026-08-19 entry recorded for the sub-path map, and for
the same reason: a signature is translation-invariant, so a path whose cumulative sum starts
at `z₁` carries `T − 1` increments and its first second only sets an origin.

### Result 2 — the whole-window echo was not the `m = 1` case

Four documents call it that (`pre_registration.md` §5.1, `proposal_v2.tex` §5.1,
`paths/features.py`, `supervised/test_d.py`). Measured gap between
`truncated_signature(network_path())` and `subpath_expected_signature(net, tau=T)`, relative
to `max|S|`:

**median 6.9 %, range 2.9 – 15.9 %** over the same 12 seeds.

Decomposing it: restoring the origin *alone* closes the gap to **exactly zero**
(`np.array_equal` on the full 1364-dimensional feature). The τ-endpoint difference — the
whole-window path's time channel stopping at `(T−1)/T` where the sub-path map reaches 1.0 —
is **not a second, independent divergence**: it is the arithmetic shadow of the missing
point. `T + 1` points spanning `T` seconds put the last τ at exactly 1. One defect, one line.

That decomposition is the load-bearing measurement here, and it is why the fix was adopted
rather than the documents corrected: the code was one point away from the construction four
binding documents already specify.

### What this does *not* establish

- **It says nothing about the primary construction.** `subpath_expected_signature` is
  byte-identical before and after the refactor (verified). The §9 gates, the `c = 0.5`
  selection, ρ\*, the §9.2 threshold and the §7.6 level-share cuts were all measured on it and
  are untouched; the 2026-08-24 (first entry) re-run stands.
- **It does not show the un-restarted echo was materially wrong as a *report*.** One second in
  900 is ~0.11 % of the increments. The 16-orders-of-magnitude gap demonstrates *invariance*,
  not *materiality*, and reading it as severity would overstate the case. What was materially
  wrong was the `m = 1` claim, at 6.9 %.
- **It is measured on null synthetic data only.** No real-archive window entered any number
  above; the archive has been inaccessible for the repository's life
  (`docs/freeze_provenance.md` §2).
- **The 12-seed range is a spread, not a confidence interval.** No distributional claim is
  made about the 2.9 – 15.9 % gap; it is reported to stop a single seed being read as a
  constant.

### The defect this record exists to prevent recurring

Not the missed edit — the **duplication that made it possible**: four copies of three lines,
with no test comparing any two of them, so a green suite could not tell a fixed
implementation from an unfixed one. All four now route through
`gcpsig.paths.transforms.lift_to_path`. The guards added are at the **call sites**
(`TestEverySecondEntersTheWindowPaths` exercises the two `Window` constructors, not
`lift_to_path`), because a primitive with the property proves nothing about a constructor
that does not call it — `docs/testing_instructions.md` §2.5, the rule this incident is now
the second example of. Mutation-checked both ways: restoring `window.py`'s own copy of the
lift fails 5 tests; removing the origin restart from `lift_to_path` fails 6.

---

## 2026-08-24 (second entry) — a window can be empty of data without being empty of eggs

From the same review of `src/gcpsig/paths/` (findings F2, F3, F4). Three findings, one
defect: **`egg_ids` is computed from the rows read, before the reindex onto the whole-second
grid; `valid_mask` is computed after it.** When the two disagree the window reports active
eggs while holding no measurement, and every guard in the codebase passes it through.

### Why the existing guards do not catch it

Both live consumers already refuse a window with no data, and **both test `egg_ids`**:

| consumer | guard | behaviour |
|---|---|---|
| `gcpsig.anomaly.scan` | `if len(window.egg_ids) == 0: return None` | skip, counted in `n_skipped_windows` |
| Study 2 sweep provider | `if not window.egg_ids: raise ValueError` | refuse — "no silent exclusion" |

The review reported that "nothing downstream ever applies a minimum-coverage threshold".
That is not quite right, and the correction matters: the guards are not *missing*, they are
checking a quantity computed on the wrong side of the reindex.

### Measured — a one-microsecond shift defeats both

One-day pseudo-archive, three eggs, `T = 900` s, `t_start` at 12:00:00 versus 12:00:00.000001:

| `t_start` | `egg_ids` | coverage | scan guard fires | provider guard fires | §5.1 feature |
|---|---|---|---|---|---|
| aligned | `(1, 2, 3)` | 1.00 | no | no | finite, 1364/1364 non-zero, max 3.553 |
| **+1 µs** | `(1, 2, 3)` | **0.00** | **no** | **no** | finite, 62/1364 non-zero, max 1 |

The second row is an outage entering the analysis as an observation, carrying the
deterministic straight-line-in-τ signature that *every* zero-coverage window shares. If
outages fall unevenly between event and baseline sets, the two-sample MMD separates the
groups on data availability. Any event timestamp carrying microseconds reaches this —
`datetime.fromisoformat` on a registry string with fractional seconds, a ns-precision
`pd.Timestamp`, `datetime.now(timezone.utc)`.

### Measured — the year boundary, second route to the same state

Archive holds 2020 only; a 120 s window from 2020-12-31T23:59:00Z returned **without error**
at `valid_mask.mean() == 0.50`, seconds 60–119 all NaN, `network_z_series()[60:]` exactly
0.0 — the path simply flatlines. The docstring promised `FileNotFoundError` "if no
{YYYY}.parquet file exists for any year the window touches" and the code raised only when
*every* year was missing. New Year's Eve is a canonical GCP formal-event window.

### The fixes, and the one they nearly introduced

1. **`t_start` must lie on the whole-second grid** — checked in nanoseconds, since
   `pd.Timestamp` subclasses `datetime` and carries precision `.microsecond` truncates.
2. **Any missing year is fatal**, not just all of them.
3. **The invariant is asserted**: active eggs with no valid measurement raises, catching any
   *other* route to the disagreement rather than assuming the two above are exhaustive.

The strict year check would have introduced an off-by-one: `years` ran to `t_end_utc.year`,
so a window ending exactly at 2016-01-01T00:00:00Z would have demanded `2016.parquet` for a
year it never reads — making the last window of the archive unbuildable, a fix worse than the
defect. The interval is half-open, so the range now ends at `(t_start + duration - 1s).year`.

The distinction the check must preserve, and does: a missing **file** is a gap in the
archive; missing **rows** inside a year that is present is a genuine outage, and §5.1's
z = 0 imputation is justified for the second and not the first. Verified both ways.

### What this does *not* establish

- **No coverage threshold is set.** `Window.coverage` was added as a *fact* — a window with
  1 valid second in 900 still passes every guard here, and choosing a minimum would be a
  §5.3 pre-registration matter, not an implementation choice. That question is open.
- **No protocol quantity moves.** These are guards on inputs that previously produced
  silently-wrong windows; no window that was admissible before is inadmissible now, on any
  archive whose timestamps sit on the second grid.
- **Synthetic archives only.** The real archive remains inaccessible
  (`docs/freeze_provenance.md` §2), so whether it contains off-grid timestamps is untested.
  The invariant will say so loudly if it does.

### A test-design trap this round walked into

The first version of the `t_start` tests asserted `pytest.raises(ValueError)` against a real
archive — and **passed with the guard deleted**, because the zero-measurement invariant
downstream raises `ValueError` too. All 47 tests stayed green under that mutant. Two guards
that produce the same exception type are not distinguished by a test that asserts the type.
The fix was to run the `t_start` tests against an **empty archive directory**, where the two
outcomes differ by type: with the guard, `ValueError` before the archive is consulted;
without it, `FileNotFoundError` from the year check — plus the mirror test that an *aligned*
start does reach the year check, so a guard rejecting everything would not pass either. All
four mutants (`t_start` guard, strict year check, half-open year range, invariant) are now
killed.

---

## 2026-08-25 — four guards that were documented but not implemented

Review findings F6, F7, F10, F11 from `review/study1-paths-signature`. All four are guards on
contracts the code already stated; **no protocol quantity moves and no amendment is owed** —
nothing that was admissible before is inadmissible now, and no computed value changes.

| # | contract | what it did instead |
|---|---|---|
| F6 | `Window` arrays are `(duration_seconds, len(egg_ids))` | unenforced: `rows ≠ duration_seconds` silently rescaled the τ channel; `egg_ids` too long raised a bare `IndexError` from a NumPy column index |
| F7 | `eq=False` "makes `w1 == w2`, `hash(w)`, `w in windows` stop failing" | left `object.__eq__`, so all three used **identity** — a loud error traded for a silently wrong answer |
| F10 | `require_prereg_c` gates the §9.1 φ-grid | `bool` subclasses `int` and `True == 1.0`, so `require_prereg_c(True)` passed |
| F11 | `phi_weight` is "row-for-row identical" to `phi_scaled_signature` | `_level_offsets` had no depth guard: `depth = 0` gave `IndexError`, `depth = -3` silently returned `[]` |

**F6.** The dangerous case is not the one that crashes. With fewer rows than
`duration_seconds`, `network_path` hands `time_augment` a `T` that disagrees with the series
length, and τ is a **signature coordinate** — measured: 30 rows against
`duration_seconds = 60` put τ at 0 → 0.483 rather than 0 → 1, moving every level of every
feature. Hand-built windows (`parquet_dir=None`) are a documented path used by the §9 Phase-5
calibration, so nothing upstream validates them.

**F7.** Equality is now by content, with `equal_nan=True` — a null trial is part of a
window's identity, so two windows with `NaN` in the same cells are the same window. `__hash__`
covers the immutable metadata only: equal windows necessarily agree on it, so the contract
holds, while hashing the arrays would mean `tobytes()` on ~100 kB per window and `NaN` has no
single bit pattern, so a content hash could disagree with an `equal_nan=True` `__eq__`. The
same fix was applied to `acquisition.parse.RawDayData`, which has the identical shape — the
single change outside `paths/` in this round, made because nothing compares or hashes it, so
nothing could break.

**F10.** `configs/registered.yaml` is read by PyYAML, where an unquoted `phi_c: yes` / `on` /
`true` parses to Python `True`. The gate passed, `float(True) ** n == 1.0` executed the
c = 1.0 configuration, and the recorded selection read `True`. `np.bool_` is rejected
separately: it is **not** a subclass of `bool` under NumPy 2.x, so an `isinstance(c, bool)`
check alone would still admit `np.True_`.

**F11, and the correction to the first attempt.** The obvious fix — enforcing the
pre-registered `{4, 5, 6}` in `phi_weight` — was implemented, then **reverted**: it broke a
Study-2 sweep test that legitimately exercises `depth = 1` on a small fixture. `phi_weight`
re-weights an already-computed matrix rather than computing a pre-registered object, so the
`{4, 5, 6}` restriction belongs where the depth is *chosen* (`truncated_signature`) — the same
reasoning `LOCKED_PHI_C_GRID` already records for not enforcing the c-grid at the primitive.
What was genuinely wrong is the shape contract, and that is what is now guarded.
`truncated_signature_dim` — added earlier so the dimension formula would have "one home", and
with **zero callers** — now backs `_validate_feature_dim` and `_level_weight_vector`.

### §2.6 caught this round's own tests, twice

Both times the trap was two guards raising the same type:

- The `t_start` tests (2026-08-24) passed with their guard deleted, because the
  zero-measurement invariant downstream also raised `ValueError`. That incident is what
  `docs/testing_instructions.md` §2.6 was written from.
- The F11 test then did it again, hours later: wiring `truncated_signature_dim` into
  `_validate_feature_dim` put a *second* `ValueError` in front of `_level_offsets`, so
  deleting the `_level_offsets` guard left the suite green. Split into two tests — one for
  the public contract through `phi_weight`, one against `_level_offsets` directly, where the
  primitive genuinely *is* a call-site boundary because `event_set_calibration`,
  `era_uniformity` and `supervised.test_c` import it and pass `spec.depth` unvalidated.

All five mutants now die: F6 shape (5 tests), F7 `Window` (2), F10 bool (2), F11 depth (2),
F7 `RawDayData` (1).

### An audit gate was changed, and why that is a correction rather than a weakening

F7 broke `tests/audit/test_numpy_dataclass_equality.py`, which walks every dataclass in the
package and asserts that array-carrying ones do not use the `@dataclass`-generated `__eq__`.
Its assertion was `"__eq__" not in vars(cls)` — while its own docstring said the test "also
passes for a class that hand-writes a correct `__eq__`, which is a legitimate alternative".
It does not: presence, not provenance, was being tested. That is this codebase's §2.1 pattern
(the body asserts something narrower than the name and docstring promise) inside the audit
suite itself.

Changing a gate to admit one's own change is the shape of a bad edit, so the reasoning is
recorded in full. The gate's *stated purpose* is to keep the **generated** method out,
because it raises on ambiguous array truth; a correct hand-written one was always allowed by
that purpose and by the docstring. The assertion now checks provenance —
`__code__.co_filename == "<string>"`, since `dataclasses` builds its methods with `exec`
while a hand-written one carries its real source path — and the hand-written alternative is
no longer taken on trust: each class using one owes a factory returning
`(a, b, c)` with `a == b` and `a != c`, and a second guard fails if a hand-written `__eq__`
appears without one. The result is strictly stronger than what it replaced, which asserted
nothing about whether a hand-written `__eq__` worked.

Verified by mutation both ways: dropping `eq=False` from `anomaly/variance_norm.py` still
fails the gate (1 failure), and the behavioural checks fail if equality is made unconditional
or if `NaN` handling is dropped.

---

## 2026-08-25 (second entry) — a pre-registered robustness arm that could not be run, and an assertion that could not fail

Review findings F9 and F15, the last two on the `paths/` surface. **No protocol quantity
moves and no amendment is owed**: F9 makes an already-pre-registered report *runnable*
without changing what the primary analysis computes, and F15 is a test correction.

### F9 — the §8 out-of-bound arm had no implementation path

`pre_registration.md` §5 (as amended 2026-08-21) **retains** out-of-bound trials
(`|sum − 100| ≥ 45`) in the primary analysis, and `proposal_v2.tex` §9 *(cited as §8, the
decision tree, until corrected 2026-10-08)* lists "out-of-bound
trials — the primary analysis with them retained (default) and excluded" among five
sensitivity analyses that accompany the primary results "whatever they show". `clean.py`
stores the flag; `validate.py` exposes `exclude_out_of_bound` for the Phase-1 Stouffer-Z
reproduction (correctly: GCP itself removes them, so reproducing GCP's number requires it).

`build_window` selected three columns and dropped the flag, so **no Phase 3-5 window could
tell which of its trials were out-of-bound** and the excluded arm could not be run at all.
The docstring of `_read_window_rows` asserted the flags "are not needed downstream".

The evidence that this was a real gap rather than a theoretical one: `alternatives/
timing_archive.py` (§6.9.4) needs the column and carries **its own window type** to get it,
with a comment about "localising the schema dependency" — which is what a missing field on
the shared object looks like from downstream.

*The fix.* `Window` carries `out_of_bound` (optional, `None` = never read, which `__eq__`
treats as distinct from *nothing was flagged*), `build_window` populates it, and
`Window.without_out_of_bound()` returns the excluded arm. Measured on a synthetic archive
with ten planted flagged trials: primary coverage 1.0000 with the raw 147.0 values retained;
excluded arm coverage 0.9444 with those cells `NaN` and dropped from `valid_mask`; the
primary window unmutated; the two network z-series genuinely different. A window without
flags **raises** rather than returning itself — silently returning `self` would report the
primary analysis as the sensitivity arm.

*What this does not do.* It does not change the primary analysis: retention remains the
pre-registered default, and the excluded arm is the sensitivity. Nothing composes the two
arms into the §8 report yet — registered `implemented_unwired` as
`s1-out-of-bound-sensitivity`, which was **unregistered entirely** before this, like §4.5.
The other four arms of the §8 fixed set are also unregistered and are named as backlog in
that entry rather than quietly covered by it.

### F15 — the Lévy-area "continuity check" was a tautology

`assert abs(expected_var - bm_continuum) / bm_continuum < 1.0 / n_steps + 1e-9` with
`expected_var = n(n−1)` and `bm_continuum = n²` reduces to `1/n < 1/n + 1e-9` — true at
n = 2, 10, 300 and 10⁶. Both sides were arithmetic on the local `n_steps`; neither read
`antisym`, `sample_var`, or anything `truncated_signature` produced. It sat at the end of
the Brownian-reference test, one of the four validation identities `CLAUDE.md` names, where
it read as a third check on the measured result.

It now compares the **measured** variance against the continuum value. Its power is stated
rather than assumed, and measured by mutation on `truncated_signature`: a **1.5× output
scaling fails it; a 1.05× scaling does not** (variance moves ≈ 9,400, inside the 5σ ≈ 30,000
band). So it adds the continuum *anchor*, not detection power — the check above it already
catches everything it catches. It earns its place by stating the Brownian-limit relationship
the class docstring claims, against a value the test actually computed.

### The commitment gate could not name a method

Registering F9's fix required naming `Window.without_out_of_bound`, and
`gcpsig.audit.commitments._symbol_resolves` split on the last dot only — so
`pkg.mod.Class.member` produced a module path of `pkg.mod.Class`, which does not import, and
the symbol read as missing. The silent effect was pressure toward naming the enclosing
class, which is coarser than the gate's purpose: a class resolving says nothing about
whether the promised *method* exists. The resolver now walks the path (longest importable
prefix, then attribute by attribute) and reads dataclass fields from
`__dataclass_fields__`, so a field without a default resolves like one with.

Pinned in both directions, because a resolver returning `True` for everything would make the
entire registry gate vacuous while every positive test still passed. That negative half
immediately earned itself: it caught a regression in the rewrite — the old code returned
`False` for the empty string via `rpartition`, while walking the parts reached
`import_module("")`, which raises `ValueError` rather than `ImportError` and would have
escaped the handler.

---

## 2026-08-25 (third entry) — the type gate was not checking pandas, and lost its stubs from any other directory

Review finding F5. A tooling finding, recorded with this round because that is where it was
found. **No protocol quantity moves and no amendment is owed.**

### The hole

`pyproject.toml` listed `"pandas.*"` under `ignore_missing_imports`, and pandas 3.0.3 ships
no `py.typed` — so the override was live and every pandas symbol was `Any` under `--strict`,
across the eight modules that import it, including `paths/window.py`, `acquisition/clean.py`
and `controls/synthetic.py`. `CLAUDE.md` states "`mypy --strict` in CI".

Reproduced: a probe containing `df.pivot_table(..., aggfnc="first")` (misspelled keyword),
`out.totally_not_a_method()` and `x: int = df.shape` passed with **zero errors**.

### The fix, and what it cost

Adopted `pandas-stubs` (the pandas team's own stub package) plus its stub dependency
`types-python-dateutil`, both in the `dev` extra alongside the existing `types-requests`, and
removed the `pandas.*` override. Measured before committing to it:

- **Zero errors in `src/`.** The production code was already correct; nothing needed changing
  to satisfy the stubs.
- **The lockfile moved by exactly two lines** — the two stub packages. No runtime version
  changed, which is the hazard `docs/optimization_ledger.md` and the review-branch script
  both record (a re-resolve that silently gates the project against different numpy/pyarrow).
  Stub-only packages have no runtime import, so a reproducer is unaffected.
- **Five errors in `tests/`**, all resolved: one from `pq.read_table(...).to_pandas()` being
  `Any` (fixed by typing `to_pandas` in our own pyarrow stub — see below); one from
  `to_dict("records")` being `list[dict[Hashable, Any]]` (a `cast`, since a DataFrame's
  columns may be any hashable and the stub cannot know ours are strings); and three
  `Statement is unreachable`.

Those three were worth chasing rather than silencing. They are a **stub modelling artifact,
not a test defect**: pandas-stubs types a `.loc` scalar as a union of concrete types that
omits the null types, so `assert pd.isna(df.loc[i, "col"])` narrows the value to `Never` and
everything after it reads as dead. Rewritten to `assert df["col"].isna().loc[i]`, which types
cleanly and was verified to give the identical answer on all four rows of a NaN-bearing
fixture.

### What it does and does not now catch

Honest scope, measured on the probe:

| planted error | caught |
|---|---|
| `x: int = df.shape` | yes |
| calling a non-existent method | yes |
| `reindex(indexx=...)`, `groupby(byy=...)` misspellings | yes |
| `pivot_table(..., aggfnc="first")` | **no** |

`pivot_table`'s stub declares `**kwargs: Any`, so unknown keywords pass there specifically —
and `build_window` uses `pivot_table`. The hole is much smaller than it was, not closed.

### The pyarrow stub gained one typed method

`pq.read_table` was stubbed as returning `Any`, so `.to_pandas()` was `Any` and a helper
declared `-> pd.DataFrame` silently returned it — the same class of hole one level down.
`Table` is now a class with a typed `to_pandas` and an `Any` `__getattr__` fallback, matching
the package-level stub's stated philosophy. Making it fully concrete was rejected: ~20 call
sites use `.column`, `.schema`, `.to_pylist` and friends, and turning those from `Any` into
errors is a different piece of work.

### `mypy_path` was resolved against the working directory

`mypy_path = "stubs"` is relative to the **cwd**, not the config file. Verified: running
`mypy --config-file /abs/path/pyproject.toml <file>` from `/tmp` lost the pyarrow stubs and
reported a `no-untyped-call` error that does not exist when the same command runs from the
repo root. Now `$MYPY_CONFIG_FILE_DIR/stubs`, and verified identical from both directories.

This matters beyond convenience: a reviewer or CI step invoking mypy from elsewhere would see
phantom errors, which is exactly the wasted-finding class `scripts/prepare_review_branch.py`
exists to prevent — and that script's own stubs fix, made earlier this round, would not have
helped a reviewer who ran mypy from outside the branch directory.

---

## 2026-09-01 — The §5.1 feature norm, measured, because two docstrings quoted different numbers for it

Found by the `review-claims` lens (finding C7): `mmd/kernels.py` said the production feature
map has ‖x‖ ≈ 7–13 and `mmd/statistic.py` said ‖S‖ ≈ 9–13 — the same quantity, two ranges, each
load-bearing in a *different* "disclosed rather than changed" decision on that surface (the
σ = 1.0 fallback, and the second cancellation site). Both traced to
`docs/mmd_review_2026-08-27.md`, so the disagreement was inside the record, and **neither had a
dated entry** — a number steering two protocol decisions with no citable provenance, against
this project's own measurement-record discipline.

Measured here so both can cite one entry.

**Configuration.** 48 windows — 24 `BinomialNullGenerator` (seeds 0–23) and 24
`InterEggCorrelationGenerator(rho=0.02)` (seeds 900–923); `n_seconds = 900`, `n_eggs = 30`;
net-z via `(Σ trial_sums − 30·100)/√(30·50)`; `subpath_expected_signature` at
`tau = SUBPATH_TAU_HEADLINE = 3`, `depth = 5`, so `d = 1364`. Runtime 0.7 s.

| quantity | min | median | max |
|---|---|---|---|
| raw ‖S‖ | **7.706** | **16.097** | **31.133** |
| φ-weighted ‖S‖ at the locked c = 0.5 | **1.201** | **1.661** | **2.409** |

‖pooled mean‖: **16.171** raw, **1.704** at c = 0.5.

**Both previously quoted ranges were wrong, and both named the wrong object.** The raw upper
end is 31, not 13. More importantly the quantity the kernels and the estimator actually consume
is the **φ-weighted** feature at the locked c = 0.5 — Test A applies φ-scaling before the Gram —
where the norm is 1.2–2.4, not 7–13. The raw range is the right number for a different question.

**What it does to the two decisions it feeds.**

* *The cancellation disclosure (`statistic.py`).* The relevant scale is ‖μ_pooled‖ = **1.70**,
  not the ≈ 10 the docstring assumed. The p-value flip was measured at ‖μ‖ = 1e6, so the
  headroom is about **six** orders of magnitude, not five. The conclusion — disclose, do not
  change the estimator — is unchanged and now rests on a measured number.
* *The σ = 1.0 fallback (`kernels.py`).* σ comes from the median heuristic on the same features,
  so it co-scales; the fallback's cost is that σ = 1.0 is wrong *relative to* a feature scale of
  1.2–2.4 rather than 7–13. The collapse argument survives — at ‖x‖ ≈ 2 with σ = 1.0 the
  off-diagonal RBF entries are still driven toward zero — but the margin is narrower than the
  docstring implied, which is the honest correction.

**What this does not establish.** Synthetic generators only; the archive has been inaccessible
for the repository's life. It fixes the *provenance* defect and the disagreement, not the
question of what real GCP windows look like. And 48 windows bound the range loosely — the max
is a max over 48 draws, not a distributional claim.

## 2026-11-05 — what the seven unsynchronised eggs cost and buy

**Question.** `errors.html` names eggs 100, 103, 107, 108, 114, 1025 and 1026 as "probably off by a few
seconds", and §4.2 now excludes them from Phases 3–5 (`docs/amendments.md` 2026-11-05, third entry).
What does an offset do to the second moments Phase 3 reads, and what does excluding the eggs change?

**The reasoning that came first.** In the discussion that led to the exclusion, the argument was that
an offset of 1–2 s moves a genuine same-second correlation into the lag-1 and lag-2 excesses, so a
real inter-egg correlation could be mislabelled as temporal structure. The mechanism is right. This
measurement shows it is **small at the scale that matters**. See the third table.

**Model.** A network of N eggs with a shared per-second factor at correlation ρ,
`z_i(t) = √ρ f(t − d_i) + √(1−ρ) e_i(t)`, and `Z(t) = N^(−1/2) Σ z_i(t)`. With k eggs at offset d, a
pair of one offset and one on-time egg moves from lag 0 to lag d, and any other pair stays:

    γ₀ = 1 + ρ [k(k−1) + (N−k)(N−k−1)] / N,    γ_d = ρ k (N−k) / N,

and 0 at any other lag. Excluding the k eggs gives `γ₀ = 1 + ρ(N−k−1)`, and no offset gives
`γ₀ = 1 + ρ(N−1)`.

**Run.** `scripts/study1_unsynchronised_lag.py`, seed 20261105, fixed in the script before any
replicate. ρ = 0.05, T = 900, τ_s = 3, L = 5, 400 windows per cell, each through the production
path: `subpath_expected_signature`, then `lag_moment_readout`. ρ is about 90 to 200 times the anchor, so
that a few hundred windows resolve the moments; the moments are linear in ρ, which is what lets
the last table scale them down. The cells differ widely (0.27 against 0 at the moved lag, 1.91
against 2.45 at lag 0), so the comparison could have failed.

| N | case | γ₀ closed / measured | γ₁ closed / measured | γ₂ closed / measured |
|---|---|---|---|---|
| 30 | no offset | 2.4500 / 2.4583 | 0 / −0.0034 | 0 / −0.0032 |
| 30 | excluded (N = 23) | 2.1000 / 2.1069 | 0 / −0.0116 | 0 / 0.0083 |
| 30 | k = 7 at +1 s | 1.9133 / 1.9105 | 0.2683 / 0.2648 | 0 / −0.0057 |
| 30 | k = 7 at +2 s | 1.9133 / 1.9104 | 0 / −0.0035 | 0.2683 / 0.2616 |
| 30 | k = 7 at +3 s | 1.9133 / 1.9081 | 0 / 0.0072 | 0 / 0.0047 |
| 65 | no offset | 4.2000 / 4.1906 | 0 / 0.0128 | 0 / −0.0131 |
| 65 | excluded (N = 58) | 3.8500 / 3.8586 | 0 / −0.0000 | 0 / 0.0043 |
| 65 | k = 7 at +1 s | 3.5754 / 3.5624 | 0.3123 / 0.2937 | 0 / 0.0069 |
| 65 | k = 7 at +2 s | 3.5754 / 3.5734 | 0 / −0.0101 | 0.3123 / 0.3023 |
| 65 | k = 7 at +3 s | 3.5754 / 3.5571 | 0 / 0.0124 | 0 / −0.0052 |

Of the 30 entries, three lie beyond |z| = 1.96 (−2.50, −2.47, −2.35), where 1.5 are expected and three
or more occur 19% of the time, so the closed form stands. An offset of 3 s or more leaves γ₁ and γ₂
clean, because the sub-path carries lags 1 and 2 only (§7.8-A5), but still costs the lag-0 excess.

**What the exclusion trades,** in units of ρ, all seven active:

| N | lag-0 excess, no offset | offset and retained | excluded | excluded vs retained, if offset | excluded vs retained, if not |
|---|---|---|---|---|---|
| 30 | 29.00 | 18.27 | 22.00 | **+20%** | **−24%** |
| 65 | 64.00 | 51.51 | 57.00 | **+11%** | **−11%** |

So the exclusion is **a trade and not a free gain**, and which side applies turns on a fact the data
cannot reveal: under the null there is no signal to align clocks on. What decides it is GCP's own
statement that the eggs are "probably" off and "should be excluded".

**What an offset does to the mechanism readings at the §6.8.7 anchor.** Worst case: all seven active
at one common offset, 450 events, 10 baselines each. The standard errors follow from the null
variances of the sub-path's products: γ̂₁ 0.00202, γ̂₂ 0.00285, the contrast d 0.00303.

| N | ρ_w | moved excess γ_d | z, γ̂₁ at +1 s | z, γ̂₂ at +2 s | z, d at +1 s | size for a resolved DECAYING read | persistence share at +1 s / +2 s |
|---|---|---|---|---|---|---|---|
| 30 | 5.4×10⁻⁴ | 0.00290 | 1.44 | 1.02 | 0.48 | 4.1 × anchor | 0.281 / 0.164 |
| 65 | 2.5×10⁻⁴ | 0.00156 | 0.77 | 0.55 | 0.26 | 7.6 × anchor | 0.139 / 0.075 |

Against §7.8-C2's z = 1.96 and §7.6's persistence cut of 0.5: at the anchor, in expectation, neither
is crossed. The persistence conjunct is not crossed at any size, because the share does not depend on
ρ. The lag reading is contaminated only for an effect several times the anchor. **So the mislabelling
argument is weaker than it was first put.** At the anchor the case for the exclusion rests on the
lag-0 trade above and on GCP's instruction.

**Pinned under-specified choices.** The factor is Gaussian and fresh each second, as generator (ii) is
at this level, with Gaussian trial noise rather than binomial sums. All seven share one offset, and
each window has the same offsets throughout.

**What this does not establish.**
- How many of the seven are active in any window, which sets the true size of everything above. Both
  tables are for k = 7. Several of them may never overlap, and the sidecar's
  `unsynchronised_egg_seconds` will report the share once the archive is cleaned.
- That any of the seven is in fact offset, by how much, or whether constantly.
- The test's power. The tables compare the excess, which drives the level-2 coordinates. Nothing here
  ran §6.1's MMD on these cases.

## 2026-12-10 — the §5.1 feature at τ_s\* = 3 through its exact polynomial form: which map, how close to iisignature, and what a tile costs

**Question.** Amendment 2026-12-10 ([G-2]; decided by the owner the same day, drafted in
`docs/drafts/amendments_2026-12-10_G.md` on `s1-amend-drafts-final` at `743930ee`, not yet applied)
moves every in-memory synthetic calibration's τ_s\* = 3 feature to its exact polynomial form: a fixed
map applied to the mean of the complete sub-paths' monomials of degree ≤ L in the three one-second
steps. The amendment's text leaves three things to measurement. Should the map be fitted to
iisignature, as Phase 4's span is, or derived exactly? How far does the form sit from iisignature?
It was "estimated at about 10⁻¹³ relative and not yet measured". And what does a tile cost each way?
This entry steers the first choice, and its numbers are the evidence for
`docs/optimization_ledger.md` row 27.

**Harness.** `scripts/study1_polynomial_feature_measurement.py`, seed 2026121001, fixed before any
replicate (the dated-measurement exception to `RNG_SEED`). It ran on the laptop (i7-9750H), one core,
pinned with `taskset`, with `OMP_NUM_THREADS = OPENBLAS_NUM_THREADS = MKL_NUM_THREADS = 1`, under
numpy 2.4.6, iisignature 0.24 and Python 3.11.15. Records are in
`results/polynomial_feature_2026-12-10/` (not committed). Every reference value is
`gcpsig.paths.features.subpath_expected_signature`, production's path through iisignature.

**The two maps.**
- *Exact* (`gcpsig.paths.polynomial_feature.polynomial_map`). A sub-path's lift has six linear
  pieces, lead then lag for each second: `(1/3, x_i, 0, 0)` and `(0, 0, 1/3, x_i)`. By Chen's
  identity its signature is the product of their exponentials. Each word's coefficient is an integer
  over `n!·3^t`, found by cutting the word into six consecutive blocks, one for each piece. It is
  converted to float64 by one correctly rounded division. Deriving and checking the map takes under a
  second at each depth, once a process (0.02, 0.2 and 0.9 s at L = 4, 5 and 6 on the loaded laptop).
- *Fitted.* A least-squares fit to iisignature on 500 sub-paths drawn uniform on [−1.5, 1.5], with
  Phase 4's seed, as `feature_span` fits Phase 4's map. At L = 5 it is Phase 4's map exactly.

The two sets of coefficients differ by at most 9.5×10⁻¹⁵ (L = 4), 4.9×10⁻¹⁵ (L = 5) and 6.8×10⁻¹⁵
(L = 6).

**The statistics.** Four are computed for each coordinate, then maximised over coordinates and draws:
- the **absolute** difference;
- the **elementwise relative** difference, over every coordinate whose reference is non-zero;
- the **level-scale** relative difference: the difference over the largest reference in the
  coordinate's level, for each draw;
- the **term-scale** relative difference: the difference over `Σ_k c_k |m_k(x)|`, the sum of the
  magnitudes of the terms the coordinate sums. Every coefficient is non-negative, so this is also the
  feature of the steps' absolute values.

The term scale is what rounding is relative to, however much a coordinate's terms cancel. It is the
statistic that holds a near-zero coordinate to the same standard as the rest. The elementwise
relative difference is reported because the question asked for it, and it is meaningless where the
reference is zero up to rounding.

**Sample.**
- *Windows:* 900 at each depth. That is five laws × three missing-data patterns × T ∈ {60, 300, 900,
  901, 3600}, with 12 windows in each cell.
  - The laws: binomial networks of 10, 30 and 65 eggs, through production's z-score and network
    average; a Gaussian series; and a stress law, 3 × Student-t with 3 degrees of freedom.
  - The missing-data patterns: every second reported; null cells (10% of cells, or for a single
    series 1% of seconds); and outages of 1–30 s.
  - A Gaussian or stress outage holds `NaN`, so the mask's exclusion is exercised.
- *Single sub-paths:* 19,998 at each depth, a third each of uniform, Gaussian and stress.

**Table 1 — each map against iisignature, worst case.**

| L | sample | map | absolute | elementwise rel. | level-scale rel. | term-scale rel. |
|---|---|---|---|---|---|---|
| 4 | windows | exact | 1.6×10⁻⁹ | 2.2 | 4.8×10⁻¹⁵ | 2.9×10⁻¹⁴ |
| 4 | windows | fitted | 2.9×10⁻⁸ | 340 | 6.2×10⁻⁹ | 8.1×10⁻⁹ |
| 4 | sub-paths | exact | 6.0×10⁻⁸ | 0.88 | 1.8×10⁻¹⁵ | 4.2×10⁻¹³ |
| 4 | sub-paths | fitted | 3.6×10⁻⁶ | 44 | 9.4×10⁻⁹ | 1.8×10⁻⁶ |
| 5 | windows | exact | 6.0×10⁻⁷ | 9.6 | 9.4×10⁻¹⁵ | 1.2×10⁻¹³ |
| 5 | windows | fitted | 1.3×10⁻⁵ | 259 | 4.6×10⁻⁶ | 6.1×10⁻⁶ |
| 5 | sub-paths | exact | 3.0×10⁻⁸ | 6.6 | 1.8×10⁻¹⁵ | 6.5×10⁻¹³ |
| 5 | sub-paths | fitted | 3.0×10⁻⁶ | 920 | 1.4×10⁻⁸ | 0.37 |
| 6 | windows | exact | 5.5×10⁻⁵ | 4.7 | 7.9×10⁻¹⁵ | 2.9×10⁻¹⁴ |
| 6 | windows | fitted | 1.5×10⁻³ | 1,593 | 7.7×10⁻⁴ | 5.4×10⁻⁴ |
| 6 | sub-paths | exact | 2.4×10⁻⁶ | 9.7 | 1.9×10⁻¹⁵ | 1.7×10⁻¹¹ |
| 6 | sub-paths | fitted | 8.7×10⁻⁴ | 1.6×10⁷ | 4.1×10⁻⁶ | 1.6×10⁷ |

The large absolute differences are all the stress law's. Its values reach 10⁶ and more, and its
coordinates of degree 6 reach 10¹² and more. Every elementwise relative difference above 10⁻¹² sits
on a reference below 2×10⁻¹⁶ in magnitude, a coordinate that is zero up to rounding. At L = 6, the 64
words that start with a lag letter and alternate lead and lag six times are identically zero for every
sub-path: the lift has no seventh piece to reach them. Both forms return exactly 0 there in every
window and every sub-path. On 2 of the 19,998 sub-paths at L = 6, iisignature also returned an
exact 0 for a coordinate that is not identically zero, where its terms cancelled. The polynomial
form returned a non-zero rounding residue there, which the term-scale statistic counts within its
1.7×10⁻¹¹.

**The choice: the exact map.** It has the smaller difference on every statistic, at every depth and
in both samples, by two to twenty orders of magnitude. The fitted map extrapolates badly outside its
fitting box. That is the stress law's 10⁻⁴ level-scale difference at L = 6. Its bytes, and so a
digest of it, are also those of the LAPACK build that fitted it. The exact map's bytes are the same
on every machine.

**Table 2 — the exact map, by law, worst case over every T and missing-data pattern.**

| L | binomial-10 / 30 / 65 and Gaussian windows: level-scale | the same: term-scale | stress windows: term-scale | sub-paths, Gaussian / uniform / stress: term-scale |
|---|---|---|---|---|
| 4 | ≤ 3.1×10⁻¹⁵ | 2.9×10⁻¹⁴ | 2.9×10⁻¹⁴ | 1.6×10⁻¹³ / 2.4×10⁻¹⁴ / 4.2×10⁻¹³ |
| 5 | ≤ 3.7×10⁻¹⁵ | 2.9×10⁻¹⁴ | 1.2×10⁻¹³ | 3.6×10⁻¹³ / 1.0×10⁻¹³ / 6.5×10⁻¹³ |
| 6 | ≤ 3.2×10⁻¹⁵ | 2.9×10⁻¹⁴ | 2.9×10⁻¹⁴ | 4.5×10⁻¹² / 3.9×10⁻¹³ / 1.7×10⁻¹¹ |

The 2.9×10⁻¹⁴ in every window row is one coordinate, `τ_lag τ_lead τ_lag τ_lead`. It is a constant
of the lift, and iisignature's running sum of 300 equal values drifts from it by about `m·ε`.

**Table 3 — which form is off: each against the exact value.** The exact value is computed in
rational arithmetic from the float steps: each step as the rational it is, the exact monomial means,
and the exact coefficients.
- *Four windows a depth:* binomial-30 with outages at 300 s, binomial-65 with null cells at 900 s,
  Gaussian with outages at 900 s, and the stress law at 300 s.
- *The 40 worst sub-paths of 3,000 stress draws:* the ones on which the two forms disagree most.

| L | windows: iisignature, term-scale | windows: polynomial, term-scale | worst sub-paths: iisignature | worst sub-paths: polynomial |
|---|---|---|---|---|
| 4 | 4.9×10⁻¹⁵ | 3.6×10⁻¹⁶ | 3.1×10⁻¹³ | 4.3×10⁻¹⁶ |
| 5 | 7.5×10⁻¹⁵ | 5.5×10⁻¹⁶ | 1.5×10⁻¹¹ | 4.9×10⁻¹⁶ |
| 6 | 8.2×10⁻¹⁵ | 6.5×10⁻¹⁶ | 5.0×10⁻¹² | 5.7×10⁻¹⁶ |

Where the two forms disagree, it is iisignature that is off. The polynomial form is within 6×10⁻¹⁶ of
the exact value, term-scale, everywhere this measured.

The mechanism is the lift. iisignature receives the cumulative sum and differences it again, so a
step after a much larger one comes back with an error of order `ε·|x₁|`, not `ε·|x₂|`. The polynomial
form reads the steps themselves. In a binomial network the steps are of one order, and the window
rows of Table 2 show it: there the difference is the running sum's 2.9×10⁻¹⁴.

**Against the amendment's estimate.** Its "about 10⁻¹³ relative" holds as a level-scale bound by two
orders of magnitude: 9.4×10⁻¹⁵ at worst. It holds as a term-scale bound on every window drawn: 1.2×10⁻¹³
at worst, from the stress law, and 2.9×10⁻¹⁴ under the laws the harnesses draw. It does not hold
elementwise, on coordinates that are zero up to rounding, where no relative bound can. It is exceeded
term-scale on single stress sub-paths, at 1.7×10⁻¹¹, and Table 3 places that error in iisignature.

**The test tolerance.** `tests/paths/test_polynomial_feature.py` asserts a term-scale difference
below 10⁻¹¹ on binomial networks of 10, 30 and 65 eggs and on Gaussian series. It covers every
missing-data pattern, T ∈ {60, 300, 900, 3600} and L ∈ {4, 5, 6}. The worst measured under those laws
is 2.9×10⁻¹⁴, so the tolerance has about 350× of headroom. The stress law is left out of the test,
since its worst single sub-path at L = 6 is iisignature's own 1.7×10⁻¹¹. Its `TestCheckHasPower`
asserts that the same tolerance catches four faults in the map the feature reads:
- `S^{13}` and `S^{31}` transposed;
- the word order reversed;
- lead and lag swapped;
- one coefficient off by one part in 10⁹.

**Rank and digest.** The map's non-constant rows have rank 25, 44 and 70 at L = 4, 5 and 6. By
degree that is 3 + 6 + 9 + 7, then 3 + 6 + 10 + 14 + 11 (Phase 4's 44, 2026-09-18 in
`docs/phase4_diagnostics.md`), then 3 + 6 + 10 + 15 + 20 + 16. The smallest kept singular value is
3.4×10⁻², 1.3×10⁻² and 4.1×10⁻³ of the largest, and the largest dropped one at most 2.9×10⁻¹⁷ of it.
`polynomial_map` refuses a map of another rank or another digest. The digests:
- L = 4: `a7c812de…`;
- L = 5: `2fd910d0…`;
- L = 6: `4cf61696…`;
- the digest a record will state, over all three: `POLYNOMIAL_FEATURE_DIGEST = 67d2b0fe…`.

**Table 4 — seconds a 900-s tile, one core.** A 65-egg binomial tile with every second reported; the
best of seven timings (five for the slowest column).

| L | iisignature, one call a sub-path (production's path) | iisignature, one call a tile | polynomial, one tile a call | polynomial, 512 tiles a call |
|---|---|---|---|---|
| 4 | 7.06 ms | 1.81 ms | 0.132 ms | 0.059 ms |
| 5 | 12.85 ms | 7.04 ms | 0.154 ms | 0.077 ms |
| 6 | 36.7 ms | 29.6 ms | 0.242 ms | 0.121 ms |

Drawing the tile's trial sums and averaging the network costs 3.61 ms. At L = 5 a batched tile's
feature is 166× cheaper than production's path and 91× cheaper than one iisignature call a tile. After
the change the draw is about 98% of what the feature and the draw cost together.
- The second column is this script's own stacked lift. It agrees with production's path to 10⁻¹²
  relative, and it is not builder A's implementation.
- Two other runs on the shared laptop, under load from other sessions, read up to twice these at
  L = 4. The record is the quiet run.

**What this does not establish.**
- **That any verdict is unchanged.** Everything here compares feature coordinates. A statistic that
  sits within the difference of its cut could still read differently. Amendment [G-2]'s 20-replicate
  check, through each harness's own entry point, is what measures that, and it has not run.
- **Vanda's speed.** The timings are the laptop's. The ratios should carry over; the milliseconds may
  not.
- **Laws beyond those sampled.** A harness drawing steps that differ by many orders of magnitude
  within one sub-path would see larger differences, and Table 3 says they would be iisignature's.
- **The batched form's last bits across machines.** The digest pins the map's bytes. The evaluation
  sums the monomials through a batched matrix product, whose order of summation depends on the BLAS
  build. That is a difference of order ε between machines; within one environment the evaluation is
  deterministic.

## 2026-12-10 (second entry) — §5.1's sub-path feature in one signature call a window: the per-sub-path loop's bytes on every case tested and through every harness that reads it

**Status of analysis at time of measurement:** none on the archive. Synthetic draws and the one real-data fixture (`tests/fixtures/basketdata-1998-08-21.csv`) only. **This entry measures; it moves no registered value.** It is the evidence for the owner's compute cut of 2026-12-10, lever 1 (`docs/optimization_ledger.md` row 28), whose claim class is byte-identical.

**What changed.** `gcpsig.paths.features.subpath_expected_signature` lifted and signed each complete sub-path in a Python loop: 300 calls each of `lift_to_path` and `truncated_signature` for a 900 s window at τ = 3. It now:
- lifts every complete sub-path at once (`gcpsig.paths.transforms.lift_to_paths`), by the same arithmetic: the cumulative sum restarted at the origin, time augmentation over τ, then Morrill's lead-lag;
- signs the stack in one `iisignature.sig` call (`gcpsig.paths.signature.truncated_signatures`);
- sums the rows in sub-path order, one at a time, then divides by their count, as the loop did. It does not use `sum(axis=0)`, whose order numpy does not promise.

`lift_to_path` now routes through `lift_to_paths`, so the origin restart still lives in one place (amendment 2026-08-24). The two functions' checks are kept on the batch: the depth in the locked set, and each path's shape, which every path of a stack shares. Neither function checked for finite values before, and neither does now; a NaN is carried to the same bytes either way.

**Why it can be byte-identical.** iisignature 0.24 runs its single-path routine on each path of a 3-D array in turn, so row i of one call is the call on path i. The lift is the same elementwise arithmetic on a stacked array. The sum is the same additions in the same order. Each step is tested rather than assumed, and iisignature's version is pinned by a test, because the identity rests on that routine.

**The tests** (`tests/paths/test_subpath_batched.py`, 151 cases). The oracle is the loop as it stood at `8ed661db`, copied into the test with the old `lift_to_path` body; neither calls the new code. Every comparison is of shape, dtype and `tobytes()`.
- **The feature.** 72 windows of 900 s, each with its mask and without: binomial and Gaussian trial sums, through production's `z_score` and `network_average`; 10, 30 and 65 eggs; no gaps, 3% null cells, or null cells and 2% of seconds that no egg reports; (τ, L) at (3, 5), (3, 6), (15, 5) and (3, 4). Also windows of 902, 1,000 and 61 s, which τ does not divide; masks keeping one sub-path, the first, the eighth or the last; a float32 series; and a series holding a NaN.
- **The refusals.** Eleven inputs raise the same exception type both ways, compared with `is`; `NoCompleteSubpathError` and plain `ValueError` are both among them.
- **The parts.** Each row of `lift_to_paths` against the old lift, `lift_to_path` against it, and the origin restart; each row of `truncated_signatures` against `truncated_signature` at depths 4, 5 and 6, and the same refusals.
- **Through every harness that reads it**, each run before (the oracle patched in, a spy confirming it ran) and after, on a fixed seed: `period_floors.run_set` (a spread and a pushed injection) and `tile_readings`; `genuineness_validation_period.event_block_sums`; `period_reading.event_block` (a window and a field); `period_battery.read_tile`.
- **On the real day.** `window_feature` on windows of the 1998-08-21 fixture, cleaned by `clean_archive`: four starts at τ = 3 and 15. Also one real tile with seconds 100–104 and 451 taken from every egg, so that sub-windows 33, 34 and 150 are incomplete; the fixture itself has no second that no egg reports.

**Mutation** (`docs/testing_instructions.md` §2.5), at the call site, on the final code, with `__pycache__` cleared and the unmutated file passing first:
- a pairwise sum of the rows: 102 of 151 fail;
- the mask dropped, every sub-path summed: 47 fail;
- `np.sum(sigs, axis=0)`: **survives**, every case equal on numpy 2.4.6. It is an equivalent mutant on this numpy, and the code does not use it because numpy does not promise that order. A test pins that a pairwise order gives other bytes (`TestTheEqualityCanSeeAnOrder`), so the equalities can see an order change.

**Production scale.** One §6.8.6 period replicate, one §9.4 period shared task and one §9.4 sizing task, each run at `8ed661db` and at this branch on one Vanda node at once, with every record compared (`scripts/hpc/bench/study1_compute_cut_ab_vanda.pbs`). The result is recorded below when the job ends.

**Production scale, the result** (Vanda 1732289, node CN-153, batch_cpu; 2026-12-10 18:19 to 2026-12-11 06:38 +08; iisignature 0.24, numpy 2.4.6; old `8ed661db`, new `71d25ce6`; calendar sha256 `6fac79fc…`, the pinned main-set calendar; read by the orchestrator on 2026-12-11).
- **Bytes.** Five files were compared: both plans, the §6.8.6 replicate's record, the §9.4 shared task's record and the sizing task's record. The plans are byte-equal. The three records differ only in provenance: the commit, `git_head`, peak RSS, start time and wall time. `differ_beyond_provenance` is **0**. So the byte-identical claim of rows 28–30 holds at production scale.
- **Wall time on one node, both runs at once:**

  | task | at `8ed661db` | with the change | ratio |
  |---|---|---|---|
  | §6.8.6 period replicate (`gvper`, `uniform_0000`) | 39,631 s (11.0 h) | 25,519 s (7.09 h) | 1.55 |
  | §9.4 period shared task (`shared_r0000`) | 12,156 s | 8,834 s | 1.38 |
  | §9.4 period sizing task (`size_r0000`; rows 28 and 30 together) | 32,095 s | 23,136 s | 1.39 |

- **Peak memory is unchanged.** It was 2.01 vs 2.02 GB for the replicate, 1.36 vs 1.36 for the shared task, and 2.84 vs 3.08 for the sizing task's own process.
- **Per call** (`percall.json`, 20 tiles a row, every row byte-equal): the batched feature is 1.43× faster at (τ, L) = (3, 5), 1.05× at (3, 6), 1.09× at (15, 5) and 2.95× at (3, 4). A 65-egg tile reads in 8.9 ms, 7.4 ms of it the features.
- **What it does not establish.** The pair ran on one Vanda node. The §6.8.6 job's packs are priced on Atlas, where the pre-R pilot read 15.7 h a replicate at `8ed661db`'s code (`docs/phase6_diagnostics.md` 2026-12-05). The 1.55 ratio is carried there by assumption, not measured on Atlas.

**What this does not establish.** Other iisignature versions, which the pin refuses first. Other numpy builds for the lift: its cumulative sum is numpy's `cumsum` on the same values as before, the stacked form adding only a leading axis, and the tests run on numpy 2.4.6.

## 2026-12-10 (third entry) — amendment [G-2]'s check: each in-memory harness through its own entry point, 20 replicates computed both ways

**Status of analysis at time of measurement:** none on the archive. Synthetic draws only; the calendar's event windows are read for their layout, not their trial values. **This entry measures; it moves no registered value.** It is the check amendment 2026-12-10 (sixth entry, [G-2]) asks for before any lock-in run reads the polynomial form: "checked against iisignature through each harness's own entry point, on 20 replicates computed both ways. Every verdict a record states must be equal." A harness whose check fails computes the feature through iisignature: its `DEFAULT_FEATURE_FORM` is the one switch. It is the evidence for `docs/optimization_ledger.md` row 32.

**What was routed** (branch `s1-compute-cut-b`, phase 2). Every in-memory harness computes the τ_s\* = 3 feature through one of three bridges in `gcpsig.paths.polynomial_feature` (`stack_features`, `window_feature_in`, `series_features`), which take the form. Each lock-in entry point defaults to its module's `DEFAULT_FEATURE_FORM`, the polynomial form. Each engine function the file-reading runs share defaults to iisignature, so the form is chosen per caller, never globally. Any other τ_s, and the engine's whole-window `tau=None`, goes through iisignature whatever is asked (`effective_feature_form`). The harnesses:
- §6.8.6's period arm (`genuineness_validation_period`) and central arm (`genuineness_validation`);
- §6.8.7's period reading (`period_reading`);
- §9.2's period floors (`period_floors`);
- §9.1–§9.2's event-set calibration (`event_set_calibration`), and on its replicate §6.8.3's routing (`generator_routing`), generators (i), (iii), (iv) and Outcome 8's (v), §6.8.5's level-locus verification (`level_locus_verification`) and §10's directional cells (`directional_cells_trigger`);
- §6.8.4's XOR ablation (`xor_ablation`);
- §9.4's battery on the central window and on the period rule's tiles (`scripts/study1_battery_calibration.py`, `scripts/study1_period_battery_calibration.py`, through `battery_eval`, `device_family` and `period_battery`).

Every record these write states `feature_form` and `feature_digest` (`feature_form_echo`). The lock-in gate refuses a record that states neither, another form, or another digest: the aggregator's echo tables, §9.4's `verdict_failures` and `records_feature_form`, and the drivers' compose steps. A dated pilot record written before the amendment states neither and still reads in its own pilot summary, which gates nothing.

**What stays on iisignature, pinned by test.** Every run that reads trial values from a file: the archive's Phase 3–5 runs and battery, §6.8.2's tuning-set controls, §6.8.1's clone, §6.8.5's fidelity scans and scan-recall replicate, and §7.8-D2's era check. Their test modules take the `iisignature_only` fixture (`tests/conftest.py`), which makes the form's one arithmetic entry, `_monomial_means`, raise an `AssertionError`. `tests/paths/test_iisignature_only_pin.py` shows the fixture has power. Two of the pinned modules, §6.8.1's and §6.8.2's control drivers, also put their verdict in the gate's all-pass directory, whose in-memory calibrations compute in the polynomial form, as at the lock. They build that directory with the pin suspended for the build alone (`PolynomialPin.suspended`), and their own runs, in the test bodies, stay held. The pin test shows a suspension ends, even when its block raises. Seven call-site mutants each route one of those runs through the polynomial form; every one fails its pinned modules with that error (below).

**The check** (`scripts/study1_polynomial_feature_check.py`; job `scripts/hpc/calibration/study1_polynomial_feature_check_vanda.pbs`). Seed 2026121002, fixed in code before any replicate (the dated-measurement exception to `RNG_SEED`), each harness on a slot of its own. A task is one replicate of one harness through the function its lock-in run calls for a replicate, run twice on the same draws:
1. through iisignature, with each τ_s\* feature the run computes also computed in the polynomial form by the call the harness makes, and folded into the four statistics of this file's 2026-12-10 entry (absolute, elementwise relative, level-scale, term-scale);
2. through the polynomial form, counting the rows the form computed and every `iisignature.sig` call, so a harness whose lock-in path never reaches the form reads as not instrumented.

Both records are written whole. The summary compares them leaf by leaf. Every leaf that is not a float (a verdict, a count, a carrying half, a triggering subset, a locus) must be equal, by type as well as value. Every float leaf's relative difference is recorded, and each p-value that differs is listed with both values. A harness passes when its 20 tasks are recorded, both instruments fired, and no leaf differs. §6.8.4's XOR ablation is one task of its 20 simulations. The upstream values §9 sets at lock-in are the drivers' provisional ones (c = 0.5, N = 30, §9.2's provisional threshold and period floors, the recorded ρ\*). §9.4's harnesses read their design runs' plans and sizings (the central run of 2026-11-22 and the period run of 2026-11-28). §6.8.7's period reading reads the calendar's 465 events, as its pilot did; its M of 467 waits on the period geometry's decision.

**Tests.**
- `tests/paths/test_polynomial_feature_bridges.py`: the bridges' iisignature branch is production's own function to the byte; the polynomial branch agrees row for row to 1e-11 term-scale; τ_s ≠ 3 and `tau=None` go through iisignature; refusals of the same type.
- `tests/controls/runners/test_polynomial_feature_harnesses.py`: each harness through its entry point at its own test module's small geometry, both forms, every non-float leaf equal and every float within 1e-9 relative.
- `tests/controls/runners/test_polynomial_feature_check_driver.py`: the comparison on planted records; the summary with one property broken at a time; the instruments through `run_one` on a toy harness that honours the form and one that ignores it.

**A tie the forms round apart, found by the small-geometry test.** §6.8.7's period reading at its test geometry draws 99 permutations of five blocks. Replicate 1's draws include the identity, whose statistic equals the observed one in exact arithmetic but is summed in another batch shape. Through iisignature it equals the observed value to the bit and counts against it (`>=`). Through the polynomial form it is 1.1e-13 below and does not, so p_keep reads 0.33 against 0.32. This is the tie `period_rule.run_period_test`'s docstring already names, which rounding decides in either form. At the lock-in's 414 blocks a permutation is the identity with probability 6⁻⁴¹⁴. The test reads replicate 0. The check lists every differing p with both values.

**Local smoke** (the workstation, one core, the check's own tasks at the registered geometry; seconds through iisignature / the polynomial form):

| harness | task | seconds | vectors compared | worst term-scale | worst float leaf | p apart | non-float leaves apart |
|---|---|---|---|---|---|---|---|
| §6.8.4 XOR ablation | 200 | 154 / 132 | 1,600 | 7.5e-15 | 0 | 0 of 204 | 0 |
| §10 directional cells | 180 | 85 / 44 | 5,137 | 7.5e-15 | 1.3e-12 | 0 of 11 | 0 |
| §6.8.6 central arm | 160 | 218 / 18 | 19,147 | 7.5e-15 | 8.0e-13 | none read | 0 |
| §6.8.3 routing | 100 | 294 / 247 | 5,137 | 7.5e-15 | 1.3e-12 | 0 of 12 | 0 |
| §6.8.3 generators | 140 | 106 / 53 | 5,137 | 7.5e-15 | 2.8e-10 | 0 of 12 | 0 |
| §9.1–§9.2 event set | 120 | 183 / 126 | 5,137 | 7.5e-15 | 2.5e-11 | 0 of 67 | 0 |

Every leaf that is not a float was equal in all six tasks, and each polynomial-form run computed every feature row in the form with no `iisignature.sig` call. The generators' worst float leaf is level 3's term of §7.6's level decomposition, an unbiased MMD² of −2.0010070911e-07 in iisignature against −2.0010070906e-07 in the form, 5.5e-17 apart: a term formed by cancellation between kernel sums several orders larger, so its relative difference is large where its absolute one is at the sums' rounding. The event set's worst is a Test A MMD at c = 0.25 (2.5e-11). The event-set replicate's 5,137 vectors are the same in the routing, generator and cells tasks because each runs on the event-set engine's replicate at the same geometry.

**The run.** Vanda job 1734614, submitted 2026-12-11 to the free queue (`auto_free`, which routed it to `cpu_parallel`), from the gate's kept tree at 5f68cdcf with the job pinned to bb5c0a9d, the commit whose check driver it runs. The gates at those commits: the whole suite at 78a68539 (13,961 passed, 4 failed, each fixed in bb5c0a9d with no change to what a run computes) and the affected selection at 5f68cdcf (1,736 passed). Its output is `/scratch/e1353371/s1_polynomial_feature_check/2026-12-11`. At submission it waited on the queue's per-user limit of 160 cores, 128 of them held by the Outcome-1 pass. The run is recorded here when it is read. Nothing in this entry rests on it yet. *(Read 2026-12-14, the entry of that date: every verdict and every p-value equal in all eleven harnesses.)*

**What this does not establish.** The verdicts at the lock-in's own upstream values, which §9 has not set; the check reads the drivers' provisional ones. Other BLAS builds: the polynomial form's batched matrix products sum in an order the build sets, a difference of order ε between machines. Whether a verdict whose statistic sits within about 1e-12 of its cut would read the same: 20 replicates a harness do not reach such a draw unless the harness puts draws there, and the check reports the largest relative difference beside each verdict.


## 2026-12-14 — amendment [G-2]'s check read: all eleven harnesses agree, every verdict and every p-value equal in both forms

**Status of analysis at time of measurement:** none on the archive. Synthetic draws only; the calendar's event windows are read for their layout, not their trial values. **This entry measures; it moves no registered value.** It reads the run this file's 2026-12-10 third entry describes. No harness fails, so each keeps its `DEFAULT_FEATURE_FORM`, the polynomial form.

**Provenance.** Two runs, read by one summary.
- **Ten harnesses: Vanda 1736497**, 2026-12-11, on the free queue (`auto_free`, which routed it to `cpu_parallel`), from the gate's kept tree at 5f68cdcf with the job pinned to bb5c0a9d, seed 2026121002. Output `/scratch/e1353371/s1_polynomial_feature_check/2026-12-11`, plan sha256 `2d0b7ed58f44…`. Builder B's 1734614 and its resubmission 1734633 produced nothing: the first was taken off the queue to free its cores, and the second stopped at once (`CALENDAR not set`; the resubmission dropped four of the job's variables) and was resubmitted with all of them. **§9.4's period battery ran none of its 20 tasks in that run.** `read_design` refused the battery plan the check was given, `~/s1_period_battery/plan.json`, written on 2026-11-28 by older code: its missing-cell grid topped at 0.95 against amendment 2026-12-09 (fifth entry)'s 0.30, and its `sized.json` named that plan. The check's tests had never read the real plan (`docs/testing_instructions.md` §2.8).
- **The period battery: Vanda 1748330**, at d4db29da (branch `s1-g2-battery-period`, the fix 346803c1, merged into integration at 627eb98a). The check now writes its own plan and sizes it through the period driver's own steps: plan sha256 `28c9b62189f5…`, the value its plan log expected, and `sized.json` `a2354eb34a29…`. The single 50-core job, 1738964, never found room on the free queue, so the run was split into a plan job (1742491), a sizing job (1742492) and the check, each applying the job file's guards verbatim (`scripts/hpc/calibration/g2_split/`). The sizing job ran 28 h and exited 1 when one of its nodes failed (in-006, "Unable to clean up one or more cgroups"): 96 of its 100 sizing records were written, and the other four left no partial file. The check, resubmitted unchanged, skipped the recorded sizing, ran the four missing replicates, then the sizing step, the 20 tasks and the summary: 2026-12-13 15:56 to 2026-12-14 06:07 on IN-007, exit 0. Output `/scratch/e1353371/s1_polynomial_feature_check/2026-12-11b`. Its `summary.json` reads both runs: the battery's 20 tasks from the second and the other 181 from the first.

**Result.** All 201 tasks recorded, and both instruments fired in every one: each polynomial-form run computed all its feature rows in the form, with no `iisignature.sig` call. Across the eleven harnesses, **every leaf that is not a float is equal, and 0 of 3,227 p-values differ.** The τ_s\* feature agrees on 90.5 million vectors to at most 4.9e-15 level-scale relative (7.5e-15 term-scale).

| harness | tasks | p-values (differ) | float leaves differing | largest float relative difference, at | feature, level-scale | task-hours, iisignature / form | speed-up |
|---|---|---|---|---|---|---|---|
| §6.8.6 period arm | 20 | 60 (0) | 921 of 2,300 | 1.0e-09, `statistic_keep` | 4.9e-15 | 144.2 / 5.9 | 24.4× |
| §9.4 battery, period rule | 20 | 800 (0) | 5,685 of 106,251 | 1.5e-07, an event-category MMD² interval bound (PEAR portable family) | 4.7e-15 | 58.3 / 13.2 | 4.4× |
| §6.8.7 period reading | 20 | 100 (0) | 57 of 160 | 7.0e-08, `statistic_keep` | 4.7e-15 | 7.0 / 1.6 | 4.3× |
| §9.2 period floors | 20 | 60 (0) | 52 of 180 | 4.3e-03, `test_c_auc` | 4.4e-15 | 6.8 / 1.7 | 3.9× |
| §9.4 battery, central window | 20 | 18 (0) | 547 of 11,112 | 2.1e-10, a device-family MMD² interval bound | 3.7e-15 | 0.9 / 0.3 | 3.6× |
| §6.8.3 routing | 20 | 180 (0) | 100 of 530 | 3.0e-03, a Test C fold AUC | 3.3e-15 | 1.0 / 0.8 | 1.3× |
| §9.1–§9.2 event-set calibration | 20 | 1,340 (0) | 394 of 2,160 | 1.5e-10, Test A's MMD² at c = 2.0 | 3.8e-15 | 0.7 / 0.5 | 1.5× |
| §6.8.3 generators (i), (iii), (iv), (v) | 20 | 245 (0) | 66 of 465 | 6.6e-09, a level MMD² | 3.3e-15 | 0.4 / 0.2 | 2.2× |
| §6.8.6 central arm | 20 | none read | 2,508 of 5,660 | 1.0e-10, an attenuation | 3.5e-15 | 0.9 / 0.1 | 12.2× |
| §7.6 / §10 directional cells | 20 | 220 (0) | 236 of 540 | 3.5e-12, a level share | 3.5e-15 | 0.3 / 0.1 | 3.1× |
| §6.8.4 XOR ablation | 1 | 204 (0) | 0 of 223 | 0 | 2.5e-15 | 0.02 / 0.02 | 1.3× |

The XOR ablation's lock-in run is one task, and the check runs it once. Task-hours are each task's own wall time summed, 220.5 through iisignature against 24.4 in the form.

**Reading.**
- **The two largest float differences are Test C AUCs,** 0.43% on the floors and 0.30% on one routing fold. Test C fits a classifier to the features, and its AUC is the most sensitive leaf any harness writes. Neither moved a p-value or a verdict. Every other float leaf is within 1.5e-7 relative.
- **The form gains most where the period rule reads its tiles:** 3.9× to 24× on the four period harnesses, against 1.3× to 3.1× on the harnesses that read the event-set engine's replicate.

**Three harnesses ran before a later commit.** The summary compares each harness's code at its run with d4db29da. The feature code (`src/gcpsig/paths/`, the polynomial map among it) is the same at 5f68cdcf, at d4db29da and at integration's tip. One commit between the runs, 250ed269 (amendment 2026-12-08, twenty-ninth entry, period half: the lock-in period runs read the archive's events), changed the drivers and runners of §6.8.6's period arm, §6.8.7's period reading and §9.2's floors, and `supervised/phase3/period.py` and `gate.py` with them. The other seven harnesses' own files are unchanged between the runs; what they import changed elsewhere. On 2026-12-11 the owner decided to keep those three harnesses' records and rerun the battery alone, since 250ed269 changed which events the runs read, not how a feature is computed. None of the three has changed since d4db29da. Since then, `alternatives/event_category.py` gained the §6.9.3 coding sheet's constants and its set listing (46a75d24), which the synthetic battery does not compute through.

**What this does not establish.** As the 2026-12-10 third entry says: the verdicts at §9's own upstream values, which §9 has not set (the check reads the drivers' provisional ones); other BLAS builds; and a verdict whose statistic sits within about 1e-12 of its cut, which 20 replicates a harness reach only if the harness puts draws there. It also compares verdicts on 20 replicates a harness, not on every replicate the lock-in draws, and three harnesses' tasks ran at 5f68cdcf, before 250ed269.
