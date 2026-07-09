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
