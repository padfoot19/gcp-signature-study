# Pre-Registration Amendment Log

The pre-registration in `pre_registration.md` is in **DRAFT** status and has not yet been
OSF-locked. The entry below records a substantive pre-lock revision for provenance. After
lock, post-registration amendments must additionally be recorded here using the format
specified in `pre_registration.md` §13, with the original protocol governing any analysis
already run.

---

## 2026-06-01 — Network-path correction and outcome restructure (consolidated draft revision)

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet
locked; tuning and main sets untouched.

**Summary.** A re-derivation established that the primary supervised and unsupervised
analyses operate on the **network-aggregate path** Z_net(t) = (1/√N) Σ_i z_i(t), with the
per-egg paths consumed only by the Phase 5 cross-egg analysis. Because the field-consciousness
"mean shift" is a common-mode level-1 effect that the XOR step cancels, the recoverable signal
sits at **level 2** (network variance = inter-egg covariance, the Bancel–Nelson locus). Several
sections were corrected to this framing; the changes are correlated and are recorded together.

**Sections affected and changes:**

1. **§2.3 / §6.5 — Experimenter-selection test removed.** *Original:* secondary hypothesis
   H₀ᵉˣᵖ and Test E (Nelson- vs other-selected subset comparison). *Amended:* both removed;
   the disparity is addressed in prose (proposal §5.2). *Reason:* the May–Spottiswoode (2011)
   disparity is most parsimoniously a first-mover selection-*order* effect on a salience
   gradient, and any salience/order ranking would import a mechanism assumption inconsistent
   with the study's mechanism-agnosticism. The supervised and unsupervised analyses use no
   experimenter labels.

2. **§7.4 — Named outcomes re-derived under the network-path framing and renumbered 12 → 11.**
   *Original:* twelve outcomes including an experimenter-selection outcome, with a "pure
   network-coordination signal" outcome framed as confirming Bancel–Nelson. *Amended:* eleven
   outcomes. The experimenter outcome is dropped; Outcome 4 is reframed as *"Localised to
   correlation, not mean"* (level-1 null, level-2 rejects — a consequence of XOR, not a
   refutation of it); Outcome 6 as *"Aggregate deviation without coordination"* (network
   rejects and survives Phase 6, Phase 5 null = individual-egg variance inflation, contradicting
   Bancel–Nelson); and the former "pure network-coordination" outcome becomes Outcome 8,
   *"Structured correlation invisible to the aggregate"* — a network-path null with a Phase 5
   rejection, i.e. correlation cancelling in the scalar aggregate, framed as **genuinely novel
   (beyond Bancel–Nelson), not a confirmation**. Cross-references in §7.7, §7.8, and §10 were
   renumbered to match. *Reason:* a Phase-5-only signal is one the GCP's own scalar statistic
   is built to miss, so it cannot be the standard network-variance confirmation; and a mean-shift
   outcome cannot survive XOR.

3. **§6.8 (item 3) — Synthetic-injection model replaced.** *Original:* marginal mean-shift
   injection only, p → 0.5 + δ/200. *Amended:* four generators run through the full Phase 3–5
   pipeline — (i) network mean shift, p → 0.5 + δ√50/200 (level 1, XOR-cancelled reference);
   (ii) inter-egg correlation (level-2 off-diagonal, the GCP effect); (iii) individual-egg
   variance inflation (level-2 diagonal, non-relational); (iv) nonlinear shared-volatility
   coupling (zero linear correlation, co-moving variances). *Reason:* the primary path is the
   network aggregate, so power and the φ-kernel must be calibrated against the level-2 effect
   and the pipeline's ability to separate relational (ii) from non-relational (iii)/(iv); the
   units correction reflects the √50 z-score normalisation.

4. **§9.1 / §9.2 — φ-scaling and effect-size threshold re-targeted.** *Original:* both
   calibrated on a δ = 0.1 σ mean-shift injection. *Amended:* both calibrated against the
   inter-egg correlation injection (generator (ii)) at the GCP-scale network-variance effect
   (ρ ≈ 1/3 σ). The selected c is applied only to the Phase 3 network-path tests. *Reason:* the
   mean shift is XOR-cancelled and sits at the level the φ-kernel down-weights, so it is the
   wrong calibration target.

5. **§6.6 / §6.7 — Phase 4 and Phase 5 fixed to the standard (unscaled) kernel.** *Amended:*
   Phase 4 (SigMahaKNN) takes no φ-scaling because a variance-normalised (Mahalanobis) distance
   is invariant to per-level rescaling (truncated-SVD breaks this only as a finite-sample
   numerical residual, not a tuning knob); Phase 5 takes no φ-scaling because the inter-egg
   correlation enters at level 1 (cross-term Tρ, linear in ρ), already matched by the factorial
   weighting. Phase 5 additionally gains an **exploratory** level-decomposition (predict
   level-2+ ∝ ρ̂ⁿ from level 1, test the residual) to diagnose higher-order vs purely nonlinear
   coupling. *Reason:* scaling is a no-op or harmful for these statistics, and tuning to a level
   would compromise their assumption-free character.

6. **§7.6 — Level-decomposition interpretation rule reframed.** *Original:* level-1 dominance
   read as the field-consciousness mean-shift model. *Amended:* a level-1-dominant result is
   *not* the field model (XOR cancels the common-mode route) but a surprising surviving
   post-XOR / non-common-mode directional effect; level-2+ dominance is the expected
   network-variance / inter-egg-correlation locus (Bancel–Nelson), which Phase 5 then resolves.
   *Reason:* consistency with the XOR argument and the network-path framing.

**Not changed (deferred):** Test A primary-kernel specification (§6.1) is unchanged pending
confirmation of compute resources; the truncated signature remains primary per the project's
locked methodology, and any reconsideration of the untruncated PDE kernel's role is a separate
matter.

---

## 2026-06-01 — Outcome 12 added (directional shift surviving XOR)

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet locked.

**Section affected:** §7.4 (named outcomes; now twelve), §7.6 (level-decomposition rule cross-reference).

**Original:** eleven named outcomes; a genuine, robust, level-1-dominant network-path rejection had no named outcome and fell to the §7.5 catch-all.

**Amended:** added Outcome 12, "Directional shift surviving XOR" — a network-path rejection that survives both Phase 6 and Test D with the level-1 (mean) contribution dominant in Test B. Per §7.7/§7.6 this cannot be the common-mode field-consciousness model (XOR cancels that route); it would indicate a post-XOR or non-common-mode directional mechanism and is reported as a standalone anomaly, not a confirmation of the field hypothesis. The §7.6 level-1 interpretation rule now names it explicitly.

**Reason:** a decision-tree mapping of the locked tests onto the outcomes (added to proposal §8) showed this was the single structural leaf with no named outcome. Naming it preserves the pre-commitment for the most surprising pattern the protocol can produce, rather than deferring it to §7.5.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. (Proposal-only companion changes the same day: the §8 decision-tree figure, and Test C relabelled as corroboration/interpretability — neither alters the pre-registered protocol.)

---

## 2026-06-15 — §6.9.2 population auxiliary: count (not density), 2015 snapshot (not 2000), UN-adjusted variant

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet locked; §6.9.2 is archive-gated (per-egg extraction awaits the locked egg roster) and the raster has just been frozen (provenance record `docs/auxiliary/gpw_v4_2015_unwpp_provenance.md`, SHA-256-pinned).

**Section affected:** §6.9.2 (auxiliary-data paragraph), Appendix A (Population raster row), §11 (dependency: rasterio).

**Original:** "Population density from the Gridded Population of the World v4 raster (CIESIN/SEDAC), year-2000 snapshot, captured at lock-in into `data/auxiliary/gpw_v4_2000.tif`."

**Amended:** "Population count from the Gridded Population of the World v4.11 UN WPP-adjusted raster (CIESIN/SEDAC; DOI 10.7927/H4PN93PB), year-2015 snapshot at 2.5 arc-minute resolution, captured at lock-in into `data/auxiliary/gpw_v4_2015_count_2pt5min.tif`." Three changes, with the per-egg regressor (log₁₀ total population within 100 km) and the rank-stability justification unchanged:

1. **Density → count.** The regressor is a population *total* within 100 km, so the count raster is its direct source; summing counts over the disc avoids the latitude-dependent cell-area integration that deriving a total from a density raster requires (cell area in km² varies with latitude in EPSG:4326). One fewer computation step, one fewer place for an area-weighting error.
2. **Year 2000 → 2015.** Aligns the snapshot with Study-2's 2015–2026 span and with the product's adjustment-basis year (the UN-adjusted product matches 2015 UN WPP country totals, so the 2015 layer is the year where snapshot and adjustment target coincide). The rank-order-stability justification for using a *single* snapshot is year-agnostic and unchanged — it applies equally to 2000 or 2015 — so this is an alignment to the study span, not a correction of an error; the equivalence the original asserted is preserved. Per-year population remains the documented robustness option.
3. **Base → UN-adjusted variant.** The UN WPP-adjusted product is the standard choice for regional/global comparison; the verified raster's valid-cell sum (7,349,320,704 ≈ 2015 world population) confirms both the UN-adjusted lineage and the count semantics.

Resolution (2.5 arc-minute) is recorded as a filled choice rather than a change: the original §6.9.2 did not specify a resolution, and under a 100 km-radius aggregate regressor the integration scale dominates the pixel scale, so 2.5 arc-minute reproduces the 100 km total to precision far exceeding the regressor's needs while the native 30 arc-second raster (~1.5 GB) would add no information. Path renamed to reflect the content (`gpw_v4_2015_count_2pt5min.tif`). The deterministic extraction uses rasterio (added to the locked environment).

**Reason:** the regressor is a 100 km population total, which the count raster supplies directly and which the integration scale renders resolution-insensitive; the 2015 snapshot matches the study span and the adjustment year without disturbing the rank-stability argument.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. The frozen raster's provenance and integrity (§11) are in `docs/auxiliary/gpw_v4_2015_unwpp_provenance.md`.

---

## 2026-06-15 — §6.4 (Test D): perturbation count corrected 9 → 12 to match the enumerated set

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet locked.

**Section affected:** §6.4 (Window-robustness criterion).

**Original:** "the Test A result is robust if the p-value remains in the same decision zone (§7.1) under all **9** perturbations."

**Amended:** "...under all **12** perturbations."

**Reason:** §6.4 enumerates start-time shifts (±1, ±5, ±15, ±30 minutes — eight perturbations) and duration changes (±25%, ±50% — four), totalling twelve; the criterion's "9" did not match the enumerated set and is corrected to 12. This is an internal-consistency fix, not a change to the perturbation set, which is unchanged; Appendix A carries only the enumeration and is unaffected.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance.

---

## 2026-06-23 — Study-2 GDELT threshold grid: uniform 0.2%/≈250-pt → log-spaced 80-pt (measured refinement)

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet locked; the Study-2 GDELT salience-sweep engine is validated only on synthetic-null and sample-L2 data, with no real-RNG sweep run (archive-gated).

**Sections affected:** design notes §2 / §7 (the percentile grid); proposal §5.3 and the pre-committed-knobs list (§\ref{sec:boundary}). Implementation: `gcpsig.study2.gdelt.sweep.lattice.default_lattice`.

**Original:** the threshold grid is uniform — step 0.2%, ≈250 points over (0, 50]%.

**Amended:** the threshold grid is **log-spaced — 80 points over (0.2, 50]%** (`default_lattice() = geometric_lattice(80)`). The superseded uniform grid remains available as `uniform_lattice()` for comparison/provenance. The upper bound (50%, the complement-degeneracy cutoff, §7 Decision 2) is unchanged.

**Reason:** the grid density was set by **measuring** the engine's own synthetic-null Z-curve smoothness (`scripts/study2_geometric_grid_measurement.py`), not guessed — the measure-then-pin discipline. The uniform grid's adjacent-k Z autocorrelation runs ~0.71 at the small-k floor (where one 0.2% step nearly doubles the selection — the curve moves fast) to ~0.99 at large k (smooth — the uniform grid over-samples it redundantly). A log-spaced grid holds the relative step dk/k constant, equalising the per-step autocorrelation; 80 log-spaced points recover the uniform grid's features — the argmax-k and the §15 F2 peak-co-location band — with the same sup-envelope verdict at ~3× fewer points, concentrating points at small k where the curve actually moves (and where the Tier-2 permutation, below the analytic k-floor ≈2.4%, carries the small-k F2 bands). The engine is grid-agnostic (it consumes a `Lattice`); only the frozen default changed.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. Validated on synthetic null + the sample-week L2 (`emotion_polarity`, 658 bins, 48 strata): the geometric-grid planted peak co-locates with the uniform-grid peak (same F2 band, same p); the full sweep test-suite is green.

---

## 2026-06-24 — §6.8 generator (v): sign-balanced inter-egg correlation, the Outcome-8 positive-detection control

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet locked; tuning and main sets untouched. Generator (v) is a synthetic construction exercised on tuning-set null data (**not** archive-gated). The Phase-5 cross-egg engine, the §6.8.3 power-sweep harness, and the lock-in aggregator are library-complete; the aggregator already carries the machine-visible gap this closes (`_OUTCOMES_MISSING_PHASE5_POWER_CONTROL = {8}`, with a docstring naming this exact fix as "a future §6.8/§9 chunk").

**Sections affected:** §6.8 (item 3 — generator roster and required properties), §7.4 (Outcome 8 — positive-detection control and the discrimination note), §7.7 (base-outcome preamble — where the Outcome-1-vs-8 split is fixed). §9.1 and §9.2 are **explicitly not changed** (see "Additive, not a recalibration").

**Summary.** Outcome 8 ("structured correlation invisible to the aggregate") is a *named confirmatory* outcome with **no positive-detection control**: none of the four §6.8 generators injects correlation that cancels in the scalar network aggregate, so an Outcome-8 null was uninterpretable — "Phase 5 could not have detected this structure" and "this structure did not occur" were indistinguishable. This amendment adds a fifth synthetic generator, **(v) sign-balanced inter-egg correlation**, as that control. It is the §6.8 (ii) common-factor construction with the single change that the factor loadings are **sign-balanced** (Σ lᵢ = 0): the common factor cancels in the network sum (aggregate-null) while the pairwise covariance retains a rank-1 sign-balanced structure (Phase-5-detectable). (v) closes the aggregator's owed-control gap and completes the {1, 6, 8} structural-discrimination triad — (ii)→Outcome 1, (iii)→Outcome 6, (v)→Outcome 8.

**The construction.** Common-factor model zᵢ(t) = lᵢ·g(t) + √(1−ρ)·εᵢ(t), with g, εᵢ ~ N(0,1) and Xᵢ = 100 + √50·zᵢ — the §6.8 (ii) generator. Generator (ii) takes all-positive loadings lᵢ = +√ρ; generator (v) takes **balanced loadings** lᵢ = sᵢ·√ρ, sᵢ ∈ {+1, −1}, with **Σ lᵢ = 0** (half the eggs +√ρ, half −√ρ; for odd egg counts one zero-loading egg keeps the sum exactly zero). Unit per-egg variance is preserved (lᵢ² + (1−ρ) = 1), so the marginals stay null. The pairwise correlation is Corr(zᵢ, zⱼ) = sᵢsⱼρ — positive for same-sign pairs, negative for opposite-sign pairs. Two consequences fix its detectability:

- **Aggregate-invisible.** Σᵢ zᵢ = (Σᵢ lᵢ)·g + √(1−ρ)·Σᵢ εᵢ = √(1−ρ)·Σᵢ εᵢ — the factor cancels. The network-aggregate variance is (1−ρ)·(null) with **no factor contribution**; the off-diagonal mean of the correlation matrix is −ρ/(N−1) ≈ 0. So (v) is invisible to the scalar network-variance statistic **and** to Phase 5's off-diagonal-mean summary.
- **Spectrally present.** The covariance is C = (1−ρ)I + ρ·ssᵀ, a rank-1 perturbation with **λ_max = 1 + ρ(N−1)** and a participation ratio depressed toward 1. Phase 5's spectral-radius and participation-ratio summaries therefore move; the 3-vector MMD rejects via those coordinates, off-diagonal-mean weak. (The sharp test that the 3-vector *needs* its spectral coordinates: an off-diagonal-mean-only detector would miss Outcome 8 entirely.)

**The discrimination lives in the Test A (aggregate) pole, not in Phase-5 internals.** Generators (ii) and (v) have **identical eigenvalue spectra** — same λ_max = 1 + ρ(N−1), same participation ratio — so Phase 5's spectral coordinates fire *identically* on the two; they cannot tell sign-balanced structure from all-positive structure. The only intra-Phase-5 difference is the off-diagonal mean (+ρ for (ii); ≈0 for (v)). What distinguishes Outcome 8 from Outcome 1 is the **dominant eigenvector's orientation relative to the aggregation direction 1**: for (ii) it is 1 itself (Test A, which projects onto 1, captures the full λ_max → Outcome 1); for (v) it is the sign pattern s, orthogonal to 1 exactly because Σ sᵢ = 0, so the aggregate projection onto 1 captures none of the factor variance (Test A blind → Outcome 8). Hence Outcome 8 is defined as a *conjunction* (network-null ∧ Phase-5-reject), **not** as a Phase-5 signature distinct from Outcome 1's: Phase 5 alone cannot call Outcome 8, because it sees the same spectral structure in both. The conjunction is load-bearing, not decorative — generator (v) validates **two** design decisions at once: that Phase 5's primary needs its spectral coordinates (else it misses Outcome 8), and that Outcome 8 needs the aggregate-null conjunction (else it is indistinguishable from Outcome 1).

**The two-sided confirmatory requirement.** On tuning-set null data, generator (v) must demonstrate the Outcome-8 conjunction across a magnitude sweep:

- **(a) Detection pole.** Phase 5's 3-vector MMD power is monotone in the (v) magnitude and reaches ≥ 0.80 at a reported effect scale, *and* the rejection is driven by the spectral-radius and participation-ratio summaries with the off-diagonal-mean contribution weak (per-summary contributions reported, not only the joint p-value).
- **(b) Invisibility pole.** The network-path Test A (aggregate) stays null on (v) — Type-I ≤ 0.05 — **across the (v)-magnitude range where the detection pole powers up**. Because (v)'s aggregate variance is (1−ρ)·(null), *slightly deficient* (the cancelled factor removes its contribution to the sum, leaving the (1−ρ)-scaled idiosyncratic variance), this pole is **measured, not assumed**: at large ρ the deflation could itself trip Test A in the *deficit* direction, breaking invisibility. The check bounds the Outcome-8 detection window **from above** (the (v)-magnitude where deflation trips Test A), complementing the detection threshold that bounds it from below; the validation reports both bounds and confirms a clean window exists between them.
- **(c) Routing.** The lock-in aggregator routes (v) → Outcome 8 (network-null ∧ Phase-5-reject), distinct from (ii) → Outcome 1 and (iii) → Outcome 6, and the `_OUTCOMES_MISSING_PHASE5_POWER_CONTROL = {8}` gap clears.

**The detection threshold is measured, not asserted.** The Outcome-8 detection threshold is the (v)-magnitude at which Phase 5 reaches 80% power, **measured on the tuning set** in the manner of §9.2 — reported, not pre-asserted. It is deliberately **not** anchored to the "GCP-scale ρ ≈ 1/3 σ" effect size that anchors (ii)/(iii): that anchor is a *network-variance* (aggregate) effect size, ≈ 0 by construction for (v). If Phase 5 cannot reach 80% on (v) at a realistic magnitude — or if no ρ-window exists where spectral detection clears the floor while the aggregate deflation stays below Test A's — that is a **reported finding** (Outcome 8, in its pure sign-balanced form, may have a narrow or absent clean detection regime), **not a calibration failure**: Outcome 8 is "genuinely novel" per §7.4, and unlike Outcome 1 its power is not pre-committed.

**Additive, not a recalibration.** Generator (v) does **not** touch the locked φ-scaling selection (§9.1) or the effect-size threshold (§9.2); both remain set by generator (ii) at the GCP-scale network-variance effect. (v) adds an Outcome-8 positive-detection control; it changes no calibration target and imposes **no new lock-in gate** — a (v) detectability shortfall is reported, not blocking (cf. the non-committal clause above), in contrast to the §9.2 (ii) threshold, whose failure is a §10 contingency.

**Primary (v) vs the spatial-coupling sibling.** §7.4's Outcome-8 example names both "sign-balanced" and "spatially-structured" coupling. The primary generator (v) is the pure sign-balanced / balanced-loadings case specified here. A spatial-coupling variant (loadings structured by inter-egg geography rather than sign) is a **noted robustness sibling**: it validates the *same* conjunction (aggregate-null ∧ Phase-5-spectral-reject) via the *same* cancellation mechanism (loadings that sum to ≈ 0 over the aggregation direction), differing only in whether the near-zero-sum loading pattern is arbitrary (pure sign-balanced) or geographically structured. It therefore checks robustness of (v)'s *same* detection capability to a more realistic loading structure — not a distinct signature — so it is optional robustness, **not an owed control** (recorded here, with its deferral reason, so it is not later mistaken for a gap the way the sign-balanced control was). Not required by this amendment.

**Reason.** A named confirmatory outcome (Outcome 8) lacked a positive-detection control, so an Outcome-8 null was uninterpretable (could-not-detect vs did-not-occur). Generator (v) is the minimal, most-parsimonious such control — generator (ii) with one change (sign-balanced loadings) — closing the aggregator's already-flagged owed-control gap and completing the {1, 6, 8} structural-discrimination triad. The pre-registration is in DRAFT, so this is a pre-lock revision (like the 2026-06-15 §6.9.2 / §6.4 batch), recorded here for provenance.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. The build (generator (v), the conjunction validation, the measured threshold, the cleared aggregator flag) follows as a **separate commit**; no analysis is run on the real archive.
