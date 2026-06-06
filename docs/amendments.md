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
