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

   > *Correction pointer (2026-07-10):* the "(ρ ≈ 1/3 σ)" GCP-scale conversion this item
   > introduced was mis-derived — the per-*event* Z₀ ≈ 1/3 σ read as a per-*second* sustained
   > correlation, omitting the √(T₀/2) time-aggregation. The retargeting to generator (ii)
   > stands; the anchor itself is superseded by the 2026-07-10 anchor amendment (the §6.8.7
   > bracket [ξ₀ = 4.26×10⁻⁵, ρ_w]). Entry text preserved unmodified.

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

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. The build (generator (v), the conjunction validation, the measured threshold, the cleared aggregator flag) follows as a **separate commit**; no analysis is run on the real archive. **Detection object (added 2026-06-24, same day):** (v)'s positive detection is on the **per-second cross-egg correlation matrix M_b**, not the cosine level-1 signature kernel — see the §6.7 Phase-5-primary amendment immediately below. The mechanism (aggregate-null ∧ Phase-5-rejects-via-rank-1-spectral-structure) is unchanged and was confirmed on M_b; the original build had tested it against the signature Gram, whose spectrum is common-mode-pegged. **Characterisation (corrected 2026-06-25):** this entry's "Spectrally present" bullet and "discrimination lives in the Test A pole" paragraph state that (v)'s off-diagonal mean is "weak" / "≈0" and that "an off-diagonal-mean-only detector would miss Outcome 8" — measurement on M_b refutes that (all three M_b summaries detect (v) at p = 0.002; the off-diagonal mean is small but *opposite-signed*, −ρ/(N−1) vs +ρ, detectable at flat SNR ≈ ρ√T). The corrected picture is in the 2026-06-25 entry below; the conjunction and the M_b object swap stand. **Construction correction (2026-07-07):** the "The construction" paragraph above writes zᵢ = lᵢ·g + √(1−ρ)·εᵢ and asserts unit per-egg variance as "lᵢ² + (1−ρ) = 1". That identity holds for the ±√ρ loaded eggs (lᵢ² = ρ) but **fails for the odd-N zero-loading egg** (lᵢ = 0 ⇒ 0 + (1−ρ) = 1−ρ ≠ 1): a fixed √(1−ρ) idiosyncratic scale would leave that egg variance-deficient. The **implemented** generator uses a **per-egg idiosyncratic scale √(1−lᵢ²)** (`gcpsig.controls.synthetic`, the sign-balanced generator), so every egg — including the zero-loading one — has unit marginal variance, and the loaded eggs reduce to √(1−ρ) so the two forms agree there. The correct construction is zᵢ = lᵢ·g + √(1−lᵢ²)·εᵢ; the aggregate-null and rank-1 sign-balanced structure the entry relies on are unchanged (they depend on Σ lᵢ = 0, not on the idiosyncratic scale). **Anchor pointer (2026-07-10):** this entry's references to "the GCP-scale ρ ≈ 1/3 σ effect size that anchors (ii)/(iii)" and to §9.1/§9.2 being "set by generator (ii) at the GCP-scale network-variance effect" designate the anchor since corrected by the 2026-07-10 anchor amendment (the §6.8.7 bracket [ξ₀ = 4.26×10⁻⁵, ρ_w(N, 900 s)]); this entry's logic — (v) is deliberately *not* anchored to the aggregate effect — is unchanged and, at the corrected anchor, unchanged in force.

---

## 2026-06-24 — §6.7 Phase-5 primary object: cosine-level-1 signature Gram → per-second cross-egg correlation matrix M_b

**Status of analysis at time of revision:** none run — pre-registration in DRAFT, not yet locked; tuning and main sets untouched. Surfaced by the generator-(v) build (the Outcome-8 control amendment immediately above): exercising (v) through the Phase-5 primary measured that the primary's spectral summaries are blind to inter-egg correlation. This entry is the correction; it supersedes the Phase-5-primary object choice recorded in `docs/preregistration_design_notes.md` 2026-06-14 ("primary kernel reversed … to the cosine-normalised level-1 kernel").

**Sections affected:** §6.7 (Phase-5 primary matrix; the three summaries; the exploratory decomposition; the RBF-headline rationale). Coordinated edits: `docs/gcp3_exploratory_design_notes.md` §15 (the 2026-06-14 provenance note); the generator-(v) amendment entry above (its detection object); a supersession pointer in `docs/preregistration_design_notes.md` 2026-06-14. **Unaffected:** §6.6 (Phase 4, network-path signature); §6.1–§6.2 / §7.6 (Test A/B level decomposition on the network-**aggregate** path — a different object); §6.8 (generator roster; the (v) clause is *vindicated* by this entry); Appendix A (pins no Phase-5 primary object).

**Summary.** The Phase-5 primary pairwise matrix was the **cosine-normalised level-1 signature kernel** C⁽¹⁾. The generator-(v) build measured that its **spectral-radius and participation-ratio summaries are pegged — λ_max ≈ N and PR ≈ 1 for every window** (null, (ii) inter-egg, and (v) sign-balanced alike) — hence blind to inter-egg correlation; only its off-diagonal mean tracks ρ. This breaks Outcome-8 detection (defined by correlation invisible to the off-diagonal mean, §7.4) and falsifies §6.7's RBF-headline rationale ("spectral summaries move"). The cause is **common-mode domination**: each egg's level-1 signature is dominated by the shared deterministic time-augmentation channel + cumulative drift (§5.1), so every egg's signature is near-collinear and the cosine Gram is structurally rank-1 (≈ a sign-vector outer product, λ_max ≈ N) — its eigenstructure set by the shared deterministic channels, not the inter-egg correlation. This entry retires C⁽¹⁾ as the primary in favour of the **per-second cross-egg correlation matrix M_b** (the Pearson correlation of the de-meaned per-second z-increments), which removes the common mode by de-meaning and so has λ_max = 1 + (N−1)ρ — its spectrum tracking correlation as the math requires. **Measured, not assumed:** the retired claim (the signature kernel's spectrum tracks ρ) was math-only and untested against the actual object; the new claim (M_b's spectrum tracks ρ) is the object **§15 of the Study-2 design notes already validated** (planted-correlation spectral tests passed: T_global/T_clustered power, direction classification, the equicorrelation-residual discriminant) **and** which the generator-(v) build now independently measured (λ_max = 13.0 ≈ 1+(N−1)ρ on M_b vs null 1.4). This amendment thus replaces an assumed-and-false spectral claim with a measured-and-confirmed one — the first time the Phase-5 primary's spectral behaviour is set by measurement rather than assumption, which is what makes changing the primary object on this evidence sound rather than another leap.

**The object swap and its mechanism.**
- *Retired:* C⁽¹⁾ = K⁽¹⁾_ij/√(K⁽¹⁾_ii K⁽¹⁾_jj). Its spectrum is dominated by the shared deterministic signature channels (time-augmentation + drift), pegging λ_max ≈ N and PR ≈ 1 independent of correlation. §6.7 already *named* the intended object — "the classical inter-egg correlation of windowed increments" — but the level-1 *signature* kernel is **not** that object: they agree on the off-diagonal mean (both track ρ-sign) yet diverge in the spectrum. That conflation is the error corrected here.
- *New primary:* M_b, the per-second cross-egg correlation matrix — each active egg's de-meaned per-second z-increment series (the z_score of the window trial sums, the same increments §6.7's D² squares) correlated against every other's (Pearson, np.corrcoef). De-meaning removes the common deterministic mode, so M_b's spectrum carries the correlation: λ_max = 1 + (N−1)ρ, off-diagonal mean = the classical inter-egg correlation, the C = (1−ρ)I + ρssᵀ structure.
- *Data path (pinned for the build):* M_b is computed from `Window.trial_sums` — the per-second data Phase 5 **already holds**. **No new plumbing**; the change is the matrix computation only. Retrospective Phase 5 reuses §15's `gcpsig.study2.gdelt.sweep.structure.matrix.correlation_matrix`, making "Phase 5 consistent with §15" literal at the code level — the same *code*, not merely the same *kind* of object.

**Three summaries + localisation diagnostic, now on M_b.** Off-diagonal mean, spectral radius, and spectral participation ratio are computed on M_b — all three now informative (the spectral pair was pegged on the Gram). The 1/IPR leading-eigenvector delocalisation diagnostic (§7.8 B1) likewise moves to M_b, which fixes it (on the rank-1 Gram its leading eigenvector was the meaningless sign vector) and matches §15's vector-PR.

**D² retained, unchanged.** The Outcome-8 *nonlinear* order locus — D², the cosine correlation of de-meaned **squared** z-increments — is independent of the signature Gram and is **already** built as §15's `squared_increment_correlation_matrix`. The linear primary now simply matches how D² was already correctly constructed.

**Raw-K⁽ⁿ⁾ level decomposition retired.** The exploratory "predict level-2+ ∝ ρ̂ⁿ, test the residual" decomposition over the per-level signature kernels is retired: the §6.8 def-2 gate already found the higher signature levels magnitude-dominated and non-relational (+18σ to variance inflation vs ≤+0.6σ to real correlation) — load-bearing for no named outcome. Outcome 8's order is read from the M_b primary (linear) and D² (nonlinear).

**What is unaffected.** §7.6 / Outcomes 4 & 12 rest on **Test B — the level-decomposed MMD of the network-aggregate path's signature** (Phase 3 supervised), a different object this entry does not touch; the core Test A/B signature method is intact. Phase 4 (§6.6) operates on the network-path signature, untouched. The §6.8 (v) clause is *vindicated*: "Phase 5's spectral summaries detect" now holds (on M_b).

**Status of the generator-(v) amendment (above): vindicated, object corrected.** Its mechanism — aggregate-null ∧ Phase-5-rejects-via-rank-1-spectral-structure — was **correct**; the build had tested it against the wrong matrix (the signature Gram, whose spectrum is pegged). On M_b the three poles hold (measured: (v) λ_max = 13 with off-diagonal null). That entry's detection object is **M_b per this entry**; its §7.4/§7.7 notes are correct **on M_b** and now true of the implementation.

**Methodological finding (recorded in `docs/phase5_diagnostics.md`).** Three times the Phase-5 primary's spectral behaviour was assumed rather than measured: the 15-dim per-level framing (wrong), the cosine-level-1 resolution (right about the off-diagonal mean, which tracks ρ — but the spectrum was never dumped against known ρ), and now the spectrum (common-mode-pegged). The durable lesson, sharper than "verify the object": **verify each summary of a matrix against known structure independently** — the off-diagonal mean and the spectral summaries of the *same* matrix behave completely differently under common-mode domination (one tracks ρ, the others are pegged), so validating one does not validate the others.

**Reason.** The Phase-5 primary must localise *inter-egg correlation*; its eigenstructure was instead set by shared deterministic signature channels, blinding the spectral summaries (and Outcome 8). M_b removes the common mode, tracks correlation, is the object §15 already validated, and is what §6.7 always named. Crucially the fix rests on **measurement, not math**: M_b's spectrum was confirmed against planted ρ twice (§15's spectral tests and the generator-(v) build), where the retired claim was asserted and never measured — so this is the answer to "how do we know M_b won't also be spectrally broken." DRAFT, so this is a pre-lock correction; it changes the Phase-5 primary object (more consequential than the §6.9.2/§6.4 batch), drafted for review before any code.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The build (M_b primary, summaries + 1/IPR on M_b, retire raw-K⁽ⁿ⁾, the generator-(v) conjunction re-measured on M_b, the aggregator wiring) follows as a separate commit; no real-archive analysis. **Characterisation note (corrected 2026-06-25):** this entry's references to the generator-(v) §7.4/§6.7/§6.8 notes inherited the "off-diagonal mean weak / spectral necessary" sub-claim, which measurement on M_b refutes (all three M_b summaries detect (v)). See the 2026-06-25 entry below; the M_b object swap itself is unaffected.

---

## 2026-06-25 — §7.4/§6.7/§6.8(v): Outcome-8 detection characterisation corrected — all three M_b summaries detect (v)

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked. Surfaced by the generator-(v) build on the (now-corrected) M_b primary. **The object swap (M_b primary, 2026-06-24) stands and is vindicated;** this entry corrects only the *characterisation* of how M_b's coordinates detect (v).

**The refuted sub-claim.** The 2026-06-24 entries (generator (v); M_b primary) and their §7.4/§6.7/§6.8(v) notes stated that for (v) "the off-diagonal mean is weak" and "an off-diagonal-mean-only detector would miss Outcome 8 entirely" (so the 3-vector *needs* its spectral coordinates). **Measurement on M_b refutes this:** all three summaries reject (v) at p = 0.002 across N = 8–48 (ρ = 0.1, T = 600, 24 windows). The off-diagonal mean is small and *opposite-signed* — −ρ/(N−1) for (v) vs +ρ for (ii) (measured −0.0033 vs +0.099 at N = 32) — and shrinks with N, but its **detection SNR is ≈ ρ√T, independent of N** (the per-window estimate sharpens as the mean shrinks), so it detects (v) at every N. An off-diagonal-mean-only detector would *not* miss (v); it flags it via the negative shift.

**The measured picture (replacing the sub-claim).**

- **All three M_b summaries detect (v)** (p = 0.002, N = 8–48). Detection is redundant across coordinates — Outcome-8 detection does not hinge on any single summary.
- **Spectral radius:** N-amplified (λ_max = 1 + (N−1)ρ, measured 1.7 → 5.8 for N = 8 → 48) and **identical for (ii) and (v)** (4.13 vs 4.17 at N = 32). It registers *structure present* — separating (ii)/(v) from (iii)/null — but cannot itself tell sign-balanced from all-positive; the identity **forecloses** the spectral route to the 1-vs-8 split.
- **Off-diagonal mean:** the **opposite-signed linear discriminator** (+ρ for (ii), −ρ/(N−1) for (v)); ~(N−1)× smaller magnitude for (v) but detectable (SNR ≈ ρ√T).
- **Test A (aggregate):** separates visible ((ii),(iii)) from invisible ((v) at small ρ).
- **The {1,6,8} decomposition:** spectrum → structure vs none; off-diagonal sign + Test A → which structure / visible vs invisible.

**The 3-vector's justification, corrected.** Not "spectral is necessary or Outcome 8 is missed," but **complementarity**: the spectral radius is the *N-amplified* detector (the powerful one at the GCP's small-ρ/large-N point, where the offdiag's flat ρ√T SNR is marginal) *and* is identical for (ii)/(v) — which is precisely why the 1-vs-8 split is the Test-A pole; the off-diagonal mean is the *signed* (ii)-vs-(v) discriminator. This is stronger than the original (redundant detection + a clean division of labour) and it strengthens the §7.4 conjunction framing.

**Sections corrected (in place):** §7.4 Outcome 8 note; §6.7 RBF-headline rationale; §6.8(v) requirement (a). The two 2026-06-24 entries carry a correction pointer here.

**Control-check reframe (Stage-B build).** The control's `spectral_drives_detection` check ("offdiag rejection ≤ ceiling") encoded the false premise and now *fails because the fix made everything detect*; it is replaced by a check on the **measured discrimination structure** — spectral identity (spectral(v) ≈ spectral(ii) ≫ null, spectral(iii) ≈ null), off-diagonal sign (+ for (ii), − for (v)), Test A (rejects (ii)/(iii), null on (v)) — built from per-summary *effect sizes* (`event_mean`/`baseline_mean`), not rejection rates alone (which are blind to the sign and the identity). This validates the actual {1,6,8} logic.

**Methodological finding (sharpened; for `docs/phase5_diagnostics.md`).** This is the third time a claim about Phase 5's M_b summaries was asserted from algebra and corrected by measurement — and the sharpest lesson: **measure each summary's *detectability* (SNR / rejection rate against known structure), not its *effect-size algebra*.** The off-diagonal mean's algebra was correct (−ρ/(N−1), shrinking with N), yet the inference "therefore weak, therefore spectral necessary" was wrong, because a shrinking effect whose estimation precision scales with the same N has **flat SNR** (ρ√T) and stays detectable. Effect-size magnitude ≠ detectability. Computing the SNR — not eyeballing the shrinking mean — would have caught this without the run.

**Status:** DRAFT — not OSF-locked. The object swap is untouched; this corrects the characterisation only. The control-check reframe and the per-summary-effect-size capture follow in the Stage-B build.

---

## 2026-07-07 — §6.8.4 XOR-ablation criterion restated directionally (the enforced form)

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §6.8 item 4 (XOR-ablation required outcome). The runner
(`gcpsig.controls.runners.xor_ablation`) and Appendix A are unaffected — the runner
has always enforced only the directional half-claims; this aligns the §6.8 prose to it.

**Original:** "Required: level-1 MMD detects (i) but is null on (ii); level-2+ MMD detects (ii)."

**Amended:** "Required: level-1 MMD detects (i); at least one level n ≥ 2 detects (ii)." The two
symmetric *null* clauses — level-1 **null on (ii)** and level-2+ **null on (i)** — are removed
from the pass criterion.

**Empirical basis (recorded).** Under the locked path construction (z-score → cumulative sum →
time-augment → lead-lag) the null clauses do not hold. Cumulatively summing a stationary AR(1)
gives a level-1 (path-displacement) variance ≈ T·σ²·(1+ρ)/(1−ρ), so generator (ii)'s temporal
correlation inflates the level-1 signature variance; the unbiased MMD² — sensitive to **any**
distributional difference, not only mean shifts — therefore can reject at level 1. Measured
(`docs/phase3_diagnostics.md`:402–408): with ρ = 0.5 the level-1 unadjusted p sits between ≈ 0.03
and 0.25 across seeds, sometimes rejecting at α = 0.05. Symmetrically, lead-lag mixing lets a
marginal bias (i) appear at every level, so "level-2+ null on (i)" also fails. The directional
half-claims are robust: level-1 detects (i); at least one level n ≥ 2 detects (ii) (its
level-2 unadjusted p saturating at 1/(B+1) across all tested seeds). This amendment was owed and
promised in `docs/phase6_diagnostics.md`:206–229 ("either route — recalibration or amendment —
must be recorded in `docs/amendments.md` before the production §6.8.4 control runs on the main set").

**Candidate future restoration of an honest null clause.** A genuine *null* clause could be
reinstated with a **variance-matched AR(1) substrate** — the (ii) generator's innovation variance
rescaled by (1−ρ)/(1+ρ) so the cumsum's terminal (level-1) variance matches the null random walk —
isolating the temporal-correlation signal at level 2+ with level-1 genuinely null. Not
pre-registered; recorded as the principled way to restore the strict criterion later.

**Reason.** The locked path construction propagates both mechanisms across levels, so the "null on
the other level" clauses are unattainable without a moments-matched generator or a normalisation
step (neither pre-registered). Restating the criterion directionally records what the control
actually enforces and removes a clause the pipeline cannot meet.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-07 — §7.6 level-share thresholds flagged provisional (c-dependence disclosed)

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §7.6 (level-1-share interpretation rule); Appendix A (the "Level-1 dominant
threshold" and "Level-1 minor threshold" rows).

**Summary.** The §7.6 level shares MMD²_{(n)} / MMD²_{≤5} are computed on the **φ-scaled** signature
features — level n weighted by cⁿ (`gcpsig.supervised.test_b`, matching `phi_scaled_signature`),
protocol-faithful per §6.1/§6.2 — but §7.6's 60% / 40% cuts nowhere acknowledge that the shares
therefore depend on the locked c. A different c redistributes MMD² mass across levels and moves the
share, so a fixed 60/40 cut is **not c-invariant**; `docs/phase3_diagnostics.md` and
`docs/phase6_diagnostics.md`:206–229 record "recalibrate or amend §7.6" as owed.

**Amended (disclosure half; the numeric recalibration is deferred to §9).**
1. Both thresholds are flagged **provisional — pending the §9 calibration**, in §7.6 and in the two
   Appendix A rows. The threshold recalibration itself is a **§9-time, anchor-gated** step (it runs
   against the generator-(ii) injection at the calibrated c, alongside the §9.1/§9.2 selection); it
   is not a value fixable now.
2. **Reporting obligation added to §7.6:** the **unscaled (c = 1) level shares are reported
   alongside the c-scaled shares in every Test B output**, so the c-sensitivity of the decomposition
   is visible and the interpretation rule can be read against a scaling-free baseline. (Wiring the
   unscaled-share column into the Test B result object is a §9-time reporting task, tracked with the
   threshold recalibration; this entry records the obligation.)

**Reason.** The share thresholds are c-dependent but were presented as fixed; flagging them
provisional and mandating the c = 1 shares alongside makes the dependence explicit and auditable
without pre-empting the §9 calibration that sets the final cut.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-08 — Phase-4 enrichment calibration: §9.3 sup-window rule, §6.6 diurnal-null conditional, §6.8 Phase-4 control arm, constant principles

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked. Surfaced by a
Phase-4 review finding that the enrichment step has **neither** a Type-I control (no null path
through scan → rank → enrichment) **nor** a positive-detection control (no planted-injection
power), so an enrichment null is uninterpretable — "the pipeline could not have detected an
event-aligned anomaly" and "no event-aligned anomaly occurred" are indistinguishable, the exact
defect pattern generator (v) closed for Phase 5.

**Sections affected:** §9.3 (block-length selection rule); §6.6 (Phase-4 enrichment null); §6.8
(new item 5, the Phase-4 enrichment control); Appendix A (block-length rule row). Code, all as a
**separate build commit**: `gcpsig.controls.calibration_utils.autocorrelation_block_length`,
`gcpsig.controls.runners.block_length`, a new Phase-4 enrichment control runner, and the lock-in
aggregator (`gcpsig.controls.runners.aggregator`). Everything here is **anchor-independent** —
power *curves* are recorded and nothing is gated on where a "GCP-scale" magnitude sits on them
(that is the archive-gated confirmatory question); and no real-archive or pseudorandom analysis is
run (the pseudorandom wiring stays owed).

### 1. §9.3 — block-length rule: first-crossing → sup-window

**Original:** "The first lag at which autocorrelation drops below 0.1 is used as the block length,
capped at 24 hours."

**Amended:** "The block length is the smallest lag L such that |ACF(k)| < 0.1 for **every** lag
k in [L, 24 h] — equivalently, one lag beyond the largest lag k ≤ 24 h at which |ACF(k)| ≥ 0.1
(or L = 1 if |ACF| is already below 0.1 at every lag in [1, 24 h]). Capped at 24 hours." The cap
semantics and the §10 23-hour descriptive-only downgrade are **unchanged**.

**Reason.** The first-crossing rule is structurally blind to an ACF that dips below 0.1 at short
lag and **re-rises above it near 24 h** — the signature of diurnal (time-of-day) periodicity in
the score series: the series decorrelates over minutes but recorrelates at the 24-hour period as
the same clock-hours recur. First-crossing then selects a short block, and the moving-block
bootstrap with short blocks destroys the diurnal dependence, producing an **anti-conservative**
enrichment null. The sup-window rule requires the ACF to have *stayed* below threshold out to the
cap, so a diurnal 24-hour re-rise drives L to the cap and trips the 23-hour descriptive-only
downgrade — the honest outcome, since no short block can reproduce diurnal dependence. The rule is
monotone from the right (once L passes the last exceedance the sup stays below threshold), so the
selected L is well defined. The first-crossing and sup-window rules **coincide** when the ACF
decays monotonically (no re-rise); the change only bites on a re-rising ACF.

### 2. §6.6 — enrichment null: conditional promotion of the time-of-day-preserving bootstrap

**Added** (to the §6.6 enrichment test): "If the §6.8 diurnality diagnostic finds diurnal
structure in the anomaly-score series, the **time-of-day-preserving** block bootstrap — resampling
that preserves each window's clock-hour (e.g. day-blocked / circular-24 h) rather than the plain
moving block — is the **primary** enrichment null; otherwise the plain moving-block bootstrap
remains primary. The diagnostic's verdict and which null was used are reported."

**Reason.** The plain moving-block bootstrap holds events fixed and reshuffles score blocks,
destroying the absolute time-of-day phase. Real events are time-of-day-clustered (human-
significance events occur when populations are awake); if the score series is *also* diurnally
structured (diurnal network composition), the plain null understates the event–anomaly
co-occurrence expected from shared time-of-day alone and inflates Type-I. This is §9.3-adjacent —
it changes the enrichment null's *definition* conditional on a measured property, not just the
block-length rule — so it is pre-committed here per the pre-registration discipline: **the
conditional rule is locked now, before the measurement, and the Stage-B diagnostic selects the
branch** (rather than leaving a post-hoc placeholder). Which branch fires is a reported Stage-B
result, not a further amendment.

### 3. §6.8 — new item 5: Phase-4 enrichment control (null-path + positive two-generator)

**Added** as a §6.8 control, mirroring §6.8.2 (null-path) and the §6.8 generator-(v) positive
control. The Phase-4 enrichment step gains its own calibration, run before any main-set analysis:

- **(a) Null-path (Type-I) control.** Synthetic null RNG (and the pseudorandom stream when wired)
  pushed through the **full** scan → rank → enrichment path against the **real** event calendar →
  the enrichment bootstrap p-value must be ~Uniform[0, 1] with Type-I ≤ nominal at 0.01. Two arms:
  null-substrate scores + real events; and structured synthetic scores + **ToD-preserving
  date-permuted** events (the §6.8.2 construction — the date permutes, the window's clock-hour is
  intrinsic — extended through Phase 4).
- **(b) Positive control, two generators.** Generator-(ii)-shaped anomaly windows planted into
  null, differing **only in placement**: **event-aligned** (at event-calendar times) → the scan
  finds them **and** enrichment detects; **event-independent** (random non-event times) → the scan
  **still finds them** but enrichment is **null**. Required demonstration: both placements are
  scan-recalled equally (**scan-recall equality is a reported metric** — it localises the
  discrimination entirely in the enrichment step, the scan being label-blind) while only the
  event-aligned placement enriches. A **ToD-matched** event-independent arm (placements drawn from
  the event calendar's time-of-day distribution) is a diurnal-confound diagnostic: under the plain
  null it may spuriously enrich (exposing the confound), and under the ToD-preserving null (§6.6)
  it returns to null (demonstrating the cure). Yields power-vs-magnitude and power-vs-k curves.
- **(c) Diurnality diagnostic.** The anomaly-score series' ACF / diurnal structure is measured on
  a synthetic null with diurnal network composition (pseudorandom when wired); a positive finding
  promotes the ToD-preserving enrichment null per §6.6.

**Aggregator and contingency.** These controls gate the outcomes that **consume the Phase-4
enrichment verdict** — **Outcome 1** (its "Phase 4 enrichment significant" conjunct), **Outcome 3**
(its "fails Phase 4 enrichment" arm), and **Outcome 5** (event-independent anomaly structure) —
via a lock-in-aggregator owed marker (`_OUTCOMES_MISSING_PHASE4_CONTROL = {1, 3, 5}`) cleared only
when **both** the Type-I and the positive control pass; the marker surfaces a `WARNING` (never a
block) per the §6.8 generator-(v) precedent, and the pseudorandom wiring stays owed (archive-gated,
enforced by the `synthetic_stand_in` refuse-gate). **Outcome 6 is a Phase-5 outcome ("aggregate
deviation without coordination") and is not gated by this control** — the Phase-4 marker never
references it. (This corrects a stale 8-outcome-schema numbering under which event-independent
anomaly was Outcome 6; the live aggregator names/wiring were already renumbered on 2026-06-14, and
the residual stale references in the Phase-4 module docstrings and `docs/phase4_diagnostics.md` are
corrected in the accompanying commit.)

**Reason.** Without the null-path control the enrichment p-value is uncalibrated; without the
positive control an enrichment null is uninterpretable. The positive control's **event-independent →
null** arm is the load-bearing demonstration: it shows the enrichment step measures event-*alignment*
specifically, not mere anomaly presence, which is what licenses reading a real-archive enrichment
null as Outcome 5 (did-not-occur) rather than a power failure (could-not-detect). This is the
{Outcome-1-conjunct / Outcome-3 / Outcome-5} analogue of the {1, 6, 8} triad generator (v)
completed for Phase 5.

### 4. Phase-4 enrichment constants — principles stated

The three §6.6/Appendix-A enrichment constants have their selection principle recorded (none is
newly changed; the values are unchanged):

- **k = 500** (enrichment top-k): **registry-size-matched** — of order the main-set registered-event
  count (≈ one top window per event) — and **corroborated by the measured power-vs-k curve** from
  §6.8 (b). A principle plus an empirical operating point, not a post-hoc derivation.
- **10×** (precision multiplier): a **practical-significance floor** — precision-at-k must exceed
  the archive event base rate by an order of magnitude; the power-vs-magnitude curve shows where a
  real effect clears it.
- **0.01** (bootstrap p threshold): the **one remaining stated-not-derived** enrichment constant;
  its status is disclosed and its **measured false-positive rate from the null-path control** (a)
  is reported against the nominal 0.01 as a calibration check — not a claim that the curve derives
  the value.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The build — the sup-window rule,
the Phase-4 enrichment control runner (null-path + positive + diurnality diagnostic), the aggregator
marker, and the tests — follows as a separate commit; no real-archive analysis is run.


---

## 2026-07-08 — §6.8.6 Phase-6 genuineness gate specified (the Outcome-6/Outcome-7 boundary)

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** new §6.8.6 (the gate specification); §7.7 (a routing paragraph — where the
gate is consumed, before the §6.9 battery); §7.4 Outcomes 6 and 7 (pointer + boundary made
mechanical). Appendix A (continued) gains three gate constants. The proposal_v2.tex §8 "from
outcome to attribution" staging (genuineness first, battery second) is unchanged and now has a
concrete referent.

**Summary.** Outcome 7 ("apparent signal traced to instrumental confounds") and Outcome 6
("aggregate deviation without coordination") share the antecedent *network-path rejects and
survives Test D*; they are separated by "the Phase 6 genuineness gate (§7.7)" — named in Outcome 7
but never specified, so the O6/O7 split was invocable at will. This amendment specifies the gate as
a pre-registered, pre-named leave-out attenuation test over **four stratification axes** — (i)
network composition (active-egg-count tertiles; active-set composition), (ii) egg identity
(leave-one-egg-out), (iii) temporal (leave-one-calendar-year-out; leave-top-leverage-decile-out),
(iv) instrumental (§6.9.4 missingness/churn tertiles) — with a single decision rule: if some
pre-named subset comprising **≤10% of event windows** (a single egg, a single calendar year, or the
top leverage-decile of windows within an instrumentally-flagged tertile), when removed, drops the
Test-A effect size **below the §9.2 clean-rejection threshold**, the gate **triggers → Outcome 7**;
if no axis triggers, the result is **Outcome-6-eligible**. The attenuation statistic is
R_s = ES_without_s / ES_full, each leave-out re-run through the identical pipeline with Test-D-style
re-matched baselines. A synthetic gate-validation (uniform (ii) injection → survives;
subset-concentrated (ii) injection → triggers) is spec'd as the gate's own positive control, build
deferred. Rationale: a genuinely distributed effect cannot reside in a ≤10% subset; the
clean-rejection floor is the natural reference because O1/O6 presuppose clearing it; all axes and
subsets pre-named so the gate is invocable neither at will nor withholdable.

**Anchor-gating.** The ES floor's *value* is the §9.2 clean-rejection threshold (anchor-gated,
locked at §9-time against generator (ii) at the calibrated c); the gate's *structure* (four axes,
pre-named subsets, R_s, the ≤10% admissibility, the trigger/survive logic) is fixed here and is not
anchor-gated.

**Reason.** A named outcome boundary (O6 vs O7) turned on an unspecified "genuineness gate" — the
kind of post-hoc latitude the protocol exists to remove. Specifying it with pre-named axes/subsets
and the §9.2 floor as the attenuation reference makes the boundary mechanical and pre-committed.
DRAFT, pre-lock. The synthetic gate-validation build follows as a separate chunk.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-08 — §7.1 gap cell closed; §7.2 rewritten as an exhaustive (A × B × C × D) table

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §7.1 (a fifth cell — the power/estimation-tension gap); §7.2 (rewritten over
{A, B, C} with Test D as a binary gate; the {A, B, C, D, E} form and its retired ≥3-of rule removed;
a per-test zone-mapping table added); §6.3 (Test C gains a permutation p and an AUC effect floor);
§6.7 (Phase-5 joint-RBF gains a §9.2-analogue ES floor). Appendix A zone rows updated.
proposal_v2.tex §8's "≥ three of the five Phase 3 tests" is superseded (see the S4 erratum).

**Why.** §7.2 still combined {A, B, C, D, **E**} although **E was removed 2026-06-01**, and its "≥3
clean, including Test A" rule was uncountable: **C** (an AUC-CI-contains-0.5 null criterion, no p, no
effect floor) and **D** (a robustness curve, not a rejection) had no zone. This amendment makes the
combined verdict mechanically evaluable and **deliberately restates the retired ≥3-of-{A..E} rule**
with an exhaustive truth table.

**(a) Per-test zone mapping.** Test A — unchanged (§7.1 four zones on the headline p + §9.2 ES on
MMD²_{≤5}). Test B — §7.1 four zones on the **max-statistic (Westfall–Young) permutation p across
levels** (§6.2) with the effect measure = §9.2 threshold on **total** MMD²_{≤L}; the total *is* Test
A's statistic (MMD²_{≤L} = Σ_n MMD²_{(n)}), so B's effect criterion is **test-pinned to A's** and only
the p differs; level shares are interpretive (§7.6), not zone input. Test C — §7.1 four zones on AUC,
p = label-permutation p (B = 10,000), effect floor = **AUC at the §9.2 80%-power injection** (value
anchor-gated, construction not). Phase-5 joint-RBF — §7.1 four zones on its permutation p (§6.7) + an
ES floor = the joint-RBF MMD² at 80% power vs the §9.2 anchor injection, measured on the Phase-5
statistic (value anchor-gated); this closes the review's "no calibrated Phase-5 ES threshold" gap at
the spec level, and feeds §7.4 routing (Outcomes 1/6/8), **not** the §7.2 combination. Test D — **not
a countable rejection**: a **binary robust/fragile** gate on outcome routing.

**(b) §7.1 gap cell.** {p ≥ 0.20 ∧ effect-size 95% CI **excludes** zero} was unmapped; added as
**"inconclusive (power/estimation tension)"**, reported descriptively, treated as **indeterminate**
for the §7.2 combination (a treatment rule, not a reclassification of its p).

**(c) §7.2 rewrite.** Two-step combined verdict over (A, B, C zones; D ∈ {robust, fragile}): base
verdict from (A, B, C), then the D gate. Principles: A required for any rejection; B/C corroborate;
**strong rejection = A clean ∧ (B clean ∨ C clean) ∧ D robust**; **D fragile caps any rejection at
Outcome 3**. The full 4 × 4 × 4 × 2 = 128-cell space is enumerated (compact form: A-zone × B×C
corroboration-class × D), every cell → exactly one of {Strong rejection, Suggestive confirmation,
Fragile signal, Suggestive null, Inconclusive}. A lone clean, window-robust Test A (weak B/C) is
Suggestive confirmation, not Inconclusive: because Test B's total ≡ Test A's statistic, B cannot
*contradict* A, only fail to *localize* it.

**Reason.** §7.2 combined stale {A..E} and an uncountable rule; the rewrite makes the combined
verdict a mechanically-evaluable exhaustive function of the pre-registered zones and closes the §7.1
gap cell. DRAFT, pre-lock. The Test-C permutation-p / AUC-floor wiring and the Phase-5 ES-floor
measurement are §9-time tasks (values anchor-gated); this entry fixes the structure.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-08 — §6.9 XOR-preamble corrected; new §6.9.9 mask-family coordinate for Outcome 8

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §6.9 preamble ("What XOR cancels" bullet, and a new "What XOR does **not**
cancel" note); §6.9 "Battery composition" (four primary → five primary); new §6.9.9 (a primary
coordinate, engaged only for a base Outcome 8); §7.7 (a scope paragraph). Ties into the Outcome-8
chain (2026-06-24 / -06-25).

**(a) XOR-preamble correction.** The preamble's "What XOR cancels" bullet (ii) claimed, overbroadly,
that "a shared influence that shifts raw bit probabilities at multiple eggs does not produce
correlated output" — a *pairwise*-cancellation claim. Corrected: XOR under independent unsynchronised
masks cancels common-mode bias in **each egg's marginal, and hence in the network aggregate, to first
order**; it does **not** cancel **pairwise correlation under deterministic periodic masks**. Two eggs
with period-2 masks (PEAR 1010, Orion 01) at a fixed relative phase re-express a slow shared
common-mode modulation as a pairwise output correlation with sign sᵢsⱼ set by the relative mask
phase; across a phase-mixed network these are **sign-balanced (Σ ≈ 0 over the aggregation direction)
and hence aggregate-invisible** — exactly the Outcome-8 shape, via an **instrumental** route.
**Mindsong's 560-bit balanced mask attenuates the route.** Channels (b)/(d), mask-family-resolved.

**(b) New coordinate §6.9.9 (primary; Outcome-8-scoped).** "Mask-family-resolved pairwise structure."
Group active-egg pairs by mask family — {deterministic-same-family, deterministic-cross-family
(PEAR–Orion), any-Mindsong} — and test the M_b off-diagonal **magnitude** ordering and
**sign-coherence** against that partition. The decision rule is **two-tier** (magnitude alone is
necessary-not-sufficient): **magnitude ∧ sign** (deterministic ≫ Mindsong *and* phase-consistent
signs) = **mask-phase confirmed** → attributed to the deterministic-mask route per §7.7; **magnitude
only** (sign gated or not phase-consistent) = a **device-family difference** equally consistent with
any PEAR/Orion-vs-Mindsong difference (manufacturer, era, siting, firmware), so O8 routes
conservatively to **§7.5-with-caveat**; **neither** → base Outcome 8 stands. §9.4-style power spec:
separate generator (v) with **family-structured** signs (instrumental) from (v) with **random** signs
(genuine-anomaly) at ≥ 80% power within the measured Phase-5 (v)-detection window (2026-06-24) — a
**synthetic power validation (calibration) runnable now** on a synthetic family map, producing **no
real-data verdict**. The **real** verdict is staged: the magnitude/family-ordering verdict awaits
`egghosts_locked.csv` (family partition derivable from the in-hand §6.9.1 mapping, verdict on real
data); the sign/phase-consistency verdict additionally awaits per-egg **mask-phase-offset** metadata
absent from the 1 Hz archive (a device-registry item — a provisional literature-derived mapping is
possible, else a GCP-3.0 target).

**(c) §7.7 scope.** The §6.9.1–§6.9.4 primary battery stratifies the aggregate (Test-A) statistic and
is therefore **uninformative for a base Outcome 8** (aggregate-invisible). Attribution for a base
Outcome 8 routes through §6.9.9 on its two-tier rule; until §6.9.9 is built, a base Outcome 8 with a
mundane-mechanism question routes to **§7.5** with that caveat recorded.

**Numbering.** §6.9.9 (not §6.9.7 — occupied by Local-time-at-egg) is appended after the exploratory
§6.9.5–8 to avoid renumbering locked cross-references; it is the fifth **primary** coordinate.

**Reason.** The preamble's pairwise-cancellation claim, read literally, would wrongly exclude the
very instrumental route that produces the Outcome-8 shape, and the §6.9.1–4 battery cannot see an
aggregate-invisible signal — so Outcome 8 had no mechanism-attribution coordinate. §6.9.9 supplies it
and the scope paragraph records the battery's blind spot honestly. DRAFT, pre-lock. The §6.9.9 build
(coordinate + power validation + aggregator wiring) follows as a separate chunk.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-08 — §7.4 outcome precedence; §7.4 declared normative over the proposal §8 tree

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §7.4 preamble (a precedence sentence + a normative-status sentence); §7.4
Outcome 4 (a precedence clause); §7.7 Role (base-outcome set assembled from named sources; overlay
set made explicit, adding Outcome 12); `docs/proposal_v2.tex` §8 (a **visible** erratum remark —
science unchanged).

**(a) Outcome precedence (§7.4 preamble).** Added: "where a joint pattern satisfies more than one
named outcome as written, the outcome with the more specific — strictly larger — satisfied conjunct
set takes precedence; §7.5 applies only where no such precedence resolves the overlap." This
**outcome-level** precedence is distinct from the §7.7 attribution-rule precedence-ordering.

**(b) Outcome 4 clause.** Appended: "Outcome 4 applies only when the fuller Outcome-1 pattern does
not; a result satisfying both as written is reported as Outcome 1." (O1's conjunct set strictly
contains the pattern that also satisfies O4's {level-1 null, level-2 rejects}.)

**(c) Normative status.** Added: "where this §7.4 (with the precedence rule) and the proposal_v2.tex
§8 decision tree differ in outcome routing, **§7.4 governs**." A **visible** erratum remark is added
to proposal_v2.tex §8 (the proposal is co-amended and editable, so the governance is visible to its
readers); the proposal's science is not edited.

**(d) Base-outcome assembly + battery-overlay set + Outcome 12.** §7.7's Role is rewritten to
**assemble** the base-outcome set from named sources — the §7.2 {A,B,C,D} combination
({2,3,11} ∪ {1,4,6,8,12}), Phase 4 (Outcome 5 + the O1 enrichment conjunct), Phase 5 (the 1/6/8
split) — rather than list it, reconciling the §7.7 enumeration with the §7.2 routing targets (they
had drifted). Outcome 1 is the *conjunction* across all three sources (not a triple listing). The
§6.9 battery overlay is made explicit as applying to **every** Phase-3/5-rejection base outcome —
**Outcomes 1, 4, 6, 8, and 12**; the mechanism-attribution Outcomes 7, 9, 10 are **not** base
outcomes but battery modifiers. The proposal §8 tree caption enumerates {1, 4, 6, 8}, omitting 12;
the erratum corrects it to {1, 4, 6, 8, 12}. (Aggregator follow-up: Outcome 12 into the
battery-overlay set — a build task.)

**Reason.** Two named outcomes could be simultaneously satisfied (O1 ⊃ O4 as written) with no
tie-break, and the proposal §8 tree and §7.4 could diverge with no governing text; the precedence
rule and the normative declaration remove both ambiguities without editing the proposal's science.
DRAFT, pre-lock.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-08 — §7.7 attribution rules declared normative; signature table regenerated

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §7.7 canonical-signature table and attribution rules 2, 3, 5.

**Declaration.** The §7.7 **attribution rules (1–5) are normative**; the canonical-signature table is
a regenerated view of them. Three inconsistencies are resolved:

1. **Rule 2 / table O9, §6.9.4 cell.** Rule 2 says §6.9.4 "may be either" for Outcome 9; the table's
   O9 row said **not-supp**. Taking the rules as normative, the table's O9 §6.9.4 cell → **"—"**.
2. **Rule 3 / table O7 row — two changes.** (i) Rule 3 gains the **§6.9.4 not-supported** conjunct
   (matching the table's O7 row). (ii) Rule 3's generic "post-hoc Phase 6 diagnostics identify a
   window subset" clause — the same unbounded-judgment construction §6.8.6 was created to eliminate —
   is **replaced by a reference to §6.9.1's pre-specified device-family stratification statistic**:
   Route 2 to Outcome 7 is "the effect *survived* the §6.8.6 gate (distributed) but §6.9.1 shows it
   *concentrated* in a device family," and §6.9.1 is the pre-specified test for exactly that, so Route
   2 becomes as pre-committed as Route 1 (dissolution). The O7 "Other requirement" table cell changes
   accordingly; the O7 §6.9.4 cell was already `not-supp`.
3. **Rule 5 unreachable example.** "§6.9.4 rejecting *alongside* a population/engagement gradient" is
   unreachable for a full gradient (precedence-ordered rule 2 catches it as Outcome 9, §6.9.4 being
   non-constraining for rule 2); the partial case is the "partial EMI signature" example. Deleted.

**Two table changes:** O9/§6.9.4 (`not-supp` → `—`) and the O7 Other-requirement wording
(post-hoc-diagnostic → §6.9.1-is-the-evidence, the rule-3 fix).

**O7 has two pre-specified evidentiary routes (resolved).** Route 1 = §6.8.6 gate *triggers*
(dissolution); Route 2 = this rule 3 (a gate-survivor §6.9.1-concentrated in a family). Both are now
pre-specified statistics, so neither rests on unbounded post-hoc judgment; rule 3 applies only to
gate-survivors.

**Reason.** The rules and their table view had drifted; declaring the rules normative and
regenerating the table removes the drift and the one unreachable example, and (via the rule-3 rewrite)
closes the Route-2 judgment latitude that §6.8.6 closes on Route 1. DRAFT, pre-lock. (Interaction: the
§6.9.9 / Outcome-8 attribution added the same day rides on the §7.7 scope paragraph, not this table.)

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-10 — GCP-scale anchor corrected: per-event Z₀ is not a per-second ρ; the [ξ₀, ρ_w] bracket and event-set-level power (new §6.8.7)

**Status of analysis at time of amendment:** none run — DRAFT, not OSF-locked. No real-archive
analysis has consumed the retired anchor: the §9.1/§9.2 production calibration has never run, and
the recorded synthetic diagnostics at ρ ∈ {0.067, 0.1, 0.5} remain valid as pipeline-functionality
measurements at their stated magnitudes. Source verification completed 2026-07-09 against in-hand
copies of both papers: `docs/references/bancel_anchor_provenance.md` (SHA-256-pinned files under
the gitignored `data/references/`, verbatim extracts with page numbers, and a claim-by-claim
verification — the GPW-raster freeze pattern applied to a marked-do-not-distribute preprint).

**Sections affected:** §6.8 item 3 (the power requirement); **new §6.8.7** (anchor definitions,
event-set criterion, budget, model-dependence disclosure, code-constant disposition); §9.1
(φ-selection restated at ρ\*, two-pass, explicit Type-I null source); §9.2 (threshold re-derived
set-level; deliverables (a)–(e)); §9.4 (the pending-anchor marker resolved); §5.3 (window placement
codified); §6.7 (the Phase-5 floor's anchor parenthetical); §7.4 Outcome 2 (scope note); §7.6
(recalibration scheduling); §7.8 (new A4); Appendix A (anchor + N_cal/M rows). Cascade correction
pointers (dated notes; original text everywhere preserved, never silently edited):
`docs/phase5_diagnostics.md` (two sites), `docs/preregistration_design_notes.md` (two sites),
`docs/gcp3_exploratory_design_notes.md` §15, `docs/study2_sweep_diagnostics.md` (the power table),
`docs/phase6_diagnostics.md` (item 3), and the two prior entries in this log (2026-06-01 item 4;
the 2026-06-24 generator-(v) entry).

**The error.** The anchor "ρ corresponding to ≈ 1/3 σ" was operationalised as
ρ = 0.067 = (1/3)/(N−1) at N = 6 (`DEFAULT_REALISTIC_RHO`;
`docs/preregistration_design_notes.md` 2026-06-14: "ρ ≈ effect/(N−1)"). That conversion reads the
GCP's per-**event** effect size Z₀ ≈ 1/3 σ as a per-**second** sustained pairwise correlation. The
GCP event z-score is χ²-based over the registered period: per-second Stouffer Z_t (2008 Eq. 4.1),
χ²_E = Σ_t Z_t² with ν = T₀ seconds (Eq. 4.2 + §4 prose, p. 10 — the across-events aggregate is
Eq. 4.3), and the decomposition χ²_E − T₀ ≈ (N−1)·T₀·r̄ (Eq. 4.10, unique-pairs Pearson mean),
giving **Z_E ≈ (N−1)·r̄·√(T₀/2)**. The conversion therefore omits the time-aggregation factor
√(T₀/2) — ≈ 155× at the registered durations' scale (median 4 h; the 81 events of 24 h are > 50%
of the data; Bancel 2015 Fig. 1) — and uses N = 6 for a network whose standard-analysis era runs
N ≈ 30–65 (≈ 10×). Bancel 2015 (Table 1, 356 standard-analysis events, 2.1×10¹⁰ pair-products)
*measures* the time-averaged pair correlation: ξ̄ = 4.2×10⁻⁵ ± 0.7×10⁻⁵ (Z = ξ̄·√N = 6.09), with
text values Z₀ = 0.334 and ξ₀ = 0.000043 = 4.26×10⁻⁵. The retired 0.067 exceeds ξ₀ by ≈ 1,573×
and the 900-s window-equivalent ρ_w by ≈ 123× (N = 30) to 272× (N = 65) — and contradicted the
project's own Study-2 §15 figure ("~10⁻⁴–10⁻³ correlation units") for the same physical quantity.
Internal cross-check (k-free, from Table 1 alone): ξ₀·√(2.1×10¹⁰/356) = 0.330 ≈ Z₀ — the two
anchors are mutually consistent by the paper's own numbers. *(2026-10-30, the entry of that date's
second: 0.330 is p. 8's ξ₀ = 0.000043; 4.26×10⁻⁵ is p. 11's value on the reduced set of 381 events
and gives 0.327, and Z₀ = 0.334 is the formal result on 439 events. The values pair three event
sets; none changes.)*

**The corrected anchor (new §6.8.7).** Two quantities, bracketing the model dependence:

- **ξ₀ = 4.26×10⁻⁵** — the measured time-averaged inter-RNG pair correlation over registered
  event periods (field-model anchor, M_F; model-independent as a time-average).
- **ρ_w(N, T_w) = Z₀/[(N−1)·√(T_w/2)]**, Z₀ = 0.334 — the window-equivalent equicorrelation
  reproducing the mean per-event Z entirely within one analyzed §5.3 window (selection/onset
  anchor, M_S). At T_w = 900 s: **5.4×10⁻⁴ (N = 30)**, **2.5×10⁻⁴ (N = 65)**.
- **"GCP scale" for injection = the bracket [ξ₀, ρ_w(N_cal, 900 s)]**; the §9.2 grid is
  log-spaced over [ξ₀/3, 3·ρ_w] with both anchors as named points.

**Original → amended, the operative sentences** (full definitions in §6.8.7):

- **§6.8 item 3.** *Original:* "Required: power monotone in each magnitude, and power ≥ 0.80 to
  detect generator (ii) at the GCP-scale network-variance effect (ρ corresponding to ≈ 1/3 σ)."
  *Amended:* monotonicity unchanged; the 80% requirement is **set-level at the selection/onset
  anchor ρ_w** (equivalently ρ\* ≤ ρ_w(N_cal, 900 s)); power at ξ₀ **recorded, not gated**.
- **§9.1.** *Original:* φ-selection "at the GCP-scale network-variance effect (ρ corresponding to
  ≈ 1/3 σ)", Type-I "under the pseudorandom control". *Amended:* set-level power; two-pass
  selection at ρ\*₍c₌₁₎ (the selection-responsiveness principle — the retired ρ = 0.1 sat ≈ 184×
  above ρ_w(30, 900 s), where set-level power saturates and the c-grid cannot separate); bracket
  anchors reported; the 2-SE tie rule and power-spread reporting intact; the Type-I null source
  made explicit (**seeded synthetic null at the same M-event/window geometry, ρ = 0**; §6.8.1's
  pseudorandom control remains its own gate); final ρ\* re-measured at the selected c.
- **§9.2.** *Original:* "the MMD² value at which Test A achieves 80% power … at the GCP-scale
  network-variance effect (ρ corresponding to ≈ 1/3 σ)." *Amended:* the **median set-level
  MMD²_{≤5} at ρ\***, with deliverables (a) the power curve over the bracket grid, (b) ρ\*,
  (c) the threshold (consumed by §7.1, §6.3, §6.7, §6.8.6, §9.4), (d) power at both bracket
  endpoints with CIs, (e) the §7.6 level-share distributions (c-scaled and c = 1). The §7.1
  comparison is set-level statistic vs set-level threshold — resolving the per-window/set-level
  ambiguity of the retired form.
- **§9.4.** *Original:* "…the §9.2 reference as currently defined (…; its value is pending the
  anchor amendment)." *Amended:* the pending marker resolves to the §9.2 set-level threshold at
  ρ\*; battery injections are sized against it (values locked at §9-time).
- **§5.3.** Placement codified: **every T-window is centred on the registered event window's
  midpoint** — the pre-existing "centred on the event" clause stated this only for the
  T-exceeds-event spill-over case; the §6.8.7 budget arithmetic requires the uniform rule stated.
  (A clarifying completion of the implicit rule; no analysis has run under any other reading, and
  no window-construction code exists yet.)

**Model-dependence disclosure (pre-registered scope limitation; §6.8.7 + §7.8-A4 + the §7.4
Outcome-2 scope note).** Budget Z_agg ≈ ρ·(N−1)·√(T_w/2)·√M at the §5.3 rule: under the
uniform-field reading (ξ₀ over the hours-long registered periods) the design's set-level budget is
**≈ 0.6–1.3σ over M ∈ [450, 500] — below detection**; under the selection/onset reading (per-event
Z₀ inside the analyzed window) it is **≈ 7.1–7.5σ — trivially detectable**. ρ\* is the measured
boundary. Stated plainly in §6.8.7: *the design detects the GCP effect if it concentrates in the
analyzed windows; a null is uninformative against the uniform-field reading.* Bancel's own
constant-effect-size observation is why both readings stand (Bancel 2015, "Field and selection
models"). A disclosed scope limitation, pre-registered before any real-archive run — not a
post-hoc caveat.

**Citation-level corrections (from the provenance verification).** (i) 2008 **Eq. 4.3 is the
across-events Stouffer** Z_Tot = (1/√N_E)·Σ Z_E; the per-event Z_E-from-χ²-tail step is §4 prose
(p. 10), and (χ²−T₀)/√(2T₀) is the standard normal approximation (consistent with the paper's own
sd(χ²) ≈ √(2T₀), Eqs. 4.12–4.14) — citations of "Eq. 4.3" for the per-event z-score are wrong and
are not used here. (ii) ν = T₀ holds for the **standard-analysis recipe** specifically (1-second
network variance; 84% of events per Bancel 2015, 186/236 in the 2008 recipe table); the anchor is
defined against that recipe, which is also the recipe Bancel 2015's Table 1 measures.

**Code-constant disposition (the build follows as a separate commit):**
`DEFAULT_TARGET_MAGNITUDE = 0.5` relabelled a pipeline-functionality gate;
`DEFAULT_SELECTION_MAGNITUDE = 0.1` retired in favour of selection at ρ\*;
`DEFAULT_REALISTIC_RHO = 0.067` replaced by the bracket (both anchor values recorded); the §9
calibration engine's egg count 5 → N_cal = 30; the "N = 6" comment corrected (it disagreed even
with the code's own N = 5 default). `CONTROL_ID = "§9.1+§9.2+§6.8.3"` unchanged.

**Consequential calibration run (build deferred; scoped for the follow-up commit).** The §9.1/§9.2
run at the corrected anchor produces: the set-level power curve on the bracket grid; ρ\*; the §9.2
threshold; power at ξ₀ and ρ_w with CIs; the §9.1 φ-selection at ρ\* (tie rule, spread, Type-I at
the specified null source); the **Outcome-1/Outcome-8 routing discrimination at bracket scale**
(per grid-ρ, the fraction of true-(ii) runs routing Outcome 1 vs leaking to Outcome 8 — Phase 5's
N-amplified spectral power against Test A's at the same ρ; reported, with a routing-caveat
amendment as a follow-up decision only if leakage is material); the §7.6 level-share distributions
(c-scaled and c = 1) under bracket injections; and the §6.8.6/§7.2 anchor-gated floor values.
Compute plan stated with the build. Out of scope: any real-archive run; the §7.6 threshold
amendment itself; Study 2's §15 recompute (pull-gated; covered by its correction pointer).

**Reason.** Every calibrated quantity in the protocol — the φ-kernel c, the clean-rejection
effect-size threshold that every §7.1 zone and four anchor-gated floors consume, and the 80%-power
claim — was pinned to an effect 123–1,573× larger than the effect the study claims to test, while
the project's own Study-2 notes carried the correct order of magnitude for the same quantity. The
correction is made from the primary sources, hash-anchored, before the calibration that consumes
it has ever run and before any real-archive analysis. The power criterion is simultaneously
restated at the event-set level — the level the design operates at (per-window power at honest GCP
scale is ≈ 0 by construction; the GCP's own papers put detection at "sets of 50 events or more")
and the level at which an 80% requirement is achievable and meaningful. The field-vs-selection
model dependence the corrected anchor exposes is disclosed as a pre-registered scope limitation
rather than discovered post hoc.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The calibration build (the
event-set engine, the power curve, ρ\*, the threshold, the discrimination and level-share arms,
the constant disposition) follows as a separate commit; no analysis is run on the real archive.
---

## 2026-07-11 — §5.1 construction: τ_s-scale sub-path expected-signature features (route (c) — resolution of the 2026-07-10 §6.8.3/§9.2 calibration failure)

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Basis: three synthetic measurements at the corrected §6.8.7 anchor, all recorded in
`docs/phase6_diagnostics.md` (2026-07-10/11) with JSON checkpoints under
`results/event_set_calibration/` and engine commits 8e9ce61 / e444f7c: (1) the production
event-set calibration — whole-window Test A flat at α across the entire bracket, ρ\*
nonexistent; (2) the per-level follow-up — every signature level individually at α, so no
φ-weighting can rescue the whole-window construction; (3) the sub-path exploration — the
amended construction reaches set-level power 0.88–0.96 at ρ_w with clean Type-I.

**Sections affected:** §5.1 (the feature construction — the core change); §6.6 item 1 (Phase-4
features, same construction project-wide); §9.1 (c-grid extended below 1); §6.8 item 4
(XOR-ablation re-verification + AR loss-quantification arm scheduled); §7.8 (new A5 —
the disclosed scope trade); §6.3 / §7.2 / §6.8.6 (the 2026-07-10 failure annotations resolved
to this amendment); Appendix A (τ_s rows; c-grid row). Cascade note:
`docs/gcp3_exploratory_design_notes.md` (the Study-2 per-bin signature provider — archive-gated,
not yet built — adopts the same construction at zero re-run cost; the §15 M_b arm is per-second
already and unaffected).

**The problem (measured).** The 2026-07-10 run showed the locked construction — one truncated
signature of the whole T-second network path per window — has α-level set-level power at every
grid point of the §6.8.7 bracket, at every signature level, at every φ-scaling c. Cause: the
GCP signal lives in the per-second increment law (a (N−1)ρ ≈ 1.6%-at-ρ_w variance inflation),
but each window contributes **one** draw of window-integrated path functionals whose sampling
noise is O(1) of their own scale; aggregation happens only across windows. The construction
discards the within-window √(T/2τ_s) aggregation — the same ≈ 21× factor the retired anchor
had silently baked into its inflated ρ, which is why every pre-correction calibration looked
healthy.

**The change (§5.1).** *Original:* "the network path … is cumulatively summed, time-augmented,
and lead-lag transformed by the same steps 2–4 …, producing a 4-channel path per window …
and truncated-signature dimension 1364 at L = 5" — one signature per window. *Amended:* the
window's network z-series is partitioned into m = T/τ_s disjoint τ_s-second sub-windows
(**headline τ_s\* = 3 s, robustness τ_s = 15 s**; both divide every locked T and every §6.4
duration perturbation); each sub-window's slice passes through the same steps 2–4 (cumulative
sum restarted per sub-window); the per-window feature is the **mean truncated signature over
the m sub-paths** — an m-sample estimate of the τ_s-scale **expected signature**
(Chevyrev & Oberhauser) of the network increment law, same dimension (1364 at L = 5). The
whole-window (m = 1) signature is retained as a **descriptive supplementary echo** with no
confirmatory role. Windows remain the §6.1 permutation units, so the null's validity is
untouched.

**Why this is the same methodology, done right.** The signature-MMD framework tests the *law
of a path* via its expected signature; it never specifies *which* path. The locked design
implicitly chose the whole-window path — an unexamined default, and the one choice in the
τ_s-hierarchy that discards the data's within-window replication (it is the m = 1 estimate of
an expected signature). The amendment keeps every named element of the locked methodology —
truncated signatures via iisignature, linear-kernel sig-MMD with B = 10,000 permutation
calibration, L ∈ {4, 5, 6} with the L = 5 headline, the Test-B level decomposition, φ-scaling,
blinding — and changes only the estimated object: the τ_s-scale segment law, whose moment
vector at τ_s\* = 3 spans all moments to order 5 of three consecutive increments plus lead-lag
geometry. The GCP's own netvar sufficient statistic is **recovered as the level-2 diagonal
coordinate** rather than imposed as the statistic; levels 3+ retain the reach beyond netvar
(measured: the level-4 σ⁴ coordinate detects at 0.98, and separates burst from uniform
concentration by Jensen — something netvar cannot). Bancel & Nelson's own blocking analysis
localises the formal result at exactly this scale ("driven by inter-RNG correlations on a
1-second time scale", 2008 p. 17, `docs/references/bancel_anchor_provenance.md`).

**Measured basis (full production geometry, N_cal = 30, M = 450, 10:1, B = 2,000, n = 50/cell;
`results/event_set_calibration/subpath_exploration.json`):**

| τ_s | power at ρ_w (c = 1) | (c = 0.5) | level-2 | level-4 | at ξ₀ | Type-I (ρ = 0) |
|---|---|---|---|---|---|---|
| 3 | 0.88 (CI 0.76–0.94) | 0.96 | 1.00 | 0.98 | ≈ α | — |
| 5 | 0.40 | 0.80 | 0.98 | 0.92 | ≈ α | 0.06 |
| 15 | 0.08 | 0.14 | 0.52 | 0.58 | ≈ α | — |
| 60 | 0.10 | 0.10 | 0.18 | 0.22 | ≈ α | — |

The level-2 ordering across τ_s tracks the √(T/2τ_s) oracle almost exactly; the odd levels sit
at α as required for a pure variance effect; ξ₀ (the uniform-field reading) remains
sub-detection at every τ_s — the §6.8.7 model-dependence disclosure is unchanged by statistic
efficiency.

**τ_s is fixed by this amendment, not tuning-selected** — no new selection latitude. τ_s\* = 3
is the smallest scale whose sub-paths carry both lag-1 and lag-2 dependence (three increments;
the minimal nontrivial temporal geometry) at maximal within-window replication; τ_s = 15 is the
robustness rung. The §9.1 machinery continues to select only c, now on the extended grid
{0.25, 0.5, 1.0, 1.5, 2.0, 3.0} (*original:* {1.0, 1.5, 2.0, 3.0}) — under the sub-path
construction the informative coordinates sit at levels 2/4 and mild down-weighting of the top
levels measurably recovers pooled power (0.40 → 0.80 at τ_s = 5; 0.88 → 0.96 at τ_s\* = 3).

**What is knowingly given up (§7.8-A5, new).** The linear-kernel headline is blind to
within-window temporal dependence at lags in (τ_s, T] (the mean sub-path signature tests the
position-marginalized τ_s-segment law). Coverage of that band: the τ_s = 15 rung; the RBF
robustness kernel (long-lag dependence inflates the across-window spread of the mean feature —
a distributional shape the RBF sees and the linear kernel cannot); the exploratory §6.9.6
spectral comparison. Honesty note: the retired construction covered this band only nominally —
measured α-level power everywhere at the bracket — so the trade is unusable in-principle
coverage for measured power at the scale the phenomenon is documented to live at. The §6.8.4
re-verification adds an **AR(lag ≈ 30 s) loss-quantification arm** reporting the band's
residual detectability under both constructions.

**Code disposition (build follows as a separate commit):** the engine already carries the
construction (`_subpath_mean_signature` / `sub_window_tau`, commit e444f7c) — promoted to the
canonical §5.1 feature function in `gcpsig.paths` so exactly one implementation serves the
engine, the Phase-4 scan and (later) the Study-2 provider; the driver gains `--tau` /
`--c-grid`; `power_sweep.DEFAULT_C_GRID` extends below 1; the Phase-4 scan's feature builder
(`gcpsig.anomaly.scan._signature_for_window` — **built**, but the real-archive scan has never
run, being archive-gated, so no scores are invalidated) is updated to §6.6 item 1 in the same
commit; the Study-2 per-bin signature provider spec adopts the construction before its first
build.

**Consequential calibration run (scheduled; the §9 re-run).** The full §9 sequence re-runs
through the event-set engine under τ_s\* = 3 at B = 10,000: the bracket power curve (pass 1,
c = 1), ρ\*, the §9.1 selection over the extended grid, the §9.2 threshold and level-share
distributions, power at both bracket anchors with CIs, the **Outcome-1/Outcome-8 routing
re-measurement** (the pending routing-caveat decision's input — deferred to those numbers, not
pre-committed), the §6.8.6/Test-C floor values (now unblocked), and the §6.8.4 re-verification
with the AR arm. The 2026-07-10 §9.2-failure annotations in §6.3/§7.2/§6.8.6 resolve to this
run's outputs.

**Reason.** A confirmatory primary with α-level power at the effect size under investigation
tests nothing; the 2026-07-10/11 measurements located the cause in the feature construction
(the m = 1 expected-signature estimate), not in weighting or calibration; and the correction —
estimating the same Chevyrev–Oberhauser object from the m = T/τ_s replication the data
actually contains — restores measured power 0.88–0.96 at the corrected anchor while keeping
every locked methodological element and adding no tuning latitude (τ_s fixed here). Made
pre-lock, from synthetic measurements only, before any real-archive analysis exists to be
biased by it.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The §9 re-run and the code
disposition follow as separate commits; no analysis is run on the real archive.

---

## 2026-07-14 — §7.6 recalibrated for the §5.1 sub-path construction: the level-1 rule is retired, re-based on the level-2 (correlation) / level-5 (directional) shares

**Status of analysis at time of revision:** none run on the real archive — DRAFT, not OSF-locked.
Inputs are synthetic / pseudorandom measurements only.

**Sections affected:** §7.6 (level-decomposition interpretation rule — replaced); §7.4 Outcome 12
(directional locus) and Outcome 4 (correlation locus, aligned); Appendix A (the two former
"Level-1 dominant / minor threshold" rows, replaced).

**Supersedes:** the 2026-07-07 §7.6 provisional-threshold amendment (the level-1 > 60% / < 40%
rule). Its disclosure half — the c = 1 shares reported alongside the c-scaled shares in every
Test B output — is **retained**.

**What changed and why (measured).** The 2026-07-07 rule routed the mechanistic read on the
**level-1 share** (> 60% → directional Outcome 12; < 40% → correlation Outcome 4/1). That mapping
was inherited from the whole-window signature, where a coherent network mean shift lands at level 1.
The 2026-07-11 §5.1 sub-path amendment (route (c)) replaced the whole-window signature with the mean
over τ_s-second sub-path signatures, and the direct F2 measurement
(`scripts/study1_level_share_directional.py`, commit 61889e7; `docs/phase6_diagnostics.md`
2026-07-14) shows this **moves a directional effect off level 1**: for a coherent network mean shift
(generator (i), 0.5 σ / 1.0 σ) the level-1 share is ≈ 0 and the mass concentrates at the **top
level** (level-5 ≈ 0.4–0.7 at c = 0.5, 0.8–0.9 at c = 1); for inter-egg correlation (generator (ii),
ρ_w / 5·ρ_w) the level-1 share is also ≈ 0 and the mass sits at **level 2** (≈ 0.2–0.7 at c = 0.5).
Under the sub-path construction the level-1 rule's directional branch was therefore **unreachable**
(no effect loads level 1) and its correlation branch fired for the wrong reason. This is a
cross-amendment interaction: route (c) silently invalidated the level-1 discriminator.

**Amended.**
1. **§7.6 re-based on the level-2 and level-5 shares.** Level-2 share dominant → correlation /
   inter-egg locus (Bancel–Nelson; Outcome 4/1). Top-level (level-5) share dominant with level-2
   absent → surviving directional shift (Outcome 12). Neither → "total MMD elevated, no single
   mechanism localised."
2. **Cuts are §9-calibrated (anchor-gated), not fixed** — the level-2- and level-5-share thresholds
   are set on the tuning set against the generator-(ii) and generator-(i) injections at the
   calibrated c, alongside the §9.1/§9.2 selection. Provisional separation at c = 0.5 (from F2):
   correlation region level-2 ≳ 0.15 ∧ level-5 ≲ 0.05; directional region level-5 ≳ 0.35 ∧
   level-2 ≲ 0.10 — two non-overlapping regions. Shares reported at both the locked c and c = 1.
3. **Asymmetric confidence recorded.** The correlation (level-2) identification is robust (low-order,
   low-noise, the expected outcome); the directional (level-5) identification is weaker (level 5 is
   the noisiest coordinate), consistent with Outcome 12's not-pre-committed-power status. A
   borderline directional read is reported with the full level profile, not forced.
4. **§7.4 Outcome 12** now reads "top-level (level-5) contribution dominant with the level-2
   correlation locus absent"; **Outcome 4** aligned to "the level-2 correlation share dominant
   (level 1 ≈ 0)". **Appendix A** rows replaced accordingly.

**Reason.** The 2026-07-07 rule was measured dead under the locked §5.1 construction (level-1 ≈ 0
for both mechanisms). The re-basing restores a working mechanistic discriminator on the coordinates
that actually carry the two effects, keeps the cut-setting inside the §9 anchor-gated calibration
(no ad-hoc values fixed now), and honestly grades the two branches' reliability. Made pre-lock, from
synthetic measurements only, before any real-archive analysis exists to be biased by it.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. No analysis is run on the real
archive.

## 2026-07-19 — §7.4 direction-of-shift disclosure ("B-lite") + the §6.8(v) set-scale verdict-level control recorded (clean O8 window absent)

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Basis: the §6.8(v) verdict-level measurement at event-set scale
(`run_outcome8_verdict_discrimination`, commit 5692409; B = 10,000, n = 100/point,
c = 0.5 + c = 1 dual, full production geometry; `docs/phase6_diagnostics.md` 2026-07-18,
checkpoint `results/event_set_calibration_tau3/o8_verdict.json`) — the measurement the
2026-07-15 decision froze §6.8(v) to await.

**Sections affected:** §7.4 Outcome 1 (direction-disclosure sentence), §7.4 Outcome 8
(set-scale measurement record + the binding direction-of-shift reporting obligation),
§6.7 (the (v)-threshold parenthetical gains the set-scale value), §6.8 item 3 (the (v)
clause gains the run-record pointer).

**The measurement (summary).** At set scale on the live verdicts: true-(v) at ρ_w routes
0/3/3/94 (both/A-only/P5-only/neither) — invisible to the entire battery at GCP scale
(contrast true-(ii): 95/0/5/0 → Outcome 1). Phase-5's (v)-detection crossing is
**3.82×10⁻³ — ≈ 13× the (ii) crossing ρ\*_P5 = 2.90×10⁻⁴**, refuting the 2026-06-24/25
same-scale expectation: set-scale (ii)-detection is carried by the off-diagonal mean,
which for (v) is (N−1)× weaker and opposite-signed, so (v) waits for the
Marchenko–Pastur-gated spectral pair. The aggregate deflation (variance (1−ρ), the
*deficit* direction) lifts the live Test A past the locked 0.10 visibility bar at
1.93×10⁻³ — *below* the detection pole — so **the clean network-null ∧ Phase-5-reject
window is absent at set scale**: the 2026-06-24 amendment's pre-committed
reported-finding branch, not a calibration failure. The O8 *pattern* peaks near 9ρ_w
(79/100, 21/100 leaking to both); from ≈ 27ρ_w true-(v) routes 93–100% to **both** — a
strong sign-balanced effect would present as Outcome 1, because the sign-blind MMD fires
on the deficit and no locked verdict consults the shift's direction.

**The change (B-lite — a reporting-and-interpretation obligation, not a routing change).**
Whenever the set-level Test A rejects, the analysis **must report alongside the verdict**
the signed aggregate-shift statistic **S** = (mean over event windows − mean over
baseline windows) of the per-window network variance (mean_t z_net(t)² — the netvar
image the §5.1 construction recovers as its level-2 diagonal; already retained as the
§5.1 descriptive echo), together with its **two one-sided permutation p-values computed
from the same B = 10,000 label-permutation stream** (Phipson–Smyth). Pre-committed
interpretation: a **deficit-direction** rejection (S < 0, one-sided p < α) is **not**
claimed as confirmation of the (ii)-shaped effect and is discussed under the Outcome-8
family (cancellation-structured correlation); an excess direction is consistent with
Outcomes 1/6/7 as routed; neither one-sided test small while the omnibus rejects →
direction **indeterminate**, reported as such. The §7.4 outcome stamp remains exactly as
the sign-blind rules produce it — no routing changes, no new constants (α is reused; the
statistic is an already-retained echo).

**Alternative considered and deferred ("B-proper" — sign-aware routing; recorded here as
the durable record).** The full form would make direction a routing conjunct: Outcome 1
requires both-reject **∧ excess**; both-reject ∧ deficit routes to the Outcome-8 family;
indeterminate handled by the two one-sided tests at α. It is the operationalisation of
the 2026-06-24 amendment's own discrimination argument (the dominant eigenvector's
orientation to **1** — the aggregate shift's sign is that orientation's observable
image). It would require, before locking: a measured discrimination arm — P(deficit call
| true (v)) and P(excess call | true (ii)) across the detectable range — via an engine
extension emitting per-replicate signed shifts (a few hours' run). **Deferred on
proportionality:** the mislabeling regime opens at ≈ 27ρ_w ≈ 1.5×10⁻² — thirty times the
claimed effect scale, where no advanced hypothesis lives — so B-lite closes the honesty
gap at disclosure cost while B-proper's amendment weight (new verdict logic pre-lock) is
not currently justified. If a reviewer requires sign-aware routing, this entry is the
spec sketch and the calibration arm is the named prerequisite.

**Reason.** The measurement showed the sign-blind verdict pair reads a strong
sign-balanced effect as Outcome 1 and offers Outcome 8 only a narrow, impure band; the
direction information distinguishing deficit from excess is already computed and
reported (the §5.1 echo) but was unconsulted by any pre-committed interpretation. B-lite
pre-commits that interpretation before any real-archive analysis exists to be steered by
it, at zero new-latitude cost.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. All numbers synthetic;
no analysis on the real archive.

---

## 2026-07-22 — Compute-model philosophy: retire laptop reproducibility, accuracy-first

**Status of analysis at time of revision:** none run on the real archive — pre-registration
in DRAFT, not yet locked.

**Summary.** The project's stated compute philosophy is changed from "runs on a single laptop
CPU; laptop reproducibility is a central value" to **the accuracy and robustness of the result
as the single overriding value, with compute bounded only by available institutional (NUS)
compute access.** The laptop-portability framing was a Study-1-era value that is stale relative
to the programme's scope expansion: Study 2's binding proposal (`proposal_study2.tex` §Compute +
App D) already provisions an institutional cluster + GPU (~10k CPU-hr + ~1k GPU-hr; brute-force
sweep 14k–85k CPU-hr) and cannot run on a laptop. Study 1's method (truncated-signature MMD via
iisignature) stands on its methodological merits, not a hardware target.

**Sections affected and changes:**

1. **§11 Reproducibility.** *Original:* "A single command (`just reproduce-all`) regenerates
   every figure and table … from the raw GCP archive **on a single laptop CPU**." *Amended:* the
   "on a single laptop CPU" clause removed; reproduction is not tied to any particular machine.
   The open-source-release, `RNG_SEED`, hashing, and auxiliary-data-integrity provisions are
   unchanged — determinism and disclosure are retained as hardware-independent engineering
   hygiene, distinct from the retired "laptop reproducibility" property.

**Reason.** Laptop-portability was worth stating when the programme was only the retrospective
Study 1; it is the wrong governing objective for a large exploratory study whose deliverable is
the most accurate, robust characterisation the compute budget allows. Nothing about the
pre-registration *discipline* (frozen-before-unblinding, the garden-of-forking-paths guard,
honest reporting of null/inconclusive) changes — that is orthogonal to the compute venue.
The corresponding core-doc edits are in `CLAUDE.md` (compute model, project values, library
hierarchy, code conventions, do-not list, recipes) and `README.md`.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. No analysis on the real archive.

---

## 2026-07-29 — §7.3 gap closed: the replication rule for a *fragile signal* main verdict

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §7.3 (replication-set rule — a fifth main-verdict case added). No change
to §7.1, §7.2 or §7.4.

**Why.** §7.2 (as rewritten 2026-07-08) maps every cell of the (A, B, C, D) space to exactly one
of five combined verdicts, **Fragile signal** among them — it occupies 23 of the 128 cells,
every cell in which a rejection exists and Test D returned *fragile*. §7.3 then enumerates the
replication rule for **strong rejection**, **suggestive confirmation**, **suggestive null** and
**inconclusive**, and is **silent on fragile signal**. The gap was found on 2026-07-29 while
**Erratum, 2026-08-03.** This entry, §7.3 and the `final_verdict` docstring first put the
fragile-signal count at **32**; the correct figure is **23** and all three now say so. The
§7.2 table's own rows give 7 + 5 + 4 + 7 = 23, an exhaustive enumeration of
`combined_verdict` over the 4×4×4×2 space gives `{strong 7, suggestive_confirmation 16,
fragile 23, suggestive_null 8, inconclusive 74} = 128`, and `test_combination.py` already
asserted the per-row counts that sum to 23. 32 is the §7.2 table's A-zone marginal — each
A-zone contributes 32 of the 128 cells — so the wrong figure was a neighbouring number from
the same table. **The amendment's rule is unaffected**: it was and remains "fragile signal
stands; the replication set is reported alongside and cannot upgrade it", and the
implementation matched it throughout. Only the arithmetic in the justification was wrong.
Found by external review, 2026-08-03.

implementing §7.2/§7.3 (`gcpsig.supervised.combination`): the implementation could construct a
main verdict for which the pre-registration specified no replication disposition, and rather
than choose a default silently it raises. Left unamended, the rule would have to be decided
after seeing whether it applied — the ordering pre-registration exists to forbid.

**The amendment.** §7.3 gains the case:

> If the main analysis reaches **fragile signal**, the conclusion stands as fragile signal.
> The replication set is re-run and reported alongside but **cannot upgrade** it, consistent
> with the rule's existing asymmetry; a replication set that itself reaches only fragile
> signal or weaker is reported without further downgrade, and a replication set reaching
> **clean null** on the headline tests is reported as a disconfirming companion, with the
> conclusion still stated as fragile signal (Outcome 3) rather than reclassified.

**Reason for this resolution rather than the alternatives.** Two were considered. (a) *Treat it
like strong rejection* — require replication support or downgrade. Rejected: the verdict is
already capped by Test D, and a second downgrade step would make Outcome 3 unreachable whenever
the replication set is quiet, which is not what the D-gate cap is for. (b) *Reclassify to
inconclusive when the replication set is null.* Rejected: Test-D fragility is a property of the
**main** analysis's window-robustness, which the replication set does not bear on; reclassifying
would let a second dataset relabel a first dataset's robustness diagnostic. The adopted rule
keeps §7.3's stated asymmetry (downgrade or reopen, never upgrade) and keeps the D-gate the sole
determinant of fragility.

**Implementation.** APPLIED 2026-07-29 on PI sign-off: §7.3 amended in
`docs/pre_registration.md`; `gcpsig.supervised.combination.final_verdict` returns
`(FRAGILE_SIGNAL, STANDS)` and its test asserts that **no** replication verdict — not even a
strong rejection — moves it.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-29 — §6.8.6 control corrected: the concentrated arm cannot be generator (ii)

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §6.8.6 (the gate-validation paragraph — the concentrated arm's generator;
and a new admissibility note on network size). The gate's own structure — four axes, pre-named
subsets, R_s, the ≤10 % admissibility, the trigger/survive logic — is **unchanged**.

**Why.** §6.8.6's gate-validation specifies a **subset-concentrated generator-(ii)** injection
that must trigger the gate. Measured 2026-07-29 while building that control
(`gcpsig.controls.genuineness_control`), the specified construction **cannot produce a rejection
on the network-aggregate path**, in two independent ways:

1. **Concentrated by window** (one calendar year, or a leverage-decile): the event sample becomes
   a heterogeneous mixture — a few strongly-affected windows among many null ones — and the
   *unbiased* MMD² goes **negative**: ES = −6.1×10², −1.5×10³, −1.6×10³ at ρ = 0.60, 0.75, 0.90,
   growing more negative as the injection strengthens. There is no rejection for the gate to act on.
2. **Concentrated by egg**, as a correlated **pair** (the minimal genuine generator-(ii)
   structure, and the one leave-one-egg-out destroys completely): the aggregate barely moves —
   full-set ES ≈ −0.4 at ρ = 0.95, against +2.9×10³ for the uniform arm at ρ = 0.30. A pair
   contributes ≈ 2ρ/N to the aggregate's variance.

Result 2 is **not** an artifact of the control. It is this study's own thesis: the aggregate path
cannot see concentrated inter-egg structure (§sec:threats-aggregate; the XOR-cancellation
critique). A generator-(ii) effect confined to ≤ 10 % of the network is therefore
aggregate-invisible **by construction**, and the §6.8.6 trigger on the egg axis must in practice
be driven by a **single-egg marginal anomaly** — generator (i)/(iii) territory — to which the
aggregate *is* sensitive.

**The amendment.** §6.8.6's gate-validation paragraph is corrected to read: the **uniform** arm
remains a generator-(ii) injection (all eggs, all windows) and must **survive**; the
**concentrated** arm is a **single-egg marginal anomaly** (generator (i)-type mean shift on one
carrier egg, all windows) and must **trigger**, with the triggering subset required to be *that
egg* rather than merely some admissible subset. Measured on the corrected construction: full-set
ES +1.10×10¹; removing the carrier collapses it to −0.55; removing an uninvolved egg leaves
+1.21×10¹.

**New note on network size (admissibility).** A single egg holds 1/N of the evidence, so the
≤ 10 % admissibility clause makes the **egg axis inoperative for N < 10 active eggs** — LOEO is
then diagnostic-only however concentrated the effect. This is a live constraint rather than a
synthetic curiosity, since the GCP network shrank over the span; the active-egg count at the
analysed epochs should be checked against it, and where N < 10 the gate's egg axis must be
reported as non-triggering by construction rather than as having survived.

**What is NOT changed.** The gate's structure and decision rule; the §9.2 floor as the
attenuation reference; the four axes and their pre-named subsets. This amendment corrects only
the *validation*'s generator and adds the network-size note.

**Reason.** The specification as written names a construction that cannot exercise the thing it
validates. Discovering that at analysis time would have meant either an unvalidated gate or a
construction chosen after the fact; correcting it pre-lock, with the measurements recorded, keeps
the control's own pre-registration intact.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-29 — §4.3: the split asymmetry and its era-confound cost, stated

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §4.3 (an explanatory note appended). **No change to the splits
themselves**, which remain immutable post-lock-in: Tuning 1998-08-01→1999-12-31, Main
2000-01-01→2014-12-31, Replication 2015-01-01→2015-12-31.

**Why.** The main:replication ratio is ~15:1, against the balanced contiguous halves of Study
2's time-split, and §4.3 asserted the split without arguing it. The rationale is sound — Study 1
is confirmatory and spends a fixed, small power budget on the main test, with the replication set
acting as a one-directional safeguard, where Study 2 is exploratory and rests its inference on
replicated curve shape so both halves must carry it — but an unargued asymmetry invites the
reading that it was chosen for convenience. More importantly, three consequences were implicit
and are now stated, because each bears on how a replication result must be read.

**The note adds.** (1) A quiet replication set is weak evidence of absence — one year against
fifteen may simply lack power, which is part of why §7.3 permits downgrade but never upgrade.
(2) **2015 is the terminal year, when the network was smallest**, so the replication set is
likely the lowest-power year in the archive rather than a representative one; where its
active-egg count falls below ten, the §6.8.6 egg axis is inoperative there by construction and
must be reported as non-triggering by construction rather than as having survived. (3) **A
single terminal year cannot average over eras.** Study 2's contiguous halves each span all
seasons precisely so season and slow secular drift cannot act as era confounds; the replication
set has no such protection, so a replication failure may reflect an era or network-composition
difference rather than a genuine disconfirmation — and must be read with that possibility
explicit, particularly where it would downgrade a strong rejection under §7.3.

**Reason.** This is a disclosure, not a design change. The splits are unchanged; what changes is
that a reader — and the analyst at unblinding — can no longer take a quiet 2015 as a clean
disconfirmation without confronting that 2015 is the archive's smallest, last and least
representative year.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-07-29 — §7.8: new A7, concentration across the event set

**Status of analysis at time of revision:** none run — DRAFT, not OSF-locked.

**Sections affected:** §7.8 (new assumption entry A7). No change to any test, threshold or
outcome; this is a **scope disclosure**, and the label is A7 because A1–A6 are taken.

**Why.** A2 covers concentration *within* a window and A4 the window-vs-registered-period
sampling fraction. The third axis — concentration across the **set of events** — was
unstated, and a measurement on 2026-07-29 (`docs/phase6_diagnostics.md`) showed it is not
negligible: at **fixed total effect**, concentrating it into fewer event windows *degrades*
the p-value while *inflating* the point estimate. Mean-shift MMD² rises 1.03×10³ → 7.40×10³
as the carrying fraction falls 1.0 → 0.125 while p worsens 0.005 → 0.045; the inter-egg
generator reaches **p = 0.134 at f = 0.25**, a failure to reject at α = 0.05 on the same
total effect that rejects cleanly when distributed. The permutation null's spread grows
faster than the statistic.

**Consequence disclosed.** A full null (Outcome 2) is evidence against an effect present
*across* the registered set, and weaker evidence against one concentrated in a minority of
registered events. The §6.8.6 genuineness gate is the **complement, not a mitigation**: it
asks whether a *detected* effect is carried by a ≤10 % subset; A7 says such an effect may
not be detected at all, so the two failure modes do not overlap.

**A calibration note carried in the same entry.** The measurement also found the unbiased
MMD² **strongly negative-biased and high-variance below ≈48 event windows** (negative in 5/8
seeds at n = 12, 0/8 at n = 48). The 500+-event main set is far above that regime, but
**synthetic calibration runs are not automatically** — §6.8's injections and any §9.2-style
set-level median computed on a small replication should sit comfortably above the transition
or report their MMD² summaries as biased low.

**Reason.** The finding arrived from measurement rather than design review, and the honest
place for it is the assumption ledger the protocol already keeps for exactly this purpose.
It changes no decision rule; it changes what a null is allowed to be read as.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-08-07 — `proposal_study2.tex`: three stale propagations corrected, plus errata (multi-agent document review)

**Status of analysis at time of revision:** no Study-2 real-RNG analysis has been run. The
GCP archive CGI has returned 404 since 2026-05-06, and the per-bin signature provider is
still archive-gated (`ArchiveGatedSignatureProvider` raises; the genuine
`ArchiveSubpathSignatureProvider` is built but has never seen archive data). The GDELT L2 is
assembled and the Translation-B novelty checkpoint is in flight, but **no RNG contact has
occurred**, so nothing below could have been steered by an outcome. Pre-registration remains
in DRAFT, not OSF-locked.

**Origin:** a three-axis review of `proposal_study2.tex` (mathematical consistency, logical
coherence, completeness) run 2026-08-07 against the papers, the sibling binding documents,
`commitment_registry.yaml`, and the diagnostics record. Full findings:
`docs/proposal_study2_review_2026-08-07.md`. This entry records only the edits applied; the
design questions the review raised are still open and are listed at the end.

**Sections affected:** `proposal_study2.tex` §`sec:pipeline-sig` (L172), §`sec:pipeline-phi`
(L183–L189), §`sec:boundary-commit` (L258, L270), §`sec:pipeline-rest` (L180),
§`sec:instrument-z` (L105), §`sec:compute` (L217), App. B `app:sig-readout` (L427),
App. B.3 `app:sig-construction` (L467–L469), App. C `app:gdelt` (L493), App. D `app:bench`
(L505). No other document changes; no code changes.

### Class 1 — propagation of amendments already made elsewhere (no new protocol decision)

These three items were decided earlier, on synthetic or tuning-set evidence, and recorded in
Study 1's binding documents and in the code. They had never reached the sole *binding*
Study-2 document, which therefore specified something the project had already superseded.

**1. The per-bin signature object.**
*Original:* the truncated path signature of the whole 900-second bin ("the retrospective
study's object reused without modification").
*Amended:* the **sub-path expected signature** — the bin is partitioned into $m=900/\tau_s$
disjoint $\tau_s$-second sub-windows (headline $\tau_s^\ast=3$ s, so $m=300$; robustness rung
$\tau_s=15$ s, so $m=60$), the cumulative sum is restarted at each sub-window boundary, and
the per-bin feature is the coordinatewise mean of the $m$ sub-path signatures. Dimension
unchanged at 1364. The whole-bin ($m=1$) construction is retained as a descriptive
supplementary echo with no confirmatory role.
*Reason:* this is the route-(c) amendment of **2026-07-11** (`pre_registration.md` §5.1;
`amendments.md` same date), made because whole-window Test A measured **flat at α across the
entire calibration bracket** — no power at any signature level or any φ-scaling. The code has
implemented the amended construction since 2026-07-18
(`gcpsig.study2.gdelt.sweep.provider.ArchiveSubpathSignatureProvider`, whose docstring already
said "never the retired whole-bin signature"). **Only the proposal was stale.** The 2026-07-11
entry's cascade note named `gcp3_exploratory_design_notes.md` and the provider, but not
`proposal_study2.tex` — see the process note below.
*Invisible to numeric checks:* $d=4$, $L=5$ and $\dim=1364$ are all unchanged by the
amendment, which is why the staleness survived earlier audits.

**2. The φ-scaling grid: values stated, and the axis made two-sided.**
*Original:* "a small, pre-specified $c$-grid" — named five times across 563 lines, its values
given nowhere — and a one-sided read-out question, "does some $c>1$ sharpen it?", repeated in
the read-from-results ledger.
*Amended:* the grid is stated literally as $c\in\{0.25, 0.5, 1.0, 1.5, 2.0, 3.0\}$ in both
§`sec:pipeline-phi` and the pre-committed ledger; the read-out question becomes $c\neq1$ with
the **predicted** sharpening direction stated as $c<1$; the ledger item now asks for the
direction as well as the location.
*Reason:* the sub-1 extension is load-bearing and was already measured. Study 1's tuning-set
power peaks at $c=0.5$ (0.86) against 0.79 at $c=1$, falling monotonically above
(0.54 / 0.35 / 0.18), and Study 2's own harness reproduces it on a planted level-2 effect
(Z = 53.9 / **172.6** / 49.3 / 4.9 / 2.5 / 2.5 across the grid — $c=0.5$ is 3.5× $c=1$).
Level 5 alone is $4^5=1024$ of the 1364 coordinates, so $c>1$ spends nearly all the weight on
the noisiest levels. The one-sided text also contradicted §`sec:pipeline-structure`, which
holds the axis at unity *because* the upper levels are dominated by per-egg magnitude; the
amended text reconciles the two, making the axis the test of that reading rather than an
assumption of it. `commitment_registry.yaml` `s2-04b` had already recorded that the proposal
failed to specify the grid, and that a first draft of that entry reused Study 1's
**pre-amendment** grid and lost the sub-1 points — the same failure this text invited.

**3. MMDAgg attribution.**
*Original:* "The retrospective study … \emph{aggregates} the resulting tests across a grid of
scales (the MMDAgg construction)."
*Amended:* Study 1 selects and **locks a single** $c$ before unblinding and reports at that
scale; MMDAgg (Schrab et al. 2023) is a separate construction that neither study adopts;
Study 2 sweeps $c$ as a reported axis.
*Reason:* corrected in `adversarial_review_response.md` on **2026-07-14** and never
propagated. The false premise mattered: §`sec:pipeline-phi`'s whole rationale was framed as
"declining" an aggregation Study 1 does not perform.

### Class 2 — disclosure of a real difference that was being described as sameness

**4. The MMD estimator.** §`app:sig-construction` and `eq:mmd` define
$\mathrm{MMD}^2=\lVert\mu_E-\mu_N\rVert^2$ — the **biased** (V-statistic) mean-embedding
estimator — while `proposal_v2.tex` §Test A and `pre_registration.md` §6.1 both specify the
**unbiased** U-statistic, and this document claimed the object was "reused without
modification". The estimators are not monotone transforms of one another under label
permutation (the biased form retains $\sum_b\lVert x(b)\rVert^2$, which varies across
relabellings), so they do not in general give the same $p$-value.
*Amended:* the difference is now stated explicitly, with its reason — the biased form's null
carries the closed-form floor $\mu_{\mathrm{null}}=(1/a+1/b)\operatorname{tr}\Sigma$ on which
the entire Tier-1 analytic scan depends, and the unbiased estimator, being null-centred,
supplies no such floor. The "reused unmodified" claim is now scoped to the *feature map*.
*This is a disclosure, not a change:* the estimator in the code and in App. B is unchanged.

### Class 3 — errata (factual corrections, no protocol content)

- **Bin count.** "some 385,000 bins" → **389,856**, the frozen `EXPECTED_N_BINS`, in four
  places (§`sec:compute`, App. D, and the two Gram-size statements as ~390k). The document's
  own stated span gives it exactly: 2015-02-19 → 2026-04-03 = 4,061 days × 96 = 389,856.
- **GDELT field name.** App. C `\texttt{V2.1LOCATIONS}` → **`V2ENHANCEDLOCATIONS`**. The
  `V2.1` prefix is real for `DATE`, `COUNTS`, `ALLNAMES`, `AMOUNTS` and `ENHANCEDDATES` but
  not for locations; verified against the GKG 2.1 codebook. This was the *only* incorrect
  GDELT field name found in the document.
- **Threshold-grid range.** The grid was pre-committed as "log-spaced, eighty points" with no
  endpoints; now stated as **(0.2, 50]%** in both the body and the ledger, matching
  `default_lattice()` and the 2026-06-23 amendment above. This matters for the read-out laws:
  the linear-profile peak at $\alpha=\tfrac12$ sits exactly on the upper edge.
- **`-\log p` direction.** The text said $-\log p$ "floors at $1/(B{+}1)$"; it is $p$ that
  floors there, so $-\log p$ **ceilings** at $\log(B{+}1)$. The conclusion (a strong peak
  clips to a plateau) was already right.
- **Missing braces.** `\mathrm{MMD}^2(\alpha)=D(\alpha)^2\lVert v\rVert^2/\alpha^2(1-\alpha)^2`
  typesets as $\dots\alpha^{-2}(1-\alpha)^{2}$; bracketed to
  $/\bigl[\alpha^2(1-\alpha)^2\bigr]$. Everything downstream already used the correct form.

**Why none of this is analytical flexibility.** Class 1 records decisions taken earlier on
synthetic and tuning-set evidence and already implemented in code; Class 2 discloses an
existing difference rather than introducing one; Class 3 corrects errors against external
authorities (the codebook, the frozen constant, arithmetic). No decision rule, threshold,
statistic or family definition changed, and no RNG data has been observed. The φ-grid edit
*narrows* latitude rather than widening it, by pinning values that were previously unstated.

**Process note — why this was needed at all.** All three Class-1 items were propagation
failures with the same shape: the amendment was recorded, the code was updated, the
*non-binding* design notes were updated, and the **sole binding Study-2 document** was not.
The 2026-07-11 entry's "Sections affected" field named
`docs/gcp3_exploratory_design_notes.md` and the provider; it did not name
`proposal_study2.tex`. Going forward, **every amendment entry's "Sections affected" field
must either name `proposal_study2.tex` explicitly or state that there is no Study-2
cascade.** Study 2 has no pre-registration to absorb amendments, so an unpropagated change
does not sit harmlessly in a second document — it becomes a live specification error in the
only document that binds. A separate `study2_amendments.md` was considered and rejected: the
failure mode here is a *split* record, and a second log would require dual entry at exactly
the point where propagation already fails.

**Still open (design decisions, not applied here).** The review raised items that require a
protocol decision rather than a correction, and they are deliberately left unchanged: the
contrast statistic and replication tolerance for the deliverable; multiplicity control across
the swept configurations; whether the aggregate sweep or the correlation arm is the
XOR-responsive channel; roster-epoch strata for the aggregate sweep; the RBF companion's
σ / D / seed; tie-breaking at the top-k% cut; the RNG-side bin-inclusion rule; and whether the
percentile universe under the time-split is per-half or global. Each is recorded in
`docs/proposal_study2_review_2026-08-07.md`.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. Static
checks on the edited `.tex` pass (braces 1167/1167, inline math delimiters even, 15/15
equation environments, 0 undefined refs). **Not compiled** — no TeX toolchain in this
environment; user compiles and reviews.

---

## 2026-08-07 (second entry) — `proposal_study2.tex`: the XOR channel corrected, and four built-and-calibrated commitments written into the binding text

**Status of analysis at time of revision:** unchanged from the entry above — no RNG contact.
The archive CGI has returned 404 since 2026-05-06; the per-bin provider is archive-gated.
Pre-registration remains in DRAFT.

**Origin:** the second half of the 2026-08-07 review (`docs/proposal_study2_review_2026-08-07.md`),
covering the items that entry deferred as "design decisions, not applied here". On
inspection **three of the four were not open decisions at all** — they were built, measured
and calibrated in code, and merely absent from the binding document. That finding is the
substance of this entry.

**Sections affected:** `proposal_study2.tex` §`sec:pipeline-structure`, §`sec:pipeline-z`,
§`sec:pipeline-phi`, §`sec:families-contrasts`, §`sec:threats-cross`, §`sec:boundary-split`,
§`sec:boundary-commit`. No code changes; no other document changes. **Study-2 cascade: this
entry is itself the cascade** (see the process note in the preceding entry).

### Class 1 — a claim corrected against the pre-registration

**1. The XOR-responsive channel.**
*Original:* "The signature is built on the network-aggregate path, whose second level encodes
the inter-egg correlation structure --- precisely the quantity the marginal-bias cancellation
does not address."
*Amended:* the cancellation is stated at its true scope — **marginal *and* aggregate**, since
unsynchronised masks make a shared influence cancel in each egg's marginal and therefore in
the $\mathbf{1}$-projected network aggregate — and what survives is **sign-balanced pairwise
structure, hence aggregate-invisible**. The **cross-egg correlation-structure arm**
(§`sec:pipeline-structure`) is now named as the XOR-responsive channel, and the arm's own
subsection says so; the aggregate sweep is described as retaining sensitivity only to
inter-egg correlation that is not common-mode in origin.
*Reason:* `pre_registration.md:378` states the cancellation extends "to **each egg's
marginal, and hence to the network aggregate, to first order**", and `:380` that the
surviving deterministic-mask pairwise correlations are "sign-balanced … and hence
**aggregate-invisible**". The proposal's claim was the opposite of its own programme's
binding analysis. It also contradicted this document's own §`sec:pipeline-structure`, which
already described the arm as reading "the cross-egg correlation structure **that the
aggregate discards**".
*Scope:* this is a correction of a stated claim and a relabelling of which instrument answers
which critique. **No statistic, threshold, sweep axis or family definition changed**, and the
arm's compute cost is unchanged — it already runs on the same lattice, strata and
permutation null. The arm remains secondary in the sense of being a second readout on one
frozen sweep; it is now stated to be primary *on the XOR question specifically*.

### Class 2 — commitments already built and calibrated, now written into the binding text

Each of these existed in code, with dated calibration evidence, and was absent from the
document. Writing them down removes latitude rather than adding it.

**2. The per-curve verdict is the sup-envelope.** §`sec:pipeline-z` now states that the
headline verdict is $\sup_k\lvert Z(k)\rvert$ against the null curves' suprema, computed on
shared draws (one relabelling read at every threshold), that the single-draw nesting is what
makes the envelope inherit the sweep's $k$-autocorrelation exactly, and that it is level-$\alpha$
to leading order with an $O(1/B)$ self-inclusion asymmetry. §`sec:pipeline-phi`'s sentence
"collapsing the grid to a single calibrated $p$-value is the confirmatory move" is scoped to
the **$c$-axis**, since as written it read as declining multiplicity control over $k$ as well.
*Already built:* `gcpsig.study2.gdelt.sweep.engine` computes `sup_obs` / `sup_null`; its
level-$\alpha$ property is pinned by `test_sup_envelope_is_level_alpha`.

**3. The contrasts are calibrated on shared draws, and carry pre-committed directions.**
§`sec:families-contrasts` now states that the same permutation draws are applied across all
salience functions — valid and free because the functions are different orderings of the same
bins — so any contrast inherits an exact joint null; and that sharing draws is what preserves
the strong between-function dependence that independent draws would destroy, understating a
difference's null spread. The six contrasts' **directions** are stated, including that
human-impact-against-attention is **inverted** (a strong impact curve is evidence *against*
the consciousness reading).
*Already built:* `gcpsig.study2.gdelt.sweep.contrasts` (2026-07-29) encodes all six with a
`direction` field precisely so the inverted reading cannot be lost after unblinding. The
commitment audit had found the contrasts outside the 8-item ledger; they are now in it.

**4. The replication criterion is operational.** §`sec:boundary-split` now pins: the cut is
the **median of defined bins** (deterministic, no post-hoc boundary, halves stay contiguous);
**ranking is per-half**; detection is each half's own sup-envelope; and location agreement is
$\lvert\log_{10}(k_1/k_2)\rvert\le\mathbf{0.25}$ on the **$Z$-curve**, not the magnitude curve.
The reasoning is recorded because it runs against the obvious convention: App. B proves the
raw discrepancy is monotone in $\alpha$ for a tail-concentrated effect, so its `argmax` returns
wherever the detection floor bit — measured, an effect planted at 8 % localised at 0.71 % and
1.00 % across the two halves. The $Z$-curve's interior peak is partly artefactual for
*interpretation* but is exactly right for *replication*, both halves carrying the same
artefact. The scale-free tolerance replaced equal geometric bands and was set by
**size-matching** at equal null agreement (0.210 vs 0.217), so power was bought by shape not
leniency: mean planted-grid power 0.687 → 0.837. Measured false-positive rate of the
conjunction: **0.0000 (0/400)**.
Curve **shape** is reported as a diagnostic and explicitly does **not** gate the verdict — it
was measured to reject genuine replications (a clean planted peak still counts as 2–3
prominent regions, stably at B = 300/1000/3000, so it is curve wiggle rather than removable
noise). Tightening it into a gate is flagged as a future amendment, not an oversight.
*Already built:* `sweep/split.py` (`LOCATION_LOG10_TOLERANCE = 0.25`, amended 2026-07-28 on
`split_calibration.py` evidence recorded in `study2_sweep_diagnostics.md`).

**5. Ledger completeness.** §`sec:boundary-commit` gains items for the sup-envelope verdict,
the contrast set with directions, the replication criterion, the content-novelty spoke, the
unsupervised anomaly-scan complement, and the RBF companion. The last two were in **neither**
the ledger **nor** `commitment_registry.yaml` (zero grep hits for either), which is why the
registry's "absent 0" census did not surface them: a registry records what was entered, so a
commitment never entered cannot register as absent. The signature-object item also gains the
$\tau_s$ sub-path parameters from the preceding entry.

**The pattern worth recording.** Four of the five items above were *already decided, already
implemented, and in three cases already calibrated with measured evidence* — they were simply
never written into the one document that binds Study 2. This is the same failure mode as the
preceding entry's three propagation defects, and it is now the dominant defect class for
Study 2: not wrong decisions, but correct decisions that never reached the binding text. The
"Sections affected must name `proposal_study2.tex`" rule adopted above is aimed squarely at
it. A reader auditing this study from the proposal alone would, before these two entries,
have found a specification materially weaker than the study actually being run.

**Still open after this entry** (genuine gaps, nothing built to propagate): the RBF
companion's $\sigma$, feature count $D$ and seed; tie-breaking at the top-$k\%$ cut and the
general unrankable-bin rule; the RNG-side bin-inclusion rule (minimum seconds, minimum active
eggs, $N(t)=0$); the Event-side anniversary filter's fields; $N_{\mathrm{eff}}$ for the egg
roster and the matrix participation ratio; roster-epoch strata for the aggregate sweep; the
Tier-2 validation ladder's thresholds; and the all-null reporting rule. These need decisions
or measurements, not transcription.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. Static
checks pass (braces 1215/1215, inline math delimiters even, 15/15 equation and 2/2 itemize
environments, 0 undefined refs). **Not compiled** — no TeX toolchain in this environment.

---

## 2026-08-07 (third entry) — `proposal_study2.tex`: the remaining open items closed — four decisions, two propagations, six mathematical corrections

**Status of analysis at time of revision:** unchanged — no RNG contact. Archive CGI 404 since
2026-05-06; per-bin provider archive-gated. Pre-registration in DRAFT.

**Origin:** the "still open" list from the second 2026-08-07 entry. As before, each item was
checked against the code *first*. Two more turned out to be already built; four were genuine
decisions and were taken; six were mathematical corrections carried over from the review's
math axis.

**Sections affected:** `proposal_study2.tex` §`sec:instrument-z`, §`sec:data-gcp`,
§`sec:families-layers`, §`sec:pipeline-z`, §`sec:pipeline-rest`, §`sec:pipeline-structure`,
§`sec:compute`, §`sec:future`, App. B (`app:sig-readout`), App. B.3
(`app:sig-construction`), App. D. No code changes. **Study-2 cascade: this entry is the
cascade.**

### Class 1 — two more already-built rules, written into the binding text

**1. The rankable universe (the "unrankable bin" rule).** §`sec:families-layers` now states
the six-state per-(bin × family) taxonomy: only \textsc{defined} bins enter a family's
ranking, selection and permutation null; \textsc{missing}, \textsc{error}, \textsc{empty},
\textsc{undefined-present} and \textsc{no-baseline} are excluded, retained for provenance,
and never scored zero. Also states the consequence the document had not drawn — that the
universe differs per family by construction, which is why the split cut is the median of a
family's *defined* bins.
*Already built:* `sweep/universe.py` (the DEFINED-only contract) and `l2/schema.py`
(`SalienceState`, six states, "mutually exclusive and never collapsed"). This closes the
forward reference at App. A.7's "exactly as any other unrankable bin", which previously
pointed at a rule stated nowhere; it now carries a cross-reference.

**2. The Event-side anniversary filter.** §`sec:families-layers` now gives the rule the
document had left unnamed on the Event stream: keep a mention when
`MentionTimeDate − EventTimeDate ≤ 3` days, one-sided (a negative lag is forward-looking
coverage and is kept), and drop a mention missing either timestamp. **One limitation is now
disclosed rather than left implicit:** because `EventTimeDate` records when GDELT *first
coded* an event, commemorative coverage that GDELT codes as a fresh event rather than as a
mention of the original carries a near-zero lag and passes the filter. The rule catches
commemoration linked to its original event — the common case — and not commemoration that
mints a new event record.
*Already built:* `families/base.py::contemporaneous_mask`, `ANNIVERSARY_MAX_LAG_DAYS = 3.0`.

### Class 2 — four decisions taken

**3. Roster-epoch strata added to the aggregate sweep.** The 48 hour × weekend cells are now
crossed with roster epoch, matching the correlation arm. *Reason:* the era-uniformity harness
measured pooled Type-I at **0.41 against nominal 0.05** under planted era imbalance, closing
to 0.04 with an era-augmented match; the split's contiguity protects against *season*, not
against roster composition. Epoch boundaries are finalised from egg up/down metadata alone,
before RNG contact and independently of salience, and are shared with the arm. A
degenerate-stratum rule is added with it: a cell too thin to admit a within-stratum
permutation contributes to neither statistic nor null, is reported as excluded, and the
excluded fraction is stated alongside every curve. This closes the gap that
`adversarial_review_response.md:47` recorded and that was resolved only into Study 1's
pre-registration §7.8-D2.

**4. The RNG-side bin-inclusion rule.** A bin is scorable only with a complete 900-second
grid and at least $N_{\min}$ reporting eggs, $N_{\min}$ being the egg-count floor of the
§`sec:power` execution condition. Short bins are excluded, never imputed or scored at reduced
egg count. *Reason:* symmetry with the GDELT side (a missing file is excluded, not scored
zero — in both cases the alternative converts absent data into a rank position); it keeps the
sub-path partition exact with no short trailing remainder; and it keeps
$Z_{\mathrm{net}}=N(t)^{-1/2}\sum_i z_i$ well-conditioned, the normalisation being undefined
at $N(t)=0$. `provider.py` had deliberately refused to make this call in the data layer,
stating it "belongs to the frozen sweep spec, decided before unblinding" — this is that
decision.

**5. The all-null reporting rule.** §`sec:future` now opens with the outcome the section
previously presupposed away. If no curve replicates, Study 2 reports a null on
salience-organisation *as the finding*; the first handoff (what GCP 3.0 should confirm) is
void, and manufacturing a selection from the least-flat curve is named as the move the design
exists to prevent. The unsupervised complement then distinguishes the two nulls: *not
associated* (anomalous structure exists but is not salience-ordered — bears on the
instrument, leaves the phenomenon open) versus no anomalous structure at all (the stronger
reading). Reported distinctly, neither presented as the other. This is what the project's
honest-negative-reporting rule requires, and the machinery was already built.

**6. $N_{\mathrm{eff}}$ for the egg roster — collision removed and defined.** The symbol was
bound to two quantities: $\exp(H)$, the effective number of *countries* (family 3), and the
effective *egg* count inside the arm's equicorrelation residual. The egg one is renamed
$N_{\mathrm{egg}}(k)$ and defined as **the number of eggs contributing a valid series in every
bin of the selection**, so the correlation matrix is a fixed-size object across that selection
and $\lambda_{\max}$ and the off-diagonal mean stay comparable across $k$. It shrinks as $k$
grows and the selection spans more roster downtime, which is why it is reported alongside
every curve rather than assumed constant.

### Class 3 — six mathematical corrections

- **The null-shape diagnostic is now conditional.** App. B claimed any measured $k$-dependence
  of the permutation ensemble's shape is pure CLT failure "against a known flat baseline".
  Under the matched design the baseline is **not** flat: salience is diurnally coupled to the
  strata by construction, engaging the non-centrality term and Gaussianising the large-$k$
  null. The coupling harness measured skew at $k=50\%$ falling $2.37\to0.48$ and excess
  kurtosis $9.46\to0.33$. The reference is now the *computed* stratified shape; the flat
  reading is retained only for the unstratified diagnostic runs where it holds. §`sec:pipeline-z`
  updated to match.
- **Tier reconciliation no longer assumes monotonicity.** "Agreement at the smallest $k$
  certifies the analytic curve across the swept range" assumed the tier discrepancy is monotone
  in $k$; it was measured worst *mid-grid* (a 7.5 % excursion near $k\approx23\%$) with the
  small-$k$ end well behaved. The ladder now spans the grid and the curve is certified only
  over the range its rungs bracket.
- **The Tier-2 ladder is enumerated:** the peak, its two lattice neighbours, and eight
  thresholds spaced geometrically across the grid including both endpoints — eleven permutation
  points per curve, at $B\ge10{,}000$ stated as a floor.
- **The read-out's scope is corrected to the mean.** "$D\equiv0$ … if salience carries no
  information about the signature distribution" over-reached: the linear-kernel MMD on the mean
  embedding tests equality of *expected* signatures, so a salience-dependent covariance change
  at constant mean gives $D\equiv0$. The unnormalised truncated signature is not characteristic
  in the sense of Chevyrev and Oberhauser, so beyond-mean dependence is the RBF companion's to
  detect — and a flat linear curve beside a peaked RBF one is the signature of that case.
- **The band is reconciled.** The body said the magnitude curve is drawn with its $\pm2\sigma_{\mathrm{null}}$
  band while App. B derives the honest band as the wider $\pm2\sigma_1$. The body now specifies
  $\pm2\sigma_1$, reducing to the null band where the drift is nil.
- **The spectral-drift comparison is put in one set of units.** The Marchenko–Pastur drift is
  in $\lambda_{\max}$ units while the cited $10^{-4}$–$10^{-3}$ is $\rho$; since a uniform
  correlation raises the spectral radius by $(N-1)\rho$, the effect range is
  $3\times10^{-3}$–$3\times10^{-2}$ at $N\approx30$. "Comparable to or larger than" becomes
  "comparable to", with the factor-$(N-1)$ trap named. The design conclusion is unaffected.

### Class 4 — the compute case restated honestly

The per-configuration benchmarks behind the 14,000–85,000 CPU-hour figure were measured on
the **superseded uniform 250-point lattice**, not the frozen 80-point log-spaced grid. Applying
the document's own three-fold density argument brings the brute-force total to roughly 5,000
CPU-hours — *inside* the ≈10,000-hour budget — and the true saving is larger, since log spacing
concentrates points at small $k$ where the per-permutation gather is cheapest. §`sec:compute`
and App. D now state the benchmark's provenance and drop the claim that the analytic scan is
"mandatory" on budget grounds. The scan is justified by what it makes *possible* — re-running
the whole sweep cheaply enough that the $\varphi$-axis, the siblings and both split halves are
affordable together — which was always the stronger argument. The configuration count's
composition is also corrected: it is functions × siblings × aggregation × baseline ×
matched/unmatched, with the $\varphi$-grid riding along at negligible marginal cost, not
multiplying the count as the previous wording implied.

**Also fixed in passing:** the matched baseline was described two incompatible ways --- "drawn
to match the event set's distribution" (a subsample) in §`sec:pipeline-rest` versus a
stratum-size-weighted full complement in App. B.3. The body now says the complement under
stratification with within-stratum permutation, which is what App. B's derivation assumes and
what the engine computes. Under a drawn subsample the identity `eq:mmd-id` would not hold.

**Still open after this entry.** The matrix participation ratio is named as one of the arm's
three summaries but its convention is not given (the *vector* PR is pinned by its stated
random-vector baseline of one third; the matrix one has no such anchor). The minimum pairwise
overlap for a per-bin correlation under pairwise-complete estimation is unstated. Both need a
decision. Separately, `\cite` is still unwired (0 commands against a 15-entry bibliography),
and SigMahaKNN, Marchenko–Pastur and Study 1's proposal §3 are load-bearing but absent from
the bibliography.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. Static
checks pass (braces 1269/1269, inline math delimiters even, 15/15 equation and 2/2 itemize
environments, 0 undefined refs). **Not compiled** — no TeX toolchain in this environment.

---

## 2026-08-07 (fourth entry) — `proposal_study2.tex`: participation-ratio conventions pinned, the overlap question dissolved, and the citation apparatus wired

**Status of analysis at time of revision:** unchanged — no RNG contact. Archive CGI 404 since
2026-05-06; per-bin provider archive-gated. Pre-registration in DRAFT.

**Origin:** the "still open" list from the third 2026-08-07 entry — the last three items from
`docs/proposal_study2_review_2026-08-07.md`. Two were again already-built conventions; one
dissolved as a consequence of a decision taken in the third entry; the citation work was real.

**Sections affected:** `proposal_study2.tex` §`sec:intro-gcp`, §`sec:instrument-sweep`,
§`sec:data-gdelt`, §`sec:pipeline-structure`, §`sec:pipeline-phi`,
§`sec:pipeline-unsupervised`, §`sec:threats-cross`, §`sec:future`, App. B, App. B.3, and the
bibliography. No code changes. **Study-2 cascade: this entry is the cascade.**

### 1. Both participation ratios defined, and disambiguated from each other

The document used "participation ratio" for two different statistics without defining either.
§`sec:pipeline-structure` now states both, and says which is which where they could be
confused:

- The **spectral** participation ratio, one of the arm's three matrix summaries:
  $(\operatorname{tr}M)^2/\operatorname{tr}(M^2)=(\sum_i\lambda_i)^2/\sum_i\lambda_i^2$ — the
  effective number of significant eigenvalues, $1$ under a dominant eigenvalue and $N$ under a
  flat spectrum, computed from traces rather than through an eigendecomposition. This is
  consistent with the document's own claim that white noise deflates it by $1+q(k)$: for a
  Wishart with aspect ratio $q$, $N^2/[N(1+q)]=N/(1+q)$.
- The **leading-eigenvector** participation ratio, the delocalisation discriminant:
  $1/\sum_i v_i^4$ on the unit-norm dominant eigenvector — the statistic whose random-vector
  baseline of one third already pinned it uniquely in the text.

*Already built:* `network/statistics.py::participation_ratio` (the spectral one, `(tr M)²/tr(M²)`,
Study 1's §6.7 triple, which the arm inherits "the same routines") and
`network/statistics.py::leading_eigenvector_participation` (the exploratory §7.8 B1
diagnostic, `1/IPR`).

### 2. The minimum-pairwise-overlap question is dissolved, not answered

The review asked for a minimum overlap rule for per-bin correlations under pairwise-complete
estimation. **The RNG-side bin-inclusion rule adopted in the third entry removes the need for
one.** A scorable bin carries a complete 900-second grid on every egg retained in it, so every
pair within a bin is estimated on the same full 900 samples: the matrix is a complete-case
object, there is no pairwise-complete correction to specify, and the positive-semidefiniteness
that pairwise-complete estimation would jeopardise holds by construction. §`sec:pipeline-structure`
now states this explicitly and cross-references the inclusion rule, so a reader does not have
to reconstruct the implication.

*Recorded because it is easy to lose:* this is a case where one decision closed a second open
item. Had the inclusion rule gone the other way (tolerating partial seconds, the alternative
offered), the overlap rule would have been mandatory and the arm would have needed a
PSD-repair step.

### 3. The citation apparatus

The document contained **zero** `\cite` commands against a 15-entry bibliography; every
attribution was inline prose, and three load-bearing sources were absent from the bibliography
entirely. Now: **22 `\cite` commands, 18 entries, no dangling citations and no uncited
entries.**

Three entries added:
- `shao2023` — Shao, Z., et al. (2023), *Dimensionless Anomaly Detection on Multivariate
  Streams with Variance Norm and Path Signature*, arXiv:2006.03487 — the **SigMahaKNN** method,
  which is the unsupervised complement's entire scoring rule and was named with no citation
  despite the paper sitting in `docs/papers/`. *Author list given as "et al." deliberately:*
  the PDF's text layer would not extract in this environment and the full list was not verified,
  so it is recorded honestly rather than guessed. Worth completing from the PDF before
  submission.
- `marchenko1967` — Marchenko & Pastur (1967) — supplies the null spectral drift the
  correlation arm is calibrated against.
- `proposalv2` — Study 1's proposal, whose §3 defines the signature object this study reuses.
  Previously referred to as "its proposal, §3", a cross-document pointer a reader of this
  document alone could not resolve.

Wired throughout: May & Spottiswoode, Bancel, Bancel & Nelson, Crane & Sornette, Schrab et al.,
Chevyrev & Oberhauser, Alden et al., Gretton et al., Rahimi & Recht, Morrill et al., the two
GDELT codebooks, Leetaru & Schrodt, Nelson, and Bourakna et al.

**Defect found and fixed in this entry's own work:** the `proposalv2` bibliography entry was
first written with a dropped apostrophe ("the retrospective studys proposal"), an artefact of
Python implicit string concatenation in the insertion script. Corrected, and a scan for
similar damage across the file returned only false positives. Noted because the same script
pattern was used for the `\cite` wiring, and a silent character loss in a bibliography is
exactly the kind of thing no integrity check catches.

**Nothing from `docs/proposal_study2_review_2026-08-07.md` now remains unactioned.** Of the
review's findings, the ones that survived scrutiny fell into three groups: genuine errors
(corrected in entries one and three), decisions that were genuinely open (taken in entries two
and three), and — the largest group by far — correct decisions already implemented in code that
had never reached the binding document. The last group is the standing risk for this study, and
the "Sections affected must name `proposal_study2.tex`" rule adopted in the first entry is the
control against it.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. Static checks
pass (braces 1302/1302, inline math delimiters even, 15/15 equation environments, 0 undefined
refs, 0 dangling citations, 0 uncited entries). **Not compiled** — no TeX toolchain in this
environment; user compiles and reviews.

---

## 2026-08-09 — Appendix A: the six family specs brought to the novelty spoke's standard (transcription only)

**Status of analysis at time of revision:** unchanged — no RNG contact. Archive CGI 404
since 2026-05-06; per-bin provider archive-gated. Pre-registration in DRAFT.

**Origin:** the completeness reviewer singled out `app:fam-novelty` — the section added
*last* — as the best-specified in the document and "the right template for fixing the other
six", noting the seven are not specified to a uniform level of detail. This entry is that
pass, done as an **audit-and-propagate**, not as a rewrite in novelty's shape: novelty is
well-specified partly because it is different in kind (a distributional measure needing a
seeded value-blind subsample), and imposing its structure on families with no random draw
would add ceremony without removing latitude. What transfers is its *checklist* — exact
field, aggregation, normalisation, degenerate-input behaviour — not its form.

**Every item below was already pinned in code.** Each was audited against its module before
being written down; nothing here is a new choice, and no decision was required. **Sections
affected:** `proposal_study2.tex` App. A.1–A.6 (`app:fam-attention` through
`app:fam-surprise`) and `app:fam-novelty`'s corpus sentence. No code changes.

| # | Was | Now, from | Source |
|---|-----|-----------|--------|
| 1 | Volume primary given as "share-of-total **or** a ninety-day growth $z$-score" — a disjunction, and neither matched the body's "trailing-ninety-day robust $z$" | trailing-90-day robust $z$ (median-and-MAD); share-of-total demoted to logged sibling, with a note that the two are **not** rank-equivalent | `attention.py::coverage_volume_salience` → `trailing_robust_z` |
| 2 | Geography's $p_c(b)$ "weighted by event-coding count" — not a GDELT field; `NumMentions`/`NumArticles`/`NumSources` give different entropies hence a different $N_{\mathrm{eff}}=\exp(H)$ | share of the bin's **mention rows** referencing country $c$, each WEB mention contributing one unit to its event's `ActionGeo_CountryCode` | `geography.py::content_geo_neff_salience` |
| 3 | Severity "weighted by its Mentions-table coverage" — bin-local rows or the event's cumulative `NumMentions`? (they rank bins differently) | count of WEB mention rows **falling in the bin**; explicitly not lifetime `NumMentions` | `severity.py` |
| 4 | Impact dedup key "count type, number, object, and location" — the codebook gives `V2.1COUNTS` **six** location subfields | `(count_type, number, object_type, country_code)`, with the finer subfields deliberately excluded (a toll re-reported with a more precise placename is the same toll) | `clustering/cluster.py::kill_dedup_max`, `FROZEN_DEDUP_KEY_CONFIG` *(annotated 2026-10-18: the claim key is `kill_dedup_max`'s alone. `FROZEN_DEDUP_KEY_CONFIG` configures the event key and holds no claim field; the clustering round's lens 2, C1)* |
| 5 | Impact "maximum distinct (log) `KILL` count" left `log 0` undefined and never said whether a no-`KILL` bin scores zero or is excluded | $\log(1+\cdot)$, and the family is defined **only on `KILL`-bearing bins** — a bin with no casualty claim is \textsc{undefined-present}, not zero, since a zero floor would tie every quiet bin at the bottom and drag the median/MAD detrending onto it | `human_impact.py::_max_log_severity` |
| 6 | Surprise's pre-window "about six hours" while its siblings ($\tau_v=4$, $\theta=2$, $g=1$) are exact | **twenty-four bins**, six hours | `surprise.py::PRE_WINDOW_BINS = 24` |
| 7 | Top-decile mean undefined for small-$m$ bins; defended only by "with thousands of GKG articles per bin the decile is stable" — an average, not a floor. Rounding unstated | $k=\max(1,\lceil 0.1m\rceil)$ — defined for every non-empty bin, degenerating to the maximum as $m\to1$ | `families/base.py::_top_decile_mean` |
| 8 | `declustered` applied to the GKG corpus at three sites, though the document states GKG has no `GlobalEventID` unit | scope corrected: declustering is an Event/Mentions operation; on a GKG family the record unit is the article and no event-level collapse occurs | `l2/schema.py`, family modules |

**One term deleted rather than defined.** "The GKG coverage mask" was referenced twice as a
known object and defined nowhere — and `grep` finds no referent in the code either
(`coverage_mask` appears in no family or L2 module). It was a phantom: removed rather than
given an invented definition, since defining it would have created exactly the code-vs-doc
inconsistency this pass exists to close.

**What was deliberately *not* changed.** The five build-deferred artifacts remain as they
are. They are deferred by design and the review's own suggestion there was to state a
*validation criterion* each must meet, not a definition — a design decision, not a
transcription, and one that belongs with the artifacts' authors.

**Why this is not analytical flexibility.** Every row above narrows what an analyst may do:
each replaces a disjunction, an unnamed field, or an undefined edge case with the single
behaviour the code already implements. No statistic, threshold, family definition or
decision rule changed, and no RNG data has been observed. Where the document and the code
disagreed (row 1, where the appendix contradicted the body), the code and the body agreed
with each other and the appendix was the outlier.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. Static
checks pass (braces 1319/1319, math delimiters even, 0 undefined refs, 0 dangling
citations). **Not compiled** — no TeX toolchain in this environment.

---

## 2026-08-16 — `proposal_v2.tex`: the Tier-0 propagation, and the cascade failure that made it necessary

**Status of analysis at time of revision:** unchanged — no RNG contact. Archive CGI 404 since
2026-05-06. Pre-registration in DRAFT.

**Origin.** A four-agent review of `docs/proposal_v2.tex` (mathematical consistency, logical
coherence, completeness, currency/cascade) returned 113 findings, deduplicated to 47 distinct
defects and triaged in `docs/proposal_v2_review_2026-08-16.md`. This entry records **Tier 0** —
the eight items where the proposal had gone past "out of date" into one of three failure modes:
it specified parameters the code **refuses to execute**, stated a decision rule the protocol has
ruled **unevaluable**, or made a claim the protocol has **corrected**.

**The cascade failure.** The proposal was last edited 2026-07-14; the protocol was amended 30
times and changed a further 9 times with no amendment entry at all. It absorbed two of those.
Worse, one cascade was *recorded as done and was not done*: the 2026-07-08 entry above states
(line 509) that "proposal_v2.tex **§8**'s '≥ three of the five Phase 3 tests' is superseded (see
the S4 erratum)". The text is in **§7.3**, not §8; §8 already carried an unrelated governance
note dated the same day; and the S4 erratum says nothing about combination rules. The sentence
consequently survived another five weeks carrying three separate errors. **43 of the 47 defects
are transcription** — `src/gcpsig/` implements the current protocol in every case checked, so no
analysis is invalidated and nothing is re-run.

**Sections affected:** `proposal_v2.tex` §3.4, §3.6, §5.1 (the *Phase 2*, *Phase 3 / Test A* and
*Phase 6* subsubsections), §6.1, §7.1, §7.2 (Outcomes 1, 8, 12), §7.3, §7.4, and the §8
decision-tree figure and caption. Also `pre_registration.md` §7.4 Outcome 8 (object erratum,
below) and `commitment_registry.yaml` (`s1-phi-scaling-c-grid`). **No code changes.**

> **Numbering correction (same day).** This field first read "§5.1.2, §5.1.3, §5.1.6". Those
> numbers do not exist: `\titleformat{\subsubsection}` in the preamble sets an empty number
> field, so the Phase headings under §5.1 are **unnumbered** and must be named, not numbered.
> Corrected on the spot because it is the same defect this entry is about — an entry that names
> a section which does not exist is no more findable than one that names none, which is exactly
> why the 2026-07-08 cascade at line 509 failed. Six cross-references introduced by the pass
> itself were broken the same way and were fixed in `proposal_v2.tex`: `\S5.1.7` (×2, the
> unnumbered battery subsubsection) and bare `\S9.1`/`\S9.2` (×5), which resolve inside the
> proposal to §9 *Methods to make Analysis Robust to Skeptics* — a section with no calibration
> content — rather than to the pre-registration's calibration sections. All pre-registration
> references in the proposal are now explicitly qualified as such; audited to zero bare
> out-of-document references.

| # | Was | Now | Authority |
|---|-----|-----|-----------|
| 1 | Test A φ-grid `c ∈ {1.5, 2.0, 3.0}` — narrower even than the retired pre-amendment grid, and **not containing the selected c = 0.5** | `c ∈ {0.25, 0.5, 1.0, 1.5, 2.0, 3.0}` | `signature.py:83`; §9.1 |
| 2 | §3.4 argued the φ-kernel's rationale as "`c > 1` amplifies the higher-order terms" | the measured power-by-`c` curve `{0.25: 0.26, 0.5: 0.86, 1.0: 0.79, 1.5: 0.54, 2.0: 0.35, 3.0: 0.18}`, falling monotonically above 0.5; *down*-weighting is what helps | amendment 2026-07-11 |
| 3 | Depths `L = 2, 3, 4, 5, 6`; no headline cell; no kernel roles | `L ∈ {4, 5, 6}`; headline **L = 5, T = 900 s, linear**; RBF as robustness; 24 reported combinations; the `(1 + #{·})/(B+1)` p-value | §6.1; `signature.py:57,124` |
| 4 | §5.1.2 specified one whole-window signature per window — the construction §6.8.3 measured as **failing** its power gate (0.04 at ρ_w, ρ\* nonexistent) | the τ_s\* = 3 s **sub-path expected signature**: cumsum restarted per sub-window, coordinatewise mean over m sub-paths, whole-window demoted to descriptive echo, with the measured *why* | §5.1 amendment 2026-07-11 |
| 5 | Lead-lag "produces a 2D path" | 4-channel path, column order `(τ_lead, S_lead, τ_lag, S_lag)`, dimension `Σ 4ⁿ` = **1364 at L = 5** | §5.1 step 4 |
| 6 | §3.6: each egg XORs against "an **independent** mask", so inter-egg covariance is "algebraically removed at the hardware" | masks are **deterministic** (PEAR `1010`, Orion `01`, Mindsong 560-bit); cancellation is **marginal/aggregate, not pairwise**; the deterministic-periodic-mask relative-phase route survives, is sign-balanced, aggregate-invisible and **instrumental** | §6.9 correction 2026-07-08 |
| 7 | §3.6's disjunction: a correlational signal is post-XOR **or** non-common-mode | **three** sources — the third being an ordinary common-mode modulation re-expressed through fixed relative mask phases, tested by the §6.9.9 coordinate | §6.9 preamble; §6.9.9 |
| 8 | §7.4 level rule: level-1 share > 60% ⇒ directional, < 40% ⇒ correlational | the **level-2 / level-5** calibrated cuts; level-1 share ≈ 0 for *both* mechanisms under the sub-path construction, so the old rule's directional branch was unreachable and its correlation branch fired for the wrong reason | §7.6, amendment 2026-07-14 |
| 9 | Outcome 12 defined on "the **level-1** (mean) contribution dominant" — **unreachable as written** | top-level (level-5) dominant with level-2 absent, plus the asymmetric-confidence note | §7.6, §7.4 |
| 10 | §8 tree edge `L1 dom.`, and both abbreviation keys | `L5 dom.`, keys reworded to the §7.4 rule | §7.6 |
| 11 | §7.3: "at least three of the **five** Phase 3 tests" (a Test-E fossil — E removed 2026-06-01; only four exist; C and D were **uncountable as written**) | the two-step verdict over three zoned tests {A, B, C} and the binary Test-D gate, with P/Q/Z corroboration classes and the D-fragile cap | §7.2; §7.1 |
| 12 | §7.3 listed "three zones" and gave four — a result with `p ≥ 0.20` and an effect-size CI **excluding** zero fell in no zone | five zones, the fifth being the power/estimation-tension cell, treated as indeterminate for combination | §7.1 (`amendments.md:501`) |
| 13 | Phase 6 injected "**Four** known effects" | five — generator (v), sign-balanced inter-egg correlation, is Outcome 8's only positive-detection control | §6.8, amendment 2026-06-24 |
| 14 | Injection magnitude "ρ spanning ... (≈ 1/3 σ)" — a per-**event** Z read as a per-**second** correlation | the GCP-scale bracket `[ξ₀ = 4.26×10⁻⁵, ρ_w(30, 900 s) = 5.4×10⁻⁴]`, with an explicit erratum: the retired anchor omits `√(T₀/2)` and converts at N = 6, overstating ρ_w by ≈ 123× and ξ₀ by ≈ **1,573×** | §6.8.7, amendment 2026-07-10 |
| 15 | §6.1 software stack made **pySigLib** "primary library" and **sigkernel** "Primary tool for Test A", with iisignature a "baseline for cross-validation of pySigLib outputs" | **iisignature primary**; the GPU/PDE stack supplementary and reported separately; plus the identity-based validation strategy (Chen, shuffle, time-reversal, Brownian) and why cross-library agreement is only a secondary guard | `CLAUDE.md` Library hierarchy and do-not list |
| 16 | Outcome 8 on the retired signature-kernel matrix, "null **or** weak", novelty **unqualified** | `M_b`; "in the null zone (§7.3)"; and three binding qualifications — the §6.9.9 instrumental route runs *before* any novelty claim, the detection-margin caveat, and the 2026-07-18 set-scale finding that the clean O8 window is **absent** | §7.4 Outcome 8; §6.9.9 |
| 17 | Outcome 1 made no direction disclosure | the signed aggregate-shift statistic *S* with its two one-sided p-values is reported whenever the set-level Test A rejects; a deficit-direction rejection is not claimed as confirmation | amendment 2026-07-19 |
| 18 | Python 3.10+ | 3.11+ | floor raised 2026-08-04 |

**Two Tier-1 items pulled forward** (rows 12 and 13). The fifth decision zone and generator (v)
are Tier 1 in the triage, but the Tier-0 fixes depend on them: the new combination rule's **Z**
class references the gap cell, and Outcome 8's correction references its positive-detection
control. Leaving them would have produced text referring to objects the document does not define.

**Companion erratum in `pre_registration.md` §7.4 Outcome 8.** Fixing row 16 surfaced a
contradiction *inside* the binding protocol: §6.7 makes `M_b` the Phase-5 primary matrix and
explains why the signature Gram was retired (its spectrum is pegged by the shared
time-augmentation and drift channels — λ_max ≈ N, PR ≈ 1 for every window — so it cannot see the
spectral structure Outcome 8 is defined by), while §7.4 Outcome 8 still described the primary
rejection as coming from "the pairwise signature-kernel matrix". §6.7 is the test specification
and governs. The clause is corrected with a dated inline erratum. **No protocol change** — two
sections of the same document are brought into agreement, and the §6.8(v) control was already
stated on `M_b`. The remaining "pairwise signature kernel" mentions (§5.1, §7.8-A1, §7.8 lagged
supplementary) are correct as written: the exploratory `D⁽²⁾` arm and the lagged-kernel
supplementary do use signature kernels.

**A correction to the review's own finding.** The reviewing agents reported Outcome 8's
"genuinely novel" claim as *retracted*. It is not — `pre_registration.md` §7.4 uses the same
words. The defect is that the proposal's claim is **unqualified**, where the protocol routes a
base Outcome 8 through the §6.9.9 mask-family coordinate before novelty is asserted. Fixed by
adding the routing, not by deleting the claim. Recorded because a review finding that overstates
its own severity is the kind of thing that propagates if left uncorrected.

**Process change adopted.** The 2026-08-07 Study-2 review established that every amendment
entry's "Sections affected" field must either name the binding proposal explicitly or state that
there is no cascade. **That rule is hereby extended to `proposal_v2.tex`.** The 2026-07-08 failure
above is the argument for it: an entry that names the wrong section is worse than one that names
none, because it records the cascade as discharged. A CI check in `tests/audit/` that fails when
an entry names neither is the natural enforcement and is **not yet built** — recorded as backlog,
not as done.

**Status:** DRAFT — pre-registration not yet OSF-locked; recorded for provenance. The document
**compiles**: `latexmk -pdf` exit 0, 483 KB, braces 701/701, math delimiters even, `\begin`/`\end`
29/29, and exactly one undefined reference — `sec:calibration`, which is a pre-existing Tier-2
item (the proposal has no calibration section at all) and is deliberately out of Tier-0 scope.
`tests/audit/` 67 passed. (Unlike the 2026-08-09 entry, a TeX toolchain is now available in this
environment; `docs/proposal_v2.pdf` is **not** rebuilt here — its internal CreationDate is
2026-06-06, predating both its own commit and the .tex's previous edit, and it should be
regenerated once the remaining tiers land.)

---

## 2026-08-16 (second entry) — the four design decisions D1–D4, and a correction to a widely-cited GCP statistic

**Status of analysis at time of revision:** unchanged — no RNG contact. Pre-registration in DRAFT.

**Origin.** The 2026-08-16 review triage (`docs/proposal_v2_review_2026-08-16.md` §6) isolated the
only four findings that required a decision rather than transcription. All four were put to the
principal investigator and decided. This entry records the decisions and their implementation.

**Sections affected:** `pre_registration.md` §5.1 (Phase-5 inputs erratum), §7.4 (new Outcome 13),
§7.8 (new D4), §12.1 (new — the multiple-comparison ledger defined); `proposal_v2.tex` §2.2, §5.2
(table row and the experimenter-disparity note), §7.2 (new Outcome 13), §7.6 (goal-oriented scope
limit), §8 (two new tree edges, caption enumeration, governance note retired). **No code changes.**

---

### D4 — the May–Spottiswoode experimenter statistic does not test the experimenter hypothesis

This is the substantive finding of the pass, and it runs against the sceptical literature rather
than for it. The proposal cited May & Spottiswoode (2011) for a Nelson-versus-others disparity
"significant at p ≈ 5 × 10⁻⁴". **The citation is faithful** — they report "the *Z* of the
difference was 3.29 (p = 4.97 × 10⁻⁴)". **The statistic is not a test of the stated hypothesis.**

Reconstructed exactly: (Z₁ − Z₂)/√2 = (5.91 − 1.26)/√2 = **3.288**, one-sided p = 5.0 × 10⁻⁴.
That refers the difference of two Stouffer *Z*'s to the null in which **both groups are null**.
Under the null actually at issue — equal *per-event* effect μ in both groups, whatever its value —
the two Stouffer *Z*'s have unequal expectations by construction:

  E[Z₁ − Z₂] = μ(√n₁ − √n₂) = μ(√234 − √66) = **7.17 μ**

so *any* common real effect drives the statistic away from zero through the sample-size imbalance
alone, with no experimenter difference required. The test of equal per-event effect compares
Z₁/√n₁ = 0.386 against Z₂/√n₂ = 0.155 with SE = √(1/n₁ + 1/n₂) = 0.139, giving **z = 1.66,
two-sided p = 0.097** — a factor of ~192 in p, and not significant at conventional thresholds.

*Provenance:* arithmetic done in-session against the source PDF
(`docs/papers/may_spottiswoode_2011_identifying_source_of_psi.pdf`, text extracted with `pypdf`);
the reconstruction reproduces both of M&S's published figures to rounding, which is what
establishes that (Z₁−Z₂)/√2 is the statistic they used.

**Consequence for §5.2, and the decision.** The section previously *asserted* a selection-order
explanation ("The disparity **is** then a selection-order artefact... not a property of the
experimenter"), and the summary table stated it as a verdict. Two problems, both now fixed: the
explanation presupposes a real salience-graded effect, which is the proposition under test, so it
cannot discharge a sceptical objection without circularity; and the disparity it explains is not
established in the first place. §5.2 now states what M&S computed, why it does not bear on the
experimenter hypothesis, gives the correct test, and demotes the selection-order reading to an
explicitly untested hypothesis. The table cell is a description, no longer a verdict.

**The stated reason for declining a salience-ranked test is also replaced.** The old reason — that
any salience metric would "smuggle in an assumption about the effect's mechanism" — is a bar this
project does not hold: the companion GDELT study is precisely a frozen, pre-committed
salience-ranked design. The honest reason is narrower and is now given: adding a ranking axis to a
*confirmatory* protocol after the fact is a new researcher degree of freedom. A frozen salience
axis belongs in a design built around one, and is cross-referenced there.

---

### D1 — the goal-oriented / DAT alternative is declared out of scope

Bancel (2017), the source of the XOR critique this design largely answers, concludes not "no
anomaly" but a **goal-oriented (GO)** effect akin to Decision Augmentation Theory (May,
Spottiswoode & Utts 1995). That is a competing hypothesis, not a selection critique, and the
label-free Phase-4 scan does not address it: under GO the anomaly appears in whatever statistic a
motivated investigator computes, including this study's, so removing analyst latitude in *scoring*
does not remove the analyst. Repository-wide grep confirmed the hypothesis appears **only** as a
description of Bancel's position — in no battery coordinate, named outcome, or scope assumption.

Decided: **disclose as an explicit scope limit** rather than attempt a test. New
`pre_registration.md` §7.8-**D4** and a matching §7.6 passage in the proposal state that **no
outcome of this protocol discriminates the target hypothesis from GO** — Outcome 1's pattern is
predicted by both, and so is a full null, so the design is uninformative against it *in both
directions*. GO is excluded from the §6.9 battery because it fails inclusion criterion (ii), a
physical-causal pathway to RNG hardware; that filter was written for mundane confounds and the
exclusion had never been disclosed as a scope limit. Binding reporting consequence: "survives the
battery" means *survives the mundane-mechanism battery* and must not be written as excluding GO.

Note the superlative this repairs. Outcome 1 previously called its pattern "the strongest possible
independent confirmation of the central claim" — unsupportable when the most-cited alternative in
the literature predicts the same pattern. (That clause was already removed by the first
2026-08-16 entry, for the unrelated direction-disclosure reason; the justification is recorded here.)

---

### D2 — a thirteenth outcome, and the two tree branches that were missing

The §8 tree claimed to exhaust the protocol's structural discriminations. Two reachable patterns
reached no leaf.

1. **Robust rejection with no dominant level.** The Test-B node drew two edges where §7.6 defines
   three; the "neither dominant" case is named in both documents and is *likely*, level 5 being the
   noisiest coordinate. Pure documentation — edge added.
2. **Phase-4 enrichment without a Phase-3 rejection.** Covered by no named outcome, so it routed to
   §7.5 as post-hoc exploratory — while the label-*using* positive (Outcome 1) kept a pre-committed
   interpretation. That inverts the evidential hierarchy the proposal itself asserts, since Phase 4
   is the arm whose positive is argued to be "substantially stronger than the GCP's existing
   evidence".

Decided: **fix both, including naming the outcome.** New **Outcome 13 — label-free enrichment
without supervised rejection**, added to `pre_registration.md` §7.4 first and then to the proposal
and the tree. Its pre-committed reading is that the two arms differ in their comparison sets (Phase
4 unmatched over the whole archive; Phase 3 matched on time-of-day, day-of-week, egg count and
season), so the parsimonious explanation is archive structure the matching removes. The
pre-committed diagnostic is the time-of-day-preserving block bootstrap (§6.6 / §6.8.5): failure to
survive it ⇒ reported as archive-structure-driven, not event-linked; survival ⇒ escalated to a
reported anomaly with the disagreement stated, battery applied, and the §7.8-D4 caveat attached.
The §8 exhaustiveness claim is softened to "the principal structural discriminations... §7.1
governs any pattern it does not draw."

---

### D3 — the multiple-comparison ledger is defined, not deleted

**Correction to the review.** The completeness agent called this a phantom object on the Study-2
"GKG coverage mask" precedent, and the triage recommended deletion. That was wrong, and the
recommendation inverted: the term is used as a live concept in three documents
(`pre_registration.md` §6.7; `preregistration_design_notes.md` twice) and everything consigned to
it is real. What was missing was a **definition** — no document said what the ledger is, what
enters it, or what happens to entries at reporting time.

Decided: **define it in the pre-registration.** New §12.1 states the purpose (disclosure of
multiplicity in one place), what enters (every analysis the document labels exploratory, at the
moment it is so labelled), what is done with entries (reported with uncorrected *p* **and** the
ledger's total entry count; **no entry gates any §7.4 outcome**, which is what makes uncorrected
reporting defensible; no promotion to confirmatory without an amendment; null entries reported too,
since a ledger listing only interesting exploratory findings defeats its purpose), and where it
lives. The proposal's one use now points at the definition.

---

**Cross-reference hygiene, and a correction to the previous entry.** The first 2026-08-16 entry's
"Sections affected" field named §5.1.2 / §5.1.3 / §5.1.6 — numbers that **do not exist**, since
`\titleformat{\subsubsection}` sets an empty number field and the Phase headings are unnumbered.
Corrected in place, with a note, because it is the same defect that entry is about. An audit of the
proposal then found **six broken cross-references introduced by the Tier-0 pass itself**: `\S5.1.7`
(×2, the unnumbered battery subsubsection) and bare `\S9.1`/`\S9.2` (×5), which resolve *inside the
proposal* to §9 *Methods to make Analysis Robust to Skeptics* — a section with no calibration
content — rather than to the pre-registration's calibration sections. All are fixed and every
pre-registration reference in the proposal is now explicitly qualified as one. **Audited to zero
unqualified out-of-document references.** The §8 governance note's instruction to mentally correct
the caption enumeration from {1,4,6,8} is retired, the caption itself now being correct.

**Status:** DRAFT. Compiles — `latexmk` exit 0, braces 750/750, math delimiters even,
`\begin`/`\end` 29/29, one undefined reference (`sec:calibration`, the pre-existing Tier-2 gap).
Outcome counts consistent at thirteen across both documents, zero leftover "twelve".
`tests/audit/` + `test_phi_c_grid.py` 71 passed.

---

## 2026-08-16 (third entry) — `proposal_v2.tex` Tier 1: fifteen substantive corrections

**Status of analysis at time of revision:** unchanged — no RNG contact. Pre-registration in DRAFT.

**Origin.** Tier 1 of `docs/proposal_v2_review_2026-08-16.md` §2 — the substantive-but-not-blocking
band. Three of the fifteen (§2.3 five decision zones, §2.7 the experimenter p-value, §2.14 Test A's
headline cell) were already closed by the Tier-0 and D1–D4 passes; the remaining twelve are here.
As before, every item is transcription from `pre_registration.md` or a code constant. **No code
changes.**

**Sections affected:** `proposal_v2.tex` §3.2, §3.3, §3.5, §4, §5.1 (*Phase 4*, *Phase 5*,
*Phase 6*, *Alternative-Mechanism Battery*), §6.2, §7.2 (Outcomes 1, 2, 3, 6, 7), §7.4, §7.5, §7.6.
No `pre_registration.md` change. **No Study-2 cascade.**

| # | Was | Now | Authority |
|---|-----|-----|-----------|
| 2.1 | Phase 5's primary object was the retired pairwise **signature-kernel Gram**; §3.5 promised to report "the matrix diagonal, the individual-egg variances" from it | the **per-second cross-egg correlation matrix M_b**, with the retirement reason stated (the raw kernel responds more to per-egg *magnitude* than to inter-egg correlation — the Outcome-1-vs-6 confusion Phase 5 exists to resolve — and even the cosine-normalised level-1 kernel has a spectrum pegged at λ_max ≈ N, PR ≈ 1, blinding Outcome 8). §3.5's diagonal promise corrected: `M_b`'s diagonal is identically 1, so per-egg variances are read from the variance series, not the matrix | §6.7 |
| 2.2 | §3.2 asserted the signature kernel "can distinguish between any two distinct probability distributions on path space" | scoped: path space is not locally compact and Chevyrev & Oberhauser introduce the tensor normalisation Λ precisely to obtain this for the *robust* signature; the locked statistic is truncated at finite L, so separation holds asymptotically in L | §7.8-D1; C&O 2022 §1.1 |
| 2.4 | §6.2 priced a Goursat-PDE kernel on 1-minute-downsampled paths, "48–96 GPU-hours on an A100", "well within reach of a single GPU workstation" | rewritten for the method actually locked: no PDE, no path-level Gram; bulk truncated-signature computation dominates and the sub-path construction raises the signature count by **~300×** at the headline T; the 1-minute downsampling would have discarded exactly the structure τ_s exists to capture; and the single-workstation target is **retired** — compute is bounded only by the institutional allocation | §5.1, §6.1; compute-model amendment 2026-07-22 |
| 2.5 | §4 pointed at `noosphere.princeton.edu` and asserted the archive "is publicly available" | the live host, plus a stated **access status**: hosting failed 2026-04-03, the data CGI has returned 404 since 2026-05-06 and still did on 2026-08-01. Turned from a defect into what it actually is — the protocol was fixed while the outcome data was *inaccessible*, a stronger blinding condition than pre-registration alone provides | `freeze_provenance.md` §2 |
| 2.6 | Phase 4 "is immune to **every** form of event-selection bias" | narrowed to *window-* and *statistic-*selection bias, with the limit named: the enrichment statistic takes the curated registry as ground truth, so the scan **inherits, and cannot audit, the registry's curation history** | §7.8-D3(ii) |
| 2.8 | "relative share of level n" treated as a percentage | the estimator **is** unbiased (the review's doubt was misplaced — `mmd/statistic.py` confirms), and that is exactly why a share is not confined to [0, 1]: unbiased for a non-negative quantity, it can go negative. Shares are read only conditional on a clean rejection; negative level estimates are reported, not clipped or renormalised | `mmd/statistic.py:1–18` |
| 2.9 | battery had **four** primary tests | **five** — the mask-family-resolved pairwise coordinate is primary and Outcome-8-scoped, and is the *only* coordinate that can attribute a base Outcome 8, the other four stratifying the aggregate that Outcome 8 is defined by being invisible to | §6.9.9 |
| 2.10 | Test B's family-wise control stated **backwards** — Bonferroni primary, max-statistic as a contingency | max-statistic permutation is the **locked default**; the level statistics are correlated by construction, which is precisely where the max-statistic gains power over Bonferroni ~~Bonferroni's independence assumption never held~~ *(rationale corrected 2026-09-01: Bonferroni has no independence assumption — it follows from the union bound and is valid under arbitrary dependence. The correct argument is power, not validity.)* | §6.2 |
| 2.11 | mundane-mechanism attribution cited "Outcomes 10 or 11" | Outcomes 9 or 10 | §7.4 |
| 2.12 | Outcome 1 keyed to "p < 0.01 under multiple window sizes **and kernel scalings**"; Outcome 3 defined by a p-band; Outcomes 6/7 gated by vague "spuriousness / stratification diagnostics" that §5.1 *Phase 6* did not actually contain | O1 keyed to the §7.3 clean-rejection zone (p **and** effect size), with the note that only **one** c is selected and locked so "across kernel scalings" is not available as a criterion; O3 re-based on the structural route (a fragile Test D **caps** any rejection, however clean); O6/O7 keyed to the mechanical **genuineness gate** — pre-named ≤10% subsets, calibrated floor — plus O7's second route via the device-family coordinate. **The gate is now actually specified in Phase 6**, where the text had claimed it was | §7.4, §6.8.6, §7.7 |
| 2.13 | §7.6 listed **four** scope assumptions; Outcome 2 concluded a full null "would strongly support the sceptical view" | the four are labelled the principal *signal-shape* assumptions, against **fourteen** numbered items in §7.8 (A1–A7, B1, C1–C2, D1–D4). Outcome 2's inference is bounded as the protocol bounds it: evidence against a *window-concentrated* effect, close to uninformative against a uniform-field reading, and **weaker** against an effect carried by a minority of events — measured, since the permutation null's spread grows faster than the statistic as the carrying fraction falls | §7.8-A4, §7.8-A7 |
| 2.15 | "exact finite-sample Type-I error control at any α"; "consistent against any fixed alternative" | Type-I is *bounded*, the test super-uniform, exact only when α(B+1) ∈ ℤ — at B = 10,000, α = 0.005 it is conservative; and exchangeability is itself not fully met (era/epoch). Consistency restated for the truncated, sub-path-averaged statistic, blind by construction to lags in (τ_s, T] | §7.8-D2, §7.8-A5 |

**A review finding that did not survive contact (2.8).** The math reviewer flagged Test A's
"unbiased sig-MMD²" as suspect, by analogy with Study 2, whose proposal was corrected to disclose a
*biased* V-statistic. Study 1 is not Study 2 here: `src/gcpsig/mmd/statistic.py` implements and
documents the unbiased quadratic-time estimator, and `pre_registration.md` §6.1 specifies it. The
word was right. What the finding *did* surface correctly is the consequence — an unbiased estimator
of a non-negative quantity can return negative values, which makes a per-level percentage share
ill-posed — and that is what has been written in.

**Exposure P2 closed.** The review's Part 5 listed "report the Phase-5 matrix diagonal / individual-
egg variances" as a proposal-only commitment now *unimplementable*, `M_b` having a unit diagonal.
Resolved in §3.5 by naming the right source for the per-egg variances rather than dropping the
commitment: both terms of the variance decomposition are still verified, from two objects instead
of one.

**Status:** DRAFT. Compiles — `latexmk` exit 0, braces 814/814, math delimiters even,
`\begin`/`\end` 29/29, one undefined reference (`sec:calibration`, the Tier-2 gap, unchanged).
Cross-reference audit: **zero** unqualified out-of-document references. `tests/audit/` 67 passed.
Remaining from the review: Tier 2 (14 completeness transcriptions, of which `sec:calibration` is
the largest) and Tier 3 (errata).

---

## 2026-08-16 (fourth entry) — `proposal_v2.tex` Tier 2: fourteen completeness transcriptions, and the calibration section that was never written

**Status of analysis at time of revision:** unchanged — no RNG contact. Pre-registration in DRAFT.

**Origin.** Tier 2 of `docs/proposal_v2_review_2026-08-16.md` §3 — the band where the proposal was
not *wrong* but not *executable*: procedures named without the detail needed to perform them. Every
item's answer already existed in `pre_registration.md` or a code constant, so this is transcription
throughout. **No code changes. No Study-2 cascade.**

**Sections affected:** `proposal_v2.tex` §4, §5.1 (*Overview*, *Phase 1*, *Phase 2*, *Phase 3*,
*Phase 4*), **§5.3 (new)**, §7.3, §7.5, §9. No `pre_registration.md` change.

**The largest gap: there was no calibration section.** `\ref{sec:calibration}` had been dangling —
§7.5 opened *"The calibration studies in Section~\ref{sec:calibration} will verify this before any
main-set analysis is run"*, rendering as "Section ??", and the whole of pre-reg §9 had no
counterpart anywhere in the proposal. So the document's contingency framework was conditioned on
calibrations it never described, and every threshold the decision rules depend on — the φ-scaling
selection, the effect-size floor, the block length, the battery power gates — appeared as bare
references to values fixed elsewhere. New **§5.3** transcribes all four, including the two-pass
φ-selection with its two-standard-error tie rule and the smallest-*c* tie-break, the event-set-level
derivation of the effect-size threshold, the ACF-based block length, and the battery's 80%-power
demotion rule. *Placement note:* added as §5.3 rather than as a new top-level section, deliberately
— a new §7 would have renumbered §7.x through §9, breaking roughly fifteen cross-references
corrected earlier the same day.

| # | Was | Now | Authority |
|---|-----|-----|-----------|
| 3.1 | tuning/main set used five times as defined objects, never defined; only the replication set named | the locked three-way split as a table (Tuning 1998-08-01–1999-12-31 / Main 2000–2014 / Replication 2015), immutable, tuning never merged — plus the three-point asymmetry disclosure, including that where 2015's active-egg count falls below ten the genuineness gate's egg axis is inoperative **by construction** and must be reported as such rather than as survived | §4.3 |
| 3.2 | `\ref{sec:calibration}` dangling; no calibration content at all | new §5.3, as above | §9 |
| 3.3 | Phases 1, 2 and 3 had no gate and no failure branch, though §7.5 asserts the contingency framework is complete | Phase 1: reproduce Z = 7.31 within rounding tolerance, failure ⇒ **Phase 1 hold** + amendment. Phase 2: Brownian references (level-1 expectation 0, level-2 diagonal T/2, Lévy area per Yor) **and** the Chen, shuffle and time-reversal identities. Phase 3: a new §7.5 contingency, and the only one with **no exploratory fallback** — Test A is the primary and every rejection verdict requires it, so an uncalibrated Test A halts the protocol rather than being demoted | `CLAUDE.md` phase table; §11; §6.8 |
| 3.4 | baseline matching named four criteria, gave no tolerance, count or failure rule | ±1 h, same day-of-week, ±2 eggs, ±45 days; **ten** baselines per event; fewer ⇒ sensitivity stratum; **zero** ⇒ event excluded from the headline contrast rather than matched on a relaxed criterion | §4.5 |
| 3.5 | Phase 4's scan parameters all absent; null left as "a hypergeometric **or** bootstrap test" | T = 900 s, stride 300 s, the *same* sub-path feature as the supervised tests, k = 50 with a 10% holdout variance norm; enrichment at top k = 500 against a **block bootstrap** (B = 10,000) — not a hypergeometric, which would assume an independence the score series lacks — with the time-of-day-preserving variant where diurnality is found, and conjunctive criteria (p < 0.01 **and** precision ≥ 10× base rate) | §6.6 |
| 3.6 | Test C had no p-value and no effect floor, so could not be zoned; Test D produced a curve and no verdict | Test C gains its label-permutation p (B = 10,000) and an AUC floor at the 80%-power injection; Test D gains the binary rule — robust iff the p-value stays in the **same decision zone** across all twelve perturbations — and is stated as a gate, not a counted test | §6.3, §6.4 |
| 3.7 | event-window definition, override table and T-window placement all absent | registry values with **no modification**; the schema-versioned, commit-pinned override table for unparseable registry HTML (parse repair only); T-windows centred on the registered midpoint | §5.2, §5.3 |
| 3.8 | egg roster characterised only as a count | roster drift stated as a design constraint — count and identity both vary with calendar time, matching fixes the count but not identity or era, hence the disclosed cross-era exchangeability limitation; active-egg-count sensitivity strata given | §4.1, §4.5 |
| 3.9 | Phase 1 said **remove** out-of-bound trials | **flag but retain**, per GCP convention, with exclusion as a sensitivity variant — the proposal contradicted both the protocol and its own §4 table | §4.2 |
| 3.10 | replication rule covered four of the five possible main verdicts | all five, including the **fragile signal** case it omitted — which occupies 23 of the 128 combination cells. Test-D fragility is a property of the *main* analysis's window robustness, which the replication set does not bear on, so a replication clean null is reported as a disconfirming companion, not a reclassification | §7.3 |
| 3.11 | "event labels will be withheld from the analyst" during path construction, signature computation and the scan | the two limits stated: **Phase 3 is not blinded** (it uses labels by construction), and the structural guard inspects the *static* import graph, making it an **accident guard, not an adversarial sandbox**. What carries the weight is the access record, not the guard | §3.2 |
| 3.12 | "all code, intermediate results... will be released", enumerating nothing; §9 cited as home of the honest-reporting commitment, which it did not contain | the deliverable enumerated item by item (including the per-event Stouffer-Z comparison table and the full multiple-comparison ledger), plus an explicit honest-reporting bullet — "inconclusive" is a valid outcome, a null keeps its scope bounds, and where a result is fragile the fragility *is* the finding | `CLAUDE.md` project values; §12.1 |
| 3.13 | §5.1's overview called Phases 3–5 "supervised two-sample testing, level decomposition, and unsupervised anomaly scanning" — two Phase-3 tests and Phase 4, with **Phase 5 dropped entirely** | the three phases named correctly, plus the gate-or-amend rule stated up front | self-evident |
| 3.14 | robustness analyses scattered, never assembled | the five-item robustness set reported as standard: depth {4,5,6}, Test D's full curve, both kernels, out-of-bound retained/excluded, and active-egg-count strata | §8 |

**Exposure P1 closed.** The review's Part 5 flagged the per-event side-by-side Stouffer-Z table as a
proposal-only commitment, unmirrored anywhere — "the first thing a sceptic will ask for". It is now
an enumerated deliverable in §9 rather than a promise made once in passing.

**Status:** DRAFT. The document now compiles with **zero undefined references** — `latexmk` exit 0,
labels and refs matching exactly at four each, braces 924/924, math delimiters even,
`\begin`/`\end` 32/32. `tests/audit/` 67 passed. Remaining from the review: **Tier 3 errata only.**
`docs/proposal_v2.pdf` is still not rebuilt (internal CreationDate 2026-06-06) and should be
regenerated once Tier 3 lands.

---

## 2026-08-16 (fifth entry) — `proposal_v2.tex` Tier 3 errata, and the PDF rebuilt from committed source

**Status of analysis at time of revision:** unchanged — no RNG contact. Pre-registration in DRAFT.

**Origin.** Tier 3 of `docs/proposal_v2_review_2026-08-16.md` §4 — the errata band. Three of the
listed items had already been absorbed (the Python floor in Tier 0; Outcomes 1 and 3's threshold
contradictions in Tier 1), leaving the corrections below. **No code changes. No Study-2 cascade.**

**Sections affected:** `proposal_v2.tex` §2.1, §3.1, §3.3, §3.5, §4, §5.1 (*Phase 2*, *Phase 4*),
Key References; and `docs/proposal_v2.pdf` (rebuilt). No `pre_registration.md` change.

| # | Was | Now | Basis |
|---|-----|-----|-------|
| 1 | Alden et al. (2025) attributed to "Alden, Z., **Cass, T., & Salvi, C.**" | **Alden, Horvath & Issa** | The only wrong instance in the repository — all six code modules and `phase3_diagnostics.md` were already correct. The likely origin is visible two entries below it in the same bibliography: Cass and Salvi *are* genuine coauthors of Salvi et al. (2021), the adjacent signature-kernel paper. |
| 2 | "Nelson, R. (**2015**) … *JSE* **29(2)**" for *Coherent Consciousness and Reduced Randomness: Correlations on September 11, 2001* | **Nelson, R. D. (2002), *JSE* 16(4), 549–570** | Web-verified. Wrong by thirteen years on a paper analysing September 2001 — and the erroneous 2015 would place it after the archive period it analyses. |
| 3 | "$\sim$550 billion bits across all eggs over 17 years" | $\sim$4 × 10¹², with the derivation shown | Contradicted the document's own numbers: 5.6 M trials/day × 200 bits × 17 y is ~7 × 10¹² at 2015 network size, ~4 × 10¹² integrated over growth from 4 eggs. The stated figure was low by roughly an order of magnitude. |
| 4 | **Six** bibliography entries never cited in the body | all cited where they belong: **Gretton et al. (2012)** at the MMD definition (the canonical MMD reference, previously absent from a proposal whose primary test is an MMD), **Lyons (1998)** and **Chevyrev & Kormilitzin (2016)** in the signature preliminaries, **Cochrane et al. (2021)** alongside Shao for the SigMahaKNN lineage, and **Nelson et al. (2002)** / **Nelson (2002)** where the GCP's own published results are described | audit now returns zero uncited |
| 5 | truncation depth written as $N$ in the level-decomposition equation and Test B, and as $L$ everywhere else — while $N$ also denotes the active-egg count | $L$ throughout, with $N$ explicitly reserved for the egg count | self-consistency |
| 6 | the Alden GARCH result cited as "cut Type II error from >90% to 0%" without its scaling | the scaling is stated: **$c = 5.5$** — verified from the source PDF ("*When a scaling of 5.5 was applied, the probability of a Type 2 error occurring dropped to 0.0%*"). It lies **outside this study's grid**, nearly twice its upper endpoint, and points the *opposite* way from the $c = 0.5$ our own calibration selected. The citation now says what it does and does not transfer | `docs/papers/alden_2025_phi_signature_mmd.pdf` §4.2, Fig. 7 |
| 7 | Phase 4's reason for skipping φ-scaling given as Mahalanobis invariance, stated as **exact**, with the assumption-free rationale second | the two reasons in the order the implementation gives them: **first** keeping the unblinding boundary clean (routing a Phase-3 tuning hyperparameter through the Phase-4 variance norm would couple structural blinding to another test's power); **second, and explicitly weaker**, the invariance — which holds in the *asymptotic, full-rank limit*, while the truncated SVD interacts with scaling in finite samples | `src/gcpsig/anomaly/variance_norm.py:26–41`, which says exactly this and ranks the arguments in this order |
| 8 | "Per-egg paths (for Phase 5 only)" described as the input to pairwise signature kernels | the two objects Phase 5 actually consumes, matching the `pre_registration.md` §5.1 erratum made earlier today: the de-meaned per-second z-increments for the primary $M_b$, and the per-egg paths for the exploratory and lagged-kernel arms | §5.1, §6.7 |

**Left to the author, and since resolved.** The title page read `[Author Name]` and `April 2026`.
Both were left alone here rather than guessed at: putting a name on a research proposal, and dating
it, are declarations rather than errata, and neither affects the science. Flagged so the omission
would not be overlooked at submission. *Resolved the same day:* the author set the byline to
**Prayas Rautray** and kept `April 2026` as the version date. The PDF below was rebuilt again after
that change, so the committed artifact carries it.

**`docs/proposal_v2.pdf` rebuilt.** The committed PDF had internal `CreationDate` **2026-06-06** —
older than its own commit (2026-06-12) and older than the `.tex`'s previous edit (2026-07-14), so
it was missing two generations of source changes plus every protocol change since. It is now
regenerated from the committed source with `latexmk -pdf` in-repo: 33 pages, 528 KB, `CreationDate`
2026-08-16, byte-identical to the build output. The committed PDF is reproducible from the
committed `.tex` again, which it demonstrably was not before.

**Status of the review as a whole: COMPLETE.** All four tiers and all four decisions are closed —
47 distinct defects from 113 raw findings, plus the 4 decisions and the proposal-only exposures P1
and P2. The document compiles with **zero undefined references**, labels and refs matching exactly
at four each, braces 936/936, math delimiters even, `\begin`/`\end` 32/32; `tests/audit/` 67 passed.
Remaining open, and recorded as backlog rather than done: the CI check in `tests/audit/` that would
fail an amendment entry naming neither the binding proposal nor "no cascade" (first entry, §5.3).

---

## 2026-08-16 (sixth entry) — the cascade rule gains its CI gate

**Status of analysis at time of revision:** unchanged — no RNG contact. Pre-registration in DRAFT.

**Sections affected:** none. This is tooling, not protocol: no change to `proposal_v2.tex`,
`proposal_study2.tex` or `pre_registration.md`, and **no cascade** in either direction.

**What this closes.** The first entry of 2026-08-16 adopted the rule that every amendment's
"Sections affected" field must name the binding proposal or state that there is no cascade, and
recorded the CI enforcement as *"backlog, not as done"*. It is now built:
`src/gcpsig/audit/amendments.py`, gated by `tests/audit/test_amendment_cascade.py`.

**What it checks, in the order the failures actually occurred.**

1. **Disclosure** — the field names a binding proposal, or the entry states no cascade. This
   catches silence: an entry that leaves a reader unable to tell whether the cascade was
   considered and dismissed, or forgotten.
2. **Section validity** — every `§N.M` the entry attributes to `proposal_v2.tex` is a section
   that exists there. Attribution is per-document, so a field spanning `pre_registration.md`
   *and* the proposal does not charge one document's sections to the other. This catches the
   error the Tier-0 entry made earlier today: `§5.1.2`/`§5.1.3`/`§5.1.6`, which are unnumbered
   subsubsections.
3. **Quote localisation** — when an entry quotes the proposal and names the section the quote is
   in, the quote must actually be in that section, compared after normalising away LaTeX,
   punctuation, case and spacing so a human-written quote can be matched against LaTeX source.

**Check 3 is the one aimed at the 2026-07-08 failure, and checks 1–2 would not have caught it.**
That entry cited `proposal_v2.tex §8` — and **§8 exists**. A gate that validated only disclosure
and section numbers would have passed it without complaint. What was wrong was the pairing of a
real section with text living in §7.3, and only comparing the quote against the section's contents
detects that. The gate now reports exactly that: *"attributes the quote … to §8, but that section
does not contain it; it is in §7.3."*

**Verified by mutation, not by assertion.** Four failures were reintroduced into a copy of the log
and all four were caught: a stripped field, a non-existent section number, a quote attributed to
the wrong section (the 2026-07-08 shape), and an entry naming no proposal. The test file carries
the same four as power tests, each paired with the near-miss that must *not* trip it — a gate that
cannot demonstrate it catches its target is decoration.

**The grandfather list, and why it is a list.** Thirty entries predate the rule and are exempt,
pinned by exact heading in `GRANDFATHERED`. A date cutoff was rejected deliberately: it would
silently exempt any future entry carrying an old date, whereas an explicit list only ever shrinks.
Two guards keep the exemption honest — every pinned heading must still exist in the log (a stale
exemption fails), and nothing dated 2026-08-16 or later may appear in it. A third asserts that at
least five entries are actually under the rule, so the gate cannot pass by exempting everything.
Editing a grandfathered entry's heading removes its exemption, which is intended: a rewritten entry
is a new claim.

**Limits, stated.** The gate checks disclosure and reference validity, not correctness — it cannot
tell whether a propagation was done *well*, only that the entry points at a real place. Numeric
section checking covers `proposal_v2.tex` only, since `proposal_study2.tex` is referenced by label
rather than by number. This is the same asymmetry `gcpsig.audit.commitments` takes: fail on broken
claims, never on honest absence.

**Status:** `ruff` clean, `mypy --strict` reports no errors in either new file, `tests/audit/`
86 passed (was 67). Four pre-existing `mypy` errors in `tests/audit/test_frozen_artifacts.py` and
`tests/controls/runners/test_uniformity.py` are untouched and predate this work — verified by
re-running the check with the new files removed.

---

## 2026-08-19 — §5.1 sub-path construction: the cumulative sum restarts at the sub-window's *first value*, so one increment per sub-window is discarded and the τ_s\* = 3 rationale does not hold

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Surfaced while measuring whether the route-(c) construction would make a better
Phase-5 primary than M_b (`docs/phase5_diagnostics.md` 2026-08-19); the Phase-5 question is
answered "no" there and is independent of this entry. Basis: three synthetic measurements
recorded in `docs/phase6_diagnostics.md` (2026-08-19), harness
`scripts/study1_subpath_origin_defect.py`.

**Sections affected:** `pre_registration.md` §5.1 (the construction sentence and the τ_s\*
rationale), §7.8-A5 (the disclosed blind band, off by one), §7.8-D3 exposure (d) (which offers the
internal minimal-geometry argument for the headline sub-path scale as a mitigation for the
risk that the Bancel blocking localisation is artifactual — that mitigation rests on the
same false property and is weakened until the fix lands). **Cascade — `proposal_v2.tex` §5.1**: the same specification is stated there, and
`proposal_v2.tex` §5.1: "three increments, the minimal nontrivial temporal geometry" is the same
rationale. **Discharged 2026-08-24 (second entry)** — until then every binding document still
carried the pre-amendment wording; §5.1 now reads "the cumulative sum restarted at each
sub-window's" own origin, and the A5 blind band is closed at τ_s in both documents (that band
is `pre_registration.md` §7.8-A5; `proposal_v2.tex` states it in prose at §3.3 and §5.1, both
corrected).
**Cascade — `proposal_study2.tex`**: `sec:pipeline-sig` and `app:sig` carry the same construction
("with the cumulative sum *restarted* at each sub-window boundary"); Study 2 reuses the identical
function and inherits the defect, but carries **no** lag-1/lag-2 rationale of its own, so only the
construction sentence cascades there. Also: `docs/preregistration_design_notes.md` item 6 (the
τ_s\*-selection discipline argument, which rests on the same rationale);
`gcpsig.paths.features` module and constant docstrings.

**Measurements affected:** *(added 2026-08-27, when the measurement-cascade rule was adopted;
see the correction below — this entry is the incident that rule exists for.)*
`docs/phase6_diagnostics.md` 2026-08-19 — **basis**, the three synthetic measurements this
entry rests on; note its lag-1/lag-2/lag-3 table draws its null from `BinomialNullGenerator`
against a Gaussian-MA alternative, disclosed 2026-08-27 in
`scripts/study1_subpath_origin_defect.py` and load-bearing only for the arm-to-arm contrast at
a common null.
`docs/phase5_diagnostics.md` 2026-08-19 — **unmeasured**. Route (c) *is* the construction this
entry amends, so the Phase-5 comparison ran on the pre-amendment lift; its harness froze a copy
rather than importing it, which is why nothing broke. The supportable claim narrows to
"pre-amendment route (c) is not better than M_b".
`docs/phase6_diagnostics.md` 2026-07-29 — **unmeasured**, the window-heterogeneity sweep. Re-run
2026-08-25 (third entry) it no longer reproduces its "every MMD² came out positive"; that re-run
is not like-for-like (the f grid changed too), so it refutes nothing and confirms nothing.

> **Correction (2026-08-27).** The status paragraph above says of the Phase-5 measurement that
> "the Phase-5 question is answered 'no' there and **is independent of this entry**". That is
> **false**, and it is the sharpest instance of the failure this log now gates for. The route-(c)
> arm of that comparison is the amended construction; the measurement is downstream of this
> entry, not independent of it. The claim was not a slip of scope — it *booked the question as
> not-needing-work*, which is what stops anyone looking again, exactly as the 2026-07-08 entry's
> false discharge did for the document cascade. It stood six days, and was found by the
> `scripts/` review round rather than by any gate. See the 2026-08-27 entry.

**The defect (measured).** `subpath_expected_signature` builds each sub-path as
`lead_lag(time_augment(cumulative_sum(segment), T=tau))`, and `cumulative_sum` is `np.cumsum`,
which starts at the segment's **first value**. The sub-path is therefore
`[z₁, z₁+z₂, …, z₁+⋯+z_τ]` — τ points, **τ − 1 increments** — and a signature is
translation-invariant, so the sub-window's first second sets an origin the signature immediately
discards. It contributes nothing at any level:

| τ_s | m | increments | seconds inert | ‖Δfeature‖ when every sub-window's 1st second is perturbed by +5 |
|---|---|---|---|---|
| 2 | 450 | 1 | 50.0% | 3.3×10⁻¹⁶ (fixed: 3.8×10²) |
| **3** | **300** | **2** | **33.3%** | **2.8×10⁻¹⁶** (fixed: 4.0×10²) |
| 5 | 180 | 4 | 20.0% | 3.6×10⁻¹⁵ (fixed: 4.5×10²) |
| 15 | 60 | 14 | 6.7% | 2.8×10⁻¹⁴ (fixed: 1.4×10³) |
| 60 | 15 | 59 | 1.7% | 8.0×10⁻¹³ (fixed: 8.5×10³) |

This is exact invariance, not attenuation.

**What it falsifies.** A sub-path with *k* increments carries lags 1…*k*−1. At τ_s\* = 3 the
implementation has k = 2, so it carries **lag 1 only**. The rationale for choosing τ_s\* = 3 —
stated in `pre_registration.md` §5.1, `proposal_v2.tex` §5.1, the 2026-07-11 amendment,
`preregistration_design_notes.md` item 6 and `gcpsig.paths.features` — is that τ_s\* = 3 is
"the smallest scale whose sub-paths carry both lag-1 and lag-2 dependence — three increments,
the minimal nontrivial temporal geometry". **The construction does not have that property.**
Measured on MA processes with autocorrelation at exactly one lag (θ = 0.30, N = 30, T = 900,
400 windows/group, B = 2,000, linear-kernel two-sample MMD on the §5.1 feature):

| process | current (k = 2) | fixed (k = 3) |
|---|---|---|
| lag-1 only (control) | p = 0.0005 | p = 0.0005 |
| **lag-2 only** | **p = 0.7901** | **p = 0.0005** |
| lag-3 only | p = 0.7421 | p = 0.6842 |

Both constructions see lag 1, so this is not a general power deficit: the failure is specific to
the claimed lag-2 reach, and the one-line fix recovers it at the p-floor.

**§7.8-A5 is off by one, before and after the fix.** It discloses blindness "to dependence at
lags in (τ_s, T]", which at τ_s = 3 claims lag 3 is covered. The lag-3 row above shows it is not,
under *either* construction. The true band is **[τ_s − 1, T] as implemented** and **[τ_s, T] once
fixed** — a k-increment sub-path is blind at lag k, not merely above it.

**The change (§5.1).** *Original:* "cumulative sum **restarted per sub-window**", implemented as
`cumulative_sum(segment)`. *Amended:* the cumulative sum is restarted **at the origin** — the
sub-path is `[0, z₁, z₁+z₂, …, z₁+⋯+z_τ]`, τ + 1 points and **τ increments**, with the
time augmentation over the sub-window running 0 → 1 inclusive rather than 0 → (τ−1)/τ. Every
second of the window then enters the feature, and τ_s\* = 3 acquires the lag-1-and-lag-2 geometry
its rationale claims. Dimension, depth, kernel, φ-scaling, permutation units and B are unchanged.
One implementation changes (`gcpsig.paths.features.subpath_expected_signature`); every consumer
routes through it — `stack_window_features`, the Phase-4 scan, `genuineness_control`,
`xor_ablation`, `era_uniformity`, `event_set_calibration`, and Study 2's
`ArchiveSubpathSignatureProvider`.

> **Correction (2026-08-24, second entry).** The sentence above is **false**. Three further
> implementations of the same §5.1 lift existed — `Window.network_path`, `Window.per_egg_paths`
> and `power_sweep._synthetic_network_path` — and none of them routed through
> `subpath_expected_signature`, so none received this fix. They stayed pre-amendment for five
> days through a green suite. See the 2026-08-24 (second entry) for the measurements and the
> collapse of all four onto one shared `paths.transforms.lift_to_path`.

**§7.8-A5 restated.** Blind by construction to dependence at lags in **[τ_s, T]**, τ_s\* = 3
carrying lags 1 and 2. The τ_s = 15 robustness rung carries lags 1–14.

**Reason.** A rationale that is false of the code is the defect class this log exists to catch,
and it has a track record here (`docs/test_provenance_audit.md` §5). Three binding documents
assert a temporal reach the construction demonstrably lacks; the disclosure of what it *cannot*
see is simultaneously too generous. Correcting the documents alone was considered and rejected:
it would leave a third of every window inert at the headline τ_s for no methodological reason,
and would keep τ_s\* = 3 justified by a property only τ_s = 4 would have under the current code.
Decisively, **the fix makes the existing rationale true without changing the existing choice**:
under the origin-started construction τ_s = 2 gives two increments (lag 1 only) and τ_s = 3 gives
three (lags 1 and 2), so τ_s\* = 3 is exactly "the smallest scale whose sub-paths carry both
lag-1 and lag-2 dependence" as pre-registered. Re-documenting instead would have forced either a
weaker re-justification of τ_s\* = 3 or a move of the headline to τ_s = 4 — a change to a locked
constant, which is the more invasive of the two routes. Made pre-lock, from synthetic measurement
only, before any real-archive analysis exists to be biased by it. **No new latitude:** τ_s\* = 3 and the τ_s = 15 rung are unchanged; this fixes the
construction at those scales rather than reopening their selection.

**Measured cost and benefit.** Set-level Test-A power at the anchor, both arms run on
**identical draws** through the production event-set machinery (N = 30, T = 900, M = 450 events,
10:1 baselines, τ_s = 3, L = 5, B = 2,000, n = 50 replicates/cell):

| ρ | construction | c = 0.25 | c = 0.5 | c = 1.0 |
|---|---|---|---|---|
| ρ_w | current (k = 2) | 0.520 | 0.920 | 0.900 |
| ρ_w | origin-started (k = 3) | 0.720 | 0.920 | 0.900 |
| 0 (Type I) | current (k = 2) | 0.020 | 0.040 | 0.080 |
| 0 (Type I) | origin-started (k = 3) | 0.060 | 0.040 | 0.040 |

Type-I is clean on both arms (0.02–0.08 against a nominal 0.05; n = 50 gives SE ≈ 0.031, so
every cell sits within ~1σ). **At the locked c = 0.5 the anchor power is unchanged**, which the
algebra predicts: for a pure
variance effect the level-2 diagonal SNR is δ·√(m/2), independent of how many increments each
sub-path carries, so recovering the discarded second does not sharpen the netvar image. The gain
sits at c = 0.25. **That power-neutrality is what makes the change safe to adopt pre-lock** — it
cannot be a post-hoc power grab, because it does not move the headline. The justification is that
the stated scope is false, not that the numbers improve.

**Consequential re-run.** The §9 sequence re-runs under the amended construction — the bracket
power curve, ρ\*, the §9.1 c-selection, the §9.2 threshold and level-share distributions, and the
§6.8.4 re-verification. On the evidence above that re-run is expected to be **confirmatory at the
locked c** rather than corrective: this measurement reproduces the recorded route-(c) figures
(0.88 at c = 1, 0.96 at c = 0.5) within sampling error and finds the fix power-neutral there.
Two earlier results were also measured under the defective construction and should be re-checked,
though neither is expected to move: the §7.8-A6 τ_s = 15 pooled near-null (the defect costs 6.7%
of the data at that rung, against 33.3% at the headline) and the §7.8-A5 AR arm (an AR(1) couples
short and long lags, so its signal survives inside two increments).

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The code change and the §9 re-run
follow as separate commits; no analysis is run on the real archive.

---

## 2026-08-21 — §5 out-of-bound trials: the pre-registration was wrong, the code was right

**Status of analysis at time of amendment:** none on the real archive, which has been unreachable since 2026-05-06; synthetic data only. *(Field added 2026-10-08, third entry: §13 requires it, and this entry had none.)*

**What changed.** `pre_registration.md` §5 read *"Out-of-bound trials (trial sum > 145 or
< 55) are flagged but retained, per GCP convention."* It now reads **≥ 145 or ≤ 55**, with
the source quoted and the project's one genuine departure from GCP named separately.

**Why.** The mutation audit (`docs/test_provenance_audit.md` §3.3) flagged a contradiction
between the pre-registration's strict inequality and `clean.py:406`'s non-strict one, and
noted that `phase1_acquisition_spec.md` §6.1 owes an amendment entry either way. The
obvious remedy — change the code to match the binding document — would have introduced a
defect. Checked against the source instead:

> "All trialsums that deviate by 45 or more from the theoretical mean of 100 are removed
> and replaced by nulls." — `global-mind.org/gcpdata.html`

"Deviate by 45 **or more**" is `|sum − 100| ≥ 45`, i.e. `sum ≥ 145 or sum ≤ 55`. That is
exactly `clean.py:406`. `phase1_acquisition_spec.md` §6.1's claim to use "the GCP
procedure's exact rule" is correct and is now verified rather than asserted; the
pre-registration's paraphrase was the error, and *"per GCP convention"* was attached to a
comparison GCP does not use.

**A second inaccuracy in the same sentence, now separated out.** GCP *removes* out-of-bound
trials and replaces them with nulls. This project *retains* them, flags them, and reports
the exclusion as a §8 sensitivity analysis. That is a defensible and arguably better
choice — an invisible pre-processing step becomes a reported robustness check — but it is
a departure from GCP, not an instance of it. The old wording claimed GCP's authority for
both the bound and the handling; it was entitled to neither as written, and now claims it
only for the bound.

**Magnitude.** Negligible numerically: the strict/non-strict difference is the two boundary
values themselves, roughly two trials archive-wide, and none in
`tests/fixtures/basketdata-1998-08-21.csv`. The entry exists because
`phase1_acquisition_spec.md` §6.1 requires it and because a binding document that
misquotes its own cited source is a defect regardless of magnitude — the same class as the
stale φ-grid in `CLAUDE.md`, which had already caused one real failure.

**Consequential re-run.** None. No code changes; `clean.py`, `phase1_acquisition_spec.md`
and `test_clean.py` already implement and pin the amended rule.

**Measurements affected:** none. *(added 2026-08-27, working the measurement-cascade backlog.)* No code changed: this entry corrects the
pre-registration's paraphrase to match `clean.py:406`, which already used the non-strict
comparison and is untouched. A recorded number can only have been produced by the code, and the
code never implemented the strict rule the document described — so there is no figure computed
under `> 145 / < 55` anywhere to invalidate. `docs/phase1_diagnostics.md` describes the flagging
behaviour rather than reporting a count from it, and describes the non-strict form.

**Sections affected:** `proposal_v2.tex` §4 (Table: *Known artifacts*) and §4 (*Exclusion
rules, stated exactly*), both of which stated the bound with **strict** inequalities
(`$>145$ or $<55$`) and therefore inherited the same defect the pre-registration had.
Both are amended to `$\geq 145$ or $\leq 55$` in this commit, and the second now also
records the quoted GCP rule and names the retention as this project's departure rather
than as "GCP convention" — the phrase that had made a departure read as compliance.
`proposal_study2.tex`: no cascade (Study 2 does not consume GCP trial sums).

**Note on how this was found.** The cascade was **not** disclosed when this entry was
first written on 2026-08-21; the entry shipped in `2eb5529` with no *Sections affected*
field at all, and `tests/audit/test_amendment_cascade.py` failed from that commit until
this one. It surfaced only because the adversarial bug-injection campaign
(`docs/test_provenance_audit.md` §13) ran the full suite to establish a clean baseline and
found it red. The gate worked exactly as designed and caught a real undisclosed cascade —
in an amendment written by the same audit that built the gate's rationale. Recorded here
rather than silently repaired, because "the author forgot" is the failure mode the field
exists to make impossible to forget.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-08-21 — §6.3 Test C: φ-scaling removed, restoring the literal §5.1 features

**Status of analysis at time of amendment:** none on the real archive, which has been unreachable since 2026-05-06; synthetic data only. *(Field added 2026-10-08, third entry: §13 requires it, and this entry had none.)*

**What changed.** `run_test_c` and `run_test_c_on_features` no longer take `c_phi`;
`TestCResult` no longer carries it; `_stack_phi_signatures` became `_stack_signatures`
and stacks the raw truncated signature. §6.3 now says explicitly that Test C uses the
raw §5.1 vectors and that φ-scaling belongs to §6.1.

**Why — the document, not the measurement.** The mutation audit found that all four
φ-weighting mutants in `test_c.py` survive the whole suite, and measurement confirmed
why: `run_test_c` returns a **bit-identical** AUC, CI and per-level AUC across the entire
locked grid `c ∈ {0.25, 0.5, 1.0, 1.5, 2.0, 3.0}`, and at 7.5 and −1.0 besides
(0.64444444444444449 throughout). The per-fold `StandardScaler` exactly absorbs a
constant column rescaling, `(w·x − w·μ)/(w·σ) = (x − μ)/σ`, and L2 logistic regression is
equivariant under a column sign flip.

But inertness alone would only have justified *disclosure*. What justifies *removal* is
that φ-scaling was never called for. **§5.1 defines the per-window feature vector as "the
mean truncated signature over its m sub-paths"** — raw, dimension 1364 at L = 5, no φ in
the definition. **§6.3 then says Test C uses "the §5.1 feature vectors".** The literal
reading is the raw ones. `docs/phase3_diagnostics.md` had posed exactly this choice and
taken the other branch, on the ground that "φ-scaling is part of the locked feature
representation that all of Phase 3 shares" — a premise §5.1 contradicts.

So this amendment does not move the protocol. It removes an unrequested transformation
that the implementation had added, and brings the code **into** conformance with the
pre-registration.

**Consequences — none numerical.** Every Test C output is unchanged, necessarily: the
parameter could not reach a reported number. The §9.2 AUC floor (provisional 0.558) is
unaffected in value; what changes is its *description*, since it is no longer reported
"at c = 0.5". Test A (§6.1) and Test B (§6.2) are untouched — φ-scaling remains theirs,
and `LOCKED_PHI_C_GRID` continues to govern the §9.1 selection for them.

**Why it is safe pre-lock.** The change cannot be a post-hoc steer: it is *provably*
value-neutral for Test C, which is the same property that made the parameter pointless.
The gain is in the record — one fewer degree of freedom described as if it mattered, and
one fewer place where a reader must reconcile the code with §5.1.

**Measurements affected:** *(added 2026-08-27, working the measurement-cascade backlog.)* `docs/phase3_diagnostics.md` 2026-05-13 —
**unaffected**, and this is the rare case where that is *proved* rather than argued. Every
Test-C number recorded there was measured with φ-scaling on; `run_test_c` returns a
**bit-identical** `full_signature_auc`, CI and every `per_level_auc` across the whole locked
grid c ∈ {0.25 … 3.0} and at 7.5 and −1.0 besides — 0.64444444444444449 throughout — because
the per-fold `StandardScaler` exactly absorbs a constant column rescaling. Removing an inert
transformation cannot move a recorded value.

The §9.2 Test-C AUC **floor** is the one thing that moves, and it moves as a matter of *record*
rather than of value: it may no longer be reported "at c = 0.5", since it is now c-independent.
It is **re-run** in the 2026-08-24 §9 re-sequence regardless, for the 2026-08-19 lift.

*(Recorded while working this entry: the bit-identity measurement that justifies the removal has
no dated entry of its own. It sits in a `### φ-scaling on Test C features — removed 2026-08-21`
subsection of the 2026-05-13 Test-C entry, three months out of place. That is a deviation from
the project's own measurement-record discipline — a measured run that steered a decision belongs
in a dated section — and it is why the citation above names a May date for an August result.)*

**Sections affected:** none. `proposal_v2.tex` §5.1 already describes Test C as training
"on the truncated-signature features" and never mentions φ-scaling for it — so the
proposal was consistent with the amended pre-registration all along, and it is the *code*
that was the outlier. Checked rather than assumed: the string "Test C" appears at
`proposal_v2.tex` lines 272, 347, 387, 427 and 472, and none of them attaches φ to it.
`proposal_study2.tex`: no cascade (Study 2 runs no Test C).

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-08-21 — §9 calibration: `chunk_size` was a silent seeding parameter

**Status of analysis at time of amendment:** none on the real archive, which has been unreachable since 2026-05-06; synthetic data only. *(Field added 2026-10-08, third entry: §13 requires it, and this entry had none.)*

**What changed.** `_simulate_group` now spawns its per-window seeds **once from the
group's SeedSequence** and calls the trial-sum generator one window at a time. It
previously spawned per *chunk* (`seed_seq.spawn(n_chunks)`).

**Why.** `chunk_size` is a memory knob — it is defaulted (`DEFAULT_CHUNK_SIZE = 500`),
named for batching, and is what anyone would lower on a large run. It was also, silently,
part of the seed. Measured at one seed and one geometry (ρ = 1e-3, 12 windows, T = 60,
6 eggs, L = 4), the feature-matrix checksum was:

| `chunk_size` | 3 | 4 | 7 | 500 |
|---|---|---|---|---|
| checksum | 300435.5 | 46199.6 | 43865.0 | 22315.5 |

Not a perturbation — different numbers entirely. Two couplings caused it. The chunk-level
`spawn(n_chunks)` made every child stream a function of the chunk count; and in the null
cells (`ρ = 0`, the flat draw) the generator asks for `count * n_eggs` columns at once, so
a window's values also depended on how many windows shared its batch. Both are now
impossible: `spawn` is prefix-deterministic, so window *i* draws child *i* whatever the
chunking, and each window is drawn alone.

Found by the mutation audit as a flagged aside — chunk J asked whether
`DEFAULT_CHUNK_SIZE` "deserves a literal pin". It is not a tuning constant at all; it was
part of the reproducibility tuple, and the module's determinism claim ("byte-identical
replicate, independent of ``n_workers``") gave exactly the wrong reassurance by naming the
parameter that was safe.

**Scope: contained.** Only `_simulate_group` changed.
`_generate_window_trial_sums` is untouched, so the §6.8.1/§6.8.2 uniformity controls that
reuse it keep their byte-identical null-cell seeding. The relational generators were
already batch-invariant (`spawn(n_paths)` is prefix-deterministic); only the flat null
draw and the chunk-level spawn were at fault, and both live on the caller's side.

**Consequential re-run.** Every §9 number moves: the bracket power curve, ρ\*, the §9.1
c-selection, the §9.2 threshold and level-share distributions, the §6.8.4 re-verification,
and the §9.2 AUC floor. **This costs nothing extra**: the 2026-08-19 sub-path amendment
already commits to re-running that whole sequence, and this change lands before it. Doing
it in the other order would have meant re-running twice.

**Why it is safe pre-lock.** The change cannot be a steer toward an answer: it makes an
engineering parameter *stop* affecting the result, which strictly reduces the latitude
available. Pinned by `TestChunkSizeIsAMemoryKnob`, which checks both the relational and
the null arm (they exercise different couplings) and the Phase-5 triples.

**Performance.** No measurable cost — 200 windows in 0.13–0.18 s at chunk sizes 1, 50 and
500; the signature computation dominates the draw.

**Measurements affected:** *(added 2026-08-27, working this entry off the measurement-cascade
backlog; the enumeration below is new work, not transcription.)*
`docs/phase6_diagnostics.md` 2026-07-10 — **superseded**. The §6.8.7 bracket power curve
production run (commit 8e9ce61, 8.9 h + 1.7 h) is the **only** recorded measurement produced by
`_simulate_group` under the per-chunk spawn; every number in it moves. It was already off the
books before this change: its findings were the §6.8.3 gate FAIL and "ρ\* does not exist within
the bracket", which the 2026-07-11 route-(c) amendment was written to resolve.
`docs/phase6_diagnostics.md` 2026-08-24 — **re-run**, where the replacement numbers live. The
§9 sequence is re-derived there under both this change and the 2026-08-19 lift, so it is not a
like-for-like re-measurement of chunking alone and no comparison across the two should be read
as isolating this one. The §9 record live when this landed was `docs/route_c_report.tex` (17
July 2026), re-run in the same sequence — a report, not a dated `docs/*_diagnostics.md` entry,
so it lies outside this field's reference check.
`docs/phase6_diagnostics.md` 2026-08-22 — **unaffected**, by mechanism rather than by
expectation: the bitwise laptop-vs-Atlas probe is
`scripts/hpc/calibration/numeric_probe.py`, whose imports reach `controls.synthetic`,
`mmd.permutation`, `mmd.statistic` and `paths.features` directly and never
`controls.runners.event_set_calibration`. No chunking is on its path, so its sha256 agreements
stand as recorded. (Checked 2026-08-27 from its import list — the entry *names* `chunk_size` as
one of three reasons the §9 re-run was owed, which is what makes it worth stating that the probe
itself is not among the things owing one.)
**The §6.8.1/§6.8.2 uniformity controls are unaffected, and this is now verified rather than
asserted.** The entry's containment claim rests on `_generate_window_trial_sums` being untouched;
it is defined in `power_sweep.py`, not in this module, and is byte-identical across `2eb5529`
(sha256 `dc11f5f5f9f7d51b`, 56 lines on both sides). `power_sweep` spawns per *path*
(`spawn(n_paths)`, prefix-deterministic) and has no chunk-level spawn anywhere. Neither control
has a dated diagnostics measurement of its own to cite.

*(One note for anyone reading the commit rather than the entry: `2eb5529` also changed
`run_test_c_auc_floor`. That hunk belongs to the **φ-scaling** amendment above, which shares the
commit. "Only `_simulate_group` changed" is true of this amendment and not of that commit.)*

**Sections affected:** none. `chunk_size` is an implementation batching parameter of
`gcpsig.controls.runners.event_set_calibration`; it appears in no binding document, and
the fix removes its effect on output rather than changing any protocol quantity. The §9
values it moves are *calibration outputs*, not committed constants — they are produced by
the re-run the 2026-08-19 sub-path amendment already schedules, and neither
`proposal_v2.tex` nor `proposal_study2.tex` quotes a number that this changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

## 2026-08-22 — App A.5 human-impact: the max-vs-95th read-out is pre-committed, and one robustification claim is withdrawn

**Status of analysis at time of amendment:** Study 2 — the GDELT salience series was read over the frozen span for the measurement below (379,667 KILL-bearing bins); no RNG data was read, and no salience–RNG test had run. *(Field added 2026-10-08, third entry: §13 requires it, and this entry had none.)*

**What changed.** Two edits to `proposal_study2.tex` App. A.5 (human-impact magnitude).
A new paragraph, *Reading the primary against the 95th-percentile arm*, fixes in advance
how the two arms are reported when they disagree. And the fourth recorded caveat, which
said extraction noise "make[s] the maximum fragile, which the deduplication and the
95th-percentile arm robustify", is corrected: **the deduplication does no such thing.**

**Why the deduplication claim is wrong.** Removing repeated identical claims cannot change
a maximum — the largest value is still present after the duplicates go. Verified against
the shipped reducer rather than argued: `kill_dedup_max` returns the identical toll on a
claim list containing 1,000 copies of one hyperbolic value and on the already-distinct set.
The dedup is not useless — it is load-bearing for the summed arm and shapes the percentile
arm, exactly as this appendix says elsewhere ("a thousand articles each reporting 'ten
thousand dead' is not a hundred million") — but crediting it with robustifying the *max*
put a safeguard in the reader's mind that was never there.

**Why the read-out needed pre-committing.** The appendix commits to reporting the arm
beside the primary but never says how a divergence is read, and the only operational
guidance anywhere was a sentence in two docstrings — "a large max-vs-95th gap flags an
outlier-driven bin" — which has now been removed as inoperable and never appeared in this
binding document. Measured over the whole frozen span (379,667 KILL-bearing bins, using the
family's own `kill_dedup_max` / `kill_dedup_percentile` rather than a paraphrase):

| quantity | value |
|---|---|
| median primary − 95th arm | **8.29 log(1+·) units** (≈ 4,000×) |
| p90 gap | 13.81 (≈ 10⁶×) |
| bins with gap > 1 log unit | **97.31 %** |
| Spearman ρ between the arms' per-bin salience | **+0.370** |
| bins where the arms agree exactly | 768 of 379,667 |
| bins with a single distinct KILL claim | **0** |

A flag that fires on 97 % of bins partitions nothing, and the last row rules out the
innocent explanation — the divergence is not an artefact of thin bins, since every bin
carries at least two distinct KILL claims (median 122). What the numbers do support is a
corpus-level statement, which is what the new paragraph commits to.

**The rule.** Both arms reported for every window; the divergence reported as two scalars
(median gap, rank correlation) and never as a per-bin filter; the maximum stays the
designated primary; and where the two arms fall on opposite sides of the pre-registered
decision threshold, the family's contribution is reported as *unresolved between arms* —
not resolved toward either, not dropped, not re-thresholded. It introduces no new constant:
the disagreement test is tied to the already-frozen decision threshold rather than to a
fresh cutoff, because a new cutoff would itself be latitude.

**What was NOT changed, and why.** The primary. §11 and this appendix fix the maximum, and
it stays — on the merits, not the rules. Nothing measured distinguishes the arms' validity;
swapping to the 95th percentile would trade one unvalidated choice for another and spend a
pre-committed definition to buy nothing. One hypothesis that would have argued for a swap
was tested and **rejected**: a maximum over *n* draws grows with *n*, so the primary could
have been a covert volume proxy — precisely what this family is defined to be decoupled
from. Against `sal_attn_volume` the primary scores Spearman **+0.197** and the arm **+0.170**
— indistinguishable, where a volume-driven max would have to score far higher — and both are
smaller in magnitude than `sal_attn_breadth` at **−0.281**, a column that is attention by
definition. The trailing-90-day robust-*z* detrend removes the volume scaling.

**Why it is safe pre-lock.** It strictly *reduces* latitude: without it, an analyst who sees
the primary significant and the arm null (or the reverse) chooses after the fact. Bucket C
has never run — the GCP RNG archive is still down — so no result has been seen, which is the
line `study2_unblinding_discipline.md` draws ("post-lock changes are documented *before* the
real run, never after seeing a result… the line is whether a result had been seen"). The
measurement behind it is RNG-blind throughout: it reads only GDELT-derived L1 and
`l2.parquet`.

**What this does not establish.** Whether *either* arm tracks real events. There is no
ground truth in this data and nothing here supplies one; the arms are shown to disagree, not
ranked. The measurement is recorded in `study2_families_diagnostics.md` (2026-08-08), which
states the same limit.

**Measurements affected:** *(added 2026-08-27, working the measurement-cascade backlog.)* `docs/study2_families_diagnostics.md` 2026-08-08 —
**basis**, the full-span max-vs-95th gap measurement (379,667 KILL-bearing bins) both edits rest
on. No recorded number is disturbed: what is withdrawn is a **claim about** the deduplication
("robustifies the max"), not a figure computed under it, and the reducer is unchanged —
`kill_dedup_max` returns the identical toll on a list of 1,000 copies of one value and on the
already-distinct set, which is what makes the claim false rather than merely unsupported. The
read-out paragraph is new and pre-commits how future results are read, so it invalidates nothing
behind it.

**Sections affected:** `proposal_study2.tex` App. A.5 (human-impact magnitude) — both edits
land there and the PDF is rebuilt in the same commit. No cascade to `proposal_v2.tex`: that
is Study 1, which has no salience families. `docs/pre_registration.md` is Study-1-only and
is likewise untouched. No `configs/registered.yaml` parameter changes — the rule adds no
constant, and the decision threshold it defers to is already frozen.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-08-24 — §9 re-sequence discharged under the origin-restart construction; §9.1 Type-I arm enlarged to n = 2,000; §7.6 cuts re-derived

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
Basis: three NUS Atlas jobs (989811, 990058, 990257) at the pre-registered geometry, B = 10,000,
recorded with their measured values in `docs/phase6_diagnostics.md` (2026-08-24); artifacts under
`results/study1_sec9_2026-08-24/`.

**Sections affected:** `pre_registration.md` §9.1 (result block; Type-I arm size and the disclosed
gate fragility), §9.2 (result block, all five deliverables), §5.1 (the measured power figures in the
route-(c) rationale), §6.8 item 3 (the gate result), §7.2 (the Test-C AUC floor value, now
c-independent), §7.6 (the level-share cuts — re-derived, not substituted). **Cascade —
`proposal_v2.tex` §3.4**: "The tuning-set sweep (pre-registration \S9.1) measured set-level power"
carries the power-by-c set, updated; **`proposal_v2.tex` §5.1** carries the ρ_w power figures and the
ρ\*/threshold pair, updated, and the PDF is rebuilt in this change. **No `proposal_study2.tex`
cascade:** Study 2 shares the §5.1 feature but not the Study-1 §9 calibration, and quotes none of
these values. Also: `docs/route_c_report.tex` (dated 17 July 2026 — a superseding **addendum**, not a
rewrite, since it is a record of that measurement); `docs/preregistration_design_notes.md` (dated
pointer added to the two 2026-07-17 entries, likewise not rewritten).

**Measurements affected:** *(added 2026-08-27 with the measurement-cascade rule; transcription
of what this entry already establishes, not a new claim.)* `docs/phase6_diagnostics.md`
2026-08-24 — **basis**, jobs 989811 / 990058 / 990257. The §9 deliverables measured under the
pre-amendment construction are **re-run** here rather than re-read: the bracket power curve,
ρ\*, the §9.1 c-selection, the §9.2 threshold and level-share distributions and the §6.8.4
re-verification are all re-derived, which discharges the re-run the 2026-08-19 entry owed.
Their prior record is `docs/route_c_report.tex` (17 July 2026), superseded by addendum as the
Sections-affected field states — a report rather than a dated `docs/*_diagnostics.md` entry,
so it lies outside this field's reference check. Two results the 2026-08-19 entry named as
owing a re-check remain **unmeasured**: the §7.8-A6 τ_s = 15 pooled near-null and the §7.8-A5
AR arm. Neither is expected to move, and neither has been run. Later: `docs/phase6_diagnostics.md`
2026-08-26 — **re-run**, the §7.6 directional cut this entry derived (item 4), re-measured at 200
replicates and the production 450/4,500 window geometry; the cut is unchanged and the entry's
precision caveat is discharged there.

**1. The re-run the 2026-08-19 amendment owed is complete.** Every §9 deliverable is re-derived under
the amended construction. **The selected c is unchanged at 0.5**, ρ\* = 4.114×10⁻⁴ ≤ ρ_w, the curve
is monotone, ξ₀ remains sub-detection (0.050) and power at ρ_w rose to 1.000. The §6.8.3 gate passes.

**2. The §9.1 Type-I arm is enlarged from 200 to 2,000 replicates.** This is an implementation
change, not a protocol change — §9.1 fixes the *rule* (maximise power subject to Type-I < 0.05, 2-SE
tie, smallest c) and never fixed the replicate count. It is recorded here because it changed an
outcome. At n = 200 the Type-I estimate has SE = 0.0154; a 200-replicate arm put c = 0.5's Type-I at
0.080, disqualifying the **highest-power** point and selecting c = 1.0, while an independent
200-replicate run measured the same quantity at 0.025. At n = 2,000 (SE = 0.0049) every c sits at
0.043–0.050. The locked value is the one the protocol always intended; the smaller arm was resolving
noise.

**3. Disclosed fragility — the gate itself, not its estimate.** c = 0.5's Type-I is exactly 0.0500,
100 rejections in 2,000, passing a `≤ 0.05` gate by one rejection. Replicates cannot fix this: the
permutation test is super-uniform, so its true Type-I converges *onto* α and the estimate sits on the
boundary by construction. This is recorded as a disclosed fragility in §9.1 and **not** patched here —
changing the comparison (to an upper confidence bound, or a threshold above α) is a change to a
pre-registered decision rule and is left for a decision of its own.

**4. §7.6 cuts re-derived.** Level-1 share remains ≈ 0 for both mechanisms, so the 2026-07-14
retirement of the level-1 rule is unaffected. The correlational level-5 share is now 0.043–0.050,
which sat **on** the old ≲ 0.05 cut, leaving the correlation branch to be decided by noise. Measured
separation at c = 0.5 — correlational L2 0.463–0.473 / L5 0.043–0.050, directional L2 0.001–0.019 /
L5 0.594–0.856 — supports *correlation* L2 ≳ 0.25 ∧ L5 ≲ 0.15 and *directional* L5 ≳ 0.45 ∧
L2 ≲ 0.10: disjoint, with ≈ 3× and ≈ 1.3× headroom. The directional arm rests on 15 replicates
against the correlational arm's 200 and should be re-measured at §9 scale before lock. **Discharged:**
re-measured at 200 replicates by the 2026-08-25 entry below, and again at the production
450/4,500 window geometry in `docs/phase6_diagnostics.md` 2026-08-26, where the weakest
directional cell's level-5 **minimum** over 200 replicates is 0.5931 — a 1.32× margin on the
≳ 0.45 cut held by the worst replicate rather than the median. The cut is unchanged. Two
disclosures from that run, both carried into §7.6: the correlational level-5 **maximum** reaches
0.1614, so under 10% of replicates cross this item's own ≲ 0.15 conjunct — an abstention rather
than a misread, since such a replicate fails the correlation branch on that conjunct alone and
cannot satisfy the directional branch, which needs level-5 ≳ 0.45 — 2.8× above the 0.1614 observed;
and at c = 1 the correlational level-5 reaches 0.6146, above the directional cut, so these are
**c = 0.5 cuts only**.

**5. Outcome 8 unchanged — an intermediate result that did not survive.** Job 989811, run at the
incorrect c = 1.0, reported the clean O8 window as *present* on a 0.3% margin, contradicting the
2026-07-18 finding pinned in §6.8, the 2026-07-19 B-lite amendment and
`docs/adversarial_review_response.md`. At the correct c = 0.5 the window is **absent** (detection
3.7733×10⁻³ > deflation 1.6288×10⁻³), reproducing 2026-07-18. Nothing in those documents changes;
this is recorded so the intermediate reading is not mistaken for a finding.

**Reason.** A calibrated quantity derived from a feature that has changed is not a calibrated
quantity. The re-run discharges that; the Type-I arm was enlarged because the smaller one was
demonstrably selecting on noise; §7.6 was re-derived because substituting numbers into a rule whose
margins had vanished would have preserved the words and lost the discrimination. Made pre-lock, from
synthetic measurement only, before any real-archive analysis exists to be biased by it.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. No analysis is run on the real
archive.

---

## 2026-08-24 (second entry) — the §5.1 origin restart reached one of four implementations: both `Window` constructors and the synthetic counterpart kept the pre-amendment lift

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Surfaced by the external code review of `src/gcpsig/paths/` (finding F1,
`review/study1-paths-signature`), verified independently before adoption. Basis: the
measurements tabulated below, recorded in `docs/phase2_diagnostics.md` (2026-08-24).

**Measurements affected:** *(added 2026-08-27, working the measurement-cascade backlog; the
enumeration is new work — the entry's own "What does not need re-running" covers the §9 side,
not the whole-window and per-egg side, which is where this fix actually lands.)*
`docs/phase2_diagnostics.md` 2026-08-24 — **basis**, the ‖Δsig‖ and 6.9 %-divergence tables.
`docs/phase5_diagnostics.md` 2026-06-14 — **unmeasured**. It records the measurement that
retired the raw full-depth kernel `K` as Phase-5 primary — "+18σ for generator (iii)" against
"≤ +0.6σ for generator (ii)" — measured through `Window.per_egg_paths`, i.e. the pre-amendment
lift. The conclusion is a ~30× separation and the amended lift moves the feature by a median
6.9 %, so it is very unlikely to move; that is a reason to expect it to survive, **not** a
re-run, and the honest status is neither still-true nor refuted.
`docs/phase6_diagnostics.md` 2026-07-10 — **superseded**, on the whole-window arm as well as the
chunking one (see the 2026-08-21 `chunk_size` entry, which supersedes the same measurement by a
different route). The §6.8.7 run's whole-window construction is `_synthetic_network_path`, the
fourth implementation this entry fixes; the re-derivation is the 2026-08-24 (first entry)
re-sequence.
Two things are **not** on this list, and both are worth stating because each looks as though it
should be. `docs/phase5_diagnostics.md` 2026-08-19 — the route-(c) instrument comparison — is
**unaffected** *by this entry*: its whole-window arm is a frozen copy inlined in
`scripts/study1_phase5_instrument_comparison.py`, not a call to `Window.per_egg_paths`, so the
collapse onto `lift_to_path` never reached it — it is `unmeasured` for the 2026-08-19 entry's
reason instead, recorded there. And Study 2 has no entry here at all: it reuses
`subpath_expected_signature`, which this change leaves byte-identical, and never called either
`Window` constructor.

**Sections affected:** `pre_registration.md` §5.1 (the whole-window echo sentence — a
clarification, not a specification change: this entry corrects the *implementation* to the
construction §5.1 already specifies, and makes true a claim §5.1 already makes).
**Cascade — `proposal_v2.tex` §5.1:** the same clarification; **discharged in this commit.**
**Cascade — `proposal_study2.tex`: none of its own** — Study 2 reuses
`subpath_expected_signature`, which this entry leaves byte-identical (verified), and never
called the whole-window or per-egg constructors.

Discharging the above surfaced a larger outstanding item, also closed here: **the 2026-08-19
cascade had never been discharged in any binding document.** Five sentences across four
documents still specified the *pre-amendment* lift — `pre_registration.md` §5.1 ("restarted
per sub-window") and §7.8-A5 (the band written "(τ_s, T]" rather than "[τ_s, T]"),
`proposal_v2.tex` §5.1 and §3.3, and `proposal_study2.tex` `sec:pipeline-sig` and `app:sig`.
All are corrected in this commit. The 2026-08-19 entry now records the discharge, and carries
a correction of its own false scope claim.

**The defect (measured).** The 2026-08-19 entry states, of the origin restart: "One
implementation changes (`gcpsig.paths.features.subpath_expected_signature`); every consumer
routes through it". **That was false.** Three further implementations of the same §5.1
steps existed, none of them reached:

| implementation | role | received the 2026-08-19 restart |
|---|---|---|
| `paths.features.subpath_expected_signature` | the §5.1 sub-path feature map (primary) | yes |
| `paths.window.Window.network_path` | the whole-window (`m = 1`) echo | **no** |
| `paths.window.Window.per_egg_paths` | §6.7 exploratory coupling, lagged-kernel supplementary | **no** |
| `controls.runners.power_sweep._synthetic_network_path` | the synthetic counterpart of the above | **no** |

Each built its path as `cumulative_sum(z)`, starting at `z₁`. A signature is
translation-invariant, so those paths carry `T − 1` increments and the window's (or the
egg's) **first second sets an origin the signature then discards**. Measured at the locked
`T = 900`, `L = 5`, `N = 30`, over 12 seeds, perturbing second 0 of every egg to the maximum
trial value 200 (signature scale for reference: median `max|S| = 2.1×10⁶`):

| construction | ‖Δsig‖ before | ‖Δsig‖ after |
|---|---|---|
| `network_path` | 1.9×10⁻⁸ (range 9×10⁻⁹ – 8×10⁻⁸) | 3.7×10⁸ |
| `per_egg_paths` (one egg) | 7.2×10⁻⁹ (range 3×10⁻⁹ – 2×10⁻⁷) | 3.7×10⁶ |

This is exact invariance at float noise, not attenuation — the same signature the
2026-08-19 entry recorded for the sub-path map.

**What it falsified.** Four documents call the whole-window construction the `m = 1` case of
the sub-path map. `pre_registration.md` §5.1: "The whole-window (m = 1) signature — the
pre-amendment construction — is additionally computed and reported";
`proposal_v2.tex` §5.1: "The whole-window ($m = 1$) signature";
`paths/features.py`'s module docstring: "The
pre-amendment whole-window construction is the m = 1 case"; and `supervised/test_d.py`
labels its own branch `# Whole-window (m = 1) construction`. **It was not the `m = 1`
case.** The two differed by a median of **6.9 %** (range 2.9 – 15.9 % over the same 12
seeds), entirely because one carried the origin restart and the other did not. It is now
byte-identical — `np.array_equal` on the full 1364-dimensional feature, pinned by
`tests/paths/test_window.py::TestEverySecondEntersTheWindowPaths::test_network_path_is_exactly_the_m_equals_one_sub_path_case`.

**The change.** All four implementations now route through one new function,
`gcpsig.paths.transforms.lift_to_path`, which is §5.1 steps 3–5 in a single place:
origin-restarted cumulative sum, time augmentation over `T`, Morrill lead-lag. Consequences,
all verified byte-for-byte:

- `subpath_expected_signature` is **unchanged** — byte-identical to its pre-refactor output.
  The primary construction, the §9 calibration and every Study-2 signature are untouched.
- `network_path` and `per_egg_paths` gain one cumulative-sum point, so their paths go from
  `(2T − 1, 4)` to `(2T + 1, 4)` and the time channel runs `0 → 1` inclusive rather than
  `0 → (T−1)/T`. The old endpoint was the visible symptom of the missing point, not a
  separate convention.
- `_synthetic_network_path`'s standing bit-identity claim with `Window.network_path` is true
  again, and is now pinned by a test rather than asserted in a docstring.
- Dimension, depth, kernel, φ-scaling, permutation units and B are unchanged.

**What does not need re-running.** The §9 gates, the c = 0.5 selection, ρ\*, the §9.2
threshold and the §7.6 level-share cuts were all measured on the sub-path construction,
which this entry leaves byte-identical; the 2026-08-24 (first entry) re-run stands. What
moves is the **whole-window descriptive echo** — a supplementary report with no confirmatory
role (§5.1) — and the whole-window arm of the calibration harness that mirrors it. One
seed-tuned fixture in `tests/controls/runners/test_event_set_calibration.py` was re-tuned
(seed 5 → 1) because its curve runs on that arm; its own `powers[1] == powers[0] - 0.25`
assertion is what refused to let the re-tune pass vacuously.

**The cascade, discharged.** `proposal_v2.tex` §5.1 called the echo "the pre-amendment
construction". Under this entry that is true of the *partitioning* (`m = 1`, no sub-windows)
but no longer of the *lift* (which now restarts at the origin), and a reader could reasonably
have taken it to mean the literal pre-2026-07-11 output. Both §5.1 sentences now say which of
the two they mean and state the byte-identity explicitly. Discharged, not merely declared:
the wording is quoted back in this entry, the quote is machine-checked against §5.1 by
`tests/audit/test_amendment_cascade.py`, and both PDFs were rebuilt from the corrected source
in the same commit — because this log's own worst failure, the 2026-07-08 entry, was a
cascade recorded as done that was not, and the second-worst is the one immediately above,
declared and then left undone for five days.

**Reason.** A rationale that is false of the code is the defect class this log exists to
catch, and the 2026-08-19 entry was itself written to catch exactly this shape — then
mis-stated its own blast radius and left three of four implementations pre-amendment for five
days, through a green suite. The root cause is not the missed edit but the duplication that
made it possible: four copies of three lines, with no test comparing any two of them.
Collapsing them to one function is what makes the next such split impossible rather than
merely unlikely; extending the fix without collapsing them was considered and rejected as
repairing the instance and leaving the mechanism. The guard that was missing has also been
added at the *call sites* — `TestEverySecondEntersTheWindowPaths` exercises the two `Window`
constructors, not `lift_to_path`, because a primitive with the property proves nothing about
a constructor that does not call it (`docs/testing_instructions.md` §2.5). Restoring
`window.py`'s own copy of the lift now fails 5 tests; removing the origin restart from
`lift_to_path` fails 6.

---

## 2026-08-25 — §4.5 gains a fifth matching criterion: window coverage

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Arising from the 2026-08-24 review of `src/gcpsig/paths/` (findings F2–F4) and
the fix recorded in `docs/amendments.md` 2026-08-24 (second entry). Basis: the measurements
in `docs/phase2_diagnostics.md` (2026-08-24, second entry).

**Measurements affected:** *(added 2026-08-27, working the measurement-cascade backlog.)*
`docs/phase2_diagnostics.md` 2026-08-24 (second entry) — **basis**, the empty-window
measurements this criterion arises from. Nothing else: no §4.5 matching has ever been performed — the
matching layer is **unbuilt**, registered `status: absent` as `s1-baseline-matching` in
`docs/commitment_registry.yaml`, deferred while the archive is under repair, and the supervised
tests take already-matched windows from their caller. There is no matched baseline set anywhere
in the record for a fifth criterion to change. This is the cheapest disposition a criterion
addition can have, and it is available only because the criterion was added before the code —
which is the point this entry already makes about *when* such a choice cannot be informed by its
effect on a result.

**Sections affected:** `pre_registration.md` §4.5 (criterion 5, its rationale, and the
"all four" → "all five" quantifier in both places), and the §4.5 exchangeability-scope
sentence. **Cascade — `proposal_v2.tex` §5.1** (the baseline-matching paragraph, which
restates the criteria in prose) **and §7.2** (Outcome 13, which restates the matched
covariates when contrasting Phase 3 with the unmatched Phase-4 ranking): **both discharged
in this commit**, PDF rebuilt, reading copy refreshed. **Cascade — `proposal_study2.tex`:
none** — Study 2 does not use §4.5; its own matching is the frozen 48-stratum rule
(`sec:boundary-commit`), which this entry does not touch.

**The change.** *Original:* four matching criteria — time-of-day ±1 h, day-of-week,
active-egg count ±2, calendar season ±45 d. *Amended:* a fifth — **window coverage within
±0.10**, where coverage is the fraction of (second, active-egg) cells in the window carrying
a non-null trial sum (`gcpsig.paths.window.Window.coverage`). The drawing rule, N_baseline =
10, the fewer-than-10 sensitivity stratum and the zero-matches exclusion are unchanged and
now range over five criteria rather than four.

**Why a matched covariate and not a threshold.** Two measured facts, neither assumed:

1. **Criterion 3 is not a proxy for how much data a window holds.** The active-egg set is
   computed from the rows read; the measurement grid is built afterwards. A one-microsecond
   shift in the window start produced **three active eggs at coverage 0.00**, and both live
   zero-data guards — which test `egg_ids` — passed it through. That route is now closed at
   source, but the criterion it discredits is the one §4.5 relies on.
2. **Low coverage does not attenuate the feature.** The §5.1 network average divides by
   √N(t) using the *pre-imputation* count, so each second keeps variance ≈ 1 however few eggs
   report. Measured level-2 energy against full coverage: **1.05× at 0.80, 1.01× at 0.50,
   1.01× at 0.20, 0.61× at 0.05** — flat until whole seconds have no reporting egg (20.7 % of
   seconds at coverage 0.05). A low-coverage window is a noisier estimate at the same scale,
   not a shrunken one.

Together these say the hazard is **imbalance** between event and baseline sets, not low
coverage as such — differential availability could separate the two groups on data
availability rather than signal. Matching removes exactly that; a minimum-coverage threshold
would not, and would additionally drop event windows on a data-dependent criterion — the
analytical latitude this protocol exists to foreclose. A threshold also could not be
calibrated: the archive has been inaccessible for the project's life
(`docs/freeze_provenance.md` §2).

**What it costs, disclosed.** A fifth criterion shrinks the baseline pool multiplicatively,
and by how much is **unmeasurable pre-unblinding** for the same reason. ±0.10 is a judgment
chosen to be non-binding for ordinarily-complete windows while still keeping a degraded
window from being contrasted against intact ones; it is not a calibrated value and §4.5 now
says so in those words. The mitigation is pre-committed reporting rather than a second
judgment: **the number of events whose matched-baseline count falls below 10 because of
criterion 5 specifically is reported alongside the headline**, so a revision would have a
measured basis. The existing escape hatches already carry the rest — fewer than 10 matches
flags a sensitivity stratum, zero matches excludes the event and reports it under §10.

**Registry.** §4.5 had **no `commitment_registry.yaml` entry at all** before this — an
unregistered pre-committed protocol item, and the matching layer is unbuilt (the §4.5
orchestration is deferred while the archive is under repair, as `gcpsig.network.phase5`
records for its own baseline construction). Registered here as `s1-baseline-matching`,
status `absent`, per CLAUDE.md's rule that an entry is added when the commitment is made
rather than when it is built.

**Reason.** The criteria list exists to make event and baseline windows exchangeable in
every respect the design can control. Data availability is such a respect, it was not
controlled, and the covariate that looked as though it controlled it demonstrably does not.
Adding it now — before any matching code exists, and with the archive still inaccessible —
is the one moment at which the choice cannot be informed by its effect on a result.

---

## 2026-08-25 — §7.6's directional cut rested on a harness whose seed did not determine its draws; re-measured, the cut is unchanged

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by `/code-review max` on the `scripts/` surface (triage:
`docs/scripts_review_2026-08-25.md` §3b.1), verified independently before adoption. Basis:
`docs/phase6_diagnostics.md` (2026-08-25), harness
`scripts/study1_level_share_directional.py`, output
`results/level_share_directional_reseeded.json`.

**Measurements affected:** *(added 2026-08-27 with the measurement-cascade rule; transcription.)*
`docs/phase6_diagnostics.md` 2026-08-25 — **basis**, the re-measurement itself. The cut's prior
derivation — the 2026-08-24 entry above, §7.6 item 4, whose directional arm rested on 15
replicates — is **re-run** here at 200 under a seed that determines its draws, and the cut is
unchanged. No other recorded measurement used this harness. Two later measurements close the
open item this entry recorded rather than disturbing it: `docs/phase6_diagnostics.md` 2026-08-25
(second entry) — **re-measured**, the §9.2 stage's own degeneracy rate at its operating point
(1%; the recorded correlational profile is unaffected, its medians moving in the fourth decimal);
and `docs/phase6_diagnostics.md` 2026-08-26 — **re-run**, this harness at production geometry
(0/200 degenerate, and the directional cut unchanged).

**Sections affected:** `pre_registration.md` §7.6 — the **provenance** of the directional
cut, not its value. The cut is unchanged, so no threshold, rule or decision zone moves.
**Cascade — `proposal_v2.tex`: none.** It states no numeric level-share threshold (the only
`0.45` in the file is `0.45em` in the author block) because it delegates by design:
`proposal_v2.tex` §5.1 — "Full test specifications, decision and calibration rules, and
auxiliary-data provenance are fixed in the pre-registration." **Cascade —
`proposal_study2.tex`: none**; Study 2 has no level-share cut.

**The defect.** `study1_level_share_directional.py` derived replicate seeds as
`SeedSequence([cell.seed, hash(cell.label) & 0xFFFFFFFF, sim_index])`. Python salts string
hashing per interpreter process, and `PYTHONHASHSEED` is pinned nowhere in the repository, so
the same label produced **4073632705 / 3444751376 / 370299166** across three runs. `--seed`
therefore did not determine the draws, and §7.6's locked directional cut — level-5 ≳ 0.45 ∧
level-2 ≲ 0.10 — was set from a measurement that could not be re-derived from its stated seed.
This also violated CLAUDE.md's "One reproducibility seed … all randomness flows through it",
which exists so permutation results mean something.

`study1_xor_ablation_subpath_reverification.py` carried the identical construction, affecting
the §6.8.4 XOR re-verification and the §7.8-A5 AR-loss sweep. Both are now seeded from a
process-stable `blake2b` digest (`_label_seed`), verified identical across three interpreters.

**A second defect, fixed in the same commit because re-measuring without it would have baked
the artefact in.** `supervised.test_b` returns an all-zero share vector when the unbiased
total is non-positive, and its docstring says the field "is intended for headline cases where
the total is positive (rejecting H₀)". The harness read it unconditionally and medianed it in.
It now drops such replicates, counts them, prints the count, and reports "no profile" rather
than a zero profile when every replicate is degenerate.

**Result: the cut is unchanged.** Re-measured at 200 replicates — §9 scale, matching the
correlational arm — the directional cells give L2 0.019 / 0.001 and L5 **0.594 / 0.856**,
reproducing §7.6's recorded directional L2 0.001–0.019 / L5 0.594–0.856 **exactly**. Both
clear the locked cut with margin. §7.6's separate caveat, that the directional arm rested on 15
replicates against the correlational arm's 200, is discharged: at 200 the answer is identical.

**Why the cut survived, stated because the comfortable reading is wrong.** The directional L5
IQR is [0.594, 0.595] — essentially zero spread, because those cells are dominated by the
injection magnitude rather than sampling noise. The salted seed happened to land on the one
measurement insensitive to it. "The defect was harmless" is the wrong lesson; the harness could
not have told us either way, and it demonstrably bites elsewhere — the weak correlational
contrast cell returned **72 of 200 (36%) degenerate replicates** with an L5 range of
[−3.66, 14.20], previously medianed in as zeros.

**Consequential re-run.** None required. §7.6's *correlational* numbers come from the §9.2
threshold stage (200 replicates at B = 10,000), a different harness that was not touched here
and whose exposure to the same degeneracy is **unknown** — recorded as open rather than
resolved.

**That open item is now closed, and the paragraph above is left as written so the sequence
stays legible.** Two measurements closed it. `docs/phase6_diagnostics.md` 2026-08-25 (second
entry): the §9.2 stage does carry the degeneracy — independently reimplemented in
`controls.runners.event_set_calibration._median_shares` — but at its operating point the rate is
**1%**, and dropping the degenerates moves the medians only in the fourth decimal, so no recorded
number changes. `docs/phase6_diagnostics.md` 2026-08-26 (Atlas job 991982): on *this* harness at
the production 450/4,500 window geometry the rate is **0/200**, across all four cells and both c
columns. The 36% above is therefore a property of the 80/80 contrast geometry rather than of the
construction — 36% (80/80, ρ_w) → 1% (450/4,500, ρ\*) → 0% (450/4,500, ρ_w).

**Reason.** A binding threshold whose provenance cannot be re-derived is indistinguishable, to
a sceptical reader, from one chosen after seeing the answer. That the value turned out
unchanged is fortunate, not exculpatory: the entry exists so the record shows the cut was
re-derived under a seed that determines it, and shows what the harness could not have detected.

---

## 2026-08-27 — the *other* half of the cascade: an amendment must now say what it did to the measurements, and CI checks it

**Status of analysis at time of revision:** unchanged — no RNG contact. Pre-registration in DRAFT.

**Sections affected:** none. This is tooling and log discipline, not protocol: no change to
`proposal_v2.tex`, `proposal_study2.tex` or `pre_registration.md`, and **no cascade** in either
direction.

**Measurements affected:** none *by this change* — adopting a disclosure rule alters no
construction, so it disturbs no recorded number. The measurements named in the incident table
below belong to the **2026-08-19** entry's cascade and carry their verdicts in its field;
repeated here because naming a measurement in an amendment obliges you to say where it stands:
`docs/phase5_diagnostics.md` 2026-08-19 — **unmeasured**; `docs/phase6_diagnostics.md`
2026-07-29 — **unmeasured**; `docs/phase6_diagnostics.md` 2026-08-19 — **basis** there.

*(This field's first draft said only "none", and the gate rejected it — the entry cited two
measurements in its incident table and declared none. The escape it invited, a "just
referring to it" exemption, was considered and refused: an author could reach it by writing
narrative, which is the shape the 2026-08-19 failure already took. Duplicating a verdict is
cheap; a hole in the check is not. Recorded because a gate catching its own adoption entry is
the only power test that arrives for free.)*

**What this closes — and it is a hole, not a gap.** The 2026-08-16 (sixth entry) rule asks
whether an amendment updated the binding **documents**. Nothing asked what it did to the
**measurements**. That is not a smaller question. A change to a *construction* silently
invalidates every number already recorded in a dated `docs/*_diagnostics.md` entry that ran on
the old one — and those numbers stay on the page reading as current, because a document cascade
being discharged says nothing about them.

**The incident, dated.** The 2026-08-19 §5.1 amendment restarted the sub-path cumulative sum at
the origin. At least three recorded results were produced by the construction it replaced:

| measurement | what the 2026-08-19 entry said | true status |
|---|---|---|
| `docs/phase5_diagnostics.md` 2026-08-19 — is route (c) a better Phase-5 primary than M_b? | *"the Phase-5 question is answered 'no' there and **is independent of this entry**"* | **false.** Route (c) *is* the amended construction |
| `docs/phase6_diagnostics.md` 2026-07-29 — the window-heterogeneity sweep's "every MMD² came out positive" | not mentioned | **unmeasured.** Re-run 2026-08-25 it no longer reproduces |
| the lag-1/2/3 table in the entry itself | presented as the falsification evidence | null generator does not match its alternative (disclosed 2026-08-27) |

None was re-run when the amendment landed. The first is the sharpest, and it is worth naming
why: it has the **same shape as the 2026-07-08 failure** that motivated the document gate. The
work was not forgotten — it was *booked as not needing doing*. A false discharge is worse than
silence in both halves of the cascade, for the same reason: it stops anyone looking again. It
stood six days and was found by a code-review round on `scripts/`, not by any gate.

**The rule.** Every entry dated **2026-08-19 or later** carries a `**Measurements affected:**`
field naming each dated `docs/*_diagnostics.md` entry the change disturbs, with a disposition —
or stating there are none. Enforced by `src/gcpsig/audit/measurement_cascade.py`, gated by
`tests/audit/test_measurement_cascade.py`.

The rule is dated to **the amendment that created the pattern, not to the fix**. Dating it to
today would have exempted precisely the entries with a live cascade, which is the one outcome
that would make adopting it pointless.

**What it checks.**

1. **Disclosure** — the field exists and either names measurements or states there are none.
2. **Reference validity** — each `docs/*_diagnostics.md` named exists, and each date resolves to
   a real `## <date>` entry there. Where a day carries several entries, a `(third entry)`
   qualifier is validated against that day's actual entries. This is the 2026-07-08 shape
   transposed: a reference precise enough to look checked and wrong enough to mislead.
3. **Disposition** — each named measurement carries a verdict, scoped to its own citation so one
   word cannot discharge a list.
4. **Classification of every dated citation** — a measurement cited anywhere in the entry must
   appear in the field. This is the check with teeth: the Phase-5 citation *was* in the
   2026-08-19 entry, in a subordinate clause, with its verdict attached as an aside. The rule
   converts that from prose into an enumerable claim.

**`unmeasured` is an accepted verdict, deliberately.** The honest status of a conclusion whose
harness was amended underneath it is neither "still true" nor "refuted". A gate accepting only
`re-run` and `unaffected` would manufacture pressure to claim the second when the truth is the
fourth — the failure it was built to prevent, wearing a green tick. This is proposal §7.3's
"inconclusive is a valid outcome" applied to the log.

**What it cannot do, stated so a pass is not over-read.** It cannot tell whether the list is
**complete**; finding every measurement a construction feeds *is* the analysis. Two mechanical
discovery routes were considered and rejected with cause. Import closure from the changed symbol
would have **missed the sharpest case** — the Phase-5 harness inlines its own copy of the lift
rather than importing it — and a discovery step that fails on its own motivating incident is
decoration. Git-history staleness (did the harness change after the measurement's date?) fires on
every typo fix, and nothing mechanical separates a semantic change from a cosmetic one. So this
gate would **not** have caught the 2026-08-19 error: that entry would have written `unaffected`
and been wrong. What it would have done is put the claim in a field a reviewer walks, and forced
the other two measurements to be named or the field to assert there were none. That is the same
bargain the document gate takes, and it is the one available here.

**Backfill, and the backlog — worked to zero the same day.** All **ten** entries under the rule
carry the field; `PINNED` is empty. The 2026-08-19 entry's is a **correction**, not a retro-fit —
it carries a false claim about a measurement, which is a defect whatever date the rule bears —
and it is marked as one. Six entries were pinned when the gate landed and were worked off within
the hour, which is worth recording for calibration: the pin list was drafted expecting most to
need real analysis, and most did not. Four resolved to a mechanism that could be *checked*:

- **out-of-bound** — no code changed, so no number could have been produced under the rule the
  document wrongly described;
- **Test C φ-scaling** — the removed transformation is provably inert (bit-identical AUC across
  the whole locked grid), so no recorded value can move;
- **App A.5** — what was withdrawn is a claim *about* the reducer, not a figure computed with it,
  and the reducer is unchanged;
- **§4.5 coverage** — the matching layer is unbuilt (`s1-baseline-matching`, `status: absent`),
  so there is no matched set anywhere in the record for a fifth criterion to change.

Two needed the analysis the pin promised. **`chunk_size`** disturbs exactly one recorded
measurement (the 2026-07-10 §6.8.7 production run) and provably not the 2026-08-22 bitwise
environment probe, whose imports never reach the calibration runner. **The four-implementations
entry** reaches two more that its own "What does not need re-running" section does not cover,
because that section answers the §9 question and the fix lands on the whole-window and per-egg
side: the 2026-06-14 Phase-5 kernel retirement (`unmeasured`) and the whole-window arm of the
2026-07-10 run (`superseded`).

**Two defects the backfill exposed, neither of them the cascade itself.** The bit-identity
measurement justifying the φ-scaling removal has **no dated entry of its own** — it sits in a
subsection of the 2026-05-13 Test-C entry, three months out of place, against this project's own
rule that a measured run steering a decision goes in a dated section. And the §4.5 entry cited
its basis measurement in prose while its first draft of this field said "none"; the gate caught
it. That is the fourth-check design working on exactly the shape it was written for.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-01 — §10's Test-B contingency fired by construction, and switched schemes on a statistical claim that is false

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by the `review-commitments` lens on the `src/gcpsig/mmd/` surface (finding
K1), verified independently before adoption.

**Sections affected:** `pre_registration.md` §10 (the Test-B contingency bullet — trigger and
rationale both rewritten). **Cascade — `proposal_v2.tex` §7**: the same false rationale appears
at the "Test B's family-wise control" bullet and is corrected in this commit, with the PDF
rebuilt. **Cascade — `proposal_study2.tex`: none** — Study 2 runs no Test B and no level
decomposition. Also corrected in place: `amendments.md`'s own 2026-08-16 (third entry) row
2.10, which introduced the false rationale.

**Measurements affected:** none. No recorded measurement used the §10 fallback — it is
unimplemented (`git grep -in bonferroni -- src/` returns one docstring line and no code), and
every recorded Test-B result was computed under the §6.2 max-statistic default, which this
entry does not change.

**The defect, in three parts.**

*One — the trigger fired before any data was seen.* §10 read: "**Test B level permutations
correlated across levels.** Family-wise error control switches from max-statistic permutation
(specified in §6.2) to Bonferroni". The level statistics **are** correlated by construction —
the 2026-08-16 entry says so in as many words — so the condition is permanently satisfied and
the protocol mandated abandoning its own locked default at every run. Every other §10
contingency pairs a *measured* outcome with a demotion; this one alone was tautological.

*Two — the stated rationale is false, in three documents.* "Bonferroni's independence
assumption never held" (`amendments.md` 2.10), and the same in `proposal_v2.tex`. **Bonferroni
has no independence assumption.** It follows from the union bound and is valid under arbitrary
dependence; Šidák is the procedure that needs independence. The correct argument for the
max-statistic is **power** — Bonferroni is conservative under strong positive dependence — not
validity. So the amendment that fixed the direction of the rule got the reason wrong, and §10
then cited the same fact to justify switching the other way.

*Three — the contradiction is three-way, not two.* §2.3 also states "Family-wise error
controlled by max-statistic permutation across levels", alongside §6.2. §10 contradicted both.

**The change.** §10's bullet is re-specified with a **measurable** trigger: the fallback fires
when, at §9 calibration under an injection whose mechanism sits at level *n*, level *n*'s
FWER-adjusted p-value cannot reach α although its unadjusted p-value does — i.e. the
max-over-levels null is set by another level's scale. That is a real failure mode of the
max-statistic and the one Bonferroni actually rescues.

**Measured before choosing, because deleting the contingency was the other candidate.** The
proposed alternative was to delete it outright, on the ground that the max-statistic has no
failure mode Bonferroni rescues. That ground is wrong. Constructed with level scales spanning
300×, a genuine level-1 effect gives unadjusted p = 0.0005 and **FWER-adjusted p = 0.8161**,
while Bonferroni on the same p-values gives 0.0025 — the max null is entirely level 5. So the
hazard is real.

But it does **not** appear at the locked configuration, and that had to be measured too. On
real §5.1 features at c = 0.5 with a correlational injection (40 v 40 windows, B = 2,000), the
per-level MMD² spread is **1,301×** and yet levels 2–5 all reject at FWER p = 0.0005–0.0025,
with level 1 (no effect) correctly at 0.90. Per-level feature RMS on real data spans only 6×,
and level 5 is the *smallest*. The first probe's 300× scale structure was invented and did not
reflect the production map.

So: the contingency is kept because the hazard is real in principle, and its trigger is now
something §9 can evaluate rather than something that is true by definition. Neither the
default nor any reported number changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-01 (second entry) — the 2026-08-24 §7.6 cascade reached §7.6 and not Appendix A, which is the table an implementer transcribes

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by the `review-commitments` lens on `src/gcpsig/mmd/` (finding K4). This is a
**cascade discharge**, not a new protocol decision: no cut moves, and the values below were
already live in §7.6.

**Sections affected:** `pre_registration.md` **Appendix A** (the two §7.6 rows). **Cascade —
`proposal_v2.tex` §7**: the same superseded pair appears in the level-share paragraph and is
corrected here, PDF rebuilt in this commit. **Cascade — `proposal_study2.tex`: none**; Study 2
has no level-share cut.

**Measurements affected:** none. No number moves — the correct values have been in §7.6 since
2026-08-24 and every recorded measurement was taken against them. This corrects two places that
still displayed the superseded pair.

**The defect.** The 2026-08-24 re-derivation moved the cuts to **level-2 ≳ 0.25 ∧ level-5 ≲
0.15** (correlation) and **level-5 ≳ 0.45 ∧ level-2 ≲ 0.10** (directional). Its Sections-affected
field named `pre_registration.md` §9.1, §9.2, §5.1, §6.8, §7.2, §7.6 and a `proposal_v2.tex`
§3.4/§5.1 cascade — but **not Appendix A**, and not `proposal_v2.tex`'s §7.6 paragraph. Both kept
the pre-amendment pair (level-2 ≳ 0.15 ∧ level-5 ≲ 0.05; level-5 ≳ 0.35 ∧ level-2 ≲ 0.10) for
eight days, while §7.6 itself names that pair verbatim as retired.

**Why this is the dangerous location rather than a cosmetic one.** Appendix A is titled *Locked
Hyperparameter Table*. It is the table an implementer transcribes into `configs/registered.yaml`
at OSF lock-in, and it is exactly the failure this project already has a record of: CLAUDE.md
documents the φ-scaling grid sitting stale for a month, after which "Study 2's grid was silently
copied from these superseded values and failed confidently, not loudly". A binding table that
disagrees with its own amendment has a track record here.

No code was affected — the cuts are §9-calibrated and land in `registered.yaml`, correctly absent
pre-lock — so the exposure was entirely at lock-in, which is when it would have been least
recoverable.

**Why the cascade gate did not catch it.** `tests/audit/test_amendment_cascade.py` checks that a
cascade an entry *claims* resolves to a real section. It cannot know a cascade was **owed** and
not claimed. That is a genuine limit of the gate, not a bug in it, and worth stating rather than
quietly fixing: detecting an unclaimed cascade means knowing which documents restate a given
value, which is the analysis itself.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-01 (third entry) — the first reconciliation of §6.9 finds three protocol defects: a primary test outside its own calibration section, battery-wide obligations four subsections forbid, and a degenerate denominator

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by the `review-commitments` lens on `src/gcpsig/alternatives/` (findings K1,
K5, K8), each verified against the protocol text before adoption. This is the **first ever
reconciliation of §6.9**, which is 10 of the 43 commitment-bearing sections in the E1 burn-down.

**Sections affected:** `pre_registration.md` §9.4 (Scope and Per-test power — "four" → "five"),
§7.7 (the Bonferroni divisor, α/4 → α/5), §6.9 preamble (Interpretation framework and
Implementation — both scoped to the primary tests), §6.9.4 item 1 (the missing-trial
denominator). **Cascade — `proposal_v2.tex`: none needed, and for the opposite
reason to the usual one — it was already right where the pre-registration was wrong.** It
states the battery composition as "The **five** primary verdicts are *not* Bonferroni-corrected
as independent tests" (line 331), and states the power gate generically — "Each **primary**
coordinate must reach ≥ 80% power at α = 0.05 … The **exploratory** coordinates are not
power-calibrated and have no gate; they are descriptive by construction" (line 373) — which is
exactly the scoping Defects 1 and 2 introduce into the pre-registration. It names the
data-handling 3-vector (lines 325, 446) but fixes no denominator, so Defect 3 has nothing to
cascade into either. **Cascade — `proposal_study2.tex`: none** — Study 2 runs no
mundane-origin battery.

*(An earlier draft of this field said the proposal "carries no battery composition, no per-test
power gate". That was **false** — it carries both — and the conclusion happened to survive only
because what it carries is already correct. Recorded because a no-cascade claim justified by a
false premise is the defect this log's cascade rule exists for, and it was caught by grepping
the claim rather than by asserting it. The 2026-07-08 amendment evidently did update the
proposal to five primaries; what it missed was §9.4 and §10.)*

*(That sentence is deliberately written without section numbers after the proposal filenames.
`tests/audit/test_amendment_cascade.py` attributes each `§N.M` to the nearest preceding
document name, so listing pre-registration sections while explaining that the proposal lacks
them made the gate read them as claims about the proposal — it flagged three. The gate was
right; the prose was ambiguous.)*

**Measurements affected:** none. No §6.9 measurement exists to disturb: six of the nine battery
tests are unbuilt, and the three built ones (§6.9.4, §6.9.5, §6.9.6) have produced no recorded
result — the archive has been inaccessible for the repository's life and every §6.9 run to date
is a unit-test fixture. The §9.4 power calibration these entries touch has likewise not run.

**Defect 1 — §6.9.9, a primary test, falls outside §9.4, so its §10 demotion trigger was
unreachable.** §9.4 read "Each primary test (§6.9.1–§6.9.4) must achieve ≥ 80% power" and closed
its own scope explicitly: "Exploratory tests (§6.9.5–§6.9.8) are *not* power-calibrated … §9.4
governs only the four primary tests". That is a 4 + 4 partition of a **nine**-test battery.
§6.9.9 — added 2026-07-08, and per §6.9 "Battery composition" the fifth primary — is in neither
list, while §6.9.9 itself states "A power shortfall is a §10 contingency", and §10's bullet
fires on "A primary battery test fails **its §9.4 power target**". §9.4 said it had none.

The 2026-07-08 amendment's own Sections-affected field shows how: it renamed "four primary →
five primary" in §6.9 "Battery composition", cascaded to §7.7's scope paragraph, and stopped.
§9.4 and §10 both hard-coded the four. §7.7's Bonferroni fallback carried the same arithmetic —
α/4 for a battery the protocol elsewhere calls five — and is corrected to α/5 here.

§9.4 now names five primaries and records that §6.9.9's power validation is **self-contained**:
§6.9.9 specifies a synthetic separation of family-structured from random-sign generator (v),
runnable without the tuning set. That is what makes extending §9.4 to it coherent rather than
creating a gate nothing can satisfy.

**Defect 2 — the §6.9 preamble bound *every* test to obligations four of its subsections
forbid.** "Each §6.9 test runs at per-test significance α = 0.05", "Uncorrected p-values are
reported for every test, primary and exploratory", and "Each test … emits a verdict using the
shared envelope in `controls/runners/_verdict.py`" — against §6.9.5–§6.9.8, each of which states
"no pre-committed sharp null" and whose Reporting clauses list effect sizes, CIs and narrative
with no p-value at all. There is no α for them to run at.

The built code has been on the subsections' side all along, and deliberately: `day_of_week.py`
and `spectral_band.py` carry no `rejected`/`passed` field, no `CONTROL_ID` and no verdict
writer, which is *how* their no-gate status is structurally enforced — `alternatives_diagnostics.md`
records it as "Enforced in code, not just intent … a test asserts this". So the wrong fix here
was bolting verdict-emission onto the exploratory modules, which would have dismantled that
enforcement to satisfy a sentence. The preamble is scoped to the primary tests instead.

*(The claims lens found the same contradiction independently, as its finding C4. Two lenses
converging on one defect from opposite directions — code→docs and docs→code — is the strongest
corroboration this process has produced.)*

**Defect 3 — §6.9.4's missing-trial denominator was degenerate and left the roster unfixed.**
"fraction of **(active-egg × second)** cells in the window with null `trial_sum`" is
self-referential: if "active" means "delivered a trial", the missing-trial rate is identically
zero. It must mean roster membership — and the protocol never said which roster. The code
resolves it to whatever egg axis the caller's adapter supplies and **no test pins that**; every
fixture is built on a fixed grid with every egg nominally present, so no test can distinguish
the readings.

The consequence is not hypothetical. On a network-wide union roster spanning 1998–2015, a 2003
window carries dozens of never-installed eggs and this coordinate measures roster membership
rather than data handling — in a **primary** test that is the sole trigger for Outcome 10. The
denominator is now the window's own column axis, with the reason the two coordinates differ
stated rather than left to be re-discovered: coordinate 1 needs a fixed expectation, coordinate
3 (churn) needs the realised active count.

**What none of this changes.** No built code changes. No default, threshold or decision zone
moves. All three are corrections to text that was either unreachable, self-contradictory, or
under-specified, and in every case the implementation was already following the reading now
written down.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-02 — the generic review pass reaches §6.9's constructions: a denominator that cannot see whole-egg outage, a contrast against the wrong baselines, and a periodogram that is not the one §6.9.6 defines

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
Raised by the `/code-review max` generic pass on `review/study1-alternatives` (`f3f2bae`), the pass
`docs/review_process.md` requires on every surface and which the §6.9 round of the preceding day
omitted. Every measurement quoted below was re-run and confirmed by hand before adoption; three
agent claims that failed that check are recorded in `docs/alternatives_protocol_questions_2026-09-02.md` §6.

**Sections affected:** `pre_registration.md` §6.9.4 (Per-window feature item 1), §6.9.5 (Analysis),
§6.9.6 (Analysis and Reporting), §9.4 (the §6.9.4 synthetic injection).
**Cascade — `proposal_v2.tex`: none required, verified clause by clause rather than asserted.**
Its line 325 and line 446 name the data-handling triple ("missing-trial rate, out-of-bound rate,
active-set churn") but fix no *denominator* for any of them, so Decision 1 has nothing to cascade
into. Line 329 names day-of-week and the observable-band spectral comparison as exploratory tests
and gives the Nyquist observability limit, but specifies neither a stratification scheme nor a
periodogram normalisation, so Decisions 2–4 likewise reach nothing. Line 373 states the power gate
generically — "a mechanism-specific synthetic injection sized to the effect-size threshold above" —
and does not fix the injection's *shape*, so extending the injector reaches nothing there either.
**One clause was checked and deliberately left standing:** line 265 justifies the ±0.10 coverage
match on the ground that "low coverage costs precision rather than scale, the $1/\sqrt{N(t)}$
normalisation holding each second's variance at $\approx 1$ however few eggs report". That remains
true of the criterion it justifies; Decision 4 does not contradict it but records that the
justification is specific to statistics built on the network average, and makes the spectral
statistic coverage-invariant by a different route. **Cascade — `proposal_study2.tex`: none** —
Study 2 runs no mundane-origin battery.

**Measurements affected:**
- `docs/alternatives_diagnostics.md` **2026-09-01** (the §6.9 mutation campaign, 267 mutants /
  93% kill rate / 18 equivalent survivors) — **re-run.** Three of the four modules change here, so
  the recorded rate no longer describes the code it names, and several adjudications ("equivalent
  because SAMPLING_HZ is 1.0", the band-edge survivors) are about expressions this entry rewrites.
- `docs/alternatives_diagnostics.md` **2026-06-15** (the archive-only-auxiliary build entry, whose
  "definitions as built" block records the missing-trial denominator, the periodogram and the
  bootstrap scheme) — **superseded.** Its constructions are precisely the ones amended here; the
  entry stays as the dated record of what was built, with a correction note pointing here.
- `docs/phase5_diagnostics.md` **2026-06-15** (the §6.9 archive-dependency partition) —
  **unaffected.** The roster of Decision 1 is derivable from the cleaned archive itself, so
  §6.9.4's "Auxiliary to capture now: none" is unchanged, and no other row moves.

---

### Decision 1 — §6.9.4's missing-trial denominator resolves to the *delivered*-egg axis, which cannot see whole-egg outage

The amendment of the preceding day fixed a degenerate "(active-egg × second)" denominator by
resolving the roster to "the set of eggs the window's own column axis carries (the eggs present in
the cleaned archive for that window's span)". Those two clauses are not the same set, and the
second is not what the code receives. `paths/window.py:525` builds the column axis from eggs that
**delivered at least one trial**:

```python
has_value = df.groupby("egg_id")["trial_sum"].apply(lambda s: s.notna().any())
active_egg_ids = tuple(int(e) for e in sorted(has_value[has_value].index.tolist()))
```

An egg with rows in the span but every `trial_sum` null is dropped from the axis, so numerator and
denominator shrink together and **whole-egg outage moves no coordinate**. Measured: a perfect
10-egg window and one where 5 of 10 eggs delivered nothing all window both return
`[0.0, 0.0, 0.0]`, byte-identical. End to end at B = 1,000, event windows each losing 2 of 10 eggs
to total outage against clean baselines gives **joint linear p = 1.0000, `rejected = False`**, with
event and baseline metric means both exactly `[0, 0, 0]`. The same harness at a 2% *per-cell*
knockout gives p = 0.0010 and rejects.

This is a **primary** test and the sole trigger for Outcome 10, and whole-egg dropout is a more
natural realisation of its own candidate mechanism ("network congestion, packet loss, irregular
trial delivery") than scattered cell loss. §9.4's positive control could not have exposed it:
`inject_event_correlated_missingness` knocks out individual cells and preserves every column, so
the calibration would have certified ≥ 80% power against a geometry the production seam discards.

**Amendment.** §6.9.4 item 1's denominator is the window's **roster** — every egg carrying rows in
the cleaned archive for the window's span, whether or not it delivered a trial — and `Window` now
carries that roster as a field distinct from its delivering-egg column axis. The roster was already
computed one expression earlier (`has_value.index`) and discarded. §9.4's §6.9.4 injection gains a
**whole-egg-outage arm** alongside the per-cell arm; a power claim resting only on the cell-wise
shape does not discharge the gate for a coordinate whose denominator is a roster.

**Also adopted, same seam:** `from_window` refuses a window whose `out_of_bound` mask has been
stripped by the §8 fixed-robustness arm (`Window.without_out_of_bound()`). That arm drove
coordinate 2 to identically zero — `[0.000000, 0.019583, 0.000000]` on the primary arm against
`[0.019583, 0.000000, 0.039666]` on the §8 arm — which is the state the C1 fix of the preceding day
was written to make unreachable, reached by the protocol-sanctioned route instead of by
`np.zeros_like`. The existing guard's own argument ("an all-false mask is indistinguishable from
'the archive reported no out-of-bound trials'") applies unchanged.

### Decision 2 — §6.9.5 restricts **both** arms to the stratum

§6.9.5's Analysis clause says "Per-stratum effect size via the Test A statistic (§6.1) restricted
to each stratum" without saying which arm is restricted. The implementation restricted the event
arm and contrasted every stratum against the **whole** baseline pool.

The protocol's own justification decides it. §6.9.5 is exploratory partly because "baselines are
already day-of-week-matched … so this does not probe an uncontrolled primary-analysis confound" —
a premise that is false under pooling, where the weekend stratum's events are compared against a
pool that is roughly five-sevenths weekday. The per-event matching §4.5 performs was being
discarded at the API boundary, `run_day_of_week_analysis` taking a flat sequence with no
event↔baseline pairing.

Measured on a substrate with a weekday/weekend difference present in **both** arms and **no event
effect at all**, over 5 trials against a true contrast of zero: pooled baselines give a mean
contrast of **−0.0158**, stratified baselines **+0.0016** — roughly a tenfold bias, affecting both
of §6.9.5's implemented reporting items.

**Amendment.** §6.9.5's Analysis clause states explicitly that the Test A statistic is restricted
to the stratum on **both** arms, each event's §4.5-matched baselines travelling with it, and the
entry point carries the pairing rather than a flat baseline sequence.

### Decision 3 — the periodogram is normalised as §6.9.6 already defines it (conformance, not a rule change)

§6.9.6's Analysis clause defines the object it wants: "the periodogram being the empirical power
spectral density: variance decomposed by frequency, **the area under it equalling the series
variance**". That is an explicit Parseval normalisation. The implementation computed
`|rfft(z)|² / n_seconds`, whose area is **N/2 × the series variance** — measured at 129.07, 450.47
and 900.39 times the variance for N = 256, 900 and 1800.

**No rule changes.** This entry exists because the *reported scale* of every §6.9.6 band power
changes, and because the same defect is the cause of a second one: since the area grows with N, so
does band power, measured as a constant `high/T` of 0.3982 / 0.4002 / 0.3997 / 0.4001 at
T = 450 / 600 / 900 / 1800. With identical physics, 900 s events against 600 s baselines returned
all three band CIs excluding zero — a fabricated ~50% "event excess". A variance-decomposing
periodogram is length-invariant, so conforming to the clause removes the window-length hazard
rather than requiring a separate equal-duration guard.

### Decision 4 — §6.9.6 reports band **shares**, not absolute band powers

Even under Decision 3, band power tracks each egg's within-window coverage, because `z_score`
imputes NaN → 0 and the imputed series genuinely carries less variance. Measured with every egg
active (so this is not the separate active-egg-mask defect), same roster and same length: band
powers fall to ratios of [0.966, 0.930, 0.951] at coverage 0.95, [0.802, 0.783, 0.802] at 0.80 and
[0.500, 0.493, 0.501] at 0.50.

§4.5 matches coverage only to ±0.10, and at an imbalance of 0.08 — *inside* the allowance — 40
event windows at 92% coverage against 40 baselines at 100% on identical physics returned
`low −0.3744 (−0.5500, −0.1910)`, `mid −3.5406 (−4.0923, −2.9738)`,
`high −15.3797 (−16.6468, −14.0785)`: all three CIs strictly below zero. The tolerance's stated
justification does not cover this consumer — it rests on the §5.1 network average holding each
second's variance at ≈ 1, and `window_band_powers` does not use the network average. And the
imbalance is not random: if dropout is event-correlated, which is the hypothesis §6.9.4 tests one
subsection earlier, it is systematic and signed.

**Amendment.** §6.9.6's Reporting clause makes the **band share** — band power divided by total
non-DC power — the reported quantity, with absolute band powers reported alongside. A ratio is
coverage-invariant to first order, and §6.9.6's stated purpose is *localisation* ("its
*localisation* in frequency … constrains the mediating mechanism"), which a share answers directly
and an absolute power does not. Tightening §4.5's tolerance for one exploratory test was considered
and rejected: it bounds the bias rather than removing it, and re-opens a matching criterion serving
the headline path to serve the least load-bearing test in the battery.

**What none of this changes.** No decision threshold, no α, no B, no φ-scaling constant, no
signature depth, no outcome rule. Decisions 1 and 2 change what two coordinates *measure*;
Decision 3 brings an implementation to a clause already written; Decision 4 changes a reported
quantity's normalisation. No §6.9 result exists to be re-reported: six of the nine battery tests
are unbuilt and the three built ones have produced no verdict, the archive having been inaccessible
for the repository's life.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

## 2026-09-04 — an eighth salience axis: the market family, frozen before either of its inputs existed

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
The GCP data server has been inaccessible since ~2026-05 (`proposal_study2.tex` `sec:data-gcp`),
and no market data has been pulled for this project. The measure specification therefore precedes
**both** of its inputs, which is the only condition under which this addition is legitimate at all.

**Why now, and why the timing is the whole argument.** The axis was raised by the supervisor on
2026-09-04 while discussing the HPC application. Adding a data source on a supervisor's suggestion,
mid-application, is precisely the forking-path shape `sec:boundary-status` exists to refuse — the
addition is defensible *only* because nothing is unblinded and the pre-RNG freeze window is still
open. Translation B set the precedent (frozen 2026-07-07, before any theme data existed to consume);
this follows it, and the spec was written the same day the idea was raised for that reason. Had the
archive returned first, the honest course would have been to drop the axis rather than run it
half-committed, and that is recorded here as the counterfactual it was.

**What it is.** A **market family** carrying two constructs built separately rather than pre-blended,
on the same principle as the attention family's four: *volatility* V(b), a per-bin Parkinson range
estimate over a frozen twelve-instrument panel, combined by cross-sectional median and de-diurnalised;
and *coherence* C(b), the off-diagonal mean of the trailing-24 h cross-asset return correlation matrix,
reduced by the same three statistics `sec:pipeline-structure` applies to the cross-egg matrix. It is
the only salience axis in the study whose inputs are not news. Authoritative spec:
`docs/study2_market_arm_measure_spec.md` (FROZEN 2026-09-04); design record:
`docs/gcp3_exploratory_design_notes.md` §18.

**Sections affected:** `proposal_study2.tex` — `sec:data-gcp` (the 2015–2026 restriction is now
named as a cost, not a definition), new `sec:data-market`, `sec:families-layers` (the three
cross-cutting rules are scoped to the GDELT families, with the market analogues named),
`sec:families-six`, new `sec:families-market`, `sec:families-contrasts` (a seventh and eighth
contrast), `sec:families-deferred` (five build-deferred artifacts become six), `sec:threats-cross`
(the business-hours confound), `sec:boundary-commit` (two new ledger items; the contrast count
six → eight), `sec:compute`, and new App. A.8. **Cascade — `proposal_v2.tex`: none** — Study 1 runs
no salience sweep and has no family set; the market family exists only inside Study 2's instrument.
**Cascade — `pre_registration.md`: none** — it is Study-1-only, and Study 2 has no separate
pre-registration, `proposal_study2.tex` being its sole binding document.

**Measurements affected:** none. No existing construction changes. The six families, the
content-novelty spoke, the signature object, the sub-path partition, the strata, the sweep engine,
the permutation null and the verdict framework are all untouched; the market family adds orderings
of the same bins and reads them through the same two batteries. No dated diagnostics entry anywhere
in the project describes a construction this entry disturbs, so there is nothing to re-run,
supersede or mark unmeasured.

**One correction folded in, disclosed rather than slipped through.** `sec:compute` read "roughly ten
thousand CPU-hours and one thousand GPU-hours"; both figures had been superseded by the compute
audit and neither was corrected at the time. The section now states the audited request — 58,000 CPU
core-hours and 300 GPU-hours per year against an audited need of ~26,100 core-hours — and says
explicitly that the GPU figure moved *down* by more than three hundredfold, the signature precompute
needing about three GPU-hours rather than a thousand. This correction is independent of the market
family and is recorded so it is not mistaken for part of it.

**What is deliberately NOT amended.** The 1998–2015 **extension** — the structural motivation for
the whole axis, since Study 2 otherwise discards ~17 of the archive's ~28 years, including every year
in which a GCP claim was made — is frozen as *method* in spec §7 and left **unscheduled**. It needs
signature computation over ~2.5× the bins (~390k → ~970k), which is not in the submitted allocation.
Freezing the method now is what keeps it pre-registered rather than post-hoc if it is later funded;
scheduling it would be a second amendment with its own compute cascade.

**Registry:** `s2-r8-market-family` and `s2-08f-announcement-calendar` added as `absent` — nothing is
built, and the gate fails on false claims, never on honest annotated absence.

---

---

## 2026-09-07 — three reported §6.9 intervals do not cover at their nominal rate, and two of them fail one-directionally toward asserting an effect

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by `review-invariants`, the E3 lens built the same day, run against
`f004937` as a **power test of the new review roster** rather than as a review round; it was
given no closed-findings list and told to treat the surface as unreviewed. All three were
re-verified by hand before adoption — one of them did *not* reproduce on the first attempt and
the reason is recorded below, because the reason is the finding.

**Sections affected:** `pre_registration.md` §6.9.5 (Analysis — a bootstrap convention, scoped
to every effect-size bootstrap CI this protocol reports), §6.9.4 (Reporting — a second interval
and a zero-cell correction).
**Cascade — `proposal_v2.tex`: none required, and the check widened the amendment rather than
closing it.** Its line 372 fixes a block length for the Phase-4 *enrichment* bootstrap, a
different construction; lines 466–467 use "the effect-size 95% bootstrap CI" in a §7.4 decision
rule but do not specify how it is computed, so nothing there contradicts the convention. That
clause is why the convention is written protocol-wide rather than scoped to the battery alone —
see Decision 1.
**Cascade — `proposal_study2.tex`: none** — Study 2 runs no mundane-origin battery.

**Measurements affected:**
- `docs/alternatives_diagnostics.md` **2026-09-07** (the third §6.9 mutation campaign, 318
  mutants / 92%) — **re-run.** Two of the three modules change here.
- `docs/roster_power_test_2026-09-07.md` — **basis.** This entry adopts its findings; it is the
  measurement, not a casualty of it.
- No other dated entry is disturbed: §6.9 has produced no recorded result, six of the nine
  battery tests are unbuilt, and the archive has been inaccessible for the repository's life.

---

### Decision 1 — the bootstrap resampled with replacement into an *unbiased* estimator

`linear_mmd_squared` is the unbiased MMD²: it removes the `i = i′` diagonal but not
**duplicated rows**. Resampling with replacement puts ties back, and the ties restore exactly
the bias the estimator exists to remove. The shift is `tr(Σ̂_X)/n`, confirmed to four
significant figures across five configurations and at production dimension (1364-dim φ-weighted
signatures).

Measured on null data where the true per-stratum MMD² is zero, the reported CI excluded zero
**from above**:

| n | before | after correction |
|---|---|---|
| 4 | 27.7% | 10.0% |
| 8 | 16.0% | **2.0%** |
| 20 | 7.0% | **2.0%** |

against a nominal 2.5% — and every miss was one-directional, toward asserting an effect. Hence
also the **n ≥ 8 floor**: at n = 4 a 10% residual remains and no interval there is honest, so
the stratum reports its point estimate and a *CI withheld (underpowered)* note. The seven-way
scheme §6.9.5 permits is exactly where strata that small arise.

**The intuitive fix was measured and rejected.** Resampling *both* arms gives 20.7% / 12.7% /
7.0% — barely better — because ties inflate the `K_yy` term as well as `K_xx` and both push
MMD² up, so the errors compound rather than cancel. Recorded because it is the obvious thing to
try and it does not work.

**Scoped protocol-wide, not to §6.9.5.** `proposal_v2.tex` lines 466–467 split two §7.4
outcomes on whether "the effect-size 95% bootstrap CI contains zero" — so an upward-biased
interval moves cases from *Clean null* into *Inconclusive (power/estimation tension)*,
systematically **away from declaring a null**, which is the direction that flatters the
hypothesis. That interval is not implemented: `supervised/test_d.py`'s `_decision_zone` returns
`clean_null` for every p ≥ 0.20 with no CI consulted, leaving the Inconclusive cell unreachable.
Writing the convention now means it is built right rather than corrected later. **Building it is
a `supervised/` matter and is deliberately out of scope here.**

### Decision 2 — the out-of-bound Poisson interval assumes a dispersion its own clause contradicts

`√(1/k_e + 1/k_b)` is the log rate-ratio standard error for **independent** Poisson counts.
Out-of-bound means `|sum − 100| ≥ 45`, about 6.4σ for Binomial(200, ½), so essentially every
flag is a hardware fault — and faults persist across consecutive seconds. §6.9.4 anticipates
this in the same sentence that mandates the interval: "its clustering, if any, is itself
informative."

Measured with both arms drawn from one process, so the true ratio is 1:

| flag process | var/mean | Poisson CI | window bootstrap |
|---|---|---|---|
| independent cells | 1.02 | 95.0% | 92.3% |
| overdispersed (bursts) | 50.5 | **25.0%** | **95.3%** |

**Both intervals are now reported.** The Poisson one because this clause names it; a
window-level bootstrap alongside it because that is valid under clustering — and **the gap
between them measures the dispersion** the clause already calls informative. Amending the method
outright was rejected: we cannot measure the real archive's dispersion to justify replacing a
named method while the archive is inaccessible.

*(Verification note, recorded because it nearly went the other way. My first reproduction did
**not** confirm this — 97.2%, no defect. I had clustered flags **within** each window while
leaving the per-window count Poisson, which preserves the aggregate distribution the interval
actually consumes. The defect needs overdispersion **across** windows. A finding whose
reproduction depends on which of two plausible dispersion models you build is one that should be
recorded with the model, not just the number.)*

### Decision 3 — the rate ratio collided on its two most different inputs

`rate_ratio` was gated on a non-zero baseline rate, so **450 out-of-bound flags entirely in the
event arm** and **no flags anywhere** both reported `rate_ratio=None, ci=(None, None)` —
byte-identical. The first is the strongest archive-corruption evidence this metric can carry;
`k_b = 0` is the *expected* state of a rare-event baseline. A degenerate input returning the
healthiest-looking output, in the statistic §6.9.4 names as its diagnostic.

The **Haldane–Anscombe correction** (½ added to each cell) makes both estimable and
distinguishable: all-event now reports a ratio of 901 with a lower bound of 56, and no-flags
reports ≈1. The cost is a small shrinkage toward 1 at large counts, which is the standard trade
for a defined estimator at a zero cell.

**What none of this changes.** No decision threshold, no α, no B, no φ-scaling constant, no
signature depth, no outcome rule. Three reported intervals are brought to their nominal
coverage, one reported quantity becomes estimable where it was undefined, and one convention is
written down before the code that will need it is built. No §6.9 result exists to be
re-reported.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

---

## 2026-09-08 (second entry) — §6.7 D² excludes unmeasured cells: an archive gap was manufacturing the Outcome-8 nonlinear signature

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by the E3 lens of the `network/` code-review round, on synthetic null data,
and reproduced end-to-end through `build_window`.

**Sections affected:** `pre_registration.md` §6.7 (the *Exploratory — nature of the coupling
(D²)* paragraph). **No cascade to either binding proposal, and the reason is narrower than
"the proposal does not mention this".** `proposal_v2.tex` **does** carry D² — line 293's
2026-07-14 erratum names "the squared-increment matrix $D^{(2)}$ (the nonlinear locus)" and
states its purpose, "a null level 1 alongside a present level 2 signals *purely nonlinear*
coupling". Both sentences are true before and after this entry: what changes is **which
seconds enter the statistic**, which the proposal does not state at any point. Verified by
grep — `proposal_v2.tex` contains no occurrence of `valid_mask`, `coverage`, `imputed`, or any
per-second inclusion rule for D², and `proposal_study2.tex` has no Phase-5 D² at all.

**Measurements affected:** `docs/phase5_diagnostics.md` 2026-06-14 — **unaffected**, the
founding A0 (iv)-vs-(iii) discrimination (+2.1/+7.7/+14.8/+22.7σ across σ_logsd, blind to (iii)
at +0.0σ/+0.1σ) and the raw-K⁽²⁾ conflation result, run on §6.8 generator output at full
coverage. `docs/phase5_diagnostics.md` 2026-06-15 — **unaffected**, the §6.8.1/§6.8.2 control
battery through Phase 5, C⁽¹⁾ headline and D⁽²⁾ arm, full coverage.
`docs/phase5_diagnostics.md` 2026-06-25 — **unaffected**, the M_b primary correction, which
records D⁽²⁾ as unchanged by that entry, full coverage. `docs/phase5_diagnostics.md`
2026-08-19 — **unaffected**, the route-(c) comparison in which D⁽²⁾ scores 30.3× M_b on
generator (iv), full coverage. `docs/phase5_diagnostics.md` 2026-09-08 (second entry) —
**basis**, the measurement this amendment rests on.

`unaffected` here is **verified, not asserted**, and the verification is the same fact that makes
the change safe: at full coverage the restriction selects every second, so the statistic is
**byte-identical**. Measured `max |old − new| = 0.000e+00` across all four §6.8 generators
(null, (ii) ρ=0.3, (iii) variance_scale=3, (iv) σ_logsd=0.4) × N ∈ {6, 30} × 8 seeds each. Every
recorded D² measurement was made at full coverage, which is a property of the harness rather
than an assumption: no §6.8 generator emits NaN (checked, all five), and
`controls/runners/power_sweep.py:1720` states it — "`valid_mask = True` everywhere since
synthetic data has no NaN". No number on any page moves.

**What was wrong.** §5.1's NaN→0 imputation is locked and correct *for the path increment* —
"null trials carry zero contribution" (`phase2_diagnostics.md`). Phase 5 applied it inside D²,
where it is not neutral. With `u_i(t) = z_i(t)² − ⟨z_i²⟩`, an imputed second contributes
`−⟨z_i²⟩` — and an archive gap is a **whole missing second**, so the identical value lands on
**every egg simultaneously**. That is a deterministic rank-1 positive common factor across
eggs, which is exactly what generator (iv) constructs. Closed form for the induced off-diagonal
mean, N- and T-independent: `c(1−c) / [c(2+(1−c)²) + (1−c)c²]`.

Measured through `run_phase5`, **both arms pure null**, 20 v 20 windows, T = 900 s, B = 1000,
separations in sd units for a 20-window contrast (noise floor 0.08–0.30):

| coverage imbalance | D² separation, N = 30 | N = 65 |
|---|---|---|
| 0.001 | 0.99 | 2.34 |
| 0.010 | 9.88 | 21.58 |
| 0.100 | 89.23 | 191.09 |

At a **1 %** imbalance — one tenth of §4.5 criterion 5's ±0.10 allowance — D²'s p-value is at
its floor `1/(B+1)` with no effect present, and the shift it produces is the same order as
generator (iv) at σ_logsd = 0.10, the generator that **calibrates this arm**. §6.7 makes D² "the
principled locus for the nonlinear reading of Outcome 8 … a null M_b primary alongside a present
D² indicates purely-nonlinear coupling"; M_b's off-diagonal mean is coverage-unbiased, so an
archive gap produced **precisely that conjunction** on its own.

**Why §4.5's tolerance did not already cover it.** §4.5's ±0.10 is justified on the §5.1 network
average dividing by the *pre-imputation* √N(t), "so each second keeps variance ≈ 1" — a property
of the network-**average** path. Phase 5 uses the raw per-egg z-series and never forms that
average. The 2026-09-02 §6.9.3 Decision 4 amendment made this exact observation and cascaded it
into **band power only**; §6.7 is the other family built off the raw per-egg series.

**The change.** D² is computed with **unmeasured cells excluded**: each egg is de-meaned over
its own measured seconds, and a cell contributes to no cross-product where either egg is
unmeasured. That takes the N = 65 / 0.10-shared-imbalance separation from **191.09 to 0.07** —
the contamination is removed, not bounded.

> **Correction, same day (`network/` round 4, seams lens).** This entry was first written with
> the exclusion applied **per second** — dropping every second at which any egg was unmeasured.
> That is correct only if gaps are shared, and the archive's are not. On the one real day
> (`tests/fixtures/basketdata-1998-08-21.csv`, the sanctioned fixture; read here for
> missingness *structure*, which indicates nothing about where an effect sits) cell coverage is
> 0.9171 while **fully-measured seconds are 0.7007**, against ∏ᵢcᵢ = 0.7057 — the independence
> prediction — and **no** second lacks every egg. Retention under a per-second rule is cᴺ: at
> N = 65, c = 0.9171 that is **6 of 900 seconds**, and the D⁽²⁾ it returned there was
> **+0.0187** — a *larger* artefact than leaving the imputation in place (−0.000002). The
> per-second rule was measured only against the shared-gap model, which is the model that
> motivated it; the seams lens found it by asking what the *producer* (`build_window`,
> `clean.py`'s per-egg rotten-mask periods) actually guarantees. Per-cell exclusion fixes the
> shared-gap case identically (−0.000249 at c = 0.90, against −0.000322 for the per-second
> rule and +0.048102 unfixed), costs no other egg's data, and is still byte-identical at full
> coverage. A singly-unmeasured cell never needed excluding for *bias* — its cross-product with
> a measured cell has zero expectation — which is why the per-cell-missingness control saw no
> effect; it is excluded because it is not a measurement.

**What this deliberately does NOT change, and why.** M_b keeps every second. That is a
measurement, not an oversight: M_b's off-diagonal mean was never contaminated (separation 0.11
at a 0.10 imbalance), and its **spectral** summaries are biased by the *effective sample* c·T
rather than by the imputation, so dropping the same seconds moves them by nothing — participation
ratio separation 11.76 → 11.79. `PR = N / (1 + (N−1)/(c·T))` on null data, exact to four
significant figures. That half is a **live, unclosed protocol gap**: a coverage tolerance for the
spectral summaries is owed at §9, the synthetic measurement puts its onset between 0.002 (at the
noise floor) and 0.010 (clearly real), and no cut is moved here. Recorded as
`s1-phase5-coverage-matching`, status `absent`, with `Phase5Result.event_coverage` /
`baseline_coverage` shipped as disclosure in the meantime.

**Reason.** D² is the *only* locus §6.7 gives for Outcome 8's nonlinear branch, and it was
reporting that branch from missing data.

> **Correction, same day (`network/` round 4, seams lens).** This paragraph first read "D² is
> exploratory and **gates no outcome** (§12.1), so the stakes are interpretive rather than
> confirmatory", and that understated the change's risk posture. §12.1's scoping is true of the
> *ledger entry* — D²'s reported p-value gates nothing. It is **not** true of D²'s
> **calibration stream**: `uniformity.py:597` computes `phase5_passed = bool(joint_ks.passed and
> d2_ks.passed)`, and `aggregator.py:426,430` demote **§7.4 Outcomes 1, 6 and 8** when that flag
> is false — the aggregator's own comment calls it "where 8's null-side control finally lives".
> So a D² construction change is priced against three named outcomes, not against interpretive
> stakes. The justification-does-not-transfer pattern, in the entry that fixes an instance of it. The fix removes a construction artefact rather
than moving a threshold, needs no number, and is byte-identical wherever the data are complete.
Pre-lock, DRAFT.


## 2026-09-08 — the Bonferroni divisor was made unconditional against its own definition, and the 2026-09-01 cascade stopped three sections short

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not
OSF-locked. Found by the first row-by-row reconciliation of **Appendix A** against the sections
it cites, which became possible only on 2026-09-08: the registry's classification universe had
been *numbered* headings, so Appendix A was outside the E1 denominator entirely, and its scope
gate then had no citation form that could discharge an unnumbered section. Both were fixed in
the `audit/` review round (`64c2784`, `da787d8`). 71 of the table's 72 rows reconciled; this
entry is the 72nd.

**Sections affected:** `pre_registration.md` §7.7 (the Bonferroni divisor, its justification
prose, and attribution rule 4), §9.4 (the fallback parenthetical), §10 (the contingency that
adopts the fallback), and Appendix A (the Locked Hyperparameter Table row). **No cascade to
either binding proposal, and the reason is narrower than "the proposal does not mention this".**
`proposal_v2.tex` *does* carry the primary-test count — "The five primary verdicts are \emph{not}
Bonferroni-corrected as independent tests" (line 331) — and that sentence is correct both before
and after this entry, because the battery still has five primary tests; what changed is how many
are *engaged* for a given base outcome, which the proposal does not state. What the proposal does
not carry is the **divisor**: it delegates it, saying of the fallback only that "family-wise
correction is applied instead… Both responses are specified in the pre-registration". Verified by
grep: zero occurrences of `0.0125`, `0.010`, `α/4` or `α/5` in either proposal, and
`proposal_study2.tex` has no §6.9 battery at all.

**What was wrong.** The 2026-09-01 (third entry) amendment made §6.9.9 the **fifth** primary
test and changed §7.7's Bonferroni fallback from α/4 = 0.0125 to α/5 = 0.010. Its own
"Sections affected" field records `§9.4 … "four" → "five"` and `§7.7 (the Bonferroni divisor,
α/4 → α/5)`. §9.4's *scope and power* statements were updated; its fallback parenthetical was
not. Nor were §10's contingency, §7.7's justification prose, §7.7's attribution rule 4, or
Appendix A. So four places continued to state α/4 = 0.0125 or "all four primary tests" after
the amendment that superseded them, and §9.4 contradicted §7.7 numerically **inside the section
that adopts the fallback**.

**The deeper error, and why this is not merely a stale-value fix.** §7.7 defined the divisor as
"the count of primary tests entering the attribution rules" and then fixed it at 5
unconditionally — but §6.9.9 is "engaged **only for a base Outcome 8**" (§6.9 preamble, and
§7.7's own Outcome-8 routing). The count is therefore **4 for a non-Outcome-8 base and 5 for a
base Outcome 8**, and the clause contradicted its own definition one sentence later. The
2026-09-01 change was right that the divisor had moved and wrong that it had moved to a
constant.

**Original text (§7.7):** "…the protocol falls back to Bonferroni control at α/5 = 0.010 per
primary test for the attribution rules (α/4 = 0.0125 until 2026-09-01, from before §6.9.9
became the fifth primary; the divisor is the count of primary tests entering the attribution
rules), with the fallback flagged as a §10 contingency."

**Amended text (§7.7):** "…the protocol falls back to Bonferroni control per primary test for
the attribution rules, with the fallback flagged as a §10 contingency. **The divisor is the
count of primary tests actually engaged, which is conditional:** α/4 = 0.0125 for a base
outcome other than 8, and α/5 = 0.010 for a base Outcome 8, because §6.9.9 is engaged only for
a base Outcome 8 (§6.9 preamble, and the Outcome-8 routing above)."

§9.4, §10 and Appendix A now carry the conditional divisor rather than a single number.
§7.7's justification prose names which tests are engaged instead of counting them, and
attribution rule 4 reads "every *engaged* primary test not-supported — §6.9.1–§6.9.4, and
§6.9.9 in addition where the base outcome is 8" rather than "all four primary tests
not-supported", which was under-specified precisely where it named Outcome 8 as an example.

**Reason.** A divisor that disagrees with its own definition cannot be transcribed correctly,
and Appendix A is the table an implementer transcribes. The failure mode is the one this log
already has a record of: a cascade booked as discharged, its "Sections affected" field naming a
section it only partly reached. The reconciliation that found it is now the standing check —
`tests/audit/test_appendix_a.py` holds every Appendix A row to a resolvable citation.

**Measurements affected:** none. No §6.9 attribution has been computed: six of the nine battery
tests are unbuilt, the §7.7 attribution rules are `implemented_unwired` in
`docs/commitment_registry.yaml` (no runner feeds them), and the joint false-positive rate this
fallback is conditioned on is a §9.4 calibration that has not been run. The fallback has never
been adopted, so no reported number used either divisor.

## 2026-09-11 — the binding proposal states "three cross-cutting rules" twice, naming five distinct rules, and the pre-committed ledger transcribed the superseded triple

**Status of analysis at time of amendment:** none run on the real archive for Study 2's
inference layer — the GCP RNG archive has been inaccessible since ~2026-05
(`proposal_study2.tex` §3.2), so no sweep, no permutation and no verdict has been computed.
The L2 salience artifact exists (389,856 bins × 49 columns) and **all five rules are
implemented in it**; what was wrong was the document's count of its own commitments, not the
code. Found by the first commitments-lens reconciliation of `sec:families-layers` and
`sec:data-binning`, in the `l2/` chunk-1 review round.

**Sections affected:** `proposal_study2.tex` `sec:families-layers` (both cross-cutting-rule
paragraphs) and `sec:boundary-commit` item 2 (the pre-committed ledger's enumeration of them).
This **is** the binding Study-2 proposal — there is no separate Study-2 pre-registration — so
the cascade begins and ends in this document. **No cascade to `proposal_v2.tex` or
`pre_registration.md`:** both are Study-1 documents that do not describe the GDELT salience
families at all, verified by grep — zero occurrences of `cross-cutting`, `rankable`,
`de-diurnalis`, `declustering` or `salience famil` in either.

**What was wrong.** `sec:families-layers` contained **two** paragraphs, each opening with a
claim that three cross-cutting rules apply to every family, and each naming a **different**
triple:

- *"Three cross-cutting rules apply to every family…"* → **the rankable universe**, **ties at
  the threshold**, the anniversary filter.
- *"Three rules cut across all six families."* → event declustering, the anniversary filter,
  **the de-diurnalisation rule**.

Five distinct rules across the two lists, overlapping only on the anniversary filter, which was
therefore stated twice — once in full and once in a shorter form. `git log -S` settles which
enumeration is the fossil: the second is from `74fb8c3`, the original Study-2 proposal commit;
the first was added by `85c3135`, the 2026-08-07 multi-agent review of this proposal, **which
did not remove the paragraph it superseded**. *(Corrected 2026-09-12: this read "2026-08-16". That
is the date of the review of `proposal_v2.tex`, the Study-1 document; `85c3135` closed
`docs/proposal_study2_review_2026-08-07.md`. Found by the `l2/` chunk-2 claims lens.)*

The consequence is not cosmetic, because `sec:boundary-commit` item 2 — a *pre-committed
ledger* item, the list a reader checks a commitment against — transcribed the **fossil** triple:
"the cross-cutting rules --- event declustering, the anniversary filter, the de-diurnalisation
rule". `docs/commitment_registry.yaml` then implemented exactly that triple (`s2-02a`,
`s2-02b`, `s2-02c`), plus `s2-02e` for the tie rule which `sec:families-layers` names directly.
**The rankable universe had no registry entry of any status** until this round filed
`s2-l2-01`, and it is the most consequential of the five: it is the rule that keeps a missing
GDELT file *excluded* rather than scored zero, and scoring it zero would place it in the bottom
tail of a family's ranking — "a claim about the world rather than about the data", in the
proposal's own words. Its consumption half (`s2-l2-03`, DEFINED-only ranking, selection and
permutation) is the pin on which the matched permutation null's calibration rests.

**Original text (`sec:families-layers`, opening of the rules block):** "Three cross-cutting
rules apply to every family, and each is stated once here rather than per-family."

**Amended text:** "Five cross-cutting rules apply to every family, and each is stated once here
rather than per-family --- the three named immediately below, and two more at the close of this
section."

**Original text (`sec:families-layers`, closing paragraph):** "Three rules cut across all six
families. They are stated in GDELT's terms because all six read GDELT; the market family of
Section~\ref{sec:families-market} is subject to the same three principles under market-side
analogues… First, where a measure is event-based, the unit is the real-world event… Second, an
\emph{anniversary filter} removes commemorative re-coverage… Third, the \emph{de-diurnalisation
rule}: …"

**Amended text:** "The remaining two are stated in GDELT's terms because all six families read
GDELT; the market family of Section~\ref{sec:families-market} is subject to all five principles
under market-side analogues… First, \emph{event declustering}: where a measure is event-based,
the unit is the real-world event… Second, the \emph{de-diurnalisation rule}: …" — the
anniversary filter's second, shorter statement is removed, so each rule is now stated exactly
once, which is what the block claims of itself.

**Original text (`sec:boundary-commit` item 2):** "the three-layer construction and the
cross-cutting rules --- event declustering, the anniversary filter, the de-diurnalisation rule
(Section~\ref{sec:families-layers});"

**Amended text:** "the three-layer construction and the five cross-cutting rules --- the
rankable universe, the tie rule at the threshold, event declustering, the anniversary filter,
and the de-diurnalisation rule (Section~\ref{sec:families-layers});"

**Reason.** The ledger is what makes a pre-commitment checkable, and an under-stated ledger is
not a smaller commitment — it is an unverifiable one. This is the failure class this project
already has a record of, in the direction that is easiest to miss: not a document disagreeing
with its code (the code implements all five rules correctly), but a document disagreeing with
**itself** about how many commitments it makes, so that a registry built faithfully from the
ledger inherits the omission. It is the same shape as the φ-grid staleness recorded in
`CLAUDE.md` — "a binding document that disagrees with its own amendment is a defect with a
track record" — and the same shape as the 2026-07-08 cascade booked as discharged against the
wrong section. The tightening direction is the safe one: this entry adds two rules to the
pre-committed ledger and removes none.

**Measurements affected:** `docs/study2_l2_diagnostics.md` 2026-06-22 — **unaffected**. That is
the entry whose Decision 2 froze the six-state taxonomy and Decision 4 the RNG-join key, and it
is where the rankable-universe rule has been written down in full since before any L2 existed;
this amendment brings the *proposal's* enumeration into line with it, so the mechanism the
measurement used is unchanged and the numbers it records (the sampled-L1 state distributions)
were computed under exactly the construction now described. No construction, threshold,
denominator or decision cut moves anywhere in this entry, so no other dated measurement is
disturbed: the change is to a count of rules and to the removal of a duplicated statement of
one of them.

## 2026-09-12 — a `sec:data-binning` sentence was split by an insertion, leaving its second half after a full stop

**Status of analysis at time of amendment:** none run on the real archive for Study 2's
inference layer — the GCP RNG archive has been inaccessible since ~2026-05, so no sweep, no
permutation and no verdict has been computed. **Editorial: no rule, construction, threshold or
commitment changes.** Found in the `l2/` chunk-2 review round, while verifying a commitments-lens
finding that quotes the same paragraph.

**Sections affected:** `proposal_study2.tex` `sec:data-binning` (one paragraph). This **is** the
binding Study-2 proposal, so the cascade begins and ends in this document. **No cascade to
`proposal_v2.tex` or `pre_registration.md`:** both are Study-1 documents, and neither contains
`scorable` or the restored clause, verified by grep.

**What was wrong.** The original Study-2 proposal (`74fb8c3`) had one sentence: the RNG side
supplies 900 one-second samples, *while the GDELT side supplies the records timestamped in that
interval*. The 2026-08-07 multi-agent review of this proposal (`85c3135`) inserted the RNG-side
bin-inclusion rule, recorded in its own amendment (2026-08-07, third entry, item 4), between the
two halves of that sentence rather than after it. *(This entry first dated that review
2026-08-16, copying an error from the 2026-09-11 entry above, and counted the elided sentences as
four; both corrected the same day by the `l2/` chunk-2 claims lens.)* The second half was left at the end of the paragraph,
lowercase, after the full stop of the inclusion rule's last sentence, and has read that way in
the rendered PDF since.

**Original text:** "Within a bin, the RNG side supplies 900 one-second samples --- the
network-aggregate path that becomes the signature --- subject to an inclusion rule that mirrors
the GDELT side's. [three sentences of the inclusion rule] Excluded bins are recorded with their
reason and their count is reported, so that a curve computed on a heavily-gapped era is visible
as such. while the GDELT side supplies the records timestamped in that interval, from which the
salience score is computed."

**Amended text:** "Within a bin, the RNG side supplies 900 one-second samples --- the
network-aggregate path that becomes the signature --- while the GDELT side supplies the records
timestamped in that interval, from which the salience score is computed. The RNG samples are
subject to an inclusion rule that mirrors the GDELT side's. [the same three sentences, unchanged]
Excluded bins are recorded with their reason and their count is reported, so that a curve
computed on a heavily-gapped era is visible as such."

**Reason.** A binding document should parse. The inclusion rule's content, its position after
the samples it governs, and every other word of the paragraph are unchanged; the only added words
are "The RNG samples are", which the restored sentence boundary requires.

**Measurements affected:** none. No construction, threshold, denominator or decision rule moves,
so no dated measurement is disturbed.

## 2026-09-13 — the pre-committed ledger omitted the corpus and the bin, and Appendix C's anniversary row omitted the Event-side field

**Status of analysis at time of amendment:** none run on the real archive for Study 2's
inference layer — the GCP RNG archive has been inaccessible since ~2026-05, so no sweep, no
permutation and no verdict has been computed. **Editorial: no rule, construction, threshold or
commitment changes.** Both items restate rules the binding text already fixes elsewhere. Found by
the `acquisition/` chunk-1 commitments lens (finding K4), and while verifying its finding K5
(finding K7).

**Sections affected:** `proposal_study2.tex` `sec:boundary-commit` (the pre-committed ledger)
and `app:gdelt` (one table row). This **is** the binding Study-2 proposal, so the cascade begins
and ends in this document. **No cascade to `proposal_v2.tex` or `pre_registration.md`:** both are
Study-1 documents, and neither names `V2.1ENHANCEDDATES` or the Study-2 span.

**1. The ledger (K4).** `sec:boundary-commit` closes with "everything that could be adjusted to
manufacture an apparent signal is fixed before the archive is opened". Its fifteen items name no
part of the corpus or the bin: not the span, not the 900-second bin, not attention-time indexing,
not the web-news restriction. All four are levers, and all four are fixed: `sec:data-gdelt` states
the span and the web-news restriction, `sec:data-binning` the bin and its attention-time index, and
`sec:future` itself calls the 900-second bin one of "the locked choices". **Amended text** — one
item appended after the fifteenth, whose closing full stop becomes a semicolon: "the corpus and the
bin --- the web-news source collection over the span from 19 February 2015 up to, but not including,
3 April 2026, reduced to the 900-second UTC quarter-hour bin and indexed by attention time (Sections
[data-gdelt], [data-binning])." Appended rather than inserted because
`docs/commitment_registry.yaml` cites ledger items by position; inserting would renumber every
citation after it.

The ledger gives 3 April as excluded, and says so in words. `sec:data-gdelt`'s "above by the close
of the GCP archive on 3 April 2026" does not settle the day. The code, the committed artifact
(its last slice is 2026-04-02 23:45) and the 389,856-bin count all exclude it, so the ledger
records the reading every number in the study was computed under. It affects at most 96 of
389,856 bins.

**2. Appendix C's anniversary row (K7).** The table "collects the fields each component of the
design reads", and its "Anniversary filter (all)" row listed only GKG `V2.1ENHANCEDDATES`. The
Event-stream rule in `sec:families-layers` reads `MentionTimeDate - EventTimeDate`, and the GKG rule
compares the date references against the article's `V2.1DATE`. **Original:** "Anniversary filter
(all) & GKG V2.1ENHANCEDDATES". **Amended:** "Anniversary filter (all) & Event MentionTimeDate,
EventTimeDate; GKG V2.1ENHANCEDDATES, V2.1DATE". The same half-omission sat in the registry
(`s2-02b` described the GKG form while its symbols were the Event form), corrected the same day.

**Reason.** A ledger that claims completeness is read as a checklist, and an omitted lever reads as
a free one. The field reference is what an implementer transcribes, and the omitted field is the
one the Event-side rule turns on.

**Measurements affected:** `docs/study2_acquisition_diagnostics.md` 2026-09-13 — **basis**, the
read-only checks of the committed manifest and L1 (the span's last slice, attention-time equality,
the web-news restriction) establishing that the artifact already follows both restated rules. No
recorded number is disturbed: no construction, threshold, denominator or decision rule moves.

---

---

## 2026-09-18 — §7.6's directional region re-based on the sign-flip parity: the level-5 cut could not be reached at the scale the study is built for

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
Both the measurement that exposed the defect and the verification that licenses the replacement are
synthetic, and both were recorded before this entry. The rule retired here has never been applied to
data.

**Sections affected:** `pre_registration.md` §7.6 (the opening premise, the directional bullet, the
"neither" bullet, the asymmetric-confidence paragraph), §7.4 Outcome 12, and **Appendix A** (the
directional-locus row). **Cascade — `proposal_v2.tex` §7.2** (Outcome 12), **§7.4** (the level-share
reading and the sentence stating the cuts) and **§8** (the decision-tree paragraph, the directional
edge label and the caption's abbreviations); the PDF is rebuilt in this commit. **Cascade —
`proposal_study2.tex`: none** — Study 2 has no level-share cut.

**Measurements affected:** `docs/phase6_diagnostics.md` 2026-09-17 — **basis** (the measurement that
exposed the defect). `docs/phase6_diagnostics.md` 2026-09-18 — **basis** (the pre-committed
verification that licenses the replacement; PASS). `docs/phase6_diagnostics.md` 2026-08-25 —
**superseded** in its directional half: the level-share profiles it records stand as measurements and
its seeding fix stands, but the directional cut it re-measured is retired here; its correlational
content is untouched. `docs/phase6_diagnostics.md` 2026-08-26 — **superseded** in the same half and
for the same reason, at production geometry. `docs/phase6_diagnostics.md` 2026-09-01 — **unaffected**:
it measures the correlation branch's level-5 tail, which this entry does not touch.

**The defect.** §7.6's directional region — level-5 share ≳ 0.45 ∧ level-2 share ≲ 0.10 at the locked
c = 0.5 — was re-based on 2026-07-14 and re-derived 2026-08-24 from two injected mean shifts, 0.5σ and
1.0σ per egg. At 30 eggs those make a 900-second window an 82σ and a 164σ event. The GCP's reported
per-event effect is 0.33σ. Across sizes the region is reached only above **≈ 0.375σ per egg**, roughly
60σ per window and some 180× the GCP scale; below it a directional effect's energy sits at levels 1
and 3, not 5, because a faint tilt is in the linear regime where the "steep ramp" reasoning does not
apply. **Outcome 12 was therefore unreachable at the scale the design is powered for**, and §7.6's
stated premise — that a directional effect has level-1 share ≈ 0 — is true only far above it.

**What the unamended protocol would have produced.** On the verification's own replicates: a
directional shift at the GCP scale read **"neither dominant — no single mechanism localised" in
200/200**; the same at 0.0229σ (the shift matching the GCP's netvar statistic), at 0.1σ and at 0.3σ.
Only at 0.5σ and 1.0σ — the two sizes it was calibrated on — would the retired rule have returned
Outcome 12. Its correlational readings are unchanged by this entry.

**The change.** The directional region becomes **odd share ≥ 0.5**: the fraction of the observed
MMD² carried by the signature coordinates that flip sign when the network z-series is negated.
Its justification is an identity, not a calibration. A level-*n* word is multilinear in the increments
of the channels it names; negating the z-series negates the §5.1 lift's two path channels and leaves
its two time channels alone, so a word with *k* path letters picks up (−1)^k (checked on the real
feature map: all 1,364 coordinates at L = 5 are exactly ±1 under negation, 682 each way). Therefore
**every effect with no preferred direction has expected MMD² of exactly zero on those coordinates, at
any size** — inter-egg correlation, variance inflation, temporal correlation, and a shift whose sign
varies evenly across events — while a consistent-direction shift puts 0.59–1.00 of it there at every
size from GCP scale to 1σ. The threshold follows from what "directional dominant" means: the
sign-breaking part is the **majority**. It was not selected from the verification, which could only
have refused it.

> **Correction (2026-10-01, third entry).** "A shift whose sign varies evenly across events" is not
> one of the effects with expected MMD² of exactly zero on the sign-flipping coordinates. That holds
> when each event's sign is an independent fair coin. For an exactly balanced half-up, half-down set
> the unbiased estimator's sign-flipping part has expectation −‖a‖²/(n − 1), where a is one window's
> displacement on those coordinates, so the verification's sign-mixed cell (odd share median −0.164)
> tested the most favourable sign-mixed case. §7.6 is reworded; the random-sign rate is owed as a
> reported measurement.

**Scope.** L = 5 and c = 0.5, where §7.6 already is; the implementation refuses any other depth or c.
The **correlation region is untouched** by this entry. Because the two regions now read different
quantities, they are no longer disjoint by construction, so a profile both claim is reported as
**neither** — a rule that can only remove a correlational label, never add one.

**The verification, pre-committed and passed.** Plan, criteria, seed (2026091703) and code were fixed
in `5c82b21` before any replicate; the run is Atlas array 1008732[], 14 cells × 200 replicates at the
production geometry (450 event / 4,500 baseline windows, N = 30, T = 900 s). Criteria and outcomes:
sensitivity ≥ 95% — met at **100%** in all five gated shifts; specificity ≤ 1% — worst case **1/200
(0.5%)**, at generator (ii) at ρ_w, and 0/200 in the four other direction-free cells; non-interference
≤ 1% — the tie-break fired in **0** replicates of either coherence cell; completeness — 200 replicates
per cell, 0 degenerate. Had any criterion failed, the pre-committed fallback was to keep the
2026-08-24 cut and disclose its unreachability instead.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-18 (second entry) — §7.6's correlation region gains a timescale conjunct: the label now means inter-egg correlation that is fresh each second

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
The measurements, the decision about what the label means, and the verification were all recorded
before this entry.

**Sections affected:** `pre_registration.md` §7.6 (the correlation bullet and a new paragraph
stating the conjunct and its scope), §7.4 Outcome 4, §7.8-C2 (its Outcome-4 ambiguity is narrowed),
and **Appendix A** (the correlation-locus row). **Cascade — `proposal_v2.tex` §3.6** (which of the
three post-XOR routes the level-2 label now covers), **§7.2** (Outcome 4) and **§7.4** (the
level-share reading); the PDF is rebuilt in this commit. **Cascade — `proposal_study2.tex`: none** —
Study 2 has no level-share cut.

**Measurements affected:** `docs/phase6_diagnostics.md` 2026-09-17 — **basis** (Finding 5: a
sign-mixed shift is detected at the GCP's netvar size and labelled correlational).
`docs/phase6_diagnostics.md` 2026-09-17 (second entry) — **basis** (the identities, the exact values
of the persistence share, and the boundary this rule turns on).
`docs/phase6_diagnostics.md` 2026-09-18 (second entry) — **basis** (the pre-committed verification;
PASS). `docs/phase6_diagnostics.md` 2026-09-01 — **re-measured**: its 392/400 (98.0%) firing rate for
the correlation branch at ρ_w was measured without this conjunct; under the amended rule the same
injection fires 197/200 (98.5%) with **0** of its labels removed by the conjunct, so the branch's
cost is unchanged and its level-5 tail finding stands. `docs/phase6_diagnostics.md` 2026-08-26 — it
is **unaffected**: it records level-share profiles, which the conjunct neither uses nor changes.

**The defect.** §7.6's correlation label names the Outcome 4 / Outcome 1 locus — "the network
variance (inter-egg correlation) … consistent with Bancel–Nelson (2008)", whose blocking analysis
localises the reported effect "on a 1-second time scale". The level shares cannot see a timescale.
Measured at the production geometry, the label fires on every effect with a correlational level
profile regardless of how long its structure lasts: a shift whose sign varies evenly across events
(detected at the GCP's own netvar size — Test A rejected 20/20 — and labelled correlational 20/20),
within-egg temporal correlation, and inter-egg correlation whose shared factor outlives a second.

**Why the fix could not be narrower.** A shift constant within a window with a random sign per event
*is* inter-egg correlation whose shared factor never refreshes inside the window: it is one end of a
continuum whose other end is the fresh-each-second correlation the label names. The persistence
share moves continuously along it (0.233, 0.463, 0.643 at shared-factor autocorrelation 0.2, 0.5,
0.9). So the question was not how to exclude one mechanism but what the label means. Put to the
project lead on 2026-09-17 with three options — the 1-second timescale; a push-only rule using
level-3 lag structure; disclosure only — **the lead chose the 1-second timescale**.

**The change.** The correlation region becomes level-2 share ≳ 0.25 ∧ level-5 share ≲ 0.15 **∧
persistence share < 0.5**. Per sub-path, three level-2 coordinates of the §5.1 lift are exactly the
squared 3-second displacement, the sum of squared one-second steps (q) and the cross-second products
(p); π = |p| / (|p| + |q|) from their event-minus-baseline mean differences is exactly 0 in
expectation for anything fresh each second, 2/3 for a window-long shift of either sign, 1 for
within-egg temporal correlation. The threshold follows from the meaning: the fresh-each-second part
must be the **majority**. The two level-share cuts are untouched, and the conjunct can only remove a
correlational label, never add one.

**What the unamended protocol would have produced**, on the verification's own replicates: the
correlation label on **200/200** replicates of the netvar-matched sign-mixed shift, **200/200** of
within-egg AR(1), and **200/200** of persistent-factor inter-egg correlation — the three cases this
entry removes it from — while giving the same label to the four fresh-each-second injections it
still gives it to.

**Scope, stated as a decision rather than a detail.** This moves within-egg temporal structure, and
inter-egg correlation whose shared factor has lag-1 autocorrelation above 0.5652, out of the
correlation locus along with the sign-mixed shift. They read "neither dominant" with the persistence
share reported. §7.8-C2's Outcome-4 ambiguity is narrowed accordingly, and `proposal_v2.tex` §3.6's
within-egg temporal-structure route no longer produces the correlational label.

**The verification, pre-committed and passed.** Plan, criteria, seed (2026091704) and code were fixed
in `e120f59` before any replicate; the run is Atlas array 1008810[], 14 cells × 200 replicates at the
production geometry, every rate conditional on the 2026-08-24 correlation region holding. Retention
≤ 1% — **0 removed** in all four fresh-each-second cells; exclusion ≥ 95% — **100%, 100%, 99.5%**;
coverage ≥ 50% — lowest gated base 199/200; completeness — 200 replicates each, 0 degenerate. The
boundary cells behave as the identity requires and were reported, not gated: the equal blend, where
the shift and the correlation contribute the same netvar excess, loses the label in 108/200.

**Interaction with the same day's directional amendment, discharged as pre-committed.** The
`docs/preregistration_design_notes.md` entry of 2026-09-18 required this second-adopted amendment to
report the combined rule's directional specificity from the directional verification's recorded
`directional_region` counts rather than by re-running. Those counts: the tie-break held in **0**
replicates of every direction-free cell of array 1008732[], so shrinking the correlation region moves
no replicate into the directional reading. The combined rule's directional specificity is the
measured **1/200 at generator (ii) at ρ_w and 0/200 elsewhere** — inside the 1% criterion.

> **Correction (2026-10-01, fourth entry).** The discharge holds for the cells it read, where the
> tie-break never fired. It does not hold in general. A persistent profile inside the level-share
> cuts with odd share ≥ 0.5 read *directional* under the combined rule, where both verified rules read
> neither. A random-sign push at 0.1σ, at small geometry, read directional 8 times in 100 against 3.
> The tie-break now reads the level-share cuts, so the combined rule's directional reads are the
> directional verification's rule exactly. No replicate of this verification's 2,800 changes locus.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-18 (third entry) — §7.4 Outcome 4 had no cell of its own: it is now written as the decision tree's "partial" leaf

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
Found by transcription, not by data: the first implementation of §7.4/§7.7 as code
(`gcpsig.supervised.outcome`, `a350f70`) enumerates every combination of its inputs, and Outcome 4
was the only named outcome it could never return.

**Sections affected:** `pre_registration.md` §7.4 Outcome 4 (rewritten with its conjuncts explicit;
its subordination clause to Outcome 1 replaced by a statement that Outcomes 1, 4 and 6 do not
overlap; a sentence naming what happens with no Phase-5 verdict). **Cascade — `proposal_v2.tex`
§7.2** (the Outcome 4 item rewritten to match) **and §8** (the tree's O4 leaf relabelled
"Correlation, not corroborated" on a "partial: not enriched" edge, and the governance note's worked
example replaced, since the pattern it described — one satisfying both Outcome 4 and Outcome 1 —
can no longer arise); the PDF is rebuilt in this commit. **Cascade — `proposal_study2.tex`: none** —
Study 2 has no named-outcome table of this form. **Code cascade:** `gcpsig.supervised.outcome`
(Outcome 4 routed; the no-Phase-5 cell reported under §7.5 as a settled routing) and
`gcpsig.controls.runners.aggregator` (Outcome 4 added to the Phase-5 null-side and power dependency
sets and to the outcomes owing the Phase-4 enrichment control, because it now consumes both
verdicts).

**Measurements affected:** None. No recorded measurement routes a result to Outcome 4 — nothing
could — and the change moves no §7.6 locus, no §7.1 zone and no §7.2 verdict. The per-outcome cell
counts pinned in `tests/supervised/test_outcome.py` are change-detectors over the assembly, not
measurements, and are re-pinned in this commit.

**The defect.** As §7.4 stood, Outcome 4 was written as the level-2 locus alone — "the network-path
effect localises to the level-2 correlation share with the excess fresh each second" — and
subordinated to Outcome 1 ("Outcome 4 applies only when the fuller Outcome-1 pattern does not"). Its
territory was then taken in full: a correlation-localised rejection went to Outcome 1 with Phase-4
enrichment and a relational Phase 5, and to Outcome 6 with a null Phase 5 (§7.7: "Phase 5 resolves
the 1 / 6 / 8 split"). The one cell left — enrichment failing, Phase 5 relational — was also claimed
by Outcome 3 ("supervised marginal/rejection that fails Test D window robustness or fails Phase 4
enrichment"). Outcome 3's satisfied conjuncts there, {rejection, fails enrichment}, and Outcome 4's,
{rejection, level-2 locus}, are incomparable, so the preamble's precedence sent the cell to §7.5.
Outcome 4 was named, interpreted, carried into the proposal and given a battery overlay, and had no
pattern that could produce it.

**How it arose — not in this week's amendments.** Three steps, each reasonable alone:

1. **2026-05-04 (`aac943c`).** Outcome 3 was written with its "or fails Phase 4 enrichment" arm, when
   Outcome 4 was a Test-B-only pattern ("level-1 MMD null but level-2+ rejects") and Outcome 1 had no
   level-decomposition conjunct.
2. **2026-06-06 and 2026-06-12 (`6931fd5`, `7ec9af3`).** Outcome 1 took Outcome 4's locus ("level-2
   (variance) contribution dominant") and the Phase-5 relational conjunct; Outcome 6 took the
   Phase-5-null branch; and the proposal's §8 decision tree gave Outcome 4 exactly one leaf — a
   robust, genuine, level-2-localised, Phase-5-relational rejection on the edge labelled *partial*,
   the sibling of Outcome 1's "enrich + robust". Outcome 3's enrichment arm was not updated, so that
   leaf existed in the tree and was double-claimed in §7.4.
3. **2026-07-08 (`b367121`).** The precedence rule was added and §7.4 declared normative over the
   tree. Its stated reason was the Outcome-1/Outcome-4 overlap, which it resolved correctly. But
   making §7.4 govern also overrode the tree's partial leaf — the only place Outcome 4 had a cell.

The two 2026-09-18 amendments before this one changed what the correlation locus contains (the
persistence conjunct) and the directional region. Outcomes 1 and 4 share that locus, so they moved
which profiles reach it, not whether Outcome 4 has a cell. They did edit Outcome 4's wording without
noticing it was unreachable — the same way the directional region's unreachability survived seven
weeks, and the reason an exhaustive enumeration of the outcome table is now a pinned test.

**The change.** Outcome 4 is written as the tree's partial leaf, with every conjunct stated:
network-path rejection + window-robust (Test D) + survives the §6.8.6 gate + the §7.6 correlation
locus + Phase 5 relational — **but fails Phase 4 enrichment**. Named "Localised to correlation, not
corroborated by Phase 4". Then, with no new rule:

- **Outcomes 1, 4 and 6 do not overlap.** With Phase 5 relational, enrichment separates 1 from 4;
  Phase 5 null gives 6.
- **In the partial cell Outcome 4 takes precedence over Outcome 3**, because its satisfied conjunct
  set now contains Outcome 3's ("fails Phase 4 enrichment" is written into both in the same words).
- **With no Phase-5 verdict, none of the three is satisfied**, and the result is reported under
  whatever other named outcome it satisfies or, failing that, under §7.5, with its Phase-3
  localisation stated. This was in tension before (§7.4 alone gave Outcome 4; §7.7 made Phase 5
  decide) and is settled now.

The owner approved this fix on 2026-09-18, after the history above was set out.

**What moves, measured over the assembly's 7,200-cell input space:** 64 cells move from "refused" to
Outcome 4 — the mirror of Outcome 1's 64 — and 64 move from "refused" to a §7.5 routing the protocol
now makes itself. No routed cell changes outcome. In the lock-in aggregator Outcome 4 is now demoted
when the Phase-5 null-side controls (§6.8.1, §6.8.2 Phase-5 arms) or the Phase-5 power control
(§6.8.3 Phase-5 arm) fail, as Outcome 1 is, and it joins Outcomes 1, 3 and 5 in owing the §6.8.5
Phase-4 enrichment control: a Phase-4 verdict wrong in either direction now moves a result between
Outcomes 1 and 4.

**What this does not settle — disclosed, and next.** Outcome 3's enrichment arm still meets every
other rejection that fails Phase-4 enrichment: a directional one (the tree sends it to Outcome 12),
a correlation-localised one with a null Phase 5 (the tree sends it to Outcome 6), one with no Phase-5
verdict, and one §7.6 does not localise. In each, §7.4's precedence cannot decide and §7.7 and the
tree name a rejection outcome where §7.4 gives Outcome 3 or §7.5. The assembly refuses those 512
cells rather than choosing. What failing Phase-4 enrichment means for a rejection that survived
Test D — fragility, or the absence of corroboration — is the owner's decision, taken next.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-18 (fourth entry) — §6.6 discloses what the Phase-4 scan can see: 44 statistics of three consecutive seconds

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
A disclosure: no rule, threshold or routing changes.

**Sections affected:** `pre_registration.md` §6.6 (one paragraph, after the φ-scaling paragraph that
calls the scan "deliberately assumption-free"). **Cascade — `proposal_v2.tex`: none** — its Phase-4
description does not make the assumption-free claim this paragraph qualifies, and nothing it says is
contradicted. **Cascade — `proposal_study2.tex`: none** — Study 2's signatures are of different
paths; this is a property of the §5.1 sub-path construction.

**Measurements affected:** `docs/phase4_diagnostics.md` 2026-09-18 — **basis** (the exact span and
what the variance-norm fit keeps).

**What was found.** A 3-second sub-path has three one-second steps, and a signature word with *k*
path letters is homogeneous of degree *k* in them, so every coordinate of the §5.1 feature at L = 5
is a polynomial of degree ≤ 5 in three variables — exact to 7.9 × 10⁻¹⁴ on held-out sub-paths. The
1,364 coordinates span exactly **44** dimensions: every monomial of degree ≤ 3, 14 of the 15 of
degree 4, 11 of the 21 of degree 5. The production variance-norm fit keeps all 44, with about twelve
orders of magnitude between the smallest singular value kept and the largest dropped.

**Why it is disclosed in §6.6.** §6.6 describes the scan as "deliberately assumption-free", and a
reader would take that to mean it looks at a window without restriction. It is assumption-free only
within those 44 statistics — it makes no choice among them — and sees nothing else of a window. The
paragraph also states the one qualification that keeps the disclosure from over-claiming blindness:
temporal structure longer than the sub-path leaves the statistics' expected values unmoved, as
§7.8-A5 says of Test A, but can still reach a nearest-neighbour score through the window-to-window
spread of their averages.

**The change.** The paragraph "What the scan can see" is added to §6.6. Approved by the owner on
2026-09-18.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-19 — §6.6's effect-size bar could never bind: it is now an event-hit odds ratio

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
The measurement that prompted it and the one that sized the replacement were recorded first.

**Sections affected:** `pre_registration.md` §6.6 (the decision criterion, and the constant-rationale
sentence on the bar, with the history), §6.8.5 (what "enrichment detects" means in the positive
control, and the list of outcomes consuming the Phase-4 verdict), §7.4 Outcome 13 (its restatement of
the criterion), and **Appendix A** (the row). **Cascade — `proposal_v2.tex` §5.1** (the Phase-4
paragraph's decision criteria); the PDF is rebuilt in this commit. **And §7.4** (the "Unsupervised
corroboration" paragraph restates the criterion), **missed by this entry when it was committed**
(`4be12a3`) and completed later the same day in its own commit: that paragraph still stated the
superseded precision-multiplier bar. Found while mapping the cascade of the lag reading in
`pre_registration.md` §7.8-C2. **Cascade — `proposal_study2.tex`:
none** — Study 2's enrichment is its own statistic. **Code cascade:** `gcpsig.anomaly.enrichment`
(the verdict), `gcpsig.controls.runners.phase4_enrichment_control` (the positive arm counts the
verdict, not the p-value), `phase4_anomaly_scan` and `aggregator` (the threshold's name and the
warning text).

**Measurements affected:** `docs/phase4_diagnostics.md` 2026-09-19 — **basis** (the multiplier
measured under pure chance at the production geometry; the attainability of the plain ratio and of
the odds ratio; Phase-4 power under each).

**The defect.** §6.6 required "precision-at-k ≥ 10 × the base rate of events in the archive", with the
stated purpose of "a pre-frozen large-effect bar — an order of magnitude above chance". The
implementation (chunk-5a "Decision 5", 2026-05-15) took the base rate *per event* — the probability
that one window overlaps one given event — and divided precision-at-k by it. Under a random ranking
the expected precision is the per-event rate times the number of events, so the multiplier sits at
about M: measured at the production geometry under pure chance, **427, 458 and 431** for 900-s, 3-h
and 24-h events, against a bar of 10. The bar could not bind; the §6.6 decision was the bootstrap
p-value alone, and the `not_enriched_low_precision` zone was unreachable in practice.

**Why not the plain ratio.** Normalising by the chance hit count instead fixes the null (it sits at 1)
but makes "10 × chance" exceed the number of events once events are long: at 24-h events chance
already hits 40 of 450, so the bar would need 400; at 72-h events, more events than exist.

**The change.** The bar is the **event-hit odds ratio**,
[n / (M − n)] / [c̄ / (M − c̄)] ≥ 10 — n the events the top-k hits, M the events, c̄ the mean hit count
under the same block bootstrap the p-value uses. It sits at 1 under a random ranking; where chance is
low it asks for what "10 × chance" meant (8 hits against the ratio's 7 at 900-s events, 51 against 55
at 3-h); where chance is high it stays attainable (222 of 450 at 24-h). The constant 10 and the
rationale are unchanged. Approved by the owner on 2026-09-18, to be made after the Phase-4 power
measurement reported; it reported on 2026-09-19.

**What moves.** The verdict gains `null_mean_overlap_count` and `event_odds_ratio`, and its zone reads
the odds ratio; the observation loses `precision_multiplier`, the quantity that could not bind. Tested
through the real entry point with a case the old rule called `enriched` — p < 0.01, retired multiplier
above 10, odds ratio below 10 — which now reads `not_enriched_low_precision`; and on random rankings,
where the odds ratio averages about 1 and the retired multiplier cleared its bar. The zone keeps its
name.

**A cascade this forces, and one it repairs.** The §6.8.5 positive control counted detection by the
p-value alone. While the bar could not bind that was the decision; now it is not, so the positive arm
counts the §6.6 verdict (its Type-I arm and the time-of-day diagnostic stay on the p-value, as §6.8.5
specifies them). And §6.8.5's list of outcomes consuming the Phase-4 verdict still read 1, 3 and 5:
the 2026-09-18 (third entry) amendment made Outcome 4 consume it and updated the aggregator, not this
sentence. Both are corrected here.

**What the measurement adds, recorded as consequence rather than decision.** Under this criterion
Phase 4 has no power at the GCP's reported effect size (0.000 in every bracketed geometry), so
Outcome 1 — which requires enrichment — is unreachable at that size; a real effect of the reported size
reaches Outcome 4 at best. The meaning of Outcome 3's enrichment arm for a robust rejection is the
owner's decision, taken next.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

---

## 2026-09-19 (second entry) — §7.8-C2 gains a lag reading: the two persistent mechanisms the persistence conjunct removes together are now told apart

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
The measurements, the design and its verification were all recorded before this entry.

**Sections affected:** `pre_registration.md` §7.8 (item C2: the disclosed limit is replaced by the
reading; the per-category level-1 supplementary becomes corroboration), §6.2 (Test B reports the lag
excesses), and **Appendix A** (two rows: the reading's threshold and its resolution). **Cascade —
`proposal_v2.tex` §3.6** (the within-egg temporal-structure route is now also told from a
window-long push), **§7.4** (the "Neither dominant" reading gains the lag reading) and **§7.6** (the
bidirectional-coupling scope item); the PDF is rebuilt in this commit. **Cascade —
`proposal_study2.tex`: none** — Study 2 has no level decomposition. **Code cascade:** none — the
reading, the readout and Test B's lag fields were built with the pre-commitment
(`gcpsig.supervised.lag_structure`, `TestBResult.lag_excess`); only the module's status text changes.
Registered as `s1-lag-structure-reading` (`implemented_unwired`: no confirmatory caller yet).

**Measurements affected:** `docs/phase6_diagnostics.md` 2026-09-18 (third entry) — **basis** (what
each level can see, the exact readout, the production standard errors, and why an interval rather
than a point cut). `docs/phase6_diagnostics.md` 2026-09-19 — **basis** (the pre-committed
verification; PASS). `docs/phase6_diagnostics.md` 2026-09-18 (second entry) — **unaffected**: the
persistence conjunct's verification measured a region this reading does not touch.

**The gap.** Adopting the persistence conjunct (2026-09-18, second entry) removed two different
mechanisms from the correlation locus together, and §7.8-C2 disclosed that it could not tell them
apart: a window-long push of mixed sign, and temporal correlation. They differ in how the cross-second
excess depends on lag, and the level-2 coordinates see only its total. On 2026-09-18 the project lead
asked for that limit to be taken care of.

**The change.** Levels 2–4 of the headline τ_s = 3 sub-path recover its six second moments exactly,
so Test B reports the lag-1 and lag-2 excesses γ̂₁, γ̂₂ and their covariance. A push adds the same μ²
to every product (γ₂ = γ₁); temporal correlation decaying by φ per second gives γ₂ = φ·γ₁. The reading
tests the contrast d = γ̂₂ − γ̂₁/2:

- **FLAT** — γ̂₁ resolved above 0 and d resolved above 0;
- **DECAYING** — γ̂₁ resolved above 0 and d resolved below 0;
- **UNRESOLVED** — anything else.

"Resolved" means outside a two-sided interval at z = 1.96. Among the profiles the conjunct removes,
FLAT indicates a window-long push and DECAYING temporal correlation on the one-second scale.

**Why these thresholds, and why they are not calibrated.** The ½ means "at least half the lag-1 excess
survives one more second" — a correlation time of 1/ln 2 ≈ 1.44 s, on the one-second scale the lead
gave the correlation label on 2026-09-17. It is the midpoint of the flat case (1) and structure gone
within a second (0). The 1.96 is the protocol's α = 0.05, two-sided. Neither was selected from any run.
It is an interval rather than a point cut on γ̂₂/γ̂₁ because, measured, a point cut reads a flat effect
whose γ₁ is three standard errors as decaying about one time in six; the interval does so one time in
645 and says "unresolved" instead.

**The verification, pre-committed and passed.** Plan, criteria, seed (2026091805) and code were fixed
in `9eede70` before any replicate but one disclosed smoke replicate. The run was Atlas array
1009207[]: 16 cells × 200 replicates at the production geometry, read through the adopted function
itself.

- **Misreading ≤ 1%.** Flat cells were read DECAYING at worst 1/200. Decaying cells were read FLAT at
  worst **2/200 — exactly the bound**. That cell is coherence at ρ_w with a factor AR(0.2), where 0.2
  misreads were predicted; the pass is recorded as sitting on its boundary. None of that cell's
  replicates is one the reading applies to: the conjunct keeps all 200 in the correlation locus.
  *(Corrected 2026-10-01, third entry: the run recorded no base region, so "keeps all 200 in the
  correlation locus" was not established. What was: every replicate's persistence share is below 0.5,
  so the conjunct removes none of them, and the reading is never applied to them.)*
- **Resolution ≥ 50%.** At worst 71%. The netvar-matched pushes read FLAT in 73% and 74%, and
  within-egg AR 0.02 read DECAYING in 89% (predicted 75% and 90%).
- **Fresh stays unlabelled.** 0 of 800.
- **Completeness.** 200 replicates in every cell.

Among the replicates the conjunct actually removes, the push-like cells were read DECAYING once in
1,094, and within-egg temporal correlation was read FLAT in 0 of 200.

> **Correction (2026-10-01, third entry).** The count was not taken among the replicates the
> conjunct removes, which are those in the 2026-08-24 correlation region with persistence share
> ≥ 0.5. It was taken over every replicate with persistence share ≥ 0.5, and the run recorded no
> base region. Of the 1,094, 400 are the consistent pushes (netvar-matched and 0.1σ). They read
> directional, and the directional verification (1008732[]) found the same two cells outside that
> region in all 200 of its replicates each, so the conjunct does not remove them. The removed
> population is therefore at most 694, with 0 or 1 read DECAYING; the records cannot say which. The exact rate is owed as a reported measurement: the seven push-like cells re-run with
> the base flag recorded. The verification's gated criteria do not read this count, and its PASS
> stands.

**What it cannot do — stated with the reading, not after it.**

- Decay slower than about 0.7 per second reads FLAT; a shared factor with φ = 0.9 is flat by
  definition, and τ_s = 15 has no readout.
- Within-egg and inter-egg temporal correlation both read DECAYING.
- Mixed and consistent pushes both read FLAT; the §7.6 sign-breaking share separates them.
- On the boundary (φ ≈ ½) the reading is mostly UNRESOLVED.

**What does not change.** No §7.4 outcome and no §7.6 region moves; the reading describes a profile
the conjunct has already placed in "neither dominant". The per-category level-1 supplementary
remains, as corroboration from an independent direction (labels, not lags).

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

## 2026-09-21 — §sec:boundary-split's peak-agreement conjunct is retired: the time split reports recurrence, not place

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
Four pre-committed calibrations, their design studies and one pre-committed stage-2 transfer were
recorded before this entry; no binding text was edited before them.

**Sections affected:** `proposal_study2.tex` §sec:boundary-split — the fourth operational point
(*Location*), the sentence in the opening paragraph that defines replication as "a single clean peak
at the same salience location", and the paragraph justifying the tolerance by size-matching — and
§sec:boundary-commit, whose replication-criterion ledger item restates the same tolerance. **Cascade
— `proposal_v2.tex`: none**: Study 1 has no time split, and its replication logic is the
retrospective anchor arc, which reads no threshold curve. **Code cascade:** none required — `sweep.split.run_time_split`
already returns detection and location as separate fields and `LOCATION_LOG10_TOLERANCE` remains the
measured constant it is; what changes is which fields the verdict reads. Registered under
`s2-06-time-split-protocol`, whose note carries the change.

**Measurements affected:** `docs/study2_sweep_diagnostics.md` 2026-09-21 (the floor-90
transfer) — **basis**, the last reading that could have kept a co-location verdict, and its cut
does not transfer. `docs/study2_sweep_diagnostics.md` 2026-09-17 (the v4 split calibration) —
**basis**, the pre-committed rule returned 0.482 against its 0.50 bar.
`docs/study2_sweep_diagnostics.md` 2026-09-16 (the v4 design study, and the v3 confirmation it
followed) — **basis** for the rule, grid and replicate count, fixed there before any replicate ran,
and the v3 reading of the same question is **superseded** by v4.
`docs/study2_sweep_diagnostics.md` 2026-09-15 (the ranking-noise measurement that opened the
question) — **basis**: the 0.25-decade rule was calibrated with the effect planted on the measured
ranking, and agreement falls to 0.55/0.50/0.88 at ρ = 0.9 when it is not.
`docs/study2_sweep_diagnostics.md` 2026-09-18 (the contrast calibration) —
**unaffected** by this entry, and `docs/study2_sweep_diagnostics.md` 2026-09-19 (the φ-axis
calibration) — **unaffected** likewise: both measure the other two geometries, each amended in its
own entry below.

**The gap.** The committed rule reads: "*Location* is judged on the $Z$-curve, not the magnitude
curve, and two peaks agree when $\lvert\log_{10}(k_1/k_2)\rvert\le0.25$." Its 2026-07-28/29
calibration planted the effect on the *measured* salience, so the ranking was the effect's own
organiser. That is ρ = 1, and ρ = 1 is unrealisable: validity is bounded by the square root of
reliability, and the measured reliabilities cap ρ near 0.90. Read through the unchanged code at
ρ = 0.9 the conjunct's agreement is 0.55–0.88; over v4's grid it covers genuinely same-place
scenarios only 0.640 of the time, with 274 of 320 binding scenarios under 0.90. A conjunct that
misreads a third of real replications as "moved" cannot gate the study's decisive test.

**What was tried before retiring it.** Four calibrations searched for a replacement rather than
assuming none exists: ~30 read-outs explored offline, then three pre-committed confirmations (v2, v3,
v4) over a grid of depths, shapes, strengths and ranking qualities, and finally a stage-2 transfer of
the one variant that reached the bar. The best rule under the pre-committed guarantee — every binding
scenario keeps 95% coverage — separates depths a decade apart in 0.482 of cases, under the 0.50
advisory bar. The weaker floor-90 guarantee reached 0.642 at n = 2,000, and its cut then failed to
transfer at 32,000 and 128,000 bins (mean coverage 0.947 and 0.946 against the 0.95 it needs). Both
readings are reported, each carrying its guarantee, for this geometry and the other two.

**The change.** §sec:boundary-split's fourth operational point becomes:

> *Location* is reported, not adjudicated. Each half's peak is reported with its curve, and no
> tolerance is applied to the difference between them: four calibrations (2026-09-15 to 2026-09-21)
> found no tolerance on any candidate statistic that both keeps a 95% same-place guarantee and
> separates depths a decade apart in half of cases, and the one variant that reached that bar under a
> 90% guarantee did not survive transfer to corpus scale.

and the replication criterion, in the same section and in §sec:boundary-commit, becomes per-half
ranking, the median-of-defined-bins cut, and **detection by each half's own sup-envelope**, with the
peak locations and the curve shape reported as diagnostics that do not gate the verdict. The opening
paragraph's "at the same salience location" is struck; replication means the recurrence of detection
in the held-out half.

**What is lost, stated plainly.** The split no longer distinguishes "the same shape in the same
place" from "a peak somewhere in each half". That is a real reduction in what the decisive test
delivers, and it is forced by measurement rather than chosen: the peak location on this lattice is a
weakly identified quantity — the curve is locally Brownian, so its argmax converges at the cube-root
rate — and ranking noise moves it. What remains is still out-of-sample: the second half, untouched
during the search, is asked whether the effect recurs at all, and its sup-envelope verdict is exact.

**What does not change.** The cut, the per-half ranking universe, each half's own sup-envelope
detection, the contiguity argument, the shape diagnostic, and the tolerance constant in the code.
Nothing here relaxes a threshold to make a result pass: the conjunct is removed because it cannot be
made to work, and the entry that removes it also removes the reading it would have supported.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit and its PDF
rebuild land in this commit, approved by the protocol owner on 2026-09-21.

## 2026-09-21 (second entry) — the contrasts report a detection pattern: §sec:families-contrasts's shared peak-location tolerance is withdrawn

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
The calibration this rests on was pre-committed and run before this entry.

**Sections affected:** `proposal_study2.tex` §sec:families-contrasts — the sentence "Peak-location
comparisons within a contrast use the same calibrated $\log_{10}$ tolerance as the time-split" and
its claim that "peaks in the same place" means one thing across the split, the φ-axis and the
contrasts. §sec:boundary-commit's contrasts item is **unchanged**: the eight contrasts, their
pre-committed directions and the shared-draw joint null all stand. **Cascade — `proposal_v2.tex`:
none** — Study 1 has no function contrasts. **Code cascade:** `sweep.contrasts` keeps
`contrast_null` and its peak-separation p-value, which was built for the joint null and is not a
co-location verdict; its docstring's note that co-location "is calibrated separately" is replaced by
this outcome. Registered under `s2-r3-family-contrasts` and `s2-r3c-contrast-joint-null`.

**Measurements affected:** `docs/study2_sweep_diagnostics.md` 2026-09-18 (the C2 contrast
calibration) — **basis**: the pre-committed rule returned 0.242 against its 0.50 bar, and no
acceptable cut approaches it. `docs/study2_sweep_diagnostics.md` 2026-09-17 (the v4 split
calibration) — **basis**: the tolerance this section borrows is the one v4 measured, and it fails in
its own geometry too. `docs/study2_sweep_diagnostics.md` 2026-09-16 (the v4 design study, whose rule
C2 reuses verbatim) — **basis**.

**The gap.** This section borrowed the split's tolerance so that "same place" would mean one thing
across three geometries. The borrowed rule was calibrated for neither of the other two, and in the
contrasts' own geometry it covers same-place scenarios 0.663 of the time, with 197 of 264 binding
scenarios under 0.90. The pre-committed search for a replacement returned 0.242 — not a near miss.

**The mechanism, measured.** Two salience functions are two orderings of one corpus, so their
organisers share variance. Read against the committed coverage set, a calibrated rule separates
different-place effects 0.408 of the time when the two organisers are independent and 0.145 when they
share half their variance; reaching 0.50 in the correlated case would need a cut at which 256 of 264
binding scenarios fall below 0.95. The realistic case for this study is the correlated one.

**The change.** The quoted sentence is withdrawn. The contrasts report a **detection pattern**: which
families detect, their ranking by sup-statistic, and the paired difference of standardised curves —
all on the shared-draw joint null, which is what makes them calibrated rather than read by eye. The
separation between two curves' peak locations remains reportable as a *statistic with its joint-null
p-value*, and the entry records what that p-value does and does not say: it asks whether two peaks
are further apart than effect-free curves would put them, not whether two real peaks sit in the same
place. No contrast carries a co-location verdict.

**What does not change.** The eight contrasts, their pre-committed directions including the two
inverted readings, the shared permutation draws and the joint null, and the discordant-quadrant
readings for novelty and the market family — none of which is a peak-location comparison.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit and its PDF
rebuild land in this commit, approved by the protocol owner on 2026-09-21.

## 2026-09-21 (third entry) — the φ axis reports a detection profile: "does the peak survive across c" becomes "which scales detect"

**Status of analysis at time of amendment:** none run on the real archive — DRAFT, not OSF-locked.
The design study and the pre-committed calibration behind this entry were recorded before it.

**Sections affected:** `proposal_study2.tex` §sec:pipeline-phi — the companion question "does the
peak survive across $c$, and does some $c\neq1$ sharpen it?", whose first half is a location claim.
§sec:boundary-commit's φ-grid item is **unchanged**: the grid, its extension below unity and its role
as a fourth swept axis all stand. **Cascade — `proposal_v2.tex`: none** — Study 1's φ-scaling
selects a single $c$ on the tuning set and makes no cross-scale location claim. **Code cascade:**
`sweep.phi` — `peak_survives_across_c` is demoted to a reported diagnostic that no verdict reads,
and `detecting_scales` carries the profile. The field is kept rather than deleted so the measured
contrast between the two readings stays visible. Registered under `s2-04b-phi-scaling-c-grid`.

**Measurements affected:** `docs/study2_sweep_diagnostics.md` 2026-09-19 (the P2 φ-axis calibration)
— **basis**: no cut on the grid keeps 95% coverage for the centroid or the subsample scale, and the
one candidate that finds a cut discriminates 0.001. `docs/study2_sweep_diagnostics.md` 2026-09-16
(the φ-axis design study) — **basis**: it measured that the all-six-scales conjunct is almost never
satisfied and that among scales which both detect the argmax disagrees while the centroid moves less.
`docs/study2_sweep_diagnostics.md` 2026-09-17 (the v4 split calibration, whose tolerance this axis
also borrowed) — **basis**.

**The gap.** Two defects, one already repaired. First, the readout required **every** scale on the
grid to detect before it could report survival, and a level-1 effect strong enough to detect at
c = 1 is invisible at c = 3; all-six detection was measured at ≤ 0.20 and survival at ≤ 0.08. On
2026-09-17 the owner narrowed the reading to the scales that *do* detect (decision P1, committed in
`db49edd`), which is what made the location half measurable at all. Second, that location half is the
split's argmax tolerance again, and read on this axis it covers same-place cells 0.718 of the time,
with 727 of 918 binding cells under 0.90.

**The change.** The companion question becomes: **which scales detect, and does some $c\neq1$ sharpen
the statistic?** The first half is a detection profile over the grid — the set of scales whose
sup-envelope verdict rejects — and the second is unchanged, being a statement about sup-$Z$ magnitude
rather than about place. No cross-scale co-location verdict is reported. The φ axis keeps its
dividend: the *direction* of sharpening along $c$ still probes which signature orders carry
structure, and that reading needs magnitudes, not peak locations.

**A defect in the calibration's own truth, disclosed not repaired.** P2 defined "same place" for a
two-component scenario as one component's mean-shift energy exceeding the other's by 4×. Measured,
4:1 dominance is *not* co-location: at c = 1 the sub-dominant component still carries a fifth of the
energy at its own depth and at c = 0.25 almost none, so some cells scored same-place move by
construction, and the worst never agree in 250 of 250 replicates. Restricting the coverage side to
one-component cells, where the truth is unambiguous, leaves the best candidate at 0.122 — so the
verdict does not move, and re-running at ~660 CPU-hours would not change it. A future φ location
calibration should define same-place on the curve's expected location rather than on energy.

**What does not change.** The grid, its role as a fourth swept axis, the reference curve at c = 1
that carries the headline shape reading and the contrasts, the sharpening direction as an
instrument-design readout, and the shared permutation draws across scales.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit, the `sweep.phi`
demotion and the PDF rebuild land in this commit, approved by the protocol owner on 2026-09-21.

---

## 2026-09-23 — `sec:data-gdelt`'s lower bound described accurately: GDELT 2.0's quarter-hour files begin an hour before the span

**Status of analysis at time of amendment:** none run on the real archive for Study 2's
inference layer — the GCP RNG archive has been inaccessible since ~2026-05, so no sweep, no
permutation and no verdict has been computed. **Editorial: no rule, construction, threshold or
commitment changes.** The span stays `[19 February 2015, 3 April 2026)`, as `sec:boundary-commit`
item 16 fixes it. Found by the `acquisition/` chunk-2 commitments lens (finding K4). The English
files' contents were measured on a fetch the owner authorised. **Revised the same day:** the
first version of this entry and of the sentence gave the English list's 23:00 as the format's
start; the claims lens (C1) found that the translation list, in the protocol's corpus, begins at
22:45. The owner then chose to keep the times out of the binding sentence.

**Sections affected:** `proposal_study2.tex` `sec:data-gdelt` (one sentence). This **is** the
binding Study-2 proposal, so the binding cascade begins and ends in this document; item 16 already
states the span by date and is unchanged. Non-binding descriptions of the boundary are corrected
alongside: registry `s2-l2-02`, the `span.py` and `streaming/run.py` comments, and design notes
§1, §2 and §18. **No cascade to `proposal_v2.tex` or `pre_registration.md`:**
both are Study-1 documents and neither states the Study-2 span.

**The gap.** The sentence read: "The usable span is bounded below by the launch of the GDELT 2.0 /
GKG 2.1 format on 19 February 2015 --- before which coverage is only daily and lacks GCAM". The
English master list's first v2 files are stamped **2015-02-18 23:00 UTC** (four quarter-hours, 12
files), and the translation list's **22:45** (five quarter-hours, 15 files;
`docs/study2_acquisition_diagnostics.md` 2026-09-15). The 12 English files were fetched from the
listed URLs; every size and md5 matched the list. Parsed with the production parser, they are
complete v2 quarter-hour files: 0 malformed rows, GCAM on every kept GKG record, and volumes of the
span's own order. The translation files were not fetched. So "only daily and lacks GCAM" was false
for at least the four English quarter-hours, and the launch was not on the 19th.

**Amended text:** "The usable span is bounded below by 19 February 2015, the first whole UTC day
of the GDELT 2.0 / GKG 2.1 format. The format's first fifteen-minute files, from late on 18
February, fall outside it; before them, coverage is only daily and lacks GCAM." The per-list times
and counts are measurements and live in the diagnostics record, where the re-fetch can re-confirm
them without touching binding text.

**Why the span was not moved.** Including them would add 4 of 389,856 bins (5 with the translation
list). But
`bin_index` counts from the span's start, so it would renumber every bin by +4, change item 16's
frozen span, and open the series on a 4-bin partial day. The owner chose the description-only
correction on 2026-09-23. The same day the owner decided GDELT is re-fetched after the code review
(`docs/study2_acquisition_diagnostics.md` 2026-09-23 §3), so the data is recoverable either way;
the choice was made on the grid, not on cost.

**Measurements affected:** `docs/study2_acquisition_diagnostics.md` 2026-09-23 — **basis**, the
master-list read, the authorised fetch of the 12 files and their parse;
`docs/study2_acquisition_diagnostics.md` 2026-09-15 — **basis**, the translation list's first entry
(22:45). No recorded number is disturbed: no bin, span, construction or decision rule moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit and the PDF
rebuild land in this commit, approved by the protocol owner on 2026-09-23.


---

## 2026-09-24 — §9.1's Type-I gate is "at or below 0.05" and its tie band the paired SE; §6.8(v)(b)'s Test-A bar is the 0.10 the control uses

**Status of analysis at time of amendment:** none on the real archive; the GCP archive has been
inaccessible since ~2026-05. The subject is the §9 **provisional pre-lock** calibration of
2026-08-24, on synthetic data. Found by the `controls/runners/` chunk-1 commitments lens
(`docs/controls_runners_review_2026-09-24.md`, findings K1, K5 and K8). Each finding was reproduced
on the recorded `results/study1_sec9_2026-08-24/selection.json` before it went to the owner. The
owner decided all three on 2026-09-24.

**Sections affected:**
- `pre_registration.md` §9.1: the selection rule's Type-I constraint and its tie band. Two record
  corrections in its result block, below, carry no rule change.
- `pre_registration.md` §6.8: item 3, generator (v), condition (b).
- `pre_registration.md` Appendix A: one new row, the Outcome-8 aggregate visibility bar.
- **Cascade into `proposal_v2.tex`:** the φ-scaling item of its "Calibration Steps"
  subsection restates the selection rule. It now reads "at or below 0.05" and names the paired
  standard error, and its provisional result's tie set is corrected from {0.5, 1.0} to {0.5},
  the recorded value.
- **No cascade for the generator-(v) bar:** `proposal_v2.tex` describes generator (v) but states
  no Test-A bar for it. Checked by grep; there is no `0.10`, `Type-I` or "stays null" in its
  description.
- `proposal_study2.tex` is not affected; this is Study 1.

**K1 — the Type-I gate.**
- **The conflict:** §9.1 read "remains below 0.05". The implementation, `_select_c_with_tie_break`,
  has admitted `≤ 0.05` since `cc2354b` (2026-05-13), before any §9 result existed.
- **Why it matters:** c = 0.5, the selected value, has a Type-I of **exactly 0.0500**, 100 of
  2,000 (`0.05 == 100/2000` in floating point). Replayed on the record, `≤` selects c = 0.5 and a
  strict `<` selects **c = 1.0**. Under the strict reading these would all have moved: ρ\*, the
  §9.2 threshold, the §7.6 cuts derived at c = 0.5, and the §6.8(v) record. At c = 1, job 989811
  read the clean O8 window as present, by 0.3 %.
- **Decision:** the owner kept `≤`, and the text now says "at or below".
- **Disclosure, which is the point of writing this down:** this amendment **follows** the result.
  The *reading* was not chosen after seeing the answer, since the code's `≤` is four months
  older than the result. But the *text's* resolution was chosen after seeing the answer. The
  fragility the §9.1 result block already discloses stands unchanged: a super-uniform test's
  Type-I converges onto α, so the estimate sits on the boundary by construction, and the gate
  wants an upper confidence bound or a threshold above α, not more replicates. Adopting such a
  rule would be a separate amendment.

**K5 — the tie band.**
- **The gap:** "Within 2 standard errors" named no standard error. The implementation used the
  independent-binomial SE of the difference. But `run_c_selection` scores every c on the **same**
  replicate draws, which is a paired comparison, and its own docstring said so.
- **Why it matters:** at n = 200 with the maximum at 0.80 and a rival at 0.74 (14 against 2
  discordant), the independent band ties them and selects the smaller c, while the paired band
  does not.
- **Decision:** the owner chose the **paired SE of the difference**.
- **Implementation, in this commit:**
  - `run_c_selection` keeps each replicate's decision per c, in `SelectionResult.power_rejections_by_c`.
  - `_select_c_with_tie_break` computes the matched-pairs band from those decisions.
  - `_select_c_with_tie_break` refuses decisions that disagree with the powers.
- **The legacy per-small-set sweep keeps the independent band.** Its cells use independent
  per-c seeds, so there that SE is the correct one.

**K8 — the Outcome-8 aggregate bar.**
- **The conflict:** §6.8(v)(b) read "the network-path Test A stays null on (v) (Type-I ≤ 0.05)".
  The control has used a 0.10 visibility bar (`DEFAULT_OUTCOME8_DEFLATION_VISIBILITY`) since
  `d331d03`, and §7.4 called it "locked", but it had no Appendix A row.
- **Decision:** the owner kept 0.10. §6.8(v)(b) now states it, and Appendix A gains the row.
- **The verdict is robust to either bar.** Test A's rate on (v) is already 0.09 at the set-scale
  grid's first point, so "clean window ABSENT" stands under 0.05 as well. Only the recorded
  window bound would have moved.

**Record corrections (K7 and K6; no rule change):**
- §9.1's result block said "Type-I arm at n = 2,000, not the 200 used for power". Both arms ran
  at n = 2,000 (`selection.json`; the `phase6_diagnostics.md` table header).
- The same block now reports the power standard error at every c. §9.1 requires it and no
  record carried it; the values are derived from the recorded p and n.
- `SelectionResult.power_se_by_c` now reports it for every future run.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. That §9 re-sequence selected
  c = 0.5 under `≤` and the independent band, which is exactly what K1 now states. Under the
  paired band the selection is provably unchanged: whatever the correlation between two c's
  decisions, 2 SE of the difference is at most (√(p₁q₁) + √(p₂q₂))·2/√n = 0.030, against
  c = 0.5's 0.1005 lead over c = 1.0. The recorded file keeps no per-replicate decisions, so this
  is the bound, not a recomputation.
- `docs/phase6_diagnostics.md` 2026-07-10 — **unaffected**. Its set-scale Outcome-8
  subsection measured the (v) window with the 0.10 bar, which K8 now states.

No recorded number moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit and the PDF
rebuild land in this commit, decided by the protocol owner on 2026-09-24.

---

## 2026-09-24 (second entry) — §9.1's tie band at tied maxima, and a selection that detects nothing fails

**Status of analysis at time of amendment:** none on the real archive. The subject is the §9
provisional pre-lock calibration. Found by the `controls/runners/` chunk-1 invariants lens
(`docs/controls_runners_review_2026-09-24.md`, findings I2 and I4). Both were reproduced before
they went to the owner, who decided them on 2026-09-24.

**Sections affected:**
- `pre_registration.md` §9.1: the selection rule gains two sentences.
- **Cascade into `proposal_v2.tex`:** the φ-scaling item of its "Calibration Steps" subsection
  restates the selection rule, and now carries both sentences.
- `proposal_study2.tex` is not affected; this is Study 1.

**I2 — tied maxima.** The first entry of today made the tie band the paired SE of the difference.
A paired SE needs a partner, and "the maximum" is a value; when two c share the top power, the text
did not say which to pair with. The implementation paired with the smallest such c, so the tie set
depended on the grid's order. Reproduced: with c = 0.5 and 1.0 both at 0.80, c = 0.25 at 0.75 is
outside 2 paired SE of 0.5 (0.031) and inside 2 paired SE of 1.0 (0.050).
- **Decision:** a c within 2 paired SE of **any** maximiser is tied. This is symmetric in the
  maximisers and leans toward the smaller c, as the tie-break already does.

**I4 — a selection that detects nothing.** A harness that cannot reject — a misconfigured B, where
every p-value sits above α — scored every power and every Type-I rate 0.0, and the selection
"succeeded" with the smallest c (reproduced at B = 19). Pass 1 normally prevents it; nothing
checked it.
- **Decision:** the selection **fails** if no admissible c's power exceeds 0.05, the Type-I bound.
- Also in this commit, and not a protocol change: c must be positive at both entry points, since
  c = 0 zeroes every level weight, scores p = 1 on every draw, and had been admitted.

**Implementation (in this commit):** `_select_c_with_tie_break` pairs each c with every maximiser
and fails an uninformative selection. Its 2-SE comparisons, paired and independent, are now decided
in exact integer arithmetic on the counts (finding I5, not a protocol change: in floating point a
gap of exactly 2 SE was judged by rounding).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. The recorded selection has a unique
  maximum (0.918 at c = 0.5), so I2 cannot apply, and a best power of 0.918 is far above 0.05, so
  I4 cannot apply. The integer comparison agrees with the floating-point one wherever the gap is
  not exactly 2 SE, and the recorded gaps are nowhere near it.

No recorded number moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit and the PDF
rebuild land in this commit, decided by the protocol owner on 2026-09-24.

## 2026-09-25 — §6.8's "power monotone" registers its 0.05 allowance; §9.1's uninformative-selection rule follows the Type-I bound

**Status of analysis at time of amendment:** none on the real archive. The subject is the §9
provisional pre-lock calibration. Found by the `controls/runners/` chunk-1 reuse lens
(`docs/controls_runners_review_2026-09-24.md`, findings R1 and R4). Both were reproduced before
they went to the owner, who decided them on 2026-09-25.

**Sections affected:**
- `pre_registration.md` §6.8 item 3: the monotone requirement states its tolerance, and its gate
  result says the recorded curve is monotone under that allowance, not strictly. Item (v)(a)
  names the same rule. Appendix A gains a row.
- `pre_registration.md` §9.1: the uninformative-selection sentence is bounded by the Type-I bound
  by name.
- **Cascade into `proposal_v2.tex`:** the φ-scaling item of its "Calibration Steps" subsection
  restates the uninformative-selection sentence, and now names the Type-I bound. Its
  synthetic-injection item never stated the monotone requirement, so R1 has no cascade there.
- `proposal_study2.tex` is not affected; this is Study 1.

**R1 — the monotone tolerance.** §6.8 item 3 required "power monotone in each generator's
magnitude" and named no tolerance. The implementation allowed a step down of 0.05. That value was
set on 2026-05-07, before any power curve existed, and recorded then as "not pre-registered".
Three copies of it existed. The one that decided the recorded §6.8.3 PASS was a literal in the
set-level curve runner that nothing audited, pinned or recorded: it could be changed to 0.02,
turning the recorded "monotone" false, with every test green. Both recorded curves need it. The
c = 0.5 curve steps down 0.06 → 0.05 and 0.14 → 0.11 at n = 100, which is 0.31 and 0.64 standard
errors of the difference. The c = 1 pass-1 curve steps down 0.09 → 0.06 → 0.04.
- **Decision:** register 0.05, disclosed as following the result, as the first 2026-09-24 entry
  was. A curve is monotone when no step down between adjacent magnitudes exceeds 0.05. The
  options not taken were a 2-SE rule, which the recorded curves also pass but which would be
  chosen after the result, and strict monotonicity, which fails both recorded curves on Monte
  Carlo noise at the null floor.

**R4 — the uninformative-selection bound.** The second 2026-09-24 entry made a selection fail "if
no admissible c's power exceeds 0.05, the Type-I bound". §9.1 itself anticipates an amendment
raising the Type-I bound above α, and the sentence did not say whether the rule would move with
it. The implementation bounded it by the Type-I bound. The Outcome-8 control's mirror of the rule
(review finding S2) uses the per-test α, since that control admits no Type-I rate. Both are 0.05
today.
- **Decision:** the rule follows the Type-I bound, as its reason ("above the admitted
  false-positive level") says. An amendment to the Type-I gate moves it too, and must list it.

**Implementation (in this commit):** one constant, `calibration_utils.MONOTONE_TOLERANCE`, and
one rule, `monotone_within`, decided in exact arithmetic on the counts. Every §6.8 monotone check
now reads them: the set-level curve, the per-window Outcome-8 control, the legacy sweep and
`PowerCurveResult`. Each set-level curve now records its tolerance. The I4 bound's code comment
names the coupling, and the Outcome-8 mirror's docstring says why it differs.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-05-07 — **basis**. First-chunk item 10 is where 0.05 was set
  and its derivation (two standard errors at n = 400) recorded. The protocol registers the value,
  not the derivation.
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**, re-read under the exact rule. The
  pass-1 and final curves remain monotone, both for Test A and for Phase 5. The set-level
  Outcome-8 control at c = 0.5 (job 990257) has Phase-5 power 0.04, 0.03, 0.02, 0.15, then 1.00,
  which is monotone at 0.05 and informative. The recorded selection's best power, 0.918, is far
  from any bound R4 could move.
- `docs/phase5_diagnostics.md` 2026-06-25 — **unaffected**. The per-window Outcome-8 control's
  Phase-5 power is 1.0 at every ρ, monotone under any tolerance.

No recorded number moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. The `.tex` edit and the PDF
rebuild land in this commit, decided by the protocol owner on 2026-09-25.

## 2026-09-25 (second entry) — §6.8(v)(c)'s {1, 6, 8} evidence is the set-level control; the per-window triad routed on a proxy

**Status of analysis at time of amendment:** none on the real archive. The subject is the §6.8(v)
Outcome-8 positive-detection control, a synthetic calibration. Found by the `controls/runners/`
chunk-1 conformance lens (`docs/controls_runners_review_2026-09-24.md`, finding F1). It was
re-measured before it went to the owner, who decided it on 2026-09-25.

**Sections affected:**
- `pre_registration.md` §6.8 item 3, generator (v), requirement (c): it now names the set-level
  control as the evidence, and why the per-window control is not.
- **Cascade into `proposal_v2.tex`: none.** Its synthetic-injection item describes generator (v)
  but not requirement (c), and its Outcome-8 entry already cites the set-scale result.
- `proposal_study2.tex` is not affected; this is Study 1.

**F1 — what the per-window triad measured.** The 2026-06-25 entry specified the discrimination
as a check on the measured structure: spectral identity, off-diagonal sign, and "Test A (rejects
(ii)/(iii), null on (v))". The per-window control, `power_sweep.run_outcome8_control`, routed its
visibility axis on a Monte Carlo aggregate variance-ratio proxy instead, with cuts at 1.5 and
1.05, plus a spectral floor of 0.3 and an identity tolerance of 0.35. None of the four is
registered. The substitution was disclosed only in `phase5_diagnostics.md`'s 2026-06-25 prose.
Re-measured at that control's geometry, its Test A rejects (ii) 0.09, (iii) 0.04 and (v) 0.08
at n = 100, so it cannot route (`phase6_diagnostics.md` 2026-09-25). That Test A is the retired
whole-window echo. The recorded triad PASS is therefore the proxy's: a check of how the
generators build the aggregate, not of the Test-A pole.
- **Decision:** requirement (c)'s evidence is the **set-level** control,
  `event_set_calibration.run_outcome8_verdict_discrimination`. It reads the live Test-A and
  Phase-5 verdicts at the selected c under the §5.1 construction, as the 2026-06-25 entry
  intended. The per-window triad is kept as a construction check, not as evidence for (c). The
  options not taken were registering the proxy and its four cut-points after the result, and
  routing the per-window control on its Test A, which would fail it for a reason unrelated to
  the pipeline.
- **What stands as the evidence.** The set-level record routes (v) at ρ_w 0/2/2/96 (both, A-only,
  P5-only, neither) against (ii)'s 95/0/5/0: the clean Outcome-8 window is absent at set scale,
  the reported-finding branch §6.8(v) and §7.4 already carry. (iii) → 6 at set scale is owed with
  the (iii)/(iv) set-level build decided on 2026-09-24.
- **Also in this commit, and not a protocol change:** both Outcome-8 controls refuse an odd egg
  count. §6.8(v) loads "half the eggs +√ρ, half −√ρ", so N is even; at odd N the generator leaves
  one egg unloaded, and the control failed by construction (finding F2).

**Implementation (in this commit):** `run_outcome8_control`'s docstring, criterion, routing
comment and cut-point comments say what the triad routes on and that it is not (c)'s evidence.
Consuming the set-level verdict at lock-in is the aggregator's work in review chunk 2, alongside
S1. The aggregator's label for these cut-points as "locked decision thresholds" changes there.

**Measurements affected:**
- `docs/phase5_diagnostics.md` 2026-06-25 — **superseded** as the evidence for §6.8(v)(c). Its
  numbers stand; its triad PASS is the proxy's, and the set-level record replaces it as (c)'s
  evidence.
- `docs/phase6_diagnostics.md` 2026-08-24 — **basis**. The set-level Outcome-8 record at c = 0.5
  (job 990257), now the evidence for (c).
- `docs/phase6_diagnostics.md` 2026-09-25 — **basis**. The per-window Test-A re-measurement.

No recorded number moves; one recorded PASS changes what it is evidence for.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-25.

## 2026-09-25 (third entry) — §6.7's provisional Phase-5 floor is the 2026-08-24 value; the stage that measures it now reads the curve the record came from

**Status of analysis at time of amendment:** none on the real archive. A transcription, and no
protocol change. Found by the `controls/runners/` chunk-1 linear lens
(`docs/controls_runners_review_2026-09-24.md`, round 8, finding L1 and its lead).

**Sections affected:**
- `pre_registration.md` §6.7 (the effect-size floor's provisional value).
- `pre_registration.md` §7.2, which quotes the same value. *Added the same day: this entry first
  listed §6.7 alone, so its own cascade stopped one section short, the defect it records. The
  next review round (the chunk-2 commitments lens) found it.*
- **Cascade into `proposal_v2.tex`: none.** It quotes no floor value.
- `proposal_study2.tex` is not affected; this is Study 1.

**What was stale.** §6.7 quoted the Phase-5 joint-RBF floor from the 2026-07-13 re-run, 2.82×10⁻³
at ρ\*_P5 = 2.90×10⁻⁴. The 2026-08-24 amendment re-sequenced §9 under the origin-restart
construction and updated six sections, but its list of affected sections omits §6.7, and §7.2
quotes the same value. Its record of
the floor is 2.239×10⁻³ at ρ\*_P5 = 2.714×10⁻⁴, with measured power there 0.80: the final curve's
Phase-5 crossing at the selected c = 0.5. §6.7 and §7.2 now quote that value. Nothing is re-measured. This
is the second time a cascade has been found stopping short of a section (2026-09-08 was the first).

**What made it hard to see (L1, implementation).** The calibration driver's `phase5-floor` stage
read the final curve's ρ\*_P5 under `--stage all` and the pass-1 curve's when run alone. The pass-1
curve's is 3.04×10⁻⁴, a different Monte Carlo draw, because the replicate seed includes the curve's
c. So the recorded floor could not be re-derived by the stage's own command. The stage now resolves
its curve as `--stage all` does, falling back to the pass-1 curve only where `all` would (selected
c = 1, or no c selected). Each floor file now records its source curve and ρ\*_P5. The recorded
value is unchanged, and the stage now re-derives it.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-08-24 — **basis**. Its table's §6.7 row (2.714×10⁻⁴ /
  2.239×10⁻³) is the value §6.7 now quotes.

No recorded number moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

## 2026-09-25 (fourth entry) — the lock-in gate's map, decided: a Phase-3 failure holds the analysis, §9.3 demotes Phase 4's consumers, §6.8.4 demotes every §7.6 outcome, a dead harness is refused, and the null controls need 200 replicates

**Status of analysis at time of amendment:** none on the real archive, and no lock-in has run.
Found by the `controls/runners/` chunk-2 commitments lens, which walked the protocol against the
lock-in aggregator (`docs/controls_runners_review_2026-09-24.md`, chunk 2, round 1, findings
K1–K4 and K7). Each finding was reproduced by driving the real `aggregate_verdicts` on verdict
directories before it went to the owner, who decided all six on 2026-09-25.

**Sections affected:**
- `pre_registration.md` §6.8's preamble (which failures block and which demote); items 1 and 2
  (the replicate minimum; the stand-in); item 3's generator-(v) paragraph (the dead harness);
  item 4 (what a failure demotes); item 5 (Outcome 13 added to the consumers of the Phase-4
  enrichment verdict).
- `pre_registration.md` §10's first two bullets: the demotion map, as a table, and the §9.3
  contingency. Appendix A gains a row.
- **Cascade into `proposal_v2.tex`:** its "Contingencies for Pipeline Problems" subsection. The
  Phase-3 bullet already said "disqualifying rather than demoting" and is unchanged. The Phase-4
  bullet's "Outcome 5 would … require stronger descriptive evidence" now names the consumers and
  that they leave the confirmatory set. The Phase-5 bullet's "Outcomes 1, 7" now names the map's
  1, 4, 6 and 8, which are unreachable as confirmatory outcomes.
- `proposal_study2.tex` is not affected; this is Study 1.

**K1 — a Phase-3 calibration failure.** The texts disagreed:
- the pre-registration: every §6.8.1–§6.8.5 failure "demotes the outcomes depending on the
  affected phase";
- the proposal (since 2026-08-16): a Phase-3 failure is "disqualifying rather than demoting … No
  main-set analysis runs";
- the aggregator: it demoted only the rejection-side outcomes {1, 3, 4, 6, 7, 12}. So Outcomes 2,
  8 and 11, which read the same failed Test A in its null zone, stayed confirmatory.

**Decision:** the Test-A arm of §6.8.1 or §6.8.2, or §6.8.3's set-level power gate, failing
**blocks lock-in**; the protocol holds until the failure is resolved by amendment. Test A is the
primary test, and a miscalibrated or underpowered one supports neither a confirmatory rejection nor
a confirmatory null. A sub-question under the other demotions: §10 said a dependent outcome is
"correspondingly modified (e.g., Outcome 1 without the Phase 5 component)", while the aggregator
makes it unreachable and cannot represent a modified outcome. **Decided: unreachable.** An outcome
whose other conditions are met is reported as exploratory, naming the failed control.

**K2 — the §9.3 block-length calibration.** The aggregator refused the whole lock-in, Phases 3
and 5 included. The pre-registration says the failure "blocks the tests that consume it", and §10
made Phase-4 enrichment descriptive, with "Outcome 5 requires stronger descriptive evidence", a
standard never specified. Outcome 13 (label-free enrichment) consumes the same verdict and was on
neither list.
- **Decision:** the outcomes that consume the Phase-4 enrichment verdict, **1, 3, 4, 5 and 13**,
  leave the confirmatory set. Outcome 5 is reported descriptively, and lock-in proceeds for
  Phases 3 and 5. The same holds for the enrichment verdict's descriptive-only zone. Outcome 13
  joins §6.8.5's list.

**K3 — the §6.8.4 XOR ablation.** A failure demoted 4 and 12, with the reason that §7.6 "cannot
be relied on", while 1 and 6 route on the same §7.6 correlation locus as 4.
- **Decision:** a failure demotes **1, 4, 6 and 12**, every outcome read through a §7.6 locus.
- **Also decided:** a generator-(iii) curve that is not monotone demotes 6, since §6.8 item 3 says
  (iii) confirms "Outcome 1 vs Outcome 6"; generators (i) and (iv) demote nothing.

**K4 — the Outcome-8 control's other failures.** §6.8(v) named only an absent clean window as "a
reported finding, not a calibration failure", and the aggregator applied that label to every
failure, including a harness that could not reject.
- **Decision:** a harness whose Phase-5 power never exceeds the per-test α on the grid has measured
  nothing, and its verdict is **refused**. A failure of requirement (a), or an absent or narrow
  window, remains a reported finding.

**K7 — the null controls' replicate count, and §6.8.1's substrate.** §6.8.1 and §6.8.2 named no
replicate count, and the aggregator accepted a control of 3 replicates. The aggregator also
accepted a synthetic stand-in for §6.8.1 while refusing one for §6.8.2, and the GCP pseudorandom
dataset cannot currently be acquired.
- **Decision:** at least **200** replicates for each, the runner's default.
- **Also decided:** a synthetic stand-in for §6.8.1 does not certify lock-in while that substrate
  question is open.

**Implementation:** the aggregator's gates, demotion map and audits, in the commits that follow
this one. None of this is exercised on data: `aggregate_verdicts` has no production caller yet
(the lock-in command is owed at lock time).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-25 — **basis**. Its section 3 is the replicate-count
  measurement behind K7's minimum: a 4.5× Type-I inflation is caught in 16% of runs at 3
  replicates and in 100% at 200.

No recorded number moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-25.


## 2026-09-25 (fifth entry) — Phase 4's enrichment test becomes an aggregate over every event window, with the recurring New-Year registrations excluded: the top-500 count had no power at the reported size

**Status of analysis at time of amendment:** none on the real archive; every number below is from
synthetic archives. Decided by the protocol owner across three dates after the measurements they
rest on: the all-windows rule on 2026-09-21, settling the `era_1` cell first on 2026-09-23, and on
2026-09-25 the exclusion window, the effect-size bar and the treatment of the B ≥ 10,000 rule.

**Sections affected:**
- `pre_registration.md` §2.2 (the unsupervised hypothesis and its test statistic); §4.3's table
  (the tuning set no longer calibrates a block length); §6.6 (the enrichment test, its rationale,
  and a record of the test it replaces); §6.8 item 5 (the Phase-4 control's null arms, its
  positive-control criterion and placements, and the diurnality diagnostic's role); §7.4 Outcome
  13 (its criterion and its diagnostic); §9.3 (retired); §10 (the §9.3 row of the demotion table,
  and its bullet); Appendix A (four rows replaced by six).
- *Added 2026-09-26:* §6.8's preamble, which still said a §9.3 failure demotes the Phase-4
  consumers; §9.4 ("alongside §9.1–§9.3"); and Appendix A's footnote, which listed the block length
  among the tuning-selected values. This entry retired §9.3 without reaching them, so its own cascade
  stopped three sentences short. The 2026-09-26 entry transcribes them. Found by the
  `controls/runners/` chunk-2 linear lens, and separately while drafting that entry.
- **Cascade into `proposal_v2.tex`:** the "Phase 4: Unsupervised Anomaly Scan" method paragraph;
  the block-length item of "Calibration Steps"; Outcome 13 in "Named Outcomes"; the
  unsupervised-corroboration paragraph of "Conditional Interpretations"; the Phase-4 bullet of
  "Contingencies for Pipeline Problems". The PDF is rebuilt.
- `proposal_study2.tex` is not affected; this is Study 1.

**Why.** The replaced test counted the registered events hit by the 500 highest-scoring of 1.58 M
windows. At the GCP's reported size its power was zero in every geometry: no score can lift a 0.33σ
window into the top 0.03%, so the count discarded the information an aggregate keeps. A literature
search the owner commissioned found one supported unsupervised route — keep the label-free score,
combine over **all** event windows against a calendar-shift null — and its measurement, with the two
repairs it needed, is the basis below.

**The adopted test (§6.6).** Archive-wide van der Waerden normal scores of the unchanged SigMahaKNN
score, computed from the ranking before any label is read; a label-free annual + semiannual harmonic
removed on day means; each event's scores summed over every window overlapping its registered
window and standardised, T = Σ z_e / √M; the p-value from the complete group of whole-day circular
calendar shifts, enumerated exactly; decision p < 0.01. Event labels still enter only after the
scoring is final, and the combination lives in the single sanctioned unblinding module, so the §3.2
blinding boundary is unchanged.

**The owner's decisions:**
- **Headline event set: every event whose run touches 29 December – 4 January is excluded.** A
  recurring New-Year registration and a date-fixed instrument feature are the same object to any
  label-free statistic; excluding the events removes both, and nothing label-free can separate
  them. At the 2026-09-19 registry snapshot the window removes 34 events — the 28 recurring New-Year
  registrations and six one-off events inside it, listed in §6.6. A ±7-day window was considered and
  declined: its eight further exclusions are all one-off events outside the modelled feature,
  among them the 2004 Indian Ocean tsunami and the Bhutto assassination, and none recurs.
- **Two sensitivity arms, reported and deciding nothing:** all events; and the headline set also
  excluding runs that touch 20–22 September. After correcting for the 365 calendar dates tested,
  the International Day of Peace is the only recurring registration other than New Year that beats
  chance (the New-Year cluster at 8.5× chance, P ≈ 10⁻¹⁸; Peace Day at 3.6×, P ≈ 10⁻⁴).
- **No effect-size conjunct.** The event-hit-odds bar of 2026-09-19 needs a top-k list. T is itself
  standardised, and its size at GCP scale is the measured power.
- **The exact shift enumeration satisfies B ≥ 10,000.** The rule bounds the resampling error of a
  sampled null. The complete group has none; the smallest attainable p is 1/D ≈ 1.8 × 10⁻⁴ for the
  main set's D = 5,479 days; sampling 10,000 shifts from 5,478 would add error, not information.

**Consequences that follow without a new decision.** §9.3's block length has nothing to calibrate
and is retired. Its §10 row carried the owner's 2026-09-25 (fourth entry) demotion of Outcomes 1, 3,
4, 5 and 13; the new null's calibration failure is §6.8.5 (a), whose row already carries that same
demotion, so the decision survives unchanged. §6.8.5 (c)'s diurnality diagnostic existed to choose
between the plain and the time-of-day-preserving bootstrap; the whole-day-shift null keeps time of
day by construction, so the diagnostic is reported and no longer gates.

**Proposed in the draft and approved as written by the owner on 2026-09-25:**
- **Outcome 13's diagnostic.** It re-ran the enrichment against the time-of-day-preserving
  bootstrap; the new null already keeps time of day, so that would re-run the primary test. The
  draft re-anchors it to the **week-shift null**, which also keeps day of week — the next matched
  covariate of §4.5. This null has not been measured on this route.
- **§6.8.5 made specific.** The structured-scores null arm names the non-stationary models it must
  include; replicate counts are sized to their own binomial resolution; the positive control plants
  its event-aligned anomalies both across each event's run and in its central window, because the
  all-windows rule's power depends on which.
- **Outcome 5's criterion is not touched, and remains open.** "Phase 4 identifies anomalous periods that
  do not enrich for events" was never operationalised — the base-outcome assembly reads it as a
  boolean input — and the aggregate test does not supply it any more than the top-k count did.
  The owner approved leaving it as it stands; it is flagged, not resolved.

**Implementation:** none yet, and none is claimed. Owed after adoption: the aggregate test in
`gcpsig.anomaly.enrichment`; the retirement of `gcpsig.controls.runners.block_length`; a re-specified
`gcpsig.controls.runners.phase4_enrichment_control`; the lock-in aggregator's §9.3 row; the
commitment-registry entries for §6.6, §6.8 item 5, §9.3 and Outcome 13; and a §9-style calibration of
the test through the production pipeline.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-19 — **superseded**. It measured the replaced top-k test at
  GCP scale (power 0 in every geometry). The result stands as the reason for this amendment and no
  longer describes the adopted test.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **basis**. The seasonal gap in the
  calendar-shift null, and the harmonic de-seasonalisation that repairs it at no power cost.
- `docs/phase4_diagnostics.md` 2026-09-20 — **basis**. The aggregate route's power, and the
  separation of the window rules on calibration.
- `docs/phase4_diagnostics.md` 2026-09-23 — **basis**. The repair measurement: the exclusion fixes
  the New-Year feature at every size, and the date-profile repairs do not compete.
- `docs/phase4_diagnostics.md` 2026-09-25 — **basis**. The `era_1` cell resolved NOMINAL on 1,200
  fresh archives, audited exact against its source.
- `docs/phase6_diagnostics.md` 2026-09-17 — **unaffected**. Cited for the sign-flip parity behind
  the disclosure that the test cannot see a directional shift; nothing it measured moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-21, 2026-09-23 and 2026-09-25.


## 2026-09-25 (sixth entry) — a missing control verdict never scores better than a failed one: a missing or dead §6.8(v) set-level verdict demotes Outcome 8, and a missing §6.8.5 verdict demotes Phase 4's consumers

**Status of analysis at time of amendment:** none on the real archive, and no lock-in has run.
Found by the `controls/runners/` chunk-2 claims lens (`docs/controls_runners_review_2026-09-24.md`,
chunk 2, round 2, finding C1), which drove the real `aggregate_verdicts` on verdict directories
before the finding went to the owner, who decided both parts on 2026-09-25.

**Sections affected:**
- `pre_registration.md` §6.8 item 3's generator-(v) paragraph (what a dead harness or a missing
  set-level verdict does at lock-in); §6.8 item 5 (what a missing §6.8.5 verdict does, replacing
  the "owed marker"); §10's demotion table (the §6.8(v) and §6.8.5(a) rows) and its amendment note.
- No cascade into `proposal_v2.tex`: it names generator (v) as Outcome 8's positive-detection
  control ("Calibration Steps") and states no lock-in consequence of that control, and its
  Phase-4 contingency bullet ("Contingencies for Pipeline Problems") already makes the enrichment
  consumers leave the confirmatory set when Phase 4 fails calibration; neither text is changed.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** After the fourth entry the lock-in gate treated a failed control and a missing one
differently at two places, and at both the missing verdict scored better:
- **§6.8(v).** A set-level harness that never rejected was *refused* — lock-in blocked — while a
  missing set-level verdict only warned "not run", with Outcome 8 reachable. Deleting the dead
  verdict turned a refused lock-in into a permitted one.
- **§6.8.5.** A failed (a) arm demoted Outcomes 1, 3, 4, 5 and 13, while a missing verdict only
  warned through the "owed marker". Deleting the failed verdict restored all five.

The protocol text was itself ambiguous: item 3 said (v) "imposes no new lock-in gate" and, in the
same paragraph, that a dead harness's "verdict is refused at lock-in"; item 5 said the controls
gate their outcomes "through the lock-in aggregator's owed marker, cleared only when both (a) and
(b) pass", though (b)'s shortfall is a reported finding by item 5's own text; and §10's table named
failures only.

**Decisions:**
- **§6.8(v): a missing set-level verdict, or a harness that never rejects, makes Outcome 8
  unreachable as a confirmatory outcome, and lock-in proceeds.** Neither blocks; this keeps item 3's
  "imposes no new lock-in gate". A live harness's shortfalls — (a) not monotone, or no clean window —
  remain reported findings.
- **§6.8.5: a missing verdict demotes Outcomes 1, 3, 4, 5 and 13**, as a failed (a) does, and as a
  missing §6.8.4 verdict already demotes its outcomes. A (b) shortfall remains a reported finding.

**Implementation:** `gcpsig.controls.runners.aggregator` in the commit that records this entry. Both
rows are keys of `_OUTCOMES_DEPENDING_ON`; the dead-harness refusal is removed from
`_audit_run_integrity`. `tests/controls/runners/test_aggregator.py` pins the invariant directly: for
every gate-bearing control, deleting its failed verdict neither permits a refused lock-in nor
restores an outcome.

**Measurements affected:** none. The change is to how the lock-in gate reads a missing or dead
verdict; no recorded number is re-read or moves. One consequence for a recorded result, disclosed:
the job-990257 set-level §6.8(v) result predates both the `harness_informative` field and the
`monotonic_tolerance` echo. Read by the gate as it stands, it is refused by the config audit for the
missing echo, and it demotes Outcome 8 as "not recorded" for the missing field. Before this entry the
second read as "the harness never rejected", though its Phase-5 power reaches 1.00 on the grid. The
owed event-set verdict writer (chunk 4) must re-derive both from the recorded run, or the control
must be re-run, before that result can speak at lock-in.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-25.


## 2026-09-25 (seventh entry) — §6.6's holdout windows are never scored, and the aggregate's rule for unscored windows is stated; the normal-score formula is named

**Status of analysis at time of amendment:** none on the real archive. Found while building the test
the fifth entry adopted; both decisions below were made by the protocol owner on 2026-09-25, with the
evidence in `docs/phase4_diagnostics.md` 2026-09-25 (second entry).

**Sections affected:**
- `pre_registration.md` §6.6 — the normal-score bullet (the formula named); the per-event bullet
  (the sum runs over scored windows, and the rule for an event with none); the null bullet (p counts
  only the shifts with a statistic); the "Holdout scope" sentence (corrected). Appendix A's
  "Phase-4 statistic" row.
- **Cascade into `proposal_v2.tex`:** the "Phase 4: Unsupervised Anomaly Scan" method paragraph now
  says each event's scores are summed over every *scored* window and that the holdout is fit-only
  and absent. The PDF is rebuilt.
- `proposal_study2.tex` is not affected; this is Study 1.

**The contradiction.** The scan has never scored the 10% variance-norm holdout: chunk 3's Decision 2
makes it fit-only, because a corpus member sits at distance zero from itself and would score low.
§6.6's "Holdout scope" sentence said those windows "remain in the ranked corpus", matching
`gcpsig.anomaly`. Written in `650e7fa`, it misread chunk 2's Decision 3, which says only that the
scorer *primitive* has no holdout exclusion — and says in the same place that the exclusion lives
in the scan driver. The fifth entry of today restated the sentence. The measurement scripts scored
the holdout windows, so the measured construction and the production pipeline differ by them.

**Decision 1 — the scan stands; §6.6 is corrected.** The holdout stays fit-only. The aggregate sums
over the windows the scan scored, and the holdout windows are absent from it, as are windows with no
active egg and the last grid positions, whose windows would overrun the span. *Rejected:* scoring
holdout windows against a corpus that omits each one (a change to reviewed scan code and the
scorer's contract), and scoring them as the measurements did (the self-distance bias chunk 3
rejected).

**Decision 2 — an event with no scored window at a position is dropped there.** At its own times or
where a shift puts it; M counts the remaining events, separately at every position, so every T is
standardised. A shift that leaves no event a scored window has no statistic and leaves the null, and
p = (1 + #{shifts with T ≥ T_obs}) / (1 + #{shifts with a statistic}). *Rejected:* counting such an
event as z = 0 with M fixed, which deflates T at shifts that land events in gaps and distorts the null
near outages.

**Also named, without a change of construction.** §6.6 called the scores "van der Waerden normal
scores", whose conventional form is Φ⁻¹(r / (n + 1)). The measurements used Φ⁻¹((n − r + ½) / n) for
rank r of n, rank 1 the most anomalous; §6.6 now states that formula, and ties follow the ranking's
own rule (the earlier window first). The two differ visibly only in the far tails.

**Evidence** (`docs/phase4_diagnostics.md` 2026-09-25, second entry). On a synthetic field whose
correlation is exactly what the standardisation assumes, production's gaps leave Type-I nominal
(0.0090 at α = 0.01 over 1,000 replicates) and Var(T) at 0.969 [0.889, 1.059], and cost 2.75 points of
power at a 0.67 operating point. With every window scored, production reproduces the measured
construction on the real calendar to 2.7e-15.

**Implementation:** `gcpsig.anomaly.enrichment.build_aggregate_score_field`,
`aggregate_event_arms` and `aggregate_enrichment`, tested against a brute-force transcription of
§6.6 with 22 of 22 mutants killed. Unwired: no production caller reaches it yet.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-20 — **unmeasured**. The route's power and the window rules'
  calibration were measured with every window scored and the holdout windows scored against a corpus
  that contained them. Not re-run under production's gaps; the second entry of 2026-09-25 bounds the
  gaps' effect on a synthetic field.
- `docs/phase4_diagnostics.md` 2026-09-23 — **unmeasured**. The repair measurement, on the same
  construction; not re-run under production's gaps.
- `docs/phase4_diagnostics.md` 2026-09-25 — **unmeasured**. The `era_1` resolution, on the same
  construction; not re-run under production's gaps.
- `docs/phase4_diagnostics.md` 2026-09-25 (second entry) — **basis**. The contradiction, the build's
  verification, and the gapped-grid measurement.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-25.


## 2026-09-25 (eighth entry) — the lock-in gate reads what it gates on: replicate counts from a resolution rule, §6.8.3's Phase-5 arm at ρ_w, M audited against 450, and §6.8.4 named c-invariant

**Status of analysis at time of amendment:** none on the real archive, and no lock-in has run.
Found by the `controls/runners/` chunk-2 invariants lens (`docs/controls_runners_review_2026-09-24.md`,
chunk 2, round 3), which drove the real `aggregate_verdicts` on 199 verdict directories. Each finding
was reproduced before it went to the owner, who decided all four on 2026-09-25.

**Sections affected:**
- `pre_registration.md`:
  - §6.8 item 3 (the Phase-5 arm's criterion);
  - §6.8 item 4 (§6.8.4 names no c, and why);
  - a new "Replicate counts" paragraph closing §6.8's items;
  - §6.8.7 (M and N_baseline audited);
  - §9.1 (the selection's floor);
  - §10's table (the Phase-5 row);
  - Appendix A (two rows).
- No cascade into `proposal_v2.tex`. Its "Calibration Steps" describe the φ-scaling selection
  rule, the threshold and the synthetic controls without replicate counts, state no pass criterion
  for the injection gate's Phase-5 arm, and name no c for the XOR test; none of that text changes.
- `proposal_study2.tex` is not affected; this is Study 1.

**I1 — replicate counts.** The gate read no replicate count but §6.8.1's and §6.8.2's, so a §9.1
selection at one replicate was accepted. Every producer and the driver defaulted the selection to
200: the count at which amendment 2026-08-24 records a Type-I arm excluding c = 0.5 and selecting
c = 1.0. The recorded selection's 2,000 came from a flag. **Decision (the owner chose "floors from
resolution", then the proposed rule, for all gates):**
- a rate compared with a registered cut p₀ needs SE at the cut ≤ min(p₀, 1 − p₀)/10;
- the 0.05 monotone allowance covers 2 SE of a step (n ≥ 800);
- a median needs a relative SE ≤ 5%.

The derived floors:

| result | floor |
|---|---|
| §9.1 selection, both arms | 1,900 |
| power curves | 800 |
| set-level §6.8(v) | 900 |
| Phase-5 floor | 400 |
| §6.8.4 | 400 |
| §6.8.5(a) | 9,900 (asked separately, since it was not in the first list) |
| §9.2 threshold | from its own quartiles |

§6.8.1 and §6.8.2 keep 200: theirs is a K–S test, not a rate against a cut.

**I5 — §6.8.3's Phase-5 arm.** No pass criterion was stated. Round 1 of the review translated the
legacy sweep's gate, read at the Test-A gate's magnitude, into "Phase 5 reaches the target anywhere on
the final curve", whose grid runs to 3ρ_w. Measured: a curve at 0.30 Phase-5 power at ρ_w, reaching
0.85 only at 3ρ_w, passed and demoted nothing. **Decision: Phase-5 joint power ≥ 0.80 at ρ_w, and
monotone.** The recorded run passes (ρ\*_P5 = 2.71×10⁻⁴ < ρ_w = 5.43×10⁻⁴).

**I4 — M.** Neither M nor N_baseline was audited, and a calibration at M = 1 was accepted.
N_baseline = 10 is registered and is audited as a transcription. **Decision on M: audit against the
nominal 450 until Phase 1 fixes it; the registered value then replaces it**, so a run at the wrong M
is refused loudly rather than remembered.

**§6.8.4's c (past the cap).** §6.8.4 names no c, and the gate cross-checked c only for §6.8.1,
§6.8.2 and the set-level §6.8(v). The verdict reads only per-level unadjusted p-values, which are
invariant to the φ-scaling. They were measured equal across five c on identical draws.
**Decision: no c requirement; the invariance is stated in §6.8 item 4 and pinned by a test**, so a
criterion that came to read the c-dependent adjusted p-values or level shares would fail it.

**Implementation:** in the commit that records this entry. The rule is one helper in
`gcpsig.controls.calibration_utils`. The producer and driver defaults are the floors. The gate
refuses a verdict under its floor, and now audits each sub-result's geometry as well as the
top-level echo. The Phase-5 arm reads the power at ρ_w. `test_the_verdict_does_not_depend_on_c`
pins §6.8.4.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-25 (second entry) — **basis**. It has the §6.8.4
  invariance measurement, the exact exclusion probabilities behind I1, and the floors against the
  record.
- `docs/phase6_diagnostics.md` 2026-09-25 — **unaffected**. Its §3 replicate measurement is the
  basis of §6.8.1/§6.8.2's 200, which the rule leaves in place.

One consequence for recorded results, disclosed. The provisional 2026-08-24 values stay valid as
provisional estimates, but at lock the gate will refuse the three recorded below their floors: the
curves (100), the set-level §6.8(v) control (100) and the Phase-5 floor (200). The §6.8.7 re-run at
the exact M before lock, already required, must meet the floors.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-25.


## 2026-09-25 (ninth entry) — the grids ρ\* is read on are registered, and the §9 effect-size floors reach the lock-in gate

**Status of analysis at time of amendment:** none on the real archive, and no lock-in has run.
Found by the `controls/runners/` chunk-2 seams lens (`docs/controls_runners_review_2026-09-24.md`,
chunk 2, round 4), whose probes were re-run against a fresh `22417a3` before the findings went to the
owner. The owner decided all three on 2026-09-25.

**Sections affected:**
- `pre_registration.md`:
  - §6.8.7 (the bracket grid's point count);
  - §6.8 item 3's generator-(v) paragraph (the set-level control's grids);
  - §6.8's "Replicate counts" paragraph (the floors' route, and a correction of the eighth entry);
  - Appendix A (two rows).
- **Cascade into `proposal_v2.tex`:** the "Synthetic injection / power analysis" item of "Phase 6:
  Controls and Validation", whose sentence "The grid is log-spaced over [ξ₀/3, 3ρ_w] with both
  anchors as named points" now states the count. The PDF is rebuilt.
- `proposal_study2.tex` is not affected; this is Study 1.

**S4 — the grid.** ρ\* (the 80%-power crossing that fixes the §9.1 selection point and the §9.2
threshold) is interpolated between grid points. The protocol fixed the endpoints and the anchors, not
the count. On the recorded powers:

| grid | pass-1 ρ\* | final ρ\* |
|---|---|---|
| the recorded 11 points | 4.59×10⁻⁴ | 4.11×10⁻⁴ |
| a legal 4 points, all on the recorded grid | 3.33×10⁻⁴ | 3.18×10⁻⁴ |

**Decision: register the 11-point grid** (nine log-spaced points plus ξ₀ and ρ_w), which every
recorded run used; the gate refuses a curve on any other. The set-level §6.8(v) control runs its own
grids, {0.2, 0.5, 1, 3, 9, 27, 81}·ρ_w and the dual c = 1 pole {ρ_w, 27ρ_w}, which the first question
wrongly grouped with the 11-point grid. **Decided separately: register those as recorded too.** Its
window bounds are interpolated on them in the same way. Both registered grids reproduce the recorded
grids bit for bit.

**S5 — the floors.** The §6.7 Phase-5 floor and the §7.2 Test-C floor were driver checkpoints: the
event-set verdict had no field for them, and a separate verdict is refused as an unknown id. So the
eighth entry's "The lock-in gate refuses a verdict below its floor", and its note that the gate
"will refuse … the Phase-5 floor (200)" at lock, were false of the floors when written. **That was my
error, in the eighth entry's own text.** **Decision: route both into the gate.** The event-set verdict
carries both, assembled by the owed chunk-4 writer. The gate refuses a floor that is missing, off the
registered geometry, below its replicate floor, or not measured where it is defined:
- the Phase-5 floor at the final curve's ρ\*_P5;
- the Test-C floor at its ρ\* and the selected c.

The rate rule governs the Phase-5 floor's count (400). Both floors are medians, so the median rule
applies to each as well. The producer now records the Phase-5 point's joint-MMD quartiles, which it
did not before.

**Implementation:** in the commit that records this entry. The same round also fixed three
implementation findings that needed no protocol change:
- the gate ties the §9.1 selection to pass 1's ρ\* and the §9.2 threshold to the final ρ\*, and audits
  pass 1's α and target (S1);
- the selection, threshold and Test-C floor record their geometry and seed, which the gate audits
  (S2);
- §6.8.3's Test-A gate is recomputed from the final curve (S3).

**Measurements affected:** none re-read. The record satisfies every new check that reads it: the grid
equalities, the two ρ links, and the Phase-5 floor's ρ\*_P5. The recorded selection, threshold and
Test-C floor predate their echoes, so the gate cannot audit them. Like the curves already below their
floors (eighth entry), they stay provisional, and the §6.8.7 re-run at the exact M before lock
produces them anew.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-25.

## 2026-09-26 — §6.8.5(a)'s null arm is split: Type-I is resolved on the production score path, and the real scan is checked for what the score level cannot represent

**Status of analysis at time of amendment:** none on the real archive; every number below is
synthetic. Decided by the protocol owner on 2026-09-26, on measurements made the same day.

**Sections affected:**
- `pre_registration.md` §6.8 item 5: (a) rewritten as four parts; (b)'s scan-recall requirement given
  its substrate; (c)'s substrate named.
- `pre_registration.md` §6.8's "Replicate counts" paragraph and Appendix A's "Derived replicate
  floors" row: which parts of §6.8.5(a) the 9,900 floor governs. Two Appendix A rows added for the
  new constants.
- **The fifth 2026-09-25 entry's cascade, completed.** That entry retired §9.3 but reached neither
  §6.8's preamble, which still said a §9.3 failure demotes the Phase-4 consumers, nor §9.4
  ("alongside §9.1–§9.3"), nor Appendix A's footnote, which listed the block length among the
  tuning-selected values. All three are transcribed here, and the fifth entry's "Sections affected"
  records the omission. Found by the `controls/runners/` chunk-2 linear lens and, separately, while
  drafting this entry.
- **Cascade into `proposal_v2.tex`: none.** The proposal has no item for the Phase-4 enrichment
  control. Its only statement of
  Phase 4's calibration, in "Contingencies for Pipeline Problems" ("if its whole-day-shift null shows
  inadequate control of the false positive rate on the synthetic null archives"), is true of the
  split arm as written.
- `proposal_study2.tex` is not affected; this is Study 1.

**Why.** As written, (a) pushed synthetic null RNG through the full scan → score → aggregate path,
and the eighth 2026-09-25 entry set its floor at 9,900 replicates. Nobody had priced a replicate.
One full-archive pass costs about 58 core-hours on the current code: ~1.2 to emit the RNG, ~22 for
the per-window features, ~35 for the kNN. A batched kNN (measured: 0.9 core-hours per pass) brings
it to ~24. At 9,900 replicates that is 240k–575k core-hours for one arm, against a Phase-4 line of
about 2,000 (`docs/phase4_diagnostics.md` 2026-09-26). *(Corrected 2026-09-26: those figures were extrapolated from a 4-day
archive. Measured at production scale the scan reads a window from a year file in 0.90 s, not
50 ms, and a replicate costs about 560 core-hours; the 9,900-replicate route would have cost about
5.5 M core-hours. The decision stands on a larger margin — `docs/phase4_diagnostics.md`
2026-09-26, third entry.)*

The arm does not need the real scan for every replicate, because of what the §6.6 p-value is. It is
a permutation p over the complete group of whole-day circular shifts, valid whenever the
de-seasonalised field's law is invariant under them. Structure inside a day travels whole with a
whole-day shift, so it can change how an event's sum is weighted but never the p's validity. What
can break validity is structure across days that a finite, wrapped span does not preserve: drift,
fixed-date features, the wrap, the harmonic fit, the gaps. A stationary field with the scan's
geometry exercises all of those at score-level cost. What the real scan must still show is that
its field carries no cross-day structure the model lacks, and one full-archive replicate supplies
1.58 M windows toward that.

**The owner's decisions:**
- **Split the arm.** Type-I is resolved at 9,900 score-level replicates on the scan's exact
  geometry. The real scan runs on a few full-archive null replicates, checked for cross-day
  structure.
- **The structured arm is a hybrid.** Score-level structured fields at 9,900 per model carry the
  resolution, each structure imposed through the kNN score's response to it as measured on kNN
  archives. A kNN-archive cross-check of 1,000 per model covers the nonlinearity the score level
  lacks. The alternatives were kNN archives at 9,900 per model (~150k core-hours) and score-level
  fields with no cross-check. The hybrid's cost is ~18k core-hours: seven models at ~2.5
  core-hours per kNN archive, against the ~15k estimated for six when it was chosen, the seventh
  being the all-structures composite.
- **The §9.3 residue is transcribed in this entry** rather than in a separate one, since this entry
  rewrites §6.8's item 5 anyway.

**What changes (§6.8 item 5 (a)).**
- **(a-i) Null substrate.** A stationary score field with the scan's overlap correlation: each window
  the normalised sum of its three 300-s blocks. It sits on the production grid (the archive span at
  the 300-s stride, a uniform 10% holdout drawn as the scan draws it, the two unscored end positions)
  and goes through the production score → aggregate path against the real event calendar. 9,900
  replicates.
- **(a-ii) Structured.** The same field, one model per set of 9,900 replicates:
  - era drift;
  - smooth seasonality peaking in December;
  - smooth seasonality peaking in March (the quadrature phase);
  - a fixed-date New-Year feature;
  - weekly structure;
  - diurnal structure;
  - all of them together, with bursts.

  The sizes are the adoption measurement's (`docs/phase4_diagnostics.md` 2026-09-20 to 2026-09-25).
  *(Corrected 2026-10-21, third entry: those runs do not hold all seven sizes; §6.8 item 5 now
  states 1× for each single structure, as built and run, and since 2026-10-22 (second entry) the
  unit's value and the composite's bursts.)*
  Each structure enters the score field through the kNN score's response to it, regressed on kNN
  archives that the cross-check below does not read.
- **(a-iii) kNN cross-check.** Every (a-ii) model is also read on 1,000 fresh kNN archives:
  per-second synthetic archives carrying the model, scored with the exact production kNN in its
  44-dimensional span. At 1,000 no Type-I rate can be resolved against 0.01, so this is a test for
  inflation, not a rate against a cut. A model fails if the headline rejects in **22 or more** of its
  1,000: per-model size 0.00065, 0.005 family-wise over the seven. Its power is 0.99 against a true
  0.035 (the size the `era_1` flag raised, `docs/phase4_diagnostics.md` 2026-09-23), 0.95 against
  0.03 and 0.76 against 0.025.
- **(a-iv) Scan fidelity.** Synthetic null RNG with diurnal network composition goes through the real
  scan → score path on **three** full-archive replicates. The statistic is the Box–Pierce Q of the
  daily means of the de-seasonalised normal scores over day lags 1–7, summed over the three. It must
  lie below **38.94**, the 99th percentile of the same statistic on (a-i)'s field, measured on 2,000
  replicates (χ²₂₁: 38.93). The check detects a persistent day-level drift of 0.02 of a score SD with
  power 1.00, and 0.01 with 0.12. Reported alongside: the lag-1 and lag-2 correlations against the
  modelled 2/3 and 1/3, and each replicate's §6.6 p. The pseudorandom stream, when wired, is read by
  the same check on its own single-replicate band, 18.42.

In (a-i) and in every (a-ii) model, the §6.6 p is required uniform with Type-I ≤ 0.01 within the
resolution rule. A failure of any part is a failure of (a) and demotes Outcomes 1, 3, 4, 5 and 13
by §10's map.

**(b) and (c).** The power-vs-magnitude curve is read at score level: effects planted in score units
at event windows (across each run and in its central window) and at random non-event windows. Scan
recall, which only the real scan can show, is read on one further full-archive replicate carrying
generator-(ii) plants at both placements. Recall for each placement is the mean normal score of its
planted windows. It needs a replicate of its own because a plant in (a-iv)'s replicates would be
read there as structure. (c)'s diurnality reading is taken on (a-iv)'s replicates, which carry the
diurnal network composition it names.

**Implementation:** none yet, and none is claimed. Owed:
- the §6.8.5 control's re-specification in `gcpsig.controls.runners.phase4_enrichment_control` for
  (a-i), (a-ii) and the score-level (b);
- a library port of the kNN-archive generator, and the structure-response regression;
- an emitter option for diurnal network composition;
- the Atlas drivers for (a-iii), (a-iv) and the recall replicate.

The lock-in gate's reads of the §6.8.5 verdict are unchanged: its seed, α, replicate count,
synthetic-stand-in flag, `type_i.passed` and `positive.discrimination_passed`. (a-iii) and (a-iv)
fold into `type_i.passed`.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-26 — **basis**. It prices the full-scan replicate, argues why
  a score-level arm can carry the resolution, and sizes (a-iv)'s band. It also records the band's
  first, mis-sized power alternatives, disclosed, not re-cut.
- `docs/phase4_diagnostics.md` 2026-09-26 (third entry) — **re-measured**. The full-scan replicate
  priced on the cluster at about 560 core-hours, ten times the first entry's extrapolation; the
  decision holds on a larger margin. *(Added 2026-09-26.)*
- `docs/phase4_diagnostics.md` 2026-09-25 (second entry) — **basis**. (a-i)'s field and gap rule are
  its gapped-grid construction, on which the production aggregate read Type-I 0.0090 over 1,000
  replicates.
- `docs/phase4_diagnostics.md` 2026-09-20 — **basis**. The kNN-archive construction (a-ii) and
  (a-iii) reuse, and its per-replicate cost.
- `docs/phase4_diagnostics.md` 2026-09-23 — **basis**. The `era_1` flag whose size, a true 0.035, sets
  (a-iii)'s power target.
- `docs/phase4_diagnostics.md` 2026-09-25 — **unaffected**. The `era_1` cell's ERA-NOMINAL verdict
  was read on kNN archives with every window scored; this entry reads the same construction and
  changes nothing it measured.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-26.

## 2026-09-26 (second entry) — Phase 4's event set: the events GCP's Include column rejects leave the headline and return as a reported sensitivity arm

**Status of analysis at time of amendment:** none on the real archive. Decided by the protocol owner
on 2026-09-26, on counts taken the same day from the registry, reachable again.

**Sections affected:**
- `pre_registration.md` §6.6: "Event set (headline)" is built from the events the registry's Include
  column does not reject; "Sensitivity arms" gains (iii), the headline rule with the Include column
  ignored.
- `pre_registration.md` §4.2: one sentence placing the Include column in Phase 4's event set and in no
  other analysis this entry touches.
- `pre_registration.md` Appendix A: the "Phase-4 headline event exclusion" and "Phase-4 sensitivity
  arms" rows.
- **Cascade into `proposal_v2.tex`:** the "Phase 4: Unsupervised Anomaly Scan" method paragraph
  (the headline set's definition and its sensitivity arms). The PDF is rebuilt.
- `proposal_study2.tex` is not affected; this is Study 1.
- `docs/preregistration_design_notes.md` 2026-09-10 recorded the fork with neither arm adopted; it
  stays as the record of the question, and this entry is its answer.

**Why.** `from_event_registry` once dropped every event GCP's Include column marks `No`, so the
Phase-4 contrast silently inherited GCP's curation. §4.2 never mentions the column. The 2026-09-10
note made the choice explicit at every call site but adopted neither arm: the count that should
inform it did not exist, because the registry page had returned 404 since 2026-05-06. It is reachable
again. Today's snapshot is byte-identical to 2026-09-19's (sha256 `ee5479c1…`). On the main set it
holds 447 events with windows: 434 accepted, 10 accepted with a note, and 3 rejected
(`docs/phase4_diagnostics.md` 2026-09-26, second entry). The rejected three are #66 (2000-12-31,
30 min, "Not Prespec"), #81 (2001-09-11, 20 h, "Not Prespec") and #116 (2002-09-11, 24 h, "Inadeq
Spec"). The New-Year exclusion removes #66 either way, so in practice the fork decides whether 9/11
and its first anniversary enter the headline.

**The owner's decision: GCP's curation for the headline, the unfiltered registry reported.**
- An event its own curators say was not pre-specified is the post-hoc selection this project exists
  to exclude. Admitting it for the sake of label-independence would trade one flexibility for
  another.
- The curation in question cannot flatter a positive result. It removes the GCP's most prominent
  claimed effect.
- Reporting the unfiltered set keeps the curation visible rather than making it an invisible
  pre-processing step, which is §8's precedent for out-of-bound retention.

**What changes (§6.6).**
- **Headline event set:** the main-set events the registry's Include column does not reject
  (accepted, or accepted with a note), minus every event whose run touches 29 December – 4 January.
  444 events before the New-Year rule at the 2026-09-26 snapshot.
- **Sensitivity arm (iii), reported and deciding nothing:** the same rule on the registry with the
  Include column ignored. At the snapshot this adds #81 and #116.

**Implementation:**
- The Phase-4 run takes the rejected events as a separate, required argument and reports arm (iii).
- The headline basis is `from_event_registry(include_excluded=False)`.
- The §6.8.5 control reads the headline calendar.
- The registry entry `s1-phase4-event-set-curation` is closed as decided.

**A disclosure.** The measurement calendar every Phase-4 run since 2026-09-19 read already applied
this entry's headline rule to the Include column. `cmd_calendar` in
`scripts/study1_phase4_targeted_power.py` dropped `is_excluded` events, a keyboard-level choice made
before the fork was decided. The recorded numbers are therefore on the set now adopted. The fork was
decided on the count, not on them.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-26 (second entry) — **basis**. The snapshot and the Include
  counts.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **unaffected**. Its calendar dropped the
  rejected events, as the headline now does. The only difference, event 493 on the longer main-set
  grid, touches a calendar, not a construction.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-26.

## 2026-09-26 (third entry) — Outcome 5 gets a criterion: the headline does not enrich and the scan's scores carry structure across days

**Status of analysis at time of amendment:** none on the real archive. Decided by the protocol owner
on 2026-09-26.

**Sections affected:**
- `pre_registration.md` §7.4 Outcome 5: the criterion is stated.
- `pre_registration.md` §6.6: the statistic is reported alongside the enrichment decision, which it
  does not enter.
- `pre_registration.md` §6.8 item 5 (a-iv): the check is named as the criterion's calibration.
- `pre_registration.md` Appendix A: one row added.
- **Cascade into `proposal_v2.tex`:** the Outcome 5 item of "Named Outcomes", which gains its
  operational reading. The decision tree's edge ("anomalies, not event-linked") stands. The PDF is
  rebuilt.
- `proposal_study2.tex` is not affected; this is Study 1.

**Why.** Outcome 5 — "Phase 4 identifies anomalous periods that do not enrich for events" — was
never operationalised. The outcome assembly reads it as a boolean that nothing produced. Under the
top-500 design "anomalous periods" meant the 500 highest-scoring windows, and 500 highest windows
exist in pure noise, so the reading was always true. The aggregate test adopted by the fifth
2026-09-25 entry produces no list of periods at all. That entry flagged the gap and left it.

**The criterion.**
- **Statistic:** the Box–Pierce Q of the daily means of the de-seasonalised normal scores, over day
  lags 1–7.
- **Outcome 5 fires** when Q exceeds 18.42 and the §6.6 headline is not enriched.
- **Why this reads "anomalous periods":** real instrumental trouble persists. A drifting egg, a
  change in the reporting roster or a run of outages makes neighbouring days alike and Q large;
  independent days leave Q near 7.
- **Where the band comes from:** it is the 99th percentile of the same statistic on a stationary
  field with the scan's geometry, measured on the production score path
  (`docs/phase4_diagnostics.md` 2026-09-26). §6.8.5 (a-iv) shows the real scan adds no such
  structure to a stationary null, so a large Q on the real archive is structure in the archive — the
  instrumental non-stationarity Outcome 5 names.
- **Not counted:** structure inside a day, smooth seasonality (its fitted amplitude is reported), and
  an isolated anomalous day.

**The owner's decision:** this statistic, over three alternatives:
- the same Q before de-seasonalisation, so that seasonality counts;
- Q or a Bonferroni bound on any single day, so that bursts count;
- leaving the outcome open.

**An expectation, stated before any data.** The network grew from about 30 to about 65 eggs over the
main set. If that change reaches the kNN scores, Q will exceed the band on the real archive. A
result whose Phase 3 and Phase 5 are null and whose headline does not enrich then reads Outcome 5,
not Outcome 2. That is Outcome 5's meaning, but it makes Outcome 2 hard to reach, and the report
will say so if it happens.

**Implementation:** the Phase-4 run computes Q and reports the Outcome-5 input
(`phase4_event_independent_anomalies`), with the fitted seasonal amplitude. The statistic has one
home, which the §6.8.5 control's (a-iv) also reads. The lock-in gate audits its lags and band.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-26 — **basis**. The band and the statistic's reach.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-26.

## 2026-09-26 (fourth entry) — Outcome 3 loses its Phase-4 arm: a robust rejection the scan does not enrich keeps its mechanism outcome, not corroborated

**Status of analysis at time of amendment:** none on the real archive. Decided by the protocol owner
on 2026-09-26.

**Sections affected:**
- `pre_registration.md` §7.4 Outcome 3: the "or fails Phase 4 enrichment" arm is removed, with the
  routing that replaces it stated.
- `pre_registration.md` §6.8 item 5: Outcome 3 leaves the list of outcomes that consume the
  enrichment verdict.
- `pre_registration.md` §10: the §6.8.5(a) row and the "Phase 4's null fails calibration" bullet
  demote {1, 4, 5, 13}, not {1, 3, 4, 5, 13}.
- **Cascade into `proposal_v2.tex`:**
  - the Outcome 3 item of "Named Outcomes";
  - the Phase-4 bullet of "Contingencies for Pipeline Problems", now listing the outcomes 1, 4, 5 and
    13;
  - the decision tree's Outcome 3 edge ("dies under Test D / scan" becomes "dies under Test D");
  - the governance note under the tree, whose worked example cited the removed arm.
  
  The PDF is rebuilt.
- `proposal_study2.tex` is not affected; this is Study 1.

**Why.** §7.4 made a Phase-3 rejection that fails Phase-4 enrichment "fragile" (Outcome 3). §7.7's
assembly ("Outcome 1 is the conjunction across all three sources … the other rejection outcomes are
the patterns where one or more of those conjuncts fails") and the proposal's tree read Phase 4 as
corroboration: the tree sends only *weak* results to Outcome 3. §7.4's precedence settled one cell,
which became Outcome 4 on 2026-09-18 ("not corroborated by Phase 4"). The outcome assembly refused
the other 512 cells of its input space rather than choose. They are rejections that survived Test D
and the genuineness gate, failed enrichment, and fall into three groups:
- directional (192);
- correlation-localised, with Phase 5 null or not run (128);
- unlocalised (192).

What is now known about Phase 4 decides it. At the GCP's reported size the aggregate test detects a
spread correlational effect with power 0.895 and a spread volatility effect with 0.775. It is nearly
blind to an effect confined to one short window, and it **cannot see a directional shift at all**,
because a label-free score is sign-blind (`docs/phase4_diagnostics.md` 2026-09-20). A test blind to
an effect is no evidence against it. The fragility reading would have made Outcome 12 practically
unreachable: every directional rejection, however robust, would have been called fragile for what
the scan cannot see.

**The owner's decision: the corroboration reading.** It was chosen over the fragility reading, and
over a split by what Phase 4 can see. That split would have made the same miss mean "fragile" with a
null Phase 5 and only "not corroborated" with a relational one (Outcome 4), and it would rest
fragility on a miss rate of 10–22%.
- **Outcome 3 means failing Test D.**
- **A robust rejection that fails enrichment is routed by its §7.6 locus and Phase 5**, like any
  rejection:
  - directional → Outcome 12;
  - correlation with a null Phase 5 → Outcome 6;
  - correlation with a relational Phase 5 → Outcome 4, as written;
  - no Phase-5 verdict → §7.5.
- **Each such result is reported as not corroborated by Phase 4.**
- **Unlocalised rejections** stay with the separate question of a rejection §7.6 does not localise,
  which the assembly refuses whether or not Phase 4 enriches.

**The consequence for §10.** Outcome 3 no longer reads the enrichment verdict. A §6.8.5(a)
calibration failure, or a missing §6.8.5 verdict, can no longer make it wrong, so it leaves the
demoted set. Outcomes 6 and 12 do not read the verdict either: they are reached with or without
enrichment.

**Implementation:**
- The outcome assembly routes the 320 cells.
- Its result carries whether Phase 4 corroborated a rejection outcome.
- The lock-in gate's Phase-4 consumer set becomes {1, 4, 5, 13}.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-20 — **basis**. Phase 4's power at the GCP's size by effect
  and geometry, and its blindness to a directional shift, on which the decision rests. It routes no
  result to Outcome 3, 6 or 12 and is not moved: nothing recorded read the enrichment verdict through
  Outcome 3.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-26.


## 2026-09-26 (fifth entry) — §6.8.4 is run at a measured detection edge, at a registered geometry; §6.8.1/§6.8.2's Phase-5 arm is §6.7's primary; §6.8 item 4's record is provisional

**Status of analysis at time of amendment:** none on the real archive. Found by the `controls/runners/` chunk-3 commitments lens (`docs/controls_runners_review_2026-09-24.md`, chunk 3, round 1). Its probes were re-run against a fresh `dea0f57` before the findings went to the owner. The owner decided all three on 2026-09-26.

**Sections affected:**
- `pre_registration.md` §6.8 item 1, and item 2 by reference: the Phase-5 arm defined.
- `pre_registration.md` §6.8 item 4: the rejection-rate threshold, the geometry and the magnitude rule stated, and the re-verification record marked provisional.
- `pre_registration.md` Appendix A: four rows.
- **No cascade into `proposal_v2.tex`.** Its "XOR-ablation test" item names no magnitude, geometry or threshold, and its pseudorandom and shuffled-event items name no Phase-5 arm.
- `proposal_study2.tex` is not affected; this is Study 1.

**K3 — §6.8.4's magnitudes, geometry and threshold.** §6.8 item 4 states the directional rule, level 1 detecting (i) and some level ≥ 2 detecting (ii). It did not state the substrate magnitudes, the geometry, or (in item 4 or Appendix A) the 0.80 threshold. The lock-in gate still audited the runner's defaults as pre-registered: a bias offset of 0.05 (about 1.41σ per egg-second), AR ρ 0.5, N = 5 and 20 + 20 windows. At that geometry the defaults sit about 100× and 10× above the detection edge: at ρ = 0.05 the (ii) rate is 0.60, and the check fails (`docs/phase6_diagnostics.md` 2026-09-26, second entry). So §6.8.4 could not fail for a working pipeline, and a pipeline reading the wrong level could still pass at magnitudes where every level rejects.

**Decision: the magnitudes are set at a measured detection edge, at a registered geometry.**
- **Geometry:** N = N_cal = 30 eggs per window (§6.8.7), 20 + 20 windows, T\* = 900 s, L\* = 5, τ_s\* = 3 s, B = 10,000.
- **Magnitudes:** for each substrate, the smallest point of a factor-2 grid whose rate, measured on synthetic data at n = 400, reaches **0.90**:
  - (i) the bias offset, on {0.05·2⁻ᵏ}, reading the level-1 rate;
  - (ii) the AR coefficient, on {0.5·2⁻ᵏ}, reading the level-≥2 rate.
- **When:** the magnitudes are measured and registered before lock. The run on Atlas is owed.
- **The pass rule:** each rate at least **0.80** over at least 400 simulations. That is the threshold the eighth entry's floor was derived from, and it is now stated in item 4 and Appendix A. At a 0.90 edge the margin to 0.80 is about six standard errors at n = 400.
- **Chosen over:**
  - registering the recorded N = 30 geometry at the current magnitudes, which would stay a saturated check;
  - registering the runner's current values and disclosing a wiring check.
- **Asked separately:** the geometry and the grid rule, N = 30 and the first grid point at or above 0.90.

**K4 — the §6.8.1/§6.8.2 Phase-5 arm.** §10 makes its failure demote Outcomes 1, 4, 6 and 8, but §6.8 never defined what it tests. The code failed the arm if either the §6.7 M_b joint headline or the exploratory D⁽²⁾ null stream failed K–S. A uniform M_b stream beside a non-uniform D⁽²⁾ stream therefore demoted four outcomes, against §12.1's "no entry gates any §7.4 outcome".

**Decision: the arm is §6.7's primary.** It passes when the M_b joint headline's null p-values are uniform under K–S at α = 0.05. The D⁽²⁾ stream is K–S-tested and reported, and gates nothing. Chosen over keeping D⁽²⁾ as a conjunct with a §12.1 carve-out, and over letting it demote only its own reading.

**K7 — §6.8 item 4's record.** Item 4 said its re-verification was "done". That run (2026-07-13: N = 30, n = 40, B = 1,000, through the runner's private helpers) sits below the floor the eighth entry set for §6.8.4 (400), and at the magnitudes K3 replaces. The eighth entry's "Measurements affected" field omitted it. **Decision: disclosed as provisional.** It stays a construction check of the sub-path adaptation until the registered run.

**Implementation, in the commit that records this entry:**
- The §6.8.1/§6.8.2 Phase-5 verdict reads the M_b joint stream only, and reports D⁽²⁾.
- The XOR runner's default egg count is N_cal, and the gate audits the registered geometry, including the window counts.
- The magnitudes stay the runner's provisional defaults until the edge run registers them.

The same round moved §6.8.1/§6.8.2's Test-A arm onto the τ_s = 3 feature (finding K1), since §6.8 item 1's "Run Phase 3 Test A" is §6.1's Test A. That needed no protocol change.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-07-10 — **superseded**. Its §6.8.4 re-verification subsection (2026-07-13) ran at magnitudes this entry replaces and below the 400-replicate floor. It stays as the record that the sub-path adaptation holds, not as §6.8.4's verdict.
- `docs/phase6_diagnostics.md` 2026-09-26 (second entry) — **basis**. It measured the detection edge the decision rests on, the construction K1 corrects, and the D⁽²⁾ conjunct.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-26.


## 2026-09-26 (sixth entry) — §6.8 item 4: two recorded mechanisms corrected; substrate (ii)'s level-1 rate is reported

**Status of analysis at time of amendment:** none on the real archive. Found by the `controls/runners/` chunk-3 claims lens (`docs/controls_runners_review_2026-09-24.md`, chunk 3, round 2). I re-ran its probes against a fresh `73d4acc` before the findings went to the owner, who decided both on 2026-09-26.

**Sections affected:**
- `pre_registration.md` §6.8 item 4: two sentences replaced. The pass rule is unchanged.
- **No cascade into `proposal_v2.tex`.** Its "XOR-ablation test" item asks that "the level-1 and level-2+ MMDs respond as theoretically predicted" and names no mechanism. This entry brings the recorded prediction into line with it.
- Appendix A: no row. A reported quantity carries no value to lock.
- `proposal_study2.tex` is not affected; this is Study 1.

**C1 — "the sub-path partially restores the level-1-null property".** False. Each sub-path's lift runs its time channels 0 → 1 and its value channels 0 → the segment sum. Level 1 of a signature is the total increment. So level 1 of the §5.1 feature is (1, S/m, 1, S/m) against the whole window's (1, S, 1, S), and a per-level permutation p-value is invariant to that rescaling. Measured: on 12 identical draws, the level-1 p-values were identical across the two constructions. The recorded 0.10 against 0.18 (2026-07-13) compared draws seeded with different labels.

**Decision:** the sentence is replaced with the fact, that level-1 verdicts do not depend on the construction. No rule changes.

**C3 — the mechanism behind removing "level-1 null on (ii)".** This entry's 2026-07-07 predecessor removed both symmetric null clauses. For (ii) it gave this reason: cumulative-summing an AR(1) inflates the level-1 variance by (1 + ρ)/(1 − ρ), and "the unbiased MMD² — sensitive to **any** distributional difference … therefore can reject at level 1". The inflation is real, a variance ratio of 3.14 at ρ = 0.5. But Test B is linear-kernel only, so level-1 MMD² estimates ‖Δμ₁‖², and the generator is mean-matched. Measured: the level-1 rate on (ii) is 0.033–0.090 against α = 0.05, flat from 20 + 20 to 320 + 320 windows. That entry's empirical basis, level-1 p "between ≈ 0.03 and 0.25 across seeds", is what a uniform null p looks like. Its "candidate future restoration" by a variance-matched substrate rested on the same mechanism. The other clause, level-2+ null on (i), does fail under lead-lag, so the criterion stays directional either way.

**Decision: correct the mechanism, keep the directional pass rule, and report substrate (ii)'s level-1 rejection rate, gating nothing.**
- The rate is measured at the registered geometry in the owed §6.8.4 Atlas run.
- Chosen over reinstating the clause as a gating conjunct, whose bound would be unmeasured at the registered geometry, and over correcting the mechanism alone.

**One consequence for the fifth 2026-09-26 entry.** Its "a pipeline reading the wrong level could still pass at magnitudes where every level rejects" holds for substrate (i) only. At (ii)'s grid top level 1 does not reject (0.09), so a pipeline reading level 1 for (ii) fails there. The magnitude rule is unaffected: its purpose — magnitudes at which the check can fail — stands on (i).

**Implementation, in the commit that records this entry:**
- `XorAblationResult.temporal_correlation_level_1_rejection_rate`, and `criterion["temporal_correlation"]["level_1_rejection_rate"]`, reported and read by no gate.
- The runner's and the tests' statements of both mechanisms corrected.
- `tests/paths/test_features.py` pins the level-1 identity.

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-05-08 — **superseded**. Its level-1 mechanism paragraph for (ii) is the one corrected here, and it carries a dated correction.
- `docs/phase6_diagnostics.md` 2026-07-10 — **superseded**. The 2026-07-13 subsection's "bonus finding" is withdrawn; its directional table stands, provisional per the fifth entry.
- `docs/phase6_diagnostics.md` 2026-09-26 (third entry) — **basis**. It measured the level-1 identity, the level-1 rates on (ii), and the B11 correction found in the same round.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-26.


## 2026-09-26 (seventh entry) — §6.8.1/§6.8.2 add a Type-I rate conjunct; §6.8.4 registers its per-simulation α

**Status of analysis at time of amendment:** none on the real archive. Found by the `controls/runners/` chunk-3 invariants lens (`docs/controls_runners_review_2026-09-24.md`, chunk 3, round 3). I re-ran its probes against a fresh `2f381cf` before the findings went to the owner, who decided both on 2026-09-26.

**Sections affected:**
- `pre_registration.md` §6.8 item 1: the Test-A arm's requirement gains a conjunct.
- §6.8 item 2: by its "as for §6.8.1", now stated.
- §6.8 item 4: the per-simulation α.
- Appendix A: two rows.
- **No cascade into `proposal_v2.tex`.** Its pseudorandom item says only that "all tests should return null", and its shuffled-event and XOR-ablation items name no statistic or α.
- `proposal_study2.tex` is not affected; this is Study 1.

**I3 — the Test-A arm's power against the Type-I excess that matters.**
- **The gap.** §6.8.1/§6.8.2 certify Test A by a K–S test over at least 200 null p-values. On the real substrate that K–S is the only thing that reads Test A's rate; §9.1's 1,900-replicate Type-I arm reads the synthetic one.
- **Measured.** Against a Test A at twice nominal Type-I (P(p < 0.05) = 0.10) whose excess sits where Test A rejects, the K–S fails it 22 % of the time. A one-sided exact binomial on count(p < 0.05) at the same replicates fails it 86 %.

**Decision: add the binomial as a conjunct.**
- **The rule.** The Test-A arm passes only if the K–S passes **and** the count of p-values below 0.05 is not significant against Binomial(n, 0.05) at α = 0.05. At 200 replicates, 16 or more fails (size 0.044).
- **The cost, disclosed.** A calibrated Test A now fails the arm with probability up to about 0.09, the sum of the two sizes. A failure blocks lock-in and triggers diagnosis, not a silent wrong result.
- **Chosen over:**
  - keeping the K–S alone with its power disclosed;
  - raising n to 1,900, which interacts with the open real-substrate replicate question (design notes 2026-09-26).
- **Scope.** The decision covers the Test-A arm. The Phase-5 arm keeps its K–S alone (fifth entry). Whether it needs the same conjunct was not put to the owner, and is recorded as open.

**I2 — §6.8.4's per-simulation α.**
- **The gap.** §6.8 item 4 registered the 0.80 threshold, the 400 floor, the geometry and the magnitude rule, but no α for "detects". The lock-in gate audited the runner's default as registered.
- **Measured.** On identical draws, α moves substrate (i) across both lines: 0.70 at α = 0.01 against 0.925 at 0.05 (p_offset 0.001), failing 0.80 at one and reaching 0.90 at the other.

**Decision: α = 0.05, per level, on the unadjusted permutation p-value.** Substrate (ii) reads the smallest over levels 2..L; this is the value every recorded §6.8.4 measurement used.
- **Chosen over:**
  - §7.1's clean-rejection 0.005;
  - reading (ii) on the FWER-adjusted p-values, which move with c and would reopen the eighth 2026-09-25 entry's "names no c".
- **Disclosed:** (ii)'s minimum over L − 1 = 4 unadjusted looks is a multiplicity the rule does not correct. It inflates (ii)'s detection rate at the edge by at most the union bound.

**Implementation, in the commit that records this entry:**
- `uniformity.type_i_rate_check`, conjoined into `UniformityResult.passed`, with `ks_passed`, `type_i_count`, `type_i_binomial_p_value` and `type_i_rate_passed` reported.
- The lock-in gate re-derives the conjunct from the verdict's recorded p-values through the same function, so a verdict written before the conjunct cannot pass on the K–S alone.
- `xor_ablation.DEFAULT_ALPHA` is marked registered. The gate already audits it.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-25 — **unaffected**. Its §3 derived the 200 floor against the Beta(0.5, 1) alternative, which the K–S resolves; the floor stands, and this entry adds a conjunct beside it.
- `docs/phase6_diagnostics.md` 2026-09-26 (second entry) — **unaffected**. Its §6.8.4 rates were read at α = 0.05, the value registered here.
- `docs/phase6_diagnostics.md` 2026-09-26 (fourth entry) — **basis**. It measured the K–S and binomial power and the α-dependence.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-26.


## 2026-09-26 (eighth entry) — the §6.8.1/§6.8.2 Phase-5 arm carries the same Type-I rate conjunct

**Status of analysis at time of amendment:** none on the real archive. This is the question the seventh entry recorded as open. It was put to the owner the same day, after the `controls/runners/` chunk-3 invariants round (`docs/controls_runners_review_2026-09-24.md`, chunk 3, round 3).

**Sections affected:**
- `pre_registration.md` §6.8 item 1 (the Phase-5 arm), and item 2 by reference.
- Appendix A: the "Phase-6 null-control Phase-5 arm" row.
- **No cascade into `proposal_v2.tex`.** Its pseudorandom and shuffled-event items name no Phase-5 arm or statistic.
- `proposal_study2.tex` is not affected; this is Study 1.

**The question.** The Phase-5 arm judges the M_b joint headline's null p-values by the same 200-replicate K–S. The seventh entry's measurement is about the law of the p-values, not the test that produced them, so it transfers unchanged: against a 2× Type-I excess where the test rejects, the K–S fails it 22 % of the time and the binomial conjunct 86 %. The difference is the consequence of failing. A Phase-5-arm failure demotes Outcomes 1, 4, 6 and 8; it does not block lock-in.

**Decision: the same conjunct, through the same function.** The arm passes only if the joint stream's K–S passes and its count below 0.05 is not significant against Binomial(n, 0.05) at α = 0.05. The lock-in gate re-derives the conjunct from the recorded joint stream.
- **The cost, disclosed.** A calibrated Phase-5 pipeline demotes 1, 4, 6 and 8 with probability up to about 0.09, against 0.05 before.
- **Chosen over** keeping the K–S alone with its power disclosed.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-26 (fourth entry) — **basis**. Its §1 measures the p-value law, which this arm shares.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-26.


## 2026-09-27 — the XOR mask erases substrate (ii) and a "slow" shared modulation; level 1 at unequal sizes; the family false-block rate

**Status of analysis at time of amendment:** none on the real archive. Found by the `controls/runners/` chunk-3 conformance lens (`docs/controls_runners_review_2026-09-24.md`, chunk 3, round 7). I re-ran its probes against a fresh `035ab20` before the findings went to the owner. The owner decided all four on 2026-09-27.

**Sections affected:**
- `pre_registration.md` §6.8 item 1 (a disclosure), §6.8 item 4 (a qualification), the §6.9 preamble's "What XOR does *not* cancel", and §6.9.9's candidate mechanism.
- **`proposal_v2.tex` §3.6** (the pairwise route) and **§5.1** (*Phase 6: Controls and Validation*, the XOR-ablation item). The PDF is rebuilt and the reading copy refreshed in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.
- **No rule changes.**

**F1 — §6.8.4's substrates are not an XOR contrast.**
- **The error.** Proposal §5.1 described (i) as "a pure marginal bias that XOR would destroy" and (ii) as "a pure temporal-correlation effect that XOR preserves". A tilt constant within each 200-bit trial is erased by the mask, its across-seconds autocorrelation included. Measured: post-mask lag-1 ACF −0.011 to +0.006, against 0.111–0.125 before it, under Orion, PEAR and a balanced 560-bit mask.
- **So** the mask erases both substrates if the mechanism acts before it, and keeps both if after. The 2026-09-17 diagnostics already recorded the core of it.
- **Decision:** drop the XOR attribution. The item now reads "a pure marginal bias and a pure temporal correlation, the two loci the level decomposition must separate". What §6.8.4 validates is unchanged: level 1 reads a mean shift, and levels ≥ 2 read an autocorrelation.

**F2 — the pairwise route needs a bit-rate modulation, not a slow one.**
- **The error.** §6.9's preamble, §6.9.9's candidate mechanism and proposal §3.6 said period-2 masks re-express "a slow shared common-mode modulation" as sign-balanced pairwise correlation.
- **Measured:** a slow tilt (constant within a trial) goes from pre-mask r = 0.74 to post-mask ±0.003. Only a bit-rate-varying, bit-synchronous tilt survives, at ±0.015 with sign sᵢsⱼ.
- **Decision:** "slow" becomes "bit-rate-varying (bit-synchronous across eggs)" at all three sites.
- **§6.9.9's premise is registered as an open question** for §6.9's review: does any bit-synchronous route exist when egg clocks are not synchronised (`docs/preregistration_design_notes.md` 2026-09-27)? §6.9.9's rule is not changed now.

**F3 — level 1 reads only the mean in expectation, and at equal group sizes.**
- **The error.** The sixth 2026-09-26 entry put in §6.8 item 4 that Test B's linear level-1 MMD² "reads only the mean difference". Its expectation does, but the statistic reads spreads.
- **Measured:** the permutation test on substrate (ii) rejected level 1 at 0.13–0.16 at 4:40 windows and at 0.00–0.01 at 40:4, against about 0.05 at the registered 20 + 20.
- **Decision:** the sentence is qualified to "in expectation, and for the permutation test at the registered equal group sizes". §4.5's Phase-3 geometry, 1:10, is flagged for the review of Phase-3 Test B and §7.6.

**F4 — the family false-block rate.**
- **Measured:** the seventh 2026-09-26 entry disclosed the Test-A arm's per-arm cost as "up to about 0.09", and that is right (0.085–0.094). But §6.8.1's and §6.8.2's blocking Test-A arms run independent streams.
- **So** a calibrated Test A blocks lock-in with probability about 0.17, against about 0.10 before the conjunct. The same holds for the two Phase-5 arms demoting Outcomes 1, 4, 6 and 8.
- **Decision:** disclose the family rate in §6.8 item 1. Chosen over splitting α across the arms, which is a rule change that would lower each arm's power against a real miscalibration.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-17 — **basis**. Its single-egg mask result is what F1 and F2 extend.
- `docs/phase6_diagnostics.md` 2026-09-26 (fourth entry) — **unaffected**. Its per-arm sizes and power stand; this entry adds the family rate beside them.
- `docs/phase6_diagnostics.md` 2026-09-27 — **basis**. It measured F1–F4 and the K–S lattice sizes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-27.

## 2026-09-27 (second entry) — §6.8 item 4's two invariance sentences are exact in ℝ, not in float64

**Status of analysis at time of amendment:** none on the real archive. Found by the `controls/runners/` chunk-3 linear lens (`docs/controls_runners_review_2026-09-24.md`, chunk 3, round 8, finding L1). It found the c sentence. Re-running its probes on a fresh `965a374` (the two runners unchanged since `8682944`), I found the construction sentence has the same flaw. The owner decided on 2026-09-27.

**Sections affected:**
- `pre_registration.md` §6.8 item 4: two sentences qualified.
- **No cascade into `proposal_v2.tex`.** Its "XOR-ablation test" item names no c and no construction identity.
- `proposal_study2.tex` is not affected; this is Study 1.
- **No rule changes.**

**L1 — "invariant" and "identical" are exact in ℝ.**
- **The error.** §6.8 item 4 said a per-level permutation p-value is "invariant" to φ-scaling's cⁿ. It said the level-1 p-value is "identical on identical draws" across the whole-window and sub-path constructions, whose level-1 blocks differ by the factor 1/m. Both hold in ℝ.
- **Why float64 differs.** Test B counts `perm >= obs` exactly. At level 1 the statistic lives on the integer trial-sum lattice, so some permutations tie the observed value in ℝ: about 1.3 per Test B at the registered geometry, counted exactly. Rescaling by a factor that is not a power of two changes the rounding, which breaks each such tie either way.
- **Measured.**
  - c = 1.5 and c = 3 each moved 1 of 320 unadjusted p-values by one count; c = 0.25, 0.5 and 2 moved none.
  - Whole-window against sub-path moved 15 of 80 level-1 p-values at 6 + 6 windows and none at 20 + 20.
  - No verdict moved (`docs/phase6_diagnostics.md` 2026-09-27, second entry).
- **Decision:** qualify both sentences. In float64 the invariance is bit-exact for c a power of two, the selected 0.5 included; otherwise an exact-in-ℝ tie can fall either side, moving the p-value by the tied count. Chosen over two alternatives:
  - a relative tie tolerance in the permutation comparison, which would touch the p-value core of every test;
  - recording the measurement without amending the text.
- **Stake.** A verdict moves only if a p-value sits within about one count in 10,001 of α, far inside the 0.80 rule's margin. The same lattice ties exist in Phase 3's level 1 on the archive, where a reported p can be one count low. That is flagged for the review of Phase-3 Test B.

**Implementation, in the commit that records this entry:** `xor_ablation.py`'s module docstring follows the qualified wording. `test_the_verdict_does_not_depend_on_c` compared c = 0.5 with 1.5 at one seed, which passed only because that seed held no tie; it now compares 0.5 with 2.0, where the invariance is bit-exact.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-25 (second entry) — **re-measured**. Its "equal across all five c, all 12 runs" stands for those draws; over 10 more seeds c = 1.5 and 3 moved one p-value by one count.
- `docs/phase6_diagnostics.md` 2026-09-26 (third entry) — **re-measured**. Its §1 "identical" on 12 draws at 20 + 20 stands for those draws; at 6 + 6, 15 of 80 level-1 p-values differed.
- `docs/phase6_diagnostics.md` 2026-09-27 (second entry) — **basis**.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-27.

## 2026-09-27 (third entry) — §6.8 item 3's generators (iii) and (iv) are measured at set level: both curves monotone, (iii)'s Phase 5 held under 0.10, registered grids

**Status of analysis at time of amendment:** none on the real archive, and no run of the new control. This is the K4 build (`docs/preregistration_design_notes.md` 2026-09-24): the owner decided the three open points on 2026-09-27, before the code was written.

**Sections affected:**
- `pre_registration.md` §6.8 item 3:
  - generators (iii) and (iv) at set level;
  - the replicate-count paragraph's floors;
  - the generator-(v) paragraph's "(iii) → 6 at set scale is owed".
- `pre_registration.md` §10's map: the generator-(iii) rows, and the (iv) row.
- `pre_registration.md` Appendix A: two rows added, and the floors row extended.
- **No cascade into `proposal_v2.tex`.** Its synthetic-injection item already says the sweep confirms that Phase 5 separates (ii) from (iii), and names no grid or bar. Its contingencies already demote Phase 5 on a calibration failure.
- `proposal_study2.tex` is not affected; this is Study 1.

**K4 — what §6.8 item 3 requires of (iii) and (iv).** The design notes read "power monotone in each generator's magnitude" as verdict-level power through the full battery at the §6.8.7 set geometry, with the instrument of the §6.8(v) set-scale control. That reading left three things open. **Decisions (the owner, 2026-09-27):**
- **Both curves.** Test A's power and the Phase-5 M_b joint's power must each be monotone in the magnitude, by the registered rule (a step down of at most 0.05). Chosen over reading only the verdict each generator targets, and over one any-rejection curve.
- **The (ii)-against-(iii) separation is gated, mirroring §6.8(v)(b).**
  - **The bar:** Phase-5 joint power on (iii) at or below **0.10** at every grid point.
  - **A failure demotes 1, 4 and 6.** A Phase 5 that fires on non-relational variance would route a variance effect to Outcome 1 or 4.
  - **Chosen over** reporting the routing with no new cut, and over measuring first and choosing a cut after.
- **The grids, with no pilot runs.**
  - **(iii):** the per-egg variance scale s = 1 + (N − 1)ρ over the §6.8.7 bracket grid. Each (iii) point then carries the network variance of a (ii) point, so the two curves are the Outcome-1-against-6 contrast at matched aggregate effect.
  - **(iv):** ω on {0.8·2⁻ᵏ, k = 0 … 7}. It is anchored at the per-window battery's recorded 0.8 (`docs/phase5_diagnostics.md`, A0), since (iv) leaves the network variance at the null's.
  - **Chosen over** grids sized from a pilot.

**Consequences of standing rules, stated here:**
- **A missing (iii) verdict demotes 1, 4 and 6,** the separation's set, where it demoted 6 alone. A missing verdict never scores better than a failed one (2026-09-25, sixth entry).
- **A (iii) run whose Test A never rejects above α on the grid is read as missing.** Its "Phase 5 null while Test A sees it" is vacuous, as a §6.8(v) harness that never rejects measures nothing (2026-09-25, fourth entry).
- **The replicate floors follow the one-tenth rule:** 900 for (iii), from Phase 5 against the 0.10 bar, and 800 for (iv), from the monotone allowance.
- **(iv) demotes nothing,** as decided on 2026-09-25 (fourth entry). A missing verdict, a harness that never rejects, or either curve not monotone is a reported finding.

**Implementation, in the commit that records this entry.**
- `event_set_calibration.run_generator_battery` pushes the generator through `run_bracket_curve` with Phase 5 on the same draws, at the registered geometry, the selected c, each generator's grid and floor, and seed arms 9 and 10.
- `derive_generator_battery` is the one rule. The producer and the lock-in gate both read it, and the gate re-derives the flags from the recorded curve.
- `power_sweep` gains the (iv) injection, drawn per window, since σ(t) is shared by a window's eggs.
- The gate reads each verdict under its own id, audits its geometry, grid, injection, bar, c and floors, and applies the map above.
- The driver is `scripts/study1_generator_battery.py`. Its Atlas runs follow the review of `controls/runners/` chunk 4, as the design notes' timing sets.

**Measurements affected:** none. No set-level (iii) or (iv) measurement existed.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-27.

## 2026-09-28 — the dead-harness test reads significance, (iii)'s Test A must reach 0.80, D⁽²⁾ runs on (iv), §9.2(e)'s generator-(i) half is retired, two wordings corrected

**Status of analysis at time of amendment:** none on the real archive, and no production run of the affected controls.
- **Found by:** the `controls/runners/` chunk-4 commitments lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 1).
- **Verification:** I re-ran its probes on a fresh `git archive 05f2c6f` before the findings went to the owner.
- **Decided:** by the owner on 2026-09-28.

**Sections affected:**
- `pre_registration.md` §6.8 item 3: (iii)'s Test-A reading, D⁽²⁾ on (iv), (iv)'s unit, and the (v) paragraph's dead-harness reading.
- The replicate-count paragraph (the Test-C floor's c).
- §9.2 (e).
- §10's map: the (iii) and §6.8(v) rows.
- Appendix A: one row added, two rows qualified.
- **No cascade into `proposal_v2.tex`.** It names no harness rule, no grid unit and no Test-C floor c, and does not list the calibration's deliverables.
- `proposal_study2.tex` is not affected; this is Study 1.

**K3 — the dead-harness readings could not decide.**
- **The rule as written.** "A harness that never rejects above α" was read as "the highest power on the grid exceeds α".
- **What that does at the registered counts.** A harness at exactly its null rate satisfies it with probability 0.9989 at 900 replicates on 11 points, and 0.9991 at 1,900.
- **Measured.**
  - A plausible regression, the z-score standardising each egg by its own spread, blinds Test A to (iii) while (ii) stays fully visible, so §6.8.3's gate cannot catch it.
  - The (iii) rule still read that run as live in 2 of 3 seeds, and in one of them the gate passed Outcome 6 on a vacuous check.
- **Decision.**
  - **(iii):** Test A must reach the **0.80** target somewhere on its grid, or the run reads as missing and demotes {1, 4, 6}. The matched grid puts a working Test A at about 1.0 at ρ_w, so the rule costs nothing when the pipeline works, and it also catches a partly blind Test A.
  - **(v) and (iv):** a harness is live only if some grid point's rejection count is significant against Binomial(n, α), one-sided exact, at 0.05 / (the number of grid points). A harness at its null rate then reads live at most 5% of the time. The 0.80 reading was not open for (v): a (v) curve that never reaches 0.80 is registered as a reported finding.
  - **Chosen over:** significance for all three, which misses a partly blind (iii) Test A; matching (iii)'s curve to (ii)'s point by point, which needs a new tolerance and ties two verdicts together; and keeping the rule and disclosing it.

**K1 — Phase 5's M_b joint detects generator (iv).**
- **What §6.7 says:** purely nonlinear coupling "is null in the linear primary M_b by construction but present in D²".
- **Measured** at N = 30 and T = 900 on a small set (20 events, 3:1, B = 199, 20 replicates):
  - the joint rejected (iv) at 1.00 at ω = 0.4 and 0.30 at ω = 0.2, while Test A read 0.15;
  - λ_max and the participation ratio carry it, and the off-diagonal mean stays at or below 0.15.
  - That is Outcome 8's linear pattern, so the nonlinear reading could not be reached.
  - D⁽²⁾ had been measured on (iv) nowhere.
- **Decision: measure, report, then amend.**
  - The (iv) battery now runs §6.7's own D⁽²⁾ test on the same draws.
  - The lock-in gate reports "Phase 5 detects (iv)", with D⁽²⁾'s power beside it.
  - §6.7's sentence is amended after the registered (iv) run shows where each responds.
- **Chosen over:** amending §6.7 now, and reporting without measuring D⁽²⁾.

**K7 — §9.2(e)'s generator-(i) half is retired.**
- (e) asked for the §7.6 level-share distributions under generators (ii) and (i). No verdict path produced the (i) half.
- Since the 2026-09-18 rebuild, the directional region is fixed by an identity (odd share ≥ 0.5), verified at 200/200. So (i) sets no cut.
- (e) now names the (ii) distributions only, per replicate. The threshold stage kept only their medians; it now also keeps each replicate's per-level MMD². That is a code fix, not a rule change.

**K8 — two wordings.**
- **(iv)'s unit.** The generator's ω is the SD of log σ², so Var(σ²) = e^{ω²} − 1: 0.90 at the 0.8 anchor. Read with σ as the volatility, the literal text gave 11.9. The unit is now stated.
- **The Test-C floor's c.** The ninth 2026-09-25 entry gated the floor "at the selected c". §6.3 makes that floor c-independent, and its computation reads no c, so the check gated on a value that decides nothing. It is dropped.

**Implementation, in the commit that records this entry:**
- `power_sweep._harness_informative` is the exact binomial with Bonferroni, and takes the replicate count.
- `derive_generator_battery` reads (iii) at the target and (iv) at significance, and gains `phase5_detects`.
- `run_bracket_curve` and the replicate machinery carry D⁽²⁾ when asked. The set-level D⁽²⁾ p-value equals `run_phase5`'s on the same windows, which a test checks.
- `ThresholdBatchResult` keeps `level_mmds_per_replicate`.
- The gate drops the Test-C c check, and reports (iv)'s Phase-5 detection.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-28 (second entry) — **basis**. It records the K1 and K3 measurements behind these decisions.
- `docs/phase6_diagnostics.md` 2026-09-27 (third entry) — **re-measured**. Its tiny-geometry (iv) observation, Phase 5 at 1.0 at ω = 0.8, is re-measured at the registered N = 30 and T = 900 on a small set, with the same direction.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-28.

## 2026-09-28 (second entry) — generator (iv)'s dead-harness test counts both curves; §6.8(v)'s quoted figure corrected

**Status of analysis at time of amendment:** none on the real archive, and no production run of the affected controls.
- **Found by:** the `controls/runners/` chunk-4 claims lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 2).
- **Verification:** I re-ran its probes on a fresh archive of `1cdcafb` before the findings went to the owner.
- **Decided:** by the owner on 2026-09-28, the first after the owner asked for the options to be laid out.

**Sections affected:**
- `pre_registration.md` §6.8 item 3's (v) paragraph: one figure corrected.
- **No cascade into `proposal_v2.tex`.** It names no harness rule.
- `proposal_study2.tex` is not affected; this is Study 1.
- **No rule changes** beyond C2's, which makes the code match the registered bound.

**C2 — (iv)'s dead-harness test.**
- **What was registered:** the first 2026-09-28 entry said a harness at its null rate "reads live at most 5% of the time".
- **What was built:** that bound holds per curve, but (iv) was built to read live if either its Test-A or its Phase-5 curve had a significant point. That is 16 tests at 0.05/8.
- **Measured:** a dead (iv) harness read live 7.9–8.6% of the time, across the Test-A/Phase-5 dependence observed. A dead harness's flat curves pass the monotone rule, so a broken (iv) pipeline would then go unreported.
- **Decision:** Bonferroni over both curves' points (0.05/16), so the registered bound is true as written. At 800 replicates the smallest live count moves from 57 to 59.
- **Chosen over:** reading (iv)'s liveness on D⁽²⁾ alone, and amending the bound to about 10%.

**C3 — §6.8(v)'s parenthetical quoted (iii)'s figure.**
- It said the old reading "fails to satisfy only 0.1% of the time at the registered replicate count". That is (iii)'s figure, on 11 points.
- At (v)'s own registered 900 replicates on 7 points it is **1.3%**: the old reading called a dead harness live 98.7% of the time.
- The decision's reasoning is unchanged. The figure is corrected in §6.8(v) and in the registry.

**Correction to the first 2026-09-28 entry (C7).** Its "the set-level D⁽²⁾ p-value equals `run_phase5`'s on the same windows" holds **up to exact ties**. A permutation that re-draws the observed partition can fall either side of `>=` in the two float paths, moving a p-value by one count at tiny sizes. That is negligible at 450 events against 4,500 baselines.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-28 (third entry) — **basis**. It records the (iv) false-live rate and the K1 follow-up.
- `docs/phase6_diagnostics.md` 2026-09-28 (second entry) — **re-measured**. Its §1 "at most 5%" is re-measured for (iv)'s two curves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-28.

## 2026-09-28 (third entry) — §6.8.4's magnitude grid is quarter-octave

**Status of analysis at time of amendment:** none on the real archive, and no §6.8.4 verdict has run.
- **Found by:** the §6.8.4 detection-edge run (Atlas `1012849`) and a local per-level follow-up, both recorded in `docs/phase6_diagnostics.md` 2026-09-28 (fourth entry).
- **Decided:** by the owner on 2026-09-28.

**Sections affected:**
- `pre_registration.md` §6.8 item 4: the magnitude grid, and what a wrong-level pipeline can fail.
- `pre_registration.md` Appendix A: the "§6.8.4 substrate magnitudes" row.
- **No cascade into `proposal_v2.tex`.** Its "XOR-ablation test" item names no magnitude or grid.
- `proposal_study2.tex` is not affected; this is Study 1.

**What the factor-2 grid selected.** The rule of the fifth 2026-09-26 entry selected (i) p_offset = 0.000390625 and (ii) ρ = 0.125, both at a measured rate of 1.00. That entry gave the rule's purpose: "so that a pipeline reading the wrong level can fail". At (i)'s selection, levels 2 and 3 also reject (i), at 0.99 on each of two seeds.
- A pipeline reading (i) one level too high therefore passes.
- On (ii), levels 2 and 4 read 1.00, so a pipeline whose level index is shifted up by one passes both substrates.
- The only wrong-level reading the check failed was (ii) read at level 1 (0.02–0.04).

**Mechanism, diagnosed before the grid moved.** The factor-2 point below measured 0.78. One factor-2 step doubles level 1's effective z, so the first point at or above 0.90 landed near z = 5. Under lead-lag, level 3 carries about 0.70 of level 1's efficiency on (i), and level 2 about 0.45, so both saturate there too. The 0.90 target is not the lever: on this grid, any target between 0.78 and 1.00 selects the same point.

**Decision: a quarter-octave grid.**
- **The grids:** (i) the bias offset on {0.05·2^(−k/4)}; (ii) the AR coefficient on {0.5·2^(−k/4)}.
- **Unchanged:** the 0.90 target, n = 400, the geometry, α, and the pass rule.
- **Extent:** k = 0 … 48, the same span as the factor-2 run's k = 0 … 12. Every fourth point is that run's grid, on the same salted seed, so it re-measures that run as a check.
- **Expected,** from the follow-up (n = 100, one seed): (i) near 0.000232, where level 1 read 0.93, level 2 0.54 and level 3 0.76; (ii) near 0.074.
- **What it buys:** a level-2 reading of (i) fails.
- **What it does not buy:** a level-3 reading sits near the 0.80 line, and (i) read as the smallest over levels 2..L — (ii)'s reading — read 0.80. Neither is reliably caught.
- **For a working pipeline** nothing material changes. At a true rate of 0.90–0.95, the 0.80 line is six to seven standard errors down at n = 400.
- **Chosen over:** registering the factor-2 selection and correcting the purpose sentence; and the same with a reported per-level table.

**Implementation, in the commit that records this entry:**
- The grids' tops and step become constants of the runner, apart from its provisional defaults. Registering the selected values then cannot move the grid the edge driver measures.
- The edge driver measures k = 0 … 48, and is resubmitted on Atlas.
- The magnitudes stay provisional until that run lands; a further entry registers them.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-28 (fourth entry) — **basis**. It records the factor-2 run, its selection and the per-level follow-up.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-28.

## 2026-09-28 (fourth entry) — count floors beside the median rule; an undefined Phase-5 floor is not a missing one; (iii) shows Phase 5 live

**Status of analysis at time of amendment:** none on the real archive, and no production run of the affected controls.
- **Found by:** the `controls/runners/` chunk-4 invariants lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 3).
- **Verification:** I rebuilt its probes and re-ran them on a fresh archive of `77c832b` before the findings went to the owner.
- **Decided:** by the owner on 2026-09-28.

**Sections affected:**
- `pre_registration.md` §6.8, the replicate-count paragraph: the count floors, and the undefined Phase-5 floor.
- `pre_registration.md` §6.8 item 3: (iii)'s Phase-5 positive control.
- `pre_registration.md` §10: the generator-(iii) row.
- `pre_registration.md` Appendix A: the "Derived replicate floors" and "§6.8.3 generator (iii) separation bar" rows.
- **No cascade into `proposal_v2.tex`.** It names no replicate count, no Phase-5 floor rule and no generator-(iii) battery.
- `proposal_study2.tex` is not affected; this is Study 1.

**I1 — the median rule at small counts.**
- **What was registered:** "a median needs a relative standard error of at most 5%, from its own quartiles". Nothing else guarded the §9.2 threshold's or the §7.2 Test-C floor's count.
- **Measured:** at tiny n the quartiles collapse onto the median. On draws matched to the recorded threshold spread, a 2-replicate threshold passed 16% of the time, against under 1% at 10–50 replicates. Test C's rule divides by the AUC (about 0.53), and the gate needed two AUCs.
- **Decision:** a count floor beside the rule, each the producer's recorded default: **200** for the §9.2 threshold and **15** for the Test-C floor. The gate also checks that the Test-C floor holds as many AUCs as it records.
- **Disclosed:** at 200 the recorded spread passes the rule about 74% of the time, so a production threshold may need more replicates. The rule, not the floor, decides that.
- **Chosen over:** a distribution-free order-statistic interval for the median; keeping the rule and disclosing.

**I2 — an undefined Phase-5 floor.**
- **What was registered:** the ninth 2026-09-25 entry refuses a missing floor. §6.7 defines the floor at ρ*_P5, and says nothing where ρ*_P5 does not exist.
- **Measured:** where the final curve's Phase 5 never reaches 0.80, the gate refused lock-in. One grid point stronger, it only demoted Outcomes 1, 4 and 6 through the failed Phase-5 arm. The gate was not monotone in Phase-5 power.
- **Decision:** undefined is not missing. Where the final curve's own points never reach 0.80 in Phase 5, a floor is neither required nor audited. That curve fails the Phase-5 arm, which demotes the floor's only consumers. A floor missing where ρ*_P5 exists is still refused.
- **Chosen over:** making any Phase-5 arm failure block lock-in; extending the grid for the floor only.

**I4 — (iii)'s separation cannot tell a dead Phase 5 from a working one.**
- **What was registered:** (iii)'s separation passes when Phase 5's joint power stays at or below 0.10 at every grid point.
- **The defect:** a Phase 5 that never rejects has power 0 everywhere, so it passed, and read healthier than a working one at 0.167. Only the event-set verdict's Phase-5 arm caught it, from a verdict the gate does not tie to this one.
- **Decision:** the (iii) run also measures Phase 5 on generator (ii) at ρ_w, at the same count and geometry, on its own seed arm. A run where Phase 5 does not reach **0.80** there is read as missing, and demotes {1, 4, 6}. The positive point mirrors K3's Test-A target, and costs one point beside (iii)'s eleven.
- **Chosen over:** requiring the (iii) and event-set verdicts to share a commit; disclosure.

**Implementation, in the commit that records this entry:**
- `THRESHOLD_REPLICATE_FLOOR` and `TESTC_FLOOR_REPLICATE_FLOOR` are the producers' defaults and the gate's floors.
- The gate re-derives an undefined ρ*_P5 from the final curve's points before exempting it, and skips only the missing floor's geometry in the config audit.
- `run_generator_battery` runs the (iii) positive control. The gate re-derives Phase 5's liveness from the recorded point, and credits it only at the registered ρ_w, with generator (ii)'s injection and at least (iii)'s floor. It audits the point's geometry like the curve's, so a (iii) record without the point is refused, as a record missing any registered sub-result is.
- In the same commit, from the same round and needing no decision: the §6.8(v) deflation bound is read strictly, as §6.8(v)(b)'s "at or below the 0.10 visibility bar" says (I3); checkpoint provenance is taken from the imported code, untracked files counted (I5–I7); and degenerate counts are refused at every producer (I8).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-28 (fifth entry) — **basis**. It records the median rule's pass rates by count, the gate at an undefined floor, and the deflation-bound cells.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-28.

## 2026-09-28 (fifth entry) — §6.8.5 scan recall: generator (ii) in integer form at 10 ρ_w, and recall equality clustered by run

**Status of analysis at time of amendment:** none on the real archive; the recall replicate has not
run. Decided by the protocol owner on 2026-09-28.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 (b): the recall replicate's plant (form, strength, placements)
  and its equality rule are stated.
- `pre_registration.md` Appendix A: one row added.
- **No cascade into `proposal_v2.tex`:** it does not describe scan recall. `proposal_study2.tex` is
  not affected; this is Study 1.

**Why.** The 2026-09-26 entry named the recall plant — generator (ii) at both placements — but not its
strength, and the control compared the placements' mean planted normal scores within three
per-window standard errors. Measurement showed each unspecified choice mattered:
- **Strength.** A plant at ρ_w moves planted windows' normal scores by +0.022 against the unplanted
  ones, about the equality tolerance at production scale, so the check would pass whatever the
  scan's recall (`docs/phase4_diagnostics.md` 2026-09-27). At 10 ρ_w, in the form adopted here, it
  moves them by +1.25 at the replicate's own planted share (`docs/phase4_diagnostics.md` 2026-09-28,
  second entry); planting at that share does not crowd the signal out (`docs/phase4_diagnostics.md`
  2026-09-28).
- **Marginal.** Generator (ii) draws continuous Gaussian values where the null draws integer counts,
  and the Phase-4 scan tells them apart with no correlation at all: an uncorrelated Gaussian plant
  scores 0.144 ± 0.029 below binomial windows (2026-09-27). §9's Test A and Phase 5 do not see it
  (`docs/phase6_diagnostics.md` 2026-09-28), so it concerns only this scan.
- **Standard error.** Neighbouring windows share two thirds of their seconds and a run shares its
  stretch of the archive, so a per-window standard error understates the true one: by 1.26–2.18×
  on the crowding runs and 1.74–1.77× on the adopted plant's, where the overlap alone predicts 1.72×.
  "Within three standard errors" read about 1.7 true ones, an ~8% chance of a spurious "unequal".

**The modification.**
- **Plant:** generator (ii) in integer form (`SharedCoinInterEggGenerator`): each second, each of
  the 200 coin positions is shared by all eggs with probability ρ and otherwise flipped by each egg.
  Each egg's count is exactly Binomial(200, ½) and every pair correlates at exactly ρ; at ρ = 0 it is
  the binomial null. The plant differs from the null only in its correlation.
- **Strength:** ρ = 10 ρ_w(30, 900 s) = 5.43 × 10⁻³. This is not a GCP-scale magnitude: recall tests
  the scan's mechanics, and (b)'s score-level power curve carries the anchor-independent sensitivity.
- **Placements:** every window of every headline event (aligned), and each event's run moved whole to
  a random start clear of every event window by two positions (independent), so the two plants share
  no second; drawn once.
- **Equality:** |aligned − independent| ≤ 3 SE, each placement's standard error cluster-robust over
  its runs of contiguous planted windows. At production scale this detects a recall deficit of about
  2–2.5% of the plant (estimated; the replicate measures its own clustered SE).

**The owner's decision:** 10 ρ_w, over 3 ρ_w (+0.40; a ~4% deficit detectable before the clustering
correction) and ρ_w (+0.02; the check near-vacuous); the integer form, over generator (ii) as drawn
with its marginal disclosed.

**Implementation:** `SharedCoinInterEggGenerator` (`3c558da`); the run-clustered `scan_recall`
(`46f3b38`); the recall replicate — `recall_placements`, `recall_overlays`, `recall_from_field` and
replicate 3 in `scripts/study1_phase4_scan_run.py` (`1cdcafb`).

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-27 — **basis**. The strength ladder and the visible marginal.
- `docs/phase4_diagnostics.md` 2026-09-28 — **basis**. Crowding at the replicate's share, measured
  with generator (ii) as drawn; its detection figure is corrected to the clustered SE by the
  second entry.
- `docs/phase4_diagnostics.md` 2026-09-28 (second entry) — **basis**. The adopted plant at the
  replicate's share, and the clustered SE against the per-window one.
- `docs/phase6_diagnostics.md` 2026-09-28 — **basis**. §9's Test A and Phase 5 do not see the
  marginal, so the form concerns this scan alone.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on
2026-09-28.

## 2026-09-28 (sixth entry) — D⁽²⁾ on generator (iv) is reported on every (iv) verdict

**Status of analysis at time of amendment:** none on the real archive, and no production run of the (iv) battery.
- **Found by:** the `controls/runners/` chunk-4 seams lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 4, finding S4).
- **Verification:** I re-ran its probe on a fresh archive of `6f0a4e8` before the finding went to the owner.
- **Decided:** by the owner on 2026-09-28.

**Sections affected:**
- `pre_registration.md` §6.8 item 3: the (iv) sentence.
- **No cascade into `proposal_v2.tex`.** It names no generator-(iv) battery and no lock-in report.
- `proposal_study2.tex` is not affected; this is Study 1.
- Appendix A: no row. A reported quantity carries no value to lock.

**What was registered.** The first 2026-09-28 entry (K1): the lock-in gate reports "Phase 5 detects (iv)", with D⁽²⁾'s power beside it. §6.7 says D⁽²⁾ "is calibrated on the §6.8 shared-volatility (iv) generator", and expects the M_b primary to be null on (iv).

**The defect.** D⁽²⁾'s power appeared only inside the M_b-detection finding. In the case §6.7 expects — M_b null on (iv) — the lock-in record said nothing about D⁽²⁾, and the (iv) calibration lived only in the verdict file. Separately, and needing no decision: a (iv) verdict that never ran D⁽²⁾ passed, and the gate printed its missing powers as `[None, …]`, as if measured.

**Decision: always report D⁽²⁾.** Every readable (iv) verdict carries a reported line, demoting nothing, with D⁽²⁾'s power by magnitude and whether it detects (iv) — some point significant against Binomial(n, α), Bonferroni over its points, the reading the dead-harness test uses.
- **Chosen over:** reporting only D⁽²⁾'s absence; leaving K1's reporting and reading the calibration from the file when §6.7 is amended.

**Implementation, in the commit that records this entry:**
- `derive_generator_battery` reads D⁽²⁾ on (iv) as the harness is read (`d2_detects`), one rule for the producer and the gate.
- The gate reports it on every readable (iv) verdict, refuses a (iv) curve without D⁽²⁾ at every point, and audits `with_d2`.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-28 (second entry) — **unaffected**. Its K1 figures (the M_b joint on (iv) at a small set) are reports; this changes what the gate prints, not what was measured.
- `docs/phase6_diagnostics.md` 2026-09-28 (third entry) — **unaffected**. Its D⁽²⁾ powers at small ω are reports of the same kind.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-28.

## 2026-09-30 — ρ* read linearly in log₁₀ ρ; the median rule's quartile method; Wilson CIs for §9.2(d)

**Status of analysis at time of amendment:** none on the real archive. Every recorded ρ\* is this entry's rule's, bit for bit.
- **Found by:** the `controls/runners/` chunk-4 conformance lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 6).
- **Verification:** I re-ran the ρ\* comparison on the recorded curves, and rebuilt the median-rule measurement independently.
- **Decided:** by the owner on 2026-09-30 (the two riders on my recommendation, after the owner asked for one).

**Sections affected:**
- `pre_registration.md` §6.8.7: how ρ\* is read off the curve, and ρ\*_P5 and §6.8(v)'s bounds with it.
- `pre_registration.md` §6.8, the replicate-count paragraph: the median rule's quartile method, and its small-n behaviour.
- `pre_registration.md` §9.2(d): the interval.
- `pre_registration.md` Appendix A: three rows.
- **No cascade into `proposal_v2.tex`.** It names no interpolation, quartile method or interval.
- `proposal_study2.tex` is not affected; this is Study 1.

**F1 — ρ\*'s scale.** §6.8.7 said ρ\* is "the 80%-power crossing of this curve", and the ninth 2026-09-25 entry that it "is interpolated between grid points", but neither the scale nor which crossing. The code takes the first grid interval reaching 0.80 and interpolates linearly in log₁₀ ρ. Read linearly in ρ, the recorded final ρ\* would be 3.6% higher, the §9.2 threshold 7–8% higher (1.6–1.8 of its own standard errors), and §6.8(v)'s detection bound 9.2% higher, its window still absent. **Decision: register the code's rule** — the first grid interval whose upper point reaches the target, interpolated linearly in log₁₀ ρ; the grid floor if the first point reaches it; undefined if none does. ρ\*_P5 and §6.8(v)'s bounds are read the same way, the deflation bound on the first point above its bar (the fourth 2026-09-28 entry's I3). Log-dose interpolation is the conventional reading on a log-spaced grid. **Chosen over:** registering linear in ρ, which moves every recorded ρ\* and the threshold; disclosure only.

**F3 — the median rule's quartiles.** The rule reads its standard error "from its own quartiles" without naming the method. At the Test-C floor's n = 15 the code's (numpy's default, Hyndman–Fan type 7) reads the median's standard error about 7% low, and the "exclusive" method about 15% higher than type 7; at n = 200 it is unbiased. **Decision: name type 7**, which the gate's `statistics.quantiles(method="inclusive")` equals, and disclose the small-n behaviour. The recorded Test-C floor reads 1.3% against the 5% bar.

**§9.2(d)'s CIs.** "With CIs" named no interval. **Decision: 95% Wilson score**, the code's; it conforms exactly. Wald's interval collapses to zero width at a power of 0 or 1, and the recorded power at ρ_w is 1.00.

**Implementation, in the commit that records this entry:** no code changes. `interpolate_crossing`, `median_relative_se` and `wilson_ci` gain their citations, and the conformance table (`docs/test_provenance_audit.md` §12.1) gains rows for them. The median rule gains an independent Monte Carlo test (review finding F2).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-30 — **basis**. It records the two readings of ρ\* on the recorded curves and the median rule at n = 15 and 200.
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. Its ρ\* values are the registered rule's, bit for bit.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-30.

## 2026-09-30 (second entry) — the §9 floors are drawn at a c the gate checks: the Test-C floor at the selected c, the Phase-5 floor at c = 1

**Status of analysis at time of amendment:** none on the real archive. Both recorded floors already sit at the c this entry registers.
- **Found by:** the `controls/runners/` chunk-4 linear lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 8, pass A, finding LA1).
- **Verification:** I re-ran the lens's probe at two seeds (`docs/phase6_diagnostics.md` 2026-09-30, second entry).
- **Decided:** by the owner on 2026-09-30, choosing that the text follow the code over re-seeding the Test-C floor at c = 1 and over disclosure alone.

**Sections affected:**
- `pre_registration.md` §6.3: the Test-C floor's c.
- `pre_registration.md` §6.8, the replicate-count paragraph: where each floor is measured.
- `pre_registration.md` Appendix A: the two floor rows.
- **No cascade into `proposal_v2.tex`.** It says nothing of either floor's c.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** The first 2026-09-28 entry dropped the lock-in gate's check of the Test-C floor's c (K8), because §6.3 makes the floor c-independent and "its computation reads no c". The AUC reads no c, but the draws do: every replicate's seed carries its c. At one seed the floor at c = 0.5 and at c = 1 are different draws — (0.55, 0.575, 0.55) against (0.225, 0.525, 0.7) on a tiny geometry — and each reproduces exactly. The Phase-5 floor's c was never checked either. M_b reads no c, and its batch has always been drawn at c = 1. So a floor drawn at any c passed the gate as the registered one, and c became a seed channel past the seed audit.

**Decision: the text follows the code.**
- §6.3 says the Test-C floor is c-independent in distribution, but drawn at the §9.1-selected c, as ρ\*_P5's crossing is (§6.7).
- §6.8 says each floor is measured at its point *and* at its c: the Test-C floor at the selected c, the Phase-5 floor at c = 1.
- The lock-in gate checks both.

**Chosen over:**
- Re-seeding the Test-C floor at c = 1, as the §9.2 threshold's draws are. That makes §6.3's wording true as written, and the recorded provisional floor becomes a re-draw.
- Disclosing the unchecked c alone.

**Implementation, in the commit that records this entry:**
- The Phase-5 floor's c is named once, `event_set_calibration.PHASE5_FLOOR_C_PHI = 1.0`. The orchestrator, the driver and the gate's config audit (`phase5_floor.c_phi`) all read it.
- The gate's selected-c loop, which checks the final curve and the threshold, checks the Test-C floor again.
- Tests:
  - the gate refuses each floor at another c;
  - the orchestrator and driver draw each floor at its c;
  - the Test-C floor's draws follow the c they are passed, and one c twice reproduces them.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-30 (second entry) — **basis**. It records the floor's draws at two c's, and the recorded floors' c.
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. Its Phase-5 floor was drawn at c = 1.0 and its Test-C floor at c = 0.5, the selected c (read from the run's records), which is what this entry registers.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-30.

## 2026-09-30 (third entry) — (iii)'s Phase-5 positive control is drawn at the selected c; Appendix A's (iv) dead-harness level completes C2

**Status of analysis at time of amendment:** none on the real archive, and no (iii) or (iv) verdict exists yet.
- **Found by:** the `controls/runners/` chunk-4 linear lens (`docs/controls_runners_review_2026-09-24.md`, chunk 4, round 8, pass B, findings LB1 and LB2).
- **Verification:** I re-ran LB1 through the lock-in gate on a copy of `398f9b8`, and read LB2's row against the second 2026-09-28 entry.
- **Decided:** by the owner on 2026-09-30, both on my recommendation.

**Sections affected:**
- `pre_registration.md` §6.8 item 3: the positive control's c.
- `pre_registration.md` Appendix A: the (iii) separation-bar row and the dead-harness row.
- **No cascade into `proposal_v2.tex`.** It names neither the positive control nor a harness level.
- `proposal_study2.tex` is not affected; this is Study 1.

**LB1 — the positive control's c.** The fourth 2026-09-28 entry added a generator-(ii) point at ρ_w to the (iii) run, "at the same count and geometry". Its power decides whether the (iii) run can show separation, so a Phase 5 that fails it demotes Outcomes 1, 4 and 6. Like the floors in the second entry today, the point's statistic reads no c but its replicate seeds do, and the gate did not check its c: on the gate's own passing fixture, the point at c = 3.0 in place of 0.5 still permitted lock-in. The producer draws it at the selected c. **Decision: name the c** — the §9.1-selected c, like the rest of its run — and check it. **Chosen over:** registering c = 1 for the point, as for the Phase-5 floor; and disclosure only.

**LB2 — the (iv) level in Appendix A.** C2 (the second 2026-09-28 entry) made (iv)'s dead-harness test Bonferroni over both of its curves: 16 points at 0.05/16, so the smallest live count at 800 replicates is 59. Its "Sections affected" named only §6.8's (v) paragraph. Appendix A's dead-harness row, the one binding statement of (iv)'s level, still read "0.05 / (number of grid points)": 0.05/8 for (iv), live at 57, the per-curve rule C2 retired because it read a dead (iv) harness as live 7.9–8.6% of the time. The code has followed C2 since `1d9fb47`. **Decision: complete C2's cascade** — the row names the points tested, (v)'s grid points on its Phase-5 curve and (iv)'s on both curves. This changes no rule. **Chosen over:** disclosure only.

**Implementation, in the commit that records this entry:**
- The gate's selected-c loop reads (iii)'s `phase5_positive_control.c_phi` beside each set-level curve's.
- A gate cell refuses the point at another c.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-28 (third entry) — **unaffected**. It measured the (iv) false-live rate behind C2; this entry transcribes C2's rule into Appendix A and moves nothing. No (iii) or (iv) verdict has been produced.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-09-30.

## 2026-10-01 — §6.8.4's magnitudes are registered: selected on a 2,400-simulation estimate, (i) 2.323×10⁻⁴ and (ii) 7.433×10⁻²

**Status of analysis at time of amendment:** none on the real archive, and no §6.8.4 verdict has run.
- **Found by:** the quarter-octave edge run (Atlas `1012970`), whose selection for substrate (i) landed one grid step above the value the third 2026-09-28 entry expected, and two per-level runs that followed (`1014030`, `1014049`). All three are recorded in `docs/phase6_diagnostics.md` 2026-10-01.
- **Decided:** by the owner on 2026-10-01, after the options were laid out with the measurements. The owner's reason: this is a calibration run on synthetic data, not the verdict, so the more precise estimate should decide.

**Sections affected:**
- `pre_registration.md` §6.8 item 4: how the magnitude rule's rate is estimated, the registered values, and the measured rates behind its three statements about wrong-level readings.
- `pre_registration.md` Appendix A: the "§6.8.4 substrate magnitudes" row, which read "value owed".
- **No cascade into `proposal_v2.tex`.** Its "XOR-ablation test" item names no magnitude, count or target.
- `proposal_study2.tex` is not affected; this is Study 1.

**What the rule, as registered, selected.** The rule takes, for each substrate, the smallest quarter-octave grid point whose rate reaches 0.90. Its rate was the edge run's single n = 400 draw. That draw selected (i) 2.762×10⁻⁴ (k = 30) and (ii) 7.433×10⁻² (k = 11). The pooled 2,400-simulation estimate puts (i)'s level-1 rate at 0.920 at k = 31, where the edge run read 0.8950 (358 of 400); a draw that low has probability 0.059 at a true 0.920. *(Corrected 2026-10-23: 0.059 is the chance of a draw below 0.90, 359 of 400 or fewer, at the pooled 0.9204; a draw of 358 or fewer has 0.041. Amendment 2026-10-23.)* The rule stepped up one point on it. At k = 30 a pipeline reading (i) at level 3 passes the check (0.895 pooled), against §6.8 item 4's "sits near the 0.80 line", which was written for k = 31. (ii)'s single-draw selection was draw-sensitive too: at k = 12 (true 0.885) a fresh draw reaches 0.90 about 20% of the time.

**Decision: the rate is estimated from 2,400 simulations.**
- **The rule:** for each substrate, the smallest quarter-octave grid point whose rate reaches 0.90, the rate estimated from 400 simulations on each of six seeds (21–26), apart from the edge run's and the verdict's. The n = 400 edge run over the whole grid locates the bracket, and both points of each bracket are measured on the pooled basis.
- **The registered values:** (i) the bias offset **2.323×10⁻⁴** (k = 31; 0.920, with 0.802 at k = 32); (ii) the AR coefficient **7.433×10⁻²** (k = 11; 0.960, with 0.885 at k = 12).
- **What they buy, per n = 400 verdict:** a correct pipeline passes both substrates with probability ≈ 1. A pipeline reading (ii) at level 1 (0.046) or (i) at level 2 (0.560) fails. One reading (i) at level 3 (0.770) passes 8% of the time, and one reading (i) as the smallest over levels 2..L (0.817) passes 83% of the time: the item's statements, as written, hold at these values.
- **Disclosed:** the basis was chosen after the edge run's selection was seen. It moves (i) one step toward a stricter check and leaves (ii) where it was, and the verdict runs on `RNG_SEED`, on draws neither run used.
- **Chosen over:** registering the single-draw selection and correcting the level-3 sentence; registering it and disclosing only.

**Implementation, in the commit that records this entry:**
- `xor_ablation.REGISTERED_K_P_OFFSET = 31` and `REGISTERED_K_AR_RHO = 11`, and the runner's `DEFAULT_MARGINAL_BIAS_P_OFFSET` and `DEFAULT_AR_RHO` computed from them by the grid's own formula, equal to the edge run's floats bit for bit. They were the grids' tops (0.05, 0.5).
- The lock-in gate audits the registered values, through the same constants.
- Tests pin the two values literally and against the grid formula.
- The registry entry `s1-xor-ablation-magnitudes` becomes implemented.
- The production §6.8.4 verdict at `RNG_SEED` is owed at these values.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-01 — **basis**. It records the edge run, the pooled per-level rates at both brackets, and the draw probabilities.
- `docs/phase6_diagnostics.md` 2026-09-28 (fourth entry) — **unaffected**. Its factor-2 run and its n = 100 per-level follow-up stand; the pooled rates refine the follow-up's quarter-octave rows (at k = 30, level 2 0.761 against 0.75) without contradicting them.
- `docs/phase6_diagnostics.md` 2026-09-26 (second entry) — **unaffected**. It measured the old N = 5 geometry's grid tops, which this entry replaces as defaults.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-01 (second entry) — §7.8-D2's era check is pre-committed; §7.6 is read at c = 0.5 and τ_s = 3; a ρ\* specificity record disclosed; §7.8-C2's lag reading is a reported label

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `controls/runners/` chunk-5 commitments lens (`docs/controls_runners_review_2026-09-24.md`, chunk 5, round 1, findings K1, K3, K4, K5 and K8).
- **Verification:** I checked each against the binding text, the code and the recorded verdicts before it went to the owner.
- **Decided:** by the owner on 2026-10-01, all five.

**Sections affected:**
- `pre_registration.md` §7.8-D2 (mitigations (i) and (ii)) and §10 (a bullet for the era check).
- `pre_registration.md` §7.6 (the read point; the persistence verification's ρ\* counts), §7.8-A6 (its τ_s = 15 reading) and §7.8-C2 (the lag reading's status).
- `pre_registration.md` Appendix A: the directional-locus and correlation-locus rows.
- **Cascade into `proposal_v2.tex`:** §4 (the egg-roster paragraph names the era check and its response) and §7.4 (the correlation cut is no longer "at the selected c", the read point is named, and the lag reading is reported as a label). The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**K1 — §7.8-D2's era-uniformity check had no criterion, consequence or timing.** D2 offered "measurement + optional tightening when the archive returns". Run before registration, mitigation (i) would read main-set values, against §3.3; an optional tightening after registration would be a rule chosen after seeing main-set data. **Decision: pre-commit (i), with (ii) as its mechanical response.** After OSF registration and before the first headline run, roster-epoch boundaries are frozen from egg metadata alone; within each epoch the §6.8.2 shuffled-event construction is applied to main-set-era non-event windows, and Test A's pooled-permutation p-values must pass the §6.8.1/§6.8.2 rule (K–S at α = 0.05 and the binomial Type-I rate conjunct) at no fewer than 200 replicates per epoch. Any epoch failing adds the frozen epoch to the §4.5 match before the headline run; §10 says so. **Two specifics, filled in by transcription and open to the owner:** the check's statistic is Test A's (the headline test), and the mechanical form of (ii) is the epoch-augmented §4.5 match — the form validated synthetically (Type-I 0.41 → 0.04: `docs/phase6_diagnostics.md` 2026-07-10, its §7.8-D2 era-uniformity subsection, dated the 18th) — not its within-epoch-block alternative. **Chosen over:** adopting (ii) unconditionally now; making (i) report-only.

**K3 — §7.6's cuts lived at c = 0.5 while the text read them "at the calibrated c".** Every cut was derived at c = 0.5 and both argued thresholds were verified there, and the code refuses any other c; but c = 0.5 passed §9.1's Type-I at exactly 0.0500, so the exact-M re-run could move the selection to a c where §7.6 has no cuts, surfacing as an error at the first main-set rejection. **Decision: §7.6 is read at c = 0.5 whatever c §9.1 locks for Test A.** When the locked c is not 0.5, the c = 0.5 shares are reported beside the locked-c and c = 1 columns. **Chosen over:** a lock-in gate refusing a c other than 0.5 until §7.6 is re-derived; pre-committing a re-derivation procedure only. The three verifications ran at M = 450; whether they are re-run at the exact M is not decided here.

**K5 — §7.6 did not refuse a τ_s = 15 decomposition.** The persistence conjunct is defined on 3-second sub-paths and every cut was measured at τ_s = 3, but Test B recorded no τ_s and the classifier read a τ_s = 15 result as "directional" without complaint. **Decision: §7.6 is read at the headline τ_s = 3 only;** §7.8-A6's τ_s = 15 robustness is read per level, as power, not as a §7.6 locus. **Chosen over:** extending §7.6 to τ_s = 15 by re-deriving and verifying its cuts there.

**K4 — a specificity count on record contradicted a universal sentence.** §7.6 said that in the pre-adoption verification (1008732[]) "at most 1 replicate in 200 (0.5%) of any direction-free injection read directional". The persistence verification (1008810[]), which ran the adopted combined rule, recorded generator (ii) at ρ\* = 4.11×10⁻⁴ as directional on 4 of 198 live replicates (2.0%; 95% Clopper–Pearson 0.55–5.1%) and the sign-mixed push at the matching size on 2 of 157, in report-only cells weaker than the verification gated, and no document mentioned them. **Decision: disclose, and measure the rate conditional on a Test-A rejection at ρ\* as a reported number, gating nothing.** The sentence is scoped to its verification. **Chosen over:** disclosure alone; a gate at ≤ 1% with a consequence still to be defined.

**K8 — §7.8-C2's lag reading had no status.** It moves no outcome and no region, was not marked exploratory, and had no verdict-surface slot, though the Outcome-8 direction label, which also moves no outcome, has one. **Decision: a confirmatory reported label** from {flat, decaying, unresolved}, with a verdict-surface slot (`VERDICT_PIN_CEILING` 31 → 32, argued in the registry). **Chosen over:** marking it exploratory in the §12.1 ledger.

**Implementation, in the commit that records this entry:**
- `TestBResult.sub_window_tau` records the τ_s the caller names (`run_test_b_on_features`'s `tau`; `None` otherwise and on the whole-window path), and `level_locus` refuses any result not at τ_s = 3 (`LEVEL_LOCUS_TAU`), beside its existing c = 0.5 refusal. The two verifications that did not name `tau` now do; their shares, odd and persistence shares are unchanged by it.
- Registry: `s1-era-uniformity-check` and `s1-era-augmented-matching` (deferred), `s1-era-block-restricted-null` (implemented, unwired), `s1-level-locus-conditional-specificity` and `s1-level-locus-reporting` (absent); `s1-test-b-dual-c-level-shares` corrected to implemented-unwired (K6, filed `absent` in the commit that built it); `s1-level-locus-rule` restated at c = 0.5 and τ_s = 3; the `lag-reading` verdict slot.
- Owed: the conditional-specificity run (K4), on Atlas.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-18 — **unaffected**. Its verification verdicts stand; the persistence verification's two report-only counts are now disclosed in §7.6.
- `docs/phase6_diagnostics.md` 2026-07-10 — **basis**. Its §7.8-D2 era-uniformity subsection (dated the 18th) measured the era harness: the planted imbalance, and the era-augmented match that is now (i)'s mechanical response. Its other measurements are unaffected.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-01 (third entry) — a balanced sign-mixed push is not zero-mean on the odd coordinates; the lag reading's "removed" count was not; §7.8-D2's check gets its runner

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `controls/runners/` chunk-5 claims lens (`docs/controls_runners_review_2026-09-24.md`, chunk 5, round 2, findings C1, C2, C4 and C7).
- **Verification:** I re-ran each probe the lens reported and read the recorded verdicts before the three binding findings went to the owner.
- **Decided:** by the owner on 2026-10-01: C1, C2 and C4. C7 corrects a number in recorded measurements and no protocol text.

**Sections affected:**
- `pre_registration.md` §7.6: the directional region's identity paragraph and the asymmetric-confidence note (C2).
- `pre_registration.md` §7.8-C2: the sentence on an even split (C2), and §7.8-D2's harness-status sentence (C4).
- **Cascade into `proposal_v2.tex`:** §7.4, the sign-breaking item (C2). The PDF is rebuilt in the same commit. §4's egg-roster paragraph states the check's rule and claims no runner, so it is unchanged.
- Correction pointers in the 2026-09-18 and 2026-09-19 (second) entries above.
- `proposal_study2.tex` is not affected; this is Study 1.

**C2 — "a shift whose sign varies evenly across events" has expected MMD² of exactly zero on the sign-flipping coordinates.** That holds when each event's sign is an independent fair coin: the windows are then identically distributed and symmetric under negation. For an exactly balanced half-up, half-down set they are independent but not identically distributed, and the unbiased estimator's within-set term gives the odd part an expectation of −‖a‖²/(n − 1), where a is one window's displacement on the odd coordinates. The verification's sign-mixed cell (1008732[]) was that balanced set: its odd shares ran −0.305 to −0.072, median −0.164, against a predicted −0.159. The bias moves the read away from the directional region, so the cell tested the most favourable sign-mixed construction. With independent signs the share straddles zero; the lens estimated a directional rate near 0.4% at production, analytically and unmeasured. **Decision: reword, and measure the random-sign rate as a reported number, gating nothing,** in the follow-up Atlas run owed under K4 (`s1-level-locus-random-sign-push`). **Chosen over:** rewording only; disclosing in the diagnostics only.

**C1 — the lag verification's "among the replicates the conjunct actually removes … DECAYING once in 1,094".** The run counted every replicate with persistence share ≥ 0.5. The conjunct removes only those also inside the 2026-08-24 correlation region, and the run did not record that region. Its only region field is the adopted predicate, which is false whenever the share is ≥ 0.5. Of the 1,094, 400 are the two consistent pushes. They read directional, and the directional verification found both cells outside the base region in all 200 of its replicates each. The removed population is at most 694, with 0 or 1 read DECAYING. The same entry's "keeps all 200 in the correlation locus" for factor AR 0.2 at ρ_w rested only on share < 0.5, which establishes that the conjunct removes none of them and nothing more. The gated criteria read every replicate, so the PASS stands. **Decision: restate the sentence as what was counted, and measure the rate among the removed replicates as a reported number.** The seven push-like cells are to be re-run with the base flag recorded, in the same follow-up run (`s1-lag-reading-removed-population`). **Chosen over:** restating only; dropping the sentence.

**C4 — §7.8-D2's "mitigation (i)'s check runner … built and synthetically validated".** Two claims were false: that one, and the module's "on real data the same runner consumes real windows". What was built on 2026-07-18 is a scenario harness. It draws its own synthetic windows and accepts none, runs one K–S over a pooled stream with no rate conjunct, and defaults to 100 replicates. It cannot run the check that the second entry of today pre-committed. **Decision: rewrite the text to what exists, and build the check's runner now,** inside chunk 5, so the remaining lenses review it. **Chosen over:** rewriting now and building later; rewriting only.

**C7 — the sign-mixed push's π, 0.668, recorded as exact.** The value came from `scripts/study1_level_locus_parity.py`, which modelled generator (i)'s trial variance as 1 − δ²/8. The generator's own variance is 1 − δ²/200, so the binomial loss was 25× too large. A window-long push has π = 2/3 exactly; under the generator it is 0.66670. No criterion reads it. The script is corrected; its recorded outputs are not regenerated.

**Implementation, in the commit that records this entry:**
- `gcpsig.controls.runners.era_uniformity.run_era_check` is the check's verdict runner. It takes each roster epoch's pseudo-event replicates (`EpochReplicate`: matched event and baseline feature stacks) and scores every one through Test A's production feature entry: linear kernel, the given c, B = 10,000. Each epoch gets the §6.8.1/§6.8.2 rule, K–S at 0.05 and `type_i_rate_check`. The runner refuses fewer than 200 replicates in any epoch, or B below the floor, without a reason, before anything is scored. It returns `adopt_era_augmented_match` when any epoch fails.
- The runner is tested on synthetic epochs (`synthetic_epoch_replicates`). Matched epochs pass. An epoch whose baselines come from another era's law fails on both conjuncts.
- The registry entry `s1-era-uniformity-check` moves to implemented-unwired. Its real input needs the §6.8.2 construction, the §4.5 match and the metadata epoch freezing, all absent.
- New registry entries `s1-level-locus-random-sign-push` and `s1-lag-reading-removed-population`, both absent.
- Owed: one follow-up Atlas run carrying K4's conditional rate, C2's random-sign rate and C1's removed-population rate. All three are reported and gate nothing.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-17 — **unmeasured**. Its push model carried the 1 − δ²/8 variance (C7). The expected-share profile and the threshold it reproduced were not regenerated under 1 − δ²/200; the entry's own validation matched the production medians to within 0.002. Its sign-mixed level-1 share of −0.071 is the balanced-split bias (C2), predicted −0.067, so that number is explained, not changed.
- `docs/phase6_diagnostics.md` 2026-09-17 (second entry) — **unmeasured**. The push π is re-derived (2/3, 0.66670 under the generator), but the predicted P(π̂ ≥ 0.5) beside it, computed under the same model, was not recomputed.
- `docs/phase6_diagnostics.md` 2026-09-18 — **unaffected**. The verification's verdicts stand; the sign-mixed cell's negative odd shares are now explained as the balanced split (C2).
- `docs/phase6_diagnostics.md` 2026-09-19 — **unmeasured**. The rate among the removed replicates that it claimed is owed (C1). Its counts stand as counts of persistence share ≥ 0.5, and its PASS stands.
- `docs/phase6_diagnostics.md` 2026-07-10 — **unaffected**. Its §7.8-D2 era subsection, dated the 18th, measured the scenario harness, which this entry renames and does not change.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-01 (fourth entry) — §7.6's tie-break reads the level-share cuts; the era check is read per epoch, unadjusted, and small epochs merge

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `controls/runners/` chunk-5 invariants lens (`docs/controls_runners_review_2026-09-24.md`, chunk 5, round 3, findings I1, I2 and I6).
- **Verification:** I re-ran each probe the lens reported, and recounted I2's effect on the production records of the persistence verification (`docs/phase6_diagnostics.md` 2026-10-01, third entry).
- **Decided:** by the owner on 2026-10-01, all three.

**Sections affected:**
- `pre_registration.md` §7.6: the tie-break ("a profile both regions claim reads neither").
- `pre_registration.md` §7.8-D2: mitigation (i)'s set size, small-epoch merge and multiplicity.
- `pre_registration.md` Appendix A: the directional-locus row, and a new row for the era check.
- **Cascade into `proposal_v2.tex`:** §7.4 (the tie-break sentence) and §4 (the egg-roster paragraph's era check). The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**I2 — the tie-break read the correlation region after the persistence conjunct.** The rule was "a profile both regions claim reads neither". After the conjunct, a profile with level shares inside the 2026-08-24 cuts, persistence share ≥ 0.5 and odd share ≥ 0.5 was no longer claimed by the correlation region, so it read *directional* (Outcome 12). Both verified rules read it as neither.
- Measured at small geometry (10 against 20 windows): a push whose sign is an independent coin per event, at 0.1σ, read directional 8 times in 100 against 3 under the verified rule. Within-egg AR(1) at φ = 0.02 had one such read in 80.
- The adoption amendment (2026-09-18, second entry) had discharged this interaction on the directional verification's direction-free cells. The interaction cannot fire there: the balanced mixed push's odd share never rose above −0.07 (third entry above).

**Decision: the tie-break reads the directional region and the correlation region's level-share cuts, whatever the persistence share.**
- Directional reads are now exactly the rule the directional verification checked (5c82b21, 1008732[]). The correlation label is now exactly the persistence conjunct inside it (e120f59, 1008810[]).
- Recounted on the persistence verification's 2,800 production replicates, no locus changes. Its disclosed counts (4 of 198, 2 of 157) stand.
- Cost: a base-region mixture with π ≥ 0.5 now abstains instead of reading directional. Every gated directional cell lay outside the base region, so no verified sensitivity changes.
- **Chosen over:** keeping the composed rule, correcting the prose, and splitting the owed runs' directional counts.

**I1 — the era check's multiplicity across epochs.** Each epoch is read by §6.8.1/§6.8.2's two conjuncts at 0.05, and any failure adopts (ii). A calibrated epoch fails with probability 0.092, so a clean archive adopts (ii) with probability 0.38 at 5 epochs, 0.61 at 10 and 0.85 at 20. Neither the epoch count nor a multiplicity rule was fixed. A Bonferroni level across 10 epochs would cut detection of one epoch at twice nominal Type-I from 0.87 to 0.45. **Decision: keep the per-epoch levels, unadjusted, and disclose the adoption rate in §7.8-D2.** A false adoption tightens the §4.5 match and costs matched-pool size, not validity. **Chosen over:** a family-wise level across epochs; adopting (ii) unconditionally (which would revisit K1).

**I6 (protocol part) — an epoch too small to test.** §7.8-D2 fixed neither the pseudo-event set's size within an epoch nor what happens to an epoch with too few events for Test A, which needs two windows a side. Such an epoch gave no verdict, so the mechanical response could not be decided. **Decision:**
- Each pseudo-event set has its epoch's registered event count.
- An epoch with fewer than 2 registered events merges into the preceding epoch, and the first epoch into the following one.
- The merge is decided from metadata at the freeze, before any value is read.

**Chosen over:** skipping and disclosing such an epoch; deferring the rule to the freeze.

**Implementation, in the commit that records this entry:**
- **The tie-break.** `gcpsig.supervised.level_locus.in_level_share_region` is the level-share cuts alone. `classify_level_locus` reads neither when that region and the directional region both hold.
- **The directional verification's record.** Its region fields now call the shared predicates; their values are unchanged.
- **The era check.** `merge_small_epochs` and `MergedEpoch` implement the merge rule, and `MIN_EPOCH_EVENTS = 2`. `run_era_check`'s docstring states the unadjusted reading. The same commit carries the round's robustness fixes:
  - epoch seeds keyed on the epoch's label;
  - α, labels, replicate shapes and finiteness checked before any scoring;
  - `meets_floors` on the result;
  - the block-restricted null refuses non-finite input;
  - the three verifications' `evaluate` refuses a plan that gates nothing.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-18 — **unaffected**. Its directional reads are the rule as now adopted: every gated directional cell lay outside the level-share region.
- `docs/phase6_diagnostics.md` 2026-09-18 (second entry) — **re-measured**. All 2,800 replicates were recounted under the new tie-break from the recorded fields, and none changes locus.
- `docs/phase6_diagnostics.md` 2026-10-01 (third entry) — **basis**. It holds the measurements behind I1 and I2.
- `docs/phase6_diagnostics.md` 2026-07-10 — **unaffected**. Its §7.8-D2 era subsection, dated the 18th, measured the scenario harness, which this entry does not change.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-01 (fifth entry) — the era check refuses a pseudo-event set with fewer than 45 labelings, and such an epoch merges

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `controls/runners/` chunk-5 conformance lens (`docs/controls_runners_review_2026-09-24.md`, chunk 5, round 6, finding F1).
- **Verification:** I re-ran the lens's oracle and its registered-B run, and measured the real path at six group sizes myself (`docs/phase6_diagnostics.md` 2026-10-01, fourth entry).
- **Decided:** by the owner on 2026-10-01.

**Sections affected:**
- `pre_registration.md` §7.8-D2 (mitigation (i)'s merge rule) and Appendix A's era-check row.
- **Cascade into `proposal_v2.tex`:** §4, where the egg-roster paragraph names the merge rule. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**F1 — the K–S conjunct fails a calibrated test whose permutation group is small.** The era check reads each epoch's Test-A p-values with §6.8.1/§6.8.2's rule, whose K–S assumes continuous p-values. A pseudo-event set of n events against m baselines has only C(n + m, n) distinct labelings, so its p-values take few values. Results on exactly-null epochs:
- On the real path, a calibrated Test A failed the epoch rule 60 times in 60 at 6 labelings (2 events, 2 baselines) and 9 in 60 at 15. It held the rule's nominal ~0.09 from 28.
- At the registered B = 10,000, with `meets_floors` true, three null 2 + 2 epochs all failed and adopted the match.
- The continuous-p oracle reaches nominal at 36–45.
- A full §4.5 match gives 231 labelings even for a 2-event epoch, so the defect binds only on small epochs with matching shortfalls.

**Decision: merge on group size.** An epoch is also too small to test when one of its pseudo-event sets has fewer than **45** distinct labelings, C(n_events + n_baselines, n_events). Such an epoch merges by the same direction rule as the event-count floor: into the preceding epoch, the first into the following one. The rule is re-applied until every epoch can be tested. It is decided from metadata before any value is read, since the sets' dates and the §4.5 match criteria read no RNG value. The check refuses a set below the floor. 45 is the smallest group at which both the oracle and the real path are at nominal. **Chosen over:**
- randomised p-values in the K–S conjunct, which would change the shared §6.8.1/§6.8.2 rule at all three sites and need exact tie handling;
- disclosure alone.

**Implementation, in the commit that records this entry:**
- `era_uniformity.MIN_PERMUTATION_GROUP = 45` and `permutation_group_size`.
- `run_era_check` refuses a set below the floor before anything is scored.
- `merge_small_epochs` takes the producer's `smallest_baselines(members)` and merges to a fixpoint; without it, the event-count rule alone applies, as before.
- `permutation_test`'s Notes record the era check as the one consumer that reaches small groups, and the float-tie rounding measured there (F2), which is left to an `mmd/` round.
- In the same commit, from the same round, adding nothing to the protocol: a `References` block and a separating property test for the block-restricted null (F3), a test separating the lag covariance's unpooled form from the pooled one (F4), and §12.1 rows for both and for the Clopper–Pearson interval §7.6 quotes (F8).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-01 (fourth entry) — **basis**. It holds the measurements behind F1.
- `docs/phase6_diagnostics.md` 2026-10-01 (third entry) — **unaffected**. Its per-epoch failure of 0.092 and the adoption rates by epoch count were measured on the B = 10,000 lattice at large groups, which the floor leaves as they were.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-01 (sixth entry) — §7.8-C2's γ̂₁ gate is one-sided and anti-persistence reads unresolved; §7.6's π values are population values

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `controls/runners/` chunk-5 linear lens, pass A (`docs/controls_runners_review_2026-09-24.md`, chunk 5, round 8, findings L3 and L5).
- **Verification:** I checked the bullets, the code and the recorded verdicts. I measured anti-persistence myself (`docs/phase6_diagnostics.md` 2026-10-01, fifth entry).
- **Decided:** by the owner on 2026-10-01. On L3 the owner first asked what anti-persistence should be read as, and decided once that was measured.

**Sections affected:**
- `pre_registration.md` §7.8-C2: the sentence on the 1.96.
- `pre_registration.md` §7.6: the persistence share's values.
- `pre_registration.md` Appendix A: the lag-reading row.
- **Cascade into `proposal_v2.tex`:** §7.4, the lag-reading sentence. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**L3 — "The 1.96 is α = 0.05, two-sided".** The bullets read FLAT and DECAYING only when γ̂₁ > 1.96·SE(γ̂₁). That is one-sided, at 2.5%, and the code does exactly that. Only the contrast is two-sided. Appendix A's row, "z = 1.96 on γ̂₁ and on the contrast, two-sided α = 0.05", would build a |γ̂₁| gate if read literally. Anti-persistent within-egg structure, with γ̂₁ resolved below zero, is removed from the correlation locus like a push, since π reads |p|. The one-sided gate reads it UNRESOLVED (12 of 12 measured at φ = −0.2 and −0.5). A two-sided gate would read it FLAT, as a push, because its contrast is positive.

**Decision: UNRESOLVED, reported.** The three labels stay. The sentence and the row now state the one-sided gate. A γ̂₁ resolved below zero reads UNRESOLVED and is reported with its z, as anti-persistence; Test B already reports γ̂₁ and its SE. No rule changes and no verification is owed. **Chosen over:**
- a fourth label, ANTI-PERSISTENT, which would need a pre-committed verification before adoption;
- rewording only.

**L5 — "π … is exactly 0 in expectation".** 0, 2/3 and 1 are population values. The conjunct reads the plug-in π̂ from the observed means, which is non-negative and almost surely positive: recorded medians are 0.12 at ρ_w and 0.17 at ρ\*, and 0.95 for within-egg AR 0.02. The conjunct's predicted rates already use that sampling distribution. **Decision: reword as population values and state the plug-in's behaviour.** The same fix goes into the two docstrings that repeat the claim. **Chosen over:** leaving it.

**In the same commit, from the same pass, adding nothing to the protocol:**
- L1: the retired 2026-08-24 rule's correlation cuts frozen, so a §9 re-cut cannot move the persistence verification's base region.
- L2: the directional verification's *Status* sentence corrected. A re-run at HEAD reproduces that plan's verdict.
- L4: four docstrings that still said the balanced sign-mixed push has odd MMD² exactly zero.
- L6: a test docstring.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-01 (fifth entry) — **basis**.
- `docs/phase6_diagnostics.md` 2026-09-19 — **unaffected**. The lag verification ran the one-sided gate that the text now states. Its verdict and rates stand.
- `docs/phase6_diagnostics.md` 2026-09-18 (second entry) — **unaffected**. Its π̂ quantiles are the plug-in values the reworded §7.6 now quotes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-01 (seventh entry) — an epoch whose pseudo-event sets reach one matched baseline also merges

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `controls/runners/` chunk-5 linear lens, pass B (`docs/controls_runners_review_2026-09-24.md`, chunk 5, round 8, finding L5).
- **Verification:** I re-ran the lens's probe: `merge_small_epochs` returned a 44-event epoch whose sets reach one baseline unmerged, and `run_era_check` refused it.
- **Decided:** by the owner on 2026-10-01.

**Sections affected:**
- `pre_registration.md` §7.8-D2 (mitigation (i)'s merge rule) and Appendix A's era-check row.
- **Cascade into `proposal_v2.tex`:** §4, the egg-roster paragraph's merge rule. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**L5 — a set Test A cannot score was not "too small".** The fourth and fifth entries define an epoch as too small when it has fewer than 2 events, or a pseudo-event set with fewer than 45 labelings. A set of 44 or more events against a single matched baseline has C(45, 44) = 45 labelings, so it is neither. Test A's unbiased MMD² needs two windows a side, so the check refuses such a set and returns no verdict. That is the outcome the merge rule exists to prevent. It is reachable only if the unbuilt producer admits sets with one matched baseline (the open zero-match rule recorded in `s1-era-uniformity-check`).

**Decision:** an epoch is also too small when one of its pseudo-event sets has **fewer than 2 matched baselines**. It merges by the same direction rule, and the rule is re-applied until every epoch can be tested. Every plan the merge rule returns can then be scored. **Chosen over:** leaving the two cells, with the check refusing such a set loudly.

**Not changed, also by the owner:** the fourth entry's "0.38 at 5 epochs, 0.61 at 10 and 0.85 at 20" quotes a per-epoch failure of 0.092. The measured table it cites gives 0.384, 0.621 and 0.856 (finding L3 of the same pass). The owner judged it a rounding-level slip that nothing reads, and it stands as written.

**In the same commit, from the same pass, adding nothing to the protocol:**
- L1: without an `exploratory_reason`, `run_era_check` refuses an α, L, T or seed other than the registered one. With a reason it runs and its new `registered` flag reads False. α alone had flipped the verdict while `meets_floors` read True.
- L2: `EpochReplicate.window_seconds`. The check refuses windows of another length. 30-s windows had passed where 900-s ones failed, with the echo reading T = 900.
- L4, L6, L7: a contract, a harness docstring and a test docstring.

**Measurements affected:** none. No recorded measurement was taken under a merge rule; the fourth-entry diagnostics measured per-epoch failure at fixed sets, which this entry leaves as they were.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-01.

## 2026-10-02 — §6.8.5 (a)'s Type-I arms read by an exact binomial; Phase 4 reads the main set; the lock-in gate refuses a real Phase-4 verdict

**Status of analysis at time of amendment:** none on the real archive. Another session's §6.8.5 production arrays have written score-level and kNN-archive records on Atlas; no §6.8.5 verdict and no Phase-4 verdict has been composed.
- **Found by:** the `controls/runners/` chunk-6 commitments lens (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 1, findings K1, K2, K4 and K7).
- **Verification:** I re-ran the lens's probes. The binomial arithmetic and the K–S rates on the shift-null lattice reproduce (`docs/phase4_diagnostics.md` 2026-10-02). The lock-in gate admitted a real Phase-4 verdict and refused a stand-in. A §6.8.5 echo on a 60-day grid passed every audit.
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `pre_registration.md` §6.6 (the scan's span and the normal scores' span), §6.8 item 5 ((a)'s Type-I criterion, and the span of (a-i), (a-iv) and the recall replicate), the "Replicate counts" paragraph ((a-iv)'s span), §7.4 Outcome 13 (its comparison-set sentence) and Appendix A (two rows added, the scan-fidelity row's span).
- **Cascade into `proposal_v2.tex`:** §5.1 (the Phase-4 paragraph: "the full 17-year archive", "cover the full archive", "across the whole archive") and §7.2 (Outcome 13: "across the whole archive"). The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**K1 — "Type-I ≤ nominal at 0.01" could not be read literally, and the code read it a way nothing recorded.** §6.8 item 5 required each of (a)'s eight score-level arms — (a-i) and the seven (a-ii) models, 9,900 replicates each — "uniform on [0, 1] with Type-I ≤ nominal at 0.01"; the 2026-09-26 entry added "within the resolution rule", which fixes a replicate count but no pass rule. On the main set's lattice a calibrated arm's size is 54/5,479 = 0.00986, so the literal reading fails one of the eight arms with probability 0.987. The code passed an arm at a rate within 0.01 + 3 binomial standard errors (0.0130), a rule that came in with the module on 2026-07-08 (`b3921ac`) and was recorded in no amendment, diagnostics entry or registry note. It reported K–S without gating it, on the ground that it over-rejects on the lattice; measured, that is true at D = 30 or 120 and false at D = 5,479 (0.052–0.057 at 0.05).

**Decision:** an arm fails when its count of p < 0.01 is significant under a **one-sided exact binomial at 0.005 / 8**. The eight arms' family-wise size is then 0.005, the size (a-iii) holds over its seven models. At 9,900 replicates an arm fails at **133** rejections or more. A calibrated control fails (a) with probability 0.0028. *(Corrected 2026-10-02, second entry: 0.0028 is the rate for the eight score-level arms. With (a-iii), 0.004, and (a-iv), 0.01 by construction, (a) as a whole fails a calibrated control with probability about 0.017, and about 0.019 at exactly nominal size.)* **K–S is reported and does not gate:** the decision reads only the 0.01 tail. **Disclosed:** the rule passes an arm whose true rate is 1.2× nominal with probability 0.90 and 1.3× with 0.64; (a-iii)'s kNN cross-check is the arm that tests for inflation. **Chosen over:** registering the code's 3-SE rule (family false failure 0.010, a normal approximation); gating a Bonferroni-sized K–S beside the binomial (family false failure about 0.05, for non-uniformity the decision never reads); and the literal reading.

**K4 — Phase 4 reads the main set.** §2.2, §6.6's null ("all D − 1 shifts for a main set of D days") and the built control all read the main set. But §6.6 said the windows "cover the full archive", with normal scores "over the whole archive", and §6.8 item 5 said "the archive span" and "full-archive replicates". §4.3 holds the replication set out "completely until main analysis is complete and frozen". **Decision:** each phrase now reads the main set. The lock-in gate refuses a §6.8.5 verdict whose grid is not the main set's whole days (2000-01-01, 5,479 days); a 60-day grid had passed every audit. The Phase-4 run's own span is audited where its verdict is read, after lock-in (K2). **Not changed:** §1's research question keeps "the full archive" as a description of the study, not of a test's span.

**K2 — the lock-in gate inverted the Lock-in clause for Phase 4.** "The first analytical run on the main set ... begins only after this document is OSF-registered". The Phase-4 run scores the main set and reads its events. The gate refused a Phase-4 verdict unless it declared `synthetic_stand_in: false`, with a message asking for "the real scan for Phase 4", and it admitted a real one without a finding (since `c71ffff`, 2026-09-26, which added the run's registered-values audit). **Decision:** a Phase-4 verdict present at lock-in that is not a declared stand-in is refused, because the main set would have been analysed early. A declared stand-in's constants are still audited, as a dry run of the runner. Auditing the real verdict's constants and span is owed by the post-lock outcome assembly (`docs/commitment_registry.yaml`, `s1-phase4-run-driver`, `s1-phase4-run-span`). **The protocol text is unchanged:** the Lock-in clause already says this, and the gate now does.

**Not decided, by the owner's choice (K7):** Outcome 13's pre-committed week-shift diagnostic does not say how a circular whole-week shift treats the main set's 5,479 days, which are 782 weeks and 5 days, so weekday is not kept across the wrap; nor what "survive" means. It is recorded open in `s1-outcome-13-label-free-enrichment`, to be decided with a measurement when the diagnostic is built, and before lock-in. *(Closed 2026-10-21, second entry: decided by amendment 2026-10-10 Decision 3, which pads the span to 783 whole weeks and retires the diagnostic.)*

**In the same commit, adding nothing to the protocol:** the registry corrections of findings K3, K5, K6, K7 and K8 — the Phase-4 run's entries recorded as composed into a runner nothing calls, the §6.8.5 entry recorded as wired, and entries filed for the scan's construction, the pseudorandom arms, the run's driver and its span.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-02 — **basis**. It holds the binomial arithmetic and the K–S rates behind K1.
- `docs/phase4_diagnostics.md` 2026-09-25 (second entry) — **unaffected**. Its gapped-grid Type-I, 0.0090 on 1,000 replicates, was read against no pass rule.
- `docs/phase4_diagnostics.md` 2026-09-26 (fifth entry) — **unaffected**. The stage-1 records hold p-values on the main-set grid; the arms are read at composition, under this entry's rule.
- `docs/phase4_diagnostics.md` 2026-09-26 — **re-measured**. *(Added 2026-10-02, fifth entry: this list omitted it.)* Its bands, 38.94 and 18.42, were measured on `scripts/study1_phase4_fidelity_sizing.py`'s 1998-08-04, 5,478-day grid; this entry makes (a-i)'s field the main set's. Re-measured there (2026-10-02, third entry), both stand within their Monte Carlo error, and they agree with χ²₂₁'s (38.93) and χ²₇'s (18.48) 99th percentiles within it: under χ² their sizes are 0.0100 and 0.0102. *(Corrected 2026-10-02, review, chunk 6, round 8, L5: this said the bands "equal" the percentiles, and named "the sizing script", which this chunk's records also call `study1_phase4_control_sizing.py`, whose grid is the main set.)*

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-02 (second entry) — Phase 4's sensitivity arm (i) is the accepted events; two figures in binding text corrected

**Status of analysis at time of amendment:** none on the real archive. No Phase-4 verdict has been composed; the runner runs only after lock-in.
- **Found by:** the `controls/runners/` chunk-6 claims lens (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 2, findings C1, C3 and C7).
- **Verification:** I re-ran the lens's probes. On the pinned registry snapshot the accepted main-set events number 444 and all main-set events 447, and arm (i) holds none of the three rejected. The whole-(a) false-failure rate is reproduced from exact binomials.
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `pre_registration.md` §6.6 (sensitivity arm (i)), §6.8 item 5 (the 2026-09-26 cost parenthetical, annotated) and Appendix A ("Phase-4 sensitivity arms").
- `amendments.md` 2026-10-02 (first entry): one sentence annotated, not changed.
- **Cascade into `proposal_v2.tex`:** §5.1, the Phase-4 paragraph's list of sensitivity arms. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**C1 — arm (i) was named "all events" and computed on the accepted ones.** §6.6, Appendix A and the proposal call sensitivity arm (i) "all events". The runner builds it from the events the registry's Include column does not reject: 444 of the 447 main-set events, never #66, #81 (2001-09-11) or #116 (2002-09-11). The 2026-09-26 second entry, which brought the Include column in, changed the headline and added arm (iii) and said nothing of (i). **Decision: the code stands and the text is amended:** (i) is "all events the Include column does not reject". Each sensitivity arm then lifts one of the headline's two filters, (i) the New-Year exclusion and (iii) the Include column; the literal reading would lift both at once and overlap (iii). **Chosen over:** computing (i) on all 447 events; and reporting both as separate arms.

**C3 — a disclosed false-failure rate was the eight arms', not (a)'s.** The first entry of this date says "A calibrated control fails (a) with probability 0.0028". That is the rate for (a)'s eight score-level arms. (a) also fails on (a-iii), about 0.004 over its seven models at the calibrated size, and on (a-iv), whose band is a 99th percentile and so fails 0.01 by construction. (a) as a whole fails a calibrated control with probability about **0.017** (0.019 at exactly nominal size), and a failed (a) demotes Outcomes 1, 4, 5 and 13. **Decision:** the sentence is annotated in place; the pre-registration's own wording ("the eight arms' family-wise size is 0.005") was right and is unchanged.

**C7 — a superseded cost in §6.8 item 5.** The 2026-09-26 parenthetical prices a full-scan replicate at "about 24–58 core-hours each, 240k–575k in all". Its own source, `docs/phase4_diagnostics.md` 2026-09-26 (third entry), measured about 560 core-hours the same day, and this file's 2026-09-26 entry was annotated then. **Decision:** the pre-registration's parenthetical gets the same annotation. The split it argued for stands on a larger margin.

**In the same commit, adding nothing to the protocol:** the round's code and docstring fixes. Composition refuses a Type-I arm read at another α or binomial size, a kNN check at another α, and a fidelity check against another band (C2): arms read at α = 0.001 with twice the nominal Type-I had composed into a verdict stating 0.01, and kept Outcomes 1, 4, 5 and 13. The runner imports the Phase 4 library at module level and drops five re-typed constants kept for an import cycle that had not existed since `e404ddb` (C5). Docstrings: the stand-in discipline Phase 4 now reads inverted (C4), the magnitude grids' derivation on the pinned calendar (C6), which missing parts mark a stand-in (C8).

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-02 — **unaffected**. Its table gives the eight arms' rates, which stand; a sentence reading them as (a)'s is annotated.
- `docs/phase4_diagnostics.md` 2026-09-26 (third entry) — **basis** for C7's figure.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-02 (third entry) — Phase 4's calendar is registered; scan recall's false-inequality rate disclosed

**Status of analysis at time of amendment:** none on the real archive. The §6.8.5 stage-1 records on Atlas were all read on the calendar registered here.
- **Found by:** the `controls/runners/` chunk-6 invariants lens (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 3, findings I1 and I3).
- **Verification:** I re-ran the lens's probes. A complete, passing §6.8.5 control composed with 1, 35 or 410 headline events drew no finding at the gate. The recall null was extended from 4,000 to 8,000 replicates (`docs/phase4_diagnostics.md` 2026-10-02, second entry). All 64 stage-1 records carry the registered digest.
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `pre_registration.md` §6.6 (the event set: the registered calendar), §6.8 item 5 ((a)'s calendar; (b)'s recall rule, disclosed) and Appendix A (a "Phase-4 calendar" row).
- **No cascade into `proposal_v2.tex`:** its Phase-4 paragraph names neither the registry snapshot nor the recall rule.
- `proposal_study2.tex` is not affected; this is Study 1.

**I1 — the gate did not know which calendar (a) was read on.** §6.8 item 5 reads (a) "against the real event calendar", and §6.6 re-derives the event list from the Phase-1 registry, but nothing fixed which calendar that is, and the gate checked only the grid. A complete control composed on 1 event or 35 was admitted like the real 410, keeping Outcomes 1, 4, 5 and 13. The production driver loads only the calendar file pinned to the 2026-09-26 snapshot, so the gap was off its path. **Decision: the calendar is registered** — the 444 accepted main-set events of the 2026-09-26 snapshot, whose `events_digest` is `e34d7c83bf993c08def790bc25970c2d6f99867150f6fd78addd6d7e0b899a51`. The control and the post-lock run both read it. A §6.8.5 verdict echoes its calendar's digest and the gate refuses any other, or none. A registry that differs at run time needs an amendment and a re-run of (a). **Chosen over:** comparing the control's digest with the run's at the post-lock assembly, which no code yet does; and disclosing the limit.

**I3 — scan recall's equality rule, read on the registered calendar.** "Equal when they differ by at most three standard errors clustered by run" reads as a 3σ rule, false inequality 0.27%. On the registered calendar one run holds 17% of each placement, leaving about 28 effective clusters, and on 8,000 null replicates with equal recall by construction the rule reads them unequal **0.53%** of the time (Wilson [0.39%, 0.71%]). **Decision: the rule stands, and the rate is disclosed** in §6.8 item 5: a false "unequal" is a (b) shortfall, a reported finding that gates nothing. **Chosen over:** reading the difference against t with effective clusters − 1 degrees of freedom (3.30; measured at 0.19%); and a wild cluster bootstrap (unmeasured). *(Annotated 2026-10-02, fifth entry: t₂₇ applies one placement's effective-cluster count to a z that pools two independently clustered variances, so it over-corrects. The small-cluster literature's own form — the CR2 variance with Satterthwaite degrees of freedom, about 56 here, critical value 3.139 — reads equal placements unequal 0.24% on 40,000 replicates (0.20% on a 10,000 re-run), at the nominal 0.27%. The rule and its disclosed rate stand.)*

**In the same commit, adding nothing to the protocol:** the round's other fixes. The Phase-4 runner refuses a `synthetic_stand_in` that is not a bool (the string "False" had echoed `True`), and the gate admits a dry run only when both copies of the flag say so (I2). It applies the aggregate's span rule and requires a non-empty headline before the fit and the scan, about 560 core-hours at production (I5), and reports a Peace-Day arm with no scored event as absent rather than losing the headline's verdict (I4). Outcome 5 reads `False` whenever the headline is enriched (I8). The kNN reader refuses values no p-value can be, and `binomial_fail_at` refuses a size or α outside (0, 1) (I6). `positive_control`'s docstring no longer claims a refusal it does not make (I7).

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-02 (second entry) — **basis**. It holds the recall null behind I3 and the records' calendar check behind I1.
- `docs/phase4_diagnostics.md` 2026-09-28 (second entry) — **unaffected**. Its clustered SE at the replicate's share stands; this entry adds the rule's false-inequality rate on the full calendar.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-02 (fourth entry) — the §6.8.5 verdict names each part's computing commit; (b) needs the power-curve floor; the gate reads (a) from the record

**Status of analysis at time of amendment:** none on the real archive. No §6.8.5 verdict has been composed. Every stage-1 record on Atlas carries a null `git_head` and is attested by its job's log.
- **Found by:** the `controls/runners/` chunk-6 seams lens (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 4, findings S2, S3 and S4).
- **Verification:** I re-ran the lens's probes. A verdict composed from records at two commits named only its writer's; verdicts composed under a kNN fail-at of 1,001, a family size of 10⁻¹², a fidelity band of 10⁹, or (b) at 3 replicates, all kept Outcomes 1, 4, 5 and 13. All 64 stage-1 records read `git_head: null`; their job logs attest every one of them, all at `64b64ad` (66 writes, one commit).
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 (how the gate reads (a), and the parts' computing commits), the "Replicate counts" paragraph and Appendix A's "Derived replicate floors" row ((b) at 800).
- **No cascade into `proposal_v2.tex`:** its Phase-6 list names neither how the gate reads the Phase-4 enrichment control nor that control's replicate floors.
- `proposal_study2.tex` is not affected; this is Study 1.

**S3 — the verdict vouched for code that computed none of it.** The §6.8.5 parts run at their own pins (the score-level and kNN tasks, the fidelity scan, the recall scan), and the verdict is composed afterwards at whatever HEAD the composer has. It named only that commit, where the gate's rule is that every verdict names the commit of the code that ran it; chunk 4 refused the same shape for the event-set verdict (its K2). No number is wrong today, since the computing code was identical across the pins when checked, but a later change to a block function would be vouched for by code that computed nothing. **Decision:** each part names its computing commit in the verdict (`part_commits`), with where it was read: the record's own, or, for a record whose `git_head` is null, the commit its job's log names (Atlas's git 1.8.3 left all 64 stage-1 records null, and their logs name `64b64ad`). Composition refuses a record with neither, a part whose records mix commits, and a composed part with no commit named; the gate refuses a verdict whose parts do not each name one. No record is re-run. **Chosen over:** also recording a hash of the computing modules in each record, which needs new record fields and a re-run or grandfathering of stage 1; and disclosing the limit.

**S4 — (b)'s curves had no floor at the gate.** The eighth 2026-09-25 entry asks every Monte Carlo quantity a gate reads to meet its floor and has the gate refuse below it; power curves need 800. The gate reads (b) for its reported finding but checked only (a)'s count, so a 3-replicate, 2-point (b) was admitted and its finding silenced. **Decision:** §6.8.5 (b) joins the registered floors at 800 a curve point, and the gate refuses a verdict below it. The producer already sizes (b) at 800, so production is unaffected. **Chosen over:** a warning only; and narrowing the gate's docstring.

**In the same commit, adding nothing to the protocol:**
- **S2:** the gate re-derives (a) from the recorded counts — eight arms below the exact-binomial bound, seven kNN checks below 22 of 1,000, the three Q summing below 38.94 — demotes on the worse of that and the producer's flag, and refuses a verdict whose flag disagrees with its counts. Its audit row gains the four rule constants the echo states: the family size, the arm count, the kNN fail-at and the fidelity band. Verdicts composed under other values had kept four outcomes.
- **S1:** the Phase-4 run echoes the digests of the accepted and the Include-rejected events it read; passing every event as accepted had given a byte-identical echo and a different zone. Checking the first against the registered calendar is owed by the post-lock assembly (`s1-phase4-run-driver`).
- **S5:** the outcome assembly refuses a boolean input that is not a `bool`; Outcome 5's unread `None` had read as `False` and given Outcome 2.
- **S6:** a fidelity or recall field whose last day holds no scored window is refused; chunks scanned on a span a day shorter keep the same chunk indices and had been accepted.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-26 (fifth entry) — **unaffected**. It recorded that the stage-1 records carry no commit; their values stand, and their commit is now attested from the logs it names as their provenance.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-02 (fifth entry) — three records corrected: the recall rule's comparator, the fidelity bands' basis, and (b)'s null size

**Status of analysis at time of amendment:** none on the real archive. No rule and no registered number changes.
- **Found by:** the `controls/runners/` chunk-6 conformance lens (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 6, findings F2, F4 and F5).
- **Verification:** I re-ran the lens's recall simulation on 10,000 replicates and its Box–Pierce null on 1,000 main-set fields, and recomputed (b)'s exact size (`docs/phase4_diagnostics.md` 2026-10-02, third entry).
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `amendments.md` 2026-10-02 (first entry): its Measurements affected gains the bands' measurement; (third entry): its "Chosen over" annotated. Neither changes a rule.
- `pre_registration.md` §6.8 item 5: (a-iv)'s band sentence annotated with its χ² agreement and its re-measured basis.
- **No cascade into `proposal_v2.tex`:** it names neither the recall rule nor the fidelity bands.
- `proposal_study2.tex` is not affected; this is Study 1.

**F2 — the recall rule's comparator.** The third entry chose "three SEs clustered by run" over a t reference at 27 degrees of freedom (0.19%). That comparator over-corrects: it applies one placement's effective-cluster count to a z pooling two independently clustered variances. The literature's form, CR2 with Satterthwaite degrees of freedom (≈ 56, critical 3.139), reads equal placements unequal 0.24% (40,000 replicates), at the nominal 0.27%. **Decision:** annotate the record; the rule and its disclosed 0.53% stand.

**F4 — the fidelity bands' basis.** The first entry of this date made (a-i)'s field the main set's, but did not list the measurement of the bands 38.94 and 18.42, taken on a 1998-08-04, 5,478-day grid (`scripts/study1_phase4_fidelity_sizing.py`). **Decision:** the measurement joins that entry's Measurements affected as re-measured; on 4,000 main-set fields both bands stand within their Monte Carlo error, and they agree with χ²₂₁'s (38.93) and χ²₇'s (18.48) 99th percentiles within it (sizes 0.0100 and 0.0102 under χ²). §6.8 item 5 now says so of the pooled band. *(Corrected 2026-10-02 by the owner's decision (review, chunk 6, round 8, L5): this said the bands "equal" both percentiles, which they do not to the precision stated, and that §6.8 item 5 says so of both, where it states the pooled band's only. No number moves.)*

**F5 — (b)'s null reading.** "Rate ≤ α + 3 SE" is a Wald rule: at 800 replicates and α = 0.01 it fails at 17, an exact size of 0.0035 per placement and 0.0071 over the two null placements, 2.6 times the 0.00135 "3 SE" names (an exact binomial at that size would fail at 19). **Decision:** keep it, and disclose the exact size in the registry and the code; (b) is a reported finding and gates nothing. **Chosen over:** switching (b) to the exact binomial (a) and (a-iii) use.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-02 (third entry) — **basis**. It holds the recall simulation and the main-set Box–Pierce null.
- `docs/phase4_diagnostics.md` 2026-10-02 (second entry) — **unaffected**. Its 0.53% stands; the comparator it was set beside is annotated.
- `docs/phase4_diagnostics.md` 2026-09-26 — **re-measured**, as above.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-02 (sixth entry) — the fitted structure response is re-fitted at composition, and its statistics name their commit

**Status of analysis at time of amendment:** none on the real archive. No §6.8.5 verdict has been composed. Stage 1's response record and `response.json` on Atlas were written at `64b64ad` with null `git_head`s, and `fit-response` writes no PBS log.
- **Found by:** the `controls/runners/` chunk-6 linear lens, pass A (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 8, finding L4).
- **Verification:** I re-ran the lens's probe. Composition named computing commits for the type-I arms, the kNN checks, (b) and the three scan parts, and read provenance only from type-I, positive and kNN records. It never read the response record's commit or `response.json`'s, and `fit-response` prints no `wrote` line for the log attestation to read. The stage-2 arms consume the response.
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 (the parts' computing commits).
- **No cascade into `proposal_v2.tex`:** its Phase-6 list names neither the Phase-4 enrichment control's structure response nor how its parts' provenance is recorded.
- `proposal_study2.tex` is not affected; this is Study 1.

**L4 — the response had no computing commit.** (a-ii)'s seven structured arms and (b)'s ToD-matched placement read a second-order structure response. It is fitted once from stage 1's designed-archive statistics by `fit-response`, run on the login node. The fourth entry has each part name the commit of the code that computed it, but the response is not a part. Composition never read the statistics record's commit, and the fit writes no log and recorded a null `git_head` at `64b64ad`. So nothing witnessed the code that set the structured arms' structure: S3's own case, one step upstream.

**Decision:**
- Composition re-fits the response from stage 1's statistics. It refuses a stage-2 record, or a supplied response, that differs from the re-fit. The fit is deterministic and its code is unchanged since `64b64ad`, so the recomputation is its witness. *(Seventh entry, the same day: "differs" reads beyond 1e-12 of the re-fit's largest coefficient, since the fit's last bit follows the host's BLAS kernel.)*
- The verdict names the statistics' computing commit as a `response` part, present whenever a structured arm or the ToD-matched placement is composed. The gate refuses a verdict that does not name it.
- No block output changes and no record is re-run.

**Chosen over:** recording the fit's commit in `response.json`, with an operator-declared commit for the `64b64ad` fit (a declaration, not a witness); and disclosing the gap.

**Cost, accepted:** a later change to the fit's arithmetic that moves its output bits makes composition refuse until the response is re-fitted and stage 2 re-run.

**In the same commit, adding nothing to the protocol:**
- **L1:** a real Phase-4 run (`synthetic_stand_in=False`) is refused before the fit unless it reads the main set and the registered calendar (the first and third entries).
  - The runner's documented event recipe left out the registry's window overrides. Without them, event #351 (eleven headline windows) is a parse error and drops out, and the digest differs.
  - Nothing compared the calendar before the ~560-core-hour fit.
- **L3:** a record whose `git_head` is the current writer's `"unknown"` sentinel names no commit, and is read from its log as a null one is.
- **L5 (owner's decision):** the fifth entry's χ² wording is corrected in place. The bands agree with χ²₂₁'s and χ²₇'s 99th percentiles within Monte Carlo error; they do not equal them.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-02 (third entry) — **unaffected**. Its measurements stand; one sentence of its reading is corrected (L5).

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-02 (seventh entry) — the response re-fit is compared to 1e-12, not bit for bit; the Include-rejected events are registered beside the calendar

**Status of analysis at time of amendment:** none on the real archive. No §6.8.5 verdict has been composed, and no real Phase-4 run has been made.
- **Found by:** the `controls/runners/` chunk-6 linear lens, pass B (`docs/controls_runners_review_2026-09-24.md`, chunk 6, round 8, findings LB1 and LB2).
- **Verification:** I re-ran the lens's probes. The 200-fit kernel comparison (`docs/phase4_diagnostics.md` 2026-10-02, fourth entry) and the end-to-end compose both reproduced. The calendar was rebuilt read-only from the 2026-09-26 snapshot (sha `0a387eb8…`, the pinned bytes); its rejected list is #66, #81 and #116, digest `ffef930b…4680`, and a real run passing `()` or one of the three reached the fit.
- **Decided:** by the owner on 2026-10-02.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 (the sixth entry's annotation) and Appendix A's "Phase-4 calendar" row.
- `amendments.md` 2026-10-02 (sixth entry): a pointer to this entry.
- **No cascade into `proposal_v2.tex`:** it names neither the Phase-4 control's structure response nor the run's Include-rejected events.
- `proposal_study2.tex` is not affected; this is Study 1.

**LB2 — exact equality made the verdict composable on one kernel only.** The sixth entry's re-fit is compared with each stage-2 record's response. `fit_structure_response` solves a 3×3 system through OpenBLAS, whose kernel follows the host CPU. Two kernels gave fits differing by one ULP in 169 of 200 statistic sets, at most 1.4e-16 of the largest coefficient. Records made under one kernel composed under it and were refused under another. `fit-response` runs on the login node; composition may not, and Atlas's compute nodes do not report their CPU. It failed closed, but the §6.8.5 verdict could have become uncomposable, and the sixth entry's cure (re-fit, re-run stage 2) would not help.

**Decision:** a stage-2 response, or a supplied one, matches the re-fit when every coefficient lies within 1e-12 of the re-fit's largest coefficient (`RESPONSE_REFIT_RTOL`). That is about 7,000 times the measured spread, and far below the smallest change the tests refuse (2¹⁴ ULPs, at least 1.8e-12). The witness still refuses any response the composing code would not fit.

**Chosen over:**
- keeping exact equality and pinning the fitting host's kernel, which ties composition to the login node;
- disclosing the hazard.

**LB1 — the run's Include-rejected events had no pin.** Round 8's L1 refuses a real run whose accepted events are not the registered calendar. Sensitivity arm (iii) reads the events the Include column rejects, and nothing checked them. `rejected_events=()` reached the fit, and arm (iii) then reported 410 events, a copy of the headline, instead of 412. The three are named in binding text (2026-09-26, second entry) and fixed by the pinned calendar file's bytes, but the registered table stated only the accepted digest.

**Decision:** the rejected list's digest is pinned beside the calendar's (`PHASE4_REJECTED_SHA256`), and a real run is refused unless both match. Appendix A's "Phase-4 calendar" row names the three and their digest. No new decision is made: the events were already binding.

**Chosen over:** pinning in code only.

**In the same commit, adding nothing to the protocol** (test-side, from the same lens):
- **LB3:** tests that the §6.8.5 blocks and the fidelity scan read the headline on a grid holding New-Year events. Every fixture's events had been all headline events.
- **LB4:** the stand-in flag's echo copy is tested on its own.
- **LB5:** the `response` part is tested at a commit no other record carries.
- **LB6:** the runner's main set is pinned by identity.
- **LB7:** two size tests are restated to what they can claim on an overlapping calendar.
- **LB8:** three by-construction assertions are made exact or annotated.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-02 (fourth entry) — **basis**. It holds the kernel comparison that sets the tolerance.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-02.

## 2026-10-06 — §7.6's level-share cuts are fixed and checked at lock; §9.2(e) reads c = 0.5

**Status of analysis at time of amendment:** none on the real archive. The §9 lock run has not been made; the provisional §9.2 run (2026-08-24) selected c = 0.5.
- **Found by:** the §7.6 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), clause by clause against the code, findings R1 and R2.
- **Verification:** I read §9.2(e)'s implementation (`event_set_calibration.run_threshold_batch` at `c_phi = selection.selected_c`) and measured the lock check on existing production-geometry records (`docs/phase6_diagnostics.md` 2026-10-06).
- **Decided:** by the owner on 2026-10-06.

**Sections affected:**
- `pre_registration.md` §7.6 (the cuts paragraph), §9.2 (deliverable (e)), §10 (a row of the lock-in table) and Appendix A (the correlation-locus row, and a §7.6 lock-check row).
- **Cascade into `proposal_v2.tex`:** §7.4 (the correlation cut was "\S9-calibrated … not fixed in advance"). The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**R1 — §9.2(e) was read at the selected c, and §7.6 at c = 0.5.** The 2026-10-01 second entry fixed §7.6's read point at c = 0.5 whatever c §9.1 selects, because its cuts were derived and its thresholds verified there. Its cascade stopped short of §9.2(e), "the input that sets the §7.6 level-2 / level-5 cuts", which the threshold stage computes at the selected c. They coincide while c = 0.5 is selected. A lock run selecting c = 1 would have reported a median level-2 share of 0.05 (the recorded c = 1 column) against the 0.47 §7.6 reads.

**Decision:** (e) also delivers the shares at c = 0.5 whatever c is selected. They are recovered exactly from the per-level MMD² the stage records per replicate, as the c = 1 column already is, so no new run is needed.

**R2 — the cuts had no calibration rule.** §7.6 called the level-share cuts "§9-calibrated (anchor-gated), not fixed", with §9.2(e) their input. Every other anchor-gated value has a rule (the threshold is the median MMD² at ρ*; the AUC floor the AUC at the 80%-power injection). These had none: 0.25 / 0.15 were chosen by judgment from the 2026-08-24 re-run for headroom over the medians (0.47 / 0.04), and both pre-adoption verifications ran at exactly those values. At lock, nothing said what a moved (e) would do to them.

**Decision:** the cuts are fixed at level-2 ≥ 0.25 ∧ level-5 ≤ 0.15, no longer recalibrated.
- **The check.** At lock, at least 80% of §9.2(e)'s generator-(ii) replicates at ρ*, read at c = 0.5, must lie in the level-share region. The lock-in gate re-derives the count from the per-replicate level MMD², and refuses below 80% or when the record is missing or malformed.
- **On failure.** Lock is before any real data, so the remedy is a dated amendment that diagnoses the mechanism before any cut moves, never a silent re-cut.
- **Why 80%.** Measured on existing production-geometry records:
  - 94.4% at ρ* (187 of 198) and 98.0% at ρ_w;
  - a false failure at most 4×10⁻⁶ at the ρ* rate's lower 95% bound;
  - the pre-amendment cuts read 61.8% and fail with probability 1 − 2×10⁻⁸, and (e) read at c = 1 reads 0%;
  - a median-only check would have passed the pre-amendment cuts in 99.96% of resamples, though their level-5 bound sat on the median.

**Chosen over:**
- for R1, annotating the mismatch until a lock run selected another c;
- for R2, a mechanical rule moving the cuts with (e), away from the values the verifications ran at, and keeping "§9-calibrated" with any re-cut left to a later amendment.

**In the same commit, adding nothing to the protocol:**
- §7.6's rule docstrings now name c = 0.5 and τ_s = 3 where they said "the locked c", and the directional region as adopted rather than proposed.
- §7.6 is reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-06 — **basis**. It measures the check.
- `docs/phase6_diagnostics.md` 2026-09-01 — **basis**. Its 400 per-replicate share vectors at ρ_w and 5·ρ_w are the check's ρ_w rates and its median bootstrap.
- `docs/phase6_diagnostics.md` 2026-09-18 (second entry) — **basis**. Its persistence verification's count at ρ* (187 of 198) is the check's operating point.
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. The cuts it derived are the values now fixed.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-06.

## 2026-10-07 — §6.8(v)(a)'s per-summary breakdown is reported, and its text corrected to the set-scale record

**Status of analysis at time of amendment:** none on the real archive. The set-level §6.8(v) control has one provisional run (2026-07-18, 100 replicates a point, below its 900 floor).
- **Found by:** the §6.8 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), clause by clause against the code, finding V1.
- **Verification:** I read the set-level control's record and the lock-in gate. The verdict records each summary's Phase-5 power at every grid point (`phase5_summary_powers`, in `gcpsig.network.phase5.SUMMARY_NAMES` order). Neither `derive_outcome8_window` nor any report of the gate read them.
- **Decided:** by the owner on 2026-10-07.

**Sections affected:**
- `pre_registration.md` §6.8 item 3, (v)(a); one sentence each in §6.7 (the RBF rationale) and §7.4 Outcome 8 (its positive-detection control).
- **No cascade into `proposal_v2.tex`:** its synthetic-injection item defines generator (v), and its Outcome 8 records the absent window. Neither states the per-summary breakdown.
- `proposal_study2.tex` is not affected; this is Study 1.

**V1 — (a) stated a per-window result at the scale (a) is read at, and nothing read it.** (a) read "the per-summary breakdown showing the N-amplified spectral radius (identical for (v) and the all-positive (ii)) and the opposite-signed off-diagonal mean (−ρ/(N−1) for (v) vs +ρ for (ii)) — all three coordinates detect (v)".
- **Where it came from.** It is the per-window construction check's result, p = 0.002 across N = 8–48 (`docs/phase5_diagnostics.md` 2026-06-25).
- **Where it fails.** Since the second 2026-09-25 entry, (a)'s evidence is the set-level control, and there it does not hold at the detection scale. At 9ρ_w, where Phase 5's joint power first reaches 1.00, the off-diagonal mean reads 0.63 beside the spectral pair's 1.00. All three reach 1.00 only from 27ρ_w (`docs/phase6_diagnostics.md` 2026-07-10, its set-scale Outcome-8 subsection).
- **Why.** (v)'s off-diagonal mean is −ρ/(N−1), (N−1)× weaker than (ii)'s +ρ, so its detection rides on the spectral pair.
- **How it survived.** The set-level record said so on 2026-07-18 ("true but does not transfer to set scale") and left §6.8(v)'s text pending. The decision of 2026-07-19 settled the routing and did not reach this sentence.
- **What the record can show.** It holds the per-summary powers, and nothing read them. It cannot show a sign: each per-summary test is a two-sided MMD.

**Decision:**
- (a) reports the per-summary breakdown: each summary's power at every grid point of the set-level control.
- The lock-in gate prints it on every set-level verdict, gating nothing. A verdict missing it at any point reads "not recorded".
- The sentence is corrected to the measured reading. All three detect at per-window magnitudes, where the per-window construction check shows the opposite sign. At set scale the spectral pair carries (v)'s detection.
- §6.7 and §7.4 say the same where they quote the per-window result.
- (a)'s pass rule is unchanged: monotone, and reaching 0.80 at a reported scale. Its failure stays a reported finding.

**Chosen over:**
- keeping "all three detect" as a requirement read at the joint's 0.80 crossing, which on the record fires with nothing behind it but the (N−1) scaling;
- dropping the breakdown from §6.8.

**In the same commit, adding nothing to the protocol:**
- The lock-in gate accepts (iii)'s generator-(ii) positive point only at its curve's count, the "same count" §6.8 item 3 states (V2). It had read the floor alone. The producer runs both at one count, so only a hand-assembled verdict could differ.
- The five §6.8 item 3 generator constructions are registered (`s1-injection-generators`, V3). Each matches its definition and is tested against its defining property.
- §6.8 is reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-07-10 — **basis**. Its set-scale Outcome-8 subsection is the per-summary table the corrected text quotes.
- `docs/phase5_diagnostics.md` 2026-06-25 — **unaffected**. Its per-window result stands, now scoped to the per-window magnitudes it was measured at.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07.

## 2026-10-07 (second entry) — §6.8.7's code-constant disposition names no gate: the legacy sweep gates nothing

**Status of analysis at time of amendment:** none on the real archive. No code changes.
- **Found by:** the §6.8.7 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), clause by clause against the code, finding W1.
- **Verification:** I read the legacy sweep (`controls/runners/power_sweep.py`) and the lock-in gate. The gate has ignored the sweep's verdict, with a WARNING, since 2026-09-25 (`controls/runners/` chunk 2, K2), and reads §6.8.3, §9.1 and §9.2 from the event-set verdict.
- **Decided:** by the owner on 2026-10-07.

**Sections affected:**
- `pre_registration.md` §6.8.7 (the code-constant disposition paragraph).
- **No cascade into `proposal_v2.tex`:** its sweep paragraph records the retired anchor's erratum and names no gate at the retired magnitudes.
- `proposal_study2.tex` is not affected; this is Study 1.

**W1 — §6.8.7 named a gate that nothing reads and that could not pass.** The paragraph read: `DEFAULT_TARGET_MAGNITUDE = 0.5` "is relabelled a **pipeline-functionality gate**", and prior diagnostics at the retired values "remain valid as pipeline-functionality measurements".
- **It cannot show a pipeline works.** The legacy sweep runs Test A on the whole-window m = 1 echo, not the τ_s = 3 feature. At its defaults (T = 900, L = 5, 20 + 20 windows, N = 5), its power at ρ = 0.5 is 0.03–0.10 at every c. That is near α (`docs/controls_runners_review_2026-09-24.md`, chunk 1, C1, measured 2026-09-24 on two seeds and re-measured on a third).
- **Nothing reads it.** Since K2 the lock-in gate does not read the sweep's verdict.
- **How it survived.** C1 corrected the code's docstring and K2 the gate, and neither reached the binding sentence.

**Decision:**
- The paragraph says the 0.5 magnitude gates nothing, and that all three disposed constants belong to the legacy sweep, whose verdict the lock-in gate does not read.
- No separate pipeline-functionality gate is registered: §6.8.3's own gate, power ≥ 0.80 at ρ_w on the event-set engine, fails a pipeline that does not detect.
- The prior diagnostics at the retired values are measurements of the retired whole-window pipeline at their stated magnitudes.

**Chosen over:**
- registering a working gate on the τ_s = 3 feature (for example the event-set engine at a saturating magnitude), which would need a measurement and a new lock-in rule while §6.8.3 already covers the failure;
- annotating the sentence and leaving it.

**In the same commit, adding nothing to the protocol:**
- The legacy sweep's result fields and one comment said its flags "gate" outcomes. They have gated nothing since 2026-09-25, and now say so (E5).
- §6.8.7's ρ\* reading rule and §9.2(d)'s endpoint powers with Wilson CIs are registered (`s1-rho-star-reading`, `s1-bracket-endpoint-power-ci`; W2, W3). Each was built and tested, and neither had an entry.
- §6.8.7 is reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes, and no dated diagnostics entry records the legacy sweep as a pipeline-functionality gate. The C1 measurement this rests on is in the review record, not a diagnostics file.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07.

## 2026-10-07 (third entry) — Test D compares §7.1's p-value bands, and its duration changes keep the window's centre

**Status of analysis at time of amendment:** none on the real archive. Test D has never run on real data, and nothing calls it in production.
- **Found by:** the §6.4 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), clause by clause against `supervised/test_d.py`, findings D1 and D2.
- **Verification:** I read Test D and `Window.with_duration_scale`, and measured the two readings of D1 (`docs/phase3_diagnostics.md` 2026-10-07).
- **Decided:** by the owner on 2026-10-07.

**Sections affected:**
- `pre_registration.md` §6.4 (the duration list and the window-robustness criterion) and Appendix A (the "Test D duration perturbations" row).
- **Cascade into `proposal_v2.tex`:** §5.1, the Test D item of its Phase 3 paragraph, which states the same verdict rule and perturbation set. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**D1 — "the same decision zone" read the effect size, or did not.** §6.4 called the result robust "if the p-value remains in the same decision zone (§7.1) under all 12 perturbations". §7.1's zones also read the effect size: clean rejection needs p < 0.005 and an effect above the §9.2 threshold, and p ≥ 0.20 splits on the effect's bootstrap CI. Test D compared p bands under the zone names, and its docstring called the effect size deferred until §9.2 was calibrated, "the same simplification Test A makes". Test A makes no zone.
- **Measured.** At T = 900 the §9.2 threshold, 2.59×10⁻⁴, sits on Test A's p = 0.005 cut, 2.46×10⁻⁴. The threshold is the median effect at the 80%-power point, which lands near the null's 99.4th percentile. At ρ_w the two readings disagree on 1.5% of replicates.
- **At the shortened windows** (×0.5, ×0.75) the p cut rises above the threshold, and the readings are identical.
- **At the lengthened windows** (×1.25, ×1.5) the p cut falls to 1.97×10⁻⁴ and 1.64×10⁻⁴. The threshold, calibrated at 900 s, stays put. There the full zone flags about 14% of uniform effects at ρ_w as fragile, with no window sensitivity behind it.

**Decision (D1):** Test D compares §7.1's p-value bands: p < 0.005, 0.005 ≤ p < 0.05, 0.05 ≤ p < 0.20, p ≥ 0.20. The effect-size conjunct and the CI split are read on the unperturbed Test A in §7.2. Test D reads the combination rule's cut-offs rather than its own literals.

**Chosen over (D1):**
- the full §7.1 zones at the one T = 900 threshold;
- the full zones with §9.2 calibrated at each perturbed length, which needs four more threshold batches at production geometry and an event bootstrap at each perturbation.

**D2 — the duration changes named no anchor.** §5.3 centres every window on the registered midpoint. Test D's duration change kept the window's start, so each also moved the centre by (scale − 1)·T/2: at T = 900, −225, −112.5, +112.5 and +225 s. A start shift is something §6.4 tests on its own.

**Decision (D2):** each duration change keeps the window's centre. The perturbed window of T′ seconds starts ⌊T/2⌋ − ⌊T′/2⌋ seconds after the unperturbed one, so a window of odd length has its extra second after the centre.

**Chosen over (D2):** keeping the start, and stating that each duration change also shifts the centre.

**In the same commit, adding nothing further to the protocol:**
- Test D's result fields and labels name bands, not zones.
- `Window.with_duration_scale` takes an anchor, defaulting to the start it always kept.
- Test D is registered (`s1-test-d-window-robustness`); it had no entry.
- §6.4 is reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-10-07 — **basis**. It measures D1's two readings.
- `docs/phase3_diagnostics.md` 2026-05-09 — **unaffected**. Its Test D chunk built the perturbation set and the zone helper; its synthetic tests, re-run here, pass under the bands and the centred durations.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07.

## 2026-10-07 (fourth entry) — §6.5 states D4's reasons for removing Test E, which a stopped cascade had left out

**Status of analysis at time of amendment:** none on the real archive. No code changes.
- **Found by:** the §6.5 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), reading §6.5 against the proposal it cites.
- **Verification:** the proposal's §5.2 note on the experimenter-selection disparity, and decision D4 of the 2026-08-16 second entry, whose "Sections affected" names `pre_registration.md` §5.1, §7.4, §7.8 and §12.1 but not §6.5.
- **Decided:** by the owner on 2026-10-07.

**Sections affected:**
- `pre_registration.md` §6.5.
- **No cascade into `proposal_v2.tex`:** it already carries D4's reasons, in §2.2 and §5.2. This entry brings the pre-registration to them.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** §6.5 gave two reasons for removing Test E, and D4 had retracted both:
- **"Most parsimoniously read as a first-mover selection-order effect."** D4 found the disparity is not established on the statistic that bears on it. May and Spottiswoode's Z of 3.29 tests both groups against the null; the test of equal per-event effect gives z = 1.66, two-sided p = 0.097. D4 records the selection-order reading as a hypothesis and does not assert it, since it presupposes the effect under test.
- **"Any salience/order ranking would import a mechanism assumption inconsistent with this study's mechanism-agnosticism."** D4 called this "not a bar this project holds": Study 2 is a frozen salience-ranked design. The honest reason is that adding a ranking axis after the fact is a new researcher degree of freedom.

The pre-registration wins where it and the proposal conflict, so the binding text was stating the reasons the project had withdrawn.

**Decision:** §6.5 states D4's reasons. The removal, and "no experimenter-conditioned statistic is computed", are unchanged.

**Chosen over:** leaving §6.5's reasons with a note pointing to D4.

**In the same commit, adding nothing to the protocol:**
- The `gcpsig.supervised` package docstring, which repeated the retracted reasons, now gives D4's.
- A test now pins §6.5's negative commitment: Test E's module and export are gone, and the event record carries no field naming who selected an event (`s1-test-e-removed`). Neither fact had a test.
- §6.5 is reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes, and no dated diagnostics entry bears on the rationale.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07.

## 2026-10-07 (fifth entry) — §7.1 reads each test's effect measure against its own null value

**Status of analysis at time of amendment:** none on the real archive. No verdict changes.
- **Found by:** the §7.1 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), reading §7.1's p ≥ 0.20 split against §6.3 and §7.2.
- **Verification:** `supervised/combination.py` (`zone_of`, which takes the CI as a boolean), `supervised/test_c.py` (its AUC interval and `chance_consistent`), and the §6.9.5 bootstrap convention.
- **Decided:** by the owner on 2026-10-07.

**Sections affected:**
- `pre_registration.md` §7.1 (the clean-null and tension rows and the paragraph after them), and a dated note in §6.9.5's bootstrap convention, which quotes those rows.
- **Cascade into `proposal_v2.tex`:** §7.3, the same two rows and the sentences after them. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** §7.1 split p ≥ 0.20 on whether "the effect-size 95% bootstrap CI contains zero".
- **For the MMD² tests that reads correctly.** Tests A and B and Phase 5's joint-RBF have a null value of 0.
- **For Test C it does not.** §7.2 zones Test C on AUC, whose null value is 0.5. §6.3 already defines Test C's chance level as "95% CI of AUC contains 0.5", and Test C reports that interval (a per-fold t-interval) and the check (`chance_consistent`).
- **The consequence.** Read literally, an AUC interval near 0.5 never contains zero, so Test C's clean null was unreachable and every Test C null at p ≥ 0.20 would report as the power/estimation-tension cell. The §7.2 verdict was unaffected, since class Z takes the indeterminate and clean-null zones alike; the report would have misled.

**Decision:** the split reads each test's effect measure against its own null value:
- for an MMD², the event bootstrap of the §6.9.5 convention, against 0;
- for Test C, the AUC interval §6.3 reports, against 0.5.

**Chosen over:**
- an event bootstrap of AUC − 0.5 for Test C, which re-runs the nested 5 × 5 CV at every replicate;
- leaving "contains zero" for every test.

**In the same commit, adding nothing to the protocol:**
- `zone_of`'s CI argument is renamed `effect_ci_excludes_null`, and documents each test's interval and null value.
- The §7.1 interval for the MMD² tests, and the comparison of each effect against its §9.2 threshold, are registered as absent (`s1-zone-effect-inputs`). Neither is built, and neither had an entry.
- §6.9.5's note that Test D returned a clean null without a CI is annotated: Test D compares p bands by design since the third entry.
- `test_c.py`'s docstring said its features were φ-weighted and whole-window. They are the raw §5.1 sub-path features.
- §7.1 is reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes; no dated diagnostics entry reads a §7.1 zone at p ≥ 0.20.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07.

## 2026-10-07 (sixth entry) — §7.8-C1's per-event distribution is read descriptively, with no heteroscedasticity flag

**Status of analysis at time of amendment:** none on the real archive. No code changes.
- **Found by:** the §7.8 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), reading C1 against §8 and against §7.8's own supplementary list.
- **Verification:** §8's fixed robustness set, which lists depth, window, kernel, out-of-bound and active-egg-count robustness; nothing in `src/` builds a per-event distribution or a heteroscedasticity flag.
- **Decided:** by the owner on 2026-10-07.

**Sections affected:**
- `pre_registration.md` §7.8: item C1's mitigation, and the event-origin supplementary's cross-reference.
- **No cascade into `proposal_v2.tex`:** it states neither C1's flag nor either cross-reference.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** C1 read: "the per-event ranked effect-size distribution is reported (§8); a rejection driven by a handful of events with near-zero median effect is flagged as heteroscedastic and interpreted accordingly". It had three problems:
- **The cross-reference is wrong.** §8 holds no per-event distribution. It lives only in §7.8's supplementary list, declared exploratory, descriptive and gating nothing. The event-origin stratification cited §8 the same way, and §8 holds no such stratification either.
- **The flag has no criterion.** "Flagged" reads as a classification on a primary result, but "a handful" and "near-zero" have no numbers. Nothing could compute the flag without choosing a criterion after seeing the data.
- **Nothing builds or registers it.**

A7 already discloses that an effect carried by a minority of events is harder to detect, and §6.8.6's leave-out profile reports per-subset effect sizes for a detected effect.

**Decision:**
- C1's mitigation is the per-event ranked effect-size figure in §7.8's supplementary list, read descriptively. A rejection it shows to be carried by a few events is read as such, and that reading is labelled exploratory.
- No flag is computed.
- Both cross-references now point to the supplementary list rather than §8.

**Chosen over:**
- pre-registering a flag criterion, which needs a measurement before lock and would become a reported label;
- moving the per-event distribution and the event-origin stratification into §8's fixed set.

**In the same commit, adding nothing to the protocol:**
- `supervised/lag_structure.py` called the lag reading's resolution "two-sided 95%" for both quantities. Since the 2026-10-01 sixth entry, γ̂₁'s gate is one-sided at 2.5% and the contrast's two-sided at 5%; the code always read them that way.
- Four §7.8 commitments with no entry are registered:
  - the anchor quarantine, D3, built and CI-tested;
  - the goal-oriented reporting consequence, D4, a write-up obligation;
  - the five supplementary analyses, none built;
  - the τ_s = 15 rung's per-level reading, A6, owed with the Phase-3 run.
- §7.8 is reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07.

## 2026-10-08 — §11's seed rule is scoped to the pipeline, and the GPW raster is registered under the name it is frozen under

**Status of analysis at time of amendment:** none on the real archive. No code changes.
- **Found by:** the §11 reconciliation (`docs/commitment_registry.yaml`, `coverage.section_scope`), against the code and the auxiliary-data tree.
- **Verification:**
  - every seed in `src/gcpsig` outside Study 2;
  - the raster on disk, whose SHA-256 is `c5cfb61d…5ec96` and matches the provenance record's pin;
  - `scripts/verify_gpw_raster.py`, which exits 0 on it.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §11 (the seed bullet, and the auxiliary-data table and build-status line), §6.9.2 (the auxiliary-data paragraph) and Appendix A (the "Population raster" row).
- **No cascade into `proposal_v2.tex`:** it names neither the seed rule nor the raster's file.
- `proposal_study2.tex` is not affected; this is Study 1.

**S1 — "all randomness flows through" `RNG_SEED`.** Everything the lock-in gate or a §7.4 outcome reads draws from `RNG_SEED`, and the gate audits the seed each verdict echoes. That audit is why a failing control cannot be re-run at another seed until it passes. Dated measurements carry their own fixed seeds:
- three verification runners in `src/` (2026091703, 2026091704 and 2026091805, each fixed "before any replicate");
- every measurement script, among them the 2026-10-07 Test D measurement's 2026100701.

They are fixed in code, committed and recorded with their results, so they reproduce. But "all randomness" was literally false of them.

**Decision (S1):** §11 scopes the rule to the pipeline. Every test, control and calibration whose result the lock-in gate or a §7.4 outcome reads draws from `RNG_SEED`. A dated measurement carries its own seed, fixed in code before any replicate and recorded with the result. CLAUDE.md's instruction says the same.

**Chosen over (S1):**
- re-deriving every measurement seed from `RNG_SEED`, under which no recorded measurement would reproduce bit for bit until re-run;
- leaving the wording and noting the exception only in the registry.

**S2 — the GPW raster's registered name.** §11's table, its build-status line, §6.9.2 and Appendix A named `data/auxiliary/gpw_v4_2015_count_2pt5min.tif`, and the status line called it "frozen". No file carries that name. The frozen download sits under SEDAC's own name, `gpw_v4_population_count_adjusted_to_2015_unwpp_country_totals_rev11_2015_2pt5_min.tif`, and its hash matches the pin. The 2026-06-15 amendment had said "captured at lock-in into" the short path, and no capture step existed. Nothing reads the raster yet; §6.9.2 is unbuilt.

**Decision (S2):** the raster is registered under the name it is frozen under, and nothing is renamed at lock-in.

**Chosen over (S2):** keeping the short path as the lock-in capture target and correcting only §11's status line.

**In the same commit, adding nothing to the protocol:**
- Three §11 commitments with no entry are registered: the seed rule (built, and audited by the gate), the release and single-command reproduction (lock-time), and the auxiliary-data freeze (the raster done, the rest archive-gated).
- §11 is reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes, and no recorded measurement's seed moves.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (second entry) — the 2026-06-24 retirement of the signature-kernel matrix is carried through: the lagged supplementary lags M_b

**Status of analysis at time of amendment:** none on the real archive. No code changes.
- **Found by:** the §12 / §12.1 reconciliation, while checking that the multiple-comparison ledger names every analysis the protocol labels exploratory.
- **Verification:** the 2026-06-24 amendment, and the current §6.7. In `src/`, nothing calls `Window.per_egg_paths()` or `network.matrix.build_kernel_matrices()`.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §5.1 (the per-egg objects), §6.9.7 (the scope-boundary cross-reference), §7.4 Outcome 8, §7.8 (A1 and the lagged supplementary) and §12 (the exploratory list).
- **Cascade into `proposal_v2.tex`:** §5.1, the per-egg item of its path construction, and §7.6, the simultaneity limit. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** The 2026-06-24 amendment did two things:
- it retired the pairwise signature-kernel matrix as Phase 5's object, because its spectrum is pegged (λ_max ≈ N and PR ≈ 1 in every window, null or not);
- it retired the raw-K⁽ⁿ⁾ level decomposition, keeping D⁽²⁾ as Outcome 8's order locus.

Its cascade stopped short in five places that still described the retired objects:
- §5.1 kept per-egg paths, whose pairwise signature kernels "serve the §6.7 exploratory level decomposition and the §7.8 lagged-kernel supplementary" (carried forward by the 2026-08-16 input erratum).
- §7.4 Outcome 8 said "the §6.7 exploratory level decomposition characterises its order".
- §7.8-A1 named "Phase 5's pairwise signature kernels".
- §7.8's lagged supplementary recomputed "Phase 5 pairwise signature kernels" at lags and compared "its three statistics", which the pegged spectrum makes uninformative.
- §6.9.7 attributed the lagged supplementary to §6.7.

The 2026-10-07 §7.8 reconciliation checked A1 and the supplementary and did not catch this; this entry closes that miss. Separately, §12's list of the document's exploratory content omitted the 1/IPR diagnostic, which §12.1's ledger already names.

**Decision:** the 2026-06-24 decision is carried through:
- **The lagged supplementary lags M_b.** At each lag the cross-correlation of an egg pair's per-second z-increments is taken with one egg shifted; the per-pair maximum over the lags forms the matrix whose three summaries are compared.
- **The rest is renamed to match.** A1 names M_b, Outcome 8's order is D⁽²⁾'s, and §5.1 keeps one per-egg object for Phase 5.
- **§12 lists 1/IPR.**

**Chosen over:**
- keeping the supplementary on signature kernels, whose summaries the 2026-06-24 measurement found pegged;
- dropping the supplementary, which would leave A1's mitigation to the multi-window sweep alone.

**In the same commit, adding nothing further to the protocol:**
- The §7.8 supplementaries' registry entry describes the lagged-correlation form.
- §12 and §12.1 are registered and reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. The lagged supplementary was never built, and no recorded measurement uses per-egg signature kernels as Phase 5's object since 2026-06-24.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (third entry) — §13 describes the amendment format the log uses, and gates its status and post-lock fields

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the §13 / Lock-in clause reconciliation, counting the fields of the log's 121 entries against §13's prescribed format.
- **Verification:**
  - the field counts: "Sections affected" 119, "Status of analysis" 117, separate original/amended text about 12, "Reason" 35;
  - `gcpsig.audit.amendments`, which checked the cascade fields and not the status;
  - the Lock-in clause.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §13 (the format).
- Four 2026-08 entries of this log each gain the status field they lacked.
- **No cascade into `proposal_v2.tex`:** it does not state the amendment format.
- `proposal_study2.tex` is not affected.

**The finding.**
- **§13's format was not the log's.** §13 prescribed "Section affected / Original text / Amended text / Reason / Status of analysis" in a fixed block. The log had grown a richer format, whose cascade fields the CI gates check; most entries quote the original inline ("this read …") rather than in a field.
- **The status was unchecked.** Four entries, 2026-08-21 (three) and 2026-08-22, lacked the status of analysis that §13 requires, and nothing checked it.
- **The post-lock field was missing.** The Lock-in clause requires every post-lock amendment to describe "what the unamended protocol would have produced". §13's format omitted it, and no gate checked it.

**Decision:**
- §13 describes the format the log uses: sections affected with the proposal cascade, status of analysis, the original text quoted, the change, the reason, who decided, measurements affected, and after lock-in what the unamended protocol would have produced.
- The status field is CI-gated on every entry, and the four entries gain it. Three were Study 1 with no real data; the Study-2 entry had read the GDELT salience series and no RNG data.
- The post-lock field is CI-gated on entries dated after the lock date, read from the pre-registration's own header, which reads "_to be filled at submission_" until lock. The gate therefore switches on at lock with nothing else to set.

**Chosen over:**
- converting every entry to separate Original / Amended / Reason fields;
- describing the format without gating it.

**In the same commit, adding nothing further to the protocol:**
- `gcpsig.audit.amendments` gains `check_status`, `check_post_lock` and `lock_date`, called by `check_all`; five reverts are each killed.
- Three commitments are registered: the format gate (built), the non-retroactive reporting rule (a write-up obligation), and the post-lock freeze of Appendix A, §7 and §4's splits (lock-time).
- §13 and the Lock-in clause are reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (fourth entry) — §8's active-egg-count strata are half-open, and events under 4 eggs are counted

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the §8 reconciliation, reading the strata's edges.
- **Verification:** nothing in `src/` builds the stratification, and no registry entry recorded it.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §8 (the active-egg-count item).
- **Cascade into `proposal_v2.tex` §9** (the fixed robustness set's network-size item) **and §4** (the roster paragraph, which restates the strata), rebuilt in the same commit. The §4 restatement was found by searching the rebuilt PDF for the old edges.
- `proposal_study2.tex` is not affected.

**The finding.**
- **Overlapping edges.** §8 read "4-15 eggs, 15-40 eggs, 40+ eggs", so a window with exactly 15 or 40 active eggs fell in two strata.
- **A gap below.** A window with fewer than 4 active eggs fell in none. The protocol sets no minimum egg count for the primary analysis, and the network began at 4 nodes in 1998, so early or degraded windows can have fewer.
- **Unregistered.** Nothing built the stratification, and no registry entry recorded it.

**Decision:**
- The strata are [4, 15), [15, 40) and 40 or more, cut on the event window's active-egg count.
- Each event is read against its own matched baselines, as `pre_registration.md` §6.9.5 reads its strata.
- Events with fewer than 4 active eggs enter no stratum, and their count is reported.

**Chosen over:**
- a fourth stratum for 1–3 active eggs;
- upper-inclusive edges (4–15, 16–40, 41 or more).

**In the same commit, adding nothing further to the protocol:**
- The stratification is registered as `s1-active-egg-count-sensitivity` (absent, since the Phase-3 run is post-lock).
- **A citation corrected in three places.** `s1-out-of-bound-sensitivity` cited the fixed robustness set as `proposal_v2.tex` §8, which is the decision tree. The set has been §9 since it was written on 2026-08-16.
  - The same citation is corrected in `Window.without_out_of_bound`'s docstring and in `docs/phase2_diagnostics.md` 2026-08-25 (second entry).
  - The registry test that uses the entry as its oracle now reads §9.
- §8 is reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase2_diagnostics.md` 2026-08-25 (second entry) — **unaffected**. Its finding F9 stands; only its section citation is corrected.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (fifth entry) — §9.4's power gate is re-checked under the Bonferroni fallback and its joint false-positive rate gets a count; §9.3's retired code is removed

**Status of analysis at time of amendment:** none on the real archive. §9.4 has not run, and its battery is mostly unbuilt.
- **Found by:** the §9.3 / §9.4 reconciliation.
- **Verification:**
  - §9.4, §7.7, §10 and Appendix A, read together;
  - `gcpsig.anomaly.enrichment` and every caller of its top-500 API, traced through `src/`, `tests/` and `scripts/`;
  - the git history of the one script that read the API's constants.
- **Decided:** by the owner on 2026-10-08, three decisions; a fourth change carries an earlier decision through.

**Sections affected:**
- `pre_registration.md`:
  - §9.4: the power re-check, the resample count, the trigger, and the §6.9.4 bullet;
  - §7.7: the fallback's trigger;
  - §10: the two battery rows;
  - Appendix A: the "Battery power target" and "Joint false-positive target" rows;
  - §9.3: a sentence recording the code's removal.
- `proposal_study2.tex` is not affected. Study 2's enrichment α is pinned to Phase 4's in code, and only that pin's constant name changes.
- **Cascade into `proposal_v2.tex` §5.3** (the alternative-mechanism battery's calibration item), rebuilt in the same commit.

**The findings.**
1. **The power gate ignored the fallback.**
   - §9.4 gates each primary battery test at ≥ 80% power at α = 0.05.
   - If the joint false-positive rate exceeds 0.10, §7.7's fallback runs the attribution rules at α/4 = 0.0125, or α/5 = 0.010 for a base Outcome 8.
   - §9.4 then re-estimated only the joint rate, never the power. So a test certified at 80% at 0.05 could fall well short at the α it actually ran at, and still count as a powered coordinate.
2. **The joint rate had no count, and two wordings.**
   - §9.4 measured it "over many resamples", and no count was fixed anywhere.
   - §9.4 adopted the fallback "if exceeded", while §7.7 said "materially exceeds".
   - The count decides how finely 0.10 is resolved: the binomial SE at a true 0.10 is 0.0095 at 1,000 resamples and 0.0067 at 2,000.
3. **§9.3's code survived its retirement.**
   - Amendment 2026-09-25 (fifth entry) replaced §6.6's top-500 count with the event-aggregated test and retired §9.3's block bootstrap with it. The block-length runner and §9.3's registry entry were removed then.
   - `gcpsig.anomaly.enrichment` kept exporting the top-500 API: the block-bootstrap verdict, the 23-hour descriptive-only rule, and a reader for a `registered.yaml` key that is never written.
   - The module said this code would stay "until its callers (the §6.8 item 5 control and the lock-in aggregator) are re-wired". Both had moved to the aggregate test, and nothing in `src/` called it.
4. **A cascade stopped one section short.** Amendment 2026-09-02 added a whole-egg-outage arm to §6.9.4's injection, both arms to clear the gate, and said so of §9.4's injection. §9.4's §6.9.4 bullet was never updated.

**Decisions:**
1. **The power gate is re-checked under the fallback.** If the fallback is adopted, each primary test's power is re-measured at α/5 = 0.010, the strictest per-test α the fallback applies (for §6.9.9, its self-contained validation). A test below 80% there is demoted under §10, like one failing at 0.05. Chosen over reporting the fallback power while leaving the gate at 0.05, and over leaving it as written.
2. **At least 2,000 resamples, and the point estimate is the trigger.** The joint rate is measured over at least 2,000 synthetic-null resamples, and the fallback is adopted when the measured rate exceeds 0.10. "Materially" leaves §7.7, since it would let a battery measured above the target escape the fallback. Chosen over a one-sided binomial lower bound above 0.10, and over deferring the count to the §9 run.
3. **The retired code is removed.**
   - What goes: the top-500 selection and observation, the block-bootstrap verdict and its constants, and their tests; `EventWindow` and `from_event_registry` stay.
   - Study 2's α pin now reads Phase 4's live `AGGREGATE_P_THRESHOLD`, at the same 0.01.
   - The script behind the superseded 2026-09-19 measurement now pins the three constants it read, at the values it ran with (0.01, a bar of 10 and k = 500), so that measurement stays re-derivable.
   - A new test pins the absence of the 17 retired names and of any reader of the block-length key.
   - Chosen over keeping the code guarded against new callers.

**Following without a new decision:**
- **The order of the steps.** A test demoted by the re-check leaves the attribution rules, so the joint rate is re-estimated on the tests that remain, and the adopted scheme, the surviving tests and their joint rate are locked together. Re-checking at α/5 throughout stays conservative even where a demotion lowers the divisor.
- **The §6.9.4 bullet.** It now names both arms, carrying amendment 2026-09-02 through.

**In the same commit, adding nothing further to the protocol:**
- `s1-topk-enrichment-retired` (built) and `s1-battery-power-calibration` (absent) are registered.
- `s1-battery-joint-fp-fallback` is restated.
- The Phase-4 entry's "should gain no new callers" now records the removal.
- The power-checks on the new tests:
  - restoring a retired name fails the absence test;
  - re-exporting one from the package fails it;
  - re-adding a block-length reader fails it.
- **A seam kept.** The adapter test that fed the removed top-500 observation now feeds `aggregate_event_arms`. It asserts that the events touching 1 January leave the headline whole, and it fails when the arms drop windows one at a time.
- §9.3 and §9.4 are reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-19 — **superseded**. It was superseded by amendment 2026-09-25 (fifth entry), and stays so. Its script now pins the three constants it imported, at the values it ran with, so its output is unchanged.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.


## 2026-10-08 (sixth entry) — §4.1, §4.2 and §4.4: four events' windows repaired or excluded, the 30% rule and out-of-support values defined, leap seconds dropped, the bulk route and the HTML registry named

**Status of analysis at time of amendment:** none on the real archive, whose host has returned 404 since 2026-05-06. Everything measured here reads the GCP Hypothesis Registry, which is public metadata: the snapshot of 2026-09-26, whose sha256 `ee5479c1…` matches the one recorded that day.
- **Found by:** the §4.1 / §4.2 / §4.4 reconciliation. Seven earlier review filings had recorded these questions as open: `s1-unspecified-event-exclusion`, `s1-high-null-event-exclusion`, `s1-trial-sum-support-bound`, `s1-leap-second-representation`, `s1-archive-acquisition-endpoint`, `s1-registry-representation-independence` and `s1-hedged-include-verdict`.
- **Verification:**
  - the snapshot parsed through the production parser and override table, counted by feature on the main set;
  - the six irregular raw rows read directly;
  - the download, parse and clean code.
- **Decided:** by the owner on 2026-10-08, six decisions, asked in two rounds.

**Sections affected:**
- `pre_registration.md`:
  - §4.1: the source, the stream disclosure, leap seconds, and the registry;
  - §4.2: out-of-support values, the 30% rule's denominator and stratum, the unspecified-event rule, and the two rules' scope;
  - §5.2: the override table may rewrite a parsed window its own row contradicts.
- `proposal_study2.tex` is not affected.
- **Cascade into `proposal_v2.tex` §4** (the data source and the exclusion rules) **and §5.1** (the acquisition step and the event-window licence), rebuilt in the same commit.

**The findings.**
1. **Four accepted main-set events had wrong or missing windows.** §4.2's unspecified-event rule had no operational reading. On the snapshot, no main-set event has a blank recipe, but four accepted ones do not state their windows in Begin/End form:
   - #72 (Johrei Ceremonies) gives a date list, which the parser cannot read. The 2026-05 record called it rejected, but the snapshot says Yes.
   - #392 (Troy Davis Execution) has a window ending before it starts.
   - Both were silently absent from every event set.
   - #223 and #274 parsed as single windows of 42 and 6 days, while their Recipe cells register 14 one-hour windows on 7 Saturdays and seven 40-minute windows. §5.2 let the override table repair parse failures only, never rewrite a parsed window.
2. **The 30% rule had no denominator.** It was unbuilt, and neither the denominator nor what the excluded stratum reports was stated.
3. **A corrupt byte could move the composite.** Trial sums outside the Binomial(200, ½) support were accepted, and §4.2 did not address them. One cell of 20,000 moved a composite from Z = 1.51 to 38.47.
4. **Leap seconds aborted the archive.** The parser rejects both forms a UTC leap second might take, and the first in the span (1998-12-31) aborted every later year of a cleaning run.
5. **§4.1 named the wrong route.** It named `extract.html`, while the code has always used GCP's bulk daily files. No amendment recorded the switch, and the two need not carry the same bytes.
6. **No registry representation was named.** §4.1 named none, the code reads two, and no snapshot was pinned.

**Decisions:**
1. **#72, #223 and #274 are transcribed from their own row text.**
   - #72 becomes five 1-hour windows on 1, 2, 4, 8 and 13 April 2001; #223 becomes 14 windows; #274 becomes 7.
   - #223's and #274's schedules reproduce their rows' Begin and End exactly.
   - #392 is excluded under §4.2, since only outside facts could resolve it.
   - The unspecified-event rule now excludes an event with no well-ordered window after repair, or a blank or non-answer recipe, and its count and IDs are reported.
   - Chosen over excluding all four, and over also repairing #392 from the execution's time.
2. **The 30% rule counts delivering eggs.** The null fraction is over (second × delivering egg) cells, 1 − `Window.coverage`. The stratum reports count, IDs and Test A against its own baselines. Chosen over the roster denominator, which would filter whole-egg silence out of the event set §6.9.4 reads, and over reporting a count only.
3. **Out-of-support values are nulled and counted per egg and day.** Retention stays for in-range values. Chosen over refusing the day, and over retaining them.
4. **Leap seconds are dropped and counted, decided now.** In either form, and only on the five leap-second dates. Chosen over keeping a 61st second, and over waiting for the archive.
5. **§4.1 names the bulk daily files.** The out-of-bound count over the span is reported, and a zero is reported as the retention rule and the §8 arm having had nothing to act on. Chosen over naming the route with no disclosure, and over keeping `extract.html`.
6. **The HTML page is the registry, its snapshot pinned by sha256 at lock-in.** The text route is a fallback that must reproduce it. Chosen over using either representation when the two agree, and over leaving it open.

**Following without a new decision:**
- **Scope.** The 30% rule and the unspecified-event rule govern the formal analysis (Phases 3–5); the §11 reproduction follows GCP's own procedure (§1.3).
- **The hedged `Yes?` is moot.** The snapshot's only one is #17, on the tuning set, where no formal analysis reads the Include column.
- **§4.4's claim holds.** 448 of the snapshot's 509 events lie on the main set after the repairs.

**Disclosed, not decided here.** §5.3 centres every Test-A window on "the registered event window's midpoint" and does not say what that is for an event with several windows. The repairs add #223 and #274 to the events that have several. That question belongs to §5.3's reconciliation.

**In the same commit, adding nothing further to the protocol:**
- **The rewrite outcome.**
  - `apply_window_overrides` gains a fourth outcome, a rewrite. It is opt-in per entry through `replaces_parsed_windows`, must declare the windows the row parsed to, may change nothing else, and raises if the row no longer parses to them. K1's case, a repair against a parsed row, is still skipped.
  - The override schema goes to 3, since 2 is the registry document's.
- **The nulling and the leap seconds.** `clean` nulls out-of-support values before flagging out-of-bound ones and records `out_of_support`; `parse` drops leap seconds, recorded as `leap_seconds_dropped`.
- **Power checks.** Nine reverts are each caught: the nulling and its sidecar call; the leap label, the POSIX repeat, the leap-date restriction and the drop; the rewrite path and both of its guards.
- **Parity.** The Phase-1 spec's sidecar example and the synthetic writer gain the two new keys, which existing gates require.
- **Two records corrected.** The 2026-05 records that call #72 rejected now carry correction notes.
- §4.1, §4.2 and §4.4 are reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase1_diagnostics.md` 2026-05-05 — **superseded**. Its table of parse failures records #72 as rejected, which the snapshot contradicts; corrected inline.
- `docs/phase1_diagnostics.md` 2026-05-06 — **superseded**. Its 509-accepted-plus-3-rejected-failures count no longer describes the registry: #72 is accepted and repaired, and #392 now fails. Corrected inline.
- `docs/phase4_diagnostics.md` 2026-09-26 (second entry) — **re-measured**. The main set holds 448 events after the repairs (445 not rejected), against the 447 it recorded. Its three rejected events are unchanged.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-20 — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-23 — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-25 — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-25 (second entry) — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-26 (third entry) — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-06 — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-07 — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-07 (second entry) — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-07 (third entry) — **unmeasured**. It read an event calendar built from the registry before these repairs; not re-run.
- **Why they are unmeasured.** In each, #72 was absent, and #223 and #274 spanned 42 and 6 days instead of 14 and 7 short windows. That is one event added and two reshaped, out of about 445. The runs on the old calendar, including any in progress, were not touched, and none was re-run.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.


## 2026-10-08 (seventh entry) — §5.2 reads a bare time on the most recent date and rolls it past midnight; §5.3 centres a multi-window event on its median registered second

**Status of analysis at time of amendment:** none on the real archive. Measured on the 2026-09-26 registry snapshot, as the sixth entry was.
- **Found by:** the §5.2 / §5.3 reconciliation. Two earlier filings had recorded these as open: `s1-continuation-token-midnight-wrap` and `s1-t-window-midpoint-placement`.
- **Verification:**
  - every registry row re-resolved under each anchoring rule;
  - each of the 15 multi-window main-set events' windows measured against the span midpoint and against the median registered second.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §5.2 (reading multi-window rows) and §5.3 (events with several registered windows).
- `proposal_study2.tex` is not affected.
- **Cascade into `proposal_v2.tex` §5.1** (the event-window paragraph), rebuilt in the same commit.

**The findings.**
1. **Bare times took the first date, and misdated #96.**
   - The registry writes several windows as a datetime followed by further tokens. The parser gave every bare time the date of the cell's FIRST token.
   - #96 (Astrological Moments, accepted, main set) reads "2001-12-09 18:15:00 | 2001-12-14 00:06:00 | 04:35:00 | 05:03:00 | 09:10:00". So its windows 3–5 sat on 9 December, before its first window and five days early, with no error.
   - The filed question was whether a bare time that crosses midnight takes the next date. It said this could not be checked while the archive was down, but it is a question about registry rows, and the registry was reachable. No row on the snapshot crosses midnight.
2. **§5.3 had no reading for multi-window events.**
   - §5.3 centres every T-window on "the registered event window's midpoint", singular. 15 accepted main-set events have several registered windows.
   - The midpoint of the overall span would have centred 13 of the 15 outside every registered window. #223's, for example, falls on a Saturday evening between its two sessions.
   - Nothing implemented the placement.

**Decisions:**
1. **A bare time takes the date of the most recent dated token in its cell.**
   - If it would fall earlier than the token before it, it rolls forward to the first day on which it does not.
   - On the snapshot this changes #96 alone: its last three windows move to 14 December, in the row's own order.
   - Chosen over the same anchoring with a crossing raised as a parse error, and over keeping first-date anchoring and excluding #96.
2. **A multi-window event is centred on the window holding its median registered second.**
   - That is the window holding the ⌈S/2⌉-th of its S registered seconds, with windows in start order. It reduces to §5.3's rule for one window.
   - Centring is in whole seconds, as Test D's is. All 15 events are then centred on a registered window, and 13 lie wholly inside registered time; #82 and #263 have windows shorter than 900 s, the sub-duration case §5.3 already reports.
   - Chosen over the longest window (ties to the earliest), and over the span midpoint.

**In the same commit, adding nothing further to the protocol:**
- **The parser.** `_resolve_token_chain` anchors on the most recent dated token and rolls past midnight.
  - Tests pin #96's row verbatim, the I2 review shape (now a 20-minute window across midnight, where it was a −85,201 s one), a double crossing, and a backwards absolute datetime. The last is the one case that separates most-recent anchoring from rolling forward alone.
  - The I2 test keeps its guard for absolute datetimes that run backwards.
- **The placement.** `gcpsig.paths.window.centred_window_start` implements the placement. Its oracles are hand-computed: #223's seventh session, #351's sixth hour, weighting by length, order independence, and the floor convention.
- **Power checks.** Six reverts across the two rules are each caught. Two survived at first: one test was symmetric, and one fell where roll-forward alone already gave the right answer. A separating test was added for each.
- §5.2 and §5.3 are reconciled (`commitment_registry.yaml`).

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-20 — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-23 — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-25 — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-25 (second entry) — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-09-26 (third entry) — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-06 — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-07 — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-07 (second entry) — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- `docs/phase4_diagnostics.md` 2026-10-07 (third entry) — **unmeasured**. The calendar it read placed three of #96's windows five days early; not re-run.
- **Why they are unmeasured.** Each read a calendar built from the registry before this entry. In that calendar three of #96's five windows were dated 9 December 2001 instead of the 14th: one event of about 445. The runs, including any in progress, were not touched, and none was re-run.
- **The §5.3 rule disturbs no recorded measurement.** The calibrations place synthetic single-window events, and Phase 3 has not run.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (eighth entry) — §3.2 names the enrichment step as the one module that reaches the registry, and a guard pins its score field label-free

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the §3.2 / §3.3 / §3.4 reconciliation.
- **Verification:**
  - `tests/anomaly/test_blinding_boundary.py` against `src/gcpsig/anomaly/`;
  - the CI workflow's blinding step;
  - the lock-in gate's main-set audit.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §3.2 (its first bullet); `CLAUDE.md`'s two statements of the rule.
- **No cascade into `proposal_v2.tex`:** its §9 already scopes the guard to "modules implementing the Phase 4 scan", which is true as written.
- `proposal_study2.tex` is not affected.

**The finding.**
- §3.2's first bullet read "Modules under `src/gcpsig/anomaly/` (Phase 4) have no import path that reaches the event registry", and CLAUDE.md repeated it. Read literally, that is false of `enrichment.py`, which imports the registry by design.
- The second bullet admits labels at exactly that step. The CI test has always enforced the second reading: no other module reaches the registry, and `enrichment.py` is the only one that imports it.
- Separately, nothing pinned the second bullet's "anomaly scores are computed ... before event labels are merged" inside `enrichment.py`, because the import walk stops at the module boundary.

**Decision:** the first bullet names the one exception. Every module under `anomaly/` except the enrichment step has no import path to the registry, and the enrichment step is the only module that imports it. CLAUDE.md is corrected to match.

**Chosen over:**
- moving the unblinding step out of `anomaly/`;
- leaving the bullets as written.

**In the same commit, adding nothing further to the protocol:**
- **The new guard.**
  - `test_the_score_field_is_built_without_events` walks `build_aggregate_score_field`'s in-module closure, six definitions, which a positive control checks it reaches.
  - It refuses any event or registry name, and any `events` argument.
  - An `events` parameter and an `EventWindow` reference in a helper each fail it.
  - It carries the `blinding` marker, so CI's blinding step runs it.
- **A stale docstring.** The test file's docstring said "today the count is zero (no enrichment module yet)"; it now reads exactly one.
- **Two commitments registered.**
  - `s1-structural-blinding` (built).
  - `s1-main-set-after-registration` (absent). Its Phase-4 half is the lock-in gate's audit; Phases 3 and 5 have no runner whose verdict could be refused.
- §3.2, §3.3 and §3.4 are reconciled (`commitment_registry.yaml`).

**Measurements affected:** none. No construction changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (ninth entry) — §1.3 pre-registers the rules Phases 1 and 2 apply, and exempts only the reproduction of the published Z

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the §1.3 / §2 reconciliation, the last five commitment-bearing sections.
- **Verification:**
  - §1.3 read against §4.1–§4.2 and §5.1–§5.3;
  - each §2 hypothesis's binding checked against the code: Test A's B required and refused below B_PREREG, §2.2's upper-tail p-value, Test C's nested 5×5 L2 fit, Test B's max-statistic FWER, Phase 5's matrix MMD.
- **Decided:** by the owner on 2026-10-08.

**Sections affected:**
- `pre_registration.md` §1.3.
- **No cascade into `proposal_v2.tex`:** it does not state the scope of the pre-registration.
- `proposal_study2.tex` is not affected.

**The finding.**
- §1.3 said Phase 1 (acquisition and the Z = 7.31 reproduction) and Phase 2 (path construction) "are mechanical reproductions of published procedures and are not pre-registered". The document's own §4 and §5 contradict that.
- §4.1–§4.2 pre-register Phase 1's data rules, among them the out-of-bound retention, a stated departure from GCP, and the leap-second, out-of-range and registry rules of the sixth entry.
- §5.1–§5.3 pre-register Phase 2's construction: the sub-path expected-signature feature this project designed and amended on 2026-07-11 after a calibration failure.
- The one genuinely mechanical step is Phase 1's reproduction of GCP's published Z. It follows GCP's own procedure, as the §4.2 scope bullet of the sixth entry already says.

**Decision:** §1.3 pre-registers Phases 3–5, the Phase 6 controls, and the rules Phases 1 and 2 apply (§4.1–§4.2, §5.1–§5.3). Only the reproduction of the published Z falls outside the protocol, as the §11 integrity gate.

**Chosen over:**
- keeping the sentence with a caveat;
- leaving it as written.

**In the same commit, adding nothing further to the protocol:**
- **§2 reconciled with no finding.** Every hypothesis's statistic is the one its §6 section implements:
  - B is a required argument of Tests A and B, refused below 10,000 unless the run is labelled exploratory;
  - §2.2's "score higher" is the aggregate's upper-tail p-value;
  - Test C fits an L2-penalised logistic regression under nested 5×5 cross-validation.
- §2's "primary" and "secondary" labels carry no rule anywhere in the protocol, and §3.4 makes every §2 test confirmatory.
- §1.3 and §2–§2.3 are reconciled. With them every commitment-bearing section of the pre-registration is reconciled, and the E1 surface is zero (`commitment_registry.yaml`, `E1_SURFACE_CEILING`).

**Measurements affected:** none. No construction changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (tenth entry) — Study 2's unsupervised complement: one score set, the sweep's epoch strata, a stated α, an exact distance correlation, a named roster under Holm, and an honest null

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06, so no Translation-A result on real data exists. The GDELT L2 was read only for bin counts.
- **Found by:** the commitments lens of the `study2/gdelt/anomaly/` review round (opened `fc07058`), findings K1–K8. Every measurement was re-run before adoption.
- **Verification:** `docs/study2_translation_a_diagnostics.md` 2026-10-08.
- **Decided:** by the owner on 2026-10-08, six decisions in two rounds.

**Sections affected:**
- `proposal_study2.tex` §`sec:pipeline-unsupervised` (the scan, the enrichment, the strata, the distance-correlation sibling, α, the axes) and §`sec:future` (the null reading), with two new references (Huo & Székely 2016; Holm 1979). Rebuilt in the same commit.
- `proposal_v2.tex` is not affected.

**The findings and decisions:**
1. **K2, the composition.**
   - *Finding:* the text describes one salience-blind scan over every bin, then an enrichment per family over its defined bins. But the enrichment refused any scored bin outside the family's defined set, which forced one scan per family, and two universes differing by one bin gave different scores on every shared bin. The 10 % corpus holdout was never scored, against "every bin".
   - *Decision:* one scan over every RNG-scorable bin. Each axis's enrichment intersects with its defined bins and reports how many it dropped. The text states that the holdout fits the corpus and is not scored, as Study 1's Phase-4 scan does.
   - *Chosen over:* per-family scans; scoring the holdout by cross-fitting.
2. **K3, the two nulls.**
   - *Finding:* §`sec:future` promised to report "anomalous but not salience-tracking" and "no anomalous structure" distinctly. Nothing decides whether anomalous structure exists, and the no-anomaly null reads `not_associated`. At the 2026-09-19 power (0.11–0.18 at best), most salience-tracking effects would read the same.
   - *Decision:* the text says the complement cannot separate the two. `not_associated` means no association was detected, and it is reported as inconclusive with its measured power beside it.
   - *Chosen over:* defining a new "anomalous structure present" statistic.
3. **K5, the strata.**
   - *Finding:* the complement permuted within the 48 diurnal cells only. The sweep's strata have crossed roster epoch since 2026-08-07 (third entry, item 3), and that entry's cascade did not name §`sec:pipeline-unsupervised`. Under an epoch confound (signature SD ×1.15, so variance ×1.32, on 12 diurnal cells) the uncrossed null read 'associated' at 0.550 (α = 0.01), against 0.033 crossed. *(Corrected 2026-10-08, eleventh entry: this read "a mild epoch confound" and "the 48-cell null". At 48 cells the same model reads 0.567 against 0.017; at variance ×1.15 it reads 0.133 against 0.033.)*
   - *Decision:* the complement uses the sweep's strata, the 48 cells crossed with roster epoch, and carries the rule for strata too small to permute (excluded, with the excluded fraction reported).
   - *Chosen over:* keeping 48 cells and arguing against the measurement.
4. **K6, α.**
   - *Finding:* the text stated no α. The code's 0.01 was pinned by a test to Study 1's `AGGREGATE_P_THRESHOLD`, so a Study-1 amendment could have moved this frozen Study-2 cut. This corrects the fifth entry of today, which called `proposal_study2.tex` unaffected because that coupling lived only in code.
   - *Decision:* α = 0.01 is stated in §`sec:pipeline-unsupervised` as Study 2's own constant, chosen to match Study 1's Phase-4 enrichment gate, and the test now reads it from that section.
   - *Chosen over:* 0.05 to match the sweep; leaving it unstated.
5. **K7, the distance-correlation sibling.**
   - *Finding:* the O(n²) estimator was skipped above 4,000 scored bins, and every real family has about 341,000, so it ran for none of 20. Its null was capped at 2,000 draws.
   - *Decision:* compute the same V-statistic exactly in O(n log² n), since both inputs are one-dimensional, with its own null at the same B.
   - *Chosen over:* a stratified subsample; dropping the sibling.
6. **K8, the axes.**
   - *Finding:* §`sec:future` read the null across salience axes, but nothing named the axes or combined their verdicts.
   - *Decision:* the axes are the primary function of each axis the sweep sweeps (the six families' primaries, the content-novelty spoke, the market axis once built). A cross-axis claim is read under Holm at α, and "no association on any axis" requires every axis `not_associated`.
   - *Chosen over:* per-axis statements only; all 20 L2 series.

**Following without a new decision:**
- **K4, the B floor.** B ≥ 10,000, frozen as ledger item 8, is now enforced where the verdict is produced (`require_prereg_permutations`). A sub-floor run carries an `exploratory_reason` into the verdict. Below B = 99 the Phipson–Smyth floor had exceeded α, forcing `not_associated`.
- **K1, the registry.** The complement, ledger item 8 since 2026-08-07, is registered as `s2-r9a`–`s2-r9i`, and the registry's coverage line counts 16 ledger items.

**In the same commit, adding nothing further to the protocol:**
- `compute_enrichment_verdict` intersects, excludes strata too small to permute, enforces the B floor, and runs the exact sibling at the full B.
- `cross_axis_reading` and `COMPLEMENT_ROSTER` implement the reading across axes.
- `scan.py`'s holdout paragraph no longer quotes the §6.6 sentence that kept holdout windows in the ranked corpus. *(Corrected 2026-10-08, eleventh entry: this said the sentence "went with Study 1's top-k test". It was corrected as a misreading by amendment 2026-09-25, seventh entry; the scan never scored them.)*
- **Tests:**
  - the fast estimator against an independent O(n²) oracle on 40 random cases with ties;
  - the intersection against the verdict on the intersection computed directly;
  - the stratum exclusion, the B guard, and Holm's step-down by hand-computed thresholds;
  - α read from the binding text.
- **Power checks:** eleven reverts are each caught: the intersection, the exclusion, the B guard, three breaks of the merge, a re-capped sibling null, Holm weakened to Bonferroni, the "every axis" rule weakened to "any", α moved, and a roster axis dropped. *(Corrected 2026-10-08, eleventh entry: the re-capped null was capped at 9 draws, which the test's B = 199 caught. The real pre-fix cap of 2,000 draws, and the old 4,000-bin skip, both passed every test; two tests now catch them.)*

**Measurements affected:**
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 — **basis**. The measurements behind each decision.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage B) — **unaffected**. Its Spearman verdicts do not depend on anything changed here, and the exact distance correlation equals the O(n²) one it reported. *(Corrected 2026-10-08, eleventh entry: this said **re-run** on the strength of `test_arm.py` passing, but that test runs at 720 bins, 12 strata, d = 24, k = 30 and B = 499, not Stage B's 1,200 / 48 / 32 / 50 / 1,000, so the record's numbers were not regenerated.)*
- `docs/study2_translation_a_diagnostics.md` 2026-08-21 — **basis**. Its argument for leaving the holdout unscored is now the binding text's.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **basis**. Its power figures are carried into §`sec:future`. Its script does not call this module, so nothing here changes how they were computed.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-08 (eleventh entry) — Study 2's anomaly corpus: variance-matched residuals, and the complement's descriptions corrected

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06, so no Translation-A result on real data exists.
- **Found by:** the claims lens of the `study2/gdelt/anomaly/` review round (opened `fc07058`), findings C1–C8.
- **Verification:** `docs/study2_translation_a_diagnostics.md` 2026-10-08 (second entry).
- **Decided:** by the owner on 2026-10-08 (C1). The decision was conditional: before adoption, the residuals had to measure flat in stratum size under the white null, and still remove the diurnal confound, at production d. Both held at d = 64 and d = 1364.

**Sections affected:**
- `proposal_study2.tex` §`sec:pipeline-unsupervised` (the corpus: residuals variance-matched, and the "no-op" claim withdrawn) and §`sec:future` (the content-novelty spoke's power is unmeasured and owed). Rebuilt in the same commit.
- `proposal_v2.tex` is not affected.

**The finding and decision:**
1. **C1, the residuals.**
   - *Finding:* the binding text called stratum residualization "a no-op when the geometry carries no diurnal structure", and `corpus.py` called it "inert". The stratum means are estimated on the holdout, so residualizing by them is not the identity. A holdout row's residual has variance `σ²(1 − 1/n_s)` and a scored row's `σ²(1 + 1/n_s)`, with `n_s` the stratum's holdout count. Through the production scan on white data, the rarer strata scored high: ρ(score, rarity) +0.311 in 20–200-bin strata at d = 64 and +0.693 at the production d = 1364, against +0.003 and +0.002 for a plain global corpus.
   - *Decision:* divide a holdout residual by `√(1 − 1/n_s)` and a scored one by `√(1 + 1/n_s)`. A one-row holdout stratum keeps factor 1, and a scored row in a stratum the holdout never saw uses the global mean with `n_s` the whole holdout. At d = 1364, ρ falls to +0.002. The slope of score on `1/n_s` is +0.009 ± 0.014 over 72 replicates, against +8.45 unmatched, and −0.002 ± 0.008 over 2,000 replicates at d = 64. The diurnal confound is still removed (ρ +0.641 → +0.004 at d = 1364). A first seed set read +0.067 (t = 3.1), and 24 fresh replicates read +0.003; the diagnostics entry has both. The size bias sits wholly on the scored side. Under a Gaussian white null a matched scored residual is exactly `N(0, I)` and independent of the holdout.
   - *Chosen over:* leaving the residuals unmatched and disclosing the bias; dropping residualization.
   - *Disclosed, not changed:* each stratum's scored rows share the estimation error of its mean. This clusters their scores, a zero-mean effect that shrinks as `1/n_s`. At the 20-bin occupancy floor (2 holdout rows) it is large. It does not touch the enrichment null, which permutes within strata.

**Following without a new decision:**
- **C3, the novelty spoke's power.** §`sec:future` gave the complement's power as measured. The 2026-09-19 measurement covers the six families' primaries. The content-novelty spoke's power is unmeasured, and the text now says it is owed before that verdict is read.
- **C2, C4, C7 and Stage B's disposition** were descriptions in the tenth entry and its diagnostics record, and are corrected in place with dated notes:
  - the K5 model is SD ×1.15 on 12 cells;
  - the 2,000-draw cap and the 4,000-bin skip had passed every test;
  - the §6.6 sentence was corrected as a misreading, not retired with a test;
  - Stage B was not re-run.

**In the same commit, adding nothing further to the protocol:**
- **C5.** The blinding boundary's transitive-walk test can now fail. A walk that never enqueued a module passed it.
- **C6.** Test docstrings no longer call score flatness a precondition of the enrichment null.
- **C8.** `cross_axis_reading` documents and tests an unconfirmed single-axis association as `incomplete`.
- **Smaller corrections:**
  - the sibling's skip conditions;
  - the stratum label's description in `blind.py`;
  - `conftest.py`'s claim that k = 50 and B = 10,000 are exercised;
  - registry entries `s2-r9a`, `s2-r9b`, `s2-r9d` and `s2-r9h`.
- **Tests:**
  - the single-stratum scan and corpus against the verbatim core on hand-built matched residuals;
  - the holdout residuals at unit variance for `n_s` from 2 to 40;
  - white-null flatness in stratum size through `run_anomaly_scan`;
  - the one-row stratum;
  - the unseen-stratum fallback.
- **Power checks:** ten reverts of the construction are each caught (listed in the diagnostics entry), including the scored `n_s` replaced by the whole holdout, which only the white-null test sees.

**Measurements affected:**
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 (second entry) — **basis**. The measurement behind the decision, at d = 64 and d = 1364.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage A) — **re-measured**. Its corpus diagnostic ran on unmatched residuals. Both of its questions are re-measured through the production scan. The confound is still removed. Its white-null claims were false, and are corrected in place.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage B) — **unmeasured**. Its two-generator figures ran through the scan at 1,200 bins over 48 strata (2–3 holdout rows each), where the factors are largest, and its harness was not committed. The test-scale versions in `test_arm.py` pass under the new construction.
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 — **re-run**. K5's main row reads 33/60 and 2/60 under the new construction, identical to the record. K2's and K3's single-draw figures were not regenerated, and neither conclusion depends on the residuals' scale.
- `docs/study2_translation_a_diagnostics.md` 2026-08-21 — **unaffected**. An argument about the holdout's scope.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **unaffected**. Its script models the score directly and does not call the scan.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-08.

## 2026-10-09 — Study 2's complement: a whole-week-shift null, the within-stratum effect reported, and its guards

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06, so no Translation-A result on real data exists. The GDELT L2 was read for salience windows and their autocorrelation.
- **Found by:** the invariants lens of the `study2/gdelt/anomaly/` review round (opened `fc07058`), findings I1–I7, each reproduced before any fix.
- **Verification:** `docs/study2_translation_a_diagnostics.md` 2026-10-09.
- **Decided:** by the owner on 2026-10-09 (I1 and I2). The I1 decision was conditional: the new null's calibration (white, episodic and drifting RNG) and its power were to be measured on synthetic and real salience before adoption. Both were.

**Sections affected:**
- `proposal_study2.tex` §`sec:pipeline-unsupervised` (the null, the statistic, the sibling, the report), §`sec:boundary-commit` item 8 (the frozen ledger: "its whole-week-shift null") and §`sec:future` (the power figures). Rebuilt in the same commit.
- `proposal_v2.tex` is not affected.

**The findings and decisions:**
1. **I1, the null.**
   - *Finding:* the within-stratum permutation of salience is exact only if one of the two series is exchangeable within strata. Real salience is not: `attn_volume` keeps a within-stratum rank autocorrelation of +0.80 at a day and +0.68 at thirty. Salience-independent RNG anomalies arriving in episodes read `associated` at α = 0.01 at 34/100 on synthetic news-like salience, 9/60 on real `attn_volume` and 6/60 on real `geo_neff`. The proposal was silent on serial dependence.
   - *Decision:* each roster epoch's salience is shifted against its bins by a whole number of weeks, uniform over the epoch's week rows, circularly within it and independently across epochs. A whole-week shift keeps every bin's diurnal cell and both series' serial dependence.
   - *Measured before adoption* over 88 replicates at α = 0.01:
     - episodic anomalies read 0.023 against news, real `attn_volume`, real `geo_neff` and trending salience, where the old null read 0.32–0.47;
     - every no-effect cell reads at most 2/88, except one, at 5/88 (iid anomalies against real `attn_volume`), which reads 4/88 under the old null too;
     - drift and K5's epoch model read at α;
     - power at a planted within-stratum effect is 1–14 points below the old null's in five of six cells and 1 point above in the sixth.
   - *Chosen over:* keeping both nulls and requiring both to agree; keeping the permutation with a disclosure; a block permutation of weeks, which cannot reach `attn_volume`'s month-scale persistence.
2. **I2, the statistic and the report.**
   - *Finding:* the pooled ρ carries a between-stratum term identical in every null draw. The null's centre sat at −3.2 null SDs on K5's model, and the folded test detected a +0.10 within-stratum effect 0/100 against −0.10 at 99/100. The sibling had the same blind direction.
   - *Decision:* the decision statistic and the reported effect are the within-stratum association ρ − μ, signed, with a two-sided equal-tailed p. The pooled ρ is reported beside it, and the distance-correlation sibling reads the same stratum-centred ranks on the same draws.
   - *Chosen over:* reporting the pooled ρ with only the p-value centred, which can report the opposite sign to the detected association.
   - *Superseded in part the same day (third entry):* the decision statistic moved to the event-scale association, and the sibling now reads its residuals. ρ − μ stays in the verdict as a descriptive figure.

**Following without a new decision:**
- **I3.** The scan's and the universe's strata must agree on every shared bin, and a disagreement raises. Until now the universe's labels were never read, and a mixed pairing read `associated` 33/60.
- **I4.** The writer re-checks the B floor, the frozen α and the p-value's range, since a verdict can be built or edited after it is computed. Computation also refuses B < 1 and α outside (0, 1), and refuses a moved α without a reason.
- **I5.** Degeneracy is read from within-stratum variation, not from stratum occupancy. Salience constant within every stratum now reads `descriptive_only`, not `not_associated` beside a ρ of +1.
- **I6.** The cross-axis reading refuses:
  - an empty roster;
  - a verdict decided at another α;
  - a zone its p-value does not give, including a NaN p.

  It also names the axes that ran exploratory.
- **I7,** `distance_correlation` returning 0.0 at magnitudes near 1e±200, is declined: ranks never reach it.

**In the same commit, adding nothing further to the protocol:**
- `week_shift_null`, `ShiftNull`, `WEEK_BINS`, `MIN_SHIFT_WEEKS` and `MIN_STRATUM_BINS` replace `spearman_permutation_null` and `MIN_PERMUTABLE_STRATUM`.
- `EnrichmentVerdict` gains `within_stratum_rho`, and `CrossAxisReading` gains `exploratory_axes`.
- **Tests:** the rewritten `test_enrichment.py` and `test_arm.py` run on week-structured universes. Their oracles:
  - the shift mechanics on a dense grid;
  - ρ − μ by hand;
  - the direction-honest report;
  - the serial-dependence fixture (2/40 against the permutation's 11/40);
  - the floors of B = 2,001;
  - the guards above.
- **Power checks:** 13 of 15 reverts are caught; the two survivors are equivalent (diagnostics entry).

**Measurements affected:**
- `docs/study2_translation_a_diagnostics.md` 2026-10-09 — **basis**. The calibration and power behind the decision.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage A) — **unaffected**. A corpus diagnostic on the scan, which this does not change.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage B) — **unmeasured**. Its two-generator figures were computed under the old null and statistic, and its harness was not committed. The test-scale versions in `test_arm.py` pass under the new null on week-structured universes.
- `docs/study2_translation_a_diagnostics.md` 2026-08-21 — **unaffected**. An argument about the holdout's scope.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **re-measured**. Its power was computed against the within-stratum permutation, which I1 found miscalibrated. The diagnostics entry above re-reads it under the shifts on `attn_volume` and `geo_neff`, 40 replicates each on the 2026-09-19 seeds. `geo_neff` loses little and `attn_volume` nearly all, which led to this day's third entry; that entry re-reads the power again under the adopted test. The 2026-09-19 figures stay as the record of the old null.
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 — **re-measured**. Its K5 rows read the old null. The new calibration carries K5's epoch model, crossed strata, and reads 0–2/88. Its K2, K3, K4 and K7 conclusions do not depend on the null. *(Corrected 2026-10-10, seams lens S1: that re-measures K5's crossed arm only. The uncrossed arm, which carried K5's argument, was not re-run, and its committed harness could no longer run under this null. This day's third entry records its re-run.)*
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 (second entry) — **unaffected**. Its subject, the variance-matched residuals, is the scan. The one row it ran under the old null, the K5 re-run, is re-measured with the first entry's above.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-09.

## 2026-10-09 (second entry) — Study 2's sweep: a claim must also detect with the strata crossed with 13-week calendar blocks

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06, so no sweep result on real data exists. The GDELT L2 was read for salience windows.
- **Found by:** a handoff from the invariants lens of the `study2/gdelt/anomaly/` round. The complement's within-stratum permutation failed under serially dependent RNG against persistent salience (this day's first entry), and the sweep's within-stratum label permutation rests on the same premise. The sweep's own record had flagged the temporal dependence as untested (`docs/study2_sweep_diagnostics.md`). The owner asked for it to be measured at once, not left to a later round.
- **Verification:** `docs/study2_sweep_diagnostics.md` 2026-10-09.
- **Decided:** by the owner on 2026-10-09. The decision was conditional: the conjunct's power cost was to be measured on synthetic and real salience before adoption. It was.

**Sections affected:**
- `proposal_study2.tex` §`sec:boundary-split` (detection now reads two labellings) and §`sec:boundary-commit` (the frozen replication criterion), and §`sec:pipeline-rest`, which names the calendar-block reading beside the 48-cell matching. Rebuilt in the same commit.
- `proposal_v2.tex` is not affected.

**The finding and decision:**
- *Finding:* 60 replicates on 52-week windows of real L2 salience, salience-independent RNG, α = 0.05. A slow within-epoch drift of the RNG mean (0.3 noise SDs across a year) against real `attn_volume` read 0.317 under the primary sweep (0.150 at α = 0.01). Every other cell read 0.017–0.083, including week-long RNG episodes. The time-split claim read 0.017 in that cell. Neither remedy removes it: crossing the strata with 13-week calendar blocks read 0.117, whole-week shifts 0.133.
- *Decision:* keep the primary stratification, the 48 cells × roster epoch, and every calibration measured on it. A claim must also reject in both halves when those cells are further crossed with 13-week calendar blocks. Requiring both readings measured 0.100 in the inflated cell, and 0.000–0.083 elsewhere. *(Clarified 2026-10-29 by the owner's decision, the `scripts/` round, chunk 4b, lens 8, L6: 0.100 and 0.000–0.083 are the whole-window conjunction, the primary and the block reading both rejecting at 0.05 over the full window. The adopted claim, both halves under both readings, is stricter. It cannot exceed the primary's both-halves rate, which the record gives as 0.017 in the inflated cell and 0–0.017 elsewhere. Its own rate was not measured. The decision does not rest on the difference.)*
- *Chosen over:*
  - the block-crossed strata as the primary, which would re-open every sweep calibration;
  - keeping the sweep and disclosing the inflation;
  - a whole-week-shift null, which replaces the analytic Tier-1 moments and the shared-draw contrasts.
- *Measured before adoption:* on the same windows, 60 replicates at α = 0.05, the conjunct costs 0–5 points of whole-window detection and 0–10 points of the claim. The loss is largest where the effect follows a trending salience: a linear effect on real `attn_volume` loses 10 points of the claim, 0.450 → 0.350. Part of such an effect lives between quarters, where the drift confound also lives. The decision fixed no threshold; the cost is recorded.

**Following without a new decision:**
- **A latent conjunct is retired.** `SplitReplicationReport.replicated` still required location agreement, the conjunct the 2026-09-21 amendment retired. That amendment had declared no code cascade, and nothing in production read the field, so no number moved. The claim is now its own field, `claim`. `replicated` stays as the retired conjunction the split calibration measured, and is documented as such.

**In the same commit, adding nothing further to the protocol:**
- `cross_with_calendar_blocks` and `CALENDAR_BLOCK_WEEKS` / `CALENDAR_BLOCK_BINS` are added to `sweep.split`. `run_time_split` runs the two block-crossed sweeps on their own streams (`[seed, 3]`, `[seed, 4]`), and the report gains their p-values and rejections.
- **Tests:**
  - the labels are stratum × quarter, by hand;
  - an association that lives only between quarters is refused, since the primary detects it in both halves and the block reading in neither;
  - an association inside each quarter is claimed;
  - the claim is the conjunction of the four detections.

**Measurements affected:**
- `docs/study2_sweep_diagnostics.md` 2026-10-09 — **basis**.
- `docs/study2_sweep_diagnostics.md` 2026-09-17 — **unaffected**. The v4 split calibration measured detection under the primary strata, which this keeps. Its detection-only reading is the claim's first conjunct.
- `docs/study2_sweep_diagnostics.md` 2026-09-21 — **unaffected**. The floor-90 transfer reads the primary detection, which is unchanged.
- `docs/study2_sweep_diagnostics.md` 2026-09-18 — **unaffected**. The contrasts read the primary sweep's shared draws, which this does not touch.
- `docs/study2_sweep_diagnostics.md` 2026-09-19 — **unaffected**. The φ axis reads the primary sweep's shared draws.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-09.

## 2026-10-09 (third entry) — Study 2's complement: the decision reads the event scale, and slow-level tracking is stated out of reach

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06, so no Translation-A result on real data exists. The GDELT L2 was read for salience windows and their time scales.
- **Found by:** this day's first entry's GCP-scale power measurement. Under the whole-week-shift null, the whole-scale within-stratum association lost nearly all power on `attn_volume` (1/40 against the permutation's 12/40 at the targeted linear effect) and little on `geo_neff`.
- **Verification:** `docs/study2_translation_a_diagnostics.md` 2026-10-09 (second entry).
- **Decided:** by the owner on 2026-10-09. The owner asked for ideas. Two were measured together on the owner's instruction before any decision: an event-scale test, and a second effect model in which the RNG tracks salience's fast part.

**Sections affected:**
- `proposal_study2.tex`, rebuilt in the same commit:
  - §`sec:pipeline-unsupervised`: the decision statistic, the sibling's input, the reported effect, and the statement of what the complement cannot test;
  - §`sec:boundary-commit` item 8: the frozen ledger names the event-scale statistic and its 28-day window;
  - §`sec:future`: power per family under both effect models.
- `proposal_v2.tex` is not affected.

**The finding and decision:**
- *Finding:* 73 % of `attn_volume`'s within-stratum rank variance changes more slowly than about three months. A trailing-90-day baseline lags any sustained change.
  - At that scale the span holds few independent periods, so no valid null can credit an association there. The shift null widened exactly in the replicates the permutation had called significant: its SD was 1.61 × the permutation's there, against 1.16 × elsewhere.
  - The 2026-09-19 effect model places the effect on the whole salience rank. For `attn_volume` that rank is mostly the secular level, so the model describes an RNG tracking GDELT's coverage growth.
  - The other five families keep 84–97 % of their within-stratum variance after a 28-day median.
- *Decision:* the decision statistic is the **event-scale within-stratum association**:
  - each series' standardised ranks (the score over the analysis set, the salience over the family's DEFINED universe) lose a centred rolling median of their stratum's daily means over ±14 days (`EVENT_SCALE_WINDOW_DAYS = 28`);
  - the residuals are centred within stratum, and their mean product is read two-sided and equal-tailed under the same whole-week shifts;
  - the reported effect is its correlation, `event_scale_rho`, signed;
  - the distance-correlation sibling reads the same residuals on the same draws;
  - the pooled ρ and the whole-scale ρ − μ are reported beside it, descriptive.

  The binding text states that an association with salience's slow level, slower than about a month, is outside what the complement can test. It reports power per family under both effect models.
- *Measured before adoption* (64 calibration replicates at α = 0.01; 40 GCP-scale replicates per cell on `attn_volume` and `geo_neff`):
  - every no-effect calibration cell reads at most 2/64. Episodic anomalies against news, real `attn_volume` and trending salience read 0/64, where the permutation read 25–30/64;
  - for an effect on salience's fast part at the targeted response, power on `attn_volume` is 14/40 (linear) and 19/40 (top 5 %), against 2/40 under the first entry's statistic. On `geo_neff` it is 24/40 and 16/40, against 19/40 and 6/40;
  - for an effect on the whole salience rank, `attn_volume` reads about α under either statistic. `geo_neff` reads 22/40 against 25/40 (linear) and 11/40 against 8/40 (top 5 %);
  - 28 days is best or tied in 13 of 16 effect cells against 14 and 56, and one replicate behind in the other three. The windows' differences are within replicate noise.
- *Chosen over:*
  - the whole-scale statistic under the same null (the first entry's), which reads about α on `attn_volume` under both effect models;
  - shifts confined to short calendar blocks, the sweep's shape (unmeasured);
  - redefining `attn_volume` with a centred baseline at its source, which changes a frozen family primary and would re-open every sweep calibration;
  - restoring the permutation when a salience-blind pre-test finds the RNG white. This was refused, because a slow RNG component too weak to detect could still inflate the test against `attn_volume`'s slow share.

**Following without a new decision:**
- Degeneracy is read from the event-scale residuals. A series with nothing left once its slow baseline is removed reads `descriptive_only`.
- The other four families' power was measured after the decision, at the adopted window, because the binding text reports it per family. The novelty spoke is not in L2 and stays unmeasured.
- All six families were then re-read with every week shift enumerated. The power model's single epoch has about 580, so the exact p is computable.
  - The 199-draw normal reading had run about 5 % of rejections high.
  - The exact one-epoch test can reach only 0.0069 at α = 0.01.
  - The binding text therefore reports power at the nominal level: the normal tail at the shift group's exact moments, which several roster epochs attain. It also states the single-epoch case, lower by up to 0.18.

**In the same commit, adding nothing further to the protocol:**
- `EVENT_SCALE_WINDOW_DAYS` and `event_scale_shift_null` are exported. `EnrichmentVerdict` gains `event_scale_rho`. `ShiftNull` names its fields `statistic` and `null`, and gains `correlation`. `week_shift_null` stays as the whole-scale comparator, without the sibling.
- **Tests:**
  - the reported correlation and the sibling, by hand on a daily universe, which pins the window's edge;
  - an association only with a shared 26-week level is not claimed, though the whole-scale association sees it;
  - an association with salience's fast part under the same level is claimed;
  - the serial-dependence fixture, re-measured under the adopted verdict: 1/40 against the permutation's 13/40. *(Corrected 2026-10-15: these figures reached no diagnostics entry. Re-run on a committed harness, the adopted verdict reads 1/40 and the permutation 9/40 (48/200 against the 64/200 the test had quoted); `docs/study2_translation_a_diagnostics.md` 2026-10-15, linear lens B.)*
- **Power checks:** 11 reverts of the event-scale code are caught. Re-run against the adopted code, the first entry's guard reverts read 12 caught of 14, with the same two equivalent survivors (the diagnostics entry).
- **Scripts:** `scripts/study2_translation_a_salience_scales.py` and `scripts/study2_translation_a_exact_power.py` are new. The calibration and power harnesses read the event scale.

**Measurements affected:**
- `docs/study2_translation_a_diagnostics.md` 2026-10-09 (second entry) — **basis**.
- `docs/study2_translation_a_diagnostics.md` 2026-10-09 — **re-measured**. Its calibration and GCP-scale power read the first entry's statistic. The second entry re-reads the calibration's replicates 0–63 and the power's seeds under the adopted statistic. The serial-dependence fixture is re-measured too. *(Corrected 2026-10-15: its figures were written into the test's docstring and reached no entry. They are recorded in the 2026-10-15 entry, the line below the 2026-10-10 one.)*
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **re-measured**. Its power is re-read for the six families at the adopted window, under the 2026-09-19 model and under the event-scale one.
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 — **re-measured**. Its K5 rows: the event-scale calibration carries K5's epoch model and reads 0–2/64. *(Corrected 2026-10-10, seams lens S1: that is the crossed arm only. The uncrossed arm, which carried K5's argument, was not re-run here, and its committed harness could no longer run under the adopted null. It is re-run in the 2026-10-10 entry, the next line.)*
- `docs/study2_translation_a_diagnostics.md` 2026-10-10 — **re-run**. K5's contrast, both arms, under the adopted null, on the rebuilt harness. Added 2026-10-10 with the correction above.
- `docs/study2_translation_a_diagnostics.md` 2026-10-15 — **re-run**. The serial-dependence fixture, both arms, on a committed harness. Added 2026-10-15 with the corrections above.
- `docs/study2_translation_a_diagnostics.md` 2026-10-08 (second entry) — **unaffected**. The variance-matched residuals are the scan's, which this does not change.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage A) — **unaffected**. A corpus diagnostic on the scan.
- `docs/study2_translation_a_diagnostics.md` 2026-06-26 (Stage B) — **unmeasured**. Its harness was not committed. The test-scale two-generator checks in `test_arm.py` pass under the adopted verdict.
- `docs/study2_translation_a_diagnostics.md` 2026-08-21 — **unaffected**. An argument about the holdout's scope.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-09.


## 2026-10-10 — §6.6 reads two window rules under the exact whole-week-shift null and decides on their min-p; Outcome 13's week-shift diagnostic is retired

**Status of analysis at time of amendment:** none on the real archive. Every number below is from synthetic archives or score-level fields.
- **Found by:** the §6.8.5 control's composition (2026-10-07). It passed, and disclosed that the weekly arm's p-values are hot above 0.01, since whole-day shifts do not keep the day of week. The owner asked for the measurements that followed.
- **Verification:** the measurements of `docs/phase4_diagnostics.md` 2026-10-07 (second and third entries), 2026-10-08 (both entries) and 2026-10-09 (both entries), each planned in `docs/preregistration_design_notes.md` before its first replicate.
- **Decided:** by the owner on 2026-10-07, 2026-10-08 and 2026-10-09, step by step (below).

**Sections affected:**
- `pre_registration.md` §2.2 (H₀ᵃⁿᵒᵐ and its test statistic), §5.3 (Phase 4 reads the same window), §6.6 (the per-event statistic, the null, the decision and the constant rationale), §6.8 item 5 (the (a-ii) disclosure, (a-iv)'s reasoning and (b)'s central window), §7.4 Outcome 13, §9.3's retirement note, and Appendix A rows "Phase-4 statistic", "Phase-4 null", "Phase-4 span" and "Enrichment p-threshold".
- `proposal_study2.tex` is not affected.
- **Cascade into `proposal_v2.tex` §5.1, §5.3, §7.2, §7.4 and §7.5** (the Phase-4 paragraph, the calibration step, Outcome 13, the corroboration criterion and the calibration contingency), rebuilt in the same commit.

**The findings.**
1. **Whole-day shifts let weekday structure in.**
   - A whole-day shift keeps each event's time of day, not its weekday. The headline calendar is uneven over weekdays: 35.6% of its events start on a Friday or Saturday, against 2/7.
   - Weekday profiles of other shapes than (a-ii)'s weekly model, at that model's size, inflated the headline at 0.01 to 0.061 (Tuesday low) and 0.041 (Friday high), past (a)'s line (2026-10-07, second entry).
   - At a tenth of that size the test still failed (137 and 152 of 9,900, against 133), while Outcome 5's Q saw the structure in about 2% of replicates (2026-10-08). So relying on Q to flag such structure was ruled out.
2. **Weekday terms in the de-seasonalisation are not enough.** They remove weekday means only. Bursts confined to Fridays and Saturdays inflated that construction past the line (139 of 9,900), and a 24-h cycle on Sunday to Thursday only took it to 1.26× nominal while Q could not see it (2026-10-08, second entry).
3. **Whole-week shifts hold.** They keep each event's weekday and time of day, are invariant to every weekday-locked structure by construction, and stayed under the line on all 20 measured arms (at most 108 for any rule; 98 for the adopted combination; 2026-10-08, 2026-10-09).
4. **One decision over two window rules buys power against concentrated effects.**
   - The all-windows rule is nearly blind to an effect confined to an event's centre (0.045). A rule reading only the central window is nearly blind to a spread one (0.068).
   - Their single-step min-p keeps most of each: 0.748 spread and 0.525 concentrated, 0.342 over the eight cells, against 0.262 for the all-windows rule alone under the same null (2026-10-09).
   - Two separate decisions would inflate Type-I, since the rules are weakly correlated under the null (2026-10-07, third entry).
5. **Combining by max-T instead of min-p** gained 0.0175 (SE 0.0036), under the 0.02 margin fixed before that measurement (2026-10-09).

**Decisions:**
1. **The `central` rule and the combined decision** (the owner, 2026-10-07, after the third entry): §6.6 reads both rules and decides on their exact single-step min-p.
2. **The central window** (the owner, 2026-10-09): the window centred on the registered window holding the event's median registered second, §5.3's window (amendment 2026-10-08, seventh entry). It was chosen over each registered window's centre so that Phase 3 and Phase 4 read one definition of an event's centre. A midpoint equidistant from two window centres goes to the even grid position, as every measurement placed it.
3. **The null: whole-week shifts** (the owner, 2026-10-09), on the rule fixed before the measurements (`docs/preregistration_design_notes.md` 2026-10-07, R1, re-applied over 20 arms on 2026-10-08). The span is padded at its end with unscored days to whole weeks: 783 weeks and 782 shifts for the main set, the smallest p 1/783. A shift at which either rule has no statistic leaves the null.
4. **Min-p, not max-T** (the owner's rule, fixed 2026-10-09 before the measurement; read out the same day).
5. **Outcome 13's week-shift diagnostic is retired** (the owner, 2026-10-09). The §6.6 null is now that null, so the diagnostic would re-run the primary test. The outcome is a reported anomaly with roster composition and seasonal period named as the unmatched covariates.
6. **No new §6.8.5 arms** (the owner, 2026-10-09). The twelve weekday arms measured before adoption are disclosed in §6.6. (a)'s eight arms and their line of 133 are unchanged.

**In the same commit, adding nothing further to the protocol:**
- **The aggregate.** `gcpsig.anomaly.enrichment.aggregate_enrichment` computes both rules over the whole-week-shift group, and their min-p as its `p_value`; each rule's statistic, p and null are reported (`AggregateRule`). `median_second_window` and `central_grid_position` give the central window, and the §6.8.5 control's `central_position` now delegates to them, so the positive control's `aligned_central` placement plants where the test reads.
- **Tests.** A brute-force transcription of the amended §6.6 enumerates every registered second, searches every grid position and pads the week circle by hand. Production's `centred_window_start` is the oracle for §5.3's window. Exact week-shift invariance is checked on a weekday × time-of-day field, with a six-day pattern as the mirror. Seven mutants are each killed: day shifts, no padding, the first window as the centre, strict ties, a decision on the full rule alone, a guard reading one rule, and a shift with one rule empty kept in the null.
- **Conformance.** The production aggregate reproduces the 2026-10-09 measurement's recorded p — both rules and the min-p — exactly on 900 of M2's replicates across 18 arms (`docs/phase4_diagnostics.md` 2026-10-09, second entry).
- **Fixtures.** Test spans that could not reach p < 0.01 under week shifts were lengthened (to 707 or 1,414 days).
- **Registry.** `s1-phase4-aggregate-enrichment`, `s1-outcome-13-label-free-enrichment` and `s1-phase4-enrichment-control` are updated.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-09-20 — **superseded**. Its power figures were for the all-windows rule alone under whole-day shifts, on archives that scored the holdout. 2026-10-09 measured the adopted test on the production construction.
- `docs/phase4_diagnostics.md` 2026-09-23 — **unmeasured**. The headline exclusion was chosen under the whole-day null, and its New-Year arms were not re-run under the new statistic. The §6.8.5 re-run's `newyear_1` arm reads it at score level and on kNN archives.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **unmeasured**. The harmonic de-seasonalisation's case against seasonality peaking away from December was read under whole-day shifts, and §6.6 cites it. The §6.8.5 re-run's December- and March-peaked arms read it under this entry's test, at score level and on kNN archives. *(Added 2026-10-22: the line was missing, and the gate cannot see an entry the amendment never cites; the `scripts/` round's finding L3, chunk 2.)*
- `docs/phase4_diagnostics.md` 2026-09-25 — **unmeasured**. The era calibration on 1,200 kNN archives read the old statistic. M2's `era_1` arm passed the new one at score level (2026-10-09); the kNN arm is the §6.8.5 re-run's.
- `docs/phase4_diagnostics.md` 2026-09-25 (second entry) — **superseded**. Its conformance was the old aggregate's. 2026-10-09 (second entry) is the new one's.
- `docs/phase4_diagnostics.md` 2026-10-02 — **unaffected**. The binomial line of 133 tests for inflation at 0.01 whatever the lattice; under week shifts a calibrated test's size is at most 7/783.
- `docs/phase4_diagnostics.md` 2026-10-06 — **superseded**. Stage 1's kNN archives kept only the old statistic's p-values, so the §6.8.5 re-run regenerates them, keeping each archive's score field this time.
- `docs/phase4_diagnostics.md` 2026-10-07 — **superseded**. The §6.8.5 verdict is for the replaced statistic, on the calendar before #96's correction. The re-run under this entry is owed before lock-in.
- `docs/phase4_diagnostics.md` 2026-10-07 (second entry) — **basis**.
- `docs/phase4_diagnostics.md` 2026-10-07 (third entry) — **basis**.
- `docs/phase4_diagnostics.md` 2026-10-08 — **basis**.
- `docs/phase4_diagnostics.md` 2026-10-08 (second entry) — **basis**.
- `docs/phase4_diagnostics.md` 2026-10-09 — **basis**.
- `docs/phase4_diagnostics.md` 2026-10-09 (second entry) — **basis**.
- `docs/phase4_diagnostics.md` 2026-10-16 — **re-run**. The §6.8.5 control under this entry's test, on the calendar of the second entry: it passes every part, and the weekly arm is uniform above 0.01. Its `newyear_1` and `era_1` arms read the new statistic at score level and on kNN archives, which the 2026-09-23 and 2026-09-25 lines above leave to it; both pass. Added 2026-10-16, when the re-run was composed. Its (a-i) and (a-ii) drew the streams the design measurements had read, so amendment 2026-10-21 re-runs them on fresh ones.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-07, 2026-10-08 and 2026-10-09.

## 2026-10-10 (second entry) — Phase 4's calendar is re-registered with the 2026-10-08 window repairs; the §6.8.5 re-run keeps every kNN archive's field

**Status of analysis at time of amendment:** none on the real archive. The calendar is built from the pinned registry snapshot (metadata only).
- **Found by:** preparing the §6.8.5 re-run that the first entry of the day owes. The calendar rebuilt from the pinned 2026-09-26 snapshot with today's parser and window overrides is not the registered one.
- **Verification:** `scripts/study1_phase4_control_sizing.py calendar` on the pinned snapshot (sha256 `ee5479c1…`), diffed event by event against the registered calendar file.
- **Decided:** by the owner on 2026-10-10.

**Sections affected:**
- `pre_registration.md` §6.6 (the registered calendar's note) and Appendix A's "Phase-4 calendar" row.
- `proposal_v2.tex` is not affected: it states neither the calendar's size nor its digest.
- `proposal_study2.tex` is not affected.

**The finding.** Phase 4's calendar was registered on 2026-10-02 (third entry) as the snapshot's 444 accepted events, `events_digest` `e34d7c83…99a51`. Two amendments of 2026-10-08, both the owner's, changed how the same snapshot is read, and neither re-registered it:
1. **The sixth entry** repaired three events' windows: #72, previously absent, becomes five one-hour windows; #223, previously one 42-day window, becomes 14 one-hour sessions; #274, previously one 6-day window, becomes seven 40-minute sessions.
2. **The seventh entry** re-dated #96: three of its five windows had been five days early.

Read with both, the snapshot gives **445** accepted events (**411** in the headline, against 410), `events_digest` `11fe5e9344ba1efdc77f0c9ba24252902cf1b5e3ac01de2bc46abb375cf03028`. Only those four events differ. The three Include-rejected events, and their digest, are unchanged.

**Decisions:**
1. **Phase 4's calendar is re-registered as the repaired reading** (the owner, 2026-10-10). Phase 4 and Phase 3 then read the same registry, with the owner's repairs in.
2. **The calendar file's pin moves with it:** `MAIN_SET_CALENDAR_SHA256`, `0a387eb8…` to `8eda165f…`, the bytes `scripts/study1_phase4_control_sizing.py calendar` writes.
3. **The §6.8.5 re-run reads the re-registered calendar,** as the clause of 2026-10-02 requires of any registry that differs.

**In the same commit, adding nothing further to the protocol:**
- **The pins.** `PHASE4_CALENDAR_SHA256` and `MAIN_SET_CALENDAR_SHA256` are updated. The tests' typed copy of the registered digest moves too, and a verdict composed on the pre-repair calendar is shown refused by the lock-in gate.
- **The kNN fields are kept.** The first 2026-10-10 entry owes a re-run that keeps each kNN archive's score field, so that a later change to the statistic re-reads the 7,000 archives instead of regenerating them (10,846 core-hours the first time).
  - Each archive's field is kept as its ranks (`aggregate_field_ranks`), 4 bytes a window, about 44 GB in all.
  - `aggregate_field_from_ranks` rebuilds the field through the same code that builds it from scores, so the rebuilt field is identical bit for bit, as tests show on a gapped grid with saturated ties and on a kNN archive.
  - `knn_archive_p(..., fields_dir=)` writes each archive's ranks under a temporary name and renames them into place. `run_task` and the driver's `task --fields` thread the directory through.
  - Five mutants are each killed.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-07 — **superseded**. The §6.8.5 verdict read the pre-repair calendar. The re-run reads the re-registered one.
- `docs/phase4_diagnostics.md` 2026-10-07 (second entry) — **unmeasured**. The weekday profiles were read on the pre-repair calendar. One event is added and three reshaped of about 410, and nothing here re-runs them.
- `docs/phase4_diagnostics.md` 2026-10-08 — **unmeasured**. M2 and M3 read the pre-repair calendar (M3 its own 1010189 calendar); not re-run. The §6.8.5 re-run's (a) arms re-measure the adopted test's Type-I on the re-registered calendar.
- `docs/phase4_diagnostics.md` 2026-10-08 (second entry) — **unmeasured**. As above, for M2b.
- `docs/phase4_diagnostics.md` 2026-10-09 — **unmeasured**. As above, for M4.
- `docs/phase4_diagnostics.md` 2026-10-09 (second entry) — **unaffected**. The production build's conformance compares two computations on the same calendar, whichever it is.
- `docs/phase4_diagnostics.md` 2026-10-16 — **re-run**. The §6.8.5 re-run read the re-registered calendar (events digest `11fe5e93…`) and kept every kNN archive's field. Added 2026-10-16, when the re-run was composed. Its (a-i) and (a-ii) are re-run on fresh streams under amendment 2026-10-21; the calendar is unchanged.
- `docs/phase6_diagnostics.md` 2026-10-10 — **unmeasured**. The confirmatory tree's complete-null rate reads Phase 4 from M2's and M4's `null_substrate` records, which are on the pre-repair calendar: 72 of 9,900 on the adopted route. The same fields read 62 on the re-registered calendar (the 2026-10-16 re-run's stationary arm, listed above), and that arm on its fresh streams under amendment 2026-10-21 reads 82, so the strict headline would read 0.015–0.017 against the recorded 0.016 and the lenient 0.044–0.046 against 0.045, inside the recorded interval. The registered full · H · D route and Outcome 5's Q are not re-read. Added 2026-10-23 by the owner's decision (the `scripts/` round, chunk 4a, lens 2, C2): the entry was committed the morning this amendment was made and cites none of it, so the measurement gate, which reads only the entries an amendment cites, could not see the omission.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-10.

## 2026-10-11 — Study 2's corpus is GDELT's English-language and Translingual feeds; translation provenance is kept; a native-versus-translated check is pre-committed for emotion, human impact and content novelty

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG
side has been unreachable since 2026-05-06, so no sweep, permutation or verdict exists. The GDELT
side was read for the Translingual master list, 37 sampled slices per feed, and both master lists'
coverage. That is the pre-RNG freeze window, the only condition under which item 3 below is
legitimate, as it was for Translation B (2026-07-07) and the market family (2026-09-04).
- **Found by:** the `acquisition/` chunk-1 conformance lens, 2026-09-14 (registry
  `s2-acq-04-translingual-stream`). The acquisition fetched GDELT's English-language feed only:
  its master-list URL is the English list, and its filename pattern admits no translation file.
  This dates from the first acquisition commit (`242f863`, 2026-06-06), and no decision record
  exists.
- **Verification:** `docs/study2_acquisition_diagnostics.md` 2026-09-15 (size, samples, decoding,
  native against translated) and `docs/study2_sweep_diagnostics.md` 2026-09-15 and 2026-09-16 (the
  location calibrations for this geometry).
- **Decided:** by the owner. Intended, 2026-09-15; provenance, scope and the excluded engine split,
  2026-09-15; the read-out, the two-feed universe and the detection reading, 2026-10-11.

A first disposition amended the proposal to describe an English-only corpus. That changed the
protocol without consulting its owner, and it was withdrawn the next day (`7883958`).

**Sections affected:**
- `proposal_study2.tex`, the binding Study-2 document:
  - `sec:data-gdelt`;
  - `sec:families-layers` (the rankable universe);
  - `sec:instrument-read`;
  - new `sec:boundary-translation`;
  - `sec:boundary-commit` (the corpus item reworded; one item appended);
  - `app:fam-emotion`, `app:fam-impact`, `app:fam-novelty`;
  - `app:gdelt` (one row).

  Rebuilt in the same commit.
- The same entry amends `study2_gkg_projection_spec.md` §§0, 2, 6 and 8,
  `study2_translation_b_measure_spec.md` §§1 and 7, and `gcp3_exploratory_design_notes.md` (new
  §19).
- **`proposal_v2.tex` and `pre_registration.md` are not affected.** Both are Study-1 documents,
  and Study 1 has no GDELT corpus.

**The findings.**
1. **The feed was intended.** `sec:data-gdelt` describes GDELT's coverage as "machine-coded and
   largely machine-translated", and the emotion family's caveat rests on "the English translation
   (GDELT's sixty-five-language Translingual)". The owner confirmed on 2026-09-15 that the feed
   belongs in the corpus. "Global" is the construct, and a corpus of English-language outlets reads
   the world through one press system.
2. **Size and format.**
   - GDELT's translation master list puts the feed at 3,860.8 GiB compressed over the span, 1.43×
     the English pull; GKG alone is 3,804.7 GiB.
   - One sample slice per dataset (2020-06-15 12:00 UTC) has the English format: 61/16/27 fields,
     no header row, and 0 malformed rows or cast rejects through the production parser.
3. **Provenance is published on every record.** Every Translingual GKG record id carries the `-T`
   marker. `V2.1TRANSLATIONINFO` and `MentionDocTranslationInfo` are populated on every row, with
   38 source languages among that slice's mentions (46 in its GKG). No id collides with the English feed, but translated
   mentions can point at English events.
4. **Decoding.** Over 37 seeded slices, 17 Translingual GKG files trigger the whole-file Latin-1
   fallback, and 0 of 112,183 persisted records change as a result.
5. **Translated inputs differ, and the engine changed.**
   - Over the same 37 slices, translated GKG records are more polar: top-decile polarity is higher
     by +1.22, about 6× the within-native noise, in 37 of 37 slices.
   - They carry `KILL` claims less often (−4.1 points, about 5× the noise, in 37 of 37).
   - Their theme-group mix is close to the native one.
   - Moses+GT engine chains appear in every sampled year from 2015 to 2022, and in none from 2023.
   - About 63% of GKG records in the sample are translated (112,183 against 65,815 native).
6. **Location cannot be read across feeds** (`study2_sweep_diagnostics.md` 2026-09-15, rule
   committed in `da5bc1b` before the run; confirmed by the v3 calibration, 2026-09-16).
   - The two feeds rank the same bins two ways, and the `Z`-peak moves with disagreement at the top
     of a ranking.
   - With each feed's salience correlated 0.65 to 0.9 with whatever organises an effect, no
     peak-agreement band up to 0.5 decades covers a shared effect 95% of the time.
   - At 0.5 decades, two different effects read as the same place in 12–31% of replicates.
   - The time split, the contrasts and the φ axis were made detection-only on 2026-09-21 for the
     same reason.
7. **The two feeds do not cover the same quarter-hours.** Read from both master lists over the
   span's 389,856 quarter-hours:
   - every English file exists for 98.13%, every Translingual file for 96.78%, and both for 96.78%;
   - 5,279 quarter-hours have every English file but not every Translingual one, 3,487 of them in 2017;
     5,274 of them have no Translingual file at all;
   - 20 have the reverse.

   *(Corrected 2026-10-14, re-fetch review claims lens C2/C3: this read "every English file and no
   Translingual one, 3,488 of them in 2017", which mixed two counts. 3,488 is GKG's own 2017 count.
   The 5,279 and the 1.35% are unchanged.)*
8. **A slow RNG drift reads as detection under the matched strata**
   (`study2_sweep_diagnostics.md` 2026-10-09). Against a trending salience such a drift rejected
   the matched sweep at 0.32 against a nominal 0.05, and at 0.10 when the calendar-block reading had
   to reject too. The translated share of coverage rises across the span, so a translated-only
   salience trends differently from a native-only one.

**Decisions:**
1. **The corpus is both feeds** (`sec:data-gdelt`, `sec:boundary-commit`).
   - GDELT publishes each dataset (Event, Mentions, GKG) in two feeds: the English-language feed,
     and the Translingual feed, which GDELT machine-translates from sixty-five other languages before
     coding.
   - The corpus comprises both, under the same web-news restriction, and every record keeps its
     feed of origin.
   - The ledger's corpus item names both.
2. **A quarter-hour is read only when both feeds' files exist** (`sec:families-layers`; the owner,
   2026-10-11).
   - In the rankable universe, a bin's "file" means both feeds' files. A bin either feed lacks is
     MISSING, and one whose file in either feed fails to parse is ERROR.
   - A bin read from one feed alone would measure a different corpus from its neighbours. Volume
     would fall, and polarity would shift with the translated share.
   - The cost is 5,279 bins (1.35%), mostly in 2017, less any the re-fetch's probe of unlisted URLs
     recovers (`s2-acq-06`).
   - Chosen over scoring a bin from whichever feed exists.
3. **Provenance is kept** (`study2_gkg_projection_spec.md` §2, §6, §8; `app:gdelt`).
   - GKG `V2.1TranslationInfo` (position 25) is retained as `source_language` and
     `translation_engine`, null on English-feed records.
   - Mentions keep `MentionDocTranslationInfo` (position 14) the same way.
   - Events carry no translation field, so their feed is kept by artifact root.
   - A populated value that does not parse is stored null and counted.
   - No salience function reads provenance.
4. **The native-versus-translated check** (new `sec:boundary-translation`; `sec:instrument-read`;
   `app:fam-emotion`, `app:fam-impact`, `app:fam-novelty`; ledger).
   - The primaries of the emotion family, the human-impact family and the content-novelty spoke are
     each also computed on each feed alone, every frozen rule applied within the feed.
   - Each is swept through the identical pipeline over every configuration the full-corpus primary
     is swept over (the owner, 2026-09-15).
   - **A feed detects when its curve rejects on its own sup-envelope under the matched strata and
     again with them crossed with 13-week calendar blocks**, the two readings a claim needs since
     2026-10-09 (the owner, 2026-10-11).
   - Each curve is classified as stream-robust, stream-localised or undetected. Both feeds'
     `Z`-peak locations are reported side by side, and do not classify (the owner, 2026-10-11).
   - The check is a labelled robustness reading. It never gates, alters or qualifies the
     full-corpus verdict, and it is reported for all three axes whatever that verdict is.
5. **Figures measured on the English feed alone** (`app:fam-impact`). The family's
   max-versus-95th-percentile figures are qualified as English-feed measurements, to be re-measured
   on the full corpus.

**What is deliberately NOT amended.**
- No family definition, threshold grid, baseline, stratum, φ-scale or verdict rule changes.
- No language or engine enters a salience function or the sweep.
- The check is not crossed with the time split.
- The check has no location conjunct (finding 6).
- The translated feed is not split by engine regime. The engine evidence comes from 3 slices a
  year, and a split chosen after seeing it would be a fork (the owner, 2026-09-15).
- The four other families (attention, geographic breadth, severity, surprise) are not checked.
  Native and translated records come from different press systems by construction, so a
  divergence there reads as different coverage, not as a translation artefact. Severity has no
  per-record language, and one event's mentions span both feeds. The market family reads no text.
- The unsupervised complement's roster (`sec:pipeline-unsupervised`) is unchanged. It reads each
  axis's full-corpus primary, and the per-feed curves are not axes.

**Measurements affected:** what this entry disturbs is corpus composition, and the bin universe
through decision 2. Every figure measured on the English-feed artifacts describes one feed, not
the corpus. No construction changes, so measurements of code behaviour stay `unaffected`.
- `docs/study2_acquisition_diagnostics.md` 2026-09-15 — **basis**: the sizing, the samples, the
  decoding measurement and the native-against-translated comparison.
- `docs/study2_sweep_diagnostics.md` 2026-09-15 — **basis**: the four entries of that day,
  the band calibration for this geometry and the read-outs explored after it.
- `docs/study2_sweep_diagnostics.md` 2026-09-16 — **basis**: the v3 confirmation among that day's
  entries, which read detection-only for the feeds.
- `docs/study2_sweep_diagnostics.md` 2026-10-09 — **basis** for decision 4's detection reading. Its
  real-salience figures were measured on the English-feed L2.
- `docs/study2_sweep_diagnostics.md` 2026-10-10 — **unmeasured**: the chance-claim rates hold on
  any salience, since the test's level does not depend on it, but the curves' correlation was
  estimated on the English-feed L2's 19 series. It is re-read on the full-corpus L2.
- `docs/study2_acquisition_diagnostics.md` 2026-07-22 — **unaffected**: it verifies the
  English-feed artifact, which remains part of the corpus.
- `docs/study2_acquisition_diagnostics.md` 2026-09-13 — **unaffected**: its reads of the English
  manifest stand, and its §8 C1 is the finding this entry answers.
- `docs/study2_acquisition_diagnostics.md` 2026-09-23 — **unaffected**: its English-list reads
  stand, and its §3 is the re-fetch the Translingual feed rides.
- `docs/study2_streaming_diagnostics.md` 2026-06-12 ("whole-file Latin-1 decode fallback
  (accepted)") — **re-measured**: accepted on English-feed evidence; on 2026-09-15 it was
  re-measured on the Translingual feed, where it fires on 46% of GKG files and changes 0 persisted
  records.
- `docs/study2_streaming_diagnostics.md` 2026-09-10 — **unaffected**: it is the size of the
  English-feed L1.
- `docs/study2_projection_diagnostics.md` 2026-08-08 — **unaffected**: it describes what the
  unguarded float path put into the English-feed L1.
- `docs/study2_binning_diagnostics.md` 2026-07-22 — **unmeasured**: `bin_status` was built on the
  English feed only and is rebuilt on both under decision 2.
- `docs/study2_binning_diagnostics.md` 2026-08-07 — **unmeasured**: its coverage claim was measured
  on the English feed.
- `docs/study2_families_diagnostics.md` 2026-08-08 — **unmeasured**: the family-#5
  max-versus-p95 figures quoted in `app:fam-impact` are re-measured on the full corpus.
- `docs/study2_families_diagnostics.md` 2026-06-22 — **unaffected**: code-behaviour checks on
  fixtures and synthetic series.
- `docs/study2_translation_b_measure_diagnostics.md` 2026-08-02 — **unmeasured**: the real-data
  composition validation ran on the English theme artifacts; it is re-run on the union and per
  feed.
- `docs/study2_translation_b_measure_diagnostics.md` 2026-09-10 — **unaffected**: it measures the
  English theme artifacts' coverage, and the Translingual artifacts get their own.
- `docs/study2_clustering_diagnostics.md` 2026-07-17 — **unaffected**: fixture-only exercises.
  That translated mentions point at English events is an implementation requirement, not a
  disturbed measurement.
- `docs/study2_clustering_diagnostics.md` 2026-06-12 — **unmeasured**: both of that day's
  entries were validated on an English-only development window: Stage A's frozen dedup key and
  Stage B's cluster assignment. Neither has seen a Translingual event.
  *(Added 2026-10-17. This field named only the 2026-07-17 entry: the `clustering/`
  round's lens 1, K6. The 2026-07-28 entries are fixture and synthetic exercises, so they are
  unaffected.)*
- `docs/study2_l2_diagnostics.md` 2026-07-22, 2026-07-26, 2026-07-29 (all three entries), 2026-08-01 —
  **unmeasured**: the memory and runtime models were sized on the English-feed L1. The full corpus
  is about 2.5× the GKG input by compressed bytes and about 2.7× by records in the 37 slices.
- `docs/study2_sweep_diagnostics.md` 2026-06-23 — **unaffected**: the English sample week's
  `emotion_polarity` serves only as a realistic universe for conclusions about code behaviour.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19, 2026-10-08, 2026-10-09 and 2026-10-09
  (second entry) — **unmeasured**: their real-salience figures (bin counts, persistence within
  strata, the event-scale power on `attn_volume` and `geo_neff`) were read from the English-feed
  L2. The decisions they support name no figure that moves with composition, and the figures are
  re-read on the full-corpus L2.
- `docs/study2_translation_a_diagnostics.md` 2026-10-10 (second entry) — **unmeasured**: its
  shift-null exactness check ran on the English-feed L2's DEFINED gaps, and decision 2 adds gaps.

**Registry:**
- `s2-acq-04-translingual-stream` is restated to include provenance and the feed of origin.
- `s2-acq-02` names `MentionDocTranslationInfo`.
- `s2-acq-05` names each feed's own master list.
- `s2-p11-translation-provenance` and `s2-r10-native-translated-check` are added as `absent`.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document.
Recorded for provenance. Decided by the protocol owner on 2026-09-15 and 2026-10-11.

## 2026-10-11 (second entry) — the 2026-09-21 retirement carried into two sentences it missed: `sec:instrument-read` and `sec:boundary-split`'s shape paragraph no longer describe location replication

**Status of analysis at time of amendment:** none on RNG data. **Editorial: no rule, construction, threshold or verdict changes.** The time split's location conjunct was retired by the 2026-09-21 entry; this carries that retirement into two passages its cascade did not name.
- **Found by:** refreshing the Translingual amendment (this day's first entry) against the amendments since 2026-09-15. Tagged `E5 · record · actual`.
- **Verification:** read against `sec:boundary-split` as amended on 2026-09-21 and 2026-10-09.
- **Decided:** by the owner on 2026-10-11, as a separate entry in the same commit as the first, since both edit `sec:instrument-read`'s second paragraph.

**Sections affected:**
- `proposal_study2.tex` `sec:instrument-read` (two sentences) and `sec:boundary-split` (the shape paragraph's last clause). Rebuilt in the same commit.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no time split.

**The gap.** The 2026-09-21 entry named `sec:boundary-split`'s operational points, its opening paragraph and the ledger. Two passages outside them still described the retired reading:
- `sec:instrument-read` said the decisive test asks "whether its shape and location reproduce on the held-out second half", and that "A peak that replicates in position and form on unseen time is a far stronger object".
- `sec:boundary-split`'s shape paragraph ended "the verdict rests on detection and location".

No verdict reads the text, and the code had been corrected: the 2026-10-09 (second entry) retired `SplitReplicationReport.replicated`'s latent location conjunct.

**Amended text:**
- `sec:instrument-read`: "the decisive test is to find the curve on the first half of the span and ask whether the effect recurs on the held-out second half, detected there on its own", and "An effect detected again on unseen time is a far stronger object than a peak extracted from the whole record at once".
- `sec:boundary-split`: "the verdict rests on detection alone".

**Measurements affected:** none. No recorded number depends on the wording of a description.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-11.

## 2026-10-14 — the Translingual feed's year-less date references are kept, and the anniversary filter's reach is reported per feed and year

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the 37 sampled Translingual slices and the committed English GKG L1.
- **Found by:** measuring line-by-line decoding (`docs/study2_acquisition_diagnostics.md` 2026-10-13 (third entry)). The projection's field-shape alarm reported every populated `V2.1EnhancedDates` value as parsing to nothing in the 2023-and-later Translingual slices.
- **Verification:** the same entry, §2.
- **Decided:** by the owner on 2026-10-14, choosing to keep the year-less dates and disclose, over disclosure alone and over designing another commemoration signal.

**Sections affected:**
- `proposal_study2.tex` `sec:families-layers`, the anniversary-filter paragraph (two sentences appended). Rebuilt in the same commit.
- The same entry amends `study2_gkg_projection_spec.md` §2 (the V2.1EnhancedDates row), §6 (new item 12) and §8, and `gcp3_exploratory_design_notes.md` §14.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The finding.** The anniversary filter's GKG rule reads the article's own fully-resolved (day-month-year) date references, a subset of the year-bearing ones. *(Corrected the same day, re-fetch review, commitments lens K1: this read "year-bearing". Measured at record level, the rule's reach on translated records was already 0.36% before 2023, against 1.7–3.0% for English — `docs/study2_acquisition_diagnostics.md` 2026-10-14.)* Counting dates in the 37 sampled Translingual GKG files:

| period | with a year | without (resolution 4) |
|---|---|---|
| 2015–2022 | 5,859 | 6,295 |
| 2023–2026 | 1 | 1,053 |

The English feed is unaffected: the share of its GKG records with a year-bearing date stays at 0.19–0.33 every year sampled through 2025. Record timestamps are untouched; only dates mentioned inside translated articles lost their year. So for translated records after 2022, the filter cannot recognise commemorative coverage, in the full corpus and in the native-versus-translated check alike.

**Decisions:**
1. **Disclose.** `sec:families-layers` states the limitation, and the share of GKG records the rule can read is reported per feed and year (registry `s2-r11`).
2. **Keep the year-less references** (projection spec §8, 2026-10-14). Raw GKG is not kept, so they are stored as `v21_enhanced_dates_yearless` (month, day) beside the unchanged year-bearing column, rather than dropped (registry `s2-p12`). No family reads them, and the filter is unchanged.

**In the same commit, adding nothing further to the protocol:** `projection.fields.parse_yearless_dates` and the L1 column. A record counts as a projection reject on this field only if neither column keeps a date; the old rule counted every year-less-only record, so the field-shape alarm fired on 11 of the 12 sampled 2023+ Translingual slices (the twelfth holds the one year-bearing date). Tests pin the parser on the observed block shapes, the column, and the reject rule; three mutants are each killed.

**Measurements affected:**
- `docs/study2_acquisition_diagnostics.md` 2026-10-13 (third entry) — **basis**.
- `docs/study2_acquisition_diagnostics.md` 2026-10-14 — **basis** for the same-day correction of what the rule reads.
- No recorded figure depends on the projection-reject count this changes: the first pull's manifest predates the column.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-14.

## 2026-10-14 (second entry) — the anniversary filter's disclosure gives its reach before 2023 too, and names what the rule reads

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the 37 sampled Translingual slices and a seeded sample of the committed English GKG L1.
- **Found by:** the re-fetch review's commitments lens (K1). The first entry of this day stated the limitation as a break in 2023, and the reach report it committed was defined on year-bearing dates, which the rule does not read.
- **Verification:** `docs/study2_acquisition_diagnostics.md` 2026-10-14.
- **Decided:** by the owner on 2026-10-14, adding the pre-2023 reach, over leaving the text and over revisiting another commemoration signal.

**Sections affected:**
- `proposal_study2.tex` `sec:families-layers`, the anniversary-filter paragraph (one sentence added, one reworded). Rebuilt in the same commit.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The finding.** The rule reads only fully-resolved (day-month-year) references (`families/attention.py`, `_FULLY_RESOLVED = 3`), a tenth of the year-bearing ones. At record level its reach on translated records was 0.36% for 2015–2022 in the sampled slices, against 1.7–3.0% of English records in every year sampled. From 2023 it is one record in the 36,694 sampled. So the limitation is not only a 2023 break. Before it, the rule already reached translated records at about a fifth of its English rate, or less.

**Decision.** The paragraph now says so, and defines the reported share as records carrying a fully-resolved reference. Registry `s2-r11`'s statement was corrected to match on the same day (re-fetch review commit `6d0a0fc`).

**Corrected the same day** (re-fetch review, claims lens C2). The paragraph's first sentence said the post-2022 references "carry no year" and that the rule "cannot act on translated records after 2022", beside its own count of 1 year-bearing date in 1,054. It now says they "almost never carry a year" and that the rule "can act on almost no translated records after 2022": one sampled 2023 record of 36,694 carries a fully-resolved reference. The decision is unchanged.

**Measurements affected:**
- `docs/study2_acquisition_diagnostics.md` 2026-10-14 — **basis**.
- `docs/study2_acquisition_diagnostics.md` 2026-10-13 (third entry) — **unaffected**: its date counts stand. Its sentence on what the filter reads is corrected in place.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-14.

## 2026-10-14 (third entry) — the emotion caveat says the GCAM bundles are post-translation too

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the 37 sampled Translingual slices and 4 English pre-span slices.
- **Found by:** the re-fetch review's conformance lens (F3). The emotion family's caveat said "GCAM carries native dimensions for fifteen languages, but tone itself is post-translation". That is true, but it can be read as saying the GCAM bundles escape translation, and they do not.
- **Verification:** `docs/study2_acquisition_diagnostics.md` 2026-10-14 (fifth entry).
- **Decided:** by the owner on 2026-10-14, adding one clause, over leaving the text with the measurement recorded.

**Sections affected:**
- `proposal_study2.tex` `app:fam-emotion`, the "Caveats and recorded choices" paragraph (one clause added). Rebuilt in the same commit.
- `docs/gcp3_exploratory_design_notes.md` §9's copy of the caveat, made to match.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The finding.** The 295 frozen GCAM dimensions are dictionaries 5, 15 and 19, all English in the GCAM Master Codebook, and the projection reads none of the 504 native-language dimensions. GDELT scores the English dictionaries on the translation. GCAM's word count `wc` equals the tone word count on 112,182 of 112,183 translated records, while the native count is a separate entry (`nwc`) that the projection does not read. English affect lexicons match Chinese- and Arabic-source records at about English density. So each bundle's density, both its numerator and its denominator, comes from the translated text, as tone does.

**Decision.** The caveat now ends: "but tone itself is post-translation, and so are the GCAM bundles, which read only GCAM's English dictionaries, scored on the translation as tone is." Nothing else changes. The per-feed reading of the emotion primary stands as written, and the bundles are not added to it.

**Measurements affected:**
- `docs/study2_acquisition_diagnostics.md` 2026-10-14 (fifth entry) — **basis**.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-14.

## 2026-10-17 — families 2 and 5 apply the anniversary filter their appendices name; family 5 has no clustering role; the sweep's detection level is stated

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the committed English-feed L1 and `l2.parquet`.
- **Found by:** the `study2/gdelt/clustering/` round's commitments lens (findings K1, K2, K5 and K7; `docs/review_process.md`).
- **Verification:** each finding was re-run by the orchestrator before any edit. K1's effect is measured over the whole English span in `docs/study2_families_diagnostics.md` 2026-10-17. That measurement's unfiltered side reproduces the committed `l2.parquet` exactly.
- **Decided:** by the owner on 2026-10-17. For K1, building the filter now, over registering it absent until the L2 rebuild and over dropping it from the text. For K5, family 5 has no clustering role, over committing a per-cluster sibling. For K2, stating the sweep's level at 0.05, over restating the two-arm rule without a threshold and over deferring.

**Sections affected:**
- `proposal_study2.tex`:
  - `sec:pipeline-z`: one sentence states the detection level, and one says what it is;
  - `sec:boundary-status`: one clause says the level is a reading rule;
  - `sec:families-layers`: the tie rule loses its impact example (K7);
  - `sec:families-deferred`: the clustering's consumers (K5);
  - `app:fam-impact`: the two-arm rule's threshold (K2), and the gap figures re-measured under the filter (K1).

  Rebuilt in the same commit.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The findings and decisions:**
1. **K1, the anniversary filter in families 2 and 5.**
   - *Finding:* App A.5 puts the human-impact family "on the same GKG universe as the breadth and emotion families (… subject to the `V2.1ENHANCEDDATES` anniversary filter)" and takes its primary "across the contemporaneous, anniversary-filtered web articles in a bin"; App A.2 gives the emotion family the same filter. Neither family applied it. The chunked L2's GKG projection did not load the column, `emotion.py` called the filter build-deferred, `human_impact.py` said nothing, and no record carried the deferral forward. So `human_impact_max`, `human_impact_p95` and the four `emotion_polarity` columns of the 2026-08-02 `l2.parquet` are unfiltered.
   - *Decision:* both families apply the GKG form of the rule the breadth family already applies (`s2-02b`, `s2-02f`), to every article they read, before the claims are deduplicated or the bin is aggregated. The text is unchanged except for the family-5 figures, which were measured on the unfiltered construction and are re-measured under the filter. Bins with a KILL claim: 379,667, the same number as unfiltered. Median gap: 8.24 (8.29 unfiltered). Spearman ρ between the arms: 0.38 (0.37). Share of bins above a 1-log-unit gap: 96.94 % (97.31 %). The filter drops 2.42 % of articles and empties no bin. It barely moves the primary, because the primary's level is set by extraction errors in contemporaneous articles, not by commemorations.
   - The filter's reach on the Translingual feed is the one amendment 2026-10-14 disclosed for the breadth family; it now applies to these two families too.
2. **K2, the threshold behind "unresolved between arms".**
   - *Finding:* the two-arm rule (amendment 2026-08-22) refers to "the pre-registered decision threshold". Study 2 has no pre-registration, and its binding text never stated the sweep's detection level: `sec:pipeline-z` calls the envelope "level-α" and gives no α. The code used 0.05, a literal default in every reading function.
   - *Decision:* `sec:pipeline-z` states the level, α = 0.05, as a reading rule of an exploratory study, and `sec:boundary-status` says so. The two-arm rule reads: where one arm's curve makes a claim at that level (detection in both halves under both readings, `sec:boundary-split`) and the other's does not, the family's contribution is reported as unresolved between arms.
3. **K5, family 5 and the clustering.**
   - *Finding:* `sec:families-deferred` lists the GlobalEventID clustering as "used by … family 5's deduplication", while App A.5 says "declustering does not apply here", since GKG has no GlobalEventID. Every rostered and measured family-5 quantity deduplicates claims and reads no cluster; the per-cluster KILL helper has no caller.
   - *Decision:* family 5 has no clustering role. The parenthetical names family 1's event-centric facets only. `kill_dedup_max_per_cluster` stays, recorded as exploratory.
4. **K7, the tie rule's impact example.** `sec:families-layers` listed "a bin with no recorded casualty count has no impact score" among the families' exact ties, against App A.5's rule that such a bin is undefined, never ranked. The example is removed; no rule changes.

**Open with the owner:**
- K3: whether Event breadth's reach is per raw GlobalEventID or per cluster. The binding text says both; the owner asked for a measurement first. *(Decided 2026-10-18: per GlobalEventID; see that day's entry.)*
- K8: the 95th-percentile arm's detrended scale collapses. In 52.7 % of bins the arm's toll is a year-valued number, so the trailing MAD nearly vanishes and about 28 % of bins read beyond |z| = 20. This is measured in `docs/study2_families_diagnostics.md` 2026-10-17 and holds with or without the filter. No code or text changes on it here. *(Decided 2026-10-18: both arms drop KILL claims numbered 1900–2030; see that day's second entry.)*

**In the same commit, adding nothing further to the protocol:**
- `sweep.engine.DETECTION_ALPHA`, read by `SweepResult.reject`, `run_time_split`, `run_phi_sweep`, `run_phi_sweep_shared` and `curve_contrast`. The calibration modules keep their own literal 0.05, since they measure at a nominal level as a record.
- Registry: `s2-02f` (filed and built), `s2-01c`, `s2-01d` and `s2-05e` filed; `s2-08d` re-statused `implemented_unwired` (K4); `s2-02a`, `s2-02b`, `s2-02e`, `s2-l2-08` and `s2-r7c` corrected.
- The L2 golden reference regenerated: 12 of 49 digests, the six affected series and their state columns (`docs/optimization_ledger.md`).
- `scripts/study2_gkg_anniversary_filter_effect.py`, the measurement's harness.
- Amendment 2026-10-11's measurements field gains the two 2026-06-12 clustering entries, which it had left out (K6).

**Measurements affected:**
- `docs/study2_families_diagnostics.md` 2026-10-17 — **basis**: the filter's full-span effect on both families, and the family-5 figures restated under it.
- `docs/study2_families_diagnostics.md` 2026-08-08 — **re-measured** in the 2026-10-17 entry. Under the filter, the gap figures `app:fam-impact` quotes move from 8.29, 0.37 and 97.31 % to 8.24, 0.38 and 96.94 %. The volume-proxy check moves by at most 0.003, and its conclusion holds.
- `docs/study2_families_diagnostics.md` 2026-06-13 — **unmeasured**: that day's family-2 and family-5 entries took their smoke-week figures without the filter, and the figures were not re-run. The full-span figures of 2026-10-17 now carry family 5's level finding.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **unmeasured**: its per-family power read the real emotion and human-impact columns without the filter.
- `docs/study2_clustering_diagnostics.md` 2026-06-12 — **unmeasured**, for both of that day's entries. Stage A judged the key fit for "the **primary** consumer (KILL dedup-max on violent events)", the consumer K5 removes. The key's fitness for the consumer that remains, the deduplicated event count, was not judged; the same hand-audit says the over-merge "matters for the deduplicated-event-count sibling". The measurements of the key itself are unchanged. *(Added 2026-10-18 by the clustering round's lens 2.)*
- `docs/study2_translation_a_diagnostics.md` 2026-10-09 (second entry) — **unmeasured**: its per-family table reads the real `emotion_polarity` and `human_impact_max` from the unfiltered `l2.parquet`. Under the filter, those detrended series correlate with the old ones at Spearman 0.995 and 0.968, but the table was not re-run.
- `docs/study2_translation_a_diagnostics.md` 2026-10-10 (second entry) — **unaffected**: its paired fraction for `human_impact_max` depends only on which bins are defined, and on the real span the filter changes none (2026-10-17).
- `docs/study2_sweep_diagnostics.md` 2026-10-09 — **unmeasured**: its real `emotion_polarity` rows read the unfiltered column.
- `docs/study2_sweep_diagnostics.md` 2026-10-10 — **unmeasured**: the curves' correlation was estimated on L2 series that include the unfiltered emotion and human-impact columns.

K2's detection level is the value every reading function already used as its default, so it moves no recorded figure. K5 and K7 change text only.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-17.

## 2026-10-18 — Event breadth's reach is per GlobalEventID; the declustering rule covers counts of events and event-centric measures

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the committed English-feed L1.
- **Found by:** the `study2/gdelt/clustering/` round's commitments lens (finding K3; `docs/review_process.md`), held open by amendment 2026-10-17 for a measurement.
- **Verification:** measured on 44 two-day English windows, 8,098 bins, in `docs/study2_clustering_diagnostics.md` 2026-10-18. Each reading's winner was recomputed independently and matched the production share in every bin.
- **Decided:** by the owner on 2026-10-18: per GlobalEventID, as built. The rejected alternatives were per cluster as the primary, a per-cluster sibling beside the per-GlobalEventID primary, and a new key fitted to breadth.

**Sections affected:**
- `proposal_study2.tex`:
  - `sec:families-layers`: the declustering rule names what it binds, and states breadth as the exception, with the reason;
  - `app:fam-attention`: breadth's events are raw GlobalEventIDs;
  - `app:gdelt`: "every event-based count" becomes "every count of events", with breadth's exception;
  - `app:fam-impact`: its quotation of `app:gdelt` follows that wording.

  Rebuilt in the same commit.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The finding and decision:**
- *Finding:* the binding text gave Event breadth two units. `sec:families-layers` and `app:gdelt` put every event-based measure on the real-world event after the GlobalEventID declustering. `app:fam-severity` weights coverage "per `GlobalEventID`, as in the breadth family", and `app:fam-attention` calls Event breadth the baseline-zero case of GKG breadth "since ephemeral `GlobalEventID`s make every event a pure surge". The code took reach per raw GlobalEventID.
- *Measurement (`docs/study2_clustering_diagnostics.md` 2026-10-18):*
  - Breadth is the only frozen primary the unit can move. Geography's country and severity's QuadClass are constant within a cluster: 0 clusters with mixed QuadClass on three sampled days.
  - Per cluster, 3,608 of 8,098 bins change, never downward. The top 1 % of bins shares 76.5 % of its members between the two readings.
  - The movement is mostly the key's over-merge:
    - clusters of 20 or more GlobalEventIDs hold a median 0.72 % of GlobalEventIDs, yet win 58.0 % of the changed bins;
    - CAMEO roots 01–05 win 74.7 %;
    - `USA`, a blank second actor and roots 01/02/04 alone win 44.0 %. *(Corrected 2026-10-29 by the owner's decision, the `scripts/` round, chunk 4b, lens 2, C1: this read 44.1 %, from the record's 1,591 bins. The full-span re-run of 2026-10-28 reproduces the record's other figures exactly and gives 1,589 (1,010 + 450 + 129). The original run's output was not kept, so whether the run or the sum was off is not known. The decision does not rest on the figure.)*
  - A hand-audit of 18 changed bins by article URL found 11 that move by pooling distinct stories and 5 by merging codings of one story; 2 were unclear. In those 5 the gain is small. GDELT also splits one story across CAMEO roots, which the key keeps apart.
- *Decision:* breadth's reach stays per GlobalEventID, and the text says so where the rule is stated.
  - The declustering rule binds counts of events and event-centric measures: the deduplicated event count, and the event-centric arcs, which stay exploratory.
  - Volume keeps multiplicity by its own rule.
  - The geography and severity primaries do not depend on the unit.
  - No code changes.

**In the same commit, adding nothing further to the protocol:**
- Registry: `s2-02a` and `s2-08d` record the decision.
- `docs/review_process.md`: the round's progress paragraph.
- Amendment 2026-10-17's "Open with the owner" points here for K3.

**Measurements affected:**
- `docs/study2_clustering_diagnostics.md` 2026-10-18 — **basis**: the per-GlobalEventID and per-cluster readings of Event breadth, and the hand-audit.
- `docs/study2_clustering_diagnostics.md` 2026-06-12 — **unaffected**: both of that day's entries. Stage A's hand-audit, which first recorded the generic-actor over-merge, is cited as context. The key Stage A froze and the assignment Stage B built are unchanged, and so are their dev-window measurements.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-18.

## 2026-10-18 (second entry) — family 5 drops KILL claims numbered 1900–2030, in both arms

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the committed English-feed L1.
- **Found by:** the orchestrator's full-span measurement of the `study2/gdelt/clustering/` round's finding K1 (`docs/study2_families_diagnostics.md` 2026-10-17, "A defect the run exposed"). It was recorded as K8 and held open by amendment 2026-10-17.
- **Verification:** measured over the full English span in `docs/study2_families_diagnostics.md` 2026-10-18 under three readings: as built, the range dropped, and the range dropped only from claims with no object type. The as-built reading reproduces the 2026-10-17 series exactly. After the build, the production functions reproduce the measured range reading exactly over the full span, raw and detrended, in both arms (the same entry).
- **Decided:** by the owner on 2026-10-18. Every KILL claim numbered 1900–2030 is dropped, in both arms. The rejected alternatives were dropping only claims with no object type, disclosure only, and dropping the 95th-percentile arm. Applying the exclusion to that arm alone was also rejected, so that the two arms keep reading one set of claims.

**Sections affected:**
- `proposal_study2.tex` `app:fam-impact`:
  - Primary: one sentence states the exclusion;
  - the arm's parenthetical no longer claims robustness to extraction outliers, only to a hyperbolic or mistyped top toll;
  - "Reading the primary against the 95th-percentile arm": the gap figures are re-measured under the exclusion;
  - Caveats: a fifth limit records why, what it costs, and what is not established.

  Rebuilt in the same commit.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The finding and decision:**
- *Finding:* in 52.1 % of KILL-bearing bins (under the filter), the 95th-percentile arm's toll was a number between 1900 and 2030. These values recur exactly, so the arm's trailing 90-day MAD collapsed, and 100,722 bins (26.53 %) read beyond |z| = 20. The arm's detrended value worked almost as a two-state indicator. The text called the arm robust to extraction outliers, and that premise failed for the commonest extraction error, which sits at the 95th percentile rather than above it.
- *Measurement (`docs/study2_families_diagnostics.md` 2026-10-18):*
  - 4,492,734 of 106,688,869 KILL claims (4.21 %) are numbered 1900–2030, and 2000, 2014, 2013, 2019 and 2026 carry 95.1 % of them. Only 0.96 % equal the article's own publication year or the year before, and 2019 is the commonest year-valued 95th-percentile toll in 2015–2017. So they are mostly not remembered dates; what they are is not established.
  - With them dropped, the arm's bins beyond |z| = 20 fall to 7,660 (2.02 %). 7,624 of those lie in April 2020 – October 2021, on a baseline that is narrow (MAD 0.14) but not degenerate.
  - The max arm moves in 3.15 % of bins, at Spearman 0.999996 against as built. No bin loses its last KILL claim.
  - Dropped only from claims with no object type, the year-valued tolls leave 2,437 bins beyond |z| = 20. But the arm's toll is still a year in 12.96 % of bins, and the median bin's toll is exactly 2,000.
- *Decision:* both arms drop every KILL claim numbered 1900–2030 inclusive, before the claims are deduplicated.
  - The bounds are frozen constants in `families/human_impact.py`, `YEAR_TOLL_MIN` = 1900 and `YEAR_TOLL_MAX` = 2030. They are the 2026-10-17 entry's definition of a year-valued toll, fixed before the measurement; no other bounds were measured.
  - The cost is recorded, not measured: genuine tolls in the range are dropped too. 31.6 % of the claims numbered 2000 carry an object type.
  - The 2020–21 residual is disclosed and not treated.
  - The figures `app:fam-impact` quotes move. The median gap goes from 8.24 to 8.94, the Spearman ρ between the arms from 0.38 to 0.40, and the share of bins above a 1-log-unit gap from 96.94 % to 96.69 %.
  - The Translingual feed gets the same rule; its year-valued share is not measured.
  - `kill_dedup_max_per_cluster`, exploratory since amendment 2026-10-17, does not apply the exclusion.

**In the same commit, adding nothing further to the protocol:**
- Tests: the exclusion, both its bounds, and a bin left with no KILL claim, each through both arms' public functions. Three call-site mutants each fail them.
- The L2 golden corpus gains year-valued KILL claims. Its ordinary tolls stop at 89, so the exclusion was a no-op on it. Only the corpus half of the reference moves. With the exclusion disabled, the four human-impact digests move on both producers (`docs/optimization_ledger.md`).
- Registry: `s2-01e` filed and built; `s2-01c` records the decision.
- `scripts/study2_kill_year_toll_exclusion_check.py`, the closing check. The measurement's two scripts were committed with it.
- `docs/review_process.md`: the round's progress paragraph.
- Amendment 2026-10-17's "Open with the owner" points here for K8.

**Measurements affected:**
- `docs/study2_families_diagnostics.md` 2026-10-18 — **basis**: the three readings, the claims, and the closing check that the build reproduces the measured range reading.
- `docs/study2_families_diagnostics.md` 2026-10-17 — **re-measured** in the 2026-10-18 entry. Its family-5 figures move from 8.24, 0.381 and 96.94 % to 8.94, 0.400 and 96.69 %, and its 95th-percentile defect is the finding acted on here. Its emotion figures are unaffected.
- `docs/study2_families_diagnostics.md` 2026-08-08 — **superseded**: its gap figures were re-measured on 2026-10-17 and again on 2026-10-18.
- `docs/study2_families_diagnostics.md` 2026-06-13 — **unmeasured**: that day's family-5 smoke figures were taken with year-valued tolls in, and were not re-run. The other two entries that day do not read family 5.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **unmeasured**: its per-family power read the real human-impact columns with year-valued tolls in.
- `docs/study2_translation_a_diagnostics.md` 2026-10-09 (second entry) — **unmeasured**: its per-family table reads `human_impact_max`. The exclusion barely moves that series (Spearman 0.999996, detrended, against the filtered series), but the table was not re-run.
- `docs/study2_translation_a_diagnostics.md` 2026-10-10 (second entry) — **unaffected**: its paired fraction for `human_impact_max` depends only on which bins are defined, and on the real span the exclusion changes none (2026-10-18).
- `docs/study2_sweep_diagnostics.md` 2026-10-10 — **unmeasured**: the curves' correlation was estimated on L2 series that include both human-impact columns.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-18.

## 2026-10-20 — family 5's 95th-percentile arm ranks a bin's distinct KILL numbers, and the text names its estimator

**Status of analysis at time of amendment:** none on RNG data. The GCP archive's 2015–2026 RNG side has been unreachable since 2026-05-06. The GDELT side was read from the English-feed L1 on Atlas.
- **Found by:** the `study2/gdelt/clustering/` round. Lens 3 (invariants) raised I1: the arm ranked a bin's distinct *claims*, deduplicated on `(count_type, number, object_type, country_code)`, while `app:fam-impact` says it ranks "a bin's distinct `KILL` tolls". Lens 6 (conformance) raised F1: the text names no quantile estimator.
- **Verification:** measured over the full English span in `docs/study2_families_diagnostics.md` 2026-10-20, through the production scaffold, with a control that reproduces every figure the 2026-10-18 entry records for the arm as built.
- **Decided:** by the owner on 2026-10-20.
  - I1: the arm ranks the distinct numbers. The rejected alternative was keeping the claims and rewording the text to say so.
  - F1: the text names Hyndman & Fan's type 7, interpolated on the `log(1+·)` scale, and discloses the small-sample weight. The rejected alternative was type 1, the inverse empirical CDF.

**Sections affected:**
- `proposal_study2.tex` `app:fam-impact`:
  - Primary: the arm's sentence names its population and its estimator, discloses when the top toll keeps weight, and gives the reason for counting numbers;
  - "Reading the primary against the 95th-percentile arm": the gap figures are re-measured over distinct numbers;
  - Caveats: the fifth limit's residual tail is re-measured, and its earlier figures are marked as measured on the claims.

  Rebuilt in the same commit.
- `proposal_v2.tex` and `pre_registration.md` are not affected: Study 1 has no GDELT corpus.

**The finding and decision:**
- *Finding (I1):* one toll survives the claim deduplication as several claims when it is reported under several object types or countries, and the arm counted it once per variant. At full span, 36.0 % of the 22,056,414 (bin, number) pairs survive as more than one claim. The number of variants rises with the articles carrying the toll, from a mean of 1.02 at one article to 7.53 at eleven or more, at Spearman 0.788. So coverage multiplicity, which the deduplication exists to remove, came back into the arm through the variants.
- *Finding (F1):* the code uses numpy's default, Hyndman & Fan type 7, in the `log(1+·)` domain. Under it the top value keeps weight `1.05 − 0.05 n` in a bin of `n ≤ 20` distinct values, so "robust to a hyperbolic or mistyped top toll" held only from 21.
- *Measurement (`docs/study2_families_diagnostics.md` 2026-10-20):*
  - Ranking distinct numbers moves 99.22 % of bins, and 54.14 % of all bins by more than one `log(1+·)` unit, at Spearman 0.709 (detrended) against the claims reading. The median arm toll goes from 878 to 20,000.
  - The arm's bins beyond |z| = 20 go from 7,660 (2.02 %) to 5,643 (1.49 %), all of them in 2020–21.
  - The figures `app:fam-impact` quotes move: the median gap from 8.94 to 7.37, the share of bins above a 1-log-unit gap from 96.69 % to 95.96 %, and the Spearman ρ between the arms from 0.40 to 0.56. The max arm is the same under both readings.
  - The type-7 small-sample regime is 0.086 % of bins over claims and 0.75 % over numbers. Type 1 would have moved 75.23 % of bins, with a median |Δ| of 0.037 over all bins (Spearman 0.977 with type 7), and widened the |z| > 20 tail to 2.70 %. *(Corrected 2026-10-27 by the owner's decision, the `scripts/` round, chunk 4b, lens 2, C2: these read "moved 75.23 % of bins by a median 0.037" and "54.14 % of them". Both statistics were taken over all bins, a quarter of which type 1 leaves unmoved, so the moved bins' median is not measured; it lies between 0.037 and 1. Of the bins the numbers reading moves, 54.57 % move by more than one unit. The decision does not rest on either figure.)*
- *Decision:*
  - The arm is the 95th percentile, Hyndman & Fan type 7 on the `log(1+·)` scale, of a bin's distinct KILL numbers, after the anniversary filter and the year-toll exclusion.
  - The claim deduplication stays as it was, and the max arm is unchanged by construction.
  - The Translingual feed gets the same rule; its variant structure is not measured.

**In the same commit, adding nothing further to the protocol:**
- `clustering.cluster.kill_dedup_percentile` reduces the distinct numbers; its docstring records the population, the estimator and the small-sample weight.
- Tests: a toll under three variants counts once, at the kernel and through the family arm, each against a hand-computed type-7 value.
- The L2 golden corpus repeats the ordinary toll of 30 % of its KILL-bearing articles under another object type and country. No bin had carried one number twice, so the rule was a no-op on it. Only the corpus half of the reference moves. With the arm put back to ranking claims, `sal_human_impact_p95` moves on all three producer paths (`docs/optimization_ledger.md`).
- Registry: `s2-01c` records the decision.
- `docs/review_process.md`: the round's decided bullets.

**Measurements affected:**
- `docs/study2_families_diagnostics.md` 2026-10-20 — **basis**: the readings, the variants and the small-sample regime.
- `docs/study2_families_diagnostics.md` 2026-10-18 — **re-measured** in the 2026-10-20 entry. Its arm figures, 8.94, 0.400, 96.69 % and the 2.02 % tail, were measured on the claims and move to 7.37, 0.556, 95.96 % and 1.49 %. Its max-arm figures and its year-toll findings are unaffected.
- `docs/study2_families_diagnostics.md` 2026-10-17 — **superseded**: its arm figures were re-measured on 2026-10-18 and again on 2026-10-20.
- `docs/study2_families_diagnostics.md` 2026-08-08 — **superseded**: its gap figures were re-measured since.
- `docs/study2_families_diagnostics.md` 2026-06-13 — **unmeasured**: that day's family-5 smoke figures were taken on the claims, and were not re-run.
- `docs/study2_translation_a_diagnostics.md` 2026-09-19 — **unmeasured**: its per-family power read the real human-impact columns, the arm among them, as then built.
- `docs/study2_translation_a_diagnostics.md` 2026-10-09 (second entry) — **unaffected**: its per-family table reads `human_impact_max`, which ranks the same values under both readings.
- `docs/study2_translation_a_diagnostics.md` 2026-10-10 (second entry) — **unaffected**: its paired fraction for `human_impact_max` depends only on which bins are defined, and the rule changes no bin's definition.
- `docs/study2_sweep_diagnostics.md` 2026-10-10 — **unmeasured**: the curves' correlation was estimated on L2 series that include the arm.

**Status:** Study 2 has no pre-registration; `proposal_study2.tex` is its binding document. Recorded for provenance. Decided by the protocol owner on 2026-10-20.


## 2026-10-21 — the §6.8.5 control's Type-I arms draw streams no design measurement read, and §11 says when a measurement may share a control's streams; §6.6's power sentence names its calendar and grid

**Status of analysis at time of amendment:** none on the real archive. Every number below is from synthetic score-level fields.
- **Found by:** the `scripts/` review round, lens 1 (commitments), findings K1 and K3, 2026-10-20.
- **Verification:** `scripts/study1_phase4_stream_reuse.py`, recorded in `docs/phase4_diagnostics.md` 2026-10-21.
- **Decided:** by the owner on 2026-10-21 (K1). K3 corrects a description and decides nothing.

**Sections affected:**
- `pre_registration.md` §11 (the reproducibility seed gains a rule for the streams under it) and §6.6 (the constant rationale's power sentence).
- `proposal_v2.tex` is not affected. Its compute paragraph asks for one seed, which stands, and its Phase-4 paragraph gives the power figures without naming the construction they were measured on.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **K1: the gate re-read the design's selection data.**
   - The §6.6 design measurements drew their null and structured arms through the §6.8.5 control's own stream helper. M2 and M2b (`docs/phase4_diagnostics.md` 2026-10-08, both entries) and M4 (2026-10-09) did so through `scripts/study1_phase4_combined_design.py`; the weekday profiles and their visibility in Q (2026-10-07, second entry) through the two weekday scripts.
   - So replicate r of each was the field the gate's arm draws as its replicate r. Re-drawn, three replicates each of two arms reproduce the gate's 2026-10-16 records on the re-registered calendar, and M4's on the calendar before the repairs, bit for bit.
   - Over the eight arms the gate's p-values and M4's for the adopted test correlate at 0.976–0.991. 471 of the gate's 604 rejections at 0.01 are among M4's 558, where independent fields would share about 4.
   - The design was not chosen on these arms' Type-I alone: every remedy was calibrated on all 17 arms, and the reading rule chose on power and invariance. So the verdict is not shown wrong. But the 2026-10-16 (a) re-reads the selection data; it does not test the adopted design on data it was not chosen on.
   - §11 named the seed and its audit, not the streams under it, so neither the protocol nor the gate could tell.
2. **K3: §6.6's power sentence did not name its calendar or grid.** "The production construction" named the holdout and the gaps, which the power harness reproduces. Its events are the 409 headline events of the 2026-09-19 power calendar, on a 5,474-day grid of 782 weeks without padding (`scripts/study1_phase4_combined_power.py`). The registered calendar has 411 on the main set's 5,479 days, padded to 783 weeks. Two diagnostics sentences said the M3 and M4 power runs read M2's calendar.

**Decisions:**
1. **The rule (§11)** (the owner, 2026-10-21). A design measurement may draw a control's random streams only to reproduce that control's records. A control that gates a design chosen on a measurement draws streams that measurement did not read, fixed in code before any replicate. Its verdict echoes them, and the lock-in gate audits them with the seed.
2. **The re-run** (the owner, 2026-10-21). (a-i) and the seven (a-ii) arms are re-run for the adopted test on fresh streams: 101 for the null substrate, and 110–116 for the structured models in their registered order. They are fixed in this commit, before any replicate is drawn, and whatever they show is reported.
   - (a-iii), (a-iv), (b) and (c) drew no stream a design measurement read, so they are composed as recorded.
   - The fitted response is reused. It is a parameter of the score model that the design measurements also read; neither drew replicates from its archives.
   - The kNN archives' feature map is reused. It is an exact fit: its fitting points are drawn from the adoption measurement's seed (`phase4_knn_archives._MAP_SEED`), and fitted from three other seeds the coefficients differed by at most 5.8e-14 relative (corrected 2026-10-22 from "from any other … differ": three seeds were measured; the `scripts/` round's finding L6, chunk 2), so the draw carries no randomness a replicate reads. *(Added 2026-10-21, second entry: the `scripts/` round's finding K9, chunk 2; the owner's decision.)*
3. **The 2026-10-16 verdict is recorded as a re-read** in its diagnostics entry, and the gate now refuses it, since its echo states no streams.

**Correction (K3):** §6.6's sentence names its calendar and grid. The figures are not re-measured on the registered calendar.

**In the same commit, adding nothing further to the protocol:**
- **The streams.** `phase4_enrichment_control.DESIGN_MEASUREMENT_STREAMS` records the streams the design measurements read: 1 for the null substrate, 10–16 for the structured models. The design scripts now draw from it explicitly, so the fields they draw are the recorded ones. Each script reproduces its records at the commit its "Runs at" names. *(Corrected the same day, the `scripts/` round's lens 2, C1: this said the scripts "still reproduce their records". At HEAD only the weekday-visibility script does.)* `_STREAMS` gives the arms 101 and 110–116, and `TYPE_I_STREAMS` is the arms' table.
- **The record and the composition.** Each Type-I task record states its arm's stream. `phase4_control_run.compose` refuses a record that states none, or a stream other than its arm's registered one.
- **The gate.** The verdict echoes `type_i_streams`, and the lock-in gate's `PREREGISTERED_DEFAULTS` reads it with the seed. A verdict whose arms drew the design streams is refused, as is one that states none, like 2026-10-16's.
- **Tests.**
  - The two tables, typed from this entry.
  - An arm's replicate, drawn by hand from the stream the verdict states.
  - Compose refusing four records that are off their stream.
  - The gate refusing the 2026-10-16 echo and the design streams.
  - Each check's call site was broken in turn, and each break failed its test (five mutants).
- **Registry.** `s1-control-fresh-streams` is filed, implemented for §6.8.5, and `s1-rng-seed-scope` points to it.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-21 — **basis**: the reuse, measured from the records.
- `docs/phase4_diagnostics.md` 2026-10-16 — **superseded** for (a-i) and (a-ii), a re-read of the design's selection data that the gate now refuses. Its (a-iii), (a-iv), (b) and (c) stand and are composed with the re-run's arms.
- `docs/phase4_diagnostics.md` 2026-10-21 (second entry) — **re-run**. The eight arms on streams 101 and 110–116: every arm passes (52–98 rejections of 9,900, against 133), the verdict passes, and the gate reads it without a §6.8.5 finding. The fields are independent of 2026-10-16's (p-value correlations −0.016 to +0.022). Added the same day, when the re-run was composed.
- `docs/phase4_diagnostics.md` 2026-10-07 (second entry) — **unaffected**. The weekday profiles' numbers stand. Their scripts now draw the recorded streams explicitly. `scripts/study1_phase4_weekday_profiles.py` reproduces its records at `fd2f983`, the commit they name, and `scripts/study1_phase4_weekday_visibility.py` reproduces its table at HEAD. *(Corrected the same day, lens 2, C1: this said both reproduce theirs.)*
- `docs/phase4_diagnostics.md` 2026-10-08 — **unaffected**. M2's numbers stand. Its calendar sentence is corrected: M3's power runs read the 2026-09-19 power calendar on a 5,474-day grid (K3).
- `docs/phase4_diagnostics.md` 2026-10-08 (second entry) — **unaffected**. M2b's numbers stand, drawn as M2's were.
- `docs/phase4_diagnostics.md` 2026-10-09 — **unaffected**. M4's numbers stand. Its calendar sentence is corrected the same way for its power cells (K3).
- `docs/phase4_diagnostics.md` 2026-10-09 (second entry) — **unaffected**. The build's conformance compares two computations on one draw.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-21.

## 2026-10-21 (second entry) — Outcome 13 carries no §6.9 battery; its open wrap question is closed as decided; the real archive's day-of-year structure is reported beside §6.6; §6.6's era-calibration sentence names the test it read

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 2 (the Phase-4 library), lens 1 (commitments), findings K1, K2, K3, K7 and K9, 2026-10-21.
- **Decided:** by the owner on 2026-10-21 (K1, K3, K7, K9). K2 corrects a description and decides nothing.

**Sections affected:**
- `pre_registration.md` §7.4 Outcome 13 (the battery clause struck) and §6.6 (the constant rationale's calibration sentence; a reported diagnostic added to "Reported alongside").
- **Cascade into `proposal_v2.tex` §7.2** (Outcome 13 in "Named Outcomes", whose battery clause is struck), rebuilt in the same commit. *(This read §7.4 until 2026-11-06; the built proposal numbers Named Outcomes §7.2, and §7.4 there is a different section, so the cascade gate could not tell. The cascade itself was done.)* Its decision tree already applies the battery overlay to Outcomes 1, 4, 6, 8 and 12 only, and is unchanged.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **K1 (E1): §7.4 and §7.7 disagreed on Outcome 13's battery.** §7.4 Outcome 13 read "the §6.9 battery applied as for any other rejection leaf". §7.7 applies the battery overlay to "every one of those five rejection outcomes", 1, 4, 6, 8 and 12, and `gcpsig.supervised.outcome` follows it (`BATTERY_OVERLAY_OUTCOMES`; `battery_overlay_applies` is false for Outcome 13). Since 2026-08-16 the clause sat on the diagnostic's escalation branch; amendment 2026-10-10 retired the diagnostic, which made it unconditional, and its "Sections affected" did not name §7.7. Both sections are normative (`s1-outcome-precedence-normative`). The battery's §6.9.1–§6.9.4 coordinates stratify a Test-A rejection, which Outcome 13, by definition, has not got: the reason §7.7 routes a base Outcome 8 through §6.9.9 instead.
2. **K2: §6.6's constant rationale credited the replaced test's era calibration to the headline.** "On those archives the headline test shows no significant Type-I inflation" was written on 2026-09-25 for `full` alone under whole-day shifts, and carried unchanged into the adopted text on 2026-10-10, whose own "Measurements affected" marks that calibration unmeasured for the adopted test. "Not run on this route" was no longer true either: §6.8.5 (a) and the 20 calibration arms read the adopted test on weekly, diurnal and March-peaking structure singly. The adopted test's era readings are the highest of its arms: 98 of 9,900 at score level and 18 of 1,000 on kNN archives (`docs/phase4_diagnostics.md` 2026-10-21, second entry).
3. **K3: the open E1 of 2026-10-02 (K7) was decided without saying so.** It asked how a circular whole-week shift treats 5,479 days, and what "survive" means. Amendment 2026-10-10 Decision 3 pads the span with two unscored days to 783 whole weeks, so every shift keeps weekday, and retires the diagnostic, so an enrichment meeting the criterion survives it by construction. The registry still described K7 as waiting for the diagnostic to be built. One thing it named stays true, and was disclosed by the first entry of this day: §6.6's power figures were read on `scripts/study1_phase4_targeted_power.py`'s 5,474-day, 782-week grid, which needs no padding, while the test pads.
4. **K7: a diagnostic six records call owed had no home.** `docs/phase4_diagnostics.md` 2026-09-19 (second entry), 2026-09-20, 2026-09-23 and 2026-09-25, `docs/preregistration_design_notes.md` (2026-09-21) and `scripts/study1_phase4_fullrule_rescue.py` say a Phase-1 day-of-year diagnostic of the real archive is owed: whether it carries a fixed-date New-Year feature, against the tolerances those runs set. Nothing in the protocol or the registry named it.
5. **K9: §11's rule of this day read literally covers the kNN feature map.** The §6.8.5 (a-iii) kNN archives fit the §5.1 feature's monomial map on the adoption measurement's seed (`phase4_knn_archives._MAP_SEED`), a stream that measurement read. The fit is exact: production's coefficients are the `_MAP_SEED` fit bit for bit, and fitted from three other seeds they differ by 7.5e-15 to 5.8e-14 relative.

**Decisions** (the owner, 2026-10-21):
1. **Outcome 13 carries no §6.9 battery (K1).** The clause is struck from §7.4 Outcome 13 and `proposal_v2.tex`. §7.7 and the code are unchanged.
2. **K7 of 2026-10-02 is closed as decided** by amendment 2026-10-10 Decision 3 (K3). The trim-against-padding split of the power figures stays disclosed.
3. **The real archive's day-of-year structure is reported beside §6.6** (K7). A label-free Phase-1 profile by calendar date, pooled across the main set's years: the departure of 29 December – 4 January from the rest of the year, in the units of the design measurements' fixed-date model, against the tolerances they set for the replaced test. It decides nothing, since the exclusion is unconditional. Its construction is fixed in full before lock-in. Registry: `s1-phase4-day-of-year-diagnostic`, absent.
4. **The feature map joins the fitted response in this day's first entry's list of reused parameters** (K9). No record moves.

**Correction (K2):** §6.6's sentence names the test it read, and states the adopted test's era readings.

**In the same commit, adding nothing further to the protocol:**
- **Registry.** `s1-outcome-13-label-free-enrichment` becomes `implemented_unwired`: what its old note named as absent, the diagnostic and the escalation, no longer exist, and the routing is built and tested but composed by nothing. `s1-phase4-day-of-year-diagnostic` is filed. `s1-phase4-aggregate-enrichment`'s note no longer calls the §6.8 item 5 control and the pipeline calibration owed: §6.8.5 (a) discharged both, composed and passed (`docs/phase4_diagnostics.md` 2026-10-21, second entry).
- **The scripts.** `scripts/study1_phase4_targeted_power.py` gains a "Runs at" section: `run` and `evaluate` reproduce at HEAD on the pinned calendar, which `calendar` rebuilds only before `0f37ff4`.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-21 (second entry) — **basis**: the adopted test's era readings that K2's correction states.
- `docs/phase4_diagnostics.md` 2026-09-25 — **unaffected**. Its 1,200-archive calibration stands for the test it read, the replaced one; §6.6 now says so. Amendment 2026-10-10 already marks it unmeasured for the adopted test.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **unaffected**. Its harmonic evidence stands for the whole-day null it read, which §6.6 now states. It is also among the records that call the day-of-year diagnostic owed (K7), which this entry registers.
- `docs/phase4_diagnostics.md` 2026-09-20 — **unaffected**. Its tolerance for a fixed-date feature is one the new diagnostic is read against; nothing in it changes.
- `docs/phase4_diagnostics.md` 2026-09-23 — **unaffected**, as 2026-09-20: its tolerance for the unrepaired headline is the other.
- `docs/phase4_diagnostics.md` 2026-10-09 — **unaffected**. Its power cells on the 5,474-day grid stand, disclosed as such since this day's first entry; closing K7 changes no number.
- `docs/phase4_diagnostics.md` 2026-10-16 — **unaffected**. Its (a-iii) kNN records read the feature map K9 names; they reproduce as recorded.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-21.

## 2026-10-21 (third entry) — §6.8.5 (a-ii)'s structured models are registered at 1× the GCP-scale excess, which the measurement they were attributed to does not hold

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 2 (the Phase-4 library), lens 2 (claims), finding C2, 2026-10-21.
- **Decided:** by the owner on 2026-10-21.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 ((a-ii): the sizes stated) and Appendix A (a row for them).
- `proposal_v2.tex` is not affected: it states Phase 4's calibration contingency (§7.5) and neither the structured models nor their sizes.
- `proposal_study2.tex` is not affected.

**The finding.** §6.8 item 5 (a-ii) set the seven models' sizes only as "the adoption measurement's (`docs/phase4_diagnostics.md` 2026-09-20 to 2026-09-25)", and nothing else stated them. Enumerated from the three jobs in that range:
- era drift and the New-Year feature were read alone at 1× (`docs/phase4_diagnostics.md` 2026-09-23, 2026-09-25);
- December seasonality was read alone only at 0.3× (2026-09-20, 2026-09-23), and at 1× only inside the composite;
- weekly and diurnal structure were read only inside the composite;
- March-peaked seasonality was not read at all; its 1× is `seasonal_fixes`' (2026-09-19, second entry);
- the composite those runs read (`mix_1`) had neither March-peaked seasonality nor the New-Year feature, so the composite as registered was not read either *(added 2026-10-22, second entry: the `scripts/` round's finding L2, chunk 2)*.

Read as a record of where the sizes came from, the sentence was false for five of the seven *(corrected 2026-10-22, second entry, from "four": L2)*; read as the rule that set them, it was empty for March and ambiguous for December. `gcpsig.controls.phase4_fields.STRUCTURED_MODELS` has run every single structure at 1× since the control was built, and the composite all of them with bursts.

**Decision** (the owner, 2026-10-21): §6.8 item 5 states the sizes — each single structure at 1× the GCP-scale excess, the composite all of them together, with bursts — and records where each was read. Appendix A gains the row. No value, stream or verdict moves: the streams 110–116 key on the models' order, which is unchanged, and the §6.8.5 verdict was read at these sizes.

**In the same commit, adding nothing further to the protocol:** the 2026-09-26 entry's sentence is annotated, and `phase4_fields`' comment says what this entry says. The same lens corrected ten record sentences in `docs/phase4_diagnostics.md` and the scripts; none changes a number, a cut or a verdict (the round's write-up, §3).

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-21 (second entry) — **unaffected**. The verdict's (a-ii) arms were drawn at 1×, the sizes now stated.
- `docs/phase4_diagnostics.md` 2026-10-16 — **unaffected**. Its (a-iii) kNN archives carry the same models at 1×.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **basis**: the March-peaked model at 1×.
- `docs/phase4_diagnostics.md` 2026-09-20 — **basis**: December seasonality and the New-Year feature alone at 0.3×.
- `docs/phase4_diagnostics.md` 2026-09-23 — **basis**: era drift and the New-Year feature alone at 1×, and the design measurements' composite at 1×, which had neither March-peaked seasonality nor the New-Year feature *(corrected 2026-10-22, second entry, from "the composite at 1×": L2)*.
- `docs/phase4_diagnostics.md` 2026-09-25 — **basis**: era drift alone at 1× on fresh archives.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-21.

## 2026-10-21 (fourth entry) — Outcome 5's and (a-iv)'s Box–Pierce Q leave out a day with no scored window, scale each lag to its pairs, and report the count

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 2 (the Phase-4 library), lens 3 (invariants), finding I1, 2026-10-21.
- **Verification:** `scripts/study1_phase4_bp_missing_days.py`, recorded in `docs/phase4_diagnostics.md` 2026-10-21 (third entry).
- **Decided:** by the owner on 2026-10-21.

**Sections affected:**
- `pre_registration.md` §7.4 Outcome 5 (the statistic's treatment of a day with no scored window, and the outages sentence), §6.6 ("Reported alongside": the count), §6.8 item 5 ((a-iv): the count) and Appendix A (the Outcome-5 row).
- `proposal_v2.tex` is not affected: its Outcome 5 names "a Box--Pierce statistic over lags of one to seven days", and how the statistic treats a missing day is below that sentence's grain.
- `proposal_study2.tex` is not affected.

**The finding.** Nothing said how the Box–Pierce Q of Outcome 5 and of (a-iv) treats a day with no scored window. `gcpsig.anomaly.enrichment.box_pierce` left such a day (NaN in `daily_means`) out of each lag's sum but kept D, the days with a mean, as its scale and every one of them in the denominator. Scattered missing days therefore shrank each r_l by the share of pairs lost, and Q toward independence: with 10% of a stationary series' days missing at random its size against 18.42 was 0.0058, against 0.0130 with none missing, and a strong drift read Q = 0 with nine scattered days scored. §7.4's own sentence counts "clustered outages" among what makes Q large, while a whole day with no reporting egg enters as a missing day and cannot raise it. No synthetic field the bands were sized on, and none of the stored scan fields, has an empty day.

**Decisions** (the owner, 2026-10-21):
1. **The pair-normalised estimator.** Each lag's sum runs over the pairs of days that both have a mean and is scaled by D − l, the pairs a gap-free series of the D days has, over the pairs present. *(Corrected 2026-10-22: it is each lag's **squared** correlation that is scaled, which is what the code does and what the figures below measured; scaling the sum squares the factor and over-rejects under gaps. Amendment 2026-10-22.)* With no day missing the factor is exactly 1 and Q is the classical statistic bit for bit, so the bands 18.42 and 38.94 and every recorded Q stand. Q is unread when some lag has no pair. Measured: under 10% scattered gaps the null's rate above 18.42 is 0.0114, and a drift keeps its Q in proportion to the pairs the gaps leave.
2. **The count of days with no scored window is reported beside Q**, for Outcome 5 and for each (a-iv) replicate.
3. **§7.4's outages sentence is made exact:** a day with no scored window is left out, and an outage enters Q through the days it leaves partly scored.

**In the same commit, adding nothing further to the protocol:**
- **The code.** `box_pierce` is pair-normalised and refuses a lag with no pair (`cross_day_structure` then returns `None`). `enrichment.empty_days` counts the days, and the Phase-4 run (`structure_empty_days`) and (a-iv)'s `ScanFidelity.empty_days` report it; a verdict composed before carries `None`.
- **Tests.** The estimator transcribed in loops over a series with a missing day; the pre-amendment estimator, transcribed, equal to the new one bit for bit on gap-free series; nine valued days refused; the count through (a-iv) and through the Phase-4 run. Each call site was broken in turn (the scaling, the no-pair guard, and each report), and each break failed its test (four mutants).
- **Registry.** `s1-outcome-5-criterion` and `s1-phase4-enrichment-control` record the count.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-21 (third entry) — **basis**: the two estimators compared, bit-identical without missing days.
- `docs/phase4_diagnostics.md` 2026-09-26 — **unaffected**. The bands were sized on fields with no empty day, where the estimators agree bit for bit.
- `docs/phase4_diagnostics.md` 2026-09-26 (third entry) — **unaffected**, as the first: its 38.94 and 18.42 are read on gap-free fields.
- `docs/phase4_diagnostics.md` 2026-10-02 (third entry) — **unaffected**. Its re-measurement of Box–Pierce's null on the main set read gap-free fields. Its caveat on partly scored days is unchanged.
- `docs/phase4_diagnostics.md` 2026-10-07 (second entry) — **unaffected**. The weekday profiles' Q reads score-level fields with production's holdout, which leave no day empty.
- `docs/phase4_diagnostics.md` 2026-10-08 — **unaffected**, as 2026-10-07 (second entry): M2's Q column reads the same kind of field.
- `docs/phase4_diagnostics.md` 2026-10-16 — **unaffected**. Its (a-iv) replicates have 0 empty days each, read on Atlas from the stored scan fields.
- `docs/phase4_diagnostics.md` 2026-10-21 (second entry) — **unaffected**, as 2026-10-16: the verdict's (a-iv) Q are 10.444783, 2.090987 and 2.356149 under either estimator.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-21.

## 2026-10-21 (fifth entry) — §6.6's power sentence names two departures of its harness from production

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 2 (the Phase-4 library), lens 4 (seams), finding S1, 2026-10-21.
- **Decided:** nothing. This corrects a description; no rule, figure or cut changes.

**Sections affected:**
- `pre_registration.md` §6.6 (the constant rationale's power sentence).
- **Cascade into `proposal_v2.tex` §5.1** (the Phase-4 paragraph, which gives the same figures), rebuilt in the same commit.
- `proposal_study2.tex` is not affected.

**The finding.** §6.6 gives the adopted test's power "on the production construction — the holdout unscored, the production gaps", with 0.525 and 0.388 "against the same effects confined to each event's central window"; the proposal repeats the figures. The harness (`scripts/study1_phase4_combined_power.py`, M3 and M4) inherits two departures from the Phase-4 measurement library, each disclosed in a dated record and in neither binding sentence:
1. **The plant.** `scripts/study1_phase4_targeted_power.py` plants a concentrated effect at the centre of each event's first registered window. For 9 of the 12 multi-window headline events that is not §5.3's central window, which the `central` rule reads, so the concentrated cells are slightly understated: 0.002–0.003 of mean power (`docs/phase4_diagnostics.md` 2026-10-09).
2. **The corpus.** `scripts/study1_phase4_knn_aggregate.py` takes the kNN corpus from the archive before the effect is planted. About 5% of a production holdout would carry a spread effect, which lowers event windows' anomaly, so the figures slightly overstate power (2026-09-20; 2026-09-25, inherited by 1010189).

**Correction:** §6.6 and the proposal name both. The figures are not re-measured.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-09 — **basis**: the plant's cost, measured against §5.3's centre.
- `docs/phase4_diagnostics.md` 2026-09-20 — **basis**: the null-archive corpus, disclosed by the job that introduced it.
- `docs/phase4_diagnostics.md` 2026-09-25 — **basis**: the corpus disclosure, inherited by 1010189.
- `docs/phase4_diagnostics.md` 2026-10-08 — **unaffected**. M3's power cells carry both departures and say so through its harness's records; no number changes.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance.

## 2026-10-22 — Outcome 5's Box–Pierce estimator described as built; the Phase-4 score registered as kNN-Mean over squared variance-norm distances

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 2 (the Phase-4 library), lens 6 (conformance), findings F1 and F2, 2026-10-22.
- **Verification:** F1, `scripts/study1_phase4_bp_missing_days.py words`, recorded in `docs/phase4_diagnostics.md` 2026-10-22 (second entry); F2, `scripts/study1_phase4_knn_distance_form.py`, recorded in 2026-10-22.
- **Decided:** by the owner on 2026-10-22 (both).

**Sections affected:**
- `pre_registration.md` §7.4 Outcome 5 and Appendix A's Outcome-5 row (F1), and §6.6 step 2 (F2).
- `proposal_v2.tex` is not affected: it names a Box–Pierce statistic over lags of one to seven days, and a variance-normalised k-nearest-neighbour score, without either detail.
- `proposal_study2.tex` is not affected: its scan names a variance-normalised k-nearest-neighbour score and states no aggregation. Study 2's scorer is Study 1's.

**The findings.**
1. **F1 (E1): the binding words described a different Box–Pierce estimator from the one built.** Amendment 2026-10-21 (fourth entry), §7.4 Outcome 5 and Appendix A said each lag's *sum* is scaled by D − l over the pairs present. `box_pierce` scales each lag's *squared* correlation by that factor, which keeps every r_l at its gap-free null variance: under independent days a lag sum over n pairs has variance n·σ⁴ whatever the gaps, and this is Dunsmuir & Robinson's (1981) standardisation of Parzen's (1963) pair-normalised autocorrelation. Read literally, the words square the factor and over-reject. Re-run on 3,000 stationary series of 5,479 days per condition (`docs/phase4_diagnostics.md` 2026-10-22, second entry), the rate above 18.42 under the words' estimator against the code's: 0.0217 against 0.0130 at 10% of days missing at random, and 0.0730 against 0.0107 at 30% (the gap-free rate in the same run, 0.0160, is common to both). The figures the owner decided on (0.0114 at 10%) are the code's; the words transcribed it wrongly, in this entry's author's hand. No stored field has an empty day, so nothing recorded moves.
2. **F2: the score's aggregation over its k neighbours was unstated.** §6.6 step 2 named a "variance-norm-weighted k-nearest-neighbour distance" with k = 50. `KNNAnomalyScorer` averages Shao's squared distances; Angiulli & Pizzuti, cited for kNN-Mean, sum metric distances. The question was handed to the owner by the `study2/gdelt/anomaly/` round without a measurement. Measured at production geometry (`docs/phase4_diagnostics.md` 2026-10-22): rank correlation 1.00000 over 20,000 null queries, the top 1% shared at 0.995, and AUC equal to four decimals in three effect cells.

**Decisions** (the owner, 2026-10-22):
1. **F1: the words follow the code.** §7.4, Appendix A and the 2026-10-21 (fourth entry) record say each lag's squared correlation is scaled; the code, its tests and every figure are unchanged.
2. **F2: kNN-Mean over squared distances is kept and registered** in §6.6 step 2, with the departure from Angiulli & Pizzuti disclosed in the scorer.

**In the same commit, adding nothing further to the protocol:** `box_pierce`'s docstring states the form and cites Dunsmuir & Robinson (1981) beside Parzen (1963); its transcription test names the corrected oracle and is shown to kill the words' form (2.9% apart on its fixture; a mutant to that form fails it); `score.py` states the squared form; `docs/test_provenance_audit.md` §12.1 gains the Study-1 scorer's row and updates Box–Pierce's; the same lens's record corrections (F3–F5) are in the round's write-up.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-22 — **basis**: the two distance forms compared (F2).
- `docs/phase4_diagnostics.md` 2026-10-22 (second entry) — **basis**: the words' estimator against the one built (F1).
- `docs/phase4_diagnostics.md` 2026-10-21 (third entry) — **unaffected**. Its figures were computed by the code's estimator, which this entry's words now describe; its description of the estimator is annotated.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-22.

## 2026-10-22 (second entry) — §6.8.5's (a-ii) unit fixed at 0.334, and the composite's bursts stated

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 2 (the Phase-4 library), lens 8 (linear), finding L1, and the round's carried question on the unit, 2026-10-22.
- **Decided:** by the owner on 2026-10-22 (both).

**Sections affected:**
- `pre_registration.md` §6.8 item 5 ((a-ii): the unit's value and the bursts) and Appendix A (the structured-model sizes row).
- `proposal_v2.tex` is not affected: it states Phase 4's calibration contingency (§7.5) and neither the structured models nor their sizes.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **L1 (E1): the composite's bursts were sized in no binding text.** Amendment 2026-10-21 (third entry) replaced "The sizes are the adoption measurement's" with each single structure at 1× the GCP-scale excess and "the composite all of them together, with bursts". The bursts are not a single structure. Their rate, durations and excess — one per 30 days, a 6-h mean, 10× the unit — appeared in neither `pre_registration.md` nor this file, and the replaced sentence had been their only pointer, to the scripts. The 2026-09-26 entry's annotation, "1× for each", was false for them. Two constructions existed: `targeted_power` multiplied the excess once per overlapping burst, `phase4_fields` applies it once (the round's finding S4; overlaps cover about 3.3e-5 of archive seconds).
2. **The unit's value.** §6.8 item 5 defined the unit as the one the design measurements' models are multiples of, which is `targeted_power`'s literal `Z0 = 0.334`; `phase4_fields` derived it from §6.8.7's anchor, `gcpsig.controls.anchor.GCP_ANCHOR_Z0`. They agree today. An amendment of Z₀ would have moved the control's arms and not the definition, and `tests/controls/test_phase4_port_provenance.py` failed on that divergence without saying which side was right.

**Decisions** (the owner, 2026-10-22):
1. **The bursts are registered as built:** starts a Poisson process at one per 30 days, uniform over the span; durations exponential with a 6-h mean, clipped to the span; the network variance × (1 + 10·A_W) inside a burst, once where two overlap. The §6.8.5 verdicts were read on this construction.
2. **The unit is fixed at 0.334** — A_W = 0.334·√(2/900) on the per-second network variance, and 0.334/√900 and 0.334/√899 for the era's mean shift and lag-1 correlation — and does not follow an amendment of §6.8.7's Z₀. The structures are nuisance models, and the design measurements and the passed §6.8.5 verdict read them at this value; the (b) positive control is already anchor-independent. A Z₀ amendment that should resize them would say so, as a decision of its own.

**In the same commit, adding nothing further to the protocol:** `phase4_fields` carries the literal as `STRUCTURE_Z0` and no longer imports the anchor, and every value it derives is unchanged bit for bit. The provenance test pins the literal to `targeted_power`'s and checks that the module reads no anchor; a mutant that reads it again fails. The 2026-09-26 entry's annotation is completed. The same lens's finding L2 is corrected in the 2026-10-21 (third entry) record and §6.8 item 5's annotation: the design measurements' composite (`mix_1`) had neither March-peaked seasonality nor the New-Year feature, so the composite as registered was not read either, and the replaced sentence was false for five of the seven, not four.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-21 (second entry) — **unaffected**. Its composite arm drew these bursts on `phase4_fields`' construction, with the unit at 0.334.
- `docs/phase4_diagnostics.md` 2026-10-16 — **unaffected**. Its (a-iii) kNN archives carry the same bursts and unit.
- `docs/phase4_diagnostics.md` 2026-09-19 (second entry) — **basis**: `targeted_power`'s unit and burst model, set there and read in its Part C.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-22.

## 2026-10-22 (third entry) — §6.8.4's float64 bit-exactness is bounded to the §9.1 grid, and its driver refuses a c off it

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 3, lens 4 (seams), finding S2, 2026-10-22.
- **Decided:** by the owner on 2026-10-22.

**Sections affected:**
- `pre_registration.md` §6.8 item 4 (the float64 sentence of the paragraph on c).
- `proposal_v2.tex` is not affected: it states neither the XOR-ablation control's c nor its float64 behaviour.
- `proposal_study2.tex` is not affected.

**The finding.** §6.8 item 4 said §6.8.4's verdict "is bit-exact for c a power of two" (amendment 2026-09-27, second entry). φ-scaling multiplies level n's Gram matrix by c²ⁿ, so a power of two small or large enough takes a level out of float64's range. At c = 2⁻³⁰⁰, level 2's c⁴ = 2⁻¹²⁰⁰ is below the smallest positive float64, 2⁻¹⁰⁷⁴: levels ≥ 2 read zero, every permutation ties, and substrate (ii) fails. The gate audits no c for §6.8.4 (amendment 2026-09-25, eighth entry), so it would read that FAIL as demoting Outcomes 1, 4, 6 and 12. The runner refused only a non-finite or non-positive c. No registered c is near the edge: the §9.1 grid's powers of two scale level 5 by 2⁻²⁰ to 2¹⁰, and its driver passes 0.5.

**Decision** (the owner, 2026-10-22): the sentence is bounded to the powers of two at which no level under- or overflows, every one on the §9.1 grid, with the arithmetic that shows the edge; and `scripts/study1_xor_verdict.py` refuses a `--c-phi` off `LOCKED_PHI_C_GRID` before anything runs. No rule changes: §6.8.4 still names no c, and the gate still audits none for it.

**In the same commit, adding nothing further to the protocol:** the runner's comment on its c guard and the driver's docstring say the same; a driver test refuses c = 0.75, 2⁻³⁰⁰ and 4 before any run. The same lens's other four findings are in the round's write-up (§4).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-09-25 (second entry) — **unaffected**. Its c were 0.25, 0.5, 1, 1.5 and 3, all on the grid.
- `docs/phase6_diagnostics.md` 2026-09-27 (second entry) — **unaffected**. It measured c on the grid.
- `docs/phase6_diagnostics.md` 2026-10-01 (second entry) — **unaffected**. The production verdict ran at c = 0.5.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-22.

## 2026-10-23 — §6.8.4's selection probability names its event; the magnitude selection's replicate floor is listed; the bars read on a maximum disclose their effective level

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `scripts/` review round, chunk 3, lens 6 (conformance), findings F1, F3 and F4, 2026-10-22.
- **Decided:** by the owner on 2026-10-23 (all three).

**Sections affected:**
- `pre_registration.md` §6.8 item 4 (the 2026-10-01 parenthetical: F1, and F3's note), §6.8's replicate counts (the floors list: F3; the disclosure after its first sentence: F4) and Appendix A's derived-floors row (F3).
- `proposal_v2.tex` is not affected: it names the visibility bar, and neither the replicate floors nor how a bar is read over grid points.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **F1: the probability named the wrong event.** §6.8 item 4 said the edge run's 358 of 400 at k = 31 was "a draw that low", with probability 0.059 at a true 0.920. A draw of 358 or fewer has probability 0.041 at the pooled 0.9204; 0.059 is the chance of a draw below 0.90, 359 or fewer, which is the event that made the single-draw rule step up. The number was the argument's; the words were not.
2. **F3: the magnitude selection's floor was not listed.** The replicate rule (amendment 2026-09-25, eighth entry) asks n ≥ 100·max/min of a rate read against a cut: 900 against 0.90, which `calibration_utils.replicates_for_cut(0.90)` returns. The magnitude rule registered the next day read a single n = 400 draw against 0.90. The 2,400-simulation basis of 2026-10-01 meets the floor, but the text disclosed that change only as made after the edge run was seen, and the floors list named only §6.8.4's 0.80 pass rule.
3. **F4: two bars are read on a maximum.** The floors resolve one rate against one cut. The generator-(iii) separation fails if any of 11 grid points' Phase-5 rates, each at 900 replicates, exceeds 0.10, and the §6.8(v) visibility bar does the same over 7 points of Test A. For a flat true rate the 11-point rule passes half the time at 0.086, and fails a true 0.09 with probability 0.80; the 7-point rule passes half the time at 0.088. These follow from the binomial distribution in closed form (P(pass) = F(90; 900, p) to the power of the number of points). Both errors are conservative, and at the rates expected, near α, both pass with probability about 1. Neither gate has run.

**Decisions** (the owner, 2026-10-23):
1. **F1:** the sentence names the event and the rate: "a draw below 0.90 (359 of 400 or fewer) has probability 0.059 at the pooled 0.9204". The 2026-10-01 entry and its record are annotated.
2. **F3:** the floors list and Appendix A gain "§6.8.4's magnitude selection 900, met by the registered 2,400", and §6.8 item 4 notes that the n = 400 basis was under it, so a reader sees that a rule registered before the edge run already required the larger basis.
3. **F4:** both rules stay as registered, and §6.8's replicate counts disclose that a bar read on the largest of several estimates is effectively lower, with each rule's effective level. No rule changes.

**In the same commit, adding nothing further to the protocol:** the same lens's F2 and F5 correct two sentences of `docs/phase6_diagnostics.md`, and `xor_ablation`'s docstring cites Romano (1990) and Chung & Romano (2013) for the level-1 permutation test's validity at equal sizes under unequal spreads (the round's write-up, §4).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-01 — **unaffected**. Its figures stand; its "at a true 0.920" is annotated to 0.9204.
- `docs/phase6_diagnostics.md` 2026-10-01 (second entry) — **unaffected**. The verdict ran at the registered magnitudes, selected on the 2,400 basis.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-23.

## 2026-10-30 — §7.8-D3's anchor quarantine names the calibration code; §6.8.6's gate-validation carries the 2026-07-29 correction

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the review round over the rest of `controls/`, chunk 1, lens 1 (commitments), findings K1 and K2, 2026-10-29.
- **Decided:** by the owner on 2026-10-30 (both).

**Sections affected:**
- `pre_registration.md` §7.8 item D3 (its code-level sentence: K1) and §6.8.6 (the gate-validation paragraph: K2).
- `proposal_v2.tex` is not affected: its Phase-6 genuineness-gate item names the gate's subsets and rule, and neither the gate's validation nor where the anchors may be imported.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **K1: the quarantine's boundary was a directory that holds real-data code.** D3 said no module outside "the `controls/` calibration subtree" imports the anchors, and `tests/controls/test_anchor_quarantine.py` walked from every `src/gcpsig/` module outside `controls/`. Two modules inside it run on the main set: `controls/runners/phase4_anomaly_scan.py`, Phase 4's main-set run, and `controls/genuineness.py`, §6.8.6's gate. Neither was a root, and nothing outside `controls/` imports either, so nothing walked them. A simulated anchor import in the runner passed the test. `scripts/` was never walked: 29 calibration and measurement scripts reach the anchor *(30: one more, `study1_phase4_combined_power.py`, reaches it by importing a listed script, which the widened test first did not follow; found the same day by the round's lens 2, C1, and the test now follows a script's imports of other scripts; 34: four calibration jobs, `.pbs` files under `scripts/hpc/calibration/`, reach it through their inline Python, which the test did not read; found the same day by lens 3, I1, and the owner decided that a job file's inline Python counts, so the test walks `.pbs` and `.sh` files and every import form a script uses)*, and the owed real-data driver (registry `s1-phase4-run-driver`) will be a script. Nothing leaks today; the property D3 commits to was not what the test enforced.
2. **K2: the 2026-07-29 correction never reached §6.8.6.** That entry corrected the gate-validation paragraph's concentrated arm to a single-egg mean shift, with the trigger required to be that egg, and added a note that the egg axis cannot trigger with fewer than 10 active eggs. Its commit changed `amendments.md` and the registry only. §6.8.6 kept the generator-(ii) arm the entry measured as unable to produce a rejection, and "the build is a follow-up chunk", though the control (`gcpsig.controls.genuineness_control`) was built the same day.

**Decisions** (the owner, 2026-10-30):
1. **K1:** the test widens and D3 names the boundary. The two main-set modules are roots of the walk, as every module outside `controls/` is. `scripts/` is walked too, and a script may reach the anchor only if the test lists it as a calibration or measurement script; the list is exact (each entry exists and reaches the anchor), so a real-data driver is quarantined by default. D3's code-level sentence now says this, with a dated note of what it read. Registry `s1-anchor-quarantine` is widened to match.
2. **K2:** §6.8.6 takes the 2026-07-29 entry's own wording for both arms and its network-size note, and "build deferred" becomes "built, not wired", with a dated note. The control gains its own registry entry (`s1-genuineness-gate-validation`, `implemented_unwired`), and `s1-genuineness-gate`'s "NOT built" is corrected. Whether the control's verdict requires the trigger to be the carrier egg, as the corrected text says, is handed to the round's chunk 3: today only its test asserts it.

**Measurements affected:** none. K1 changes which modules a structural test walks and no number; K2 carries text an earlier entry decided, and the control's construction is unchanged.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (second entry) — §6.8.7 describes its sources as they read: Bancel's Test 3, the "exact" relation, and each anchor's event set

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the review round over the rest of `controls/`, chunk 1, lens 6 (conformance), findings F1, F2 and F3, 2026-10-30, each re-run against the hash-pinned sources in hand (`docs/references/bancel_anchor_provenance.md` §1).
- **Decided:** by the owner on 2026-10-30 (all three).

**Sections affected:**
- `pre_registration.md` §6.8.7 (the two anchor bullets and the model-dependence disclosure: F1, F2, F3) and §7.8 item D3(b) (F1).
- `proposal_v2.tex` is not affected: its bracket sentence (§5.1, the Phase-6 synthetic-injection item) gives ξ₀ and Z₀ and their definitions, and makes none of the three claims: no event set, no "exact" relation, no uniform reading.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **F1: the field reading was described as uniform, and the source measures it bursting.** §6.8.7 said that under Bancel's M_F the correlation "is sustained and uniform over the hours-long registered period". Bancel 2015 states the first-order models' effect sizes as constant (p. 8), and of the field model that it "allows for local fluctuations in the RNG output even if the field average is constant" (p. 12). His Test 3, the autocorrelation of the pair correlations ξ_ij(t)ξ_ij(t+L), gives 2.1×10⁻⁵ at lag 1 s (Z = 3.02; Z = 2.22 on the post-2006 data, the score he retains because the lag was chosen in 2006), with "a positive, persistent autocorrelation … for ~ 8 to 10 minutes" (pp. 13–14). Every generator this protocol calibrates on draws its seconds independently, so for each the statistic is ρ²: 1.8×10⁻⁹ at ξ₀ and 2.9×10⁻⁷ at ρ_w(30, 900 s), against which the source's value is about 11,600× and 71×. If the effect is real it is concentrated in bursts, and every power figure here is measured on injections uniform in time. Nothing in the repository mentioned Test 3.
2. **F2: the "exact" relation was the other one.** §6.8.7 called Bancel 2015's Z = ξ·√(T·N(N−1)/2) "exact" and the (N−1) form of Eq. 4.10 a convention within 2% of it. Bancel's relation is exact for his pair-product statistic; Z₀ = 0.334 is the GCP's event Z, the normal score of the network-variance χ² (Bancel & Nelson 2008 p. 10). Under that statistic, at the code's ρ_w the expected event Z is 0.3322, 0.5% below Z₀, at N = 30 and at N = 65 (T = 900 s, quadrature); at Bancel's ρ it is 0.3266 (−2.2%) and 0.3296 (−1.3%). The code was right, and the sentence named the wrong form exact.
3. **F3: the anchor values pair three event sets.** §6.8.7, the 2026-07-10 entry and the provenance record read "ξ₀ = 0.000043 = 4.26×10⁻⁵ alongside Z₀ = 0.334". Z₀ = 0.334 is the formal result on 439 events (pp. 1, 8); 4.26×10⁻⁵ is the value on the reduced set of 381 events, which p. 11 pairs with Z₀ = 0.33; Table 1's ξ̄ = 0.000042 is on the 356 standard-analysis events, whose mean event Z is 0.34. The k-free cross-check, ξ₀·√(2.1×10¹⁰/356) = 0.330, holds for p. 8's 0.000043; 4.26×10⁻⁵ gives 0.327. No registered value moves: at the alternatives ρ_w changes by +1.8% to −1.2%, and stays above ρ\* = 4.11×10⁻⁴.

**Decisions** (the owner, 2026-10-30):
1. **F1: disclosed now, measured before lock-in, not gated.** §6.8.7's ξ₀ bullet gives Bancel's own description of the field model and Test 3's figures with his caveat; the model-dependence disclosure says every power figure is measured on injections uniform in time and that power against bursts is unmeasured in either direction; D3(b) names the condition. Before lock-in, power against a burst-shaped injection at the same per-window Z₀ is measured and recorded as a dated diagnostic; whatever it shows, it gates nothing, and a gate would need its own amendment. Registered as `s1-burst-shape-power-disclosure` (absent). The owner chose this over a registered §9.2 burst arm read by the lock-in gate, since Test 3 is one statistic at Z = 2.22 with a lag chosen after looking, and a gate would tie lock-in to an effect shape fitted to it.
2. **F2:** §6.8.7's convention sentence names the statistic each relation is exact for and gives the measured differences, with a dated note; `anchor.py` says the same, and a test pins ρ_w's expected event Z against Z₀ at N = 30 and N = 65, where the transcription test only re-typed the formula.
3. **F3:** each value names its event set and page in §6.8.7, the provenance record and `anchor.py`, and the 2026-07-10 entry's cross-check carries a dated note of the figure it holds for. The values stay.

**Measurements affected:** none. All three change how §6.8.7 describes its sources, and no construction, value or recorded number; the burst measurement F1 owes is new, and is not yet a dated entry.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (third entry) — §6.8.7's burst measurement adds the fluctuation Test 3 implies, on the 11-point grid

**Status of analysis at time of amendment:** none on the real archive; the measurement is designed, not built or run.
- **Found by:** the design of the measurement the second entry owes (`docs/preregistration_design_notes.md` 2026-10-30), 2026-10-30.
- **Decided:** by the owner on 2026-10-30.

**Sections affected:**
- `pre_registration.md` §6.8.7 (the model-dependence disclosure's sentence on the measurement).
- `proposal_v2.tex` is not affected: it names no measurement of the injection's time structure.
- `proposal_study2.tex` is not affected.

**What the design found.** The second entry owed power "on a burst-shaped injection at the same per-window Z₀". Checking what Test 3 can fix, no burst carrying the mean reproduces its lag-1 figure. With the whole Z₀ in one 900-s window, the most concentrated delivery, a single 2-s burst at ρ = 0.244, gives 1.24×10⁻⁶ over a 48,050-s registered period, 1/17 of Bancel's 2.1×10⁻⁵. With ξ₀ as the period's mean it takes about 2 burst-seconds at ρ ≈ 0.99. A zero-mean fluctuation of the correlation does reproduce it: a stationary AR(1) with lag-1 correlation 0.414 and SD 7.12×10⁻³ costs 0.05 to 0.25 in event-Z variance at 30 to 65 eggs, against the 0.198 that Bancel's Table 1 shows. It holds the per-window Z₀ in expectation, not exactly; each window's mean varies with SD 3.7×10⁻⁴ about it.

**Decision** (the owner, 2026-10-30): the measurement includes that fluctuation beside three bursts carrying the mean (600, 60 and 3 s) and the uniform control, on the registered 11-point grid rather than three magnitudes, at seed 2026103001, with the design note's reporting rule. §6.8.7's sentence says so, with a dated note of what it read. The measurement still gates nothing.

**Measurements affected:** none. It changes what an owed measurement covers, and no construction or recorded number.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (fourth entry) — §6.8.5 (a-ii)'s single structures' shapes registered as built; the GCP-scale unit names the statistic it puts at 0.334

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the review round over the rest of `controls/`, chunk 2, lens 1 (commitments), findings K1 and K4, 2026-10-30.
- **Decided:** by the owner on 2026-10-30 (both).

**Sections affected:**
- `pre_registration.md` §6.8 item 5 ((a-ii)'s unit sentence: K4; its shapes: K1) and Appendix A's "§6.8.5 structured-model sizes" row (K1).
- `proposal_v2.tex` is not affected: it names the Phase-4 enrichment control and none of its structure models' units or shapes.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **K1: the single structures' shapes were in no binding text.** §6.8 item 5 and Appendix A registered each (a-ii) single structure's size, 1× the GCP-scale excess, and the composite's bursts in full (2026-10-21, third entry; 2026-10-22, second entry), but not what each structure is. The weekly structure's weekend +1 and weekday −0.4, the diurnal cosine's peak at 00:00 UTC, the seasonal peaks at days 355 and 80 over a 365.25-day year, the New-Year feature's 29 December – 4 January, and the era's one draw per calendar year were defined only in `controls/phase4_fields.py`. The record had said so (`docs/phase4_diagnostics.md` 2026-10-07: "nothing in the protocol fixes the shape"), and §6.6 reads "a tenth of the modelled weekend shape's size". The port's shapes equal the adoption measurement's (`study1_phase4_targeted_power.build_structure`, `study1_phase4_seasonal_fixes.extra_multiplier`), but its provenance test pinned only the unit, the bursts and the map seed: each of six probed shape changes passed it. The era arm sits nearest its line (98 of 9,900 against a fail-at of 133, 2026-10-21, second entry), and its timescale, the calendar year, was unregistered.

2. **K4: the unit's sentence named no statistic.** A_W = 0.334·√(2/900) "puts z = 0.334 in one 900-s window" exactly under the linear standardisation (χ² − T)/√(2T), where the code's comment states it. Under the GCP's event Z, the normal score of that χ², it gives 0.332, which is 0.5% lower, by quadrature at N = 30 and N = 65. This is the same distinction as this day's second entry, F2, in §6.8.7: A_W = (N − 1)·ρ_w(N, 900 s) exactly at both N.

**Decisions** (the owner, 2026-10-30):
1. **K1:** the shapes are registered as built in §6.8 item 5 and Appendix A's row, with a dated note. `tests/controls/test_phase4_port_provenance.py` now pins them against the adoption measurement's source by `ast`. A test through `structure_covariates`, the runner's entry point, takes the registered formulas as its oracle. No value, stream or verdict moves.
2. **K4:** the sentence names the linear standardisation and gives the event-Z figure, with a dated note; a test pins both.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-07 — **unaffected**. Its remark that nothing in the protocol fixes the weekly shape is answered; its numbers were measured on the shapes now registered.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (fifth entry) — §6.8.5 (a-i)'s field carries the scan's shared seconds, not the scan's own correlation; §6.6's per-event SD is the modelled one

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the review round over the rest of `controls/`, chunk 2, lens 2 (claims), finding C1, 2026-10-30.
- **Decided:** by the owner on 2026-10-30.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 ((a-i)'s substrate sentence) and §6.6 (the per-event statistic's standardisation).
- `proposal_v2.tex` is not affected: it names neither (a-i)'s substrate nor the Phase-4 enrichment's per-event standardisation.
- `proposal_study2.tex` is not affected.

**The finding.** §6.8 item 5 said (a-i)'s null substrate is "a stationary score field with the scan's overlap correlation", and §6.6 standardised each event's sum "by its null standard deviation". Both read the overlap as the shared-seconds fractions, lag-1 2/3 and lag-2 1/3 at the 300-s stride, which is what (a-i)'s field carries and what §6.6's SD counts. The real scan's kNN score answers the shared blocks less than linearly. On the three fidelity replicates it reads lag-1 0.593 and lag-2 0.265, identically in each (`docs/phase4_diagnostics.md` 2026-10-07). That measurement post-dates both sentences, which were written 2026-09-26 and 2026-10-10, and was carried into neither. Re-read on 2026-10-30 with (a-iv)'s own lag reader: (a-i)'s field on the main-set grid gives 0.6655–0.6668 and 0.3318–0.3341 over three draws, and the 2026-10-21 verdict's real-scan replicates give 0.5921–0.5933 and 0.2641–0.2653.

No verdict moves. The week-shift null is exact under any stationary correlation, so (a)'s Type-I does not depend on which overlap the field carries. (a-iv) reads the real scan itself and already reports its lag-1 and lag-2 against 2/3 and 1/3. The SD only weights events: against the scan's correlation, an event's modelled SD is 3.6% (a 3-window run) to 5.1% (long runs) too large (2026-10-07).

**Decision** (the owner, 2026-10-30): reword, with a dated note in each place. §6.8 item 5 names the overlap as the scan's shared seconds and gives the real scan's 0.593 and 0.265, which (a-iv) reports. §6.6 calls the SD the modelled one and states the 3.6–5.1% overstatement and that it changes only the weighting. `controls/phase4_fields.py`'s docstring says the same. No construction, value, stream or verdict moves.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-07 — **basis**. Its lag-1 and lag-2 figures and its 3.6–5.1% SD overstatement are what the reworded sentences now cite.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (sixth entry) — §6.8.5 (a)'s holdout: each replicate draws its own, and the real test is read at the scan's one draw

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the review round over the rest of `controls/`, chunk 2, lens 3 (invariants), finding I3, handed on by lens 2, 2026-10-30.
- **Decided:** by the owner on 2026-10-30.

**Sections affected:**
- `pre_registration.md` §6.8 item 5 ((a-i)'s substrate sentence).
- `proposal_v2.tex` is not affected: it does not describe the Phase-4 control's holdout.
- `proposal_study2.tex` is not affected.

**The finding.** §6.8 item 5 says (a-i)'s field carries "a uniform 10% holdout drawn as the scan draws it". The rule is the scan's, but the realisation is not. `production_keep_mask` draws a fresh holdout for each replicate from that replicate's stream. The scan draws one, from `SeedSequence(RNG_SEED)`, shared by the real run and every real-scan replicate. The sentence reads either way. So (a) measures the size averaged over holdouts, and the real test is read at one realisation, H*.

**The measurement** (`docs/phase4_diagnostics.md` 2026-10-30). 2,000 (a-i) fields on the main-set grid and the registered calendar were each read at H* and at a fresh holdout. The headline rejects at 0.01 in 14 of 2,000 at H* and 16 of 2,000 fresh, against 20 expected. The paired two-sample K–S reads p = 0.96. The exact variance of T at the calendar under H*, on (a-i)'s model field, is 1.00687, inside the shifts' 1.00618–1.00821. The one-sided 95% upper bound on the size at H* is 0.0109, below (a)'s line of 133 in 9,900, or 0.0134.

**Decision** (the owner, 2026-10-30): keep it as built. §6.8 item 5 says each replicate draws its own holdout and that the real test is read at one, with a dated note. The size at H* is bounded by this measurement statistically, at 2,000 replicates and one holdout, and not exactly. No construction, value, stream or verdict moves.

**Measurements affected:**
- `docs/phase4_diagnostics.md` 2026-10-30 — **basis**.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (seventh entry) — §6.8.6's instrumental sliver is chosen on integrity, not leverage; a below-floor rule; the gate-validation gets a pass rule and a §10 row

**Status of analysis at time of amendment:** none on the real archive. The gate is unwired, and no recorded result depends on it.
- **Found by:** the review round over the rest of `controls/`, chunk 3, lens 1 (commitments), findings K1, K2, K3, K5, K6 and K8, 2026-10-30.
- **Decided:** by the owner on 2026-10-30 (K1, K2, K5, K6, K8).

**Sections affected:**
- `pre_registration.md` §6.8.6 (axes 3 and 4, the decision rule, admissibility, rationale, gate-validation, reporting), §7.4 Outcome 7, §7.7 (the gate paragraph), §10 (the map), and Appendix A (the trigger cap row; four new rows).
- **Cascade into `proposal_v2.tex` §5.1** (Phase 6's genuineness-gate item) **and §7.2** (Outcome 7 in "Named Outcomes"), which named the leverage-decile: both now name the worst-integrity tenth of the flagged tertile, from at or above the floor to below it, rebuilt in the same commit.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **K1: the leverage subset fired on a uniform effect.** §6.8.6's instrumental trigger chose windows by leverage on the Test-A statistic. A GCP-scale effect is a third of a window's SD, so the windows that look strongest are mostly noise, and removing them collapses a perfectly uniform effect. Separately, the validation's "§9.2 magnitude" put the uniform arm at the floor's own median, so half of replicates failed before anything was removed. Five sentences (§6.8.6's decision rule, Outcome 7, `proposal_v2.tex` twice, amendment 2026-07-08) list the decile *inside* the flagged tertile as the trigger; §6.8.6's admissibility and rationale sentences and the registry's statement let the global decile trigger too.
2. **K2: no rule below the floor.** ES_full ≤ 0 raised, on about 60% of nulls (121 of 200), though §6.8.6 runs "regardless". Between 0 and the floor the worst year's leave-out was already below it on all 144 sub-floor replicates, so the gate triggered with nothing dropped and routed a distributed sub-floor effect to Outcome 7. §7.2's Suggestive-confirmation cell is such a case, so "Outcomes 1/6 presuppose clearing it" was false of it.
3. **K3: the report §6.8.6 requires did not exist.** One verdict over all axes and no per-axis field, so a gate that could not trigger read as survived, which §4.3 item 2 forbids. The registry counted it as built.
4. **K5: the roster was the caller's.** One subset per axis of any share satisfied the check, and an egg left off the list read as survived. Neither the flagged tertile's composite of three metrics nor the decile's base was defined.
5. **K6: a failed validation had no consequence.** §10's map had no row, so lock-in could pass with it never run.
6. **K8: code-only specifics.** The structure response's design and (b)'s grids and read rule could not be recovered from the protocol.

**Decisions** (the owner, 2026-10-30):
1. **K1:** the sliver is the worst tenth of the flagged tertile on the §6.9.4 metrics. The global temporal leverage decile is reported and cannot trigger. The validation's uniform arm moves to 2ρ_w.
2. **K2:** a trigger needs ES_full ≥ the floor. Below it, or with no admissible subset, the gate reports and its verdict is `not_applicable`. A §7.2 rejection below the floor keeps its route and is reported as a mixed pattern.
3. **K5:** the composite is the mean of a window's three ranks, and the sliver a tenth of the tertile: 15 of 450 windows, 3.3% of the evidence.
4. **K6:** a §10 row, a verdict and a gate read; a failure demotes Outcomes 6 and 7. The validation reads 200 replicates, each half holding in at least 190, the carrier a 0.1-SD shift.
5. **K8:** two Appendix A rows, as built.

K3 follows from K2 and needed no decision of its own. The code carries all of it except the real-data builders of the integrity metrics, and re-matched baselines for a real leave-out, which `s1-genuineness-gate-subset-roster` records as owed. *(False of Decision 2 as written: the third verdict routed as a survival until the eighth entry, finding C1.)* *(This named the validation's runner, its verdict and the §10 row's read as registered `absent` too. They were built the same day, `s1-genuineness-gate-validation-verdict`, and the verdict is not yet run: it needs §9's floor and c.)*

**Disclosed, not resolved.** Near the floor the gate is noisy whatever chooses the sliver: a uniform effect triggers on a calendar year in 28 of 163 replicates clearing the floor at ρ_w and 38 of 92 at ρ\*, and in 0 of 200 at 1.5ρ_w and above. A sliver-carried effect triggers only if the metrics flag most of its windows. §6.8.6 states both. Moving the floor was not proposed and is not licensed by this measurement.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-30 — **basis**.

**A dated note on this day's first entry:** the anchor quarantine's exact list is now 36. `scripts/study1_genuineness_sliver.py`, this entry's measurement, and `scripts/study1_genuineness_validation.py`, its control's driver, reach the anchor through ρ_w and the set-level simulator.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (eighth entry) — a rejection §6.8.6's gate has no verdict on reaches no named outcome; five sentences corrected

**Status of analysis at time of amendment:** none on the real archive. The gate is unwired, and no recorded result reads this routing.
- **Found by:** the review round over the rest of `controls/`, chunk 3, lens 2 (claims), findings C1–C6, 2026-10-30.
- **Decided:** by the owner on 2026-10-30 (all six).

**Sections affected:**
- `pre_registration.md` §6.8.6 (the not-applicable case, the reason for 10%, the gate-validation's code note), §7.4 Outcome 1 and §7.7 (the gate paragraph).
- **Cascade into `proposal_v2.tex` §5.1** (Phase 6's genuineness-gate item): "if none does, it survives as genuine" held of an effect below the floor. It now says the gate has no verdict there, rebuilt in the same commit. The proposal's Outcome 1 already requires a clean rejection, which clears the floor, so it needs no change.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **C1: the third verdict routed as a survival.** The seventh entry made `not_applicable` a legitimate reading of a rejection and left `assemble_base_outcome` alone, so it returned Outcome 1, 4, 6 or 12 on those inputs, on 320 of the assembly's 7,200 cells, Outcome 6 with a basis reading "gate survived". §7.4 gave Outcomes 4, 6 and 12 a gate conjunct and Outcome 1 none, and §7.7 said both "the base pattern stands" and "reported as a mixed pattern".
2. **C2: the proposal's complement stayed universal.** The seventh entry tightened "drops the effect from at or above the floor to below it" and left "if none does, it survives as genuine". Below the floor no removal can do that, so the sentence declared survival, the misreading K2 closed.
3. **C3: "clean Phase 5" names no §7.2 cell.** Phase 5 is not an input to §7.2. The cell is A marginal, B×C class P, Test D robust.
4. **C4: two sentences went false with the runner.** §6.8.6's "no production path runs it" and the registry's "nothing composes it".
5. **C5: "the smallest pre-named window-fraction" is false.** The same section pre-names a 3.3% sliver.
6. **C6: "every leave-out was already below it" is false as a universal.** 8 of the 144 sub-floor sliver leave-outs clear the floor, since removing noise raises the statistic. The worst year's was below it on all 144, so the argument stands on that (`docs/phase6_diagnostics.md` 2026-10-30).

**Decisions** (the owner, 2026-10-30):
1. **C1:** a rejection the gate has no verdict on reaches none of Outcomes 1, 4, 6, 7 and 12. It is reported as a mixed pattern with its base pattern named, and Outcome 1 gains the gate conjunct. Outcome 4 is Outcome 1 without enrichment and needs the gate, so keeping Outcome 1 named would have put the strongest claim below a floor the weaker one could not pass. Nothing was taken away: on the rule before the seventh entry all 144 measured sub-floor replicates trigger on their worst year.
2. **C2–C6:** reworded. "Keeps its §7.2 route" in §6.8.6 and the seventh entry's Decision 2 reads as the §7.2 verdict.

**Disclosed, not resolved.** A below-floor effect backed by both Phase 4 and Phase 5 is not called Strong confirmation, though the joint evidence is real. Every reading is reported beside the label.

**What moves.** 320 cells go from Outcomes 1, 4, 6 and 12 (32, 32, 64 and 192) to §7.5. No cut, grid or number moves.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-10 — **unaffected**. It counts §7.2 rejections and did not run the gate, and it names §7.5 among the routes the gate and locus choose between.
- `docs/phase6_diagnostics.md` 2026-10-30 — **basis**.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-10-30 (ninth entry) — §10's row covers every outcome reading the gate; a tied window is not atypical; the axis minimum reads what the rule reads

**Status of analysis at time of amendment:** none on the real archive. The gate is unwired, and no recorded result depends on these three rules.
- **Found by:** the review round over the rest of `controls/`, chunk 3, lens 3 (invariants), findings I3, I4 and I6, and lens 2's two sentences past its cap, 2026-10-30.
- **Decided:** by the owner on 2026-10-30 (all four).

**Sections affected:**
- `pre_registration.md` §6.8.6 (axis 4, the gate-validation, reporting, and two measured sentences), §10 (the map) and Appendix A (the integrity sliver's row).
- No cascade into `proposal_v2.tex`: §5.1 and §7.2 name the "worst-integrity tenth" without reaching ties or the report, and the proposal has no counterpart to the lock-in map.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **I3: §10's row stopped at Outcomes 6 and 7.** Outcomes 1, 4 and 12 need the gate to survive too, so they stayed confirmatory with the validation failed or missing, which §10's preamble forbids. A failed carrier half means a single-egg effect reads as survived, which is exactly when they depend on it.
2. **I4: the sliver was padded with ordinary windows.** §6.8.6 kept tied windows in order, and the §6.9.4 metrics tie on clean data. On an all-clean archive the sliver was the first 15 windows. With 9 damaged windows it was those 9 and 6 ordinary ones. Either could reach Outcome 7, whose claim is an effect traced to atypical data.
3. **I6: the minimum had no stated population.** The code read all an axis's subsets, so an axis read `survived` beside `clears_floor=False` because of the leverage decile, which cannot trigger. Both surviving replicates of four run at ρ_w showed it.
4. **Two measured sentences.** "About half of nulls" is 121 of 200, 95% CI 0.534–0.673, excluding ½. "A uniform effect survives (200 of 200)" omitted that the count covers the sliver and the years only.

**Decisions** (the owner, 2026-10-30):
1. **I3:** the row demotes Outcomes 1, 4, 6, 7 and 12. The cost: an unrun validation demotes every rejection outcome, so it must run before lock-in, up to about 45 core-hours after §9.
2. **I4:** a window tied with the flagged tertile's least-atypical window is not in the sliver. It can be smaller or empty, and empty leaves the axis non-triggering by construction. Which windows are atypical no longer depends on input order, though windows tied above that line keep it.
3. **I6:** the minimum reads the axis's admissible subsets, and the minimum over all its subsets is reported beside it as context.
4. **The two sentences:** corrected.

**What does not move.** The tie rule changes nothing where nothing ties, and every recorded arm's metrics are continuous. The real archive's tie mass is unmeasured, because the metric builder is owed (`s1-genuineness-gate-subset-roster`). No cut, grid or number moves.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-30 — **unaffected**. Its metrics are continuous, so no window ties and every sliver stands; it reported no per-axis minimum.

**A dated note on this day's first entry:** the anchor quarantine's exact list is now 37. `scripts/study1_burst_power.py`, the third entry's measurement's driver, reaches the anchor through the bracket grid, as the design note says it would.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-10-30.

## 2026-11-05 — §7.8-D3's anchor quarantine exempts the tests, which import the anchors by design

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the review round over the rest of `controls/`, chunk 1, lens 8 (line by line), pass B, finding L3b, 2026-11-05.
- **Decided:** by the owner on 2026-11-05.

**Sections affected:**
- `pre_registration.md` §7.8 item D3 (its code-level sentence).
- `proposal_v2.tex` is not affected: it cites the pre-registration's item D3 for the registry's inherited pedigree only, not for where the anchors may be imported.
- `proposal_study2.tex` is not affected.

**The finding.** D3 said "no module outside the calibration code imports them, directly or transitively", and the 2026-10-30 entry defined the calibration code as the `controls/` subtree but its two main-set modules, plus the scripts the test lists. Nothing exempted the tests. Ten test modules import `gcpsig.controls.anchor`, by design: they test it, and the calibration code that consumes it. `tests/controls/test_anchor_quarantine.py` has never walked `tests/` as a root. Read literally, the sentence was false; read as "no analysis module", it was true, and that reading is what the test enforced.

**Decision** (the owner, 2026-11-05): the sentence names the tests, so it says what the test enforces, with a dated note of what it read. It also says that a module importing a test helper reaches what the helper imports. The same lens found that the walk followed no import of a test helper (finding L2), so a root reaching the anchor that way passed. The test now follows those imports, and `src.gcpsig.…` imports, and reads a job file's `import *` (finding L1). With tests now legal importers, following them is what keeps them off the inference path. No file in the tree reaches the anchor by any of these routes, and the exact list of 37 does not move.

**Measurements affected:** none. The test walks more routes and moves no number.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-05.

## 2026-11-05 (second entry) — a rejection the decomposition does not localise is refused whatever the gate reads

**Status of analysis at time of amendment:** none on the real archive. The gate is unwired, and no recorded result depends on this rule.
- **Found by:** the review round over the rest of `controls/`, chunk 3, lens 8 (line by line), pass A, finding L4, 2026-11-05.
- **Decided:** by the owner on 2026-11-05.

**Sections affected:**
- `pre_registration.md` §6.8.6 (the not-applicable case) and §7.7 (the gate's paragraph).
- `proposal_v2.tex` §5.1, the genuineness-gate item, whose sentence on an effect below the floor gains the same exception. The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding.** §7.7 said a rejection the gate has no verdict on is reported as a mixed pattern (§7.5) with its base pattern, with no condition, and the review's lens 3, I7, built that for every rejection with its locus read. Of those 576 cells, 192 read §7.6's "neither dominant". They have no base pattern to report. §7.5 defines mixed patterns as falling between or mixing named outcomes. And the same rejection with a surviving gate is refused, because no clause assigns an outcome to a rejection the decomposition does not localise. So a gate with no verdict gave a firmer label than a gate that survived.

**Decision** (the owner, 2026-11-05; chosen over the label "unanticipated patterns" and over leaving §7.7 as written): these 192 cells are refused as their surviving-gate twins are. A gate with no verdict localises nothing. The 384 cells with a base pattern, and the 64 others §7.5 already reads, keep the mixed-pattern route. The cost is stated: the 192 carry no pre-committed label, as their twins do not. Every refused rejection still states whether Phase 4 corroborated it (amendment 2026-09-26, fourth entry).

**What does not move.** No named outcome's cells change: 5,240 cells reach a named outcome before and after. The §7.5 routing falls from 640 cells to 448 and the refusals rise from 1,320 to 1,512.

**Measurements affected:** none. This routes a report and moves no number.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-05.

## 2026-11-05 (third entry) — §4.2 names GCP's published error list; the eggs GCP names as unsynchronised leave Phases 3–5; §8 gains an error-list arm

**Status of analysis at time of amendment:** none on the real archive. The project holds no RNG data but the one-day format fixture (`docs/freeze_provenance.md` §3).
- **Found by:** reading `global-mind.org/gcpdata.html`, `analysis_chi.html` and `errors.html` against the pipeline, at the project lead's request before lock-in, 2026-11-05. `docs/phase1_acquisition_spec.md`'s instruction to check `errors.html` at implementation time had never been discharged, although the site's front end stayed up while its data routes failed (`docs/freeze_provenance.md` §2).
- **Decided:** by the owner on 2026-11-05.

**Sections affected:**
- `pre_registration.md` §4.2 (the rotten-egg bullet, and a new bullet), §6.9.4 (the roster), §7.8 item A1, §8 (a new arm) and Appendix A (two rows).
- `proposal_v2.tex` §2.1 and Appendix A's propagation-speed passage (the network is described as synchronised), §4 (the exclusion rules and the data table), §5.1 (the cleaning step) and §9 (the fixed robustness set, now six analyses). The PDF is rebuilt.
- `proposal_study2.tex` `sec:data-gcp`: its archive passes through the same cleaning, so the list's masks reach it, which it now says, along with how little of its span the list covers. The seven eggs stay in Study 2, and the question is recorded there as undecided. The PDF is rebuilt.

**The finding.** §4.2 excluded trials "flagged as 'rotten egg' by the GCP's published criteria", and the exclusion ran nowhere. `configs/rotten_eggs.json` did not exist, `clean_archive`'s default was no list, and the Phase 1 spec's §11 #2 said a machine-readable form "must be located or constructed". GCP publishes one: `errors.html` links an "Official Error List", which it calls "the best source to use for excluding bad data" and says "must be used for formal analyses". It also says what §4.2's wording assumed away: `gcpdata.html`'s stability criteria come with "a judgment call" and a contact address, and of filtering "according to objective criteria" `errors.html` says "this has not been done". So the list is the only computable form of those criteria.

The same page names seven eggs that are "probably off by a few seconds" and "should be excluded from analyses that strongly depend on synchronization to the second". Nothing in the protocol or the code handled them. Phase 3's headline sub-paths are three seconds long and read inter-egg correlation at the one-second scale, and Phase 5's M_b correlates eggs second by second.

**Decision** (the owner, 2026-11-05):

1. **The list, verbatim, is the headline exclusion.** It is pinned by the sha256 of a snapshot, and is one artefact GCP itself designates, which leaves the least room for choice. Its five malformed rows are read under one rule each (§4.2), and any other shape fails the build.
2. **The page's prose beyond the list is a §8 sensitivity arm,** not the headline: egg 223 for the whole span; eggs 1000, 2235 and 2236 from the dates it names to the end of the span; and the whole UTC day of each of its four out-of-range events. An open end runs to the close mechanically, so that no end is chosen egg by egg. That over-excludes, which suits a question of whether the headline leans on these eggs.
3. **The seven eggs leave Phases 3–5,** by name and for the whole span. They are read as absent, so they are on no roster and in no count. The §11 reproduction keeps them, since it follows GCP's procedure, and Study 2 is not bound by this entry.

These are data-quality choices fixed on the pages' text before any data could be seen, which is why they are made now. Their limits are stated in `docs/freeze_provenance.md` §3.

**What the seven-egg exclusion costs and buys, measured.** It is a trade, and the argument for it is GCP's instruction rather than a clear win. With all seven active on a network of N eggs carrying a shared per-second factor: if they really are offset, excluding them raises the lag-0 excess by 20% at N = 30 and 11% at N = 65, because their pairs with the other eggs add noise and no signal at that lag. If none is in fact offset, excluding them costs 24% and 11%. GCP's wording is "probably", and nothing in the data can settle it. The risk that first motivated the exclusion proved smaller than it was argued to be: an offset of 1 or 2 s moves those pairs into the lag excesses §7.8-C2 reads, but at the §6.8.7 anchor, even with all seven active at one common offset, that sits below the reading's resolution (z = 1.44 at N = 30 for +1 s). A resolved DECAYING read takes about 4.1 times the anchor at N = 30, and the persistence share reaches only 0.28, under §7.6's 0.5. All of these are worst cases: how many of the seven are active at once is unmeasured, and the sidecar will report it.

**What does not move.** Masked cells are nulled as any null trial is, so §5.1's imputation and N(t) already handle them. An egg masked by the list stays on §6.9.4's roster, so its cells count as missing, in event and baseline windows alike. The list leaves §4.2's retention of out-of-bound trials as it was: a retained trial on a listed egg-period is masked, and one elsewhere is kept. No synthetic calibration reads differently: the two synthetic archives bypass `clean_archive` and number their eggs 1 to 30, and the other controls build their windows by hand, with no archive to exclude from.

**Measurements affected:**
- `docs/phase1_diagnostics.md` 2026-11-05 — **basis**. The snapshot, its digests, the five rows, and where the prose and the list disagree.
- `docs/phase2_diagnostics.md` 2026-11-05 — **basis**. What the seven-egg exclusion costs and buys, closed form and measured through the production readout.

No earlier measurement is disturbed. Every recorded calibration runs on synthetic data, which never passes through `clean_archive` and carries no egg the exclusion names.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-05.

## 2026-11-06 — §7.4 Outcome 11 becomes the residual short of a clean rejection; Outcome 2 is read as written, on all three tests

**Status of analysis at time of amendment:** none on the real archive. The assembly is unwired, and the one recorded table that comes through it is re-read below.
- **Found by:** the review round over the rest of `controls/`, chunk 3, lens 8 (line by line), pass B, finding L1, 2026-11-05.
- **Decided:** by the owner on 2026-11-06, after asking what each reading does to a true null.

**Sections affected:**
- `pre_registration.md` §7.4, Outcome 11. Outcome 2, Outcome 13, §7.2's routing sentence and §7.5 already read as the assembly now does, so their text does not change.
- `proposal_v2.tex` §7.2 (Named Outcomes), Outcome 11. The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding.** The assembly read Outcomes 2, 11 and 13 off the §7.2 verdict alone, and `OutcomeInputs` had no B or C zone. §7.4 writes zone conjuncts that this could not see:
- Every Suggestive null read Outcome 2, "all tests clean null", though §7.2's class Z takes an indeterminate B or C with a clean-null one. On a true null 28% of them were not all clean null.
- Every Inconclusive read Outcome 11 and none reached §7.5, which §7.2 names. That included a clean rejection by Test B or C, where Outcome 11 was written for tests that do not reject.
- A marginal Test A with Phase-4 enrichment read Outcome 13, whose text and whose basis string both say "null or indeterminate zone".

The text alone could not simply be followed, because read literally Outcome 11 was almost empty. It took only all three tests marginal or indeterminate, so one clean-null test beside a weak one went to §7.5.

**The measurement** (`docs/phase6_diagnostics.md` 2026-11-06), the recorded null run's replicates 0–479, where Test C ran whatever Test A read:

| reading | Outcome 2 | Outcome 11 | §7.5 |
|---|---|---|---|
| the assembly as it stood | 76.2% | 23.8% | 0 |
| §7.4 as literally written | 54.7% | 5.9% | 39.4% |
| this amendment | 54.7% | 44.8% | 0.4% |

**Decision** (the owner, 2026-11-06, chosen over the literal text and over keeping the assembly's reading):

1. **Outcome 2 is read as written.** All of {A, B, C} clean null, with the §11 reproduction. "All tests" means the three §7.2 zones, as they feed the combination. Phases 4 and 5 are read by their own outcomes, which come first.
2. **Outcome 11 is the residual.** No primary test in the clean-rejection zone, not all of them clean null, no Phase-4 enrichment, and no other named outcome satisfied. "Replication-set behaviour is similarly inconclusive" stays, and §7.3 still reopens the result under §7.5 on a replication rejection.
3. **Two patterns go to §7.5 under the preamble, both as "mixed patterns":** a clean rejection by Test B or C with Test A not rejecting, unless Outcome 5, 8 or 13 takes it, and enrichment beside a marginal Test A.
4. **A suggestive null or inconclusive verdict the §7.2 table does not give for the three zones is refused.** Outcomes 2 and 11 read the zones and §7.2 the verdict, so neither is picked over the other. §7.3 leaves such a verdict as it found it, so the table can check it. A rejection or fragile signal reads no B or C zone, and is not checked this way.

**The cost, stated.** A true null reads Insufficient resolution about 45% of the time rather than 24%. One weak test of three is enough, and at p between 0.05 and 0.20 that is common by chance. Outcome 2's "Full null" is correspondingly stricter. Outcome 11's sentence that the tests "do not have enough resolution" will therefore be stated on many true nulls, and the report reads it with this rate beside it.

**What does not move.** Every rejection, Outcome 3, Outcome 7, and on any input §7.2 can give, Outcome 8's route and Outcome 5's. The §7.1 zones, the §7.2 table and every registered cut. The 0.016 headline, which is a combination of rates and does not read the route. No B or C zone is read on a rejection, so §7.6, the gate and §7.3's downgrade are untouched.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-10 — **re-measured**. Its "Production routing" table came through the old route. The records are re-read through the new one: Outcome 2 1,450 → 1,312, Outcome 11 422 → 558, Outcome 13 13 → 12, and 3 replicates to §7.5. No rate and no headline moves, and the entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-11-06 — **basis**. What each reading does to the recorded null run, and what keeps a true null out of Outcome 2.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-06.

## 2026-11-09 — Test C's power/estimation-tension cell reads the side its p tests; its AUC interval is to be replaced by a calibrated one, chosen on a measured comparison

**Status of analysis at time of amendment:** none on the real archive. Test C's zoning has no production consumer (registry `s1-zone-effect-inputs`, `s1-test-c-label-permutation`, both absent). The one caller is the null-rate script's read-out, re-read below.
- **Found by:** measuring amendment 2026-11-06's cost on the recorded null run, 2026-11-06.
- **Decided:** by the owner on 2026-11-09, two of three options taken together.

**Sections affected:**
- `pre_registration.md` §7.1 (the clean-null and tension rows, and a paragraph after the one on each test's null value), §6.3 (a dated note on the interval's coverage) and §7.4 Outcome 11's note (its stated cost).
- `proposal_v2.tex` §7.3 (the same two rows) and §7.2 (Outcome 11's stated cost). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding.** Test C's interval is mean ± t·sd/√5 over the five outer-fold AUCs. The folds share most of their training data, so their spread understates the variability: no estimator of a K-fold variance is unbiased, and the naive one ignores the correlation between folds (Bengio & Grandvalet 2004, *JMLR* 5:1089–1105).
- Under the complete null the interval's median half-width is 0.032, where a calibrated 95% interval needs about 0.040. It excluded 0.5 on 79 of 480 replicates, 16.5% (Wilson 13.4–20.0%) against a nominal 5%: 45 below and 34 above.
- Test C's p is one-sided, so an interval above 0.5 nearly always comes with p < 0.20 and lies outside the tension cell. Of the 48 replicates in the cell, 45 had the interval wholly below 0.5, at p above 0.74. Both say nothing classifies above chance, which is not the tension §7.1 describes.
- Since amendment 2026-11-06 the cell keeps a result out of Outcome 2. So 8.6 points of a true null's Outcome 11 were this artefact.

**Decision** (the owner, 2026-11-09):
1. **Test C's tension cell reads the side its p tests.** At p ≥ 0.20, an AUC interval wholly above 0.5 is the tension cell, and one that contains 0.5 or lies wholly below it is a clean null. The MMD² tests are unchanged. For Test A the cell moves the §7.2 verdict and Outcome 8, and the event bootstrap that would let it be measured is unbuilt; whether the same reading holds for them is owed when it is built (registry `s1-zone-effect-inputs`).
2. **Test C's interval is to be replaced by a calibrated construction, chosen on a measured comparison under the null and under the §9.2 injection, before lock** (registry `s1-test-c-calibrated-interval`). The candidates, the measurement and its cost go to the owner before it runs. Until then §6.3's chance criterion reads the per-fold interval two-sided, as before, and the report states its measured null coverage beside it.

**Chosen over:**
- leaving §7.1 as written;
- reading every zoned test on one side now, unmeasured for the MMD² tests;
- replacing the interval alone, which would still let a calibrated interval's misses below 0.5, about 2.5% of a true null, keep it from Outcome 2.

**The measurement** (`docs/phase6_diagnostics.md` 2026-11-09), the recorded null run's replicates 0–479:

| Test C's tension cell | Outcome 2 | Outcome 11 |
|---|---|---|
| two-sided, as it stood | 54.7% | 44.8% |
| this amendment, an interval above 0.5 | 62.9% | 36.6% |
| for comparison, the interval ignored | 63.4% | 36.2% |

**What does not move.** No §7.2 verdict: class Z takes the indeterminate and clean-null zones alike, and for Test C the cell decides nothing else. No rejection, power, cut, Outcome 8 or the 0.016 headline. §6.3's chance criterion and `chance_consistent` are unchanged until the interval is replaced.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-11-06 — **re-measured**. Its amendment row was the two-sided reading. The 2026-11-09 entry gives the one-sided one.
- `docs/phase6_diagnostics.md` 2026-10-10 — **re-measured**. Its paired routing is re-read again: Outcome 2 1,312 → 1,350, Outcome 11 558 → 520, every other count, rate and the headline unchanged. The entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-11-09 — **basis**.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-09.

## 2026-11-10 — §6.8.7's disclosure and §7.8-D3(b) state the burst-shape measurement's result

**Status of analysis at time of amendment:** none on the real archive. The measurement ran on synthetic data.
- **Found by:** the measurement the 2026-10-30 (second) entry owed, recorded as `docs/phase6_diagnostics.md` 2026-11-10.
- **Decided:** by the owner on 2026-11-10, the text applied as drafted.

**Sections affected:**
- `pre_registration.md` §6.8.7 (a dated note after the model-dependence disclosure's burst sentence) and §7.8 item D3(b) (its parenthesis on uniform-in-time power).
- `proposal_v2.tex` is not affected: as the 2026-10-30 (second) entry found, its bracket sentence makes no uniform-in-time claim.
- `proposal_study2.tex` is not affected.

**The change.** §6.8.7 said power against burst shapes "is unmeasured, in either direction", and that it would be measured before lock-in and recorded as a dated diagnostic. That diagnostic now exists. The two notes state its result:
- one burst of 600 s or 60 s leaves both 80 % crossings within 2–4 % of uniform's;
- one of 3 s lowers Test A's crossing to 0.69 of uniform's and leaves Phase 5's;
- the zero-mean fluctuation reproducing Test 3's lag-1 figure is detected by Test A in 54 % of replicates at the grid floor and by Phase 5 in 6.8 %, and Test A's crossing on it is 0.29 of uniform's.

No rule, value, cut or gate changes. The notes leave out what Test A's detection of the fluctuation means for how a rejection is read: that would be interpretation, and which coordinates carry the detection is not isolated.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-11-10 — **basis**.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-10 (second entry) — §6.4 admits a perturbed window by the rules a registered window meets; an event it would not admit leaves that perturbation only

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, commitments lens, finding K3 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-10, the first of four options.

**Sections affected:**
- `pre_registration.md` §6.4 (a paragraph after the perturbation list).
- `proposal_v2.tex` is not affected: its Test D paragraph names neither the matching of a perturbed window nor its admission.
- `proposal_study2.tex` is not affected.

**The change.** §4.5 excludes an event with no matched baseline from the headline contrast, §4.2 one whose window is more than 30% null, and §4.3 holds the replication set out completely. §6.4 said nothing of a perturbed window one of them would not admit. The code stopped at a perturbed window with no matched baseline, which left Test D, and with it §7.2's combined verdict, without a value. It used a perturbed window over 30% null unflagged, and it read a perturbed window reaching into another set's days.

Each perturbed window is now admitted by the rules a registered window meets, in order:
1. §4.3: it reads no day of a set its unperturbed window does not read. This is checked on its span, before the window is read.
2. §4.2: no more than 30% of its cells are null.
3. §4.5: at least one baseline matches it; fewer than 10 are used, as §4.5 says.

An event a perturbed window would not admit leaves that perturbation's contrast only. The unperturbed run, the headline Test A, keeps every event. The excluded events with their rules, and each perturbed window's matched-baseline count, are reported per perturbation. A perturbation that admits no event has no contrast, and the run stops.

The three options not taken:
- dropping such an event from all thirteen runs, which keeps one event set but makes Test D's unperturbed run differ from the headline's;
- counting the perturbation as inconsistent, which turns a data gap near one event into a fragile-signal verdict;
- keeping the stop, which needs a §10 contingency for a Test D with no value.

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-05-09 — **unaffected**. Its synthetic archives (the test fixtures, emitted from 2020-01-01) are complete, every perturbed window stays on its event's own day, and its factory matches every window, so no perturbed window is excluded.
- `docs/phase3_diagnostics.md` 2026-10-07 — **unaffected**. It compares the bands with the zones on modelled p-values and builds no perturbed window.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-10 (third entry) — §6.4's §4.3 rule says what was built: a perturbed window reads no day outside its unperturbed window's sets, including a day outside all three

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, claims lens, finding C1 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-10, the reword of three options.

**Sections affected:**
- `pre_registration.md` §6.4 (the admission paragraph's §4.3 rule, and its dated note).
- `proposal_v2.tex` is not affected: its Test D paragraph names neither the matching of a perturbed window nor its admission (as the second entry found).
- `proposal_study2.tex` is not affected.

**The change.** The second entry's §4.3 rule read "it reads no day of a §4.3 set that its unperturbed window does not read". Read literally, it admits a perturbed window that reaches past the last day of the three sets, such as a replication-set event's +30 min window on 2016-01-01, because that day is in no set. The code built the same day excludes such a window under the §4.3 reason. That is right in substance: the cleaned archive runs to 2026, past the span Study 1 analyses. The rule now reads "it reads no day of a §4.3 set that its unperturbed window does not read, and no day outside all three sets unless its unperturbed window does too". The "unless" is the code's: a registered window that itself reads a day outside the sets is the headline's question, not Test D's. No code changes. A test pins the case: the archive stops on 2015-12-31, so a read of the 2016 window would raise.

The two options not taken:
- naming the archive's span as a fourth rule with its own exclusion reason;
- reading the text literally, which would read days outside Study 1.

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-05-09 — **unaffected**. Its windows lie in 2020, outside every set, and so do their perturbations, which the rule admits because their unperturbed windows read such days too.
- `docs/phase3_diagnostics.md` 2026-10-07 — **unaffected**. It builds no perturbed window.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-10 (fourth entry) — §8's out-of-bound arm removes trials, not events: §4.2's null bar reads the primary analysis's cells in both arms

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, invariants lens, finding I2 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-10, the second of two readings.

**Sections affected:**
- `pre_registration.md` §8 (the out-of-bound trial sensitivity bullet).
- `proposal_v2.tex` is not affected: its §9 fixed robustness set says "the primary analysis with them retained (default) and excluded", and nothing of admission.
- `proposal_study2.tex` is not affected.

**The change.** §8's exclusion arm sets out-of-bound trials to null, as GCP's handling does ("removed and replaced by nulls"). §4.2 excludes an event whose window has more than 30% null trials, and names null trials as network outages. Neither said whether a removed out-of-bound trial counts toward that bar on the arm. The code built for §6.4's perturbed windows (the second entry) counted it.

Measured on a synthetic archive, two of five eggs out of bound in one perturbed window:
- **for 50 of 60 s:** the arm read 100 null cells of 300 and excluded the window, which the primary admits;
- **for all 60 s:** both eggs kept their columns with no valid trial left, so the arm read 120 of 300. §4.2's own rule ("an egg … silent for the whole window does not count") would have read 0 of 180.

The bar now reads the primary analysis's cells in both arms. So the arm differs from the primary only in the trials it removes, as `s1-out-of-bound-sensitivity` describes it ("the same analysis … with them EXCLUDED"), and the out-of-bound flag never changes which events are analysed.

The reading not taken: that removed trials are §4.2 nulls, matching GCP's handling. The arm's event sets could then differ from the primary's, so it would vary two things at once.

**Measurements affected:** none. No recorded measurement ran the out-of-bound arm, and the one real day in the repository has no out-of-bound trial.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-10 (fifth entry) — §6.8.1's substrate is a pseudorandom clone the project builds by GCP's published construction; GCP's own dataset no longer exists

**Status of analysis at time of amendment:** none on the real archive. Every §6.8.1 verdict recorded so far is an i.i.d. synthetic stand-in, which the lock-in gate refuses.
- **Found by:** the owner's question of 2026-11-10, once GCP had answered that the dataset is gone. Registry `s1-pseudorandom-archive-substrate` had carried it as an open E1 since 2026-09-09, and §6.8 item 1 as the owner's open question since amendment 2026-09-25 (fourth entry).
- **Decided:** by the owner on 2026-11-10, the recommendation taken as put.

**Sections affected:**
- `pre_registration.md` §6.8 item 1 (the substrate, what a replicate is, and the stand-in sentence), §6.8 item 5 (a-iv) and (c) (the two clauses conditional on GCP's stream), §3.3 (the list's third item, with a note on the order of events) and Appendix A (one row).
- `proposal_v2.tex` §4 (the access table's pseudorandom row and the paragraph under it), §5.1 (Phase 1's fourth step and Phase 6's first control) and §9 (the last sentence of the pre-registration item). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding** (`docs/phase1_diagnostics.md` 2026-11-10, second entry).
- §6.8 item 1 ran Test A "on the GCP's algorithmic pseudorandom dataset over the tuning-set date range". That dataset cannot be had. GCP's page says it "has been moved to offline storage", the directory the page links holds one readme dated 2009, and GCP's reply of 2026-11-10 to the project's enquiry is that it is no longer available.
- The same page says how it was made: each real daily file copied, each sample "replaced by a pseudorandom value generated using the same statistics", by "200 calls" on a pseudorandom generator, with "missing egg samples in the input" mapped "to missing samples in the output".
- It was one realisation, and the page's author says so: an experiment on it "will be just one sample of the distribution of chance outcomes". That is the difficulty the 2026-09-26 design note recorded: 200 replicates of a control on one fixed dataset re-read the same values, and their p-values are not independent.
- Neither the program nor its seeding is published, so the dataset cannot be regenerated as it was. A clone built now by the same construction has the same law and different values.

**Decision** (the owner, 2026-11-10):
1. **The substrate is a pseudorandom clone of the archive over the tuning-set date range, built by the project.** Every daily file is kept as the archive holds it, each egg, second and missing sample in place, and each trial value is replaced by an independent Binomial(200, ½) draw from the seeded generator. The clone passes through the same §4.2 cleaning and §5.1 construction as the archive.
2. **Each replicate draws a clone of its own** and runs Test A on the tuning set's registered event windows against their §4.5 baselines, drawn for that replicate. This is what the proposal's "run the entire pipeline" on the pseudorandom data and GCP's "clone analyses corresponding to the actual events" both describe, and §6.8 item 1 had not said which windows were meant.
3. **Three conditions stand where a third party's dataset stood.** The generator is committed before any archive file but the disclosed format fixture is read. It is tested to depend on its input's structure alone: the same samples present, whatever their values. And each replicate's clone is reported with its mean and its χ² against Binomial(200, ½), the check GCP reports of its own.
4. **A synthetic stand-in drawn without the archive's structure still certifies nothing.** The gate's refusal stands as built.
5. **§6.8 item 5's two conditional clauses name the clone.** "The pseudorandom stream, when wired" was GCP's and cannot be wired. (a-iv) and (c) now read a clone "when one is pushed through the scan". They stay conditional: whether one is run, and over which span, is not decided here.
6. **The order of events is stated.** §3.3 let controls "on synthetic and pseudorandom data" precede registration, when the pseudorandom data was a separate download. The clone needs the tuning span's real files, as §6.8 item 2 always did. Where the archive is first read after the document is registered, both controls and the tuning-set calibration run after registration, on the registered rules, and before the first main-set run. The Lock-in clause already requires registration, the recorded hash and a passed calibration before that run, and orders nothing among them.

**Chosen over:**
- dropping §6.8 item 1 and leaving item 2 to carry the real-structure null. If item 2 then failed, an artefact of the archive's structure could not be told from a property of the devices' values. The clone has the first and not the second.
- registering the i.i.d. stand-in as the substrate. It has no roster churn, no outage and no coverage difference between an event window and its baselines, which is what the control is for.
- one clone, drawn once and read by every replicate, as GCP's was. Its replicates would be dependent, and the K–S test assumes they are not.
- reimplementing GCP's generator. Its program and seeding are not published.

**What the clone tests that the stand-in could not.** Event windows and their baselines differ in structure as far as §4.5's tolerances allow: active eggs within 2, coverage within 0.10. With known-null values in the real structure, a Test A whose permutation null is not valid across such differences shows it here, on values that cannot carry an effect.

**What does not move.** The K–S criterion, the 200-replicate floor, the Type-I rate conjunct, the Phase-5 arm and §10's map for either arm. §6.8 item 2. No value, cut or gate.

**Left open, for the owner:**
- whether a clone is pushed through the Phase-4 scan, and over which span (item 5 above);
- with registration first there are two commits, the registered document's and `configs/registered.yaml`'s, where the header and §9 speak of one moment of locking. Which commit each names is to be stated at registration;
- what a replicate of §6.8 item 2 is, on real values that cannot be redrawn (registry `s1-null-control-real-substrate-replicates`, now item 2's alone);
- the downloader's `pseudorandom` keyword now names nothing that can be downloaded. Its removal waits for the branch that rewrites the downloader.

**Measurements affected:**
- `docs/phase1_diagnostics.md` 2026-11-10 (second entry) — **basis**. What GCP's pages say of the dataset, its construction and its availability.
- `docs/phase6_diagnostics.md` 2026-09-25 — **unaffected**. Its 200-replicate floor was derived for independent replicates. A clone per replicate makes §6.8 item 1's independent, as the derivation assumed.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-10 (sixth entry) — "Phase 5 rejects" means its joint test is in the clean-rejection zone and "null" the clean-null zone; §8's arms are reported and decide nothing

**Status of analysis at time of amendment:** none on the real archive. Nothing produces the assembly's Phase-5 input from a zone (registry `s1-phase5-joint-rbf-es-floor`, consumer absent), and no §8 arm is wired to a report.
- **Found by:** the complete-null measurement of 2026-10-10, which had to fix a reading of "Phase 5 rejects" to run and reported both; and the same day's note that §8's arms have no reading rule and no count. Both were left with the owner.
- **Decided:** by the owner on 2026-11-10, the recommendation taken as put.

**Sections affected:**
- `pre_registration.md` §7.4 (a paragraph in the preamble, and a dated note closing Outcome 8), §7.2 (a pointer after the Phase-5 zoning sentence), §6.7 (the parenthesis on generator (v)'s threshold), §6.8 (the sentence of "Replicate counts" on a floor that cannot exist), §8 (a paragraph after the list) and Appendix A (two rows).
- `proposal_v2.tex` §7.3 (the sentence on Phase 5's zone) and §9 (the robustness item). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding.**
- §7.4 says Phase 5 "rejects" (Outcome 8), "confirms" (Outcomes 1 and 4) and is "null" (Outcome 6). §7.2 says its joint-RBF test is zoned by §7.1, and §6.7 gives it an effect-size floor "for §7.1 zoning". No sentence said which zones those words name.
- The choice is not small (`docs/phase6_diagnostics.md` 2026-10-10). Under the complete null a clean Phase 5 stands beside a clean-null Test A in 0.3% of replicates, and a clean or marginal one in 3.2%. Counting the marginal zone as a rejection takes the tree's event-linked positive rate from 1.6% to 4.5%, nearly all of it Outcome 8, "genuinely novel structure".
- §6.7's parenthesis said generator (v)'s detection "uses the separately measured (v)-threshold", "not this (ii)-anchored floor". That threshold is a magnitude: the ρ at which Phase 5 reaches 80% power on generator (v). No floor on the statistic was ever derived from it, so read as a second floor for Outcome 8 the sentence named nothing.
- §8 lists six arms "reported as standard alongside primary results". Nothing said what a result in an arm does, and nothing counted them. They are pre-specified, so they are not in the §12.1 ledger, which holds the exploratory analyses.

**Decision** (the owner, 2026-11-10):
1. **Rejects, confirms, relational: the clean-rejection zone.** Phase 5's joint-RBF test at p < 0.005 with its MMD² above its floor.
2. **Null: the clean-null zone.** p ≥ 0.20 with the effect interval containing zero, as "the null zone" is already read for Test A in Outcome 8.
3. **Any other zone is no Phase-5 verdict.** In the marginal or indeterminate zone, or the tension cell, a correlation-localised rejection goes where Outcome 4's paragraph already sends one with no Phase-5 verdict, to §7.5, and a null-zone Test A is read by the other outcomes' own conditions, not as Outcome 8. Phase 5's zone, p and MMD² are reported in every case.
4. **One floor.** §6.7's, anchored on generator (ii), in all three outcomes. The (v) threshold stays what it was: the detection scale the §6.8(v) control reports. Where the floor cannot exist, because Phase 5 never reaches 0.80 on the final curve, Phase 5 has no clean-rejection zone, and Outcome 8 is not reached, as Outcomes 1 and 4 are not. §6.8 said such a curve "demotes the floor's only consumers, Outcomes 1, 4 and 6". The curve still demotes those three by §10's row. The floor's consumers are now Outcomes 1, 4 and 8, and §6.8 says what follows for Outcome 8.
5. **§8's arms are reported and decide nothing.** Test D is the exception, and gates through §7.2 by §6.4's rule. No other arm changes a zone, a verdict or an outcome, whichever way it differs from the headline. An arm that rejects where the headline does not is not a rejection and is stated not to be evidence for the hypothesis. An arm that fails to reject where the headline does is reported beside the outcome, which stands. Every arm result is reported with its statistic and permutation p, in one table that states how many it holds.

**Why the strict reading.** The reasons are from the text, since both rates had been seen.
- The floor would otherwise do nothing. It separates the clean-rejection zone from the marginal one and nothing else, and §6.8 spoke of "the floor's only consumers" among the outcomes. If a marginal Phase 5 counted as a rejection, no routing would ever read it.
- The protocol's own words keep the two apart: Outcome 3 says "marginal/rejection" where it means either, and Outcome 11 says "no primary test in the clean-rejection zone".
- A marginal Test A alone gives no rejection outcome, and on Outcome 8's route Phase 5 has no corroborating test at all.
- It was the reading fixed as the 2026-10-10 measurement's headline before any replicate ran.

**Chosen over:**
- a rejection in the clean or the marginal zone, for the reasons above;
- "null" as any zone short of a clean rejection, which would assert "not inter-egg correlation" on a Phase 5 at p = 0.006;
- "null" as the indeterminate or the clean-null zone, which would assert it at p = 0.06. Outcome 2 and Outcome 8 each claim a null on the clean-null zone only;
- a second floor for Outcome 8, drawn on generator (v). It is unmeasured, and it would zone one statistic twice;
- for §8, counting the arms in the §12.1 ledger. The ledger is for analyses the protocol labels exploratory, and these are pre-specified.

**The cost, stated.**
- Outcome 6 reads fewer true cases. Phase 5's p is close to uniform on an effect carried by individual-egg variance, which is what its 0.10 separation bar on generator (iii) presumes. Then at most 80% of such rejections read Outcome 6, and the rest, with a p below 0.20, go to §7.5 with Phase 5's reading stated.
- Outcomes 1 and 4 need a clean Phase 5. How often a true inter-egg correlation at ρ_w gives one is not measured. Phase 5's 80% crossing sits at half of ρ_w, so the rate is expected to be high.

**What does not move.** §7.1's zones, the floor's derivation and its provisional value, and every §7.2 verdict. The §6.8 controls' criteria: they read Phase 5's rejection rate at α = 0.05 as power and separation criteria, and stay as written. The 1.6% headline, which was computed on this reading.

**Left open, for the owner:**
- A clean Phase 5 beside a Test A that is marginal or indeterminate, with no §7.2 rejection, reads Outcome 11 as the assembly stands. Amendment 2026-11-06 sent a clean Test B or C beside a non-rejecting Test A to §7.5 and did not name this cell.
- Whether the routing of generators (ii), (iii) and (v) at the zones is measured at the §6.8.7 re-run before lock, as a reported figure that gates nothing.
- Which tests each §8 arm re-runs. "Primary analysis" is not defined there, and the count the table states follows from it.
- The lock-in gate lists Outcome 8 as reachable whatever the floor: it does not yet read that an undefined floor leaves Outcome 8 without a zone (decision 4).

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-10 — **basis**. Both readings under the complete null. Its headline, 1.6%, is the adopted one.
- `docs/phase6_diagnostics.md` 2026-07-10 — **unmeasured**, in two of its subsections. The §9 re-run's routing of generator (ii) at ρ_w and the set-scale Outcome-8 control's routing table count a rejection at α = 0.05 on each test. What each generator routes to at the zones is not recorded. The control's criteria are stated at α and are not disturbed.
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. The Phase-5 floor's derivation and provisional value are as recorded; this entry changes only which routing reads the floor.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-10 (seventh entry) — §11's "reproduced" is two checks: GCP's published per-event values compose to its total, and the pipeline matches them, within 0.05, on the events it can compute

**Status of analysis at time of amendment:** none on the real archive. The reproduction has never run: no archive file has been read but the format fixture.
- **Found by:** the `acquisition/` round, chunk 1 (2026-09-08), which filed that §11 fixes no number (registry `s1-phase1-reproduction-tolerance`) and left the value with the owner; and the model of 2026-11-10, which found the target, not the number, to be what fails.
- **Decided:** by the owner on 2026-11-10, the recommendation taken as put, with one figure changed after it. The first check's band is 0.002, where the recommendation said about 0.001: the model's rounding part, run when its script was committed, put a correct record outside 0.001 in 1% of draws and outside 0.002 in none.

**Sections affected:**
- `pre_registration.md` §11 (the Phase 1 integrity check), §7.4 Outcome 2 (a pointer) and Appendix A (two rows).
- `proposal_v2.tex` §5.1 (Phase 1's gate) and §7.2 (Outcome 2's clause on the reproduction). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding** (`docs/phase1_diagnostics.md` 2026-11-10).
- §11 said the published Z = 7.31 "must be reproduced from the cleaned archive within rounding tolerance" and fixed no number. The code compares the composite over the events it can compute with 7.31, at a band of 0.05 taken from the acquisition spec of 2026-05-04.
- GCP's total, 7.310, covers 500 events. The pipeline can compute about 475: it routes 21 to recipes it does not implement, and two fall in permanent gaps of the archive.
- In the model, a pipeline that computes 477 of the 500 with no error lands near 7.14 and is inside 0.05 of 7.31 about one time in seven. At 0.005, the literal reading of "rounding tolerance" for a figure printed as 7.31, it passes about one time in a hundred.
- GCP prints each event's own Z-score to three decimals, so the published record can be compared like for like, on the same events.
- How GCP composes the events is not stated. The code sums χ² values on 600 df, as `recipe.html` describes, and the table calls its total a Stouffer Z. On the same 500 events the two differ with a standard deviation of 0.027.

**Decision** (the owner, 2026-11-10). "Reproduced" means that two checks both pass.
1. **GCP's published record composes to its published total.** Over the events the registry's Include column does not reject, GCP's published per-event Z-scores must number 500 and compose to 7.310 within 0.002, as ΣZ/√n or as the recipe's χ² composite. The composition that returns the total is used on both sides of check 2; if both return it, ΣZ/√n. The check reads GCP's published results and no RNG data, is run before the document is registered, and reads a snapshot of the table fixed by its sha256. A failure means the event list or the composition is not GCP's, and is resolved by amendment before registration.
2. **The pipeline matches the published record on the events it can compute.** On the events of check 1 whose recipe the pipeline implements at registration, and for every day of whose window the archive holds data, the pipeline's composite must lie within 0.05 of the composite of GCP's published values for the same events.
3. **The per-event comparison is part of the report.** The events left out, each with its reason, and every computed event's difference from its published value are reported whatever the result. No event enters or leaves the comparison on its value.
4. **A failure is diagnosed event by event before anything is changed.** It is still a Phase 1 hold and an amendment.

**Why these two numbers.**
- 0.002 is the rounding. Three-decimal inputs move a 500-event composite by a standard deviation of 0.0003 under either composition, and the total's own rounding adds at most 0.0005.
- 0.05 has stood in the acquisition spec since 2026-05-04, before any data. It is about what one event's Z moving by one unit does to a 475-event composite. It is not derived from a run of this pipeline, and could not be before the archive is read.

**Chosen over:**
- a band on 7.31 itself, at 0.05 or at 0.005, which a correct pipeline fails;
- holding the gate until the pipeline computes all 500 events. Two of them fall in gaps of the archive that are permanent;
- a tolerance on each event as the gate. How closely a correct pipeline matches one event is not known before the archive is read, so the per-event differences are reported and the composite decides;
- setting the band from the first run. Measuring a cut and setting it are two acts.

**Limits, stated.**
- A band on a composite does not see one wrong event reliably. In the model, one wrong event in 475 leaves the band 43% of the time, and five do 73% of the time. The per-event table is what shows a single error.
- Data that reached the archive after GCP computed an event's Z can fail a correct pipeline, and GCP says such data exist (`docs/phase1_diagnostics.md` 2026-11-05). That is diagnosed by event, and not tuned.
- The model's events are independent normal draws and its missing events a random subset. Neither is true of the archive.

**What does not move.** GCP's own procedure for the reproduction: the Include column honoured, out-of-bound trials removed, the unsynchronised eggs kept (§1.3, §4.2). The hold and the amendment on failure. The acquisition spec's 2004 waypoint, which is not protocol.

**Left open, for the owner:**
- running check 1. It reads GCP's per-event results table, of which this project has seen two example rows, returned by a page fetch on 2026-11-10;
- the registry's accepted events numbered 498 on the 2026-05-05 snapshot against GCP's 500, so check 1 may find an event-list difference to resolve;
- the code. The gate still compares with 7.31, and its composition follows check 1's finding (registry `s1-phase1-reproduction-tolerance`).

**Measurements affected:**
- `docs/phase1_diagnostics.md` 2026-11-10 — **basis**. The model, and what GCP publishes.
- `docs/phase1_diagnostics.md` 2026-09-09 — **unaffected**. Its priced shifts are differences between two composites on the same events, and a band of the same width, now centred on the published composite of those events, reads them as before. They are priced under χ² additivity; if check 1 finds GCP's composition is ΣZ/√n, they are priced again then.
- `docs/phase1_diagnostics.md` 2026-11-05 — **unaffected**. Its candidate cause of a mismatch, data accumulated after an event's analysis, stands, and check 2's per-event report is where it would show.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-10.

## 2026-11-11 — Study 2 adopts a per-egg data-quality rule of its own, with a 28-day mean test; the seven unsynchronised eggs leave Study 2

**Status of analysis at time of amendment:** none on the real archive. The project holds no RNG data from Study 2's span; the one-day format fixture is from 1998 (`docs/freeze_provenance.md` §3).
- **Found by:** the 2026-11-05 (third entry) amendment, which left Study 2's own rule and the seven eggs undecided in `proposal_study2.tex` `sec:data-gcp`. The owner asked for the candidate rule to be measured before it was pinned, and then for two follow-ups.
- **Decided:** by the owner on 2026-11-11, on the measurement's six recommendations.

**Sections affected:**
- `proposal_study2.tex` `sec:data-gcp`: the two sentences recording the rule and the seven eggs as undecided are replaced by the rule, its reporting, and the limit the measurement found. `sec:boundary-commit`'s ledger of pre-committed items gains the rule. The PDF is rebuilt.
- `pre_registration.md` and `proposal_v2.tex`: no cascade. Study 1's cleaning, its error-list exclusion and its own exclusion of the seven eggs are unchanged, and nothing in this rule reaches a Study 1 window.

**The finding.** GCP's error list covers little of Study 2's span. It says of itself that it "has not been maintained during 2016-2020", and after 2014 it holds three bounded rows. The candidate rule was measured at production scale before any data (`docs/study2_sweep_diagnostics.md` 2026-11-06): the defects the list catalogues, left in, gave a chance claim in 0.995 of replicates, and the rule caught every whole-day defect at both candidate cuts. One gap remained: a persistent mean shift of +0.012 SD in one egg for two years, which no day test sees, inflated the sweep. The follow-up (`docs/study2_sweep_diagnostics.md` 2026-11-09) measured a 28-day mean test's residual, the shift it flags only 95% of the time: at 30 eggs it does no measurable harm (+0.007, both intervals spanning zero). At 12 eggs, about the late span's size, that residual and a +1.5% variance bias in three eggs both inflate the whole-span rate of a family's curve, while no scenario raised the rate of a claim. The defects that decided the cut did not inflate at 12 eggs either.

**Decision** (the owner, 2026-11-11):

1. **The rule is adopted** (`src/gcpsig/study2/gdelt/sweep/egg_quality.py`). It reads each egg alone. One egg's UTC day is masked on an out-of-bound trial (a trial sum of 55 or less or 145 or more), a value outside 0–200 that cleaning nulled, or a mean or second moment of its z beyond the cut.
2. **The cut is the family-wise one**, 0.01 over the two daily tests on every egg-day of the span at 65 eggs: 1.9 × 10⁻⁸ two-sided, z = 5.62. GCP's own rate, 10⁻⁴ a test, lost about fifteen times the healthy data and scrubbed more of a planted effect.
3. **A 28-day mean test is added at the same cut.** Its blocks are counted from the span's first day, 2015-02-19, and the last holds one day. It reads the egg's mean over the block's days the daily triggers kept, so a day the daily rule took cannot take its block with it, and a failure masks the egg for the whole block. XOR fixes a healthy egg's long-run mean, so it spares benign devices. Run at the cut that was measured, it raises the family-wise level over all three tests to about 0.0102 (65 × 146 egg-blocks beside 2 × 263,965 egg-day tests). Real egg-days are fewer, so the realised level is lower.
4. **The seven eggs GCP names as unsynchronised leave Study 2**, as they leave Phases 3–5. `docs/phase2_diagnostics.md` 2026-11-05 measured what that costs and buys on Study 2's own object (T = 900 s, τ = 3, L = 5).
5. **Both reports.** The sweep is reported with the rule as its headline and without it as a sensitivity analysis. The number of eggs the rule masks on each day is reported and acts on nothing.
6. **The limit is disclosed, not chased.** Late in the span a single slightly faulty egg can push a family's whole-span result to reject; it did not produce a claim in any scenario, because the calendar-block reading holds claims against slow defects (`docs/study2_sweep_diagnostics.md` 2026-10-09). The variance half of the gap cannot be closed by a rule that spares healthy devices: +0.25%, the top of the stable device biases `gcpdata.html` shows, is about 7σ over six months. A 365-day mean test was considered and not adopted, since it would narrow only the mean half and is unmeasured.

**What does not move.** A masked egg is absent from every bin of its masked days, as a dropout is: `ArchiveSubpathSignatureProvider` now takes the mask as a required argument, `None` for the sensitivity report. The roster epochs are fixed from egg metadata, and nothing in the rule reaches them. The `N_min` scorable-bin rule (`s2-l2-07`) is still owed; a bin the mask leaves with no egg is refused loudly, as a bin with no data already was. The correlation-structure arm's real provider is not built, and when it is it reads the same eggs (registry `s2-egg-quality-rule`).

**Measurements affected:**
- `docs/study2_sweep_diagnostics.md` 2026-11-06 — **basis**. The rule measured at both cuts, the defect catalogue, and the gap.
- `docs/study2_sweep_diagnostics.md` 2026-11-09 — **basis**. The 28-day test's residual at 30 eggs, and 12 eggs.
- `docs/study2_sweep_diagnostics.md` 2026-10-09 — **basis**. The calendar-block conjunct the disclosure relies on.
- `docs/phase2_diagnostics.md` 2026-11-05 — **basis**. The seven-egg exclusion, measured on Study 2's object.

No earlier measurement is disturbed. Every recorded Study 2 calibration builds its signatures from synthetic per-second trials or synthetic providers, never through the archive provider's choice of eggs, and the synthetic archives number their eggs 1 to 30, none of them among the seven.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-11.

## 2026-11-11 (second entry) — §4.5's baseline pool is the event's own §4.3 set, and its season is the day of the year

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, seams lens, finding S3 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-11, the recommended reading.

**Sections affected:**
- `pre_registration.md` §4.5 (criterion 4, and a paragraph on the pool), and §7.8-D2 (the span an event and its baselines may sit across).
- `proposal_v2.tex`: the baseline-matching paragraph's season criterion now names the day of year and the event's own sample set. Rebuilt in the same commit.
- `proposal_study2.tex` is not affected.

**The change.** §4.5's fourth criterion read "Calendar season (within ±45 days)", with no §4.3 bound and no reference date. §4.3 holds the replication set out "completely" and never adds the tuning set to the main set. Yet a December main-set event's window ±45 days later lies in 2015. Test D read such a baseline without complaint (a same-weekday window 35 days on). On the pinned registry snapshot, six main-set events reach 2015 within ±45 days under a same-year reading, and every event reaches another set under the cross-year reading §7.8-D2's sentence implies.

Now:
- **The pool is confined to the event's own set.** Every baseline window lies wholly in the set its event belongs to.
- **The season is the day of the year.** It is within ±45 days of the event's day of the year, read across the year's end, in any year of that set.
- **§7.8-D2's span** is that set's span, 2000–2014 for the main set.
- **Test D refuses** a baseline that reads a set its event's registered window does not.

The reading not taken: leaving the pool open across sets and disclosing it.

**Measurements affected:** none. No recorded measurement drew baselines from a §4.5 pool, which is unbuilt (`s1-baseline-matching`); the synthetic fixtures lie outside every set.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-11.

## 2026-11-11 (third entry) — on §8's out-of-bound arm, §4.5's matching inputs read the primary analysis's cells too

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, seams lens, finding S4 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-11, the recommended reading.

**Sections affected:**
- `pre_registration.md` §8 (the out-of-bound trial sensitivity bullet, and its dated note).
- `proposal_v2.tex` is not affected: its §9 fixed robustness set says nothing of matching on the arm.
- `proposal_study2.tex` is not affected.

**The change.** The 2026-11-10 (fourth entry) routed §4.2's null bar to the primary analysis's cells in both arms, and said the out-of-bound flag "never changes which events are analysed". §4.5's matching still read the arm's cells. Its coverage criterion is the fraction of cells with a valid trial, and the arm removes trials. So two eggs out of bound for 20 of 60 s put an event's arm window at coverage 0.867 against its baselines' 1.000, outside ±0.10. The arm found no baseline for that window, registered or 30 minutes on, while the primary did.

Now §4.5's matching inputs read the primary analysis in both arms. The arm's events and perturbed windows are matched on the primary analysis, and the arm then removes the out-of-bound trials from the windows and their baselines alike. The fourth entry's sentence is now true of matching as well as of the bar. The active-egg count already read the primary, since the arm keeps its columns. Test D asks the factory about the primary analysis's window, and applies the arm itself.

The reading not taken: matching on the arm's own cells, with the fourth entry's sentence corrected.

**Measurements affected:** none. No recorded measurement ran the out-of-bound arm.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-11.

## 2026-11-11 (fourth entry) — §5.1's feature is the mean over the sub-paths with a reporting egg in every second; a second no egg reports is left out, not read as a zero

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, seams lens, finding S1 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-11: the feature is changed, and for the whole project.

**Sections affected:**
- `pre_registration.md` §5.1 (the feature paragraph: the complete sub-window, the window with none, the echo), §4.2 (the null-trial bullet), §4.5 (a candidate with no complete sub-path, and a dated note on the coverage rationale), §6.1 (step 1), §6.4 (the admission order), §6.6 (item 1) and §8 (the out-of-bound bullet).
- `proposal_v2.tex`: the per-window feature paragraph, the exclusion rules, the baseline-matching paragraph and the anomaly-scan paragraph say the same. Rebuilt in the same commit.
- `proposal_study2.tex`: the signature-representation paragraph records that the reused object carries the rule, and that the rule changes no scorable bin's object. Rebuilt in the same commit.

**The defect.** The network series is Z_net(t) = N(t)^(-1/2) Σ z_i(t) over the eggs that reported at second t. Where no egg reported, N(t) = 0 and the series has no value; the code carried 0.0 there, as its imputation convention (`paths.transforms.network_average`). The §5.1 feature then read that 0.0 as an increment. A zero is not a draw of the network: it shrinks the second moment of the sub-path that holds it, and the level-2 and level-4 coordinates with it. §4.5 knew the mechanism and concluded that coverage costs "precision, not scale", because the fall only appears once whole seconds are empty. But a network outage is exactly that, and it fits inside §4.5's ±0.10 coverage tolerance.

Measured (`docs/phase3_diagnostics.md` 2026-11-11): with 8% of each baseline window's seconds unreported in one block, against complete event windows, a null Test A (linear, L = 5, τ_s = 3, c = 0.5) rejected at p < 0.05 in every one of 400 replicates. The same 8% missing as scattered cells, which empties no second, gave 0.062, the rate with nothing missing. The same outage in both arms gave 0.055.

**The change.** *Original:* the feature is the mean truncated signature over all m = T/τ_s sub-paths of the window. *Amended:* it is the mean over the **complete** sub-paths, those in which at least one egg reports in every second. A sub-path holding a second no egg reports is left out. With every second reported the feature is unchanged to the byte.

Every case, stated:

- **Some sub-windows incomplete.** The mean is over the m′ < m complete ones. One reporting egg makes a second reported, since the average already divides by the count that reported.
- **None complete.** The window has no feature at that scale.
  - *An event's registered window.* At τ_s\* = 3 s this cannot happen to a window §4.2 admits: emptying all T/3 sub-windows takes a third of the seconds, and §4.2 stops at 30% of the cells, so at least a tenth of the sub-paths remain. At τ_s = 15 s a fifteenth of the seconds can do it; the event then leaves that scale's analysis and is reported.
  - *A §6.4 perturbed window.* Its event leaves that perturbation only, with the reason reported, after §4.3 and §4.2 and before §4.5's matching.
  - *A §4.5 candidate baseline.* It is passed over, as a candidate failing a criterion is. Test D refuses a baseline with no feature.
  - *A §6.6 scan window.* It is not scored and does not enter the holdout corpus, as a window with no reporting egg already was not; the count is reported.
  - *On §8's out-of-bound arm.* The check reads the primary analysis's cells, as §4.2's bar and §4.5's inputs do (2026-11-10, fourth entry; 2026-11-11, third entry). A window the arm's removal leaves with no complete sub-path is refused, not dropped: dropping it would let the flag change which events are analysed.
- **The whole-window echo.** It has no sub-window to leave out, and is not changed: it keeps the zero increments. It equals the feature at τ_s = T for a window with every second reported, and the number of windows holding an unreported second is reported beside it.
- **Study 2.** Its per-bin object is this one, reused, so it carries the rule. No scorable bin's object changes: `proposal_study2.tex` already excludes a bin short of a complete 900-second grid, so every sub-path of a scorable bin is complete. That exclusion is not built (`s2-l2-07`); asked for a bin with an outage, the provider now returns the mean over its complete sub-paths, and refuses a bin with none.

**What it buys, measured.** Same run, same draws, new feature: the block in baselines reads 0.062 against the old feature's 1.000, and every statistic with the seconds in one block reads 0.045 to 0.065, against 0.050 to 0.068 with nothing missing, on both kernels and at both sub-path scales. The level-2 energy that amendment 2026-08-25 measured at 0.61× of full coverage where a fifth of the seconds are empty reads 0.99×. The linear headline at τ_s\* = 3 s holds its level in every arm.

**What it does not buy.** Precision. A window with fewer complete sub-paths is a noisier estimate at the same scale, and §4.5's coverage criterion bounds the cell fraction, not the share of complete sub-paths. With 8% of one arm's seconds unreported one at a time, 28% of its 15-second sub-paths survive and 78% of its 3-second ones. The RBF report, which reads dispersion, then rejected a null in 0.855 to 0.980 of replicates at τ_s = 15 s and in 0.085 to 0.095 at τ_s\* = 3 s. The linear statistic at τ_s = 15 s read 0.080 to 0.083 when the events were the thinner arm, and 0.043 to 0.048 when the baselines were. With the seconds scattered through both arms, every cell held its level. Whether §4.5 should also match the share of complete sub-paths is not decided by this entry. Nor is §6.6 measured: a scan window with few complete sub-paths is a noisier feature, which a nearest-neighbour score may rank high.

The readings not taken: leaving the feature and matching the share of empty seconds in §4.5, which protects the Phase 3 contrast alone and leaves the bias in the feature; and changing the feature for Study 1 only, or for Phase 3 only, either of which needs a second construction in the code and a sentence withdrawn from §6.6 or from `proposal_study2.tex`.

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-11-11 — **basis**. Both constructions on the same draws, and the level-2 scale against coverage.
- `docs/phase3_diagnostics.md` 2026-11-10 — **unaffected**. Its null series have every second reported.
- `docs/phase3_diagnostics.md` 2026-05-09 — **unaffected**. Its synthetic archives are complete.

No earlier measurement is disturbed. The census: every synthetic control builds its windows through one constructor with every cell valid (`controls.runners.power_sweep._windows_from_trial_sums`); the synthetic archives carry no null trial, and the one mask that silences eggs keeps two in three reporting at every second (`controls.phase4_fields.diurnal_offline_mask`); Study 2's contaminated bins silence one egg of 12 or 30; every other caller passes a series with no missing second. The level-2 figures of amendment 2026-08-25, which are not a diagnostics entry, are re-measured in the basis entry: the old feature reproduces them.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-11.

## 2026-11-12 — a clean Phase 5 beside a weak Test A is a mixed pattern; §8's "primary analysis" is named; generator routing at the zones is reported before lock

**Status of analysis at time of amendment:** none on the real archive. The outcome assembly is unwired, no §8 arm is wired to a report, and the one recorded run that comes through the assembly is re-read below.
- **Found by:** amendment 2026-11-10 (sixth entry), which left four questions open; they are lock-in reminders 16–19. Reminder 21 is the same day's note on a marginal Phase 5 beside Outcome 2.
- **Decided:** by the owner on 2026-11-12, the recommendation taken on each.

**Sections affected:**
- `pre_registration.md` §7.4: Outcome 2 (a note on Phase 5), Outcome 8 (its dated note on the routings), Outcome 11 (a dated note). Also §8 (a paragraph after "How the arms are read") and Appendix A (the §8 arms row).
- `proposal_v2.tex` §7.2 (Named Outcomes): Outcome 2's Phase-5 clause, now the pre-registration's reading, and a sentence closing Outcome 11. Also §9 (the robustness item): a sentence naming the primary analysis. The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The decisions** (the owner, 2026-11-12):
1. **A clean Phase 5 beside a weak Test A is a mixed pattern** (reminder 16). Outcome 11's "no primary test in the clean-rejection zone" reads Phase 5's joint-RBF test too. This covers Phase 5 in the clean-rejection zone beside a Test A that is marginal, indeterminate or in the tension cell, with no §7.2 rejection. That is not Outcome 11, which the assembly had read, and not Outcome 8, which needs Test A in the null zone. Unless Outcome 5 or 13 takes it, it goes to §7.5 as a mixed pattern, as amendment 2026-11-06 sent a clean Test B or C. Outcome 8's margin caveat names this pattern: an aggregate-visible effect just below the detection margin, where Test A is still climbing and Phase 5 has saturated. Reading it as "insufficient resolution" would have stated that no test resolved anything beside a clean rejection.
2. **A Phase 5 short of a clean rejection does not keep a result from Outcome 2** (reminder 21). This keeps the reading of amendments 2026-11-06 ("all tests" are the three §7.2 tests) and 2026-11-10 (sixth entry: a marginal or indeterminate Phase 5 gives no verdict). Outcome 2 now says so, and its Phase 5 zone is reported beside it. The proposal's Outcome 2 required "Phase 5 matrix-level tests" to be null and now carries the pre-registration's reading, which §7.4 governs.
3. **§8's "primary analysis" is named** (reminder 18). The out-of-bound and error-list arms each re-run Tests A, B and C, Phase 5's joint-RBF test, and Phase 4's §6.6 enrichment test, with Outcome 5's Q from the same scan, at the headline's configuration. These are the tests that place a result in a §7.4 outcome. Test D is its own arm. The §6.8.6 gate and the §6.9 battery qualify an outcome rather than place it, and are not re-run on these arms. That is stated in §8. The Phase-4 re-scan is the costly part, and its cost is priced before it runs.
4. **Generator routing at the zones is reported before lock** (reminder 17). The recorded routings of generators (ii) and (v) count a rejection at α = 0.05 on each test, and the outcomes are read on the §7.1 zones. When the §9 calibration and the §6.8(v) control are re-run before lock, the routing of (ii), (iii) and (v) at the zones is reported beside them, §7.5 cells included. It gates nothing.

**A conformance fix, not a decision** (reminder 19). §6.8's "Replicate counts" says that with no Phase-5 floor "Outcome 8, which reads Phase 5 on that floor, is not reached either; that is reported, and blocks nothing". The lock-in gate listed Outcome 8 as reachable whatever the floor. It now lists Outcomes 1, 4 and 8 as not reached when the final curve never reaches 0.80, and lock-in still proceeds.

**Chosen over:**
- for decision 1, keeping Outcome 11 with Phase 5 read as outside its "primary test", or calling the pattern Outcome 8;
- for decision 2, requiring Phase 5 not to be marginal, which would have moved 51 of the 1,350 Outcome-2 replicates of the recorded null run to Outcome 11 on a p the protocol says decides nothing;
- for decision 3, re-running Test A alone, Tests A–C alone, or every outcome input including Test D, the gate and the battery;
- for decision 4, leaving the zone routing unmeasured and disclosed.

**The cost, stated.** Under the complete null, 3 of 1,920 replicates move from Outcome 11 to §7.5, r = 70, 1722 and 1801. A fourth replicate with the same two zones is a suggestive confirmation through a clean Test C. No rate moves, and neither does the 1.6% headline, which reads no route. On an effect the cell's frequency is what decision 4 measures. The two §8 arms now hold every outcome-placing test each, so the arms table is larger, and an arm that rejects where the headline does not is still not a rejection.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-10 — **re-measured**. Its production routing is re-read through the new route, on a scratch copy of the records: strict, Outcome 11 520 → 517 and §7.5 3 → 6, every rate and the headline unchanged. The entry carries a dated note, with Phase 5's zone beside Outcome 2.
- `docs/phase6_diagnostics.md` 2026-11-06 — **re-measured**. One replicate in its 0–479 table, r = 70, moves from Outcome 11 to §7.5. The entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-11-09 — **re-measured**. The same replicate in its table, and its four production readings re-read. The entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-07-10 — **unmeasured**. Its routings of generator (ii) count a rejection at α = 0.05. What each generator routes to at the zones is owed by decision 4, before lock.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-12.

## 2026-11-12 (second entry) — §6.2's max-statistic adjustment is single-step

**Status of analysis at time of amendment:** none on the real archive.
- **Found by:** the `supervised/` review round, chunk 1, conformance lens, finding F3 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-12, the recommended reading.

**Sections affected:**
- `pre_registration.md` §6.2 (a dated note on the family-wise sentence).
- `proposal_v2.tex` is not affected. Its contingencies item on Test B names the max-statistic and defers to §6.2, which is normative.
- `proposal_study2.tex` is not affected.

**The change.** §6.2 said family-wise control "uses the max-statistic permutation across levels" and did not say whether single-step or step-down, two procedures of Westfall and Young (1993) that are valid under the same condition. Test B has always computed the single-step form: each level's adjusted p is held to the maximum over all levels. Step-down holds a level only to the maximum over the levels not yet stepped past, so it is uniformly at least as powerful per level. The two give the same smallest adjusted p, which is §7.2's zone p. On a constructed sample with effects at levels 1 and 3, level 1 reads 0.529 single-step and 0.0975 step-down, and the zone p is 0.0005 under both. Nothing in `src/` reads a per-level adjusted p for a verdict.

Now §6.2 names single-step and cites Westfall and Young. The reading not taken is step-down. It would have made the reported per-level p's less conservative and moved no zone or verdict, and it would not have resolved finding F1, the scale the maximum is taken over: in that sample, level 1 stays above 0.05 under step-down. F1 is with the owner, pending a measurement.

**Measurements affected:** none. No number moves: the code already computes the single-step form.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-12.

## 2026-11-13 — Test B's family-wise p is single-step maxT on standardised level statistics, so the selected c no longer decides which level it follows

**Status of analysis at time of amendment:** none on the real archive. Test B's zone p has no production consumer: `s1-test-b-zone-p` is implemented and unwired.
- **Found by:** the `supervised/` review round, chunk 1, conformance lens, finding F1 (`docs/supervised_review_2026-11-10.md`), and measured as the owner chose.
- **Decided:** by the owner on 2026-11-13. The measurement's pre-fixed rule recommended this procedure.

**Sections affected:**
- `pre_registration.md`:
  - §2.3 (H₀ˡᵉᵛᵉˡ's family-wise sentence);
  - §6.2 (a dated note after the 2026-11-12 one);
  - §7.2 (the zone table's row B);
  - §10 (a dated note on Test B's fallback row).
- `proposal_v2.tex`:
  - §7.3, the combination paragraph's Test B input;
  - §7.5, the Test B item, a sentence on the standardised single-step maximum.
  - The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding.** Test B's zone p, and its per-level adjusted p's, took the maximum over levels of the raw c-weighted MMD²ₙ. Level n carries c^{2n}, so c decided which level the maximum followed. The c is selected by §9.1 for Test A's power, on the tuning set after registration.
- **At the §9 geometry:**
  - at c = 0.5 the top 5% of the null maximum was shared (level 3 0.49, level 1 0.24);
  - at every c ≥ 1 level 5 owned at least 0.95 of it;
  - raw maxT read Test B clean in 7 of 20 clean-Test-A replicates on generator (ii) at c = 1.5, and in 21 of 49 at c = 1.
- **On one constructed sample** the zone p read 0.0075, 0.0005, 0.0020 and 0.0055 at c = 0.25, 0.5, 1 and 2, with bit-identical unadjusted p's.

**The measurement** (`docs/preregistration_design_notes.md` 2026-11-12, the design and rule fixed before any replicate; `docs/phase3_diagnostics.md` 2026-11-13, the result).
- **What was run.** 200 replicates at the §9 geometry, of the null and generators (i), (ii), (iii) and (v), at every c of §9.1's grid. Raw maxT, standardised maxT, minP and Bonferroni were read off one permutation pass. Every procedure holds the null.
- **The rule's criterion.** Each procedure's worst share of clean-Test-A replicates that it also reads clean, over the generators and c.
- **Worst cases:** raw maxT 0.35, standardised maxT 0.81, minP 0.77, Bonferroni 0.71. Standardised maxT leads.
- **At the provisional c = 0.5** it reads at least as many clean-A replicates clean as raw maxT on every generator: 91 against 91, 93 against 88, and 80 against 79.

**The change.**
- Each level's observed and permuted statistics are centred and scaled by the mean and SD (ddof = 1) of its B permuted values before the maximum.
- A level with no spread standardises to zero, and its observed value to ±∞ unless it ties.
- Still single-step, still a max-statistic, still Westfall and Young's (1993), and still counted as §6.1 counts.
- The zone p is the smallest adjusted p, as before.
- §10's Bonferroni fallback and its trigger are unchanged.

**Chosen over:**
- **minP.** Exactly balanced across levels; its worst case was 0.77.
- **Keeping raw maxT and disclosing the dependence on c.** At any selected c ≥ 1, Test B would be mostly a level-5 test.

**A point the owner was shown with the decision.** The criterion rewards the procedure that agrees most often with a clean Test A. §7.2 already states that Test B cannot contradict Test A, only fail to localise it. So what this choice removes is a failure to corroborate that came from the weighting, not from the data. Standardised maxT also has the highest unconditional power of the four: 0.51, 0.63 and 0.64 on (i), (ii) and (iii).

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-11-13 — **basis**. The measurement and its rule's reading.
- `docs/phase3_diagnostics.md` 2026-11-12 — **basis**. The 60-replicate run and the exchangeability run that opened the question.
- `docs/phase6_diagnostics.md` 2026-10-10 — **unmeasured**.
  - Its Test-B arm, and the paired routing's B zone, read raw maxT (`p_maxstat`).
  - Its records hold the per-level unadjusted p's and the raw maximum's p, not the permuted level values, so standardised maxT cannot be re-read from them.
  - Under the null every procedure held at 0.05 here, but which replicates read B clean is not the same. The headline is re-measured at the lock-in re-run.
  - The entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-11-06 — **unmeasured**. Its split between Outcomes 2 and 11 reads B's zone through the same `p_maxstat`. The entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-11-09 — **unmeasured**. The same, and it carries a dated note.
- `docs/phase6_diagnostics.md` 2026-09-25 (second entry) — **unaffected**. §6.8.4's verdict reads only the per-level unadjusted p's, which this change leaves alone. Its row recording that the adjusted p's move with c describes the procedure this amendment replaced.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-13.

## 2026-11-13 (second entry) — Outcome 5 is read last with Q reported beside every outcome; Outcomes 8 and 13 together are a mixed pattern; a replication fragile signal does not reopen a null; Appendix A's two p ≥ 0.20 rows follow §7.1

**Status of analysis at time of amendment:** none on the real archive. The outcome assembly is unwired.
- **Found by:** the `supervised/` review round, chunk 2, commitments lens, findings K1, K2 and K4 (`docs/supervised_review_2026-11-10.md`).
- **Decided:** by the owner on 2026-11-13, the recommendation taken on each.

**Sections affected:**
- `pre_registration.md`:
  - §7.4, Outcome 5 and Outcome 13 (dated notes);
  - §7.3 (a sentence on a replication fragile signal);
  - Appendix A (the two p ≥ 0.20 decision-zone rows).
- `proposal_v2.tex` §7.2 (Named Outcomes), Outcome 5 and Outcome 13 (a sentence each), and §7.3, the replication-set paragraph (a clause). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The findings.**
- **K1, Outcome 5's overlaps.** Outcome 5's criterion reads Phase 4 alone: not enriched, and Q above 18.42. Across the assembly's enumerated input space it can therefore hold beside Outcomes 3, 4, 6, 7, 8 and 12 (2,255 combinations a consistent run can give). Neither conjunct set contains the other, so the §7.4 preamble sends each such overlap to §7.5. The assembly instead read Outcome 5 only on the non-rejection path, after Outcomes 8 and 13, and carried no Q on a rejection. No clause stated that order.
- **K1, Outcomes 8 and 13.** Outcome 13's conjuncts (enrichment, with Test A in the null or indeterminate zone) can hold beside Outcome 8's in 600 such combinations, and the assembly read them as Outcome 8.
- **K2.** §7.3 says a null or inconclusive main "stands as final only if the replication set does not itself reach suggestive confirmation, and a replication rejection reopens the result under §7.5". `combination.final_verdict` returned the reopening, but nothing carried it into the assembly, so a reopened full null still read Outcome 2. That half is a conformance fix and is built. The owner was asked one reading: whether a replication fragile signal is a "replication rejection".
- **K4.** Appendix A's two p ≥ 0.20 rows still read "ES CI contains 0" and "excludes 0". They predate §7.1's amendments of 2026-10-07 (fifth entry) and 2026-11-09, which read each test against its own null value and Test C one-sided. Transcribed, they would make Test C's clean null unreachable.

**The decisions** (the owner, 2026-11-13):
1. **Outcome 5 is read last.** It applies only short of a §7.2 rejection, a fragile signal and Outcome 8. Beside every other outcome its criterion is reported, as Phase 4's enrichment is beside a rejection. No routing moves. The assembly now carries Q's reading on every routed result.
2. **Outcomes 8 and 13 together are a mixed pattern.** They are reported under §7.5 with both readings stated, as the preamble says.
3. **A replication fragile signal does not reopen a null or inconclusive main.** §7.2 caps it, and §7.3's downgrade branch does not let a fragile replication save a strong rejection either.
4. **Appendix A's rows are reworded** to §7.1's text. No rule changes.

**Chosen over:**
- for 1, the literal preamble, which would move those 2,255 combinations to §7.5, and Outcome 5 as a modifier on every outcome;
- for 2, Outcome 8 first (the assembly's order) and Outcome 13 first;
- for 3, reading a fragile replication as a rejection;
- for 4, leaving the rows with §7.1 governing.

**Built with it.**
- `OutcomeInputs.replication` takes §7.3's disposition, and a `REOPENED` null or inconclusive main goes to §7.5 with its own pattern as the base pattern.
- Outcomes 8 and 13 together go to §7.5.
- `BaseOutcomeResult.phase4_q_above_band` carries Q's reading.
- Of the assembly's enumerated cells, 1,200 of Outcome 8's 2,400 move to §7.5.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-10 — **unaffected**. Its paired routing was re-read through the new assembly on a scratch copy of the records. Every count in all four readings is as the 2026-11-12 note gives it: no Outcome-8 replicate of the null run is enriched, and the records carry no replication verdict.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-13.

## 2026-11-13 (third entry) — the lock is two commits, R and K; the verdicts are tied to R by their imports; the freeze is machine-checked; the verdict files go to OSF, their hashes to git

**Status of analysis at time of amendment:** none on the real archive. Nothing has been registered, and no lock-in verdict has been computed at a frozen commit.
- **Found by:** lock-in reminders 1, 3, 4 and 13, raised over the review rounds since 2026-09-24. They are recorded in the registry's `s1-calibration-lock-record`, `s1-post-lock-freeze` and `s1-lock-in-verdict-commit-tie`.
- **Decided:** by the owner on 2026-11-12, the recommendation taken on each.

**Sections affected:**
- `pre_registration.md`: the header's companion-code line; the Lock-in clause (a section after its last paragraph); §9's preamble; §11's build-status line on `configs/registered.yaml`.
- `proposal_v2.tex` §5.3 (the calibration paragraph's sentence on the commit hash). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The finding.**
- **One commit in the text, two in practice.** The Lock-in clause, §9 and §11 speak of one commit, appended "at the moment of locking". But registration has to come before the archive is read: §11's check 2 and the pseudorandom clone read the archive (amendment 2026-11-10, fifth entry). `configs/registered.yaml` is written by §9 on the tuning set, so it is committed after registration. A registered document cannot then take its hash.
- **A tie that checks nothing.** The lock-in gate accepts any commit string, and it judges a verdict's timing by file modification time, which inverts §9's order and depends on the filesystem.
- **No freeze check.** Nothing checks the post-lock freeze the clause states.
- **No home for the verdict files.** They have nowhere to live: `results/` is not committed.

**The decisions** (the owner, 2026-11-12):
1. **R is the lock** (reminder 13). It holds the protocol and all the code and is recorded at registration. **K** adds only `configs/registered.yaml` and the calibration lock record, which is checked by machine. K's hash is filed on OSF as an update to the registration before any main-set file is read.
2. **Hashes in git, files on OSF** (reminder 1). K carries a manifest of every lock-in verdict file: path, SHA-256, the commit it ran at, and size. The files themselves go to the OSF project with K's update. `results/` stays out of git, and the one-real-fixture rule gains no second exception.
3. **The verdicts are tied to R by their imports** (reminder 4). Each verdict records the git blob hash of every `gcpsig` module it imported and of its driver, with a clean tree, and the gate requires each to be R's blob.
   - A Study 2 or documentation commit therefore does not invalidate a Study 1 verdict, while any change to code a verdict ran does.
   - This replaces the modification-time check.
   - Nearly every recorded verdict ran on code that has since changed, so the lock-in suite is re-run at R's code. Item 8 of the reminders had already planned that re-run, and it is on the order of 10,000 core-hours, most of it §6.8.5's kNN tasks.
4. **The freeze is built now** (reminder 3), so the review reads it before lock. After R, a change to Appendix A, to §7's decision rules or to §4.3's splits needs an amendment entry dated after the lock that names it. So, after K, does a change to `configs/registered.yaml`. It also enforces that K differs from R in nothing but its two files.

**Chosen over:**
- for 1, two linked OSF registrations;
- for 2, committing the verdict files as a named exception, or keeping them local with checksums only;
- for 3, a verdict's commit equal to R exactly, its `src/` tree equal to R's, or no tie, disclosed;
- for 4, building the check at lock, or disclosing that the freeze is not machine-checked.

**Measurements affected:** none. No recorded measurement depends on how the lock is recorded or how a verdict names its code.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-12.

## 2026-11-13 (fourth entry) — §11's check 1 reads GCP's two pages through a pinned correspondence and fails an accepted event with no published value; four registry windows take their dates from GCP's event pages; the whole-window echo reads only complete windows; a main-set clone goes through the Phase-4 scan after K

**Status of analysis at time of amendment:** none on the real archive. GCP's results page and 16 of its event pages were read on 2026-11-13, at the owner's go-ahead. No RNG data was read.
- **Found by:** lock-in reminders 14, 15, 22, 24 and 28, and check 1's first run (`docs/phase1_diagnostics.md` 2026-11-13).
- **Decided:** by the owner on 2026-11-13. The recommendation was taken on each, and on #350 the day.

**Sections affected:**
- `pre_registration.md`:
  - the Lock-in clause (a paragraph after the OSF list);
  - §4.2 (the unspecified-event rule's note);
  - §5.1 (the echo's sentence) and §5.2 (a paragraph on event pages);
  - §6.8 item 5 (a-iv)'s clone sentence and (c)'s substrate;
  - §7.4 Outcome 5 (a sentence) and Outcome 8's item (iii) (where S is read);
  - §11 check 1 (the count and the correspondence);
  - Appendix A (the published-record row, and a row for the main-set clone).
- `proposal_v2.tex`: §5.1 (Phase 1's gate, the echo's sentence in Phase 2, the event-window paragraph in Phase 3) and §7.2 (Outcome 5). The PDF is rebuilt.
- `proposal_study2.tex` is not affected. Study 2 has no whole-window echo, and its own registry is GDELT's.

**The findings.**
1. **Check 1, first run (reminder 14).** The reader had never seen GCP's page, and it read 315 of 513 rows. Every number from 317 is written `~317`, and event 104's value is printed `-.064`. With both read, GCP's 500 are the table's rows without an asterisk; the 13 starred rows are the "13 of the originally specified events [...] excluded from the formal set" of a comment in the page's source. The two pages differ:
   - **in four events.** Earthdance 2010 (#344) is accepted, with no published value. Chilean Miners Rescued (2010-10-13) and International Peace Day 2015 are published, with no registry row. Troy Davis Execution (#392) is accepted, but its End lies before its Begin, so it fails to parse.
   - **in three numbers.** The table's `~344` to `~346` are the registry's 345 to 347.

   The tilde marks those numbers, and the page gives no legend for it.
2. **The composite.** The 500 values compose to 7.3119 as ΣZ/√n: within the 0.002 band by 0.0019, and five to eight rounding deviations above what rounding alone allows. A value, or the set GCP's total was computed on, differs from the table's. Nothing read so far says which.
3. **The registry's dates.** GCP's event pages correct four registry windows. On the 2026-09-26 snapshot, #350's window is dated 2006-11-04 for the 2010 election, #488's falls a month early on a Monday, #505's a month early, and #392's End a day before its Begin. In each case the page and the results table agree with each other. In eight other date disagreements the results table is wrong, and the page and the registry agree.
4. **The count (reminder 22).** Check 1 counted published values, so 500 values beside an accepted event with none passed.
5. **The echo (reminder 28).** Since 2026-11-11 the feature leaves out a sub-path holding a second no egg reports, and at τ_s = T the whole window is that sub-path. The echo kept such a second as a zero increment, which shrinks the window's second moment, the artefact amendment 2026-11-11 (fourth entry) removed from the feature. Outcome 8's signed shift S is read off the echo's level-2 diagonal. So an outage second read as zero variance and pushed S toward the deficit direction, the direction §7.4 reads under the Outcome-8 family.
6. **The clone and the scan (reminder 15).** §6.8 item 5 (a-iv) and (c) left a clone through the scan conditional. §6.8.1's clone covers the tuning span, whose Q would need a band of its own.
7. **The clone's files (reminder 24).** GCP's own clone marked each file's `11,1` header line as pseudorandom. Ours keeps every file as the archive holds it and labels the directory.

**The decisions** (the owner, 2026-11-13):
1. **Fetch the table now; every accepted event needs a value** (reminders 14 and 22).
   - The snapshot is pinned by its sha256 (`e13d7abe…`).
   - The two pages are read through `configs/published_results_correspondence.json`, tied to that snapshot. It names the three renumbered rows, the two published events with no registry row, which are composed into the 500, and Earthdance 2010.
   - A difference it does not name fails check 1, and so does one it names that is not there.
   - On the snapshot, check 1 passes: 498 registry events and two named ones, 7.3119 as ΣZ/√n. The 0.0019 and what it implies are reported beside it, and the band is not moved.
2. **The analysed set is the registry's, with the four typos repaired** (499 events).
   - Earthdance 2010 stays in, and the two unregistered events stay out. An event registered and then never reported, or one reported without a registry row, is what a sceptic of post-hoc curation asks about, in both directions.
   - §5.2 now lets an override take a window's date from GCP's own page for the event, keeping the row's times of day. The four entries are #392 (2011-09-22 00:00:00 to 05:59:59), #350, #488 (2014-10-22 14:00:00 to 19:59:59) and #505 (2015-06-18 00:00:00 to 07:59:59).
   - #350's page says "Wednesday" while miscounting the election day, so the date is a choice. The owner chose 2010-11-03, the real Wednesday, which the results table also gives. The window is 12:00:00 to 19:59:59.
   - On that snapshot §4.2's unspecified-event rule now excludes no event.
3. **The echo reads only windows with every second reported** (reminder 28). The number left out is reported. The echo is then the feature at τ_s = T for every window it reads, and S is read on the same windows. Built as `gcpsig.paths.features.whole_window_echo`.
4. **One main-set clone goes through the real scan after K** (reminder 15).
   - It runs before the real scan's result is read, and is the first main-set read after K.
   - Its Q is read against 18.42 and reported beside Outcome 5's, as what the archive's coverage gives with random values. (c)'s diurnality is measured on it too.
   - It gates nothing. Its cost is one scan replicate, about 560 core-hours.
5. **No in-file marker** (reminder 24). The directory label stands, and the fifth entry of 2026-11-10 is unchanged.

**Chosen over:**
- for 1, counting published values as before; and holding the fetch;
- for 2:
  - analysing GCP's 500 exactly, with Earthdance 2010 out and the two unregistered events in;
  - the registry as parsed, with #392 out and three windows on the wrong days;
  - for #350, 2010-11-04, the row's own month and day, or leaving the event out;
- for 3, keeping the zero increments with their count reported;
- for 4, a tuning-span clone before K with a band of its own, or no clone through the scan;
- for 5, a checked marker record, which the real archive's reader would refuse.

**Measurements affected:**
- `docs/phase1_diagnostics.md` 2026-11-13 — **basis**. Check 1's run, the event pages, and every number above.
- `docs/phase1_diagnostics.md` 2026-11-10 — **unaffected**. Its model of the bands reads 500 events and about 475 computed, whichever events they are. The difference it left unexplained, the registry's 498 against GCP's 500, is the four events above.
- `docs/phase2_diagnostics.md` 2026-08-24 — **unaffected**. It measured the echo's identity with the feature on windows with every second reported, the windows the echo still reads.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-13.

## 2026-11-14 — an event's set is its centred window's; §4.2's bar is read per window; §4.5 is read on the analysed window, from time outside every registered window, on a minute grid, with no two baselines sharing a second; the error-list arm reads as the out-of-bound arm

**Status of analysis at time of amendment:** none on the real archive. No baseline has been matched on the archive; the §9 engine draws synthetic baselines.
- **Found by:** the design of the real-archive driver (`docs/preregistration_design_notes.md` 2026-11-14), written for lock-in reminder 29 before any build.
- **Decided:** by the owner on 2026-11-14, the recommendation taken on each.

**Sections affected:**
- `pre_registration.md`: §4.2 (the null-trial bullet), §4.3 (a paragraph on an event's set), §4.5 (a paragraph on the window matched and the pool), §8 (the error-list arm), and Appendix A (the baseline-matches row).
- `proposal_v2.tex`: §4 (a sentence after the splits table; the exclusion rules' 30% sentence), §5.1 (the baseline-matching paragraph) and §9 (the robustness item's error-list arm). The PDF is rebuilt.
- `proposal_study2.tex` is not affected. Study 2 has its own time split and matches nothing on §4.5.

**The findings.** Designing the driver reached eight points the binding text does not settle.
1. **An event spanning two sets.** §4.3 gives date ranges and no rule for such an event. Four accepted New Year events have registered windows crossing a boundary: #42 and #43, and #494 and #495.
2. **"Non-event periods"** (§4.5) is not defined.
3. **The candidate grid** is not stated.
4. **Overlap among baselines** is not stated. Windows are §6.1's exchangeable units, and two that share seconds are not independent draws.
5. **§4.2's bar** names "their window", and §5.3 gives each event four.
6. **The error-list arm.** §8 states how the out-of-bound arm reads the primary analysis's admissions and matches, and says nothing of the error-list arm.
7. **"Event start"** (§4.5, criterion 1). For an event longer than T, the analysed T-window is centred on the registered window's median second. A 24-hour event's 900-s window therefore begins about 12 hours after the registered start, and matching on the registered start would put its baselines at another time of day.
8. **An event whose centred window reads two sets.** The rule for 1 needs a case for this, though none occurs.
9. **Criteria 1 and 2 near midnight.** A window starting Saturday 00:30 is within an hour, by time of day, of Friday 23:40, which is another weekday.
10. **Criterion 4 across leap years.** "±45 days of the event's day of the year" has no stated distance.

**The decisions** (the owner, 2026-11-14):
1. **An event belongs to the set its centred T-window reads.**
   - On the pinned registry every parsed event's centred window lies in one set at every T: 42 tuning, 451 main, 17 replication. Of the accepted events, it is 34, 448 and 17. §4.2 keeps the 11 events GCP's Include column rejects in every analysis but Phase 4's, so Phase 3's main set holds 451 before §4.2's bar and §4.5's matching.
   - *Correction:* the fourth entry of 2026-11-13 called the registry's 499 accepted events "the analysed set". That count is of accepted events. Phase 3 also analyses the 11 GCP rejects, 510 parsed events in all.
   - #42 and #43 fall in the tuning set, and #494 and #495 in the main set.
   - An event whose centred window reads two sets at some T is excluded at that T and reported (8).
2. **A non-event period is time outside every registered window of every parsed event,** accepted or rejected, with no buffer. Registered windows cover 4.02% of the main set's minutes.
3. **Candidates start every minute,** on the second within the minute at which the matched window starts.
4. **No two baselines of a contrast share a second.** Events are matched in registry order, each from what the earlier draws left.
5. **§4.2's bar is read on each contrasted window's own cells,** each T-window and each §6.4 perturbed window, as §6.4 already admits perturbed windows.
6. **The error-list arm reads as the out-of-bound arm.** The primary analysis's admissions, matches and complete sub-paths are used, and then the arm's exclusions are removed from windows and baselines alike.
7. **§4.5's criteria are read on the window being contrasted:** its start, weekday, day of the year, active eggs and cells.
8. **An event whose centred window reads two sets at some T** is excluded at that T and reported, as decision 1 states.
9. **Criteria 1 and 2 are each read on the candidate's own start.** Time of day is read circularly, and the weekday is the candidate start's date's. Friday 23:40 fails criterion 2 for a Saturday-00:30 window, and Saturday 23:40 passes both.
10. **Criterion 4's distance is in calendar days,** from the candidate's start date to the nearest date carrying the window's day-of-year number, in the candidate's year or the year either side.

**Chosen over:**
- for 1, the set of the registered start, or excluding the four straddling events;
- for 2, accepted events only, or a buffer around each window;
- for 3, a candidate on every second;
- for 4, no overlap within an event only, or none checked;
- for 5, admission at the headline T carried to every T;
- for 6, re-matching on the arm's cells;
- for 7, the registered event's start;
- for 8, the set holding the window's midpoint;
- for 9, one ±1-hour interval around the window's start, on days of the window's weekday;
- for 10, day-of-year numbers compared circularly modulo 365.

**Measurements affected:** none. No recorded measurement matched baselines on the archive or assigned an event to a set. The §9 engine and every synthetic measurement draw their baselines as null windows of their own.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-14.

## 2026-11-14 (second entry) — Tests A and B read their p ≥ 0.20 interval on the side their p tests, from a 10,000-resample event bootstrap

**Status of analysis at time of amendment:** none on the real archive. The event bootstrap for the MMD² tests is being built with the Phase-3 driver's fifth piece.
- **Found by:** the driver's design (`docs/preregistration_design_notes.md` 2026-11-14). Zoning Tests A and B needs §7.1's p ≥ 0.20 input, which the registry's `s1-zone-effect-inputs` lists as absent and whose side was left open by the entry of 2026-11-09.
- **Decided:** by the owner on 2026-11-14.

**Sections affected:**
- `pre_registration.md`: §7.1 (the clean-null and tension rows, and a paragraph after the one-sided note) and Appendix A (a row for the bootstrap).
- `proposal_v2.tex` §7.3 (the clean-null and tension items). The PDF is rebuilt.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **The side.** Since the entry of 2026-11-09, Test C's interval is read on the side its p tests. Tests A and B kept the two-sided reading "until their event bootstrap is built and the same question can be measured". Their p counts permuted MMD² values at least as large as the observed one, and a bias-corrected interval can lie wholly below 0. Read two-sided, such an interval beside p ≥ 0.20 is the tension cell, though a negative MMD² is no effect.
2. **The count.** No resample count is registered for this bootstrap. Appendix A's only bootstrap count, 5,000, belongs to §6.9.1 and §6.9.3.

**The decisions** (the owner, 2026-11-14):
1. **One-sided.** Tests A and B are in the tension cell only when their interval lies wholly above 0. One wholly below 0 is a clean null.
2. **10,000 resamples,** matching B.

The interval is §6.9.5's convention at the headline configuration:
- the event rows are resampled against the fixed baselines;
- each resample's linear MMD² is taken less its own tr(Σ̂)/n;
- the 95% percentile interval is read.

Test B's effect measure is the same total MMD², so the two tests read one interval. Phase 5's joint-RBF MMD² keeps the two-sided reading. The decision was taken before the measurement the entry of 2026-11-09 anticipated.

**Chosen over:**
- for 1, the two-sided reading, which §7.1 stated;
- for 2, Appendix A's 5,000.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-10-10 — **unmeasured**. The tree under the complete null read Tests A and B at p ≥ 0.20 as clean nulls, the bootstrap being unbuilt. A replicate whose interval lies wholly above 0 now reads the tension cell, which §7.2 treats as indeterminate, so its outcome rates move and have not been re-read.
- `docs/phase6_diagnostics.md` 2026-11-06 — **unmeasured**, for the same reason: its Outcome 2 and 11 rates read the MMD² tests' cell as a clean null.
- `docs/phase6_diagnostics.md` 2026-11-09 — **unmeasured**, for the same reason; its own text says so ("p ≥ 0.20 still reads as clean null for Tests A and B here").

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-14.

## 2026-11-14 (third entry) — §10's Test B fallback trigger is read paired, on §9's injections and §7.6's directional cells; the generators' routing at the zones reads Test C against a shared null and routes Phase 4 both ways

**Status of analysis at time of amendment:** none on the real archive. Neither reading has been measured: both run at the lock-in re-run, after §9 selects c and sets the floors.
- **Found by:** building lock-in reminders 2 and 17, which the owner had decided in principle (amendments 2026-11-13 and 2026-11-12, decision 4). Each needed a reading the protocol does not give.
- **Decided:** by the owner on 2026-11-14.

**Sections affected:**
- `pre_registration.md`:
  - §10, a dated note on the row "Test B's max-statistic FWER is dominated by one level";
  - §7.4 Outcome 8, a dated note after the note of 2026-11-12.
- `proposal_v2.tex` is not affected: it states neither the fallback's trigger nor the routing report. No cascade.
- `proposal_study2.tex` is not affected.

**The findings.**
1. **§10's trigger fires by construction when read per replicate.** It reads "level n's FWER-adjusted p-value cannot reach α although its unadjusted p-value does". An adjusted p is never below its unadjusted one, so any run has replicates with the unadjusted p below α and the adjusted p above it. Read per replicate, the trigger fires on every run, the flaw amendment 2026-09-01 removed from the trigger before it. Nor does it say which §9 injections it is read on, at what point of their curves, or how the level n is named.
2. **The routing at the zones (decision 4) had no way to read Test C or Phase 4.** Test C's zone needs its label-permutation p, which at B = 10,000 costs about 850–1,300 core-hours a replicate. Phase 4's enrichment decides Outcome 1 against 4 on a correlation-locus rejection with Phase 5 relational, and Outcome 8 against the 8 and 13 mixed pattern on a clean-null Test A. The synthetic replicates have no archive for Phase 4 to scan.

**The change.**
1. **§10's trigger, read paired.**
   - **Where:** each §9 injection. Generator (ii)'s bracket curve at the selected c is read at its first grid point reaching the target Test-A power, the upper point of ρ\*'s interval. Each directional cell of §7.6's verification is read as a whole.
   - **The level n:** the level with the largest median c-scaled share in that point's replicates, measured in the same replicates rather than assigned by mechanism.
   - **The test:** Bonferroni rejects level n (L·p_n < α) in significantly more replicates than the max-statistic does (p_n^FWER < α). This is an exact one-sided McNemar test on the discordant replicates, at 0.05.
   - **The switch:** if any injection fires, K registers Bonferroni as Test B's family-wise control, and §7.2 zones Test B on the smallest Bonferroni p.
   - **The records:** the bracket's replicates and §7.6's directional cells record Test B's per-level unadjusted and standardised-maxT p-values. The bracket reads them off Test A's own permutations; the directional cells use a fourth child seed at B = 10,000. Neither changes a recorded draw.
2. **The routing at the zones.**
   - **The replicates:** each generator is routed on its control's own replicates:
     - (ii) at ρ_w on the §9 bracket curve;
     - (iii) at its point matched to ρ_w's network variance on the K4 battery;
     - (v) at ρ_w on the §6.8(v) control.
   - **Test C:** its p is the observed AUC against one shared null, the AUCs of the §9 Type-I arm's first 800 complete-null replicates at the same geometry. Under the complete null the AUC's spread across replicates is its permutation distribution, as the run of 2026-10-09 read it (`docs/phase6_diagnostics.md` 2026-10-10).
   - **Phase 4:** each replicate is routed twice, with §6.6's enrichment present and absent, and both tables are reported. Outcome 5's event-independent anomalies read as absent.
   - **Test D and the gate:** Test D reads robust, and the §6.8.6 gate reads survived on a rejection. Both choose only between positive outcomes.
   - **Test C's interval:** the per-fold t-interval until the owner's tier-2 choice. The records hold the outer-fold AUCs, which every eligible candidate is computed from.
   - **The interval at p ≥ 0.20:** Tests A and B read the one-sided event bootstrap (amendment 2026-11-14, second entry). Phase 5 reads its joint-RBF MMD²'s event bootstrap, built the same way on the Gaussian kernel at the observed test's bandwidth. That interval's coverage has not been measured, as the linear one's was.

**Chosen over:**
- For the trigger:
  - reading it per replicate, which fires on every run;
  - a majority of near-misses, which can fire where Bonferroni does no better;
  - reading only the (ii) curve, which leaves the directional mechanism the trigger also covers unread.
- For Test C: running it only on replicates where it can move the outcome, which leaves C's own routing on an effect unreported.
- For Phase 4:
  - routing with enrichment absent alone, under which Outcome 1 is unreachable;
  - drawing enrichment at the null scan's chance rate, which understates what a scan would see under a true effect.

**Cost.** The trigger reads only what the runs record. Most of the routing's cost is Test C's nested CV:
- per replicate, about 300–470 core-seconds, beside about 96 for the control's own tests;
- in all, 3,400 replicates and roughly 470 core-hours, priced from the parts and owed a pilot.

**Measurements affected:**
- `docs/phase3_diagnostics.md` 2026-11-13 — **basis**. Its measurement chose standardised maxT and records Bonferroni's worst case; the trigger now reads the two against each other.
- `docs/phase6_diagnostics.md` 2026-07-10 — **unmeasured**. Its routings count a rejection at α = 0.05; the routing at the zones is owed at the lock-in re-run, as amendment 2026-11-12 recorded.
- `docs/phase6_diagnostics.md` 2026-10-10 — **unaffected**. It is cited for its reading of the AUC's spread under the complete null, which this entry adopts and does not change.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-14.

## 2026-11-15 — the replication set is removed: 2015 joins the main set and §7.3's rule is retired; Phase 4's calendar and span are re-registered, and its control is owed a re-run

**Status of analysis at time of amendment:** none on the real archive. No file of the main set or of 2015 has been read. The project holds the one-day 1998 format fixture, and GCP's published per-event results, fetched on 2026-11-13 for §11's check 1. That table includes 2015's events. §11's check composed all of its values; no 2015 value was consulted for this decision.
- **Found by:** the owner's question of 2026-11-14 about the replication set's size, measured the same day (`docs/phase6_diagnostics.md` 2026-11-14).
- **Verification:** the counts and the calendar below are the pinned registry snapshot's (sha256 `ee5479c1…`), read at this commit by `eventset.plan.plan_event_windows` and `scripts/study1_phase4_control_sizing.py calendar`.
- **Decided:** by the owner on 2026-11-15, after the measurement and a costing of the rework. The recommendation put to the owner was the first alternative under "Chosen over"; the owner chose the fold.

**Sections affected:**
- `pre_registration.md`:
  - §4.2 (the error-list bullet's sentence on 2015);
  - §4.3 (the table; the paragraph on an event's set; the note on the split's asymmetry, replaced);
  - §4.5 (the pool paragraph) and §6.4 (the admission rule's count of sets);
  - §6.6 (the span, the registered calendar, the null's group and its attainable p, the power paragraph's note);
  - §6.8 item 5 (a note on the control's re-run), §6.8.6 (a note on the gate's measured figures) and §6.9's table of mechanisms considered and not tested (the grid-load row);
  - §7.2 (its closing sentence), §7.3 (removed), §7.4 (Outcome 11), §7.7 (the role sentence), §7.8 D3 (a cross-reference);
  - Appendix A (the Phase-4 null, calendar and span rows, and the main-set and replication-set rows).
- `proposal_v2.tex`: §4 (the splits table and the paragraph after it), §5.1 (Phase 4's span), §7.1 (the list of what the outcomes combine) and §7.3 (the suggestive-confirmation item and the replication paragraph). The PDF is rebuilt.
- `proposal_study2.tex` is not affected. It has its own time split and reads neither §4.3 nor §7.3.

**The finding.** §4.3 held 2015 out as a replication set, and §7.3 read it one way: a strong rejection on the main set stood only if the set reached at least suggestive confirmation, and a null or inconclusive main was reopened if it did. On the pinned registry the set holds 17 events (amendment 2026-11-14). Measured on the §6.8.7 synthetic set at that size:
- **Test A** rejects at α = 0.05 in 9.8% of replicates at ρ_w, the GCP's claimed per-event effect, against 5.4% under the null. It reaches p < 0.005 in 2.1%. Its 80% point is 3.81 × ρ_w.
- **§7.3's reading**, with Test D taken as robust: the set reaches at least suggestive confirmation in 3.3% to 7.7% of replicates at ρ_w, and in 0.8% to 3.9% under the null. A real effect of the claimed size would be downgraded 92 to 97 times in 100.
- **No split repairs it.** The detectable correlation scales as 1/√M: the main set's 80% point (`docs/phase6_diagnostics.md` 2026-08-24) times √(450/17) is 3.90 × ρ_w against the 3.81 measured. By that scaling 80% power at ρ_w takes about 260 events, which would leave the main set about 205 and below 80% itself.

**Why it was not seen earlier.** The split and the rule date from the first draft (2026-05-04), which set no event count by power. The 2026-07-10 correction of the effect-size anchor moved power to the event-set level and re-measured the main set, and not the replication set. The note of 2026-07-29 called the 15:1 split deliberate and gave the set's low power as a reason the rule only downgraded. The count of 17 was first written on 2026-11-14.

**The decisions** (the owner, 2026-11-15):
1. **There is no replication set.** The main set is 2000-01-01 to 2015-12-31. The tuning set is unchanged and is still never added to it.
2. **§7.3 is removed.** §7.2's combined verdict on the main set is final. `combination.final_verdict` and the outcome assembly's replication input go with it.
3. **The event sets, on the pinned registry.** At every T, 42 parsed events' centred windows lie in the tuning set and 468 in the main set; 34 and 465 are accepted. #494 and #495, whose registered windows run from 2014 into 2015, no longer cross a boundary.
4. **Phase 4's calendar is re-registered** on the folded main set:
   - 465 accepted events, 429 in the headline, `events_digest` `7710f01b8b9d95c5a416c96f7ac73944084be1a19ebae3b921565f1016701feb`; the file's sha256 is `6fac79fc6905ddc86fc46cc46b1da501b11071826edb7ab3ca9c11bba78fcbb7`. The three rejected events and their digest are unchanged.
   - Nineteen events enter with 2015: its 17, and #494 and #495, which the New-Year exclusion keeps out of the headline (36 events touch 29 December – 4 January, against 34).
   - **Three changes are not the fold's.** The fourth entry of 2026-11-13 re-dated #350 (2006-11-04 to 2010-11-03) and #488 (2014-09-22 to 2014-10-22) and gave #392 a window (2011-09-22, 00:00:00 to 05:59:59), and did not re-register Phase 4's calendar. From that entry to this one the registry as read differed from the registered calendar by those three events, which §6.6 says needs an amendment and a re-run of §6.8.5 (a). This entry is that amendment too. The fourth event that entry re-dated, #505, lies in 2015.
5. **Phase 4's span is the folded main set:** 5,844 days, padded by one day to 835 weeks, so the null's group is 834 whole-week shifts. The smallest attainable p is 1/835, and p < 0.01 means p ≤ 8/835.
6. **§6.8.5 is re-run before lock-in** on the re-registered calendar and span. Its kNN archives are generated again, since their fields are ranks over the whole span, and the three fidelity scans cannot be reused. The scan-fidelity band's standing on the longer span is checked with it.
7. **§6.8.6's temporal axis reads sixteen calendar years.** The gate-validation plan's year count follows.
8. **The design measurements behind §6.6 are not re-measured.** They were read on earlier calendars and grids, and the re-run control is what vouches for the test on the registered ones, as in the second entry of 2026-10-10.

**What is given up, stated.**
- **Study 1's verdict has no out-of-sample check.** Study 2 keeps a time split of two contiguous halves; it replicates Study 2's findings, not this one.
- **The replication set's screen under the null.** A final strong rejection needed the set to confirm, which it did in at most 3.9% of null replicates. A strong rejection now rests on §7.2 alone. Under the null it needs Test A's p < 0.005, so its rate is at most 0.5% before §7.2's other conjuncts.
- **2015 is read as every other year.** The retired note called it the terminal year, when the network was smallest. §6.8.6's leave-one-calendar-year-out axis reads it as one of sixteen.

**Chosen over:**
- keeping 2015 held out and reporting the headline tests on it with their measured power, gating nothing. It needs no re-run and keeps an out-of-sample look, and it leaves 17 events out of the confirmatory test for no decision. This was the recommendation;
- leaving §7.3 as written, with the measured figures stated beside it;
- a larger replication set, which the scaling above rules out.

**The owner's reasons.** One confirmatory sample makes a simpler pipeline; the rule could not do what it was written for; and a split-sample replication remains in the programme, in Study 2, with the limit stated above.

**The original text.**

`pre_registration.md` §7.3, removed:

> If the main analysis reaches **strong rejection**, the replication set must show at least **suggestive confirmation** for strong rejection to stand as the final conclusion. Otherwise the conclusion is downgraded to suggestive confirmation. If the main analysis reaches suggestive confirmation, the replication set is reported alongside but does not upgrade the claim. For a main result of **suggestive null** or **inconclusive** (§7.2), the headline tests are likewise re-run on the replication set and reported alongside: the null/inconclusive conclusion (e.g. Outcome 2's full null, Outcome 11's insufficient resolution) stands as final only if the replication set does not itself reach suggestive confirmation, and a replication rejection reopens the result under §7.5. A replication **fragile signal** is not a replication rejection here and does not reopen it: §7.2 caps it, as the downgrade branch above does not let a fragile replication save a strong rejection *(amendment 2026-11-13, second entry; the owner's decision on finding K2 of the `supervised/` round's chunk 2)*.
>
> If the main analysis reaches **fragile signal**, the conclusion stands as fragile signal. The replication set is re-run and reported alongside but **cannot upgrade** it, consistent with this rule's asymmetry; a replication set that itself reaches only fragile signal or weaker is reported without further downgrade, and a replication set reaching **clean null** on the headline tests is reported as a disconfirming companion, with the conclusion still stated as fragile signal (Outcome 3) rather than reclassified. (Amendment 2026-07-29, closing a gap: §7.2's exhaustive table produces *fragile signal* in 23 of its 128 cells and this rule previously enumerated only the other four verdicts. Test-D fragility is a property of the **main** analysis's window-robustness, which the replication set does not bear on — hence report, do not reclassify.)

`pre_registration.md` §4.3's table held a third row, "**Replication** | 2015-01-01 to 2015-12-31 | Confirmatory replication | Held out completely until main analysis is complete and frozen. Re-run only the headline tests; replication-set role specified in §7.4.", and its note, replaced:

> **Split asymmetry, and what it costs (recorded 2026-07-29).** The main:replication ratio is roughly 15:1, unlike the balanced contiguous halves of Study 2's time-split. The asymmetry is deliberate and follows from the studies' different inferential roles: Study 1 is **confirmatory** and spends a fixed, small power budget (~500 events at ~1/3 σ) on the main test, with the replication set acting as a one-directional safeguard that can downgrade or reopen but never upgrade; Study 2 is **exploratory** and rests its inference on replicated curve shape, so both of its halves must be able to carry the claim. Three consequences follow and are stated here rather than left implicit:
> 1. **A quiet replication set is weak evidence of absence.** One year against fifteen may simply lack power, which is part of why §7.3 permits downgrade but never upgrade.
> 2. **2015 is the terminal year, when the network was smallest**, so the replication set is likely the lowest-power year in the archive rather than a representative one. Where its active-egg count falls below ten, the §6.8.6 genuineness gate's egg axis is inoperative there by construction (a single egg then exceeds the ≤10 % admissibility cap) and must be reported as non-triggering by construction, not as having survived.
> 3. **A single terminal year cannot average over eras.** Study 2's contiguous halves each span all seasons precisely so that season and slow secular drift cannot act as era confounds; the replication set has no such protection. A replication failure may therefore reflect an era or network-composition difference rather than a genuine disconfirmation, and must be read with that possibility explicit — particularly where it would downgrade a strong rejection under §7.3.

§7.4's Outcome 11 carried the conjunct "replication-set behaviour is similarly inconclusive". §6.9's grid-load row read "postdating the 2000–2014 main window". The series begin about 2015, which is now the main window's last year; one year of sixteen does not carry the test, and the candidate stays deferred.

**In the same commit, adding nothing further to the protocol:**
- **The split.** `config.MAIN_SET` ends on 2015-12-31 and `REPLICATION_SET` is gone; `eventset.sets` and `eventset.plan` hold two sets.
- **§7.3.** `combination.final_verdict` and `FinalStatus`, `OutcomeInputs.replication` and the assembly's reopening branch are removed, with their tests. The verdict surface loses its `replication-disposition` slot.
- **The pins.** `PHASE4_CALENDAR_SHA256` and `MAIN_SET_CALENDAR_SHA256` move, and the lock-in gate refuses a §6.8.5 verdict read on the 445-event calendar or the 5,479-day grid.
- **§6.8.6.** `genuineness_validation.N_YEARS` is 16.
- **The measurement's driver.** `scripts/study1_replication_power.py` keeps the rule it measured in a constant of its own, so it still reproduces its records.
- The real-archive driver's replication run (`supervised/phase3/driver.py`, built 2026-11-14) is removed in a commit of its own.

**Cost.** About 14,000 to 15,000 core-hours, nearly all of it the §6.8.5 re-run, scaled from its last run's recorded costs: stage 1's 10,906 core-hours on a span 6.7% longer, stage 2 and the recall replicate about 550, the three fidelity scans about 1,800, and the gate-validation at most 90. §9's calibration at the exact event count was owed before this entry and is not counted.

**In flight.** Stage 2 of §6.6's partial-windows measurement (design of 2026-11-14) was submitted on the 445-event calendar and the 5,479-day grid. Its record will say so. *(2026-11-15, later: the owner chose to measure stage 2 on the re-registered calendar instead. From `3179eeb` its driver reads the folded main set's 5,844 days and the 465-event calendar. Pack 0's 72 records on the old calendar and grid (job 1554598) are set aside, and composing refuses them. The design's own note records it: `docs/preregistration_design_notes.md` 2026-11-13, stage 2.)*

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-11-14 — **basis**. The replication set's power and §7.3's reading on it.
- `docs/phase6_diagnostics.md` 2026-08-24 — **unaffected**. §9's calibration reads the nominal M = 450, and its re-run at the exact main-set count was already owed (§6.8.7). The count it will read is now of the folded main set.
- `docs/phase4_diagnostics.md` 2026-10-16 — **superseded**. The standing §6.8.5 verdict read the 445-event calendar on 5,479 days. The re-run reads the re-registered ones.
- `docs/phase4_diagnostics.md` 2026-10-21 (second entry) — **superseded**. Its Type-I arms on fresh streams are part of that verdict.
- `docs/phase4_diagnostics.md` 2026-10-09 — **unmeasured**. §6.6's power figures were read on the 2026-09-19 power calendar and a 5,474-day grid, already not the registered ones (amendment 2026-10-21), and are not re-measured.
- `docs/phase4_diagnostics.md` 2026-10-02 (second entry) — **unmeasured**. Scan recall's cluster reading (one run holding 17% of a placement, about 28 effective clusters) is the calendar of that date's.
- `docs/phase4_diagnostics.md` 2026-10-02 (third entry) — **unmeasured**. The scan-fidelity band was measured on the main set's 5,479 days; decision 6 checks it on the longer span.
- `docs/phase6_diagnostics.md` 2026-10-10 — **unmeasured**. The tree's complete-null rate reads Phase 4's null arm from the superseded control. On the new lattice that arm's 0.01 tail is eight of 835 positions against seven of 783, so the rate moves by under a tenth of a point, and it never read §7.3.
- `docs/phase6_diagnostics.md` 2026-10-30 — **unmeasured**. Its simulator spread events over 15 calendar years; it is not re-run at 16.
- `docs/phase3_diagnostics.md` 2026-11-14 — **unmeasured**. The matcher was priced at 451 main-set events over 15 years. A run now matches 468 over 16, about a tenth more by its own scaling.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-15.

## 2026-11-18 — Test D's window-robustness criterion reads the four smallest perturbations at 0.05, and the other eight are reported

**Status of analysis at time of amendment:** none on the real archive. No main-set file has been read, and Test D has never run on real data.
- **Found by:** the measurement of the outcome tree under a true effect, which the owner asked for on 2026-11-16 (`docs/phase6_diagnostics.md` 2026-11-16, second entry; lock-in reminder 32).
- **Verification:** three further runs on the §6.8.7 synthetic main set through production's Test D, each with its readings and its criteria fixed in the driver before any replicate (`docs/phase6_diagnostics.md` 2026-11-17, 2026-11-17 second entry, and 2026-11-18).
- **Decided:** by the owner on 2026-11-18, on the recommendation put with the last run's result.

**Sections affected:**
- `pre_registration.md` §6.4 (the window-robustness criterion) and §6.9.5 (the 2026-10-07 annotation that names Test D's bands).
- **Cascade into `proposal_v2.tex`:** §5.1, the Test D item of its Phase 3 paragraph, which states the same verdict rule. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** The criterion of amendment 2026-10-07 (third entry) called a Test A result robust if its p-value stayed in one §7.1 band under all 12 perturbations. Under it a real effect of the claimed size could not reach a positive verdict.
- **Measured (2026-11-16, second entry), 400 replicates a cell.** With ρ_w in the analysed 900 s, §6.8.7's own anchor, Test A rejected in 394 replicates and none of the rejections read robust. At twice ρ_w none of 400 did. With ρ_w held at every second Test D reads, 61 of 387 did. The same rows of later runs: 0 of 791 and 0 of 390 on the anchor.
- **Why, first.** The shifts of ±15 and ±30 minutes move a 900-s window wholly off itself. Those four contrasts hold none of an effect confined to its window and reject at the null's rate, so the p-value leaves its band whatever the effect's size.
- **Why, second.** Where every window holds the effect, the rule needs thirteen permutation p-values in one band. Each perturbed contrast has baselines of its own, and at the claimed size a p-value near 0.005 falls either side of that cut from one contrast to the next.
- **The consequence.** §7.2 caps a fragile rejection at Outcome 3. Outcomes 1, 4, 6, 7, 8 and 12 were therefore out of reach of an effect confined to its window, at any size.

**The decision** (the owner, 2026-11-18):
1. **The criterion.** The Test A result is robust if Test A's p-value is under 0.05 under each of the four smallest perturbations: the start shifts of ±1 minute and the duration changes of ±25%.
2. **The other eight perturbations** are run, plotted and reported as before, and gate nothing.
3. **Unchanged:** the twelve perturbations, the admission of a perturbed window, and §7.2, in which a fragile reading caps any rejection at Outcome 3 and Test D gates only where a rejection exists.

**What was measured of the criterion.** Each figure is on the §6.8.7 synthetic set at 450 events, with the criterion fixed before the replicates were drawn.
- **The claimed effect in the analysed window:** a positive verdict in 664 of 800 replicates, 0.830 (2026-11-17, second entry), and in 337 of 400 on a later seed (2026-11-18).
- **The claimed effect at every second Test D reads:** 682 of 800, 0.853.
- **An artefact of three times the effect's total in the window's first or last minute:** 0.985 to 0.990 of its rejections read fragile, and 0.97 to 0.99 at ten and at sixty-five eggs and with seconds missing from the events.
- **Other worlds (2026-11-18):** 0.87 to 0.93 of a real effect's rejections read robust at ten and sixty-five eggs and with the whole effect in a half or a quarter of the events.
- **No effect:** about a tenth of Test A's chance rejections read robust (17 of 196, 12 of 105 and 14 of 108), and 6 or 7 of 2,000 replicates reach a positive verdict.

**What is given up, stated.**
- **The eight larger perturbations no longer gate.** An effect that is gone when the window moves five minutes is not read fragile for that. The curve still shows it.
- **An effect that fills the window's first three minutes or more is read robust.** At three times the claimed total, all 400 rejections of an effect confined to the window's first three or first five minutes read robust. Confined to the first two minutes, 18 of 200 did. A wide edge at the trailing end was not drawn.
- **Test D is not a guard against chance rejections.** A tenth of them read robust. §7.1's zones and §7.2's corroboration classes carry that load.
- **With 8% of each event's seconds unreported** the criterion kept 0.835 of a real effect's rejections, under the 0.85 that run had drawn, in a world where Test A itself was off its level (2026-11-18).
- **The criterion is tuned to one construction.** It was read from simulated rows and confirmed on fresh ones of the same generator, at provisional floors. Nothing about the archive is established by it.

**Where Test A does not reject.** §7.2 applies Test D where a rejection exists: Test A in clean rejection, or marginal with class P. There the unperturbed p-value is under 0.05, and the criterion is the one measured. Elsewhere Test D is reported and gates nothing. The criterion is read the same way there, so a result with no rejection is recorded as not robust, and no verdict depends on it.

**Chosen over:**
- **at least six of the eight perturbations that overlap the analysed window.** It was confirmed on its own criteria (2026-11-17). On the same rows it kept more of a sustained and of a spread effect (714 against 682 of 800, and 344 against 331 of 400 positive verdicts), let through four times as many one-minute artefacts (21 against 5 of 400), and with the effect in every second event kept 0.843 of the rejections against the 0.85 drawn (2026-11-18);
- **at least seven of the thirteen windows,** reported beside the others in each run and held to no criterion;
- **the criterion as it stood,** with the measured rates disclosed beside it.

**The original text.** `pre_registration.md` §6.4's criterion, replaced:

> **Window-robustness criterion:** the Test A result is robust if the p-value remains in the same §7.1 p-value band — p < 0.005, 0.005 ≤ p < 0.05, 0.05 ≤ p < 0.20, p ≥ 0.20 — under all 12 perturbations. §7.1's effect-size conjunct and its CI split are read on the unperturbed Test A in §7.2, not on the perturbations.

**In the same commit, adding nothing further to the protocol:**
- **The criterion.** `supervised.test_d.window_robust` reads `ROBUSTNESS_LABELS` at the combination rule's 0.05, and `TestDResult.is_robust` is its value. A p-value outside [0, 1] is refused.
- **The bands** stay in the result and in the reported curve, which now marks the four rows the criterion reads.
- **The tests.** An effect inside the window reads robust though the far shifts lose it; one in the window's first minute reads fragile; the criterion reads the four and nothing else, at a strict cut.
- **The registry.** `s1-test-d-window-robustness` states the criterion.
- **The measurement drivers** (`scripts/study1_tree_power.py` and the three that read its rows) keep the band rule under the name "registered", so their records still recompose.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-11-16 (second entry) — **basis**. The band criterion under a true effect, and why it reads fragile.
- `docs/phase6_diagnostics.md` 2026-11-17 — **basis**. Six of eight confirmed, with the four smallest beside it.
- `docs/phase6_diagnostics.md` 2026-11-17 (second entry) — **basis**. The four smallest confirmed on fresh replicates, and the edges it does not refuse.
- `docs/phase6_diagnostics.md` 2026-11-18 — **basis**. The criterion at other egg counts, with uneven events, with missing seconds and on carriers.
- `docs/phase3_diagnostics.md` 2026-10-07 — **superseded**. It compared two readings of the band criterion, which no longer gates. Its figures stay true of the bands the curve reports.
- `docs/phase6_diagnostics.md` 2026-10-10 — **unaffected**. The tree's complete-null rate counts a rejection as positive whatever Test D reads, so it bounds the rate under this criterion too.
- `docs/phase6_diagnostics.md` 2026-11-14 — **unaffected**. The replication set's power took Test D as robust, and §7.3 is removed.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-18.

## 2026-11-19 — Test C's AUC interval is the permutation shift on its own label permutations; read off the same permutations as its p, it leaves Test C's tension cell empty

**Status of analysis at time of amendment:** none on the real archive. No main-set file has been read, and Test C has never run on real data.
- **Found by:** amendment 2026-11-09 (decision 2), which owed this choice before lock, and the comparison it called for. The candidates, the rule and both tiers' details were fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-09 and 2026-11-12). The results are in `docs/phase6_diagnostics.md` 2026-11-12 (the core tier) and 2026-11-19, second entry (tier 2).
- **Decided:** by the owner on 2026-11-19, on the recommendation put with tier 2's result.

**Sections affected:**
- `pre_registration.md` §6.3: the chance criterion's interval. Its 2026-11-09 note is replaced by the construction.
- `pre_registration.md` §7.1: a dated note after the paragraph that reads Test C on the side its p tests.
- `pre_registration.md` §7.4: Outcome 11's note, its stated share.
- `pre_registration.md` Appendix A: the "Test C zoning p / floor" row names the interval.
- **`proposal_v2.tex` is not affected.** Its §7.3 rows read Test C against "its reported CI", and its Test C item names no construction. Neither states the per-fold interval or any other.
- `proposal_study2.tex` is not affected; this is Study 1.

**The measurement.**
- **The core tier:** 1,000 replicates an arm at §9's geometry, under the complete null and at ρ*.
  - Covering 0.5 under the null: the per-fold t-interval 0.845, Nadeau–Bengio 0.955, DeLong on the pooled scores 0.852, and the permutation shift 0.948.
  - Only Nadeau–Bengio and the permutation shift lie within [0.94, 0.96].
  - Under the effect they covered their targets in 0.958 and 0.949. The rule leads with the one nearer 0.95, the permutation shift.
  - Its null coverage there was near 95% by construction, because the null arm's AUCs stood in for each replicate's own permutations.
- **Tier 2:** each of 100 effect replicates with its own 1,000 label permutations.
  - Coverage 0.95 (Wilson 0.888–0.978).
  - A median half-width 1.008 times the stand-in's (5th–95th percentile 0.960–1.055).
  - The two intervals agree about lying above 0.5 on 98 of 100 replicates.
  - The rule reads it confirmed.

**The decision** (the owner, 2026-11-19):
1. **The interval.** Test C's 95% AUC interval is [AUC − (q₉₇.₅ − 0.5), AUC − (q₂.₅ − 0.5)].
   - AUC is §6.3's nested-CV AUC.
   - q₂.₅ and q₉₇.₅ are the 2.5th and 97.5th percentiles of the B = 10,000 label-permutation AUCs that §6.3's p computes, interpolated linearly between order statistics, as the measurement did.
   - It is the permutation null's spread about 0.5, moved to the observed AUC.
2. **It is read as before.** §6.3's chance criterion reads it two-sided. §7.1 reads it on the side Test C's p tests (amendment 2026-11-09).
3. **Unchanged:** Test C's p, its AUC floor, B, the features, the classifier and the cross-validation.

**What follows from reading the interval and the p off the same permutations.**
- **No tension cell.** The interval lies wholly above 0.5 only when the observed AUC exceeds q₉₇.₅. Then at most about 2.5% of the permutation AUCs reach the observed AUC, so p is about 0.025 or less. A Test C result at p ≥ 0.20 therefore never has its interval wholly above 0.5. §7.1's power/estimation-tension cell is empty for Test C by construction, and its zone is set by its p and its AUC floor.
- **The interval stays reported**, and the chance criterion reads it. It contains 0.5 exactly when the observed AUC lies within the central 95% of its own permutation null.
- **Checked on the recorded null run.** Built on the stand-in null its p reads there, the interval lay wholly above 0.5 on 16 of 550 Test C runs, none of them at p ≥ 0.20; the largest p among them was 0.027.

**What moves.** The recorded complete-null run (`docs/phase6_diagnostics.md` 2026-10-10) was re-read through `summarise` with this interval. Two replicates leave Test C's tension cell and move from Outcome 11 to Outcome 2 in each of the four readings. With the max-statistic Test B, strict: Outcome 2 1,350 → 1,352, Outcome 11 517 → 515. They are the two that amendment 2026-11-09 kept from Outcome 2. No §7.2 verdict, rejection, rate or other count moves, and the headline stays 0.016.

**What does not move.**
- No §7.2 verdict: class Z takes the tension cell and the clean null alike.
- No rejection, power figure, cut, floor or Outcome 8.
- Tests A and B, and their tension cell.
- The interval costs no fit beyond the p's 10,000.

**Chosen over:**
- **Nadeau–Bengio's corrected per-fold interval.** It is eligible on coverage (0.955 under the null, 0.958 under the effect) but 22% wider. At ρ* it lies wholly above 0.5 in 39.4% of replicates, against the permutation shift's 61.1%.
- **The per-fold t-interval** and **DeLong's interval on the pooled scores.** Each covered 0.5 about 85% of the time under the null.

**The original text.** §6.3's note, replaced. The file it named is elided here, since that citation carries no date of its own:

> *(Amendment 2026-11-09: the interval is the per-fold t-interval of [the Phase-3 diagnostics], and under the complete null it contained 0.5 on 83.5% of replicates, not 95%. It is to be replaced, before lock, by a construction the owner chooses on a measured comparison. Until then the report states this coverage beside the criterion.)*

**In the same commit, adding nothing further to the protocol:**
- `supervised.test_c.permutation_shift_interval` builds the interval from an AUC and its permutation AUCs.
- The Phase-3 driver composes it with the p from the label-permutation blocks (`phase3.record.compose_label_permutation`), zones Test C on it, and records it with §6.3's chance criterion read on it. The per-fold t-interval is no longer reported as Test C's interval.
- The §6.8 controls' zone routing (amendment 2026-11-14, third entry) reads the same construction on its shared null.
- So does the null-rate read-out (`scripts/study1_protocol_null_rate.py summarise`), on the stand-in null its p reads.
- The registry: `s1-test-c-calibrated-interval` becomes implemented and wired.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-11-12 — **basis**. The core tier.
- `docs/phase6_diagnostics.md` 2026-11-19 (second entry) — **basis**. Tier 2.
- `docs/phase6_diagnostics.md` 2026-11-09 — **re-measured**. With the cell empty, its third row, "the interval ignored", is this amendment's reading on replicates 0–479; its re-read through production moves as above. A dated note says so. Its figures for the per-fold interval stay true of that interval.
- `docs/phase6_diagnostics.md` 2026-11-06 — **re-measured**, by the 2026-11-09 entry's third row.
- `docs/phase6_diagnostics.md` 2026-10-10 — **re-measured**. Its paired routing, re-read: two replicates move from Outcome 11 to Outcome 2 in each reading. The entry carries a dated note.
- `docs/phase6_diagnostics.md` 2026-11-16 (second entry) — **unaffected**. The tree under a true effect reports verdicts and Test D's readings, which the tension cell does not move, and no split between Outcomes 2 and 11.
- `docs/phase6_diagnostics.md` 2026-11-17 — **unaffected**, likewise.
- `docs/phase6_diagnostics.md` 2026-11-17 (second entry) — **unaffected**, likewise.
- `docs/phase6_diagnostics.md` 2026-11-18 — **unaffected**, likewise.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-19.

## 2026-11-19 (second entry) — §6.8.6's gate triggers when a removal leaves less than a third of the effect, not when it leaves the effect under the floor

**Status of analysis at time of amendment:** none on the real archive. No main-set file has been read, and the gate has never run on real data.
- **Found by:** the measurement of the outcome tree under a true effect (`docs/phase6_diagnostics.md` 2026-11-16, second entry; lock-in reminder 32), in which the gate triggered on a quarter of the anchor's rejections at or above the floor.
- **Verification:** two runs on the §6.8.7 synthetic main set through production's gate. The first read the gate by share at a half beside the registered reading (2026-11-18). The second read it at a third on fresh replicates, with its cells and its lines fixed in the driver before any replicate (2026-11-19). The cut's range was then read on both runs' rows (2026-11-19, third entry).
- **Decided:** by the owner on 2026-11-19, after asking where a third came from and why not a seventh.

**Sections affected:**
- `pre_registration.md` §6.8.6 (the decision rule, the reason for the cut, the rationale, the gate-validation, anchor-gating and reporting), §7.4 (Outcomes 6 and 7), §7.7 (the gate paragraph and attribution rule 3) and Appendix A (the gate-validation row and the attenuation row).
- **Cascade into `proposal_v2.tex`:** §5.1, the genuineness-gate item of its Phase 6 paragraph, and §7.2, its Outcomes 6 and 7, which state the same rule. The PDF is rebuilt in the same commit.
- `proposal_study2.tex` is not affected; this is Study 1.

**The finding.** The rule of amendment 2026-07-08 triggered the gate when the removal of one admissible subset left the effect under the §9.2 floor. Under it an evenly spread effect of the claimed size was sent to Outcome 7 in a fifth to a half of its rejections.
- **Measured, at ρ_w in the analysed window, among rejections at or above the floor.** On three runs at thirty eggs: 84 of 335, 81 of 328 and 161 of 663 (2026-11-16 second entry, 2026-11-17 and 2026-11-17 second entry, counted in 2026-11-19 third entry). On the stress run: 77 of 329 at thirty eggs, 75 of 340 at sixty-five and 171 of 326 at ten (2026-11-18). On fresh replicates: 96 of 340, 35 of 164 and 366 of 671 (2026-11-19).
- **Why.** The claimed size puts an even effect about 1.8 floors. The floor reading asks whether what a removal leaves is still over the floor, and the gate reads the worst of every admissible removal, each a noisy estimate. One of them lands under the floor often, with nothing carried.
- **The consequence.** An even effect reached Outcome 1 or 4 in 0.60 of replicates at thirty eggs, 0.63 at sixty-five and 0.38 at ten (2026-11-19).

**The decision** (the owner, 2026-11-19): **the rule of a third.** An effect at or above the §9.2 floor triggers the gate when the removal of some admissible subset leaves less than a third of it, R_s < 1/3. It survives when every admissible removal leaves a third or more.

**Unchanged:** the four axes and the pre-named subsets; the ≤10% admissibility and its 5% and 15% robustness read; the not-applicable case, an effect under the floor or no admissible subset; §7.7's routing; the gate-validation's arms, sizes and pass counts; §10's row.

**What follows from the rule in the text, and was not put to the owner as a separate question:**
1. **The gate-validation is read by the rule.** The uniform arm survives when no admissible removal leaves less than a third. The carrier arm holds when the carrier egg triggers and no other egg's removal leaves less than a third. Both read against the floor before.
2. **The floor's reading stays in the report.** Each axis reports whether its lowest admissible removal is at least a third of the effect, and beside it whether it clears the floor, which decides nothing.
3. **Outcome 7's description.** "The rejection dissolves" described a removal that left the effect under the floor. It now reads that the effect is mostly that subset's.

**What was measured of the rule.** Each figure is on the §6.8.7 synthetic set at 450 events.
- **An even effect at ρ_w, lines fixed beforehand (2026-11-19):** it triggers on none of 340 rejections at thirty eggs, none of 164 at sixty-five and 13 of 671 at ten, 0.019, against a line of 0.05.
- **A carried effect, lines fixed beforehand:** caught in 0.949 to 1.000 of rejections in eight cells, one egg or one year at ten, thirty and sixty-five eggs, against a line of 0.90. In all, 1,299 of 1,321.
- **Earlier rows read afterwards (2026-11-19, third entry):** none of 6,162 rejections of the three thirty-egg runs triggers. On the stress run's rows, 6 of 326 at ten eggs, none of 1,659 in its five other even cells, and 673 of 689 carried.
- **The outcome:** an even effect reaches Outcome 1 or 4 in 0.80 of replicates at thirty eggs, 0.79 at sixty-five and 0.77 at ten.
- **No effect:** the rule triggers on none of 38 chance rejections at or above the floor. Of 8,000 sets, 19 reach a positive verdict past it, against 6 past the floor reading. Seventeen read Outcome 12 and none reads Outcome 1 or 4.

**Why a third.** No source is cited: none was found that gives a cut for this statistic.
- **The range.** An even effect triggers in at most 0.05 and every carried effect is caught in at least 0.90 for cuts from 0.22 to 0.39 on the fresh rows and from 0.23 to 0.38 on the stress run's (2026-11-19, third entry). A third is inside both.
- **A seventh,** the owner's question, is outside both. It caught 0.85 and 0.82 of the weakest carrier, and gained nothing on an even effect.
- **Why the range sits there.** Its carrier's removal leaves a carried effect about none of itself, with noise that reaches 0.10 to 0.46 of the effect at the 95th percentile. An egg's removal leaves an even effect about ((N − 2)/(N − 1))² of itself, 0.79 at ten eggs, and the worst of every removal left 0.39 at the 5th percentile there.
- **Within the range the choice is a judgment.** A third leaves room at ten eggs and catches more of the weakest carrier than a quarter, 0.949 against 0.927.
- **How it was reached.** A half was fixed before the stress run and failed at ten eggs. A third was read from that run's rows afterwards, then held to lines fixed beforehand on fresh replicates.

**What is given up, stated.**
- **The gate is not a guard against chance rejections.** The floor reading triggered on 31 of the 38, by accident of the floor. §7.1's zones and §7.2's classes carry that load.
- **A carried effect is caught a little less often:** 1,299 against 1,313 of 1,321. The 22 misses kept 0.34 to 0.67 of the effect, and 18 of them were under two floors.
- **An effect that keeps a third or more without its largest contributor is not read as carried.** Two eggs or a few years sharing an effect, or a carrier beside an even effect, were not drawn.
- **A large effect can trigger with a rejection left behind.** Ten floors with three left triggers, where the floor reading survived. No run drew that case.
- **An effect carried by the integrity sliver has not been read under the rule** (2026-10-30 read it against the floor).
- **The registered gate-validation has not been run** under either reading. The nearest measured cells are the even effect at ρ_w and one egg at 0.04 and 0.05 SD.
- **The cut is tuned to one simulator.** Generator (ii), the provisional floors, three egg counts. The bars of 0.05 and 0.90 are choices, and the range was read on rows already seen. Nothing about the archive is established by it.

**Chosen over:**
- **the rule as it stood,** with its measured rates disclosed beside it;
- **a half,** which triggered on 0.33 and 0.28 of even effects at ten eggs;
- **a quarter,** which holds both lines and catches less of the weakest carrier;
- **a half scaled to the egg count,** which read 0.052 at ten eggs against the 0.05 and takes the generator's model of the effect into the rule;
- **a cut set at §9 by a stated calibration rule** on the final floors, which was put beside the fixed cut on 2026-11-19.

**The original text.** `pre_registration.md` §6.8.6's two rule bullets, replaced in part:

> - **Triggers → Outcome 7** if ES_full ≥ the §9.2 clean-rejection threshold and some *admissible* subset s (event-window share ≤ 10%: any single egg, single calendar year, or the integrity sliver within a flagged instrumental tertile) has ES_without_s **< the §9.2 clean-rejection threshold** — removing ≤ 10% of the evidence drops the effect below its own detection floor.
> - **Survives → Outcome-6-eligible** if ES_full ≥ the floor and no axis triggers (ES_without_s ≥ the §9.2 floor for every admissible subset on every axis). The base rejection is genuine at the gate and proceeds to §6.9 / §7.7.

Its rationale's second sentence, replaced:

> The §9.2 clean-rejection floor is the natural attenuation reference for an effect that clears it, so "drops below the floor" is exactly "the rejection would not have been called without the subset."

**In the same commit, adding nothing further to the protocol:**
- **The rule.** `controls.genuineness.ATTENUATION_CUT` is a third, `SubsetResult.carries` is the comparison, and the verdict and each axis's status read it. `AxisReport.keeps_cut` reports it beside `clears_floor`.
- **The control.** `controls.genuineness_control.carrier_triggered` reads the other eggs by the rule. Its recorded counts over ten seeds are unchanged.
- **The lock-in gate.** The gate-validation's verdict echoes the cut its arms were read by, and the gate's config audit requires it. A verdict made under the floor reading echoes none and is refused.
- **The tests.** A removal that leaves the effect over the floor and under a third triggers; one that leaves it under the floor and over a third survives; exactly a third survives; a third is told from a quarter and from a half.
- **The registry.** `s1-genuineness-gate` and its validation entries state the rule.
- **The measurement drivers** (`scripts/study1_tree_power.py` and the four that read its rows) keep the floor reading under the name "registered", by `floor_reading`, so their records still recompose and a replicate drawn again holds its recorded verdict.
- **The record.** `docs/phase6_diagnostics.md` 2026-11-19, third entry.

**Measurements affected:**
- `docs/phase6_diagnostics.md` 2026-11-19 — **basis**. The rule at a third on fresh replicates, with its lines fixed beforehand.
- `docs/phase6_diagnostics.md` 2026-11-19 (third entry) — **basis**. The range of cuts, and the earlier rows read at a third.
- `docs/phase6_diagnostics.md` 2026-11-18 — **basis**. The share reading at a half beside the floor reading, and the rows a third was read from.
- `docs/phase6_diagnostics.md` 2026-11-16 (second entry) — **re-measured**. Its gate counts and outcome shares are the floor reading's. At a third none of its 2,619 rejections at or above the floor triggers (2026-11-19, third entry); its outcome shares were not recomposed.
- `docs/phase6_diagnostics.md` 2026-11-17 — **re-measured**. The same: none of 721.
- `docs/phase6_diagnostics.md` 2026-11-17 (second entry) — **re-measured**. The same: none of 2,822.
- `docs/phase6_diagnostics.md` 2026-10-30 — **unmeasured**. The gate at §9.2's geometry, every count read against the floor. Its rows were not kept, so it could not be read again. The even effect and the egg and year carriers are measured under the rule in the 2026-11-19 entry. The effect carried by the integrity sliver is not.
- `docs/phase6_diagnostics.md` 2026-10-10 — **unaffected**. The tree under the null was routed with the gate set to not applicable in every replicate.

**Status:** DRAFT — not yet OSF-locked; recorded for provenance. Decided by the protocol owner on 2026-11-19.
