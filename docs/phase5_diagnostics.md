# Phase 5 Diagnostics

Implementation-level decisions, measurements, and owed debts for Phase 5
(§6.7 cross-egg network-correlation analysis), in the spirit of the other
`phase{N}_diagnostics.md`. Pre-lock *design* rationale that touches the DRAFT
pre-registration lives in `preregistration_design_notes.md` (the def-1…def-5
entries and the 2026-06-14 cosine-L1 reversal); this file records how those
decisions were implemented and validated, the measurements behind them, and
the debts carried forward.

---

## 2026-06-14 — Phase 5 build: cosine-L1 primary, D⁽²⁾ exploratory, aggregator reconciliation

### The def-2 magnitude-domination gate fired

Implementing the runner surfaced that the **raw full-depth kernel** `K`
(the originally frozen primary) is dominated by `‖Sᵢ‖²`, which scales with
per-egg variance/activity rather than inter-egg geometry. Measured on faithful
per-egg paths (generators → `Window.per_egg_paths` → `build_kernel_matrices`;
120 windows/cond, T=900, N=6, separation in null-σ units): the raw full-K
off-diagonal-mean shift vs null was **+18σ for generator (iii)** (individual
variance inflation, non-relational) but only **≤+0.6σ for generator (ii)**
(inter-egg correlation), with bootstrap SE ≥ the point estimate — i.e. the raw
primary fails the §6.8 (ii)-vs-(iii) discrimination that is Phase 5's reason to
exist. The def-2 gate ("stop and report; do not switch to cosine unilaterally")
fired; the resolution (cosine-normalised **level-1** kernel `C⁽¹⁾` as primary)
is recorded in `preregistration_design_notes.md` 2026-06-14 and baked into §6.7.

Per-level separation (null-σ units, off-diagonal mean) confirming the choice:
`C⁽¹⁾` and other cosine objects isolate (ii) (scaling ~∝ρ: +0.3→+2.4σ across
ρ 0.067→0.5) with (iii)/(iv) ≤0.3σ; raw full-K and even per-level cosine give
≈0 (ii) or magnitude-noise. Level 1 was selected among the cosine objects: it
is §6.7's own `Tρ` locus and the Bancel–Nelson inter-egg-correlation locus, and
the higher odd levels (3, 5) carry no (ii)-margin shown to be *incremental* to
level 1 (under Gaussian common-factor coupling the level-n cross-term is a
deterministic `∝ρⁿ` image of the same ρ).

### Module layout / the study-agnostic seam

- `network/statistics.py` — pure, dependency-free matrix functions
  (`offdiagonal_mean`, `spectral_radius`, `participation_ratio`, the
  `matrix_summary_triple` entry point, the exploratory `1/IPR`
  `leading_eigenvector_participation`, and `cosine_normalise`). **No** event /
  window / signature logic — Study 2's correlation-structure arm imports these
  verbatim. Validated against closed forms (identity → PR=N; equicorrelation;
  localised block) and eigendecomposition cross-checks.
- `network/matrix.py` — Phase-5-specific: `build_kernel_matrices` returns the
  raw full `K` and the per-level raw `K⁽ⁿ⁾`, with `Σₙ K⁽ⁿ⁾ = K` asserted (also
  pinning `truncated_signature` against `signature_levels`).
- `network/phase5.py` — the runner. Takes `Window` objects (it needs both the
  per-egg paths, for the signatures, and the trial sums, for the z-increments
  `D⁽²⁾` is built from), mirroring how `run_test_a` takes pre-built inputs. The
  §4.5 matched-baseline construction and its def-4 exact-active-set preference
  are an orchestration-layer concern, deferred while the archive is under repair.

### Primary = C⁽¹⁾; raw/cosine split by purpose

The primary triple (off-diagonal mean, spectral radius, spectral PR; def-1) is
computed on `C⁽¹⁾ = cosine_normalise(K⁽¹⁾)`. The exploratory level decomposition
(def-5) stays on the **raw** `K⁽ⁿ⁾` (the `ρⁿ` Wick prediction needs raw
cross-terms). One per-level matrix set, two readouts: the primary asks "do eggs
align in signature *direction*" (scale-free), the exploratory asks "how does the
level-n cross-term *magnitude* scale with ρ̂" (raw). The four reported p-values:
three per-summary (linear headline / RBF robustness) + the joint (RBF headline
on coordinate-standardised triples / linear alongside, def-3).

### The D⁽²⁾ (iv)/Outcome-8 statistic and the (iv)-vs-(iii) measurement (A0)

`D⁽²⁾` = cosine-normalised cross-egg correlation of de-meaned squared
increments `u_i(t) = z_i(t)² − ⟨z_i²⟩_t` (`preregistration_design_notes.md`
2026-06-14 A0). Off-diagonal-mean separation (null-σ units, 120 windows/cond,
T=900, bootstrap SE):

| object | iv@0.2 | iv@0.4 | iv@0.6 | iv@0.8 | iii×3 | iii×10 |
|---|---|---|---|---|---|---|
| D⁽²⁾ (cosine) | +2.1 | +7.7 | +14.8 | +22.7 | +0.0 | +0.1 |
| raw K⁽²⁾ (naive) | +0.1 | +0.2 | +0.1 | +0.3 | **+8.8** | **+121.7** |

`D⁽²⁾` is **blind to (iii)** (the false-positive twin) and **sensitive to (iv)**,
scaling monotonically; the naive raw level-2 signature kernel **conflates** —
fires on (iii), misses (iv). The cosine earns its place in two stages:
de-meaning removes the (iii) mean bias and the raw-`K⁽²⁾` magnitude floor
(its null off-diagonal sits at ~1.1×10⁶, the second-moment echo of the τ-floor),
and cosine stabilises the cross-window scale (uncosined `M⁽²⁾`'s (iii) bootstrap
SE reaches ±8.8σ at ×10 vs `D⁽²⁾`'s ±0.1σ). `D⁽²⁾`'s null off-diagonal is
−0.0004 (no floor, no drift). The (iv)-specific reading is **C⁽¹⁾ null + D⁽²⁾
present** — `D⁽²⁾` also senses a linear correlation's ρ² echo.

### The (iv)-joint result confirms def-3 (not a caveat)

In the battery, the omnibus joint RBF *marginally* flags (iv) (p≈0.03) while the
C⁽¹⁾ off-diagonal (correlation) coordinate stays null (p≈0.18). This is **def-3
behaving as intended**: the RBF joint was chosen precisely to catch spectral
shifts the off-diagonal mean misses (Outcome-8's null-off-diagonal-mean case),
and (iv)'s shared volatility modulates the C⁽¹⁾ spectrum window-to-window even
with zero linear correlation. The decomposition (off-diagonal null + D⁽²⁾
present) then classifies the coupling as nonlinear. The battery therefore
asserts (iv) on the correlation coordinate + `D⁽²⁾`, not the joint.

### Battery results (B=1000, T=600, 16/20 windows, seed 42)

| scenario | joint | offdiag | D⁽²⁾ | reading |
|---|---|---|---|---|
| (ii) ρ=0.7 | 0.001 | 0.003 | 0.001 | primary rejects → Outcome 1 |
| (iii) ×3 | 0.136 | (0.044) | 0.643 | primary null + D⁽²⁾ null → Outcome 6 |
| (iv) 0.8 | (0.033) | 0.183 | 0.001 | correlation null + D⁽²⁾ rejects → Outcome 8 |
| null/null | 0.578 | 0.070 | 0.662 | no rejection |

The joint is the primary verdict; per-summary coordinates are its decomposition
and any one can marginally fluctuate under the null (e.g. (iii) offdiag 0.044),
which is why the discrimination is asserted on the joint, not a single
coordinate.

### def-5 residual + the (ii)-range-calibration guard

The exploratory per-level raw-`K⁽ⁿ⁾` off-diagonal-mean MMD is wired and delivers
the level-1-null / level-2-present pattern directly. The full `ρ̂ⁿ` **residual**
refinement (excess over the linear-coupling prediction, for higher-order
dependence within a level-2-present signal) requires the level-n proportionality
constants on the implemented 4-channel lead-lag path, which are not the textbook
`2Tρ²`. **Guard (carried into the residual's eventual calibration):** calibrate
the prediction `f_n(ρ̂)` on generator (ii) across a *range* of ρ (a fitted ∝ρⁿ
curve, constant stable across the range — not a single-point anchor); and note
that "residual ≈ 0 on (ii)" is then a *consistency check of the calibration*,
not independent evidence the linear picture holds — the residual's discriminative
claim rests on the (iv) target. The (iv) level-2 target itself is `D⁽²⁾` (a
second-moment statistic), **not** the off-diagonal mean of `K⁽²⁾`, which the A0
measurement showed is null on (iv).

### Realistic-ρ power

At the GCP-scale strength (ρ≈0.067 for a ≈1/3-σ network-variance effect at N=6;
the operative pairwise ρ at the real N≈tens is *below* that, since
ρ≈effect/(N−1)), the per-window C⁽¹⁾ off-diagonal margin is ~+0.3–0.4σ — sub-σ
per window. Detection rests on aggregation across event windows via the MMD,
consistent with the small-effect premise, but Phase 5's a-priori power at GCP
scale is modest. **The §9.2 Phase-5 effect-size / power calibration must run
generator (ii) at this realistic ρ, not the ρ=0.5 / 0.7 where margins look
healthy** (the battery uses ρ=0.7 only for reliable unit-test power).

### Aggregator reconciliation to the amended twelve-outcome §7.4

The lock-in aggregator's outcome table predated the 2026-06-01 amendment; it was
re-derived from current §7.4 (a mechanical remap was impossible — old outcome 5
was the removed experimenter outcome). `_OUTCOME_NAMES` → the 12 names; loop
bound → `range(1,13)`; `_NOT_YET_IMPLEMENTABLE` → {7, 9, 10}; `{1,6,8}` removed
(Phase 5 now exists → reachable). Dependency sets re-derived: pseudorandom /
shuffled demote the Phase-3 rejection-side {1,3,4,6,7,12}; power-sweep the
detection {1,4,6}; XOR the §7.6 level-interpretation {4,12}.

### Owed debts (carried, flagged — not fixed here)

1. **Phase-5 calibration control.** §6.8.1 (pseudorandom) and §6.8.2
   (shuffled-event) currently run Test A only, so the Phase-5 side of outcomes
   1 / 6 / 8 (and outcome 8 entirely) rests on the synthetic battery — a
   *development* fixture, not a pre-registered control. Tracked machine-visibly
   in the aggregator's `_OUTCOMES_OWED_PHASE5_CONTROL = {1, 6, 8}` and surfaced
   as a WARNING. Closing it = extending §6.8.1/§6.8.2 through Phase 5 (a separate
   chunk, the Phase-5 analogue of the §6.8 control work), after which the
   Phase-5 side joins the pseudorandom/shuffled demotion sets and outcome 8 is
   properly gated. The synthetic battery was deliberately **not** wired as the
   gate, to keep development-vs-pre-registered validation distinct.
2. **Power-sweep item-4 conformance gap.** `power_sweep` still calibrates φ /
   effect-size on generator (i) MeanShift; amendment item 4 re-targets it to
   generator (ii). So the §6.8.3 power-sweep gate for {1,4,6} currently rests on
   a stale injection. Out of scope here; fixed when §9.1/§9.2 is touched.

### Out of scope (this chunk)

The §6.9 alternative-mechanism battery, the §7.7 attribution rules, §9.4 battery
calibration, and anything Study 2 / GDELT.
