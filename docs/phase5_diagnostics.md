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

> **Correction pointer (2026-07-10, anchor amendment).** The "GCP-scale strength ρ≈0.067" above is
> the retired, mis-derived anchor — the per-*event* Z₀ ≈ 1/3 σ read as a per-*second* sustained
> correlation at N = 6, omitting the √(T₀/2) time-aggregation (≈ 155×) and the N = 6 →
> real-network conversion (≈ 10×); the "ρ≈effect/(N−1)" conversion is that error's origin. The
> corrected GCP scale is the bracket [ξ₀ = 4.26×10⁻⁵, ρ_w(N, 900 s) = 0.334/((N−1)·√450) —
> 5.4×10⁻⁴ at N = 30]: `pre_registration.md` §6.8.7, `docs/references/bancel_anchor_provenance.md`.
> This section's conclusions *strengthen* under the correction: the true anchor is 120–1,600×
> smaller than 0.067, so per-window margins are far below sub-σ and detection is event-set-level
> by necessity; "must run generator (ii) at this realistic ρ" now reads "across the §6.8.7
> bracket, at the set level". Text above preserved unmodified.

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

---

## 2026-06-15 — Control-battery completion: §6.8.1/§6.8.2 through Phase 5, §6.8.3 retargeted to (ii)

Closes the two debts the 2026-06-14 entry carried (above), and records the one
residual gap that closing them exposed.

### §6.8.1/§6.8.2 gain a Phase-5 arm — control *construction*, not generator

Phase 5 now emits rejections ({1, 6, 8}), so the §6.8.1 (pseudorandom) and
§6.8.2 (shuffled-event) controls — whose job is "the pipeline manufactures no
rejection from noise / from the event-baseline labelling" — must cover the
Phase-5 path too. Each runner (`uniformity.py`) gained a **parallel Phase-5
arm**: per simulation it builds null event and baseline windows and runs
`run_phase5`, collecting the joint **C⁽¹⁾** headline and the **D⁽²⁾**
second-moment p-values; each stream is K-S-tested for uniformity and
`phase5_passed` requires *both* null. Pseudorandom is the Type-I calibration of
the Phase-5 path; shuffled is its matching-validity.

The load-bearing discipline (the diagnostics' standing insistence): this runs
the §6.8.1/§6.8.2 **control constructions** — the null substrate / shuffled
labels — through Phase 5, **not** the (ii)/(iii)/(iv) discrimination generators.
Those validated that the *statistic* discriminates (the 2026-06-14 battery);
these validate that the *pipeline* is null on noise/shuffled labels. The two are
kept separate in code and naming. Mechanically the Phase-5 arm reuses the same
null-substrate generation as the Test A arm (magnitude = 0 routes to
`BinomialNullGenerator`, byte-identical seeding), salted with a
`control_id + ".phase5"` entropy slot so the Phase-5 p-value stream is
independent of the Test A stream and of the other §6.8.x control.

### §6.8.3 retargeted to generator (ii); (i) kept as a reference arm

`power_sweep.py` injected generator (i) MeanShift; amendment item 4 binds the
calibration to generator (ii) inter-egg correlation. The injection is now
**generator (ii)** by default (swept over ρ via `magnitude_grid`), with
generator (i) retained as a runnable **reference arm** (`injection="mean_shift"`)
so the (ii)-vs-(i) contrast stays available — (ii) becomes the calibration
target, it does not erase (i). Each magnitude is pushed through **both** the
Phase-3 network-aggregate Test A (φ-selection lives here — c applies only to
Phase 3) and the **Phase-5 C⁽¹⁾ primary** (no c dimension; unscaled kernel per
§6.7). Two independent power verdicts result: `synthetic_injection_passed`
(Phase-3, gating {1, 4, 6}) and `phase5_injection_passed` (Phase-5, gating
{1, 6}).

**Realistic-ρ power (recorded, not gated).** Power at the GCP-scale ρ ≈ 0.067 is
recorded for both arms (`power_at_realistic_rho`, `phase5_power_at_realistic_rho`)
— the §6.8.3 analogue of the Phase-5 realistic-ρ note: at GCP scale per-window
margins are sub-σ, so the gate's power floor is evaluated at a healthy
`target_magnitude` while the realistic-ρ figure is a recorded diagnostic, not a
pass/fail criterion (the production figure is a §9.2 calibration artefact, out of
scope here).

> **Correction pointer (2026-07-10, anchor amendment).** ρ ≈ 0.067 here is the retired anchor
> (see the pointer under "Realistic-ρ power" above); `power_at_realistic_rho` /
> `phase5_power_at_realistic_rho` record power at the retired value until the §9 calibration
> build re-points them at the §6.8.7 bracket [ξ₀, ρ_w]. The recorded-not-gated structure is
> unchanged.

### Aggregator gating — and the residual Outcome-8 gap, made machine-visible

The reconciliation extends `_OUTCOMES_DEPENDING_ON` with `.phase5` gate keys:
`§6.8.1.phase5` and `§6.8.2.phase5` → {1, 6, 8} (null side); `§6.8.3` Phase-5
arm → {1, 6} (positive-detection side). `_OUTCOMES_OWED_PHASE5_CONTROL` is now
**empty** — the null-side debt is closed and outcome 8's Phase-5 rejection
finally has its Type-I and matching controls.

But the null side is necessary, not sufficient. Outcomes 1 and 6 also get a
*positive-detection* gate from the retargeted §6.8.3 generator (ii) — (ii) is
exactly what C⁽¹⁾ should detect. **Outcome 8 does not**: its discriminating
content is sign-balanced / spatially-structured / nonlinear coupling that
cancels in the scalar aggregate, which no §6.8 generator injects — generator (ii)
is uniform linear correlation the aggregate would also catch. So outcome 8 has a
null-side control but **no positive-detection control**. Rather than let the
generator-(ii) power gate masquerade as 8's power control (the dressing-up the
project refuses), this is recorded as an explicit machine-visible marker,
`_OUTCOMES_MISSING_PHASE5_POWER_CONTROL = {8}`, surfaced as a non-blocking
WARNING. Closing it needs a structured/nonlinear-invisible-to-aggregate injector
— a future §6.8/§9 chunk.

### Debts closed / opened

- **Closed — Phase-5 calibration control** (2026-06-14 debt 1): §6.8.1/§6.8.2 now
  run through Phase 5; `_OUTCOMES_OWED_PHASE5_CONTROL` emptied; outcome 8's
  null side gated.
- **Closed — power-sweep item-4 conformance gap** (2026-06-14 debt 2): §6.8.3
  injects generator (ii); the {1, 4, 6} Phase-3 gate now rests on the correct
  level-2 injection. (The production φ / effect-size *selection* at the realistic
  ρ is still a §9.1/§9.2 calibration run, out of scope here.)
- **Opened — Outcome-8 positive-detection control** (`_OUTCOMES_MISSING_PHASE5_POWER_CONTROL`):
  the honest residual, per above.

### §6.9 archive-dependency partition (survey — scopes the next chunk; no §6.9 code here)

> **Correction 2026-09-01 (§6.9 review, K3/C6).** Two errors in the table below,
> both from the same cause: this entry was written 2026-06-15 and **§6.9.9
> (mask-family-resolved pairwise structure) was created 2026-07-08**, after it.
> The amendment's cascade reached §6.9 "Battery composition" and §7.7 but not this
> partition, nor `alternatives_diagnostics.md`, nor `alternatives/__init__.py`.
>
> 1. There are **nine** sub-batteries, not eight, and **five** primaries, not four
>    — §6.9.9 is a primary, and it is the only coordinate that can attribute a base
>    Outcome 8. Its row is missing entirely. Its own Calibration paragraph makes the
>    synthetic power validation "runnable now"; only the two real verdicts wait on
>    `egghosts_locked.csv` and mask-phase metadata. So its "buildable now" cell would
>    read ✅ and its auxiliary cell "egghosts parse + mask-phase metadata".
> 2. The **§6.9.5 row is wrong**: "archive only (UTC-derived) / none". §6.9.5's
>    Reporting clause also mandates "the event-category composition of each stratum
>    (to expose the §6.9.3 confound)", which needs `event_category_locked.csv` — the
>    same §6.9.3 lock-in artefact. That clause is unimplemented; disclosed at
>    `day_of_week.py` since 2026-09-01.
>
> The rest of the table stands. Left in place rather than edited: it is a dated
> record of what the survey concluded, and the failure it illustrates — a primary
> test dropping out of every enumeration of the battery — is the point.

All eight sub-batteries' statistics — and the four primary §9.4 calibration
injections — are buildable + unit-testable on synthetic/fixtures **now**; none
yields a *real verdict* until the GCP archive is restored (same posture as the
five archive-gated xfails). The differentiator is auxiliary-data dependence, and
the external auxiliaries are themselves archive-fragility exposures: **capture
and commit them now while available** (a raster or coding that vanishes is the
same problem as an archive that goes down).

| Sub-battery | Tier | Statistic buildable now | Real execution blocked on | Auxiliary to capture now |
|---|---|---|---|---|
| 6.9.1 device-family | primary | ✅ MMD²_f + paired-bootstrap Δ | archive + `egghosts_locked.csv` + `device_family_mapping.yaml` | egghosts parse (lock-in metadata) |
| 6.9.2 pop-density | primary | ✅ per-egg Δ⟨z²⟩ → OLS on log-pop | archive + egg coords + GPW raster | **GPW v4 raster — external; capture now** |
| 6.9.3 event-category | primary | ✅ MMD²_c + paired-bootstrap Δ | archive + `event_category_locked.csv` | double-coded category (human lock-in, κ-gated) |
| 6.9.4 timing/archive | primary | ✅ 3-vector MMD — **fully synthesizable** | **archive only** (own NaN/out-of-bound/churn flags) | none |
| 6.9.5 day-of-week | exploratory | ✅ per-stratum Test A (descriptive, no gate) | archive only (UTC-derived) | none |
| 6.9.6 spectral band | exploratory | ✅ periodogram + band integration | archive only | none |
| 6.9.7 local-time | exploratory | ✅ Δ⟨z²⟩ vs local solar time | archive + egg longitude | egghosts longitude |
| 6.9.8 distance-decay | exploratory | ✅ great-circle distance + regression | archive + egg coords + event-origin coding | origin coding (**unlocked**, event subset) |

**Reading for chunk B:** start with **§6.9.4** (no external auxiliary; statistic
*and* its §9.4 missingness-injection fully buildable now; it alone clears
Outcome 10), then the exploratory §6.9.5/§6.9.6; **§6.9.2** needs the GPW raster
captured; §6.9.1/§6.9.3/§6.9.7/§6.9.8 additionally wait on lock-in human/metadata
artefacts. Building the battery is what clears `{7, 9, 10}` from the aggregator's
`_NOT_YET_IMPLEMENTABLE` (10 ← §6.9.4 alone; 9 ← §6.9.2 ∧ §6.9.3; 7 ← §6.9.1 +
the Phase-6 window-subset gate). **Near-term to-do regardless of when chunk B
runs:** capture and commit the GPW v4 raster and the egghosts / event-category
lock-in artefacts now.

### Out of scope (this chunk)

Building any §6.9 battery; §7.7 attribution; §9.4 calibration; the def-5 residual
refinement; the production φ / effect-size selection (§9.1/§9.2); anything
Study 2 / GDELT.

---

## 2026-06-25 — Phase-5 primary corrected to M_b; the §6.8(v) Outcome-8 control (amendments 2026-06-24/25)

**What changed.** The Phase-5 primary pairwise matrix is now the **per-second
cross-egg correlation matrix M_b** (`network.statistics.correlation_matrix` — the
same code §15 of the Study-2 design notes validated), not the cosine-normalised
level-1 *signature* Gram. D⁽²⁾ (the Outcome-8 nonlinear locus) is unchanged; the
raw-K⁽ⁿ⁾ level decomposition is retired. The generator-(v) sign-balanced
inter-egg control (`controls.synthetic.SignBalancedInterEggGenerator` +
`controls.runners.power_sweep.run_outcome8_control`) is Outcome 8's
positive-detection control, closing the aggregator's
`_OUTCOMES_MISSING_PHASE5_POWER_CONTROL = {8}` gap (now `frozenset()`).

**Why — the signature Gram's spectrum is common-mode-pegged.** The level-1
signature is dominated by the §5.1 time-augmentation + cumulative-drift channels,
so the cosine Gram is structurally rank-1 (λ_max ≈ N, PR ≈ 1 for *every* window —
null, (ii) inter-egg and (v) sign-balanced alike) and blind to inter-egg
correlation; only its off-diagonal mean tracked ρ. M_b de-means the increments,
removing the common mode, so its spectrum tracks ρ. Measured (N=24, ρ=0.5):
signature-Gram λ_max ≈ 23 for null/(ii)/(v) alike; **M_b λ_max = 1.4 (null) →
13.0 (v) → 13.1 (ii)** = 1 + (N−1)ρ. (ii) and (v) are spectrally identical;
M_b's spectrum is the object §15's planted-correlation tests already validated.

**The Outcome-8 conjunction, measured on M_b** (generator (v), N=16, ρ-grid to
0.35): Phase-5 joint power on (v) = **1.0 at every ρ** (was ≈ 0.05 on the Gram);
Test A (aggregate) null at small ρ (0.03), rising with the (1−ρ) deflation; a
clean detection window **[0.05, ~0.13]**. (v) routes to **Outcome 8**
(aggregate-invisible ∧ Phase-5-reject), distinct from (ii) → 1 and (iii) → 6.

**The {1,6,8} discrimination structure** (amendment 2026-06-25). On M_b **all
three summaries detect (v)**; the roles differ. The **spectral radius** is
N-amplified and **identical** for (ii)/(v) (event effect +1.28 vs +1.28 at N=16;
≈ 0 for (iii)) — it registers *structure* but cannot tell sign-balanced from
all-positive, so it **forecloses** the spectral route to the 1-vs-8 split. The
**off-diagonal mean** is the **opposite-signed** linear discriminator (+0.10 for
(ii), −0.007 for (v)). The discrimination therefore routes on the M_b spectral
structure (relational?) and the **deterministic aggregate variance ratio**
(visible?): (ii) 2.6× visible + structure → 1; (iii) 2.1× visible + no structure
→ 6; (v) 0.9× invisible + structure → 8. Test A's *rejection* is not used to
route — at the unscaled kernel it is modest (rejects ≤ 0.1 even for a 4×
aggregate-variance change; that power is the §9.2 calibration's concern, not the
control's).

**Methodological finding — the durable lesson.** Three times the Phase-5
primary's spectral behaviour was asserted from algebra and corrected by
measurement: the 15-dim per-level framing (wrong); the cosine-level-1 resolution
(right about the off-diagonal mean — which tracks ρ — but its spectrum was never
dumped against known ρ, and it turned out common-mode-pegged); and the
"off-diagonal weak / spectral necessary" sub-claim (the off-diagonal mean is
−ρ/(N−1), shrinking with N, yet detects (v) at **every** N — p = 0.002 across
N = 8–48 — because its detection **SNR ≈ ρ√T is independent of N**: the per-window
estimate sharpens as the mean shrinks). The sharp, transferable lesson: **measure
each summary's *detectability* (its SNR / its rejection rate against known
structure), not its *effect-size algebra*** — a shrinking effect whose estimation
precision scales with the same N has flat SNR and stays detectable. Effect-size
magnitude ≠ detectability; computing the SNR (not eyeballing the shrinking mean)
catches this without a run.

**References.** `docs/amendments.md` 2026-06-24 (generator (v); M_b primary) +
2026-06-25 (the characterisation correction); `docs/pre_registration.md` §6.7,
§7.4 (Outcome 8); `docs/gcp3_exploratory_design_notes.md` §15 (the M_b object,
shared `structure/matrix.py::correlation_matrix`).

---

## 2026-08-19 — Is the route-(c) construction a better Phase-5 primary than M_b? Measured: no, at every locus

**Question.** The 2026-06-24 retirement of the per-egg whole-window signature Gram and the
2026-07-11 route-(c) amendment look like the same defect twice — a whole-window signature that
wastes within-window replication. If route (c) rescued Tests A/B by partitioning the window into
m = T/τ_s sub-paths, should the Phase-5 pairwise matrix be rebuilt the same way, with
`k_sig⟨S_i, S_j⟩` computed at τ_s = 3 s instead of over the whole window? Answered here from
algebra and from a 10,600-window synthetic calibration.

**Answer.** No. The proposal is dominated at every locus, and the two readings of it fail
differently: one is degenerate, the other re-triggers the def-2 gate that retired the raw Gram `K`
on 2026-06-14. But the *reason* is worth having, because it is not the reason the question assumes.

### Two readings, because "the signature over τ_s = 3 s" is ambiguous

There are m = 300 sub-paths per window, so a per-egg feature must come from all of them:

* **(a) average the features, then take the Gram** — `S̄_i = m⁻¹ Σ_k S(X_i^{(k)})`, then
  `cos⟨S̄_i, S̄_j⟩`. The strict analogue of route (c), which averages features.
* **(b) take the Gram on each sub-path, then average the matrices.** The more natural reading of
  the sentence, and a much better object.

Both were built and measured, alongside the centred variant **R** (the cross-egg *correlation* of
sub-path signatures) that completes the 2×2.

### The mathematics

*Level 1 is the increment.* For the §5.1 per-egg path (cumsum → time-augment τ(k) = k/T →
lead-lag), `S⁽¹⁾(P_i) = (a, ΔY_i, a, ΔY_i)` with `a = (T−1)/T ≈ 1` and `Var ΔY_i = T−1 = 899`.

*The retired primary is a sign matrix — derived, not observed.* The `a²` terms are O(1/T), so
`C⁽¹⁾ = ssᵀ + O(1/T)` with `s_i = sign(ΔY_i)`. A sign outer product has **λ_max = N and PR = 1
exactly**, for every window and every ρ. That is the recorded pegging, in closed form. The
off-diagonal mean survives because `E[s_i s_j] = (2/π) arcsin ρ` — first order in ρ, but
sign-quantised, discarding all magnitude.

*Reading (a) is worse than what it would replace.* With `u_i = W_i/a_τ`,
`v = Var u = τ³/(T(τ−1)) = 0.015` at (τ_s, T) = (3, 900):

    C̄⁽¹⁾_ij = 1 − (u_i − u_j)²/2 + O(u⁴)   ⇒   C̄⁽¹⁾ = 11ᵀ + O(v),  rank 1 again.

The dominant common mode merely swaps identity — drift-sign `s` → constant `1` — and the
ρ-dependence drops from **first** order to **second**: `offdiag = 1 − v(1−ρ)·χ²_{N−1}/(N−1)`, so
`SNR = ρ√((N−1)/2)`. Averaging is a law-of-large-numbers device: `S̄_i → E[S(X^{(τ)})]`, *the same
limit for every egg*. It drives the per-egg features together, which is exactly what a between-egg
comparison cannot afford. This does **not** contradict route (c) in Test A: there the object of
inference *is* a mean, compared *between conditions*, where the common μ cancels inside the MMD.
Phase 5 compares *between eggs*, where the common μ is the whole numerator of the cosine.

*The degrees-of-freedom law.* Let n_rep be the within-window replicates a construction retains per
egg. For the off-diagonal mean, `SNR ≈ ρ·N·√(n_rep/2)`. M_b keeps n_rep = T = 900; every sub-path
second-moment object keeps m = T/τ_s; `C⁽¹⁾` and reading (a) keep **1**, however long the window.
Relative to M_b the sub-path family therefore sits at `√(m/T) = 1/√τ_s` — independent of L, kernel
and ρ.

*M_b is the boundary of the proposed family, exactly.* At τ_s = 2 the level-1 sub-path increment is
`z_i(2k+2)` (the cumsum starts at the block's first value, so the increment is its *last* second),
the τ coordinates are constant and vanish under centring, and therefore

    R_L1(τ_s = 2)  ≡  M_b computed on the even seconds       [verified: max |Δ| = 2.2×10⁻¹⁶]
    R_L1(τ_s = τ)  ≡  M_b on (τ−1)-second block sums, m of them   [max |Δ| = 3.3×10⁻¹⁶]

So the proposal is a continuous family in τ_s with **M_b at its τ_s → 1 boundary**, and every
τ_s > 1 is M_b with replicates discarded. No τ_s can beat it on contemporaneous per-second
coupling — the regime the GCP hypothesis names (Bancel & Nelson 2008: "inter-RNG correlations on a
1-second time scale").

### The measurement

N = 24, T = 900, τ_s = 3, L = 5 — the 2026-06-25 geometry, so the numbers are comparable.
1,500 null + 600 per condition; per-summary SE ≈ 0.048. Harness:
`scripts/study1_phase5_instrument_comparison.py` (modes `identity` / `pool` / `ladder` / `power` /
`tau-sweep`), which carries the object definitions, the two new generators and every readout below.

**Closed forms confirmed to ~1–9%:**

| quantity | closed form | predicted | measured |
|---|---|---|---|
| M_b off-diag SNR / ρ | ρ·N·√(T/2) | 498 | 495 / 493 / 494 (ρ = .02/.05/.10) |
| R_L1 off-diag SNR / ρ | ρ·N·√(m/2) | 288 | 277 / 280 / 279 |
| R_L1 / M_b | 1/√τ_s | 0.577 | 0.561 / 0.567 / 0.565 |
| Gbar_L1 null off-diag | 1 − τ³/(T(τ−1)) | 0.98500 | 0.98551 |
| Gavg_L1 null off-diag | a_τ²/(a_τ²+τ−1) | 0.18182 | 0.18238 |
| M_b null off-diag sd | √(2/(T·N(N−1))) | 0.002006 | 0.00203 |
| C⁽¹⁾ λ_max, PR | N, 1 | 24, 1 | 23.05, 1.08 |

**The τ_s ladder, measured directly** (ρ = 0.05, 800 windows/condition) — and note reading (a) is
*flat* in τ_s, as n_rep = 1 requires:

| τ_s | m | R_L1 / M_b | √(m/T) | Gbar_L1 / M_b |
|---|---|---|---|---|
| 2 | 450 | 0.683 | 0.707 | 0.008 |
| 3 | 300 | 0.536 | 0.577 | 0.007 |
| 5 | 180 | 0.441 | 0.447 | 0.008 |
| 15 | 60 | 0.250 | 0.258 | 0.009 |
| 60 | 15 | 0.119 | 0.129 | 0.016 |

**Generator (ii), the effect the hypothesis names** — triple separation relative to M_b, at
ρ = 0.02 / 0.05 / 0.10. Nothing reaches the incumbent; adding levels *costs* (the same dilution the
φ-grid amendment documented for the aggregate sweep):

| object | rel. M_b | |
|---|---|---|
| **M_b** | **1.000 / 1.000 / 1.000** | incumbent |
| R_L1 | 0.468 / 0.489 / 0.457 | (b), centred |
| R_L5_std | 0.382 / 0.353 / 0.327 | (b), centred, coordinate-standardised |
| Gsub_L2 | 0.322 / 0.358 / 0.486 | (b), uncentred |
| R_L2 | 0.269 / 0.255 / 0.268 | (b), centred |
| R_L5 | 0.229 / 0.180 / 0.150 | (b), centred |
| C1_whole | 0.013 / 0.013 / 0.012 | **retired 2026-06-24** |
| Gbar_L1 | 0.009 / 0.005 / 0.004 | **(a)** |
| Gbar_L5 | 0.004 / 0.002 / 0.001 | **(a)** |

**Generator (iii) is the disqualifier.** Phase 5 exists to separate relational structure (Outcome 1)
from individual-variance inflation (Outcome 6), so a primary **must** be blind to (iii). Joint-triple
power, 30 event vs 300 baseline, B = 999, α = 0.05 (Type-I 0.010–0.075 for every object):

| object | (ii) ρ=0.02 | (ii) ρ=0.05 | **(iii)** | (iv) |
|---|---|---|---|---|
| M_b | 1.000 | 1.000 | **0.060** | 1.000 |
| R_L5_std | 1.000 | 1.000 | **0.045** | 1.000 |
| R_L1 | 1.000 | 1.000 | **0.070** | 1.000 |
| R_L5 | 1.000 | 1.000 | 0.710 | 1.000 |
| R_L2 | 1.000 | 1.000 | **1.000** | 1.000 |
| Gavg_L1 | 1.000 | 1.000 | **1.000** | 0.100 |
| Gsub_L2 | 1.000 | 1.000 | **1.000** | 1.000 |
| **Gbar_L5** | **0.030** | **0.050** | **1.000** | 1.000 |

Two findings here, both new:

1. **Reading (a) has the worst possible profile**: α-level on the relational effect it exists to
   detect (0.030/0.050/0.085 across the ρ ladder) and **saturated on the non-relational one**. The
   uncentred sub-path objects likewise fire 330–10,000× harder on (iii) than M_b does, and harder on
   (iii) than on (ii). That is the **def-2 magnitude-domination failure verbatim** — the gate that
   retired the raw Gram `K` on 2026-06-14 (+18σ on (iii) vs ≤ +0.6σ on (ii)) — reproduced by the
   route-(c) form. Mechanism: `E[offdiag Gavg_L1] = a_τ²/(a_τ² + (τ−1)σ²)` depends on the per-egg
   variance σ², so scaling every egg's variance moves the statistic with no correlation present.
2. **Centring alone is not sufficient.** `R_L2` is centred and still rejects (iii) at power 1.000,
   because pooling *raw* signature coordinates across levels weights them by variance and the levels
   scale as σⁿ — so a variance change re-weights the pool. Only the coordinate-standardised
   `R_L5_std` is genuinely scale-invariant (0.045). Any signature correlation matrix fielded here
   must standardise per coordinate, or it re-inherits def-2 in a subtler form.

**Where the proposal does win, and why it still loses.** M_b is contemporaneous by construction, so
a purely lagged cross-egg coupling is its blind spot. Two new exploratory generators
(`LaggedInterEggGenerator`, `PureLagInterEggGenerator` — pairwise lag-1 coupling with M_b exactly
null; not §6.8 roster members). On pure lag-1 at ρ = 0.20, relative to M_b: R_L1 **32×**,
Gavg_L1 27× — the sub-path objects genuinely see what M_b cannot. But the *targeted* comparator, the
lag-1 cross-correlation matrix, scores **78×** — 2.4× better again, because it retains all T−1
replicates where the τ_s-scale signature retains m.

**Generator (iv), purely nonlinear.** D⁽²⁾ (the incumbent's nonlinear arm) 30.3× M_b; best signature
object R_L2 8.6×. Same cause, same factor.

### Verdict

The route-(c) analogue is beaten in every regime — by M_b where M_b applies, and by the
corresponding targeted per-second matrix where it does not — always for the same reason: the
per-second matrix keeps all T within-window replicates, the τ_s-scale signature keeps T/τ_s.

The coherence intuition behind the question is nevertheless right, and is **already satisfied** —
just organised on a different axis than feature map. The project has two inferential objects, and
each has one construction used consistently across both studies: *path law* → sub-path expected
signature (Study-1 Tests A/B + Phase 4, Study-2 sweep); *cross-unit dependence* → per-second
correlation matrix (Study-1 Phase 5, Study-2 §15, literally the same `correlation_matrix` code).
Imposing the feature map across that boundary would unify the wrong axis.

**Not a recommendation to change anything.** M_b stays. The one item worth carrying forward is
`R_L5_std` as a possible *exploratory* arm — one statistic-free object covering contemporaneous
(0.35× M_b), nonlinear (5.4× M_b) and lagged (1.8–4.9× M_b) coupling without naming the functional in
advance, which is the project's own anti-analytical-flexibility argument. That is an argument for an
additional arm, never for replacing a primary, and it is not proposed here.

### What this does *not* establish

* **One geometry.** N = 24, T = 900, τ_s = 3 (plus the τ_s ladder), L = 5. Production N = 65 is
  not measured, and the spectral summaries are N-amplified.
* **Above the anchor.** ρ ∈ {0.02, 0.05, 0.10}, well above §6.8.7's ρ_w = 6.85×10⁻⁴ (N = 24; 5.43×10⁻⁴ at N = 30, 2.46×10⁻⁴ at N = 65). The
  *off-diagonal* ladder is measured ρ-linear (495/493/494) so it transfers; the *triple* separation
  is superlinear in ρ and its ladder drifts (Gsub_L2 0.32 → 0.49 across the range). Power at the
  anchor itself is not measured — every object saturates at these ρ.
* **Resampled power.** The power table draws from one pool, so simulations share windows: it
  compares objects on common draws, it is not an independent power estimate. B = 999, linear kernel
  only; Phase 5's joint headline is RBF and pre-registered runs need B = 10,000.
* **The lagged generators are new and unvalidated beyond their own moment checks**, and are not
  §6.8 roster members.

---

## 2026-09-08 — Phase-5's summaries are near-deterministic in N, and §6.7's remedy was unimplemented (`network/` review round)

**Status of analysis at time of measurement:** none run on the archive — DRAFT, not OSF-locked.
Synthetic null substrate throughout (`BinomialNullGenerator`), through the real `run_phase5`
entry point. Recorded here because these numbers **steered two decisions** and were otherwise
living only in a commit message.

### The defect

§6.7's matching paragraph prefers an exact active-egg-set match for the matched baselines and
states the reason: it "cancels the N-dependence of the spectral-radius and participation-ratio
summaries in the event-vs-baseline contrast". `run_phase5` never read `Window.egg_ids` at all,
so it could neither prefer an exact set nor raise the shortfall flag §6.7 requires when falling
back to §4.5's ±2 active-egg-count criterion.

### The measurement

Pure null-vs-null, 20 event and 20 baseline windows per cell, T = 300 s, B = 1000, seed 7:

| N_event | N_baseline | joint (RBF) | offdiag | spectral radius | participation ratio |
|---|---|---|---|---|---|
| 6 | 6 | 0.906 | 0.379 | 0.973 | 0.989 |
| 6 | 8 | **0.001** | 0.354 | **0.001** | **0.001** |
| 8 | 6 | **0.001** | 0.573 | 0.078 | **0.001** |
| 30 | 32 | **0.001** | 0.855 | 0.141 | **0.001** |

`0.001` is the floor `1/(B+1)`. `|N_ev − N_bl| = 2` is **legal under §4.5 criterion 3**.

The mechanism, over 40 null windows per N — the summaries are functions of N, not of correlation:

| N | off-diagonal mean | spectral radius | participation ratio |
|---|---|---|---|
| 6 | −0.00251 ± 0.01610 | 1.1898 ± 0.0409 | 5.9063 ± 0.0341 |
| 8 | +0.00182 ± 0.01201 | 1.2600 ± 0.0604 | 7.8049 ± 0.0587 |
| 30 | +0.00024 ± 0.00311 | 1.6412 ± 0.0505 | 27.3188 ± 0.1488 |
| 32 | +0.00018 ± 0.00316 | 1.6790 ± 0.0509 | 28.9818 ± 0.1950 |

PR ≈ N to within a few percent with a per-window sd of ~0.03–0.06, so N = 6 against N = 8 is a
**~32σ** separation on data with no effect in it. The off-diagonal mean is the one summary that
does not carry N, which is why it is the only one that stays null in the table above.

### What chose the remedy — and why the obvious remedy was wrong

The natural reading of §6.7's sentence is an exact-**set** guard. Measured first:

| contrast | joint p |
|---|---|
| events on eggs {1..6}, baselines on eggs {1..6} | 0.9061 |
| events on eggs {1..6}, baselines on eggs {11..16} | 0.9061 |

**Bit-identical.** `run_phase5` reads the egg ids only to count them, so egg *identity* is not
load-bearing for any reported number and a set guard would have refused a contrast that is
provably unaffected. The guard is therefore on the **count**. A fourth cell showed the check
must pool both arms rather than compare them: a *single* arm holding a mix of N = 6 and N = 8
windows drives the joint to the floor too (joint p = 0.001, PR p = 0.001) while the two arms'
count sets are equal.

### What this does **not** establish

- Nothing about real archive data. Egg identity almost certainly *does* matter there (device
  heterogeneity); the measurement shows only that `run_phase5` cannot see it, so the exact-set
  preference remains an orchestration commitment and stays registered `absent`.
- Not a calibration failure. Every §6.8/§9 Phase-5 calibration path passes a single
  `n_eggs_per_window` to both arms, so no recorded calibration is contaminated — which is also
  why the §6.8.1/§6.8.2 Phase-5 Type-I arms have never been exercised on this composition.
- The exact rejection *rates* are seed-dependent; what is stable is the ~N-sized separation
  between the PR distributions, which is arithmetic, not sampling.

### A second measurement, on the test apparatus

`tests/network/test_matrix.py`'s `Σ_n K^{(n)} = K` check was documented as pinning
"two independent code paths … the two signature APIs against each other".
`gcpsig.paths.signature.signature_levels` calls `truncated_signature` and slices the result —
one `iisignature.sig` call, not two. Replacing `truncated_signature` with a reversed-vector
version leaves the assertion passing at `2.2e-11`. The check pins the `_level_offsets` block
partition and nothing else. Docstrings corrected; no code change (the reuse is correct).

---

## 2026-09-08 (second entry) — Phase 5's summaries track the *effective* sample c·T, and §6.7 matches only N (`network/` review round, E3 lens)

**Status of analysis at time of measurement:** none run on the archive — DRAFT, not
OSF-locked. Synthetic null substrate on both arms throughout, through the real `run_phase5`.
**This entry records a protocol gap; it does not close one.** No decision cut is moved here —
see *What is owed* at the end.

### The mechanism, derived and then confirmed

`z_score` imputes null trials to `0` (§5.1's locked invariant: "null trials carry zero
contribution to the path's increment"). Phase 5 feeds `z_score(window.trial_sums)` straight
into `np.corrcoef` and into D⁽²⁾, and reads neither `Window.valid_mask` nor `Window.coverage`.
An archive gap is a **whole missing second** — every egg is null at once — so the imputed
zeros are *shared across eggs at the same positions*. Two consequences, both derived in closed
form before being measured:

**M_b's spectral summaries.** Imputed positions contribute nothing to `Σ_t z_i z_j`, so the
off-diagonal estimate has effective sample `c·T` rather than `T`, and its sampling spread is
`≈ 1/√(c·T)`. That inflates `Σ_{i≠j} ρ̂²` and therefore lowers

>  **PR  =  N² / (N + Σ_{i≠j} ρ̂²)  ≈  N / (1 + (N−1)/(c·T))**

The off-diagonal *mean* is unaffected — which is why it is the one summary that stays null.

**D⁽²⁾.** `u_i(t) = z_i(t)² − ⟨z_i²⟩` equals `−⟨z_i²⟩ ≈ −c` at every imputed second, for
**every egg simultaneously** — a deterministic rank-1 positive common factor. That is what
generator (iv) *is*. Closed form `≈ c(1−c) / [c(2+(1−c)²) + (1−c)c²]`, N- and T-independent.

### Measured against the closed forms (60 null windows per cell, whole-second gaps)

| N | T | c | PR measured | PR predicted | D⁽²⁾ off-diag measured | predicted |
|---|---|---|---|---|---|---|
| 65 | 900 | 1.00 | 60.6680 ± 0.1193 | 60.6846 | +0.000034 | 0 |
| 65 | 900 | 0.90 | 60.2401 ± 0.1265 | **60.2403** | +0.048261 | +0.047619 |
| 30 | 900 | 1.00 | 29.0548 ± 0.0556 | 29.0635 | +0.000158 | 0 |
| 30 | 900 | 0.90 | 28.9512 ± 0.0586 | 28.9631 | +0.048371 | +0.047619 |
| 8 | 900 | 1.00 | 7.9402 ± 0.0143 | 7.9383 | −0.001844 | 0 |
| 8 | 900 | 0.90 | 7.9346 ± 0.0158 | 7.9315 | +0.046513 | +0.047619 |

The PR closed form is exact to four significant figures. The mechanism is not a hypothesis.

### The consequence, through `run_phase5` (20 v 20 windows, T = 900 s, B = 1000, **both arms pure null**)

Coverage imbalance **0.08 — inside §4.5 criterion 5's ±0.10**:

| N | joint (RBF, the §6.7 **primary verdict**) | offdiag | spectral radius | participation ratio | D⁽²⁾ |
|---|---|---|---|---|---|
| 8 | 0.3097 | 0.5874 | 0.5594 | 0.0939 | **0.0010** |
| 30 | **0.0010** | 0.1868 | 0.1848 | **0.0010** | **0.0010** |
| 65 | **0.0010** | 0.5734 | 0.0090 | **0.0010** | **0.0010** |

`0.0010` is the floor `1/(B+1)`. `active_egg_counts` is length 1 in every row — round 1's
guard fires correctly throughout and cannot see this, because it is on N and this is on `c·T`.

At **1 % gap — one tenth of §4.5's allowance** — with both arms null, D⁽²⁾ already sits at
`p = 0.000999`, event mean `−0.000298` against baseline `+0.005180`. For scale: the §6.8
generator **(iv)** that *calibrates* the D⁽²⁾ arm produces an off-diagonal mean of the same
order at `σ_log_sd = 0.10`. D⁽²⁾ is §6.7's "principled locus for the nonlinear reading of
Outcome 8" — a null M_b alongside a present D⁽²⁾ — and a 1 % archive gap produces that
pattern by itself.

### Why §4.5's tolerance does not cover this

§4.5's ±0.10 is justified in `pre_registration.md` on the ground that "the §5.1 network
average divides by √N(t) using the *pre-imputation* count, so each second keeps variance ≈ 1"
— a property of the **network-average** path. Phase 5 uses the raw per-egg z-series and never
forms the network average, so the justification does not transfer. This is the same
observation the 2026-09-02 §6.9.3 Decision 4 amendment already made and fixed **for band power
only**: "the justification is specific to statistics built on the network average". §6.7 is
the other family built off the raw per-egg series, and that amendment was not cascaded into it.

### The control that isolates the mechanism

Under **independent per-cell** missingness (rotten-egg masking rather than a network outage)
there is no effect at all: PR 29.072 → 29.055 from c = 1.00 down to c = 0.50, D⁽²⁾ flat. The
contamination is specific to **shared** gaps, which is exactly what an archive outage is.

### What this does **not** establish

- No reported number moves today. Every §6.8/§9 calibration path generates both arms from one
  construction at full coverage, so no recorded calibration is contaminated — and equally, the
  §6.8.1/§6.8.2 Phase-5 Type-I arms have never been exercised at unequal coverage.
- It is not evidence that the archive *has* such imbalances. The event/baseline coverage
  distribution is archive-gated and unmeasured.
- The N = 8 row shows the primary verdict surviving at 0.08; the contamination scales with N,
  so the roster era matters. It is not a claim that every Phase-5 run would reject.

### What is owed — a protocol decision, deliberately not taken here

At least three resolutions are defensible and they are **not** equivalent: (a) tighten §4.5's
coverage tolerance for Phase 5 specifically; (b) make the summaries coverage-invariant by
computing over valid seconds only — the §6.9.3 route, and a change to the statistic; (c) add a
declared-shortfall guard to `run_phase5` as the active-egg count has. Each needs a number or a
construction that is a pre-registration matter, and `Window.coverage`'s own docstring already
states the project's position: "choosing a minimum coverage would be a §5.3 pre-registration
matter, not an implementation choice". Per `CLAUDE.md`'s do-not list the mechanism is
diagnosed first and the cut is moved separately, if at all.

**Shipped in the meantime, disclosure only:** `Phase5Result` now carries `event_coverage` and
`baseline_coverage`, so a Phase-5 verdict cannot be read without the quantity that contaminates
it being visible beside it. Registered as `s1-phase5-coverage-matching`, status `absent`.

### Resolution, same day: the D² half is closed, the spectral half is not

The two halves turned out to need different remedies, and only one of them needs a number.
Measured before choosing:

| statistic | separation at 0.10 imbalance | with the seconds dropped |
|---|---|---|
| M_b off-diagonal mean | 0.11 | 0.11 — never contaminated |
| D⁽²⁾ off-diagonal mean | **191.09** | **0.07** — removed |
| participation ratio | 11.76 | 11.79 — **unmoved** |

D⁽²⁾'s contamination is an **imputation artefact**, so deleting the imputed seconds removes it
at the root and needs no threshold. PR's is a **T_eff bias** — `PR = N/(1 + (N−1)/(c·T))` — so
dropping the same seconds cannot help it, because the seconds are what `T_eff` counts. Acting on
the first without the second is therefore not half a fix; it is the whole fix for one statistic
and nothing at all for the other, which is why they are separated.

**Closed:** §6.7 D² excludes **unmeasured cells** (`docs/amendments.md` 2026-09-08, second
entry). Byte-identical at full coverage — `max |old − new| = 0.000e+00` over four generators ×
N ∈ {6, 30} × 8 seeds — which is what makes every prior D² measurement `unaffected` rather than
merely argued to be.

**Corrected the same day, and the correction is the more instructive half.** The first
implementation excluded whole *seconds* — every second at which any egg was unmeasured. That is
right only under the shared-gap model, which is the only model this section measured, because it
is the model that produced the defect. The archive's gaps are not that shape. On the one real day
(`tests/fixtures/basketdata-1998-08-21.csv`, read for missingness **structure** only — it
indicates nothing about where an effect sits, and one day of ~10,000 could not):

| quantity | value |
|---|---|
| cell-wise coverage | 0.917101 |
| per-egg coverage | 0.9457, 0.9472, 0.8708, 0.9046 |
| **fully-measured seconds** | **0.700694** |
| ∏ᵢcᵢ (independence prediction) | 0.705699 |
| seconds with **zero** valid eggs | **0.000000** |

Missingness is per-egg and essentially independent; there are no shared whole-second gaps in
that day at all. Retention under a per-second rule is cᴺ — **6 of 900 seconds** at N = 65,
c = 0.9171 — and the D⁽²⁾ it returned there was **+0.0187**, a *larger* artefact than leaving the
imputation in place (−0.000002). Per-cell exclusion fixes the shared-gap case identically
(−0.000249 at c = 0.90 against −0.000322 per-second, and +0.048102 unfixed) at no cost to any
other egg's data.

The general lesson, and it is not about coverage: **a remedy measured only against the mechanism
that motivated it has been tested on one input model.** The per-cell-missingness control was
already in this section, already recorded as showing no contamination — and it was read as
evidence that per-egg gaps were *harmless*, not as a warning that they were the **shape the
remedy would meet**. What found it was asking what the producer (`build_window`, and
`clean.py`'s per-egg rotten-mask periods) actually guarantees, rather than what the defect
demonstrated.

**Still open:** the spectral summaries' coverage tolerance, deferred to §9. The synthetic
measurement puts its onset between **0.002** (at the d-noise floor of 0.08–0.30, 400 replicates)
and **0.010** (clearly above it: PR separation 0.75 at N = 30, 0.84 at N = 65) — recorded as the
starting point for that calibration, **not** adopted as a cut. What §9 additionally needs, and
synthetic data cannot supply, is whether real matched baselines can meet whatever tolerance is
chosen; that is archive-gated.

---

## 2026-09-08 (third entry) — two latent couplings recorded, not built (`network/` round 5, reuse lens)

**Status:** none run on the archive — DRAFT. Both are **latent**: no production path reaches
either today, and both are recorded rather than fixed because the fix is speculative until the
§7 orchestration layer lands. Recorded here so that layer's author finds the measurement instead
of the defect.

### `_child_seeds` collides at the documented default, and the project's own remedy is next door

`gcpsig.network.phase5._child_seeds` and `gcpsig.alternatives.timing_archive._child_seeds` are
byte-identical bodies that both default to `RNG_SEED`. At that default **all five streams
collide**:

```
phase5._child_seeds(None, 5)         == timing_archive._child_seeds(None, 5)   -> True
intersection size                                                              -> 5
```

`mmd/permutation.py` keys its *default* RNG on `SeedSequence([RNG_SEED, n, m])`, but the
**explicit-seed** branch both callers take is a bare `default_rng(seed)` with no size keying — so
the same seed, the same `(n, m)` and the same `B` give bit-identical relabelings. The slots are
consumed in different orders (Phase 5: 0–2 per-summary, 3 joint, 4 D²; §6.9.4: 0 joint-linear,
1 joint-RBF, 2–4 per-metric), so *different reported tests* would share a stream.

Measured coupling with the data held fixed, so all variation is Monte-Carlo — 300 permutation
seeds, B = 2,000, n = 16 / m = 20:

| feature correlation across the 36 windows | Corr(p_A, p_B), **shared** slot | **independent** seeds |
|---|---|---|
| +0.92 | **+0.2384** | +0.0509 |
| +0.001 | −0.0722 | −0.0320 |

The coupling is ≈ 0 when the two channels are unrelated and material precisely when they are —
which is the Outcome-10 regime §6.9.4 exists to detect. §12.1 reports both p-values as separate
ledger entries and §7.7 rule 1 conjoins them.

**Why not built.** No production caller reaches it: every current `run_phase5` caller passes an
explicitly derived seed, and the orchestration layer that would run §6.7 and §6.9.4 on one
window set is deferred while the archive is under repair. Building a `salt` parameter now would
be an API nobody calls. **The remedy is already in this codebase and should be reused rather
than reinvented** — `controls/runners/uniformity.py` seeds "off a `control_id + '.phase5'` salt
so the Phase-5 stream is independent of the Test A stream and of the other §6.8.x control".
Verified that a `salt=""` default reproduces today's Phase-5 seeds exactly, so adopting it moves
no recorded Phase-5 number; §6.9.4's numbers *would* move, which is a measurement-cascade
question for `alternatives/`.

### `_standardise_pooled` has one importer and one copier, and the justification split between them

`controls/runners/event_set_calibration.py` **imports** `_standardise_pooled` and `_child_seeds`
from `phase5`; `alternatives/timing_archive.py` **copies** both under a "Mirrors
:func:`gcpsig.network.phase5._standardise_pooled`" claim that nothing enforces. Bodies are
byte-identical as of 2026-09-08. The instructive part is that the *documentation* had diverged
in the direction that matters: the definition carried the permutation-validity argument and the
copy carried the degenerate-input policy ("zero-variance coordinates pass through unscaled"), so
neither statement of "the pooled coordinate standardisation" was complete. The policy sentence
has been moved into the definition; the duplication itself is `alternatives/`' to remove, and
its removal repoints one import in `tests/alternatives/test_timing_archive.py`.

A change to `phase5`'s standardisation reaches the importer and not the copier, and no test in
`tests/network/` calls `_standardise_pooled` at all — the surface's own tests re-derive the
transform inline, deliberately, per `testing_instructions.md` §2.3.

---

## 2026-09-08 (fourth entry) — D⁽²⁾ is available-case, not pairwise-complete, and attenuates by exactly the coverage factor (`network/` round 6, conformance lens)

**Status:** none run on the archive — DRAFT. Synthetic throughout. **This entry records a
measured residual and a pending §6.7 decision; it moves no cut and changes no estimator.**

### What the estimator actually is

`_second_moment_offdiag` computes the numerator `Σ_t u_i u_j` over the pair's common measured
seconds `T_ij` (unmeasured cells are zeroed), while `cosine_normalise` divides by norms taken
over each egg's **own** measured seconds `T_i, T_j ⊇ T_ij`. That is **available-case estimation
with marginal denominators** (Little & Rubin 2002 §3.4) — *not* the pairwise-complete estimator,
and not the convention this project already froze for the analogous Study-2 object:
`docs/gcp3_exploratory_design_notes.md` — *"Frozen default: **pairwise-complete estimation**
(entry (i,j) averaged over bins where both eggs report; M̄ may lose PSD … but permutation
applies the *identical* estimator, so calibration validity is preserved)"*.

### The residual, measured (N = 65, T = 900, independent per-cell gaps, real coupling)

| coverage c | ours | pairwise-complete | ratio |
|---|---|---|---|
| 1.0000 | 0.09885 | 0.09885 | 1.0000 |
| 0.9500 | 0.09394 | 0.09890 | **0.9498** |
| 0.9171 | 0.09095 | 0.09920 | **0.9169** |
| 0.8500 | 0.08439 | 0.09931 | **0.8498** |
| 0.7000 | 0.06997 | 0.09996 | **0.7000** |

The ratio *is* `c`, to four decimals. The pairwise-complete value is flat. So under missingness
the shipped statistic is not a correlation — it is a correlation times the coverage.

### The consequence, and why every existing test is blind to it

Both arms carrying **identical true coupling**, only coverage differing by 0.10 — the §4.5
criterion-5 bound — N = 30, T = 900:

| generator | shared gaps | independent gaps (the archive's) |
|---|---|---|
| pure null | 0.20 sd | 0.05 sd |
| real second-moment coupling | 0.06 sd | **5.61 sd** |

All four D⁽²⁾ coverage tests written earlier today are **doubly** outside that cell: the
`_gapped` helper drops whole *seconds* (so every pair's overlap is 1 and there is nothing to
attenuate) and every one uses `BinomialNullGenerator` (ρ = 0, so there is no coupling to
attenuate). Round 4 established that the archive's gaps are independent and corrected the
construction for it — and the validation was never re-run in the regime that correction
established. **That is the same defect shape as the one round 4 fixed**, one level up: a remedy
validated only in the regime that motivated it.

### The trade-off, stated fairly

Zeroing keeps `uᵀu` a genuine Gram matrix, so D⁽²⁾ is PSD by construction — the hazard
`proposal_study2.tex` names when it says complete-case binning guarantees "the
positive-semidefiniteness that pairwise-complete estimation would jeopardise". Two facts weigh
against that mattering here: D⁽²⁾'s only readout is the **off-diagonal mean**, for which PSD is
not load-bearing; and Study 2's own §15 sweep arm accepts the PSD loss explicitly, on the
ground that permutation applies the identical estimator to observed and permuted selections.

### Owed

A §6.7 decision on the estimator. Pinned meanwhile by two tests: one characterising the
attenuation as ≈ c (passing), one asserting coverage-invariance under coupling
(`xfail(strict=True)`, so it flips to a failure the moment the estimator changes and to a pass
the moment it is fixed).

### Also from this round, closed rather than deferred

- `leading_eigenvector_participation`'s non-symmetric branch took `Re(v)` where the Anderson
  IPR is defined on `|v|` (Bell & Dean 1970; Edwards & Thouless 1972). On a 90° rotation it
  returned **1.0** — total localisation — where the truth is **2.0**, full delocalisation: the
  maximally misleading value for a §7.8 B1 global-vs-clustered discriminant. Provably
  output-identical for every current caller (production passes only symmetric matrices, which
  take the `eigh` branch), and the branch was entirely untested. Fixed.
- The `λ_max = 1 + (N−1)ρ` identity is stated unqualified but is a **population** identity. The
  sample matrix Phase 5 builds sits at `1.571 ± 0.019` at ρ = 0, N = 65, T = 900, against the
  identity's 1.000 — the Marchenko–Pastur edge `(1 + √(N/T))² = 1.610`. The comparative claim
  is unaffected and the offset is common to both arms at matched (N, T). Qualified in place.
  - *Corrected 2026-09-10.* The sentence above equates two different numbers: `1.610` is the
    **asymptotic** Marchenko–Pastur upper edge, and the finite-sample null sits *below* it, not
    at it. The quoted spread also does not reproduce. Re-measured through the module's own
    `correlation_matrix` → `spectral_radius`, R = 2,000, `default_rng(20260910)`, ρ = 0:
    **mean 1.5678 (SE 0.0006), replicate sd 0.0259** for Gaussian increments and 1.5678 / 0.0270
    for Binomial(200, ½) z-scores — so `± 0.019` was not this construction's replicate sd, and
    the null sits **0.042 below** the edge. The mean agrees with the original to two decimals.
    The docstring's further claim that the identity becomes a good approximation from ρ ≈ 0.02 —
    previously unrecorded — also measured here (equicorrelated Gaussian, R = 400 per ρ,
    `default_rng(1)` shared across ρ in order): sample λ_max exceeds `1 + (N−1)ρ` by **+56.8 %**
    at ρ = 0, +21.4 % at 0.005, **+10.4 % at 0.01, +4.7 % at 0.02**, +2.2 % at 0.05. The claim
    holds. No conclusion moves; the comparative claim never depended on the offset's exact
    value. Docstring corrected to match.
- **Zero of 20 functions on this surface carried a `References` block**, and all three
  module-level blocks cite only our own protocol documents. All **8** PDFs in `docs/papers/`
  return zero hits for every construct here. `References` added to the four load-bearing
  functions, each naming what is *not* held on disk.

---

## 2026-09-08 (fifth entry) — mutation campaign on `network/` (196 mutants)

**Harness:** `scripts/mutation/{generate,run_slice}.py` at `67570f4`, 4 shards with **separate
workdirs** (a shared workdir corrupts results and *inflates* the kill rate —
`testing_instructions.md` §6).

```
total 196   killed 112   survived 82   error 2      kill rate 112/194 = 57.7%
by operator: const 102, cmp 37, domain 25, arith 24, bool 6, stmt 2
```

**Two survivors were gaps in tests written earlier the same day, and both are now closed.**

1. **`statistics.py:423`, `domain:drop-abs`.** Round 6 fixed the non-symmetric branch of
   `leading_eigenvector_participation` from `np.real` to `np.abs` — and added no test.
   Reverting the fix left all 81 tests green. The conformance lens had explicitly recommended
   "one line … **plus a rotation-matrix test**"; only the one line was taken. Now pinned by
   `TestLeadingEigenvectorNonSymmetricBranch`, mirroring the complex-eigenvalue case
   `spectral_radius` already had.
2. **`phase5.py:597–598`, `domain:stat-mean->median`.** Round 3's `event_coverage` /
   `baseline_coverage` disclosure was tested with every window in an arm at one coverage, so
   mean and median coincided. The arm is now deliberately skewed (three windows at 1.0, one at
   0.6: mean 0.90, median 1.0).

**One reported survivor was a false negative, and it is the documented caveat working.**
`statistics.py:206 domain:axis=1->0` — flipping the degeneracy guard's axis — is reported
`survived` but is **killed** on a direct run (2 failures). `run_slice.select_tests` falls back to
the *mirror* test file when no coverage map is supplied, and the killing tests live in
`test_phase5.py`, not the mirror `test_statistics.py`. The harness's own docstring states this:
"`survived` under mirror selection is an *upper bound* on weakness". So the survivor list is a
worklist, not a verdict, and each entry needs a direct re-run before adjudication — which is how
the two real ones above were separated from it.

**Not adjudicated individually:** the remaining 79 survivors are dominated by
`const:int-plus1/minus1` on validation bounds already covered by typed guards with their own
tests, and by `bool-flip` on dataclass field declarations. Consistent with the project's four
prior campaigns, which produced **29 findings and zero that changed a number** — the harness
perturbs code that exists and cannot see a missing guard, which is why it runs *after* the
reading lenses rather than instead of them.

## 2026-11-26 — the coverage dependence is the effective sample of each egg pair's correlation, so reading reported seconds only does not remove it; standardising each window against its own null does (per-window check)

**Status of analysis at time of measurement:** none on the archive. Synthetic null windows only.
**This entry measures; it moves no registered value.** The owner decided on 2026-11-26 that
candidate constructions for Phase 5's exposure to coverage and to egg counts are measured on
synthetic data before one is chosen, by amendment. This is the first part of that measurement:
one window at a time. The second part runs the candidates through Phase 5's two tests on the main
set's calendar, on Vanda.

**What was run.** `scripts/study1_phase5_coverage.py per-window` at `12390e0`, seed `2026112601`
(fixed in the driver before the run, amendment 2026-10-08), 8 workers. 900-s windows of Gaussian
z-trials, 400 windows a cell, under three gap models: *shared*, whole seconds missing at random
for every egg at once; *per-cell*, each egg-second missing independently; *mixed*, a 45-s outage
plus 10% per-egg loss. Each window's triple of M_b summaries is read three ways:

1. *registered*: §6.7's triple, null trials imputed at 0 (`network.period.tile_triple`);
2. *reported only*: each egg pair's correlation over the seconds both eggs report;
3. *standardised*: the registered triple less its null mean, over its null SD, coordinate by
   coordinate, from 100 draws of null trials on the window's own valid cells.

**Disclosed:** a scratch version of this check (not committed; 300 and 400 windows, other seeds,
no per-cell 0.9 cell) ran first, found the same, and is why the second part measures the
standardised construction in place of the reported-only one the owner was shown. The numbers below
are the committed run's.

### Shift of each cell's mean from the first cell's, in the first cell's per-window SD

| gap model | eggs | coverage | registered: radius / PR | reported only: radius / PR | standardised: radius / PR |
|---|---|---|---|---|---|
| shared | 30 | 1.00 | 0 / 0 (reference) | 0 / 0 | 0 / 0 |
| shared | 28 | 1.00 | −0.57 / **−30.96** | −0.57 / −30.96 | +0.01 / −0.03 |
| shared | 32 | 1.00 | +0.56 / **+30.80** | +0.56 / +30.80 | +0.02 / −0.02 |
| shared | 30 | 0.90 | +0.85 / **−1.68** | +0.85 / −1.69 | +0.08 / −0.03 |
| shared | 30 | 0.50 | +5.97 / −14.65 | +5.99 / −14.70 | +0.03 / −0.13 |
| per-cell | 30 | 0.90 | +0.04 / −0.06 | **+1.51 / −3.56** | +0.05 / −0.07 |
| per-cell | 30 | 0.50 | +0.05 / −0.03 | **+13.35 / −41.45** | +0.05 / −0.03 |
| mixed | 30 | — | +0.29 / −0.70 | +1.78 / −4.35 | −0.07 / +0.06 |

The off-diagonal mean moves by at most 0.11 SD under every construction, as the 2026-09-08 entry
derived. The standardised triple's mean lies within 0.111 of 0 in every cell (standard error
0.05) and its SD within 0.95–1.10; its 5% and 95% quantiles sit at about −1.6 and +1.7 in every
cell, the radius's right skew included.

### The mechanism

A null pair's correlation has variance about 1/n, n the seconds its estimate effectively reads.
Under whole-second gaps n = c·T for every pair, with or without imputation: an imputed second adds
nothing to the cross-product or to either sum of squares. So reading reported seconds only leaves
the registered triple where it was (the shared rows are equal to two decimals). Under per-egg gaps
the imputed estimator's variance stays 1/T, because the cross-product over the c²T seconds both
eggs report is divided by the cT seconds each one does, while the reported-only estimator divides
by c²T, so its variance is 1/(c²T). The reported-only construction therefore *creates* the
dependence on the gaps the archive's real day mostly has (2026-09-08, second entry). The
dependence is the effective sample, not the imputation, and a construction that removes it has to
condition on each window's own pattern of valid cells, which the standardised one does.

### What this does not establish

- It reads one window at a time. Whether the standardised construction's residual differences of
  shape (third moments and beyond) are visible to the joint RBF test at 465 against 4,650 windows,
  and what it does to power, is the second part's question.
- Gaussian z-trials, whole-second or independent per-egg gaps, and a roster fixed within a window.
- It does not touch D⁽²⁾, read on valid cells since amendment 2026-09-08.

### What follows

The second part (`plan`, 800 tasks: 400 central sets and 400 period sets on the main set's
465-event calendar, design sha256 `24e0b0aa…`): Phase 5's joint RBF test and the period reading's
block test under event-side whole-second gaps of 9, 45 and 90 s, event-side egg shortfalls of 1
and 2, varying rosters, and an effect grid, for the registered, standardised and (period rule)
equal-count constructions, one level line a construction and null cell, fixed in the driver before
any replicate. Its null table (49 keys, 4,000 draws each) reproduces the closed form
PR ≈ N / (1 + (N − 1)/(c·T)): 29.062 against 29.063 at 30 eggs and 900 s, 28.961 against 28.963 at
810 s, 60.681 against 60.684 at 65 eggs. On Vanda, run clone `~/gcpsig-p5cov` at `12390e0`
(from a bundle; nothing pushed), smoke job `1629627` (one set of each rule).

## 2026-11-26 (second entry) — the smoke: a shared null table is a bias the period reading resolves, so a key one arm reads more than the other is drawn a million times

**Status of analysis at time of measurement:** none on the archive. Synthetic sets only. The
smoke steered two design changes before any replicate of the run; neither touches a line.

**What was run.** Vanda job `1629627` at `12390e0` (plan design `24e0b0aa…`): task 0, the first
central set, 4,132 s, and task 400, the first period set, 1,308 s, on GN-A40-075, peak RSS 0.81 and
0.23 GB. Both records are well formed: every cell holds its p for each construction, the
one-key effect cells their copies.

**What it showed.**

- *Central, one set.* The registered joint test reads the floor, p = 0.01 at B = 99, in
  `c_gap_45`, `c_gap_90`, `c_short_1` and `c_short_2`, as the 2026-09-08 entry predicts; the
  standardised construction reads 0.67, 0.75, 0.75 and 0.36. `c_null` reads 0.63 under both.
- *Period, one set.* The standardised construction read the floor, p = 0.001 at B = 999, in
  `p_gap_9` and `p_short_1`, as the registered did.

**The cause, and why it is the table and not the construction.** Every tile with a key reads the
same estimate of that key's null mean, so the estimate's error is common to them: a bias between
two keys, not noise. At 4,000 draws a key that error is about σ/63 a key, and the difference of two
keys' errors about σ/45. The period reading weights each of the 23,291 event tiles by its event's
1/√(tiles); its event-weighted mean difference has a standard error of about 0.01σ, so a bias
of 0.022σ is resolved. The central contrast (465 against 4,650 windows) resolves about 0.15σ and
does not see it. Rebuilt at a million draws, the participation ratio's offset between the 29-egg
and 30-egg keys moved by 0.0019, about 0.03 of a tile's SD: −0.93659 at 4,000 draws, −0.93846 at
a million. A construction drawing each window's own null independently has no shared error, and a
table used in production would need the same precision.

**What changed** (`bf3c896`, before any replicate of the run):

1. A key one arm reads more than the other (every key at 28–30 eggs) is drawn 1,000,000 times, in
   chunks of 50,000 combined by Chan et al.'s update. The keys at 20–27 and 31–65 eggs are read
   only by the central roster cells, where an event and its own baselines share a key, so a key's
   error moves both arms alike; they stay at 4,000.
2. The period effect grid was 1, 2 and 3 × the spread total; the smoke's one set read p = 0.001 at
   all three for the registered and standardised constructions. It is 0.25, 0.5 and 1.

**A check of the fix, not part of the result.** The two failing cells on the rebuilt table (plan
design `01a74477…`), standardised construction only, set 0 and twenty sets at replicates
5000–5019, outside the run's: `p_gap_9` rejected at 0.05 in 3 of 21 (set 0: 0.027), `p_short_1` in
0 of 21 (set 0: 0.393). Three of 21 has probability 0.085 at a true level of 0.05, so this check
does not resolve a residual excess in the gap cells; the run's level line, at 400 sets, does.

**The run.** Vanda job `1630147` at `47b5995` (job file pinned to `bf3c896`), 72 cores for 11 h
on `personal-e1353371`, 800 tasks, about 604 core-hours at the smoke's timings. Run clone
`~/gcpsig-p5cov` from a bundle; nothing pushed. Records in `~/s1_p5cov_main/records`.

## 2026-11-27 — the run: the registered summaries fail every level line a coverage gap or an egg shortfall touches; standardising each window against its own null holds every one and raises power where rosters vary; equal-count blocks do neither

**Status of analysis at time of measurement:** none on the archive. Synthetic sets only. **This
entry measures; it moves no registered value.** The choice of construction is the owner's.

**What was run.** Vanda job `1630147`, 800 tasks at `47b5995` (the driver pinned to `bf3c896`,
plan design `01a74477…`, null table drawn a million times a key where one arm reads it more than
the other: the 2026-11-26 second entry's fix), composed by `scripts/study1_phase5_coverage.py
compose` at the same driver. 400 sets a cell; the central rule at B = 99 on 465 events against
4,650 baselines, the period rule at B = 999 on the 465-event calendar's blocks. The lines were
fixed in the driver before any replicate: each construction's level on each null cell, its
rejections at 0.05 with an exact binomial upper tail against 0.05 of at least 0.01.

### The level lines (rejections at 0.05 of 400; `FAIL` where the tail is below 0.01)

| cell | registered | standardised | equal-count |
|---|---|---|---|
| `c_null` | 0.062 | 0.062 | — |
| `c_gap_9` (coverage 0.99) | **0.667 FAIL** | 0.045 | — |
| `c_gap_45` | **1.000 FAIL** | 0.058 | — |
| `c_gap_90` | **1.000 FAIL** | 0.068 | — |
| `c_short_1` | **1.000 FAIL** | 0.060 | — |
| `c_short_2` | **1.000 FAIL** | 0.055 | — |
| `p_null` | 0.040 | 0.040 | 0.040 |
| `p_gap_9` | **1.000 FAIL** | 0.052 | **1.000 FAIL** |
| `p_gap_45` | **1.000 FAIL** | 0.045 | **1.000 FAIL** |
| `p_short_1` | **1.000 FAIL** | 0.068 | 0 (every set untested: no block kept) |
| `p_roster` | 0.058 | 0.055 | 0.035 (132 of 465 blocks kept) |

Ten registered and equal-count lines fail; every standardised line holds. The two standardised
cells nearest their line, `c_gap_90` and `p_short_1` at 27 of 400, have tails of 0.073.

### Power (rejections at 0.05 of 400)

| cell | registered | standardised | equal-count |
|---|---|---|---|
| `c_effect_0.2` / `0.35` / `0.5` | 0.175 / 0.438 / 0.795 | the same (one key) | — |
| `c_effect_roster_0.2` / `0.35` / `0.5` | 0.018 / 0.175 / 0.465 | 0.182 / 0.410 / **0.772** | — |
| `p_effect_0.25` / `0.5` / `1.0` | 0.245 / 0.810 / 1.000 | the same (one key) | the same |
| `p_effect_roster_0.25` / `0.5` / `1.0` | 0.045 / 0.075 / 0.095 | 0.198 / **0.795** / 1.000 | 0.062 / 0.268 / 0.858 |

Where every window has thirty eggs and full coverage the three constructions read the same p by
construction. Where egg counts vary, the registered summaries lose most of their power, the period
reading almost all of it (0.095 at the multiple that reaches 1.000 with one count), because the
count's own spread swamps the effect; the standardised construction keeps the one-count curve.

### What it establishes

- **The registered Phase 5 is not valid under the imbalances §4.5 admits.** A 9-second gap in each
  event window, coverage 0.99, sends the central joint test to 0.667; a one-egg shortfall, inside
  §4.5's ±2, to 1.000. On the period reading the same holds for an outage or an egg loss that goes
  with the events.
- **Equal-count blocks guard the egg count only**, and by dropping blocks: they fail both gap cells
  and keep no block when an egg leaves at every event.
- **Standardising each window's triple against its own null holds every line measured**, and under
  varying rosters it multiplies power, 0.465 → 0.772 for the central reading and 0.075 → 0.795 for
  the period reading at half the claimed total.

### What it does not establish

- Whole-second gaps only, and rosters fixed within a window; the archive's mix of whole-second and
  per-egg gaps is not drawn. The per-window check (2026-11-26) found per-egg gaps leave the
  registered summaries unmoved and the standardised ones too.
- Gaussian z-trials; thirty eggs in the non-roster cells.
- The standardised construction read off a table by (eggs, seconds); on the archive each window's
  null would be drawn on its own valid cells, whose error is independent window to window. Its
  precision and cost there are not measured.
- Phase 5's floors (the period reading's 1.437e-3, §9.2) were measured on the registered
  statistic and would be measured again under another construction.

### What follows

A decision for the owner, by amendment: which construction Phase 5's two readings use. The
measurement of §6.8.1's split levels (`docs/phase6_diagnostics.md` 2026-11-27) found the central
Phase 5 stream conservative under the tuning set's varying rosters, so the null control's Phase-5
arm fails under the registered construction whatever its levels: the same mechanism, read on a
null control.

## 2026-11-27 (second entry) — the standardised construction's cost: 1.25 s a 900-second window at 65 eggs on one core, close to linear in the egg count; 47 to 95 core-hours a run on the main set, about 590 to 790 Vanda core-hours over every run that reads Phase 5

**Status of analysis at time of measurement:** none on the archive. Synthetic windows and the
calibrations' planned geometries only; no archive file read. **This entry measures; it moves no
registered value.** Amendment 2026-11-27 estimated the construction's cost on the archive, about 2
core-hours for the central reading and about 60 for the period reading's tiles, and said it was not
measured.

**What was run.** `gcpsig.network.phase5.standardised_triple` at `e3c2d4c` (1,000 null draws a
window), on binomial 900-second windows with every second valid, at 13 egg counts from 10 to 138,
five windows each, the median taken; one thread (OMP, OpenBLAS and MKL at 1), on the workstation.
Seed 2026112703, fixed before any draw. The per-window cost was then summed by egg count,
interpolated linearly, over each geometry's events. The main set comes from the period battery
calibration's plan (465 events, 23,291 tiles, the `main_thinned` rosters of at most 65 eggs a
year) and from the central calibration's `main_upper` rosters (37 to 138, every egg with a host
period open), as a bracket. The tuning set comes from the split levels' plan (41 events, 808
tiles, rosters of 10 to 37 eggs). A central window is read with ten baselines at its event's
count, and a tile in six schedules. Every tile counts, an upper bound on the kept positions.
Script, timings and sums: `results/study1_phase5_cost_2026-11-27/`.

### Per window (seconds, one core)

| eggs | 10 | 20 | 30 | 37 | 45 | 55 | 65 | 80 | 100 | 120 | 138 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| standardised | 0.18 | 0.33 | 0.50 | 0.66 | 0.83 | 1.03 | 1.25 | 1.58 | 2.15 | 2.73 | 3.37 |

The registered triple costs a 460th of the standardised one at 10 eggs and a 1,220th at 138:
the batched draws run faster per draw than one window's triple alone.

### Per run (workstation core-hours)

| run | central | period | total |
|---|---|---|---|
| main set, `main_thinned` | 1.7 | 44.9 | 46.6 |
| main set, `main_upper` | 3.4 | 91.2 | 94.6 |
| headline and §8's two arms (amendment 2026-11-26, second entry), `main_thinned` / `main_upper` | | | 140 / 284 |
| one §6.8.1 or §6.8.2 replicate, tuning set | 0.05 | 0.66 | 0.71 |
| each null control at 200 replicates | | | 141 |

**In all: 420 to 570 workstation core-hours, about 590 to 790 on Vanda** at the 1.4 times the
battery smoke measured there. §6.8.6's leave-outs re-run Phase 3 only, and Test D's perturbations
do not touch Phase 5, so neither adds to it. The calibrations that read the registered triple, the
construction's limit at one egg count (amendment 2026-11-27), add nothing either.

### Checks

- **The amendment's estimates hold.** About 2 and about 60 core-hours a run sit inside the
  measured bracket, 1.7 to 3.4 and 45 to 91.
- **The timing predicts a run in flight.** Phase 5 under the construction on one tuning-set
  replicate is 2,539 s here. With Test A's 373 s and the factor 1.4, a task of five replicates is
  about 5.7 hours on Vanda. The split levels' re-measurement (Vanda `1636446`, `1636447`) recorded
  its first 144 tasks at about 6.

### Precision, stated, not measured

With K draws, a window's null mean carries error variance σ²/K, and its SD a relative error of
about 1/√(2(K − 1)). So a standardised coordinate z carries added variance of about (1 + z²/2)/K,
independent window to window: 0.0015 at |z| = 1 and 0.003 at |z| = 2, for K = 1,000. This is the
"about a thousandth" amendment 2026-11-27 states. It was not measured on the archive's geometry.

### What follows

Nothing changes. The construction is most of a null-control replicate's cost, 2,539 of about 2,900
s on the workstation. Over the protocol it is about a fifth of the period battery's stage one,
about 3,700 Vanda core-hours.


## 2026-12-04 — D² pairwise-complete is flat in coverage at the geometry the attenuation was found at, and identical coupling across a coverage gap of 0.10 no longer separates (amendment 2026-12-04, third entry)

**Status of analysis at time of measurement:** none on the archive. Synthetic throughout.
**This entry measures the construction the amendment adopts; it moves no cut.**

**Why.** Amendment 2026-12-04 (third entry) makes §6.7's D² a pairwise-complete correlation, each
egg pair normalised over the seconds both eggs measured, and keeps each egg de-meaned over its own
measured seconds. The reference the 2026-09-08 (fourth entry) record found flat in coverage did
not record which de-meaning it used, so the amendment owed this construction's own flatness,
measured at that record's geometry before it landed.

**What was run.** `scripts/diagnostics/d2_pairwise_flatness.py`, seed `2026120403`, fixed in the
script before any replicate (amendment 2026-10-08). Workstation, under a minute. It ran on the tree
the amendment's commit records, before the commit, on `c84ed92` with the change applied. Trial sums
are float32, as the archive stores them, and a float64 run gave the same output to the digits
printed.
- **Flatness:** N = 65, T = 900, generator (iv) (`SharedVolatilityGenerator(sigma_log_sd=0.5)`),
  each egg-second missing independently. 60 windows at each coverage, the same 60 trial draws at
  every coverage, only the masks differing. Beside each value, the earlier estimator (the Gram
  `uᵀu` normalised by its own diagonal) on the same windows.
- **Separation:** two arms of 12 windows, N = 30, T = 900, identical true coupling, coverage 0.82
  against 0.92, a gap of 0.10 (§4.5 criterion 5's bound). The arm-mean difference in sd, over 20
  repetitions, for each estimator under the pure null and under generator (iv).

### Flatness

| coverage | pairwise-complete, mean (se) | earlier estimator | earlier / pairwise-complete | pairs left out |
|---|---|---|---|---|
| 1.0000 | 0.09895 (0.00079) | 0.09895 | 1.0000 | 0 |
| 0.9500 | 0.09880 (0.00080) | 0.09390 | 0.9504 | 0 |
| 0.9171 | 0.09889 (0.00080) | 0.09069 | 0.9170 | 0 |
| 0.8500 | 0.09858 (0.00076) | 0.08388 | 0.8508 | 0 |
| 0.7000 | 0.09853 (0.00082) | 0.06905 | 0.7008 | 0 |

### Separation of two arms with identical coupling, coverage 0.82 against 0.92

| generator | pairwise-complete | earlier estimator |
|---|---|---|
| pure null | −0.28 sd (spread 1.02) | −0.27 sd (spread 1.06) |
| generator (iv), σ 0.5 | **+0.07 sd** (spread 1.05) | **−4.02 sd** (spread 1.19) |

The spread is the sd of the separation over the 20 repetitions, so the standard error of each mean
is about 0.23.

### Reading

- **Flat.** The pairwise-complete value moves from 0.09895 at full coverage to 0.09853 at 0.70, half
  a standard error. On the same windows the earlier estimator falls to 0.7008 of it at 0.70, the
  attenuation by the coverage the 2026-09-08 record found (0.7000 there), reproduced.
- **The arms no longer separate.** Under generator (iv) the earlier estimator puts identical
  coupling 4.02 sd apart at a coverage gap of 0.10, in the direction of the lower-coverage arm; the
  pairwise-complete estimator puts it at +0.07 sd. The 2026-09-08 record measured 5.61 sd for the
  earlier estimator on its own draws. Under the null the two estimators read alike, as they
  should, since there is nothing to attenuate.
- **No pair was left out** at any of these coverages: at T = 900 every pair shares hundreds of
  seconds.

### Caveats

- One coupled generator (iv) at one σ, independent per-cell gaps only. Whole-second gaps need no
  measurement: there every pair's common seconds are both eggs' own, and the value equals the
  earlier estimator's to the bit (`tests/network/test_phase5.py`, `TestD2IsPairwiseComplete`).
- Gaps placed at random. A gap pattern that depends on the trial values is not modelled.

## 2026-12-05 — Phase 5's period reading against generator (v) spread over each event's registered period: 0.80 of sets reject at 17.05 × ρ_w(N, S_e), and below 13.5 it reads at its null rate; pooling the tiles does not bring sign-balanced structure within reach at GCP's scale

**Status of analysis at time of measurement:** none on the archive. Synthetic sets only; no archive
file read. **This entry measures; it moves no registered value and decides nothing.** The owner's
question of 2026-12-04: §6.9.9's design measurement put Phase 5's central reading's 80% point for
generator (v), sign-balanced pairwise structure the aggregate cannot see, at 8.74 × ρ_w
(`docs/alternatives_diagnostics.md` 2026-12-04), and whether the period reading (§6.7, amendment
2026-11-25), which reads every tile of an event's registered period, does better against a (v) that
persists over the whole period was not measured.

**What was run.** `scripts/study1_phase5_period_v.py` at `59e1a13` (its sha256 `d7ff57ac…`, recorded
by the run), `gcpsig` at `0adf05e` (no file the measurement executes differs from `59e1a13`'s but
one docstring). A set: the 464 events of the pinned main-set calendar the period rule admits,
23,235 tiles cut by production's rule, five shadow schedules each, every tile at N = 65 eggs. In each
event's own tiles, generator (v) on its registered seconds at per-pair |ρ| = m · ρ_w(65, S_e), S_e the
event's registered seconds (the period floors' accounting: GCP's per-event total spread evenly over
them), each egg's sign balanced at random and held for the event; shadows at ρ = 0. Each tile's
registered M_b triple and Phase 5's period reading, production's, at B = 10,000. 40 sets at each of
3, 6, 9, 13.5, 18 and 27. Seed 2026120402, fixed in the script before any set. Vanda `1694151`
(CFP05-SF-180, 30 cores, 70 minutes, exit 0; about 35 core-hours, 8.6 minutes a set); the first
submission `1694140` stopped in 20 s with no set (no `git` on the node, which the provenance needs);
the pilot `1693734` (two sets at each of 1, 3, 9 and 27) ran the uncommitted script and is not read
here. Records: `results/study1_phase5_period_v_2026-12-05/` (md5 `09cdec79` 3, `1dcc9bc3` 6,
`b3a140ac` 9, `31c9939a` 13.5, `631b321b` 18, `0be65033` 27; provenance `4033ec4e`).

| multiple of ρ_w(N, S_e) | rejections at 0.05 | rate [Wilson 95%] |
|---|---|---|
| 3 | 2 / 40 | 0.05 [0.01, 0.17] |
| 6 | 2 / 40 | 0.05 [0.01, 0.17] |
| 9 | 1 / 40 | 0.03 [0.00, 0.13] |
| 13.5 | 19 / 40 | 0.48 [0.33, 0.63] |
| 18 | 35 / 40 | 0.88 [0.74, 0.95] |
| 27 | 40 / 40 | 1.00 [0.91, 1.00] |

**The crossing.** `period_floors.read_crossing`: **17.05 × ρ_w(N, S_e)**. At 3 to 9 the reading
rejects 5 of 120, 0.042, its null rate.

**How to read it beside the central reading.** The two multiples are not one scale: the central
reading's 8.74 is of ρ_w(N, 900), GCP's per-event total in the event's 15 minutes, and this one's
17.05 of ρ_w(N, S_e), the same total spread over the registered period, a smaller per-second ρ for
any period longer than 900 s. What the two share is the reference, GCP's per-event effect, and both
sit far above it: the central reading needs about 8.7 times it in the central window, the period
reading about 17 times it over the period, and at GCP's own scale each reads (v) at about its null
rate. **A Phase 5 null, on either reading, does not rule out sign-balanced pairwise structure of
GCP's per-event size.** The Outcome 8 verdict of 2026-07-18 found the same of the central reading at
30 eggs, before the period rule existed; this extends it to the period rule.

**What it does not settle.** N = 65 in every tile, the standardised construction's all-valid limit,
where the archive's rosters are smaller in its early years and vary; the signs held for the whole
event, the most favourable case for pooling; the period reading alone, not Phase 5's decision p
(twice the smaller of the two readings'); generator (v) as the rank-one balanced construction of
§6.9.9's validation; 40 sets a point.

