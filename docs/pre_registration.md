# Pre-Registration: Signature-Based Reanalysis of the Global Consciousness Project Data

**Status:** DRAFT — not yet submitted to OSF
**Version:** 0.1
**Date:** _to be filled at submission_
**OSF DOI:** _to be filled on OSF registration_
**Companion proposal:** `docs/proposal_v2.pdf` (binding specification)
**Companion code:** _GitHub repo URL and commit hash to be appended at locking_

---

## Lock-in clause

This document is binding from the moment it is registered on OSF and the corresponding git commit hash is recorded. After lock-in:

- All hyperparameters in Appendix A are fixed.
- All decision rules in §7 are fixed.
- All sample splits in §4 are fixed.
- Any change requires a dated entry in `docs/amendments.md` written **before** the new analysis runs, with full justification and a description of what the unamended protocol would have produced.

The first analytical run on the **main set** (defined in §4) begins only after this document is OSF-registered, the git commit hash is recorded here, and Phase 6 calibration (§9) has passed on the tuning set.

---

## 1. Study Information

### 1.1 Background

The Global Consciousness Project (GCP) operates a worldwide network of hardware random number generators (RNGs) sampling at 1 Hz from 1998–2015. Across 500+ pre-registered events, the GCP reports a cumulative Stouffer Z = 7.31 (p ≈ 1.33 × 10⁻¹³) consistent with a small (~1/3 σ per event) deviation from RNG output during global events. Sceptical critiques (May & Spottiswoode 2002, 2011; Bancel 2017) have challenged the inferential value of this result on grounds of analytical flexibility, post-hoc event selection, experimenter-linked selection effects, cumulative-Z inflation, and the XOR-cancellation argument.

Full background, including the XOR critique and the Bancel-Nelson (2008) reframing of the effect as inter-egg correlation, is in `docs/proposal_v2.pdf` §1–2.

### 1.2 Research question

Does the multivariate distributional geometry of GCP RNG output during pre-registered global events differ from non-event baselines, and does an unsupervised scan of the full archive identify anomalous windows that coincide with global events?

### 1.3 Scope of this pre-registration

This document pre-registers the analytical protocol for Phases 3–5 of the proposal, including Phase 6 controls. Phase 1 (data acquisition and reproduction of the published Stouffer Z = 7.31) and Phase 2 (path construction) are mechanical reproductions of published procedures and are not pre-registered, but the resulting data products are subject to the integrity checks listed in §11.

---

## 2. Hypotheses

The analysis tests two primary hypotheses, each with its own decision criteria. The hypotheses are reported as independent results; their joint pattern is mapped to named outcomes in §7.4.

### 2.1 Primary hypothesis 1 (supervised)

**H₀ˢᵘᵖ:** The distribution of multivariate RNG paths during registered global events is equal to the distribution of paths from matched non-event baselines.
**H₁ˢᵘᵖ:** The two distributions differ.

Test statistic: truncated signature MMD (Test A, §6.1). Calibration: B = 10,000 permutations.

### 2.2 Primary hypothesis 2 (unsupervised)

**H₀ᵃⁿᵒᵐ:** Among the windows ranked highest by signature anomaly score over the full archive, registered global events are no more represented than chance.
**H₁ᵃⁿᵒᵐ:** Registered global events are enriched among top-ranked anomalous windows.

Test statistic: block-bootstrap enrichment p-value at k = 500 (§6.6). Calibration: block bootstrap with block length determined on tuning set (§9).

### 2.3 Secondary hypotheses

- **H₀ˡᵉᵛᵉˡ_n** for n ∈ {1, ..., L}: the level-n contribution to MMD² between event and baseline distributions is zero. Tested via the level-decomposed MMD (Test B, §6.2). Family-wise error controlled by max-statistic permutation across levels.
- **H₀ᶜˡᵃˢˢ:** truncated-signature features cannot discriminate event from non-event paths above chance. Tested via L2-regularised logistic regression with nested 5×5 cross-validation (Test C, §6.3).
- **H₀ʷⁱⁿᵈᵒʷ:** the supervised MMD test result is robust to small perturbations of event window boundaries. Tested via Test D (§6.4).
- **H₀ⁿᵉᵗ:** the distribution of inter-egg coordination matrices during events equals the distribution during baselines. Tested via Phase 5 matrix-level MMD (§6.7).

---

## 3. Design Plan

### 3.1 Study type

Observational, retrospective. Reanalysis of an archived public dataset.

### 3.2 Blinding

Blinding is enforced **structurally** in the codebase:

- Modules under `src/gcpsig/anomaly/` (Phase 4) have no import path that reaches the event registry. A `pytest` test enforces this at every CI run.
- During development of Phase 4, anomaly scores are computed and ranked **before** event labels are merged. Event labels enter the analysis only at the enrichment-test step (§6.6).
- Phase 3 supervised analyses use event labels by construction; blinding does not apply to them.

*Scope of the structural guards (added 2026-07-19):* the enforcement inspects the **static** import/attribute graph, so it is an **accident guard, not an adversarial sandbox** — it catches a stray import that reaches the registry, but a deliberate bypass (a dynamic `importlib`/`getattr` import, or reading the registry file directly as data) would evade it. Structural blinding here means *hard to breach by accident*, not *impossible to circumvent*; the enforcement tests carry the same acknowledgment in their docstrings (the Study-2 salience-blinding AST guard shares this scope).

### 3.3 Pre-registration timing

This document is registered on OSF before any analysis is run on the **main set** (§4.3). All work prior to OSF registration is restricted to:

- Phase 1 (data acquisition, validation, Stouffer Z reproduction).
- Phase 2 (path construction).
- Phase 6 controls on synthetic and pseudorandom data.
- Calibration analyses on the **tuning set** (§4.3).

### 3.4 Confirmatory vs exploratory boundary

The named outcomes in §7.4 and the hypothesis tests in §2 constitute the **confirmatory** analyses. Any analysis not specified in this document is **exploratory** and must be reported as such with explicit labelling. The handling of joint result patterns that fall between named outcomes is specified in §7.5.

---

## 4. Sampling Plan

### 4.1 Data source

The full GCP raw archive (1998-08-01 through 2015-12-31), downloaded from `https://global-mind.org/extract.html` under the GPL licence (host corrected 2026-08-01; the legacy `noosphere.princeton.edu` no longer resolves — a hostname correction, not a protocol change). The associated Hypothesis Registry of formal events is downloaded from the same source.

### 4.2 Inclusion and exclusion

- Trials flagged as "rotten egg" by the GCP's published criteria are excluded.
- Out-of-bound trials (trial sum **≥ 145 or ≤ 55**, i.e. deviating from the theoretical mean of 100 by 45 or more) are flagged but **retained**. The bound is GCP's published rule verbatim (`global-mind.org/gcpdata.html`: "All trialsums that deviate by 45 or more from the theoretical mean of 100 are removed and replaced by nulls"); the *retention* is this project's deliberate departure from it, so that the exclusion is a reported sensitivity analysis (§8) rather than an invisible pre-processing step. Amended 2026-08-21 — see `docs/amendments.md`.
- Null trials (network outages) are excluded; events with > 30% null trials in their window are flagged and excluded from the formal analysis but reported as a separate stratum.
- Events without a clearly-specified start time, end time, or analysis recipe in the Hypothesis Registry are excluded.

### 4.3 Sample splits (locked)

The archive is partitioned into three disjoint sets, fixed at lock-in:

| Set | Date range | Purpose | Use |
|-----|-----------|---------|-----|
| **Tuning** | 1998-08-01 to 1999-12-31 | Hyperparameter calibration | φ-scaling selection (§9.1), block-bootstrap block length (§9.3), effect-size threshold calibration (§9.2). No primary hypothesis test runs on this set. |
| **Main** | 2000-01-01 to 2014-12-31 | Primary analysis | All confirmatory tests (§6) report their headline result on this set. |
| **Replication** | 2015-01-01 to 2015-12-31 | Confirmatory replication | Held out completely until main analysis is complete and frozen. Re-run only the headline tests; replication-set role specified in §7.4. |

The sample splits are immutable post-lock-in. The tuning set is not added to the main set under any circumstance.

**Split asymmetry, and what it costs (recorded 2026-07-29).** The main:replication ratio is roughly 15:1, unlike the balanced contiguous halves of Study 2's time-split. The asymmetry is deliberate and follows from the studies' different inferential roles: Study 1 is **confirmatory** and spends a fixed, small power budget (~500 events at ~1/3 σ) on the main test, with the replication set acting as a one-directional safeguard that can downgrade or reopen but never upgrade; Study 2 is **exploratory** and rests its inference on replicated curve shape, so both of its halves must be able to carry the claim. Three consequences follow and are stated here rather than left implicit:

1. **A quiet replication set is weak evidence of absence.** One year against fifteen may simply lack power, which is part of why §7.3 permits downgrade but never upgrade.
2. **2015 is the terminal year, when the network was smallest**, so the replication set is likely the lowest-power year in the archive rather than a representative one. Where its active-egg count falls below ten, the §6.8.6 genuineness gate's egg axis is inoperative there by construction (a single egg then exceeds the ≤10 % admissibility cap) and must be reported as non-triggering by construction, not as having survived.
3. **A single terminal year cannot average over eras.** Study 2's contiguous halves each span all seasons precisely so that season and slow secular drift cannot act as era confounds; the replication set has no such protection. A replication failure may therefore reflect an era or network-composition difference rather than a genuine disconfirmation, and must be read with that possibility explicit — particularly where it would downgrade a strong rejection under §7.3.

### 4.4 Sample size

The main set contains the majority of the GCP's 500+ formal events. No power analysis is performed to set an event count threshold; the available number of events is fixed by the archive. Synthetic-injection power analysis (§9.2) determines the effect size at which the test achieves 80% power and reports observed effect sizes against this benchmark.

### 4.5 Baseline matching

For each event, baseline paths are sampled from non-event periods matched on:

1. Time-of-day (within ±1 hour of event start).
2. Day-of-week.
3. Number of active eggs (within ±2 of the event's active-egg count).
4. Calendar season (within ±45 days).
5. **Window coverage** (within ±0.10 of the event window's), where coverage is the fraction of (second, active-egg) cells in the window carrying a non-null trial sum — `gcpsig.paths.window.Window.coverage` (added by amendment 2026-08-25).

*Why coverage is matched and not thresholded.* Criterion 3 is **not** a proxy for how much data a window holds: a window can carry its full active-egg count and no measurement at all, because the active-egg set is computed from the rows read while the measurement grid is built afterwards (measured, `docs/phase2_diagnostics.md` 2026-08-24 second entry — a one-microsecond shift in the window start produced three active eggs at coverage 0.00). Nor does low coverage attenuate the feature toward the null, as might be assumed: the §5.1 network average divides by √N(t) using the *pre-imputation* count, so each second keeps variance ≈ 1 however few eggs report, and the feature degrades only once whole seconds have no reporting egg (measured: level-2 energy 1.01× of full coverage at 0.20, falling to 0.61× at 0.05, where 20.7% of seconds are empty). Coverage therefore costs **precision, not scale**, and the hazard it carries is **imbalance** between the event and baseline sets rather than low coverage as such. A minimum-coverage threshold would answer the wrong question — it would drop event windows on a data-dependent criterion, which is the analytical latitude this protocol exists to foreclose, and it could not be calibrated pre-unblinding in any case. Matching answers the right one using machinery already specified here, including its escape hatches below.

*The tolerance is a judgment, not a calibration*, and is disclosed as such: the archive has been inaccessible for the project's life (`docs/freeze_provenance.md` §2), so the coverage distribution is unmeasured and ±0.10 is chosen to be non-binding for ordinarily-complete windows while still excluding a degraded window from being contrasted against intact ones. **The number of events whose matched-baseline count falls below 10 because of criterion 5 specifically is reported** alongside the headline, so that if the criterion proves severe the revision has a measured basis rather than a second judgment.

For each event, **N_baseline = 10** matched baseline windows are drawn at random from the pool of non-event periods satisfying all five criteria. If fewer than 10 matches exist, the maximum available are used and the event is flagged in a sensitivity analysis stratum. If **zero** matches satisfy all five criteria, the event cannot be baseline-matched: it is excluded from the headline event-vs-baseline contrast and reported separately under the §10 contingency for that event, never analysed against an unmatched baseline.

*Exchangeability scope:* this match fixes season / time-of-day / day-of-week / egg-count / window-coverage but **not acquisition era or egg-identity**; the resulting cross-era assumption in the pooled permutation null is a disclosed limitation (§7.8-D2), with roster-epoch-augmented matching (the §15 template) and within-matched-block permutation as the named mitigations.

---

## 5. Variables

### 5.1 Path construction (deterministic)

For each window of duration T with N active eggs, the multivariate path is constructed as follows (proposal §5.1 Phase 2):

1. **Z-score normalisation:** zᵢ(t) = (xᵢ(t) − 100) / √50 for each egg i and second t.
2. **Cumulative sum:** Sᵢ(k) = Σ_{t ≤ k} zᵢ(t).
3. **Time augmentation:** append a normalised time coordinate τ(k) = k / T.
4. **Lead-lag transformation:** apply the Morrill et al. (2021) lead-lag transform to the time-augmented (τ, S) path, doubling its two channels into the **4-channel** per-egg path with column order **(τ_lead, S_lead, τ_lag, S_lag)** (lead block in columns [0, 2), lag block in columns [2, 4)). The truncated signature of this 4-channel path has dimension Σ_{n=1}^{L} 4ⁿ — **1364 at L = 5** (`docs/preregistration_design_notes.md` 2026-06-14).
5. **Piecewise-linear interpolation** between samples.

For the supervised tests (Phase 3), the **network path** Z_net(t) = (1/√N) Σᵢ zᵢ(t) is the per-window series to which steps 2–4 apply.

**Per-window feature vector — sub-path expected signature (amendment 2026-07-11).** The window's network z-series is partitioned into **m = T/τ_s disjoint τ_s-second sub-windows** (headline **τ_s\* = 3 s**; robustness **τ_s = 15 s**; both divide every locked T in §5.3 and every §6.4 duration perturbation, all being multiples of 15 s; for any other duration the trailing remainder seconds are dropped and reported). Each sub-window's z-slice is passed through steps 2–4 — cumulative sum **restarted at the sub-window's origin** (the sub-path is [0, z₁, z₁+z₂, …]: τ_s + 1 points and τ_s increments, so every second of the sub-window enters the feature — amendment 2026-08-19), time augmentation over the sub-window running 0 → 1 inclusive, lead-lag — giving a 4-channel sub-path with the same column order, and the window's feature vector is the **mean truncated signature over its m sub-paths**: an m-sample estimate of the τ_s-scale **expected signature** (Chevyrev & Oberhauser) of the network increment law, with the same dimension (Σ_{n=1}^{L} 4ⁿ = 1364 at L = 5). The whole-window (m = 1) signature — the construction that preceded this amendment's sub-window partition — is additionally computed and reported as a **descriptive supplementary echo** with no confirmatory role. It is the *literal* m = 1 case: it carries the same origin-restarted lift, so it is byte-identical to this feature map evaluated at τ_s = T. That was false until amendment 2026-08-24, which found the origin restart had reached only one of the four implementations of the lift and collapsed them to one. Windows remain the §6.1 permutation/exchangeability units: sub-path averaging sharpens each window's feature and cannot affect the permutation null's validity.

*Why (measured, not assumed):* at the corrected §6.8.7 anchor the whole-window construction has α-level set-level power at **every** signature level and every φ-scaling c — each window is one draw of window-integrated functionals, discarding the within-window √(T/2τ_s) aggregation — while the τ_s\* = 3 construction reaches set-level power 0.98 (c = 1) to 1.00 (c = 0.5) at ρ_w, the detection carried by levels 2 and 4, the σ² and σ⁴ images of the variance signal, with clean Type-I (`docs/phase6_diagnostics.md` 2026-07-10/11, re-measured 2026-08-24 under the origin-restart amendment). τ_s is **fixed by this amendment, not tuning-selected** (no new selection latitude): τ_s\* = 3 is the smallest scale whose sub-paths carry both lag-1 and lag-2 dependence — three increments, the minimal nontrivial temporal geometry — at maximal within-window replication; the GCP's own netvar sufficient statistic is recovered as the level-2 diagonal coordinate, and the GCP's blocking analysis localises the formal result at exactly this scale ("driven by inter-RNG correlations on a 1-second time scale", Bancel & Nelson 2008 p. 17). Scope consequence: §7.8-A5.

For Phase 5, **two** per-egg objects are retained, because the primary and the exploratory arms consume different ones (input erratum, 2026-08-16 — this line previously named only the second, which is not what §6.7's primary is built from):

1. **Per-egg de-meaned per-second z-increment series** over the window — the zᵢ(t) of step 1 above, before the cumulative sum of step 2. These are what the §6.7 **primary** matrix M_b is computed from (Pearson correlation across active eggs), and what its exploratory companion D⁽²⁾ squares. They require no new computation: they are read off the window trial sums Phase 5 already holds.
2. **Per-egg paths** (steps 2–5 applied to each egg individually), from which **pairwise signature kernels** are computed. These serve the §6.7 *exploratory* level decomposition and the §7.8 lagged-kernel supplementary, **not** the primary test — the level-1 signature Gram was retired as the primary object by the 2026-06-24 amendment, its spectrum being pegged by the shared time-augmentation and drift channels (λ_max ≈ N, PR ≈ 1 for every window).

### 5.2 Event windows

Each event window is the start time, end time, and analysis recipe as specified in the GCP Hypothesis Registry, with no modification. Where the registry HTML for an event is unparseable (bespoke Begin/End annotations the parser cannot resolve), the window is resolved from `configs/event_window_overrides.json` — a schema-versioned, commit-pinned override table that transcribes the registry's stated values verbatim with a per-event rationale (see `docs/phase1_diagnostics.md`); it repairs parse failures only and makes no analytic change to a cleanly-parsed window, so "no modification" is preserved.

### 5.3 Window sizes for Test A

Test A is run at fixed window durations T ∈ **{60 s, 300 s, 900 s, 3600 s}**, regardless of the registry-specified event duration. All four durations are run for every event; **every T-window is centred on the registered event window's midpoint** (placement codified by amendment 2026-07-10 — the pre-existing "centred on the event" clause below stated it only for the spill-over case; the rule is uniform across T). When a window duration T exceeds the event's own length, that T-window extends symmetrically into the surrounding archive (rather than being shrunk to the event); this sub-duration case is reported but does not change the locked window set. For events longer than T — the typical case, registered durations being hours-scale — the T-window samples the central T seconds of the registered period; the scope consequence of that sampling is the §6.8.7 model-dependence disclosure and §7.8-A4.

---

## 6. Analysis Plan

### 6.1 Test A — Truncated signature MMD (primary supervised test)

For each window size T ∈ {60, 300, 900, 3600} seconds and each truncation depth L ∈ {4, 5, 6}:

1. Compute each window's §5.1 feature vector — the τ_s-scale **sub-path expected signature** at depth L (mean truncated signature over the window's τ_s\* sub-paths; amendment 2026-07-11) — for all event and matched baseline windows, using `iisignature`.
2. Apply φ-scaling: weight signature level n by c^n for the locked c (selected per §9.1).
3. Compute the unbiased MMD² estimator using both:
   - **Linear kernel** on the φ-weighted signature feature vectors (headline).
   - **RBF kernel** with σ chosen by median heuristic on the same features (robustness check).
4. Calibrate the null distribution by **B = 10,000** permutations, pooling event and baseline paths and re-assigning them at random into two groups of the same sizes.
5. Report the empirical p-value as (1 + #{MMD²_perm ≥ MMD²_obs}) / (B + 1).

**Headline result:** L = 5, T = 900 s, linear kernel.
**Robustness reports:** all 4 × 3 × 2 = 24 combinations.

### 6.2 Test B — Level-decomposed MMD

The truncated MMD² with linear kernel decomposes additively across signature levels:

MMD²_{≤L}(P, Q) = Σ_{n=1}^{L} MMD²_{(n)}(P, Q)

For each level n ∈ {1, ..., L}, the contribution MMD²_{(n)} and its permutation p-value are computed. Family-wise error control across levels uses the **max-statistic permutation** across levels (not Bonferroni).

The relative share of each level — MMD²_{(n)} / MMD²_{≤L} — is reported for the headline (L = 5, T = 900 s) result.

### 6.3 Test C — Signature feature classification

The §5.1 feature vectors at L = 5 (the τ_s-scale sub-path expected signatures; amendment 2026-07-11) are used as features for L2-regularised logistic regression — the **raw** vectors as §5.1 defines them, with **no φ-scaling**, which is a §6.1 construction belonging to Test A's MMD statistic (clarified 2026-08-21; see `docs/amendments.md`). Performance is measured by AUC under nested 5 × 5 cross-validation. Chance-level performance (95% CI of AUC contains 0.5) constitutes evidence consistent with H₀ˢᵘᵖ.

Also reported: per-level AUC using only the level-n signature features for n ∈ {1, ..., 5}.

For the §7.1/§7.2 zoning, Test C additionally reports a **label-permutation p-value** — B = 10,000 permutations of the event/non-event labels, each recomputing the full nested-5×5-CV AUC, with p = (1 + #{AUC_perm ≥ AUC_obs}) / (B + 1) — and is zoned against an **AUC effect floor equal to the AUC achieved at the §9.2 80%-power injection** (generator (ii) at the calibrated magnitude), derived in the §9.2 calibration run. The floor's value is anchor-gated (locked at §9-time; the 2026-07-10 §9.2 failure is resolved by the 2026-07-11 §5.1 construction amendment, and with ρ\* now existing — 4.11×10⁻⁴ under c = 0.5 — the AUC floor is measured by the `testc-floor` stage on the §5.1 sub-path features via `run_test_c_on_features`; **provisional pre-lock value from the 2026-08-24 origin-restart re-run: AUC = 0.540** — the median nested-5×5-CV AUC at ρ\* = 4.11×10⁻⁴ over 15 replicates, per-replicate range 0.50–0.57; **c-independent** since the 2026-08-21 removal of the inert φ-scaling from Test C (absorbed by the per-fold `StandardScaler`), so this floor is no longer reported "at c = 0.5"; modestly above chance because the classifier separates per-window while the §9.2 MMD aggregates set-level, so per-window separability of a variance effect is low even at the MMD's 80%-power scale; `docs/phase6_diagnostics.md`); its construction is fixed here. The AUC-CI-contains-0.5 criterion is retained as the descriptive null summary.

### 6.4 Test D — Window robustness

For each event, Test A is re-run at the same depth L = 5 and kernel (linear) under systematic boundary perturbations:

- Start time shifts: ±1, ±5, ±15, ±30 minutes.
- Duration changes: ±25%, ±50%.

The MMD² statistic and p-value are plotted as functions of perturbation. A genuine signal produces a smooth, slowly-varying curve centred on the registered window; sharp sensitivity is flagged as window-fragility.

**Window-robustness criterion:** the Test A result is robust if the p-value remains in the same decision zone (§7.1) under all 12 perturbations.

### 6.5 Test E — Experimenter-selection replication *(removed by amendment — see §13)*

This test has been **removed** from the protocol. The May–Spottiswoode (2011) experimenter disparity is most parsimoniously read as a first-mover selection-*order* effect on a salience gradient rather than an experimenter source, and any salience/order ranking would import a mechanism assumption inconsistent with this study's mechanism-agnosticism. The critique is instead addressed in prose (proposal §5.2) and handled implicitly by the supervised tests and the unsupervised scan (§6.6), which use no experimenter labels. No experimenter-conditioned statistic is computed.

### 6.6 Phase 4 — Unsupervised anomaly scan

Sliding windows of duration **T = 900 s** with stride **300 s** cover the full archive. For each window:

1. Compute the window's **sub-path expected-signature feature vector** (§5.1, amendment 2026-07-11: the mean truncated signature at L = 5 over τ_s\* = 3 s sub-paths — the same construction as the supervised tests, keeping one path-feature definition project-wide).
2. Compute the SigMahaKNN anomaly score (Shao et al. 2023): variance-norm-weighted k-nearest-neighbour distance in signature feature space, with **k = 50** nearest neighbours and the variance norm computed on a holdout 10% of windows sampled uniformly from the main set.

Windows are ranked by anomaly score (descending). Event labels are merged **only after the ranking is finalised**.

The SigMahaKNN score is used **without φ-scaling**: a variance-normalised (Mahalanobis) distance is invariant to the per-level rescaling φ-scaling applies (it is absorbed by the variance normalisation), so scaling would leave the ranking — and every downstream enrichment statistic — unchanged; tuning sensitivity toward any signature level would also compromise the scan's deliberately assumption-free character. (The truncated-SVD inverse breaks this invariance only as a finite-sample numerical residual, not a usable tuning knob.)

Enrichment test:
- **k = 500** top-ranked windows.
- Test statistic: number of registered events whose registry-specified window overlaps any top-k window.
- Null calibration: **block bootstrap** with block length selected per §9.3, B = 10,000 resamples. If the §6.8.5 diurnality diagnostic finds diurnal structure in the anomaly-score series, the **time-of-day-preserving** block bootstrap (resampling that preserves each window's clock-hour — e.g. day-blocked / circular-24 h) is the **primary** null in place of the plain moving block; the diagnostic's verdict and which null was used are reported (amendment 2026-07-08).
- Decision criteria: bootstrap p < 0.01 **and** precision-at-k ≥ 10 × the base rate of events in the archive.

**Constant rationale (frozen pre-data; the §6.8.5 control measures the power-vs-k curve).** **k = 500** is the order of the main-set event count M (§4.2/§4.3), so precision-at-k reads the ranking at the scale of the signal actually sought (a perfect detector placing every event in the top-k gives precision ≈ M/k); k's adequacy is measured, not assumed — the §6.8.5 positive control reports the full power-vs-k curve. The precision floor **≥ 10 × base rate** is a pre-frozen large-effect bar — an order of magnitude above chance — a disclosed threshold choice (not anchor-gated), fixed before any data. The **p < 0.01** decision level is the same nominal the §6.8.5 null-path arm holds the enrichment Type-I to, so the decision threshold and its calibration nominal coincide; it is deliberately stricter than the 0.05 screening level because Phase 4 supplies Outcome 1's enrichment conjunct and is the sole basis of Outcome 5. **Holdout scope:** the 10 % variance-norm holdout of step 2 is used only to *estimate* the variance norm; those windows remain in the ranked corpus and the top-k enrichment (no holdout-vs-corpus exclusion — matching `gcpsig.anomaly`, `docs/phase4_diagnostics.md`).

### 6.7 Phase 5 — Cross-egg network-correlation analysis

For each event window and matched baseline:

1. The primary matrix is the **per-second cross-egg correlation matrix** M_b — the Pearson correlation (np.corrcoef) of each active egg's de-meaned per-second z-increment series over the window (the same z-increments the D² companion squares; computed from the window trial sums Phase 5 already holds). De-meaning removes the shared deterministic mode (the §5.1 time-augmentation channel + cumulative drift) that dominates the level-1 *signature* kernel and pegs its spectrum (λ_max ≈ N, PR ≈ 1 for every window; the 2026-06-24 amendment); M_b's spectrum instead tracks the inter-egg correlation, λ_max = 1 + (N−1)ρ. M_b is the validated correlation-structure object of the Study-2 §15 arm (`docs/gcp3_exploratory_design_notes.md` §15), reused verbatim.
2. From M_b extract three summary statistics: off-diagonal mean, spectral radius, participation ratio (the spectral participation ratio PR = (tr M_b)² / tr(M_b²)). The 1/IPR leading-eigenvector delocalisation diagnostic (§7.8 B1) is likewise read from M_b.
3. Treat the triple as a feature vector per window.

The primary is the classical inter-egg correlation of the windowed per-second increments (M_b). The §6.8 measurement showed the raw full-depth signature kernel is dominated by per-egg signature magnitude (responding more strongly to individual-egg variance inflation than to genuine inter-egg correlation — the Outcome-1-vs-6 confusion §6.8 requires Phase 5 to avoid). The generator-(v) build (2026-06-24 amendment) then showed that even the cosine-normalised level-1 *signature* kernel — although its off-diagonal mean tracks ρ — has a spectrum **pegged by the shared deterministic time-augmentation + drift channels** (λ_max ≈ N, PR ≈ 1 for every window), blinding the spectral summaries and so Outcome 8: §6.7 had *named* "the classical inter-egg correlation of windowed increments" while step 1 *built* the signature kernel, two objects that agree on the off-diagonal mean but diverge in the spectrum. The per-second correlation matrix M_b is that classical correlation: de-meaning the increments removes the common mode, so all three summaries are informative and λ_max = 1 + (N−1)ρ. The primary therefore localises a detected effect to relational inter-egg structure at the level of correlation; higher-order signature coupling is not recoverable in the primary and is addressed only in the exploratory D² decomposition.

Apply the same MMD framework (B = 10,000 permutations) to the distribution of these feature vectors between event and baseline windows. Report p-values for each summary statistic individually and for the joint MMD on the triple. The joint test on the triple uses the RBF kernel (median-heuristic σ) on coordinate-standardised feature vectors as the headline, with the linear kernel reported alongside; the three per-summary tests use the linear kernel as the headline (RBF as robustness). The RBF headline for the joint — departing from §6.1's linear headline — is deliberate: Outcome 8's sign-balanced coupling drives the spectral summaries identically to an all-positive coupling (λ_max = 1 + (N−1)ρ) while leaving the off-diagonal mean small and opposite-signed (−ρ/(N−1)). All three standardised summaries shift under (v) and all three linear per-summary tests detect it (p = 0.002 across N = 8–48; amendment 2026-06-25). The RBF joint kernel is the headline not because a linear statistic would miss Outcome 8 — it would not — but for distributional robustness: sensitivity to shape changes of the triple beyond its mean, complementing the linear per-summary coordinates.

For §7.1 zoning, the joint-RBF test carries an **effect-size floor** = the joint-RBF MMD² at which Phase 5 reaches 80% power against the §9.2 anchor injection (generator (ii) on the §6.8.7 bracket, evaluated set-level at **Phase 5's own 80%-power crossing ρ\*_P5** — the referent settled by the 2026-07-10 calibration run, in which the Test-A ρ\* proved undefined within the bracket), measured on the Phase-5 joint-RBF statistic — a §9.2-analogue calibration whose value is anchor-gated (locked at §9-time; **provisional pre-lock value from the 2026-07-13 §5.1-construction re-run: 2.82×10⁻³**, the median set-level joint-RBF MMD² at ρ\*_P5 = 2.90×10⁻⁴, measured power there 0.855 — `docs/phase6_diagnostics.md` 2026-07-12/13; M_b is τ_s-independent so this is unchanged in kind from the 2026-07-10 value 3.17×10⁻³, the small shift being the c-in-seed re-draw) and whose construction is fixed here. (For the Outcome-8 generator (v), Phase-5 detection uses the separately *measured* (v)-threshold of the 2026-06-24 amendment, not this (ii)-anchored floor. *Set-scale value — provisional pre-lock (2026-07-18):* the set-level (v) 80%-power crossing is **3.82×10⁻³**, ≈ 13× the (ii) crossing ρ\*_P5 — see §7.4 Outcome 8 and `docs/phase6_diagnostics.md`.)

For Phase 5, the matched baselines additionally prefer an exact active-egg-set match to the event window, falling back to the §4.5 ±2 active-egg-count criterion (with its shortfall flag) when no exact-set match exists; this cancels the N-dependence of the spectral-radius and participation-ratio summaries in the event-vs-baseline contrast.

These kernels use the **standard (unscaled)** signature, not φ-scaling: the pairwise inter-egg correlation enters at level 1, where the cross-term expectation is Tρ (linear in ρ), so the factorial level-weighting already matches it and φ-scaling would only amplify high-level estimation noise. The §6.8 injection verifies this directly — swept over scaling, power should *rise* for the Phase 3 network-path test but *fall* for this pairwise test. The §6.8 measurement confirms the higher levels are magnitude-dominated estimation noise on these paths; accordingly the primary is the per-second inter-egg correlation (M_b) with per-egg magnitude normalised out, not the full signature kernel — and being a correlation matrix it carries no signature levels for φ-scaling to weight. The same reasoning that rules out φ-up-weighting the higher levels rules them out of the primary entirely.

**Exploratory — nature of the coupling (D²).** A second pairwise matrix diagnoses the *kind* of coupling: D², the cross-egg correlation of the de-meaned **squared** per-second increments uᵢ(t) = zᵢ(t)² − ⟨zᵢ²⟩, computed with **unmeasured cells excluded** — each egg de-meaned over its own measured seconds, and a cell contributing to no cross-product where either egg is unmeasured (amendment 2026-09-08, second entry). The exclusion is not cosmetic and is not a coverage *tolerance*: §5.1's NaN→0 imputation, which is correct for the path increment, sets uᵢ(t) = −⟨zᵢ²⟩ at every imputed second — and because an archive gap is a whole missing second, that same value lands on every egg at once, a deterministic rank-1 common factor across eggs. That is the structure generator (iv) injects deliberately, so an archive gap alone would produce the *purely-nonlinear-coupling* reading this statistic exists to detect. The exclusion is **per cell, not per second**: the archive's gaps are per-egg, so dropping every second at which any egg is unmeasured would retain only cᴺ of the window — 6 seconds of 900 at N = 65 — and returns a *larger* artefact than no exclusion at all. At full coverage every cell is measured, the exclusion is a no-op, and D² is byte-identical. Purely nonlinear coupling — a shared volatility zᵢ(t) = σ(t)εᵢ(t), for which Cov(zᵢ, zⱼ) = 0 but Cov(zᵢ², zⱼ²) > 0 — is null in the linear primary M_b by construction but present in D². This is the principled locus for the nonlinear reading of Outcome 8: a null M_b primary alongside a present D² indicates purely-nonlinear coupling. D² is **exploratory**, sits in the multiple-comparison ledger, and is calibrated on the §6.8 shared-volatility (iv) generator. *(The earlier raw-K⁽ⁿ⁾ per-level residual decomposition — estimate ρ̂ from level 1, predict level-2+ ∝ ρ̂ⁿ, test the residual — is retired by the 2026-06-24 amendment: the §6.8 def-2 gate found the higher signature levels magnitude-dominated and non-relational, load-bearing for no named outcome.)*

### 6.8 Phase 6 — Controls and validation

The following controls are run **before** any main-set analysis. Per §10 and the lock-in aggregator (`gcpsig.controls.runners.aggregator`), a failure of the §6.8.1–§6.8.5 controls **demotes the outcomes depending on the affected phase** (the demotion recorded in `docs/amendments.md`) rather than uniformly halting the analysis, whereas a failure of the §9.1 φ-selection, §9.2 effect-size, or §9.3 block-length calibration **blocks** the tests that consume it. Each control's verdict is recorded independently:

1. **Pseudorandom control.** Run Phase 3 Test A on the GCP's algorithmic pseudorandom dataset over the tuning-set date range. Required: empirical p-value distribution is uniform on [0, 1] under K-S test at α = 0.05.
2. **Shuffled-event control.** Apply the tuning-set event windows to randomly permuted dates within tuning. Required: empirical p-value uniform under K-S at α = 0.05.
3. **Synthetic injection / power.** Because the primary analysis runs on the network-aggregate path, five effect *types* are injected into multi-egg null data and pushed through the full Phase 3–5 pipeline: (i) **network mean shift** (per-egg p → 0.5 + δ√50/200; elevates level 1 — the field model XOR-cancels, kept as a reference); (ii) **inter-egg correlation** (controlled pairwise ρ during the window; elevates level 2 off-diagonal — the effect the GCP reports); (iii) **individual-egg variance inflation** (per-egg variance scaled independently; elevates level 2 diagonal, no inter-egg structure); (iv) **nonlinear shared-volatility coupling** (zᵢ = σ(t)εᵢ, common σ, independent εᵢ; zero linear correlation but co-moving variances); (v) **sign-balanced inter-egg correlation** (generator (ii) with balanced common-factor loadings, Σ lᵢ = 0 — half the eggs load +√ρ, half −√ρ; the factor cancels in the network sum so the scalar aggregate is null, while the pairwise covariance keeps a rank-1 sign-balanced structure with λ_max = 1 + ρ(N−1) that Phase 5's spectral summaries detect — the **Outcome-8 positive-detection control**, added by amendment 2026-06-24; **set-scale verdict-level control run 2026-07-18** — the clean O8 window is absent under the locked thresholds, the amendment's pre-committed reported-finding branch; measured record and the binding direction-of-shift disclosure at §7.4 Outcome 8, amendment 2026-07-19). Required: power monotone in each generator's magnitude, and **set-level power ≥ 0.80 on generator (ii) at the selection/onset anchor ρ_w** — the upper edge of the §6.8.7 GCP-scale bracket; equivalently, the measured 80%-power crossing ρ\* of the §6.8.7 set-level power curve satisfies ρ\* ≤ ρ_w(N_cal, 900 s). Power at the field anchor ξ₀ is **recorded, not gated** (expected sub-detection; §6.8.7 disclosure). *(Superseded 2026-07-10: "power ≥ 0.80 to detect generator (ii) at the GCP-scale network-variance effect (ρ corresponding to ≈ 1/3 σ)" — the mis-derived per-window anchor, operationalised as ρ = 0.067; see §6.8.7 and the amendment.)* The sweep fixes the φ-kernel scaling c (§9.1) on this tuning data **before** any real-event test, confirms Phase 5 separates (ii) from (iii) (Outcome 1 vs Outcome 6), and uses (iv) to calibrate the exploratory nonlinear-coupling decomposition (§6.7). **Gate result — provisional pre-lock (2026-08-24 re-run under the §5.1 τ_s\* = 3 s origin-restart construction): PASS** — set-level power at ρ_w = 1.00 (c = 0.5), monotone, Type-I ≤ 0.050 across the c-grid (n = 2,000); ρ\* = 4.11×10⁻⁴ ≤ ρ_w = 5.43×10⁻⁴. (The 2026-07-10 whole-window run FAILED this gate — 0.04 at ρ_w, ρ\* nonexistent — which is what the §5.1 sub-path amendment resolved; `docs/phase6_diagnostics.md`.)

   Generators (i)–(iv) set the locked calibration (the §9.1 φ-selection and the §9.2 effect-size threshold are fixed by (ii)). Generator (v) is **additive — a positive-detection control for the confirmatory Outcome 8, not a calibration target**: it does not enter §9.1/§9.2 and imposes no new lock-in gate. Its requirement is the Outcome-8 *conjunction*, validated on tuning-set null data: **(a)** Phase 5's 3-vector MMD power rises monotonically in the (v) magnitude and reaches ≥ 0.80 at a **reported, measured** effect scale (§9.2-style, *not* anchored to the GCP-scale aggregate effect, which is ≈ 0 for (v) by construction), the per-summary breakdown showing the N-amplified spectral radius (identical for (v) and the all-positive (ii)) and the opposite-signed off-diagonal mean (−ρ/(N−1) for (v) vs +ρ for (ii)) — all three coordinates detect (v); the spectral identity (v)≡(ii) is why the 1-vs-8 split is the Test-A (aggregate) pole; **(b)** the network-path Test A stays null on (v) (Type-I ≤ 0.05) across that magnitude range — **measured, not assumed**, because (v)'s aggregate variance is (1−ρ)·(null), slightly deficient, so the upper end is checked for the deflation tripping Test A in the *deficit* direction; and **(c)** the lock-in aggregator routes (v) → Outcome 8, distinct from (ii) → Outcome 1 and (iii) → Outcome 6, completing the {1, 6, 8} discrimination triad. The measurement reports the detection window's lower bound (where Phase 5 reaches 80% power) and upper bound (where the aggregate deflation would trip Test A) and confirms a clean window exists between them; if it does not, that is a reported finding (Outcome 8 may have a narrow or absent clean detection regime for pure sign-balanced structure), **not** a calibration failure, since Outcome 8 is genuinely novel and its power is not pre-committed (§7.4).
4. **XOR ablation.** Synthetic data with (i) pure marginal bias and (ii) pure temporal correlation. Required (directional, as enforced): level-1 MMD detects (i); at least one level n ≥ 2 detects (ii). The symmetric *null* clauses (level-1 null on (ii); level-2+ null on (i)) are **not** part of the pass criterion: under the locked path construction, cumulatively summing an AR(1) inflates the level-1 variance by (1+ρ)/(1−ρ) so level-1 MMD can reject under (ii), and lead-lag mixing spreads a marginal bias across all levels (amendment 2026-07-07; `docs/phase3_diagnostics.md`). A variance-matched AR(1) substrate would be needed to restore an honest level-1-null clause. **Re-verification done (2026-07-13; `docs/phase6_diagnostics.md`):** the runner was adapted to build §5.1 sub-path features (`run_test_b_on_features`); on the sub-path construction the directional criterion **holds and is sharper** — (i) level-1 detection 1.00, (ii) level-≥2 detection 1.00 (vs 0.68 whole-window at ρ = 0.5, the √m sub-window averaging), no directional failure, so no §10 re-opening. The sub-path additionally *partially restores* the level-1-null property (per-τ_s cumsum, not per-T, so the (1+ρ)/(1−ρ) inflation is small); the directional-only criterion stays as the conservative form. The **AR(lag) loss arm** (§7.8-A5) found the blind spot mild — see there.

5. **Phase-4 enrichment control.** The Phase-4 enrichment step (§6.6) is calibrated before any main-set analysis, mirroring §6.8.2 (null path) and the generator-(v) positive control. **(a) Null-path (Type-I).** Synthetic null RNG (and the pseudorandom stream when wired) is pushed through the full scan → rank → enrichment path against the real event calendar; the enrichment bootstrap p-value is required uniform on [0, 1] with Type-I ≤ nominal at 0.01, in two arms — null-substrate scores + real events, and structured synthetic scores + **ToD-preserving date-permuted** events (the §6.8.2 construction, the date permuting while the window's clock-hour stays intrinsic, extended through Phase 4). A Type-I failure demotes the dependent outcomes per §10, as for §6.8.2. **(b) Positive control (two generators).** Generator-(ii)-shaped anomaly windows are planted into null differing **only in placement**: event-aligned (at event-calendar times) → the scan finds them and enrichment detects; event-independent (random non-event times) → the scan still finds them but enrichment is null. Required: both placements are scan-recalled equally — **scan-recall equality is reported**, and since the scan is label-blind this localises the discrimination in the enrichment step — while only the event-aligned placement enriches. A **ToD-matched** event-independent arm (placements drawn from the event calendar's time-of-day distribution) is a diurnal-confound diagnostic: it may spuriously enrich under the plain null and returns to null under the ToD-preserving null (a). The control records power-vs-magnitude and power-vs-k curves and is **anchor-independent** — nothing is gated on a "GCP-scale" magnitude; a detectability shortfall is a reported finding, not a calibration failure (the generator-(v) precedent). **(c) Diurnality diagnostic.** The anomaly-score series' ACF / diurnal structure is measured on a synthetic null with diurnal network composition (pseudorandom when wired); a positive finding promotes the ToD-preserving enrichment null (§6.6). Together these gate the outcomes that consume the Phase-4 enrichment verdict — **Outcome 1** (its enrichment conjunct), **Outcome 3** (its fails-enrichment arm), and **Outcome 5** (event-independent anomaly) — through the lock-in aggregator's owed marker, cleared only when both (a) and (b) pass; **Outcome 6 is a Phase-5 outcome and is not among them.** Added by amendment 2026-07-08. *Cross-reference:* the numerically-adjacent **§6.8.6** is the distinct Phase-6 *genuineness gate* (deciding the O6/O7 boundary for a network-path rejection) — a different mechanism from this enrichment-detectability control; both new 2026-07-08, see the other.

Any control failure triggers the contingency in §10.

#### 6.8.6 Phase-6 genuineness gate (Outcome-6 / Outcome-7 boundary)

**Purpose.** Outcomes 6 and 7 (§7.4) share the antecedent *network-path rejects and survives Test D*. They are separated by whether the rejection is **genuinely distributed** (Outcome-6-eligible) or **carried by a small, instrumentally-atypical subset of the evidence** (Outcome 7). This gate is that separation, run **regardless of the primary-test outcome** and **before** the §6.9 battery / §7.7 attribution. It does not itself attribute a mechanism; it decides genuineness. *Cross-reference:* distinct from the numerically-adjacent **§6.8.5 Phase-4 enrichment control** (which validates Phase-4 enrichment *detectability* via the two-generator discrimination); this §6.8.6 gate decides the O6/O7 boundary — a different Phase-6 mechanism.

**Four pre-named stratification axes** (all four run; subsets fixed here):
1. **Network composition** — active-egg-count tertiles and active-set-composition subsets. Subsets: the three count-tertiles (diagnostic context; see admissibility).
2. **Egg identity** — leave-one-egg-out (LOEO). Subsets: each single egg contributing to any event window.
3. **Temporal** — leave-one-calendar-year-out (LOYO; subsets: each calendar year) and leave-top-leverage-decile-of-windows-out (subset: the decile of event windows with highest leverage on the Test-A statistic).
4. **Instrumental** — the §6.9.4 data-handling metrics (missing-trial rate, out-of-bound rate, active-set churn) partitioned into tertiles. Subsets: the three tertiles, and within the worst-integrity ("flagged") tertile the top leverage-decile of windows.

**Attenuation statistic.** Per axis, per pre-named subset s:

R_s := ES_without_s / ES_full,

where ES is the Test-A headline effect size (MMD²_{≤5}; L = 5, T = 900 s, linear kernel, locked c). Each leave-out re-runs the **identical** Phase-3 pipeline with **Test-D-style re-matched baselines** (baselines re-matched to the reduced event/egg set, preserving the like-for-like contrast).

**Decision rule.**
- **Triggers → Outcome 7** if some *admissible* subset s (event-window share ≤ 10%: any single egg, single calendar year, or the top leverage-decile of windows within a flagged instrumental tertile) has ES_without_s **< the §9.2 clean-rejection threshold** — removing ≤ 10% of the evidence drops the effect below its own detection floor.
- **Survives → Outcome-6-eligible** if no axis triggers (ES_without_s ≥ the §9.2 floor for every admissible subset on every axis). The base rejection is genuine at the gate and proceeds to §6.9 / §7.7.
- **Admissibility (≤10% clause).** Only ≤10%-share subsets can trigger. The leverage-decile is ≤10% by construction; a single egg or year triggers only if its measured event-window share is ≤10% (verified at run time). Larger single-egg/year subsets and the ~33% count/instrumental tertiles are reported as diagnostic context but **cannot** trigger — a distributed effect is expected to attenuate when a large fraction of evidence is removed. The instrumental trigger is the ≤10% leverage-decile *inside* the flagged tertile. *Why 10%:* the line is the leverage-**decile** boundary — the smallest pre-named window-fraction that still holds enough windows to estimate ES_without_s stably — a **disclosed threshold choice** (not anchor-gated), its arbitrariness mitigated by pre-naming (fixed before unblinding, it cannot be nudged to manufacture or suppress a trigger); the trigger is additionally reported at the 5% and 15% boundaries as a robustness read.

**Rationale.** A genuinely distributed effect cannot reside in a ≤10% subset; if removing one egg, one year, or a leverage-decile collapses the effect below the detection floor, the effect was carried by that sliver (the Outcome-7 reading), not distributed. The §9.2 clean-rejection floor is the natural attenuation reference because Outcomes 1/6 presuppose clearing it, so "drops below the floor" is exactly "the rejection would not have been called without the subset." All axes and subsets are pre-named so the gate is invocable neither at will nor withholdable.

**Gate-validation (synthetic positive control; build deferred).** On tuning-set null data: a *uniform* generator-(ii) injection (all eggs / all windows, §9.2 magnitude) must **survive** the gate (no admissible removal drops ES below the floor), and a *subset-concentrated* generator-(ii) injection (the same effect in one egg / one year / a leverage-decile) must **trigger** it. This is the gate's own two-sided positive control; the build is a follow-up chunk.

**Anchor-gating.** The ES floor's *value* is the §9.2 threshold (anchor-gated, locked at §9-time; **provisional pre-lock value from the 2026-08-24 origin-restart re-run: 2.59×10⁻⁴**, the median set-level MMD²_{≤5} at ρ\* = 4.11×10⁻⁴ under the selected c = 0.5 — the 2026-07-10 §9.2 failure, no ρ\* within the §6.8.7 bracket, is resolved; `docs/phase6_diagnostics.md`). The gate's *structure* — the four axes, the pre-named subsets, R_s, the ≤10% admissibility, the trigger/survive logic — is fixed here and is not anchor-gated.

**Reporting.** Per axis: R_s for every pre-named subset, the admissible-subset flags, the minimum ES_without_s and whether it clears the §9.2 floor, and the gate verdict (triggered / survived) with the triggering subset named if any. The gate verdict routes O6 vs O7 per §7.4/§7.7.

#### 6.8.7 GCP-scale effect-size anchor: the two-quantity bracket (amendment 2026-07-10)

**Role.** Defines what "GCP scale" means for every calibration in this document — the §6.8.3 power gate, the §9.1 φ-selection, the §9.2 effect-size threshold, the §9.4 injection sizing, and the anchor-gated floors of §6.3, §6.7, §7.2 and §6.8.6. Sources: Bancel & Nelson (2008, JSE 22(4) 481–500) and Bancel (2015, *Evidence for Psi* chapter); verbatim extracts, page references, in-hand-copy SHA-256 hashes and the claim-by-claim verification in `docs/references/bancel_anchor_provenance.md`.

**The event z-score, as the GCP defines it** (standard-analysis recipe — 1-second network variance, 84% of events per Bancel 2015, 186/236 in the 2008 recipe table). Per-second Stouffer Z over the active RNGs; χ²_E = Σ_t Z_t² over the registered period with ν = T₀ = the registered duration in seconds; Z_E = the normal score of χ²_E's signed one-tailed p (2008 Eqs. 4.1–4.2 plus §4 prose, p. 10; the across-events aggregate is Eq. 4.3). The correlation decomposition (2008 Eq. 4.10, Var[z] ≈ 1): χ²_E − T₀ ≈ (N−1)·T₀·r̄ with r̄ the mean pairwise Pearson correlation over unique pairs, hence

```text
Z_E ≈ (N−1) · r̄ · √(T₀/2)
```

The time-aggregation factor √(T₀/2) is intrinsic to the event z-score; any conversion between a per-event Z and a per-second correlation must carry it.

**The two anchor quantities.**

- **ξ₀ = 4.26×10⁻⁵** — the *measured* time-averaged inter-RNG pair correlation over registered event periods (Bancel 2015, Table 1: ξ̄ = 4.2×10⁻⁵ ± 0.7×10⁻⁵ over 2.1×10¹⁰ pair-products, Z = 6.09; text values ξ₀ = 0.000043 = 4.26×10⁻⁵ alongside Z₀ = 0.334). Model-independent as a time-average; under the **field reading** (Bancel's M_F) it is sustained and uniform over the hours-long registered period.
- **ρ_w(N, T_w) = Z₀ / [(N−1)·√(T_w/2)]**, Z₀ = 0.334 — the **window-equivalent** equicorrelation that reproduces the mean per-event Z entirely within one analyzed §5.3 window (the **selection/onset-concentrated reading**, Bancel's M_S). At the headline T_w = 900 s: **ρ_w(30, 900 s) = 5.4×10⁻⁴** and **ρ_w(65, 900 s) = 2.5×10⁻⁴**. (Convention: the (N−1) form of Eq. 4.10; Bancel 2015's exact relation Z = ξ·√(T·N(N−1)/2) differs by < 2% for N ≥ 30.) The Study-2 design notes' "~10⁻⁴–10⁻³ correlation units" (§15) is this quantity.
- **"GCP scale" for injection = the bracket [ξ₀, ρ_w(N_cal, 900 s)]**, spanned by the §9.2 injection grid: log-spaced over [ξ₀/3, 3·ρ_w] with both anchors included as named grid points.

**The retired anchor and its error.** The previous operationalisation — "ρ corresponding to ≈ 1/3 σ" read as ρ = 0.067 = (1/3)/(N−1) at N = 6 — treated the per-**event** Z₀ ≈ 1/3 σ as a per-**second** sustained correlation: it omitted √(T₀/2) (≈ 155× at the registered durations' scale) and converted at N = 6 rather than the real network (≈ 10×). It exceeds ρ_w(30, 900 s) by ≈ 123× (ρ_w(65, 900 s) by ≈ 272×) and ξ₀ by ≈ 1,573× — and contradicted the project's own Study-2 figure for the same physical quantity. At the calibration code's own N = 5 window geometry, ρ = 0.067 makes each 900-s synthetic window a ≈ 5.7σ event by itself, against the papers' 0.33σ per multi-hour event.

**The event-set-level power criterion** (what §6.8.3, §9.1 and §9.2 mean by "power"). The synthetic calibration is a **main-set replication**: M events at the §5.3 window rule (every T-window centred on the registered midpoint; headline T = 900 s), N_baseline = 10 matched baselines per event (§4.5), N_cal active eggs per window, generator (ii) at injected ρ. **Power(ρ) = P(the §6.1 pooled set-level Test A — all event windows against all baseline windows, L = 5, T = 900 s, linear kernel, B = 10,000 — rejects at α = 0.05)**; **ρ\*** is the 80%-power crossing of this curve. Parameters: **N_cal = 30** (era-typical; the late-era N = 65 value of ρ_w is recorded alongside); **M** = the main-set event count fixed by §4.2/§4.3 at Phase-1 time (nominal M = 450 of the 512-event registry scrape until then; the calibration is re-run at the exact M before lock). Per-event windows are individually sub-σ at the bracket by design; the criterion lives at the set level — matching the GCP's own power posture ("analytical tests require sets of 50 events or more to achieve a reasonable statistical power", Bancel & Nelson 2008, p. 17).

**Signal accounting (budget, not power).** The netvar-equivalent set-level budget, instantiated at the §5.3 rule (T_w = 900 s, √(T_w/2) ≈ 21.2):

```text
Z_agg ≈ ρ · (N−1) · √(T_w/2) · √M
```

Field reading (ρ = ξ₀, uniform over the registered period): per-window z ≈ 0.026 (N = 30) to 0.058 (N = 65); over M ∈ [450, 500]: **≈ 0.6–1.3σ — below detection**. Selection/onset reading (per-window Z₀ by construction of ρ_w): 0.334·√M ≈ **7.1–7.5σ — trivially detectable**. This budget is the design's accounting; the confirmatory quantity is the measured Power(ρ), not this formula.

**Model-dependence disclosure (pre-registered scope limitation).** Whether the per-event effect mass concentrates into the analyzed window (M_S-like) or spreads uniformly over the hours-long registered period (M_F-like, at ξ₀) is not decided by this protocol; Bancel's own constant-per-event-effect observation is compatible with both readings (Bancel 2015, "Field and selection models": M_S predicts Z = Z₀ constant, M_F predicts Z = ξ₀·√N_products). **The design detects the GCP effect if it concentrates in the analyzed windows; a null is uninformative against the uniform-field reading.** ρ\* is the measured boundary: where it sits inside [ξ₀, ρ_w] quantifies how much within-window concentration the design requires. Power at both bracket endpoints is reported with CIs (§9.2 deliverable). Cross-references: §7.8-A4 (the assumption entry) and the §7.4 Outcome-2 scope note.

**Code-constant disposition** (executed at the calibration build, before any real-archive run): `DEFAULT_TARGET_MAGNITUDE = 0.5` is relabelled a **pipeline-functionality gate** (it is not "GCP scale"); `DEFAULT_SELECTION_MAGNITUDE = 0.1` is retired in favour of selection at ρ\* (§9.1); `DEFAULT_REALISTIC_RHO = 0.067` is replaced by the bracket (both anchor values recorded); the synthetic-window egg count for the §9 calibration engine moves from 5 to N_cal = 30; the "N = 6" comment is corrected. Prior recorded diagnostics at the retired values remain valid as pipeline-functionality measurements at their stated magnitudes.

### 6.9 Alternative-mechanism battery

**Purpose.** The §6.1–§6.7 tests establish whether the data shows distributional structure during pre-registered events; they are agnostic to mechanism. The §6.9 battery tests, for a pre-specified set of candidate non-consciousness mechanisms, whether any observed structure is consistent with that mechanism's positive predictions. A battery test that rejects its sharp null is reported as **consistent with** the candidate mechanism; failure to reject is reported as **not supported by the data**, not as "ruled out" — the mechanism may make further predictions not tested here. The battery is reported with equal prominence to the §6.1–§6.7 headline tests; its results modify the §7.4 named outcomes per the interpretation rules in §7.7.

**Inclusion filter.** A candidate mechanism is included in the battery only if it passes **all three** criteria:

1. **Social-causal correlation to the event registry.** The mechanism's strength must plausibly vary during registered events relative to non-event periods *via human collective response to the events* — not via the events' own physical signatures (which would manifest in continuous-null behaviour and be caught by §6.8.2), nor via registration selection bias (addressed by §8 stratification). *Excluded by this criterion, e.g.:* solar irradiance, geomagnetic activity, tidal/astronomical effects — physically real but uncorrelated with the timing of human-significance events.
2. **Physical-causal pathway to RNG operation.** The mechanism must have a known physical channel to RNG hardware at non-negligible magnitude under current physics. *Excluded by this criterion, e.g.:* city-scale water consumption during sporting events — socially event-correlated but with no physical pathway to electronic noise sources; human-body electromagnetic or thermal emanations at host sites — magnitude far below ambient and below RNG sensitivity.
3. **XOR-survival.** The mechanism's effect on RNG output must survive the hardware's XOR processing through at least one of the confound channels enumerated below. *Excluded by this criterion, e.g.:* any mechanism whose sole effect is a common-mode shift in per-bit probability across eggs — cancelled by the unsynchronised XOR masks (see below).

Mechanisms failing any criterion are not tested in the battery. The principal exclusions and their bases are tabulated below (and in the design notes, 2026-05-29). The three-criterion filter was applied to ~20 candidate mechanisms during protocol development; the criterion-level disposals are recorded, but not every individual candidate's disposal was written down pre-review — those are marked *reason not recorded pre-review* rather than reconstructed post hoc.

| Excluded mechanism | Failed criterion / basis | Recorded reason |
|---|---|---|
| Solar irradiance | 1 — social-causal correlation | physically real but uncorrelated with human-significance event *timing*; affects continuous-null behaviour (caught by §6.8.2), not the event contrast |
| Geomagnetic activity | 1 — social-causal correlation | as above |
| Tidal / astronomical effects | 1 — social-causal correlation | as above |
| Weather / meteorological | 1 — social-causal correlation | as above (the design notes group solar/geomagnetic/tidal/weather together) |
| City-scale water consumption during events | 2 — physical-causal pathway | socially event-correlated but no physical channel to electronic noise sources |
| Human-body EM / thermal emanation at host sites | 2 — physical-causal pathway | magnitude far below ambient and below RNG sensitivity |
| Common-mode per-bit probability shift (naive field model) | 3 — XOR-survival | cancelled by the unsynchronised XOR masks across eggs |
| Direct frequency-domain EMI (mains/ELF/VLF) | observability — above the 0.5 Hz archive Nyquist | untestable in the 1 Hz archive; banked as a GCP-3.0 instrumentation target (Appendix B) |
| Regional grid-load coupling | data availability | accessible grid-load series (ENTSO-E, EIA-930) begin ≈2015, postdating the 2000–2014 main window; GCP-3.0 target |
| Mains-frequency-excursion coupling | data availability | grid-frequency series also begin ≈2015; any in-data signature is already covered by §6.9.6; GCP-3.0 target |
| Remaining candidates from the ~20-mechanism iteration | 1 / 2 / 3 (criterion level only) | *reason not recorded pre-review* — the design notes state "~20 candidate mechanisms were considered and most excluded" at the criterion level without an individual per-mechanism disposal |

This filter is **necessary but not sufficient**: passing it means a mechanism is *plausibly* testable from the archive; whether the available data is sensitive enough to discriminate it is determined by the §9.4 power calibration.

**XOR processing and confound channels.** The GCP hardware applies an XOR mask to the raw bit stream to remove mean bias (§6.8 control 4; reg-design references). The three hardware families implement this differently: PEAR (1010 mask, hardware) and Orion (01 mask, software; the Orion additionally XORs two Zener-diode streams to form its raw bits) use a simple alternating mask; Mindsong uses a 560-bit mask (all 70 bytes with four 1s and four 0s, ordered to minimise byte-to-byte correlation, in firmware). The XOR's cancellation properties, and their limits, are:

- **What XOR cancels:** (i) per-egg marginal mean bias, forced to 0.5 at the output bit level; (ii) the common-mode contribution to **each egg's marginal, and hence to the network aggregate, to first order** — because the masks across eggs are unsynchronised (network timing accuracy is far below the level required for synchronous masking), a shared influence that shifts raw bit probabilities at multiple eggs cancels in each egg's marginal mean and so contributes nothing to the **aggregate** (common-mode → **1**-direction) statistic. **This cancellation is marginal/aggregate, not pairwise** — it does *not* extend to pairwise correlation under deterministic periodic masks; see the "does not cancel" note below. The Mindsong mask additionally cancels (iii) short-lag bit-to-bit and byte-to-byte autocorrelation *within a single egg*; the PEAR/Orion alternating mask does not (it preserves such autocorrelation up to a deterministic sign flip). The 200-bit trial-summing further attenuates short-lag autocorrelation across all families.
- **Confound channels that survive XOR.** A mechanism's effect reaches the recorded data only if it operates through at least one of: **(a) post-XOR data-handling** — effects on timestamping, transmission, or archive ingestion, which occur after the RNG's XOR and bypass it entirely; **(b) mask-source-dependence violation** — effects that influence both the raw noise source and the mask source in correlated fashion, breaking the independence the cancellation relies on (hardware-family-dependent, given the differing mask implementations); **(c) within-egg temporal structure** — autocorrelation surviving the egg's mask (preserved by PEAR/Orion, suppressed at short lag by Mindsong) and variance shifts in the 200-bit trial sum arising from within-second bit correlation (survive across all families, being the channel the GCP's own network-variance statistic exploits); **(d) post-XOR inter-egg correlation** — correlations produced directly in the output streams of multiple eggs by a mechanism that does not depend on synchronised pre-XOR bit-shifting.
- **What XOR does *not* cancel — deterministic-periodic-mask pairwise correlation (correction, 2026-07-08).** Pairwise correlation under deterministic periodic masks survives. Two eggs carrying period-2 alternating masks (PEAR 1010, Orion 01) at a fixed relative phase re-express a slow shared common-mode modulation as a pairwise output correlation with sign sᵢsⱼ set by the relative mask phase (same phase → +, opposite → −). Across a network of mixed relative phases these induced pairwise correlations are **sign-balanced (Σ ≈ 0 over the aggregation direction 1) and hence aggregate-invisible** — the marginal and the 1-projected aggregate still cancel to first order while the off-diagonal pairwise structure persists. This is precisely the **Outcome-8 signature** (aggregate-null ∧ Phase-5-detectable, §7.4), reached by an **instrumental** route (channels (b) mask-source-dependence and (d) post-XOR inter-egg correlation). **Mindsong's 560-bit balanced mask attenuates the route** — it carries no fixed period-2 structure to hold a stable relative phase — so the deterministic-mask pairwise channel is a PEAR/Orion phenomenon. This mask-family asymmetry is the basis of the §6.9.9 coordinate; it means the naive-field-model exclusion in the table above (a *marginal* common-mode shift, correctly XOR-cancelled) does **not** license excluding the *pairwise* deterministic-mask route, which §6.9.9 tests.

The mask-source-independence assumption (channel b) is the most physically under-characterised link: the GCP literature establishes mask independence qualitatively but does not quantify it per hardware family. Consequently the XOR-survival criterion classifies mechanisms by which channels they *could* operate through; actual per-channel sensitivity is hardware-dependent and is assessed empirically in §9.4. §6.9.1 (device-family stratification) is itself diagnostic here, because the differing XOR profiles predict family-dependent residual effects for mechanisms operating through channels (b) and (c).

**Interpretation framework.** Each **primary** §6.9 test runs at per-test significance α = 0.05. *(Amended 2026-09-01: read "Each §6.9 test". The exploratory tests §6.9.5–§6.9.8 each state "no pre-committed sharp null" and report effect sizes with CIs and narrative — there is no α for them to run at and no p-value to report, so the battery-wide phrasing was contradicted by four of its own subsections.)* Family-wise error across the battery is *not* controlled by a per-test threshold correction; instead, the joint pattern of battery verdicts is mapped to mechanism-attribution outcomes via the signature matrix in §7.7, and the joint false-positive rate of that mapping is calibrated under synthetic null in §9.4. Uncorrected p-values are reported for every test, primary and exploratory.

**Limits of enumeration.** The mechanisms in this battery were identified during protocol development under the three-criterion filter above. The enumeration is bounded by the protocol authors' analysis and is not exhaustive in any provable sense; mechanisms passing the filter but not identified during development may exist. Patterns of battery results not matching any §7.7 mechanism signature are reported under the §7.5 mixed-and-unanticipated-patterns framework. Mechanism-attribution outcomes assert only that the signal is *consistent with* the named mechanism, never that it is the unique explanation, as the joint hypothesis space is not fully discriminated by the available auxiliary data.

**Battery composition.** **Five primary tests — §6.9.1–§6.9.4 and §6.9.9** — and four exploratory tests (§6.9.5–§6.9.8) follow. §6.9.9 (mask-family-resolved pairwise structure) is a primary coordinate **engaged only for a base Outcome 8** (the aggregate-invisible pole the §6.9.1–4 battery cannot see, §7.7); it is numbered 6.9.9 rather than in sequence to avoid renumbering the locked §6.9.1–8 cross-references. Primary tests carry pre-registered sharp-null decision rules and enter the §7.7 signature mapping; exploratory tests are reported descriptively, with data sources and statistic-shape pre-specified but regression and band-partition specification permitted flexibility, and do not gate any §7.4 outcome. Exploratory status reflects one of: redundancy with a stronger primary test (§6.9.5 day-of-week largely duplicates §6.9.3's broadcast/engagement axis and is already controlled by baseline day-of-week matching); an observability limitation (the §6.9.6 spectral test is bounded by the 0.5 Hz Nyquist frequency of 1 Hz trial-sum data and cannot observe the mains/ELF/VLF bands where its mechanism prediction was sharpest); or auxiliary-data limitations and noise (the §6.9.7 local-time and §6.9.8 distance-decay tests rest on per-egg estimates and, for §6.9.8, an unlocked point-origin coding available for only a subset of events). The basis is documented per test. Candidate mechanisms requiring auxiliary data the 1 Hz archive cannot supply — direct frequency-domain EMI, regional grid-load coupling, and mains-frequency-excursion coupling — were considered and excluded as untestable here; they are recorded as GCP-3.0 instrumentation targets (Appendix B).

**Implementation.** Battery modules are placed under `src/gcpsig/alternatives/`, parallel to `src/gcpsig/controls/`. Each test consumes the relevant headline-test output and its auxiliary data through a caller-supplied adapter (the pattern established in Phase 4 chunk 5a). Each **primary** test emits a verdict using the shared envelope in `controls/runners/_verdict.py`; the exploratory tests emit **no verdict**, which is enforced structurally — they carry no `CONTROL_ID` and no verdict writer, and a test asserts their absence from every aggregator gating set. *(Amended 2026-09-01: "Each test … emits a verdict" was battery-wide and would have licensed — or required — an exploratory verdict file that then falls under the aggregator's provenance audit, dismantling the structural no-gate enforcement the diagnostics record as deliberate.)* Auxiliary-data provenance and integrity are specified in §11.

#### 6.9.1 Device-family stratification (instrumental / hardware-coupling confound)

**Candidate mechanism.** The signal detected by §6.1/§6.7 arises from the physical susceptibility of one or more RNG hardware families to an environmental influence that itself correlates with event windows. Under this mechanism, effect size differs systematically between families with different physical susceptibilities and different XOR implementations.

**XOR channels probed.** Channels (b) mask-source-dependence and (c) within-egg temporal structure (per §6.9 preamble). This test is additionally *diagnostic for the XOR-survival question itself*: because PEAR/Orion and Mindsong have different mask profiles, a confound operating through channels (b) or (c) predicts a specific family-disparity direction (PEAR/Orion residual > Mindsong residual for short-lag autocorrelation effects).

**Auxiliary data.** Per-egg device family ∈ {`PEAR_portable`, `Mindsong`, `Orion`, `other`}, parsed at lock-in from the GCP egghosts table into `data/auxiliary/egghosts_locked.csv` (fields: egg_id, device_family, installation_date, latitude, longitude). Free-text-to-enumeration mapping is fixed in `configs/device_family_mapping.yaml`. The `other` bucket (unassignable hardware) is excluded from §6.9.1 but retained in §6.1–§6.7. Provenance and integrity per §11.

**Test statistic.** For each family f ∈ {PEAR_portable, Mindsong, Orion}, the Test A statistic (§6.1) computed restricted to eggs of family f over the same events and matched baselines as the headline analysis, with all §6.1 locked parameters unchanged (L=5, T=900 s, linear kernel, φ-scaling at locked c, B=10,000 permutations):

MMD²_f := MMD²(P_event,f , P_baseline,f).

Events with fewer than **4 active eggs of family f** are excluded from MMD²_f; the per-family excluded-event count is reported.

**Effect-size difference and confidence interval.** For each family pair (f_i, f_j), i < j:

Δ_{i,j} := MMD²_{f_i} − MMD²_{f_j},

with a 95% CI from **paired bootstrap over events** (B_bs = 5,000): each iteration resamples the event set with replacement, recomputes both family MMD²s on that resampled set against their matched baselines, and the same resampled set is used for both estimates within each iteration (preserving their correlation; narrower CI than an unpaired bootstrap). Empirical 2.5th/97.5th percentiles of the Δ_{i,j} distribution give the CI. (Resampling events with replacement places repeated events into the MMD² sample — a small, acknowledged bias in the unbiased estimator, which assumes distinct draws; it enters both differenced family MMD²s identically and so largely cancels in Δ_{i,j}. §6.9.3 uses this same paired procedure and inherits the same acknowledgement.)

**Sharp null.** H₀: all three Δ_{i,j} 95% CIs contain zero.

**Decision rule.** Two-sided, per-test α = 0.05 (family-wise treatment via §7.7, not a per-test correction).
- **Consistent with instrumental confound** — at least one Δ_{i,j} CI excludes zero, with both families in that pair having ≥ 30 contributing events.
- **Not supported as instrumental confound** — all three Δ_{i,j} CIs contain zero, with all three families adequately powered.
- **Underpowered** — any family with < 30 contributing events; the affected pair's Δ is reported descriptively only and the test result for that pair is "underpowered — not informative."

The *direction* of any disparity (which family carries larger MMD²) is reported but is not part of the sharp-null decision; it informs §7.7 interpretation (e.g. the PEAR/Orion-vs-Mindsong XOR-profile prediction above).

**Calibration.** Per §9.4: on the tuning set, §6.9.1 must achieve ≥ 80% power at α = 0.05 to detect a single-family-only synthetic injection at the effect-size magnitude that would reproduce the §9.2-calibrated Phase 3 threshold from one family alone. Calibration failure triggers the §10 contingency for §6.9.1 (demotion to exploratory).

**Reporting.** The three Δ_{i,j} point estimates and 95% CIs; per-family contributing-event counts; the §6.9.1 verdict; and a figure of per-family MMD² with bootstrap CIs, faceted by depth L ∈ {4, 5, 6}.

#### 6.9.2 Population-density proximity (electromagnetic-source confound)

**Candidate mechanism.** Coordinated human electrical activity during events (devices, lighting, transit, broadcast infrastructure) generates electromagnetic interference. EMI intensity scales with proximity to dense electrical infrastructure, for which population density is the proxy. Under this mechanism, the event-related change in per-egg effect size is larger at eggs near dense population.

**XOR channels probed.** Channels (b) mask-source-dependence and (c) within-egg temporal structure — EMI coupling into analog circuitry can break mask independence and inject within-egg structure detectable as trial-sum variance shift.

**Auxiliary data.** Egg coordinates from `egghosts_locked.csv` (§6.9.1). Population count from the Gridded Population of the World v4.11 UN WPP-adjusted raster (CIESIN/SEDAC; DOI 10.7927/H4PN93PB), year-2015 snapshot at 2.5 arc-minute resolution, captured at lock-in into `data/auxiliary/gpw_v4_2015_count_2pt5min.tif`. Per-egg regressor: **log₁₀(total population within 100 km of egg coordinates)**, computed deterministically from the locked raster. Rank-order of egg-site population is stable across the archive period, so a fixed snapshot suffices; per-year population is a documented robustness option, not the primary. Provenance and integrity per §11.

**Per-egg effect statistic.** For each egg, the event-vs-baseline difference in mean squared z-score (the egg's contribution to network variance, the quantity central to the Bancel–Nelson framing and sensitive to XOR-surviving channel (c)):

Δ_egg := mean_{event windows}(⟨z²⟩) − mean_{baseline windows}(⟨z²⟩),

aggregated over all windows in which the egg was active, where ⟨z²⟩ is the mean of squared standardised trial values over the window. The event-minus-baseline contrast is computed within each egg, so per-egg baseline variance bias cancels.

**Test statistic.** Between-egg ordinary least squares regression of Δ_egg on the log-population regressor, across all eggs with ≥ **30 contributing events** and valid coordinates. Slope β is the test statistic. (Computed within-egg first then regressed between-egg, avoiding the collinearity that an egg-level random intercept would create with a per-egg fixed covariate.)

**Sharp null.** H₀: β = 0 (per-egg event-related effect-size change is uncorrelated with population proximity); assessed by the 95% CI on β.

**Decision rule.** Two-sided, per-test α = 0.05 (family-wise treatment via §7.7).
- **Consistent with population-correlated EMI** — β 95% CI excludes zero.
- **Not supported** — β 95% CI contains zero, with ≥ 20 eggs contributing to the regression.
- **Underpowered** — fewer than 20 eggs contribute; reported descriptively only.

The *sign* of β (positive = more effect near population, the EMI prediction; negative = consistent with coordinated-cessation reducing local activity) is reported but is not part of the sharp-null decision; both directions inform §7.7.

**Calibration.** Per §9.4: on the tuning set, §6.9.2 must achieve ≥ 80% power at α = 0.05 to detect a synthetic injection whose per-egg magnitude scales with the egg's log-population regressor, at the population-effect-size that would reproduce the §9.2-calibrated Phase 3 threshold. Calibration failure triggers the §10 contingency (demotion to exploratory).

**Reporting.** Slope β with 95% CI; number of contributing eggs; the §6.9.2 verdict; a scatter of Δ_egg against log-population with fitted line; robustness across radii R ∈ {50, 100, 200} km.

#### 6.9.3 Event-category stratification (broadcast-coordination confound)

**Candidate mechanism.** Events with high *simultaneous* global broadcast/streaming audience (scheduled spectacles) generate more coordinated electrical and broadcast-infrastructure activity at the event moment than events whose emotional impact spreads diffusely as news propagates. If the signal is mediated by coordinated-attention-driven electrical activity, effect size concentrates in broadcast-synchronous events.

**XOR channels probed.** Indirect: this test stratifies the headline effect by event type rather than probing a hardware channel directly. It contributes the broadcast-coordination coordinate of the §7.7 electromagnetic-coupling signature.

**Interpretive scope (locked).** Event-category variation is *consistent with* broadcast-mediated EMI but does **not** uniquely indict it: a consciousness effect that scales with mass engagement would also concentrate in high-audience events. §6.9.3 is therefore not EMI-discriminating in isolation. The EMI attribution (Outcome 9) requires the *conjunction* of §6.9.3 with §6.9.2 (population-density), since a consciousness effect has no clear reason to scale with population proximity *to the egg* whereas EMI does. §6.9.3 alone distinguishes only "engagement/broadcast-dependent" from "engagement-independent" effects.

**Auxiliary data.** A locked event-category assignment, one of {`broadcast_synchronous`, `diffuse_onset`, `scheduled_low_broadcast`, `unclassifiable`}, per registry event:
- `broadcast_synchronous` — high simultaneous live global audience at a scheduled moment (major sporting finals, state/royal ceremonies, televised spectacles, synchronized New Year broadcasts).
- `diffuse_onset` — emotional impact propagating over hours without a single synchronous broadcast moment (sudden disasters, attacks, unexpected deaths).
- `scheduled_low_broadcast` — anticipated events without intense simultaneous live broadcast (eclipses, global meditations, distributed religious observances).
- `unclassifiable` — events not cleanly assignable; **excluded** from §6.9.3, retained in §6.1–§6.7.

Assignment is **double-coded by two independent raters** from registry metadata before main-set unblinding, disagreements resolved by a pre-specified default (assign to `unclassifiable`), the result frozen in `data/auxiliary/event_category_locked.csv`. Inter-rater agreement (Cohen's κ) is reported. Coding rubric fixed in `configs/event_category_rubric.md`. Provenance per §11.

**Test statistic.** For each category c with ≥ 30 events, the Test A statistic (§6.1, all locked parameters unchanged) restricted to that category's events and their matched baselines:

MMD²_c := MMD²(P_event,c , P_baseline,c).

**Effect-size difference and confidence interval.** For each category pair (c_i, c_j): Δ_{i,j} := MMD²_{c_i} − MMD²_{c_j}, with 95% CI from paired bootstrap over events (B_bs = 5,000), same paired procedure as §6.9.1.

**Sharp null.** H₀: all pairwise Δ_{i,j} 95% CIs contain zero (effect size does not vary by event category).

**Decision rule.** Two-sided, per-test α = 0.05 (family-wise treatment via §7.7).
- **Consistent with broadcast/engagement-dependent effect** — at least one Δ_{i,j} CI excludes zero, both categories in that pair having ≥ 30 events.
- **Not supported (engagement-independent)** — all Δ_{i,j} CIs contain zero, all contributing categories adequately powered.
- **Underpowered** — any category with < 30 events; affected pairs reported descriptively only.

The *direction* (which categories carry larger effect) is reported and informs §7.7: `broadcast_synchronous` > `diffuse_onset` is the EMI-consistent direction; effect tracking `diffuse_onset` (high emotion, low simultaneous broadcast) equally would point away from broadcast mediation.

**Calibration.** Per §9.4: ≥ 80% power at α = 0.05 to detect a category-concentrated synthetic injection (effect present in one category, absent in others) at the §9.2-calibrated magnitude. Calibration failure triggers the §10 contingency.

**Reporting.** Per-category MMD² with bootstrap CIs; pairwise Δ_{i,j} and CIs; inter-rater κ and per-category event counts; the §6.9.3 verdict; faceted by depth L ∈ {4, 5, 6}.

#### 6.9.4 Timing/archive integrity (data-handling confound)

**Candidate mechanism.** High-attention events stress data-handling infrastructure (network congestion, packet loss, irregular trial delivery to the Princeton archive), producing artefacts in the recorded data that correlate with events but originate in the data pipeline, not RNG physics. Under this mechanism, data-handling-quality metrics differ systematically between event and baseline windows.

**XOR channel probed.** Channel (a) post-XOR data-handling — these effects act on the digital data stream after the RNG's XOR and bypass it entirely. This is the only §6.9 test targeting channel (a), and the sole trigger for Outcome 10.

**Observability limitation (locked acknowledgement).** The parsed archive is second-resolution (output schema §7); it carries no sub-second arrival-time field and no network-latency or server-load metadata. §6.9.4 therefore tests only the data-handling signals recoverable from the archive itself — missing-trial density, out-of-bound-trial density, and active-set churn — and makes no claim about sub-second timing jitter, which is unobservable here. (Sub-second trial-timing capture is a GCP-3.0 instrumentation item.)

**Auxiliary data.** None beyond the cleaned archive and its own integrity flags (`trial_sum` NaN pattern, `out_of_bound`, per-second active-egg set). No external data.

**Per-window feature.** For each window, a 3-vector:
1. **Missing-trial rate** — fraction of (roster-egg × second) cells in the window with null `trial_sum`, where the **roster** is every egg carrying rows in the cleaned archive for the window's span — whether or not it delivered a trial — and **not** the network-wide union across 1998–2015. `Window` carries this roster as a field distinct from its delivering-egg column axis. *(Amended 2026-09-01: read "(active-egg × second) cells", which is degenerate — if "active" meant "delivered a trial" the rate would be identically zero by construction — and left the roster unfixed. On a union roster a 2003 window carries dozens of never-installed eggs and this coordinate measures roster membership rather than data handling. Note that coordinate 3 normalises by the window-derived **mean active-egg count**, so the two coordinates deliberately use different denominators: coordinate 1 asks "what fraction of expected cells are missing" and needs a fixed expectation, coordinate 3 asks "how much did the online set churn" and needs the realised one.)* *(Amended 2026-09-02: the 2026-09-01 wording resolved the roster to "the window's own column axis", which is **not** the archive-present set — `build_window` keeps only eggs that delivered at least one trial, so an egg present all window with every `trial_sum` null left the axis entirely and numerator and denominator shrank together. Whole-egg outage therefore moved no coordinate: a perfect 10-egg window and one where 5 of 10 eggs delivered nothing both returned `[0, 0, 0]`, and 20% event-correlated whole-egg loss gave joint p = 1.0000. Whole-egg dropout is a more natural realisation of this test's own candidate mechanism than scattered cell loss, and this is the sole trigger for Outcome 10.)*
2. **Out-of-bound rate** — fraction of non-null trials in the window flagged `out_of_bound`.
3. **Active-set churn** — count of egg online↔offline transitions during the window (an egg's null→non-null or non-null→null boundary crossings), normalised by window length and mean active-egg count.

**Test statistic.** MMD (linear kernel primary, RBF robustness; B = 10,000 permutations) on the distribution of these 3-vectors between event and baseline windows, with per-metric univariate comparisons reported as a breakdown.

**Sharp null.** H₀: the joint MMD on the data-handling 3-vector is null (no event-vs-baseline difference in archive-integrity metrics).

**Decision rule.** Two-sided, per-test α = 0.05 (family-wise treatment via §7.7).
- **Consistent with data-handling artefact** — joint MMD rejects.
- **Not supported** — joint MMD null.
- The per-metric breakdown (which metric drives any rejection) is reported and informs §7.7 — e.g. elevated missing-trial rate during events points to congestion/dropout; elevated churn points to event-correlated egg dropout.

**Calibration.** Per §9.4: ≥ 80% power at α = 0.05 to detect a synthetic injection in which the headline signal is reproduced by an event-correlated perturbation of the data-handling metrics (missingness/churn) at a magnitude matching the §9.2-calibrated Phase 3 threshold, constructed by injecting event-correlated missingness into null data and confirming §6.9.4 detects it. The injection carries **two arms, both of which must clear the gate**: per-cell missingness, and **whole-egg outage** (an egg absent from the window's delivering set for its whole span). *(Amended 2026-09-02: the injector produced only the per-cell shape, which preserves every column, so the gate could have certified ≥ 80% power against a geometry the production seam discards — measured, p = 0.0010 on a 2% per-cell knockout against p = 1.0000 on a 20% whole-egg loss. A power claim resting on one arm does not discharge a coordinate whose denominator is a roster.)* Calibration failure triggers the §10 contingency.

**Reporting.** Joint MMD p-value and effect size; per-metric p-values and event-vs-baseline means; the §6.9.4 verdict; linear- and RBF-kernel results. The total count of out-of-bound trials in event vs baseline windows is reported separately as a rare-event diagnostic (rate ratio with Poisson CI), since this metric is near-zero in most windows and its clustering, if any, is itself informative. **A window-level bootstrap interval is reported alongside the Poisson one**, and where a count is zero the ratio uses the **Haldane–Anscombe correction** (½ added to each cell). *(Both added 2026-09-07. The Poisson CI's `√(1/k_e + 1/k_b)` is the log rate-ratio standard error for **independent** counts, and out-of-bound means |sum − 100| ≥ 45 — about 6.4σ for Binomial(200, ½) — so essentially every flag is a hardware fault, and faults persist across seconds. Measured with both arms drawn from one process so the true ratio is 1: coverage was 93.8% under independent flags and **27.7% under overdispersed ones**. The Poisson interval is kept because this clause names it; the window bootstrap is robust to within-window clustering by construction, and the **gap between the two intervals measures the dispersion** this same sentence calls informative. Separately, the ratio was gated on a non-zero baseline rate, so 450 flags entirely in the event arm and no flags anywhere reported an identical `None` — the strongest archive-corruption evidence this metric can carry colliding with the expected state of a rare-event baseline. Haldane–Anscombe makes both estimable and distinguishable.)*

#### 6.9.5 Day-of-week stratification (calendar-activity confound) — *exploratory*

**Candidate mechanism.** Aggregate human electrical and broadcast activity follows a weekly cycle (weekday/weekend). If the signal is activity-mediated, effect size may track this cycle.

**Status.** Exploratory; reported descriptively; does not gate any §7.4 outcome. Exploratory because (a) baselines are already day-of-week-matched (§6.x), so this does not probe an uncontrolled primary-analysis confound; (b) day-of-week is strongly correlated with event-category (§6.9.3) — weekend events skew broadcast-synchronous — so it cannot cleanly separate a calendar-activity effect from the event-type effect §6.9.3 already captures; (c) event-category is the more direct probe of the same broadcast/engagement axis. Corroborative only for Outcome 9.

**XOR channel probed.** Indirect (stratification), as §6.9.3.

**Auxiliary data.** Day-of-week derived deterministically from each event's UTC timestamp. No external data.

**Analysis.** Per-stratum effect size via the Test A statistic (§6.1) restricted to each stratum **on both arms** — the events in the stratum against *their own* §4.5-matched baselines, which travel with each event rather than being pooled across strata — with bootstrap CIs.

**Bootstrap convention (applies wherever this protocol or `proposal_v2.tex` reports a bootstrap
CI on an effect size — §6.9.1, §6.9.3, §6.9.5, and the §7.4 decision-rule interval when it is
built).** The interval is a percentile bootstrap over event rows resampled **with
replacement**, and each replicate is **bias-corrected** by subtracting `tr(Σ̂_X)/n`, the
event-arm covariance trace over the stratum size. A CI is reported only for strata with
**n ≥ 8**; smaller strata report the point estimate and are marked *underpowered — no CI*,
extending the existing n < 2 convention.

*(Amended 2026-09-07: the clause said only "with bootstrap CIs" and the implementation resampled
with replacement into `linear_mmd_squared`, which is the **unbiased** estimator — it removes the
i = i′ diagonal but not duplicated rows, so ties restore exactly the bias the estimator exists to
remove. The shift is `tr(Σ̂_X)/n`, confirmed to 4 significant figures across five configurations
and at production dimension. Measured on null data where the true per-stratum MMD² is zero, the
reported CI excluded zero **from above** in 27.7% / 16.0% / 7.0% of replicates at n = 4 / 8 / 20
against a nominal 2.5%, and the misses were **one-directional** — always toward asserting an
effect. Bias-correcting gives 10.0% / 2.0% / 2.0%, hence the n ≥ 8 floor. Resampling **both**
arms was measured and rejected: ties inflate the K_yy term as well as K_xx and both push MMD²
up, giving 20.7% / 12.7% / 7.0%. §6.9.1 and §6.9.3 are unbuilt and inherit this convention so the
battery does not acquire three different bootstraps.

**Why the convention is not scoped to §6.9.** `proposal_v2.tex` separates two §7.4 outcomes on
this exact quantity: "Clean null: p ≥ 0.20 **and** the effect-size 95% bootstrap CI contains
zero" against "Inconclusive (power/estimation tension): p ≥ 0.20 **and** the effect-size 95%
bootstrap CI *excludes* zero". An upward-biased interval moves cases from the first cell to the
second — i.e. **systematically away from declaring a null**, which is the direction that most
flatters the hypothesis. That interval is not yet implemented (`supervised/test_d.py`'s
`_decision_zone` returns `clean_null` for every p ≥ 0.20, with no CI consulted, so the
Inconclusive cell is currently unreachable), and this convention is written now so it is built
correctly rather than corrected later. Building it is a `supervised/` matter and is out of scope
here.)* *(Amended 2026-09-02: "restricted to each stratum" did not say which arm, and the implementation restricted events only, contrasting every stratum against the whole baseline pool. That makes this section's own premise (a) false — the weekend stratum was compared against a pool roughly five-sevenths weekday — and it discarded §4.5's per-event matching at the API boundary. Measured on a substrate with a weekday/weekend difference in both arms and no event effect at all, over 5 trials against a true contrast of zero: pooled −0.0158, stratified +0.0016.)* Stratification scheme (seven-way by weekday, or weekday/weekend binary) and any adjustment for event-category composition may be chosen during analysis and are reported; no pre-committed sharp null. The weekday/weekend contrast is the headline descriptive comparison.

**Reporting.** Per-stratum effect sizes with CIs; the weekday/weekend contrast; the event-category composition of each stratum (to expose the §6.9.3 confound); narrative interpretation. No verdict enters the §7.7 signature mapping.

#### 6.9.6 Observable-band spectral comparison (temporal-structure localisation) — *exploratory*

**Candidate mechanism.** Event-correlated coordinated activity (electrical, broadcast, behavioural) injects temporal structure into RNG output. If present, that structure has a frequency signature; its *localisation* in frequency — slow drift versus fast structure — constrains the mediating mechanism (e.g. concentration at slow grid-load timescales versus faster broadcast-related structure).

**Status.** Exploratory; reported descriptively; does not gate any §7.4 outcome. It provides frequency-localisation of any signal detected by Test A or the §6.9 primaries, as corroboration for Outcome 9. Exploratory because (i) its sharpest mechanism prediction — mains-frequency EMI — is unobservable in this archive (see below), and (ii) within the observable band its rejection condition largely re-detects Test A's temporal-structure signal in a different basis rather than testing an independent sharp hypothesis.

**Observability limitation (locked).** The recorded archive is one trial-sum per second; the Nyquist frequency is 0.5 Hz. Mains harmonics (50/60 Hz), ELF, and VLF lie above Nyquist and **cannot** be observed here; 50/60 Hz, being integer multiples of the 1 Hz sampling rate, alias to DC (a constant offset, not a detectable periodicity), and trial-timing jitter smears even that. Mains-frequency EMI therefore manifests as trial-sum variance inflation and within-egg autocorrelation, tested by §6.9.2 and Test A, **not** as an observable spectral peak. §6.9.6 examines only the observable 0–0.5 Hz band (periodicities 2–900 s within a 900 s window).

**XOR channel probed.** Channel (c) within-egg temporal structure, frequency-resolved.

**Auxiliary data.** None beyond the cleaned archive.

**Analysis.** For each window, compute the periodogram of each active egg's z-score series (the periodogram being the empirical power spectral density: variance decomposed by frequency, the area under it equalling the series variance), then average the periodograms across active eggs. Integrate power into observable sub-bands (provisionally **low** 0.0011–0.01 Hz / **mid** 0.01–0.1 Hz / **high** 0.1–0.5 Hz; the partition may be revised during analysis and is reported). Compare event-window and baseline-window band-power distributions, reported descriptively with bootstrap CIs and a per-band breakdown. No pre-committed sharp null; periodogram method (raw vs Welch-averaged) and band partition are reported.

**Reporting.** The reported per-band quantity is the **band share** — band power divided by the window's total non-DC power — with absolute band powers reported alongside. *(Amended 2026-09-02: absolute band power is proportional to each egg's within-window coverage, because the z-score series imputes missing cells to 0 and the imputed series carries less variance; measured ratios [0.802, 0.783, 0.802] at coverage 0.80 and [0.500, 0.493, 0.501] at 0.50. §4.5 matches coverage only to ±0.10, and at an imbalance of 0.08 — inside the allowance — all three band CIs excluded zero on identical physics. §4.5's tolerance is justified by the §5.1 network average holding each second's variance at ≈ 1, which this statistic does not use. A share is coverage-invariant to first order and answers this section's stated purpose — localisation — directly, which an absolute power does not.)* Mean event and baseline band-share spectra plotted together; per-band event-vs-baseline differences with CIs; narrative on frequency localisation (which band, if any, carries the difference, and the mechanism reading — low-band concentration suggesting slow grid-load-like structure, high-band suggesting faster structure). No verdict enters the §7.7 signature mapping.

#### 6.9.7 Local-time-at-egg (diurnal-activity confound) — *exploratory*

**Candidate mechanism.** Local human electrical and broadcast activity at each egg's location follows a diurnal cycle. During a global event (a fixed UTC moment), different eggs sit at different local solar times — some in daytime/evening (high local activity), some in night (low). If the signal is mediated by *local* activity, per-egg effect size should vary with local time-of-day at the egg.

**Status.** Exploratory; reported descriptively; does not gate any §7.4 outcome. Corroborative for Outcome 9 — it adds the diurnal axis to the spatial (§6.9.2) and event-type (§6.9.3) axes of the sociological-activity hypothesis. Exploratory because per-(egg, event) effect estimates are noisy, and local time is partially confounded with longitude-correlated network composition.

**Scope boundary (locked).** This test concerns *local diurnal activity at the egg*, not *propagation timing from an event origin*. The distinct question of whether per-egg effect timing is consistent with finite-speed propagation from an event source is a signal-shape question, treated by the §6.7 lagged-kernel supplementary and discussed in §7.8 — **not** here. §6.9.7 makes no use of event-origin location and no propagation-speed claim.

**XOR channels probed.** Channels (b)/(c) via local EMI, as §6.9.2.

**Auxiliary data.** Local solar time at each egg, computed deterministically from egg longitude (`egghosts_locked.csv`) and the event UTC timestamp. No external data. Local solar time varies within each egg across events (events occur at differing UTC times), so the diurnal effect is estimable from within-egg variation.

**Analysis.** Per-(egg, event) effect statistic — the egg's ⟨z²⟩ event-vs-baseline difference (as §6.9.2) — modelled against local solar time-of-day at the egg (binned day / evening / night, or a circular covariate), with egg and event random intercepts to absorb per-egg and per-event baselines. Reported descriptively with CIs; binning/covariate specification flexible and reported.

**Reporting.** Effect size versus local time-of-day (binned contrast or circular fit); the day-vs-night contrast; narrative interpretation, including a note on the longitude/composition confound. No verdict enters the §7.7 signature mapping.

#### 6.9.8 Distance-decay from event origin (local-response concentration) — *exploratory*

**Candidate mechanism.** Human collective response may concentrate geographically near an event's location (people nearer a sudden localised event respond more intensely), producing locally-concentrated coordinated electrical activity. Under this mechanism, per-egg effect size decays with distance from the event's geographic origin.

**Status.** Exploratory; descriptive; does not gate any §7.4 outcome. Limited because: (a) it requires a well-defined point origin, available only for a subset of events (sudden localised events) — diffuse/global events (meditations, New Year, broad geopolitical) have no single origin and are excluded; (b) origin coding is not locked (exploratory); (c) per-(egg, event) estimates are noisy. **It does not discriminate consciousness from non-consciousness:** a decay pattern is consistent with local-response EM *and* with a spatially-decaying consciousness field. The informative direction is the null — no decay argues against local-response concentration.

**Relation to §7.8 and GCP 3.0.** The spatial structure this probes — localised versus network-wide coupling — is signal-shape assumption B1 in §7.8; distance-decay is the archive's only handle on it, and a successor instrument's multi-altitude/multi-depth spatial-decay measurement (Appendix B) is the principled version.

**XOR channels probed.** Channels (b)/(c) via local EMI, as §6.9.2.

**Auxiliary data.** Event geographic origin (lat/lon) for point-origin events, coded descriptively from the registry (not locked); egg coordinates from `egghosts_locked.csv`. Great-circle egg-to-origin distance computed deterministically from the coded origin.

**Analysis.** For point-origin events, the per-(egg, event) ⟨z²⟩ event-vs-baseline difference modelled against egg-to-origin great-circle distance (log or linear, reported), with egg and event random intercepts. Descriptive, with CIs; specification flexible.

**Reporting.** Effect size versus distance-from-origin (binned or fitted); the near-vs-far contrast; the number of point-origin events used and their origin coding; narrative including the non-discrimination caveat and the §7.8 cross-reference. No verdict enters the §7.7 signature mapping.

#### 6.9.9 Mask-family-resolved pairwise structure (Outcome-8 instrumental route) — *primary; Outcome-8-scoped*

**Candidate mechanism.** A slow shared common-mode environmental modulation, re-expressed as **sign-balanced pairwise correlation** through the fixed relative mask phases of deterministic-periodic-mask eggs (PEAR 1010, Orion 01) — aggregate-invisible, Outcome-8-shaped, but **instrumental** (§6.9 preamble note, 2026-07-08). This is the alternative-mechanism coordinate for a base Outcome 8, which the aggregate-stratifying §6.9.1–§6.9.4 battery cannot see.

**Scope.** Engaged **only when the base outcome is Outcome 8** (network-path null ∧ Phase-5 reject). For aggregate-visible base outcomes (1/4/6/12) it is not evaluated; the §6.9.1–4 battery applies there.

**XOR channels probed.** (b) mask-source-dependence and (d) post-XOR inter-egg correlation, mask-family-resolved.

**Auxiliary data.** Per-egg device family from `configs/device_family_mapping.yaml` over `egghosts_locked.csv` (§6.9.1) — already in-hand, giving the family partition. The sign/phase-consistency sub-test additionally requires a per-egg **mask-phase offset**, which the 1 Hz archive does not carry; it is gated on mask-phase metadata (a device-registry item; a provisional literature-derived mapping is noted as possible, else a GCP-3.0 target). Provenance per §11.

**Test statistic.** Partition active-egg pairs into {deterministic-same-family, deterministic-cross-family (PEAR–Orion), any-Mindsong}. Test whether the M_b off-diagonal (i) **magnitude** is ordered deterministic ≫ any-Mindsong and (ii) **sign-coherence** among deterministic pairs matches the relative-mask-phase prediction (sign sᵢsⱼ). The magnitude/family-ordering sub-test uses the in-hand family map; the sign/phase-consistency sub-test is mask-phase-gated.

**Sharp null.** H₀: M_b off-diagonal magnitude and sign-coherence are independent of the mask-family partition.

**Decision rule (two-tier — magnitude alone is necessary-not-sufficient).** Two-sided, per-test α = 0.05 (family-wise treatment via §7.7).
- **Mask-phase mechanism confirmed (magnitude ∧ sign)** — deterministic-family pairs carry significantly larger off-diagonal magnitude than any-Mindsong pairs **AND** the deterministic pairs' signs match the relative-mask-phase prediction (sᵢsⱼ). Only this conjunction uniquely fingerprints the mask-phase route → the Outcome-8 signal is **battery-attributed** to the deterministic-mask route per §7.7.
- **Device-family difference detected (magnitude only)** — a significant magnitude ordering *without* confirmed phase-consistent signs (the sign sub-test is gated for want of mask-phase metadata, or it runs and the signs are not phase-consistent). This is **necessary but not sufficient**: a larger deterministic-family off-diagonal is equally consistent with any way PEAR/Orion devices differ from Mindsong (manufacturer, era, siting, firmware). Conservative disposition — base Outcome 8 routes **away from "genuinely novel" to §7.5 with the caveat** that a device-family instrumental effect is present but the specific mask-phase mechanism is unconfirmed.
- **Not supported** — no mask-family magnitude ordering → the instrumental mask-phase route is not supported; **base Outcome 8 stands** as a battery-survivor (genuinely novel).

**Calibration (§9.4-style; a synthetic *power validation*, runnable now).** The coordinate must separate generator (v) with a **family-structured** sign assignment (sᵢsⱼ set by a synthetic family/phase map — the instrumental simulation) from generator (v) with **random** signs (the genuine-anomaly simulation) at **≥ 80% power** within the **measured Phase-5 (v)-detection window** (2026-06-24). This is a *calibration* on the synthetic map — it establishes the coordinate's separation power and produces **no real-data verdict**; the real verdicts are staged on `egghosts_locked.csv` (magnitude) and mask-phase metadata (sign), per the Auxiliary-data and Decision-rule sections. A power shortfall is a §10 contingency (demotion of §6.9.9 to exploratory; a base Outcome 8 then routes to §7.5 per §7.7 scope).

**Reporting.** Per-family-class off-diagonal magnitude and sign-coherence with CIs; the family-ordering and (where run) phase-consistency verdicts; the §6.9.9 verdict; the synthetic family-vs-random-sign separation figure.

---

## 7. Inference Criteria

### 7.1 Decision zones for individual tests

For each individual test, the result is classified into one of four zones:

| Zone | Definition |
|------|------------|
| **Clean rejection** | p < 0.005 **and** effect size exceeds the synthetic-injection threshold calibrated per §9.2 |
| **Marginal** | 0.005 ≤ p < 0.05, **or** p < 0.005 with effect size below the calibrated threshold |
| **Indeterminate** | 0.05 ≤ p < 0.20 |
| **Clean null** | p ≥ 0.20 **and** effect-size 95% bootstrap CI contains zero |
| **Inconclusive (power/estimation tension)** | p ≥ 0.20 **and** effect-size 95% bootstrap CI **excludes** zero |

The last row is the reconciliation cell: a weak permutation p (from the permutation null) alongside an effect-size CI excluding zero (from the event-bootstrap) is a genuine power/estimation tension. It is reported **descriptively** and, for the §7.2 combination, is treated as **indeterminate** (it is neither a clean null nor a rejection), carrying the tension flag through. (This is a combination-*treatment* rule, not a reclassification of the p-value: the gap cell lives in the p ≥ 0.20 band but is treated as indeterminate for §7.2 precisely because it is neither a clean null nor a rejection.)

### 7.2 Combination rules across Phase 3 tests

**Per-test zone mapping.** The combined verdict is a function of three zoned tests {A, B, C} and one binary gate (Test D). Test E was removed (2026-06-01); the retired "≥ 3 of {A, B, C, D, E} in clean rejection" rule is superseded by the exhaustive table below (C and D were uncountable as written — C had no p or effect floor, D is a robustness curve, not a rejection).

| Test | Zone p-input | Effect measure | Zoning |
|---|---|---|---|
| **A** (§6.1) | headline permutation p (L = 5, T = 900 s, linear) | §9.2 threshold on MMD²_{≤5} | §7.1 four zones (unchanged) |
| **B** (§6.2) | max-statistic (Westfall–Young) permutation p across levels | §9.2 threshold on **total** MMD²_{≤L} (≡ Test A's statistic — test-pinned) | §7.1 four zones; level shares are interpretive (§7.6), not zone input |
| **C** (§6.3) | label-permutation p on the nested-CV AUC (B = 10,000) | **AUC floor = AUC at the §9.2 80%-power injection** (derived in the §9.2 run; value anchor-gated — from the §9 re-run under the 2026-07-11 §5.1 construction amendment, the 2026-07-10 failure's resolution) | §7.1 four zones on AUC |
| **D** (§6.4) | — | — | **binary robust / fragile** (not a zone); gates routing |

Phase 5's joint-RBF test is likewise zoned — its joint-RBF permutation p (§6.7) with an ES floor from a §9.2-analogue Phase-5 calibration (the joint-RBF MMD² at 80% power against the §9.2 anchor injection; value anchor-gated — **provisional pre-lock value 2.82×10⁻³ from the 2026-07-13 re-run**, §6.7) — but that zone feeds the §7.4 outcome routing (Outcomes 1/6/8), **not** this Phase-3 {A, B, C, D} combination.

**Combined verdict (two-step).** From (A, B, C) zones compute a base verdict; then apply the Test-D gate. Principles: Test A is required for any rejection verdict (it is the primary); B and C corroborate; a strong rejection requires A clean **and** at least one of B/C clean **and** D robust; **D fragile caps any rejection at Outcome 3 (fragile signal)**.

Let the B×C corroboration class be **P** (≥ 1 of B, C in clean rejection), **Q** (no clean rejection but ≥ 1 in marginal), or **Z** (both in indeterminate or clean null; the §7.1 gap cell counts as indeterminate here — a treatment rule despite its p ≥ 0.20 location, since it is neither clean null nor rejection). The full (A-zone × B×C-class × D) space — 4 × 4 × 4 × 2 = 128 cells — maps as:

| A zone | B×C class | Test D | Combined verdict | (# of the 128 cells) |
|---|---|---|---|---|
| Clean rejection | P (≥1 clean) | robust | **Strong rejection** | 7 |
| Clean rejection | P (≥1 clean) | fragile | **Fragile signal** (D-capped → Outcome 3) | 7 |
| Clean rejection | Q (≥1 marginal) | robust | **Suggestive confirmation** | 5 |
| Clean rejection | Q (≥1 marginal) | fragile | **Fragile signal** | 5 |
| Clean rejection | Z (weak/null) | robust | **Suggestive confirmation** | 4 |
| Clean rejection | Z (weak/null) | fragile | **Fragile signal** | 4 |
| Marginal | P (≥1 clean) | robust | **Suggestive confirmation** | 7 |
| Marginal | P (≥1 clean) | fragile | **Fragile signal** | 7 |
| Marginal | Q (≥1 marginal) | robust or fragile | **Inconclusive** | 10 |
| Marginal | Z (weak/null) | robust or fragile | **Inconclusive** | 8 |
| Indeterminate | any | robust or fragile | **Inconclusive** | 32 |
| Clean null | P or Q (≥1 in R/M) | robust or fragile | **Inconclusive** | 24 |
| Clean null | Z (both indet./null) | robust or fragile | **Suggestive null** | 8 |

(Cell counts sum to 128: A-clean-rejection 32, A-marginal 32, A-indeterminate 32, A-clean-null 32. The Test-D gate is load-bearing only where a rejection exists — A clean, or A marginal with class P — and is reported but non-gating elsewhere.) The combined verdict feeds §7.4 outcome routing and the §7.3 replication rule; **Fragile signal** routes to Outcome 3, **Suggestive null** toward Outcome 2/11, **Inconclusive** to Outcome 11 / §7.5, and **Strong rejection / Suggestive confirmation** into the Phase-3-rejection base outcomes {1, 4, 6, 8, 12}, which the §7.7 base-outcome assembly then resolves with Phase 4 (Outcome 5, the O1 enrichment conjunct) and Phase 5 (the 1/6/8 split), the §6.8.6 gate, and the §6.9 battery.

**Why a lone clean Test A is corroboration-eligible.** Because Test B's total MMD²_{≤L} *is* Test A's statistic (the test-pinned identity above), Test B cannot **contradict** Test A — it can only fail to **localize** the same rejection across levels. A clean Test A with a weak Test B therefore reads as "rejection present, level-localization inconclusive," not as an internal conflict; this is why a clean, window-robust (Test D) Test A with weak B and C is **Suggestive confirmation** rather than Inconclusive. Test C is an *independent* classifier and can genuinely diverge, so a clean C strengthens toward Strong rejection while a null C merely withholds that corroboration.

Inconclusive results are reported as such; no claim in either direction is made.

### 7.3 Replication-set rule

If the main analysis reaches **strong rejection**, the replication set must show at least **suggestive confirmation** for strong rejection to stand as the final conclusion. Otherwise the conclusion is downgraded to suggestive confirmation. If the main analysis reaches suggestive confirmation, the replication set is reported alongside but does not upgrade the claim. For a main result of **suggestive null** or **inconclusive** (§7.2), the headline tests are likewise re-run on the replication set and reported alongside: the null/inconclusive conclusion (e.g. Outcome 2's full null, Outcome 11's insufficient resolution) stands as final only if the replication set does not itself reach suggestive confirmation, and a replication rejection reopens the result under §7.5.

If the main analysis reaches **fragile signal**, the conclusion stands as fragile signal. The replication set is re-run and reported alongside but **cannot upgrade** it, consistent with this rule's asymmetry; a replication set that itself reaches only fragile signal or weaker is reported without further downgrade, and a replication set reaching **clean null** on the headline tests is reported as a disconfirming companion, with the conclusion still stated as fragile signal (Outcome 3) rather than reclassified. (Amendment 2026-07-29, closing a gap: §7.2's exhaustive table produces *fragile signal* in 23 of its 128 cells and this rule previously enumerated only the other four verdicts. Test-D fragility is a property of the **main** analysis's window-robustness, which the replication set does not bear on — hence report, do not reclassify.)

### 7.4 Named outcomes

The following are the recognised outcomes (per proposal §7.2, as extended in this draft). The primary tests must place the result in **exactly one** named outcome for it to be reported as such; otherwise §7.5 applies. **Precedence (2026-07-08):** where a joint pattern satisfies more than one named outcome as written, the outcome with the more specific — **strictly larger** — satisfied conjunct set takes precedence; §7.5 applies only where no such precedence resolves the overlap (the satisfied conjunct sets are incomparable). This outcome-level precedence is distinct from the §7.7 attribution-rule precedence-ordering. **Normative status (2026-07-08):** where this §7.4 (with the precedence rule) and the proposal_v2.tex §8 decision tree differ in outcome routing, **§7.4 governs** — the pre-registration is the binding tightening of the proposal; a visible erratum remark is added to the proposal, whose science is unchanged. Modifiers from §6.9 (alternative-mechanism battery, per the §7.7 interpretation rules) and from within-phase sub-tests apply on top of the truth-table-cell outcomes per §7.7.

1. **Strong confirmation** — network-path rejection + **level-2 (variance) contribution dominant** + window-robust (Test D) + Phase 4 enrichment significant + Phase 5 confirms the level-2 elevation is genuine inter-egg correlation (pairwise-matrix structure) rather than individual-variance inflation. The GCP network-variance effect is reproduced as signature geometry *and* localised as relational. *Direction disclosure (amendment 2026-07-19):* an Outcome-1 call additionally reports the signed aggregate-shift statistic and its one-sided permutation p-values (the Outcome-8 direction-of-shift note below); a **deficit-direction** Test-A rejection is not claimed as confirmation of the (ii)-shaped effect.
2. **Full null** — all tests clean null; original Stouffer Z = 7.31 nonetheless reproduced on the same cleaned data. *Scope (2026-07-10):* per the §6.8.7 model-dependence disclosure and §7.8-A4, a full null is evidence against **window-concentrated** effects at the GCP-scale bracket; it is uninformative against the uniform-field reading (ξ₀ spread over the hours-long registered periods), whose set-level budget in the §5.3 windows is below detection.
3. **Fragile signal** — supervised marginal/rejection that fails Test D window robustness or fails Phase 4 enrichment.
4. **Localised to correlation, not mean** — the network-path effect localises to the **level-2 correlation share** with level 1 ≈ 0 (per §7.6): the effect is in the network variance (inter-egg correlation), not a directional mean shift, consistent with Bancel–Nelson (2008). Per §7.7 this is *not* a refutation of XOR but a consequence of it — because XOR cancels the common-mode route at level 2, a real level-2 effect must arise from a post-XOR or non-common-mode mechanism — which Phase 5 then resolves into pairwise structure. Bidirectional-signal alternative discussed in §7.8. **Outcome 4 applies only when the fuller Outcome-1 pattern does not; a result satisfying both as written is reported as Outcome 1** (Outcome 1's satisfied conjunct set strictly contains it — §7.4 precedence).
5. **Event-independent anomaly structure** — Phase 4 identifies anomalous periods that do not enrich for events. Real RNG-network non-stationarity from instrumental causes; significant for hardware research, null for the GCP hypothesis.
6. **Aggregate deviation without coordination** — the network-path test rejects (level-2 variance elevated) and **survives the Phase 6 genuineness gate (§6.8.6 — no pre-named ≤10% subset removal drops the effect below the §9.2 floor; event-tracking, robust)**, yet the Phase 5 pairwise tests are null: the variance rise is carried by inflation of *individual-egg* variances, not inter-egg correlation. Real, but not the relational effect Bancel–Nelson (2008) identified — the eggs are individually anomalous, not jointly coordinated. A statement about *structure*, not cause; a mundane origin, if any, is adjudicated by the §6.9 battery. Distinct from the window-composition confound of Outcome 7. (A Phase 5 null is itself subject to the §7.8 simultaneity assumption.)
7. **Apparent signal traced to instrumental confounds** — the network-path test rejects and survives Test D, but the **Phase-6 genuineness gate (§6.8.6) triggers**: some pre-named ≤10% subset of the evidence (a single egg, a single calendar year, or the top leverage-decile of windows within an instrumentally-flagged tertile), when removed, drops the Test-A effect size below the §9.2 clean-rejection threshold — the rejection dissolves before its structure is at issue. Routed by §7.7 (the gate runs before the battery, regardless of primary-test outcomes). A distinct, complementary route to Outcome 7 — a gate-*survivor* whose effect §6.9.1 shows concentrated in a device family — is the §7.7 rule-3 instrumental attribution.
8. **Structured correlation invisible to the aggregate** — the network-path test is **in the null zone (§7.1)** — the scalar network variance shows little — yet Phase 5 rejects: the **per-second cross-egg correlation matrix M_b** (§6.7) reveals inter-egg correlation that cancels in the scalar aggregate (e.g. sign-balanced or spatially-structured coupling, where some egg pairs correlate positively and others negatively, summing to little net network variance). This is precisely what the GCP's own network-variance statistic is built to miss, detectable only because Phase 5 examines the full pairwise matrix rather than the aggregate. *(Object erratum, 2026-08-16: this clause read "the pairwise signature-kernel matrix" — the object §6.7 retired by the 2026-06-24 amendment, whose spectrum is pegged by the shared time-augmentation and drift channels (λ_max ≈ N, PR ≈ 1 for every window) and which therefore cannot see the spectral structure Outcome 8 is defined by. §6.7 is the test specification and governs; this section's prose had not been updated with it. No protocol change — the two sections are brought into agreement, and the §6.8(v) positive-detection control below was already stated on M_b.)* A finding here is **genuinely novel — structure beyond what Bancel–Nelson (2008) identified** — not a confirmation of the existing result. The §6.7 exploratory level decomposition characterises its order; interpretation depends on the §7.8 simultaneity assumption. **Detection-margin caveat (2026-07-13):** a *true aggregate-visible* effect (generator (ii)) sitting in the narrow sub-ρ_w transition band — where set-level Test A is still climbing while Phase 5 has already saturated — can present as this pattern, because the scalar aggregate genuinely is below detection there while the pairwise matrix is not; this is expected margin behaviour, not spurious novelty. Above the margin the routing to Outcome 1 is restored (§9-calibration measured 95/100 true-(ii) runs at ρ_w routing to a joint Test-A ∧ Phase-5 rejection; `docs/phase6_diagnostics.md` 2026-07-12/13). An Outcome-8 call near the §9.2 clean-rejection boundary is therefore reported with the effect-size proximity to ρ\* noted, distinguishing genuine aggregate-invisible structure from a marginally-powered aggregate-visible effect.

   *Positive-detection control and the discrimination (amendment 2026-06-24, characterisation corrected 2026-06-25).* Outcome 8's positive-detection control is the §6.8 generator (v) (sign-balanced inter-egg correlation): correlation that cancels in the scalar aggregate but which Phase 5 (on M_b) detects. On M_b, (ii) (all-positive) and (v) (sign-balanced) have *identical* spectra (same λ_max = 1 + (N−1)ρ, same participation ratio — measured 4.13 vs 4.17 at N = 32) but **opposite-signed off-diagonal means** (+ρ for (ii), −ρ/(N−1) for (v) — measured +0.099 vs −0.003); **all three summaries detect (v)** (measured p = 0.002 across N = 8–48). The dominant correlation modes differ in orientation: for (ii) the all-ones aggregation direction **1**, for (v) the sign pattern **s** with Σ sᵢ = 0, i.e. **s** ⊥ **1**. That orthogonality is why the **aggregate (Test A)** — a projection onto **1** — captures (ii)'s factor variance (rejects → Outcome 1) but *none* of (v)'s (null → Outcome 8). Outcome 8 is therefore the conjunction **network-null ∧ Phase-5-reject**: the aggregate-null pole is its *defining* feature — structure the GCP's own network-variance statistic (a projection onto **1**) is built to miss — so the aggregate test cannot be dropped. The spectral identity (ii)≡(v) **forecloses** the spectral route to the 1-vs-8 split — the spectrum *cannot* distinguish them, the two values are equal — so the distinction necessarily lives in the opposite off-diagonal sign and the aggregate verdict.

   *Set-scale verdict-level measurement (2026-07-18) and the direction-of-shift disclosure (amendment 2026-07-19).* The control re-pointed at the **live set-level verdicts** at the selected c (B = 10,000; `docs/phase6_diagnostics.md` 2026-07-18) measured: at the §6.8.7 bracket true-(v) is invisible to the *entire* battery (routing 0/3/3/94 at ρ_w — at GCP scale the 1-vs-8 discrimination is "detected-as-1 vs not detected at all"); Phase-5's set-scale (v)-crossing is 3.82×10⁻³, ≈ 13× the (ii) crossing (set-scale (ii)-detection is off-diagonal-carried; (v)'s off-diagonal is (N−1)× weaker, so (v) waits for the MP-noise-gated spectral pair); and the aggregate **deflation** (variance (1−ρ), the deficit direction) lifts Test A past the locked 0.10 visibility bar at 1.93×10⁻³ — *below* the detection pole — so **the clean network-null ∧ Phase-5-reject window is absent at set scale** (the 2026-06-24 amendment's pre-committed reported-finding branch, not a calibration failure). The O8 *pattern* peaks near 9ρ_w (79/100, with 21/100 routing to both); from ≈ 27ρ_w true-(v) routes 93–100% to **both**. **Binding consequences:** (i) an Outcome-8 call is confined to a narrow, impure band and is reported with that scope; (ii) a *both* routing does not by itself exclude sign-balanced structure — the sign-blind MMD fires on the deficit; therefore (iii) **whenever the set-level Test A rejects, the signed aggregate-shift statistic is reported alongside the verdict**: S = (mean event-window − mean baseline-window) per-window network variance (mean_t z_net(t)² — the netvar image recovered as the §5.1 level-2 diagonal; the already-retained §5.1 descriptive echo), with its two one-sided permutation p-values from the same B = 10,000 stream. A **deficit-direction** rejection (S < 0, one-sided p < α) is *not* claimed as confirmation of the (ii)-shaped effect and is discussed under the Outcome-8 family (cancellation-structured correlation); an excess direction is consistent with Outcomes 1/6/7 as routed; neither one-sided test small → direction **indeterminate**, reported as such. A reporting-and-interpretation obligation only — the outcome stamp remains as the sign-blind rules produce it (the sign-aware routing variant is recorded, considered-and-deferred, in the 2026-07-19 amendment entry).
9. **Apparent signal explained by sociological-electromagnetic coupling** — Phase 3 and/or Phase 5 reject + the §6.9 battery signature matches the electromagnetic-coupling mechanism (joint rejection of §6.9.2 population-density and §6.9.3 event-category, per the §7.7 signature matrix; the §6.9.6 observable-band spectral analysis provides exploratory corroboration). The signal is statistically real but consistent with event-correlated coordinated electrical activity coupling into RNG hardware through known physical channels.
10. **Apparent signal explained by archive-handling artefact** — Phase 3 and/or Phase 5 reject + §6.9.4 timing/archive-integrity rejects in isolation (other §6.9 tests null). The signal is in the data-handling layer (per-second timing quality, active-set churn during event windows) rather than in RNG physics.
11. **Insufficient resolution** — all primary tests in marginal or indeterminate zones (per §7.1); no combination rule in §7.2 is satisfied; replication-set behaviour is similarly inconclusive. The protocol's tests do not have enough resolution to distinguish signal from null at the available sample size and effect magnitude. Reported as such, with no claim in either direction.

12. **Directional shift surviving XOR** — the network-path test rejects, the rejection survives both Phase 6 and Test D, and Test B finds the **sign-breaking (odd) share ≥ 0.5** — the majority of the detected difference carried by coordinates that flip sign when the network path is negated (per §7.6; amendment 2026-09-18, replacing a level-5-share cut that a GCP-scale directional effect could not reach). Per §7.7 this cannot be the common-mode field-consciousness model — XOR cancels that route — so a surviving directional shift would indicate a post-XOR or non-common-mode directional mechanism. Not predicted by any existing model and reported as a standalone anomaly, not a confirmation of the field hypothesis; the top-level counterpart to the level-2 localisation of Outcome 4.

13. **Label-free enrichment without supervised rejection (added 2026-08-16)** — the Phase 4 anomaly ranking meets the §6.6 enrichment criterion (block-bootstrap p < 0.01 **and** precision-at-k ≥ 10× base rate at k = 500) while the Phase-3 network-path test is in the **null or indeterminate zone** (§7.1). *Pre-committed reading:* the two arms are not testing the same thing, and the most parsimonious explanation of a disagreement in this direction is the difference in their comparison sets. Phase 4 ranks windows across the whole archive with **no matching**; Phase 3 compares event windows against baselines matched on time-of-day, day-of-week, active-egg count and seasonal period (§4.5). An enrichment visible without matching but absent under it is therefore most plausibly carried by **archive structure the matching removes** — diurnal, weekly, roster-composition or seasonal — rather than by an event-linked response. *Diagnostic, pre-committed:* re-run the enrichment against the **time-of-day-preserving** block bootstrap (§6.6 / the §6.8.5 diurnality diagnostic). If the enrichment does **not** survive it, the outcome is reported as archive-structure-driven and is not an event-linked finding. If it **does** survive, the matched-vs-unmatched disagreement is not explained by the matched covariates: the result is escalated to a **reported anomaly** with the disagreement stated explicitly and the §6.9 battery applied as for any other rejection leaf, and the §7.8-D4 goal-oriented caveat applies as it does to Outcome 1. *Why this is named rather than left to §7.5:* the proposal argues (Phase 4) that a label-free positive "would be substantially stronger than the GCP's existing evidence". Before this outcome existed, that pattern occurring **alone** had no named home and routed to §7.5 as post-hoc exploratory discussion, while the label-*using* positive (Outcome 1) carried a pre-committed interpretation — inverting the evidential hierarchy the design itself asserts. Naming it removes the asymmetry without granting the pattern more than the diagnostic supports.

**Limits of enumeration.** The thirteen named outcomes represent the joint result patterns identified during protocol development as corresponding to recognisable scientific stories — patterns warranting pre-committed interpretation, per the §7.1 non-exhaustiveness philosophy of the proposal. The enumeration is bounded by the protocol authors' analysis at the time of drafting; further patterns warranting naming may exist but were not identified. Patterns falling outside the named list are handled by §7.5. Mechanism-attribution outcomes (7, 9, 10) assert that the signal is *consistent with* the named mechanism via the §7.7 framework; none asserts the mechanism is the unique explanation, as the joint hypothesis space is not fully discriminated by the available auxiliary data.

### 7.5 Mixed and unanticipated patterns

The named outcomes do not exhaust the possible joint result patterns. Per proposal §7.1:

- Joint patterns falling cleanly into one named outcome are reported under that interpretation.
- Joint patterns falling between or mixing named outcomes are reported as **"mixed patterns"** with explicit post-hoc discussion clearly labelled as such. No fitting of mixed results into the nearest named outcome.
- Joint patterns not anticipated by any named outcome are reported as **"unanticipated patterns"** with full description and exploratory interpretation explicitly labelled.

The distinction between primary (pre-registered) decisions and interpretive (post-hoc) discussion is maintained throughout the final paper.

### 7.6 Level-decomposition interpretation rule (conditional on rejection)

If Test A rejects, the level-decomposition (Test B) localises the mechanism. A correlational (inter-egg) effect has **level-1 share ≈ 0** at any size. A coherent directional (mean-shift) effect has level-1 share ≈ 0 **only when it is enormous**: the sub-path lead-lag embedding moves a *steep ramp*'s signature energy to the top levels, but a faint tilt stays in the linear regime, where at the locked c = 0.5 its energy sits at levels 1 and 3 (measured: [0.43, 0.11, 0.35, 0.05, 0.07] at the GCP scale, against [0.00, 0.00, 0.01, 0.13, 0.86] at 1σ per egg; `docs/phase6_diagnostics.md` 2026-09-17). *(That size-dependence was not visible when this rule was re-based on 2026-07-14, whose two directional cells were 0.5σ and 1.0σ per egg — 82σ and 164σ per 900-s window. The correction is the 2026-09-18 amendment below.)* The mechanisms separate as follows:

- **Level-2 share dominant** (generator (ii), inter-egg correlation — measured level-2 ≈ 0.46–0.47 at the locked c, level-5 ≈ 0.04–0.05) → the effect is in the network variance / inter-egg-correlation locus (Bancel–Nelson 2008), the physically expected post-XOR structure; Phase 5 then resolves it into pairwise form. The **Outcome 4 / Outcome 1** locus.
- **Sign-breaking share ≥ 0.5** (the *odd share*: the part of the observed MMD² carried by the signature coordinates that flip sign when the network z-series is negated) → a surviving directional shift. Because XOR cancels the common-mode field route (§7.7), this is *not* the field-consciousness mean-shift model but a surprising post-XOR or non-common-mode directional effect (Outcome 12), flagged as such. **This replaces the level-5-share cut (amendment 2026-09-18), which a directional effect at GCP scale could not reach.**
- **Neither dominant** → reported as "total MMD elevated, no single mechanism localised"; no mechanistic claim. **A profile both regions claim reads *neither* (amendment 2026-09-18):** the two regions now read different quantities and so are no longer disjoint by construction, and abstaining is the only reading that puts no single-mechanism label on a profile that singles out neither. It can only remove a correlational label, never add one.

**The cuts are §9-calibrated (anchor-gated), not fixed (amendment 2026-07-14, superseding the 2026-07-07 level-1 rule).** The level-2-share and level-5-share thresholds are set on the tuning set against the generator-(ii) and generator-(i) injections at the calibrated c (alongside the §9.1/§9.2 selection) — the same injections that produced the F2 separation. Re-derived from the 2026-08-24 origin-restart re-run (`docs/phase6_diagnostics.md`), at c = 0.5: **correlation region** level-2 ≳ 0.25 ∧ level-5 ≲ 0.15; **directional region** level-5 ≳ 0.45 ∧ level-2 ≲ 0.10 — two non-overlapping regions. *(The directional half of this sentence is historical: the 2026-09-18 amendment replaced that region with the odd-share rule above. The correlation region is unchanged, and the two regions are now kept apart by the "both → neither" rule rather than by construction.)* *Why these moved:* the pre-amendment cuts (level-2 ≳ 0.15 ∧ level-5 ≲ 0.05; level-5 ≳ 0.35 ∧ level-2 ≲ 0.10) no longer had margin — under the origin-restart construction the correlational level-5 share is 0.043–0.050, sitting **on** the old ≲ 0.05 edge, so the correlation branch would have been decided by noise. The measured separation is wide (correlational L2 0.463–0.473 / L5 0.043–0.050; directional L2 0.001–0.019 / L5 0.594–0.856), so the new cuts restore ≈ 3× headroom on the correlation side and ≈ 1.3× on the directional side. **Precision caveat:** the correlational arm rests on 200 replicates at B = 10,000 (the §9.2 threshold stage), the directional arm on 15 (`study1_level_share_directional.py`). **Re-measured at §9 replicate scale (200) on 2026-08-25 — the cut is unchanged:** directional L2 0.019 / 0.001 and L5 0.594 / 0.856, reproducing the ranges above exactly and clearing level-5 ≳ 0.45 ∧ level-2 ≲ 0.10 with margin. The re-run was forced by a seeding defect, not by the replicate count: the harness derived its seeds from `hash(label)`, which Python salts per process, so `--seed` did not determine the draws (amendment 2026-08-25; `docs/phase6_diagnostics.md`). The cut survived because the directional cells have near-zero replicate spread (L5 IQR [0.594, 0.595]) and so were never seed-sensitive — which the harness could not have told us either way. **One item was left open here, and is now closed.** §7.6's correlational numbers come from the §9.2 threshold stage — a different harness, whose exposure to the same all-zero-share degeneracy was unmeasured, and which mattered because that degeneracy reached **36% of replicates** at the weak contrast cell of the directional harness. Two measurements closed it. The §9.2 stage does carry the same degeneracy — independently reimplemented in `controls.runners.event_set_calibration._median_shares` — but at its own operating point the rate is **1%**, and dropping the degenerates moves the medians only in the fourth decimal, so no recorded number changes (`docs/phase6_diagnostics.md` 2026-08-25, second entry). And on the directional harness at the **production 450/4,500 window geometry** the rate is **0/200, in all four cells and both c columns** (`docs/phase6_diagnostics.md` 2026-08-26, Atlas job 991982). That 36% is therefore a property of the 80/80 *contrast* geometry rather than of the construction: 36% (80/80, ρ_w) → 1% (450/4,500, ρ\*) → 0% (450/4,500, ρ_w). That run also tightens the directional discharge from spread to worst case — the weakest directional cell's level-5 **minimum** over 200 replicates is 0.5931, a 1.32× margin on the ≳ 0.45 cut held by the worst replicate, not the median. **Two disclosures from it.** *First*, the correlational level-5 **maximum** is 0.1614 (0.1919 in a second, independent sample of 400), so a small minority of replicates cross the correlation branch's own ≲ 0.15 conjunct; such a replicate fails the correlation branch on that conjunct alone, whatever its level-2, and cannot instead satisfy the directional branch, which needs level-5 ≳ 0.45. It therefore falls to the "neither dominant" branch above: an abstention, not a directional misread, and the two regions stay disjoint. **The conjunct was diagnosed and then deliberately retained (2026-09-01; Atlas job 994645, n = 400 at production geometry; `docs/phase6_diagnostics.md`, and the decision entry in `docs/preregistration_design_notes.md`).** The crossing is a *numerator* effect — level 5 itself fluctuating, its share correlating with the level-5 MMD² at ρ = +0.779 while correlating with the total at **+0.272**, the opposite sign to the near-zero-denominator explanation — so no guard on the total is owed. As written the branch fires on **392/400 (98.0%)** of generator-(ii) replicates at ρ_w and **400/400** at 5·ρ_w, with **zero** misclassifications in 800 replicates; the whole cost is 2% abstention at the weakest operating point. Of the eight abstentions, five fail on level 5 and **three on level 2**, so widening the level-5 conjunct to ≲ 0.20 reaches the same 99.25% as ≲ 0.30 and cannot reach the residual. Widening was therefore declined: it buys 1.25 points of abstention, cannot fix the remainder, and would loosen the study's **expected** branch — the one where a post-hoc loosening is least defensible. *Second*, **these are c = 0.5 cuts only**: at c = 1 the same correlational cell's level-5 reaches 0.6146, above the directional cut, so the c = 1 column required next is a scaling-free baseline for inspection and never a second decision path. Every Test B output reports the shares MMD²_{(n)} / MMD²_{≤5} **at both the locked c and c = 1** (the 2026-07-07 reporting obligation, retained), so the c-sensitivity of the decomposition stays visible against a scaling-free baseline.

**The directional region, re-based 2026-09-18 on an identity rather than a share.** A level-*n* signature word is multilinear in the increments of the channels it names, and negating the network z-series negates the §5.1 lift's two path channels while fixing its two time channels, so a word with *k* path letters picks up (−1)^k. Hence **any effect with no preferred direction — inter-egg correlation, variance inflation, temporal correlation, or a shift whose sign varies evenly across events — puts expected MMD² of exactly zero on the sign-flipping coordinates, at every size**, while a consistent-direction shift puts 0.59–1.00 of it there across every size from GCP scale to 1σ per egg. The cut is therefore **fixed by what "directional dominant" means** — the sign-breaking part is the *majority* of the detected difference, odd share ≥ 0.5 — and not selected from a calibration run. Verified before adoption at the production geometry, 200 replicates per cell (`docs/phase6_diagnostics.md` 2026-09-18; Atlas array 1008732[]): **200/200 directional in every injected shift from the netvar-matched 0.0229σ to 1σ**, and **200/200 at the GCP scale itself**, where the retired cut read "neither" 200/200; at most **1 replicate in 200 (0.5%)** of any direction-free injection read directional. Where both regions hold, the result is reported as **neither** (below).

**Asymmetric confidence.** The correlation (level-2) identification is robust — level 2 is a low-order, low-noise coordinate and the study's expected outcome. The directional identification is weaker, but for a different reason than before: the odd share is exactly zero in expectation for every direction-free effect, so what remains is its finite-sample spread at a weak total (measured over 200 replicates of generator (ii) at ρ_w: −0.60 to 0.63, median −0.04), which is why the region is read only conditional on a Test-A rejection and a borderline directional read is reported with the full level profile, not forced — consistent with Outcome 12's status as genuinely novel with power not pre-committed (§7.4). *(The 2026-09-18 amendment supersedes the level-5-share cut of 2026-08-24. That cut in turn superseded the level-1 > 60% / < 40% rule of 2026-07-07, which the sub-path construction made a whole-window artifact.)*

### 7.7 Signature framework and mechanism-attribution rules

**Role.** The §6.1–§6.7 headline tests, combined per §7.2–§7.3, yield a *base outcome*. The base-outcome set is **assembled from named sources**, not listed: the **§7.2 {A, B, C, D} Phase-3 combination** yields Outcomes 2 (full null), 3 (fragile), 11 (insufficient) and the Phase-3-rejection outcomes {1, 4, 6, 8, 12}; **Phase 4** (enrichment) supplies Outcome 5 (event-independent anomaly) and the enrichment conjunct of Outcome 1; **Phase 5** resolves the 1 / 6 / 8 split among the rejection outcomes. **Outcome 1 is the *conjunction* across all three sources** — a §7.2 network rejection **and** Phase-4 enrichment **and** the Phase-5 relational resolution — i.e. the *intersection* (the strongest outcome), not a triple listing; the other rejection outcomes are the patterns where one or more of those conjuncts fails. (Outcomes **7, 9, 10 are *not* base outcomes** — they are §6.9-battery modifiers assigned to gate-survivors, below.) When the base outcome contains a Phase 3 or Phase 5 rejection — Outcomes **1, 4, 6, 8, 12** — the §6.9 primary battery (§6.9.1–§6.9.4, and §6.9.9 for a base Outcome 8) is applied as a *modifier* that may attribute the detected signal to a tested mechanism (Outcomes 7, 9, 10), retain the base outcome as surviving the battery, or refer the result to §7.5; **the battery overlay applies to every one of those five rejection outcomes** (the proposal §8 tree caption's {1, 4, 6, 8} omits 12 and is corrected by the proposal erratum).

**The Phase-6 genuineness gate (runs before the battery).** When the base outcome contains a network-path rejection surviving Test D, the §6.8.6 genuineness gate runs **first** — before the §6.9 attribution rules below. If the gate **triggers** (some pre-named ≤10% subset removal drops the Test-A effect size below the §9.2 clean-rejection floor), the result is **Outcome 7** and the §6.9 attribution rules do not apply (the signal dissolved before its structure was at issue). If the gate **survives**, the base rejection is genuine and proceeds to the §6.9 battery and the attribution rules below (Outcome-6-eligibility, and Outcomes 1/4/8/12 as the base pattern determines). This is the staged structure of proposal_v2.tex §8 ("genuineness first, battery second"), now with §6.8.6 as its concrete referent.

**Scope — aggregate-invisible signals (base Outcome 8).** The §6.9.1–§6.9.4 primary battery stratifies the aggregate (Test-A) statistic (each coordinate compares aggregate-visible effect sizes across strata); it is therefore **uninformative for a base Outcome 8**, whose defining feature is aggregate-invisibility. Mechanism attribution for a base Outcome 8 routes through the **§6.9.9 mask-family-resolved coordinate** (the instrumental route to the Outcome-8 shape), on its two-tier rule: §6.9.9 **magnitude ∧ sign** → attributed to the deterministic-mask route; §6.9.9 **magnitude only** → §7.5 with the caveat that a device-family instrumental effect is present but the mask-phase mechanism is unconfirmed; §6.9.9 **not-supported** → base Outcome 8 stands as a battery-survivor. **Until §6.9.9 is built**, a base Outcome 8 with a mundane-mechanism question routes to **§7.5** with this caveat explicitly recorded (the battery could not have attributed it). The §6.9.1–4 signature table and rules below apply to the aggregate-visible base outcomes (1/4/6/12), not to base Outcome 8.

**Base-outcome note — Outcome 8 vs Outcome 1 (amendment 2026-06-24).** Within the base-outcome determination, the split between Outcome 1 (aggregate-visible inter-egg correlation) and Outcome 8 (aggregate-invisible, Phase-5-only) is fixed by the **Test A (aggregate) verdict**, not by any Phase-5 internal: the two have identical Phase-5 spectra and are separated only by whether the network-path test rejects (Outcome 1) or is null (Outcome 8). The §6.8 generator (v) is Outcome 8's positive-detection control, validating that this conjunction is detectable; with it in place the aggregator's owed positive-detection gap for Outcome 8 (`_OUTCOMES_MISSING_PHASE5_POWER_CONTROL`) is closed. The §6.9 battery modifiers below apply to a base Outcome 8 exactly as to Outcome 1 (rule 4 retains either as a battery-survivor).

**Why a signature framework, not a per-test correction.** The primary tests engaged for a given base outcome — §6.9.1–§6.9.4, and §6.9.9 in addition for a base Outcome 8 — are not independent probes of unrelated hypotheses; they are coordinates on a smaller number of candidate mechanisms (an instrumental-artefact mechanism, a sociological-EM mechanism, a data-handling mechanism, and for a base Outcome 8 the deterministic-mask route). Bonferroni-correcting them as "independent" tests would both misrepresent their dependence and discard interpretive information in the *joint* verdict pattern. Each primary test therefore runs at per-test α = 0.05, and the joint pattern is mapped to mechanism attributions by the rules below. The joint false-positive rate of this mapping is calibrated under synthetic null in §9.4 and reported.

**Canonical mechanism signatures** (primary-test verdicts; "—" = not constraining):

| Mechanism / outcome | §6.9.1 device | §6.9.2 pop-density | §6.9.3 event-cat | §6.9.4 timing | Other requirement |
|---|---|---|---|---|---|
| Archive-handling (Outcome 10) | not-supp | not-supp | not-supp | **consistent** | — |
| Sociological-EM (Outcome 9) | — | **consistent** | **consistent** | — | — |
| Instrumental/hardware (Outcome 7) | **consistent** | not-supp | not-supp | not-supp | §6.9.1 concentration *is* the instrumental-subset evidence (no post-hoc diagnostic); gate-survival is the global precondition (§7.7) |
| Survives battery (base retained) | not-supp | not-supp | not-supp | not-supp | — |

**Attribution rules (precedence-ordered; first match applies).** Applied only when the base outcome contains a Phase 3/5 rejection:

1. **Archive-handling → Outcome 10:** §6.9.4 consistent AND §6.9.1, §6.9.2, §6.9.3 all not-supported.
2. **Sociological-EM → Outcome 9:** §6.9.2 AND §6.9.3 both consistent. (§6.9.1 may *also* be consistent — EMI couples differently across hardware families, so device-family disparity is *expected* under EMI, not evidence against it; §6.9.4 may be either. The defining coordinates are §6.9.2 ∧ §6.9.3.) Exploratory §6.9.5–§6.9.8 are reported as corroboration but do not change the attribution.
3. **Instrumental/hardware → Outcome 7:** the §6.8.6 genuineness gate **survived** (the effect is distributed — no pre-named ≤10% removal drops it below the §9.2 floor) AND §6.9.1 device-family stratification is **consistent** (the surviving effect's magnitude is significantly concentrated in a device family, per §6.9.1's pre-specified family-stratification statistic — **not** a post-hoc subset diagnostic) AND §6.9.2, §6.9.3, §6.9.4 all not-supported. (A pre-specified device-family concentration of a gate-survivor, with no population/engagement gradient and no archive-handling signal, is the instrumental/hardware signature — as pre-committed as the Route-1 dissolution the gate tests, closing the judgment latitude on both routes to Outcome 7. This is the "concentration" route; the §6.8.6 gate trigger is the "dissolution" route.)
4. **Survives battery → base outcome retained (strengthened):** every *engaged* primary test not-supported — §6.9.1–§6.9.4, and §6.9.9 in addition where the base outcome is 8 (its own two-tier routing above governs how §6.9.9 is read). The detected signal is not explained by any tested alternative; the base outcome (e.g. Outcome 1 or 8) stands and is reported as "signal present; tested alternatives not supported."
5. **Otherwise → §7.5:** any pattern not matching rules 1–4 — including a partial EMI signature (§6.9.2 consistent, §6.9.3 not-supported, or vice versa) or multiple simultaneous mechanism signatures — is reported under §7.5 with all battery verdicts described and no single attribution. (The former "§6.9.4 rejecting alongside a population/engagement gradient" example is removed: for a full gradient — §6.9.2 ∧ §6.9.3 both consistent — precedence-ordered rule 2 catches it as Outcome 9, since §6.9.4 is not constraining for rule 2; the partial-gradient case is the "partial EMI signature" example already listed.)

**Attribution is "consistent with," not "explained by."** A matched signature establishes that the signal is *consistent with* the named mechanism, not that the mechanism uniquely or fully accounts for it (per §6.9 preamble). Where estimable, the fraction of the headline effect size attributable to the matched mechanism's gradient (e.g. the share of Phase 3 effect predicted by the §6.9.2 population slope) is reported, so "mechanism present and sufficient" is distinguished from "mechanism present but partial, residual signal remains"; the latter is itself reported under §7.5 if a substantial residual is found.

**Underpowered coordinates.** If a coordinate *defining* a signature (per the table) returns "underpowered" (§6.9 decision rules), that signature cannot be asserted; the result falls to rule 5 (§7.5), with the underpowered coordinate named. Underpowered status in a non-defining coordinate does not block attribution.

**Calibration and fallback.** §9.4 calibrates, under synthetic null, the joint probability that rules 1–4 spuriously assert any mechanism; this joint false-positive rate is reported alongside the attribution. If §9.4 finds the joint false-positive rate materially exceeds the nominal per-test α structure (target: joint FP ≤ 0.10), the protocol falls back to Bonferroni control per primary test for the attribution rules, with the fallback flagged as a §10 contingency. **The divisor is the count of primary tests actually engaged, which is conditional:** α/4 = 0.0125 for a base outcome other than 8, and α/5 = 0.010 for a base Outcome 8, because §6.9.9 is engaged only for a base Outcome 8 (§6.9 preamble, and the Outcome-8 routing above). *(History: α/4 = 0.0125 unconditionally until 2026-09-01, from before §6.9.9 became the fifth primary; then α/5 = 0.010 unconditionally, which contradicted this same clause's definition of the divisor one sentence later, since §6.9.9 is not engaged for a non-Outcome-8 base. Made conditional 2026-09-08.)*

### 7.8 Scope of the locked tests: implicit signal-shape assumptions

**Purpose.** The §6.1–§6.7 tests are optimised for one signal shape: a **sustained, directional, network-wide distributional shift, concurrent with the registered event windows**. This is a deliberate trade of hypothesis-breadth for rigour on a specific hypothesis. This section enumerates the implicit assumptions that shape entails, the hypotheses that violate each, the outcomes affected, and the supplementary analyses that probe them. A null on the locked tests is a null **for this signal shape**, not for every conceivable event-correlated effect. The named-outcome interpretations in §7.4 are to be read subject to this section.

**A1 — Simultaneity / fast propagation.** Phase 5's pairwise signature kernels and Phase 3's network aggregation assume any coupling manifests at the same UTC second across eggs. A coupling propagating slowly enough to produce per-window inter-egg time shifts comparable to the path-feature timescales (e.g. sociologically-mediated coupling with attention-spread of minutes) is under-detected. **Affects Outcomes 6 and 8:** a Phase 5 null is consistent with either *no* inter-egg coordination or coordination at propagation timescales Phase 5 cannot resolve. *Mitigations:* the multi-window-size sweep {60, 300, 900, 3600 s} (Test A's locked window set, §5.3 — **not** Test D, which perturbs a single window's boundaries) catches slower coupling in the larger windows; the lagged-kernel supplementary (below) directly probes lags up to ±300 s. Physical EM mechanisms propagate at ≈c and are unaffected; this assumption bites only for slow, sociologically-mediated or hypothesised-exotic couplings.

**A2 — Stationarity within window.** The tests treat each event window as a unit; an effect concentrated in a brief sub-window moment (the instant of peak emotional intensity) against an otherwise-flat window is diluted (a 60 s burst in a 900 s window is averaged ≈15:1). *Mitigation:* the 60 s windows catch short bursts *if* aligned to the burst, which they generally are not; the sub-window scan (below) addresses this directly. No locked outcome is reinterpreted, but a fragile or null Phase 3 result is consistent with an undetected concentrated transient.

**A3 — Concurrent timing.** The protocol locks the registered event windows; effects displaced in time — precognitive (before) or aftermath (after) — are not tested. This is a *deliberate* choice: admitting pre/during/post windows is exactly the analytical flexibility the protocol exists to eliminate. **Consequence for Outcome 2:** "Full null" means *no signal in the registered windows*, not "no signal anywhere in the temporal vicinity of events." Pre/aftermath-window testing requires its own pre-registration and is deferred to a successor study; it is not undertaken here.

**A4 — Within-window effect concentration (field-vs-selection scope; added 2026-07-10).** The §5.3 fixed-T windows sample T_w seconds of registered periods that are typically hours long (median 4 h; the 81 events with 24-hour durations comprise over 50% of the event data — Bancel 2015, Fig. 1). Whether the per-event effect mass concentrates into the analyzed window or spreads uniformly over the registered period is exactly the selection-vs-field model dependence of Bancel (2015) (M_S: constant per-event Z₀; M_F: constant pair correlation ξ₀); the two readings differ by ~√(T₀/T_w) in captured per-event signal. **Affects Outcome 2 and every null zone:** at the §6.8.7 bracket the design's set-level budget is ≈ 7σ under the concentrated reading but ≈ 0.6–1.3σ (sub-detection) under the uniform-field reading, so a null is evidence against window-concentrated effects only. Distinct from A2 (concentration *within* the window) and A3 (displacement *outside* the registered period): A4 is the window-vs-registered-period sampling fraction. *Mitigations:* the 3600 s window captures 4× more of the registered period than the headline 900 s; ρ\* (§6.8.7) is the measured concentration boundary, reported with power at both bracket endpoints; a registered-period-length window design is a successor-study item (like A3, it would require its own pre-registration).

**A5 — Within-window dependence beyond the sub-path scale τ_s (added 2026-07-11).** The §5.1 sub-path expected-signature features test the position-marginalized law of τ_s-second path segments; temporal dependence at lags in [τ_s, T] does not move the **linear-kernel headline** (the band is closed at τ_s: a k-increment sub-path is blind *at* lag k, not merely above it — corrected from “(τ_s, T]” by amendment 2026-08-19, under which τ_s\* = 3 carries lags 1 and 2) — the mean sub-path signature is blind to it by construction. Coverage of that band: the τ_s = 15 s robustness rung; the **RBF robustness kernel**, which is *not* blind (long-lag dependence inflates the across-window distributional spread of the mean feature — a shape difference RBF detects); and the exploratory §6.9.6 observable-band spectral comparison. Two honesty notes. (i) The pre-amendment whole-window construction covered this band **only nominally**: measured α-level power at every signature level at the §6.8.7 bracket, so the amendment trades unusable in-principle coverage for measured power at the increment scale — where the GCP's own blocking analysis localises the formal result ("driven by inter-RNG correlations on a 1-second time scale", Bancel & Nelson 2008, p. 17). (ii) Position-in-window concentration (bursts) is *retained*: the mean feature's level 2 responds to the time-averaged σ² (as netvar does) while level 4 responds to the time-averaged σ⁴, separating burst from uniform by Jensen's inequality — plus the A2 sub-window scan supplementary. The §6.8.4 AR(lag ≈ 30 s) arm reports this band's residual detectability under both constructions — **measured 2026-07-13 (`docs/phase6_diagnostics.md`): the loss is mild and absent at the named scale.** The sub-path construction detects an AR temporal correlation at level-≥2 = 1.00 for correlation timescales τ_corr ≤ 30 s (no loss versus whole-window; *more* at 1 s), with only a ~10-point gap appearing at τ_corr = 300 s (a 5-minute scale). The reason is physical: an AR(1) couples short and long lags (even a 300 s-timescale AR has lag-1 ρ = 0.997), so its within-τ_s structure carries the signal; the blind spot bites only for a process with long-lag correlation and negligible short-lag structure, the opposite of the GCP's documented ~1-second correlation scale (Bancel & Nelson 2008). The disclosure above is therefore conservative — at the increment scale where the effect is documented to live, the linear headline loses nothing.

**A6 — Robustness-rung (τ_s = 15 s) power on the pooled statistic (added 2026-07-16).** The §5.1 construction locks a coarser robustness echo, τ_s = 15 s, alongside the headline τ_s = 3 s. Its power was measured (the amendment-design τ-sweep, full production geometry, B = 2,000; `docs/phase6_diagnostics.md`): at ρ_w the **pooled** Test-A statistic (total MMD²_{≤5}) has **near-null power — 0.08 (c = 1) / 0.14 (c = 0.5)** — while the **level-2 and level-4 coordinates individually retain 0.52 / 0.58**. This is *dilution, not disappearance*: τ_s = 15 gives m = T/τ_s = 60 sub-windows against 300 at the headline, so the within-window √(T/2τ_s) averaging is ≈ √5 weaker, dropping each level's SNR until the pooled statistic — which averages the informative level-2/4 coordinates against the three α-level noise levels (1, 3, 5) — washes the signal out. The pooled power **cliffs** between τ_s = 5 s (0.80 at c = 0.5) and τ_s = 15 s (0.14) even though the per-level power decays smoothly with √(T/2τ_s). **Consequence for robustness reporting:** the route-(c) headline result does **not** survive the locked τ_s = 15 s rung *on the pooled Test-A statistic*; it survives at the **Test-B level decomposition** (the σ²/σ⁴ images at levels 2/4 — the same coordinates the headline detection rides, §7.6). The τ_s = 15 s robustness is therefore read at the level decomposition, and the pooled near-null is disclosed as a *predicted, understood* consequence of the coarser sub-window scale (√(T/2τ_s) dilution), not unexplained τ-fragility. *Discipline note:* τ_s = 5 s (pooled 0.80 at c = 0.5) would be a more powerful echo, but τ_s = 15 s is the **locked** rung (§5.1) — reported honestly as locked, not swapped for a higher-power value (that swap would be the post-hoc tuning the protocol forbids). Related: A5 (the same τ_s band, temporal dependence beyond τ_s); the headline gate is §6.8.3 / §9 at τ_s = 3 s.

**A7 — Concentration across the event set (added 2026-07-29).** A2 concerns concentration *within* a window and A4 the window-vs-registered-period sampling fraction; A7 is the third axis — concentration across the **set of events**. The locked tests treat the event set as one sample against matched baselines, and an effect carried by a **minority of events** is harder to detect than the same total effect spread across all of them. **Measured, not assumed** (`docs/phase6_diagnostics.md` 2026-07-29; carrying fraction *f* swept at fixed total magnitude, two generators, τ_s = 3, L = 5, linear kernel): as *f* falls 1.0 → 0.125 the mean-shift MMD² **rises** 1.03×10³ → 7.40×10³ while its p **worsens** 0.005 → 0.045; the inter-egg generator reaches **p = 0.134 at f = 0.25** — a failure to reject at α = 0.05 on the same total effect that rejects cleanly at f = 1. The mechanism is that the permutation null's spread grows faster than the statistic, so a *larger* measured discrepancy is *less* significant. **Affects Outcome 2 and every null zone:** a full null is evidence against an effect present across the registered set, and is weaker evidence against one concentrated in a minority of registered events. *Relation to §6.8.6:* the genuineness gate is the complement, not a mitigation — it asks whether a *detected* effect is carried by a ≤10 % subset (routing to Outcome 7); A7 says a concentrated effect may not be detected in the first place, so the two failure modes do not overlap. *Mitigations:* the main set is 500+ events, so the estimator's own small-sample regime does not apply (the same measurement found the unbiased MMD² strongly negative-biased and high-variance below ≈48 event windows — **relevant to synthetic calibration runs at small event-set sizes, including §6.8's injections and any §9.2-style set-level median, which should sit comfortably above that transition**); the §6.8.6 leave-out axes report per-subset effect sizes, so a strongly heterogeneous event set is visible in the R_s profile even where the pooled test is quiet. *Scope of the measurement:* synthetic, one geometry (40 windows × 60 s × 12 eggs), B = 200, and the fixed-total convention scales per-window magnitude as 1/√f, itself a modelling choice; the direction is solid, the magnitude is uncalibrated against the §6.8.7 anchor.

**B1 — Network-wide coupling.** Phase 3 aggregates across all active eggs and Phase 5 treats the network as one population; a spatially-localised coupling (only eggs near the event, or only a subset) is diluted. *Partial sensitivity:* Phase 5's participation-ratio statistic registers a localised dominant mode (low participation ratio + high spectral radius = few eggs carrying the coordination), so Phase 5 is not blind to localisation, but its interpretation must read that pattern as localised coupling rather than absence of signal. Alongside it the **leading-eigenvector inverse participation ratio** 1/IPR is logged as an *exploratory* diagnostic (multiple-comparison ledger, §12.1; gating no outcome) of how many *eggs* carry the dominant mode: the spectral participation ratio registers the dominant **mode**, eigenvector localisation registers that mode's **spatial concentration across eggs** — B1's "few eggs carrying the coordination" reading, which the spectral PR cannot measure. *Archive handle:* §6.9.8 (distance-decay) is the only archive probe of spatial structure; the principled version is a successor instrument's multi-altitude/multi-depth spatial-decay measurement (Appendix B).

**C1 — Homoscedasticity across events.** The MMD treats events as exchangeable draws; if 95% of events carry no effect and 5% carry large effects, the MMD is driven by the few, behaving more like outlier-detection than distribution-shift detection — a different interpretation of the same rejection. *Mitigation:* the per-event ranked effect-size distribution is reported (§8); a rejection driven by a handful of events with near-zero median effect is flagged as heteroscedastic and interpreted accordingly.

**C2 — Effect-direction consistency.** The φ-kernel and the level-1 decomposition test for a *consistent-direction* mean displacement. A bidirectional, valence-dependent signal (positive deviations for some event types, negative for others) partially cancels in the pooled level-1 statistic. **Consequence for Outcome 4:** "level-1 null + level-2+ reject" is consistent with *both* the XOR-surviving temporal-structure reading *and* a bidirectional mean-shift signal that cancels in the pooled level-1. *Disambiguation:* the per-category level-1 MMD supplementary (below) — if level-1 rejects *within* event/valence categories but not pooled, the bidirectional reading is indicated.

**D1 — Finite signature-truncation order.** The primary is the *truncated* signature MMD at depth L (headline L = 5) — a finite-dimensional moment projection of the path law, not the untruncated signature kernel. The characteristic/universal property that separates any two path laws is a property of the *untruncated* kernel and holds asymptotically in L; at finite L a distributional difference living purely in signature terms of order > L is invisible to the headline. *Mitigation (built in):* the locked multi-depth reporting L ∈ {4, 5, 6} (§6.1) is exactly the finite-order robustness — a result that depends on the truncation choice shows as disagreement across depths, and stability across {4, 5, 6} is evidence the effect is captured within the retained orders. The untruncated PDE-kernel variant is a clearly-marked supplementary option (Library hierarchy), not the primary. (This scopes the "characteristic / universal / statistic-free" framing of proposal §3, which is a property of the untruncated object.)

**D2 — Temporal exchangeability of the permutation null (acquisition era / device epoch; added 2026-07-15).** The primary null is a **pooled permutation** null: Test A (§6.1), Test B (§6.2), and the Phase 5 matrix tests calibrate against B = 10,000 relabelings that treat all event and baseline windows as exchangeable under H₀. §4.5 matching fixes time-of-day, day-of-week, active-egg **count** (±2), and season (±45 d) — but **not acquisition era or egg-identity** — so an event window and the baselines it is contrasted against may sit at different points across the 1998–2015 span, over which the device roster turns over (eggs added / retired, hardware and firmware variants). If the network path-geometry differs systematically across these epochs, a residual era imbalance between the event set and the matched baseline pool would bias the null — the same "permutations mixing roster compositions the observed selection doesn't" miscalibration the Study-2 §15 correlation arm guards against (`docs/gcp3_exploratory_design_notes.md` §15), transposed to Study 1. **Consequence:** this is a *calibration* concern, not a signal-shape one — it could move a verdict in either direction (an era-confounded rejection or an era-masked null), so it scopes every §7.1 zone rather than a single outcome. *Validation gap:* the §6.8 item-2 shuffled-event control establishes null-uniformity by permuting event dates **within the tuning set** (1998–99), so it confirms exchangeability *within* one era but leaves **cross-era** exchangeability on the main set untested. *Partial existing protection:* the egg-count (±2) match correlates with era (the roster grew over time) and baselines are drawn per event, both limiting gross era imbalance — but neither fixes egg-identity or epoch. *Mitigations (disclosure now; measurement + optional tightening when the archive returns):* (i) a **measured era-uniformity check** — rerun the shuffled-event / permutation null on **main-set-era** null windows, confirm p-value uniformity across epochs, and audit each event's matched-baseline pool for era imbalance; (ii) the **§15 roster-epoch-augmented strata** rule is the ready template — add acquisition-era / roster-epoch to the §4.5 match (or restrict permutations to within-roster-epoch blocks), with epoch boundaries frozen from egg up/down **metadata only, before any RNG values are read** (the §15 metadata-before-values unblinding line); (iii) **within-matched-block permutation** — permuting the event/baseline label only *inside* each event's own matched set — is available as an alternative primary null that localises exchangeability to the matched block and is robust to global era drift. All three leave the primary statistic untouched: a disclosed limitation with a measured check and named ready mitigations, not a redesign. *Harness status (2026-07-18):* mitigation (i)'s check runner, the mitigation-(iii) block-restricted null, and the baseline-pool era audit are **built and synthetically validated** (`gcpsig.controls.runners.era_uniformity`; `docs/phase6_diagnostics.md` 2026-07-18 — the check fires decisively on planted era imbalance, pooled Type-I 0.41 vs nominal 0.05; the (ii)-style era-augmented match closes it to 0.04; measured alongside: the (iii) null does **not** remedy the imbalanced regime, since such blocks are internally era-imbalanced — (ii) is the load-bearing mitigation there). The real-data measurement remains archive-gated; building the (iii) null does not elect it — election would be an amendment.

**D3 — Dependence on the GCP/Bancel literature: what this design imports, and what that dependence can and cannot cause (added 2026-07-16).** A verification study must consume the claim it verifies — the alternative, sizing the instrument to an effect magnitude of our own invention, would make every null uninterpretable. This entry consolidates the resulting dependencies (each disclosed individually in the cross-referenced sections) into one map, with the causal analysis a sceptical reader needs: every import is confined to the **sensitivity side** of the inference — what the instrument must be able to see, and how a finding is labelled — and none can reach the **evidence side** — whether a detection fires on real data. *The imports, exhaustively:* **(i)** instrument constants — trial physics Binomial(200, 0.5) (σ² = 50), the XOR convention, the archive format, era-typical roster sizes (N_cal = 30) — from GCP documentation and archive metadata; necessary to read the data at all. **(ii)** The **event registry** (§4.2/§4.3): the supervised arm tests the GCP's own registered windows under our uniform pre-registered inclusion rules, but the registry's pedigree (registration timestamps, curation history) is inherited, not re-derived. **(iii)** The **effect-size anchors** Z₀ = 0.334 and ξ₀ = 4.26×10⁻⁵ (§6.8.7; hash-pinned sources, verbatim extracts and the claim-by-claim verification in `docs/references/bancel_anchor_provenance.md`): these size the synthetic injections (§9.4), the §6.8.3 power gate, the §9.1 c-selection point, the §9.2 threshold and every anchor-gated floor (§6.3, §6.7, §6.8.6, §7.2). **(iv)** The **correlation-locus localisation** (Bancel–Nelson 2008, Eq. 4.10 and the "1-second time scale" blocking result, p. 17): it shapes generator (ii), aims the headline sub-path scale τ_s\* (§5.1, §7.8-A5), sets the §7.6 level-2 locus and motivates the φ-kernel's low-level emphasis (§9.1). **(v)** The **M_S/M_F field-vs-selection dichotomy** (Bancel 2015), imported *unresolved* as the bracket [ξ₀, ρ_w] and the §6.8.7/§7.8-A4 scope disclosures. **(vi)** The published **Stouffer Z = 7.31**, consumed only as the Phase-1/§11 acquisition-integrity target (same archive, correctly cleaned, reproduced within rounding tolerance); it is evidential for nothing downstream. *Quarantine (what the imports cannot cause):* the real-data null is **permutation-calibrated** (B = 10,000) — for any fixed imported constant and any locked c the relabeling test is exact, so no anchor value can raise the probability of a detection when nothing is there (measured Type-I ≤ 0.055 across the entire c-grid, §6.8.3). At code level the anchors live in `gcpsig.controls.anchor` and no module outside the `controls/` calibration subtree imports them, directly or transitively — enforced by a structural CI test (`tests/controls/test_anchor_quarantine.py`) of the same kind as the §3.2 blinding boundary. Anchor influence reaches the real-data analysis **only through the calibration outputs frozen in `configs/registered.yaml` before unblinding** (c, ρ\*, the §9.2 threshold, the floors) — quantities that move sensitivity and §7.1 zone labels, never the permutation p-value. The only real-archive inputs to any pre-lock choice are the §11 integrity reproduction and the §6.8.2 label-permuted null control on the tuning set; neither selects a parameter. Directionally, the residual risk runs *against* confirmation: if the GCP result is partly artifact-inflated, the true effect (if any) is smaller than the anchors, and the design is under-powered for it — the exposure is a missed effect, not a manufactured one. *Exposure (what the imports can cause), each with its mitigation:* **(a)** inflated anchors → a false "well-powered null" (mitigated: the full-bracket power curve with CIs and the measured ρ\* are published deliverables, §9.2(a)/(d), so a reader who credits a different magnitude locates it on the curve; §7.3 keeps "inconclusive" a valid outcome). **(b)** Structure-conditional tuning: the quoted power is generator-(ii)-conditional, and an instrument tuned to *their* locus is equally sensitive to any mundane artifact sharing that structure (mitigated: the non-(ii) generators (iii)–(v)/AR calibrate *discrimination*, not just detection, §6.8; the §6.9 mundane-origin battery; Phase 5 structure resolution; Test B's full decomposition and the RBF robustness kernel, which inherit no tuning; the §7.6 asymmetric-confidence note). **(c)** Registry pedigree: a supervised-arm rejection establishes "the registered windows differ from matched controls" and cannot by itself separate a field effect from selection at registration time (mitigated: the §6.8.7 model-dependence disclosure and §7.8-A4 scope every zone; the registry-blind Phase 4 arm and Study 2's independent salience source carry the selection question). **(d)** The τ_s aim inherits their blocking analysis — if that localisation were artifactual, the headline microscope is aimed at the artifact's scale (mitigated: §7.8-A5's coverage of the (τ_s, T] band — the τ_s = 15 s rung, the RBF kernel, §6.9.6 — and the internal minimal-geometry argument for τ_s\* = 3, which stands without their result). *The contrast class (what would be circular, and is not done):* the GCP's analysis pipeline is nowhere used to validate this one (validation is against mathematical identities and analytical references — Chen, shuffle, time-reversal, Brownian; §3); no parameter is selected by its result on real event data (selection is measured on synthetic injections and frozen pre-unblinding); agreement with the GCP's result is never a calibration success criterion (the gates are power, monotonicity, Type-I and the §6.8.1/§6.8.2 empirical nulls); and the anchors *bracket* the two live readings of the claim rather than committing to either. The calibration record is the operational evidence of non-circularity: correcting the anchor tightened the power target ≈ 123× against the design (§6.8.7, "the retired anchor and its error"); the whole-window construction then **failed** the corrected gate, forcing the §5.1 rebuild; and the τ_s = 15 s pooled near-null was disclosed (A6) rather than swapped for a higher-power rung. Related: §6.8.7 (the anchors and their provenance), A4/A5 (the inherited model and scale readings), D2 (the null's own exchangeability scope).

**D4 — The goal-oriented / experimenter-psi alternative is out of scope (added 2026-08-16).** Bancel (2017) — the source of the XOR critique this design is largely built to answer — does not conclude "no anomaly". He concludes the data favour a **goal-oriented (GO) effect**, akin to the Decision Augmentation Theory of May, Spottiswoode & Utts (1995), over a field model. That is a competing *psi* hypothesis, not a selection critique, and the distinction matters because the protocol's defences are aimed at the latter. **The label-free Phase 4 scan does not address GO:** under GO the anomaly is structured by whatever analysis a motivated investigator performs — including *this* one — so removing analyst latitude in *scoring* does not remove the analyst. **Consequence, stated plainly: no outcome of this protocol discriminates the target hypothesis from GO.** An Outcome-1 pattern (network rejection, level-2 dominant, Phase-4 enrichment, Phase-5 relational) is predicted equally by a GCP-style field-adjacent hypothesis and by GO; and an all-flat result is *also* predicted by GO, so the design is uninformative against it **in both directions**. *Why it is excluded rather than tested:* the §6.9 battery admits a mechanism only if it has "(ii) a physical-causal pathway to RNG hardware" — a filter written to keep the battery a test of *post-XOR-viable mundane confounds*. GO has no hardware pathway and cannot enter the battery as constituted; nor is any archive-only test known to us that separates GO from the target hypothesis, since both predict the same joint pattern. **Binding reporting consequence:** any positive outcome is reported as consistent with the target hypothesis **and** with a goal-oriented alternative, with this limit stated in the same paragraph as the claim. "Survives the battery" (§7.7) means *survives the mundane-mechanism battery*, and must not be read or written as excluding GO. Discriminating GO requires a prospective instrument with pre-committed automated event ingestion and no analyst in the scoring loop (proposal Appendix A), not a reanalysis of a fixed archive.

**Supplementary analyses (all exploratory; descriptive; do not gate any §7.4 outcome).**
- **Lagged-kernel (probes A1):** Phase 5 pairwise signature kernels recomputed at lags τ ∈ {−300, −150, −60, −15, 0, 15, 60, 150, 300} s; per-pair maximum-over-τ kernel forms a lag-augmented matrix, its three statistics (§6.7) compared event-vs-baseline. Reported alongside the zero-lag Phase 5 result as robustness against finite-propagation coupling.
- **Sub-window scan (probes A2):** within each event window, a sliding 120 s sub-window; per-event maximum-MMD sub-window compared against baseline maxima computed identically (the matched-maxima null controls the look-elsewhere effect). Detects concentrated transients.
- **Per-category level-1 MMD (probes C2):** level-1 MMD computed within event categories (§6.9.3 coding) and by a coarse valence split; pooled-vs-within comparison disambiguates bidirectional from temporal-structure readings of Outcome 4.
- **Per-event effect-size distribution (probes C1):** ranked per-event contributions to the headline MMD, reported as a figure; exposes outlier-driven rejections.
- **Event-origin-type stratification (probes B1):** headline effect stratified by localised-origin vs diffuse-origin events (§8); a localised-vs-diffuse disparity in the direction finite-propagation predicts is diagnostic.

**Framing.** The locked tests answer: *during the registered windows, does the joint RNG-output distribution differ from matched baselines in a sustained, directional, network-wide way?* They do **not** test localised, transient, time-displaced, or bidirectional effects, which would require their own pre-registered designs. This scope is stated as a limitation of claim, not a deficiency: it is what makes the headline tests sharp. The supplementary analyses above provide exploratory views along each relaxed assumption without compromising the locked primaries.

---

## 8. Robustness and Sensitivity

The following are reported as standard alongside primary results:

- **Depth robustness:** Test A results at L ∈ {4, 5, 6}, with explicit comparison.
- **Window robustness:** Test D, full curve.
- **Kernel robustness:** Test A under linear and RBF kernels, with the linear-kernel result as headline.
- **Out-of-bound trial sensitivity:** primary analysis with out-of-bound trials retained (default) and excluded.
- **Active-egg count sensitivity:** stratified analysis by number of active eggs (4-15 eggs, 15-40 eggs, 40+ eggs).

---

## 9. Calibration Steps (run on tuning set before unblinding)

These calibration analyses are run on the **tuning set only** before any main-set analysis. The selected values are written into `configs/registered.yaml` and committed to the repository; the commit hash is appended to this document at the moment of locking.

### 9.1 φ-scaling parameter selection

On the tuning set, evaluate **set-level** Test A power — the §6.8.7 event-set criterion on the synthetic main-set replication — across c ∈ {0.25, 0.5, 1.0, 1.5, 2.0, 3.0} (grid extended below 1 — amendment 2026-07-11: under the §5.1 sub-path construction the informative coordinates sit at levels 2/4, and mild down-weighting of the top levels measurably recovers pooled power — 0.40 → 0.80 at τ_s = 5 s, 0.88 → 0.96 at τ_s\* = 3 s; `docs/phase6_diagnostics.md`) against the **inter-egg correlation** injection (generator (ii) of §6.8) — *not* the mean-shift injection, which the XOR step cancels and which sits at the level the φ-kernel deliberately down-weights. The selection point is fixed by a two-pass procedure (both passes pre-committed; amendment 2026-07-10): **(pass 1)** the §6.8.7 power-vs-ρ curve is measured at c = 1, and its 80%-power crossing ρ\*₍c₌₁₎ is the selection point — by construction it sits where the power curve is steep, so power there is *responsive* to c (the selection-responsiveness principle; the retired fixed selection magnitude ρ = 0.1 sat ≈ 184× above ρ_w(30, 900 s), where set-level power saturates and the c-grid cannot separate). **(pass 2)** power at every c in the grid is evaluated at ρ\*₍c₌₁₎, with power at the bracket anchors ξ₀ and ρ_w reported alongside. Select the c that maximises pass-2 power subject to the constraint that Type-I error under the specified null source — **the seeded synthetic null at the same M-event/window geometry with ρ = 0** (the §6.8.1 pseudorandom control remains its own, separate gate) — remains below 0.05; candidate c's whose power lies **within 2 standard errors** of the maximum are treated as tied and the **smallest** such c is chosen (`gcpsig.controls.runners.power_sweep`). The power and its standard error at every c in the grid, evaluated at the selection point, are reported so the power spread across the c-grid is auditable. After selection, the power curve is re-measured at the selected c; its 80%-power crossing is the final **ρ\*** consumed by §9.2. The selected c is locked and applied **only to the network-path tests of Phase 3**; Phases 4 and 5 use the standard (unscaled) kernel (§6.6, §6.7). *(Superseded 2026-07-10: selection "at the GCP-scale network-variance effect (ρ corresponding to ≈ 1/3 σ)" — the mis-derived per-window anchor; see §6.8.7.)*

**Result — provisional pre-lock (2026-08-24 re-run under the amended §5.1 origin-restart construction, τ_s\* = 3 s, B = 10,000; `docs/phase6_diagnostics.md`).** Pass-1 ρ\*₍c₌₁₎ = 4.59×10⁻⁴; pass-2 power-by-c at that point {0.25: 0.44, 0.5: 0.92, 1.0: 0.82, 1.5: 0.65, 2.0: 0.53, 3.0: 0.41}, Type-I-by-c all ≤ 0.050; tie set {0.5} → **selected c = 0.5** (unique maximum); final ρ\* re-measured at c = 0.5 = 4.11×10⁻⁴. The extended-below-1 grid was load-bearing — the retired {1.0…3.0} grid would have missed the optimum. **Type-I arm at n = 2,000, not the 200 used for power.** A 200-replicate arm put c = 0.5's Type-I at 0.080 and so excluded the highest-power c, selecting c = 1.0 instead; at n = 200 the Type-I standard error is 0.0154, so the gate was being decided by Monte Carlo noise. At n = 2,000 (SE 0.0049) every c sits at or below 0.05 and c = 0.5 is admissible and uniquely best. **Disclosed fragility:** c = 0.5's Type-I is 0.0500 — 100 rejections in 2,000 — passing a `≤ 0.05` gate by one rejection. More replicates cannot fix this: a super-uniform test's Type-I converges *onto* α, so the estimate sits on the boundary by construction. The gate wants an amendment (an upper confidence bound, or a threshold set above α), not more compute.

### 9.2 Synthetic-injection effect-size threshold

The effect-size threshold for the "clean rejection" zone (§7.1) is **derived at the event-set level (amendment 2026-07-10)**: it is the **median set-level MMD²_{≤5}** (L = 5, T = 900 s, linear kernel, the §9.1-selected c) across calibration replicates of the §6.8.7 synthetic main-set replication at **ρ\*** — the ρ at which set-level Test A power crosses 0.80 at the selected c. The §7.1 comparison is the set-level observed statistic against this set-level threshold (resolving the per-window/set-level ambiguity of the retired form). Deliverables, locked in `configs/registered.yaml` at calibration: **(a)** the set-level power curve over the §6.8.7 log-spaced ρ-grid spanning [ξ₀/3, 3·ρ_w(N_cal, 900 s)], with both bracket anchors as named grid points; **(b)** ρ\*; **(c)** the threshold — the value consumed by the §7.1 zones, the §6.3 AUC floor, the §6.7 Phase-5 floor, the §6.8.6 gate floor, and the §9.4 injection sizing; **(d)** power at ξ₀ and at ρ_w with CIs (the bracket endpoints — the §6.8.7 disclosure's reported quantities); **(e)** the §7.6 level-share distributions under **both the generator-(ii) (correlation) and generator-(i) (directional) injections** (c-scaled and c = 1), the input that sets the §7.6 level-2 / level-5 cuts (re-based 2026-07-14). *(Superseded 2026-07-10: "the MMD² value at which Test A … achieves 80% power … at the GCP-scale network-variance effect (ρ corresponding to ≈ 1/3 σ)".)*

**Result — provisional pre-lock (2026-08-24 re-run under the amended §5.1 origin-restart construction; `docs/phase6_diagnostics.md`).** **(a)** power curve monotone, spanning 0.05 at ξ₀ to 1.00 at 3ρ_w, **1.00 at ρ_w** (c = 0.5); **(b)** ρ\* = 4.11×10⁻⁴; **(c)** threshold = **2.59×10⁻⁴** (IQR [1.75, 3.57]×10⁻⁴; rejection rate there 0.835); **(d)** power at ξ₀ = 0.05 (sub-detection, as the §6.8.7 field-reading disclosure predicts) and at ρ_w = 1.00; **(e)** level shares — c = 0.5: (−0.02, 0.47, 0.08, 0.38, 0.04), c = 1: (−0.00, 0.05, 0.03, 0.65, 0.27), level-1 robustly ≈ 0 (correlation not mean). **The threshold is not comparable across constructions.** It is a squared distance in the feature space, and the origin restart enlarges every sub-path from τ_s−1 to τ_s increments, so the 3.1× rise over the superseded 8.28×10⁻⁵ is a change of ruler, not of sensitivity — which moved the other way (ρ\* fell 4.33 → 4.11×10⁻⁴, power at ρ_w rose 0.95 → 1.00).

### 9.3 Block-bootstrap block length for Phase 4

The block length for the Phase 4 enrichment block bootstrap is selected on the tuning set such that the bootstrap reproduces the autocorrelation structure of the anomaly-score time series. The block length is the **smallest lag L such that |ACF(k)| < 0.1 for every lag k in [L, 24 h]** — equivalently, one lag beyond the largest lag k ≤ 24 h at which |ACF(k)| ≥ 0.1 (or L = 1 if |ACF| is already below 0.1 at every lag in [1, 24 h]), capped at 24 hours. (This **sup-window** rule replaces an earlier *first-crossing* rule — "the first lag at which autocorrelation drops below 0.1" — which was structurally blind to an ACF that dips below 0.1 at short lag and re-rises near 24 h, the signature of diurnal periodicity: first-crossing then selects a short block that the moving-block bootstrap uses to destroy the diurnal dependence, producing an anti-conservative null. The two rules coincide for a monotonically decaying ACF; amendment 2026-07-08.) The selected length is locked. (Implementation note: the §10 Phase-4 contingency downgrades the enrichment verdict to descriptive-only once the selected block length reaches **23 hours** — 1 hour below this cap — so a length that lands just under the cap is treated as suspicious rather than a clean pass; see `gcpsig.anomaly.enrichment` and `docs/phase4_diagnostics.md`.)

### 9.4 Alternative-mechanism battery calibration

Run on the tuning set before any main-set analysis, alongside §9.1–§9.3. Establishes per-test power, the joint false-positive rate of the §7.7 attribution rules, the §6.9.3 coding reliability, and the adequacy of the provisional battery constants. All selected values and verifications are written to `configs/registered.yaml` and committed; failures trigger §10.

**Per-test power.** Each primary test (§6.9.1–§6.9.4, and §6.9.9 under its own self-contained validation) must achieve **≥ 80% power at α = 0.05** against a mechanism-specific synthetic injection calibrated to the §9.2 reference (the set-level effect-size threshold at ρ\* on the §6.8.7 bracket — the anchor amendment of 2026-07-10 resolves the previously-pending definition; the numeric value is locked at §9-time). The injections, applied to tuning-set null data:
- **§6.9.1** — a mean-shift/variance effect present in *one* hardware family only, others at null, sized so the single-family Test A statistic matches the §9.2 threshold.
- **§6.9.2** — a per-egg effect whose magnitude scales with the egg's log-population regressor, sized so the population-weighted mean reaches the §9.2 threshold.
- **§6.9.3** — an effect present in one event category, absent in others, at the §9.2 magnitude.
- **§6.9.4** — an event-correlated perturbation of the data-handling metrics (elevated missingness/churn in event windows) sized to reproduce the §9.2-threshold headline effect via the archive layer alone.

A primary test below 80% power on its injection is demoted to exploratory (§10).

**Joint false-positive rate.** Under synthetic null (tuning-set data with *no* injected mechanism), the full primary battery and the §7.7 attribution rules 1–4 are run over many resamples; the fraction of resamples in which *any* mechanism is spuriously asserted is the joint false-positive rate, **target ≤ 0.10**. If exceeded, the §7.7 Bonferroni fallback (α/4 = 0.0125 per primary test, or α/5 = 0.010 for a base Outcome 8, per §7.7's conditional divisor) is adopted and the joint FP re-estimated under the fallback; the adopted scheme and its calibrated joint FP are locked. The reported figure accompanies any main-set mechanism attribution. (This joint FP is measured **unconditionally**, over all synthetic-null resamples, whereas in deployment an attribution is made only **conditional on a same-data Phase 3/5 rejection**; that conditioning dependence is not modelled here and is disclosed as a limitation of the reported figure.)

**Event-category coding reliability (§6.9.3).** Inter-rater Cohen's κ for the double-coded event categories is computed on the tuning-set events. If κ < 0.6 (moderate agreement), the `configs/event_category_rubric.md` rubric is sharpened and recoded before lock; the final κ is reported. Coding uses registry metadata only and is blind to tuning-set outcomes.

**Provisional-constant verification.** The provisional battery minimums — §6.9.1 ≥ 4 eggs/family/event and ≥ 30 events/family; §6.9.2 ≥ 30 events/egg and ≥ 20 contributing eggs; §6.9.3 ≥ 30 events/category — are verified adequate for the 80%-power targets on the tuning set. Any minimum found inadequate is raised until the power target is met (or the test demoted), and the revised value locked. The tuning-set network composition is used to confirm each primary test has sufficient stratum occupancy to run at all.

**Scope.** Exploratory tests (§6.9.5–§6.9.8) are *not* power-calibrated and have no §9.4 gate; they are descriptive by construction. §9.4 governs the **five** primary tests and the attribution rules. **§6.9.9's power validation is self-contained** — specified in §6.9.9 itself as a synthetic separation of family-structured from random-sign generator (v) at ≥ 80% power, runnable without the tuning set — but it is a §9.4 gate for every other purpose, and §10's demotion contingency keys to it. *(Amended 2026-09-01: this paragraph and the per-test-power sentence above both read "four", enumerating §6.9.1–§6.9.4 only, from before §6.9.9 was created on 2026-07-08. §6.9.9 fell through the partition, so a primary test's §10 demotion trigger — "fails its §9.4 power target" — referred to a target §9.4 said it did not have.)*

---

## 10. Contingencies for Calibration Failure

- **Phase 6 control fails (§6.8).** The corresponding phase is **demoted** to exploratory supplementary analysis. Its results are reported descriptively, not inferentially. The named outcomes that depend on the demoted phase are correspondingly modified (e.g., Outcome 1 without the Phase 5 component if Phase 5 is demoted). The demotion is recorded in `docs/amendments.md`.
- **Phase 4 block bootstrap fails calibration.** Phase 4 enrichment p-values are reported with an explicit calibration caveat and are descriptive only; Outcome 5 requires stronger descriptive evidence than a formal p-value.
- **Test B's max-statistic FWER is dominated by one level (measurable at §9).** Family-wise error control switches from max-statistic permutation (specified in §6.2 and §2.3) to Bonferroni on the per-level unadjusted p-values; both are pre-specified, so this does not require an amendment. **Trigger:** at the §9 calibration, under an injection whose mechanism sits at level *n*, level *n*'s FWER-adjusted p-value cannot reach α although its unadjusted p-value does — i.e. the max-over-levels null is set by a different level's scale. This is a *power* failure, not a validity one: the max-statistic controls FWER under arbitrary dependence, and so does Bonferroni. *(Amended 2026-09-01; the trigger previously read "level permutations correlated across levels", which is true by construction and so fired before any data was seen, and the switch was justified by an independence assumption Bonferroni does not have.)*
- **A primary battery test fails its §9.4 power target.** The test is demoted to exploratory: reported descriptively, excluded from the §7.7 attribution rules. Any §7.7 signature requiring it is modified — e.g. if §6.9.2 is demoted, the Outcome 9 EMI signature loses its spatial coordinate, EMI attribution would then rest on §6.9.3 alone, which §7.7's interpretive-scope deems insufficient, so the result routes to §7.5. The demotion is recorded in `docs/amendments.md`.
- **The §7.7 joint false-positive rate exceeds 0.10 (§9.4).** The §7.7 Bonferroni fallback is adopted at §7.7's conditional divisor (α/4 = 0.0125 per primary test, or α/5 = 0.010 for a base Outcome 8); both schemes are pre-specified, so this does not require an amendment.
- **§6.9.3 inter-rater κ < 0.6 (§9.4).** The event-category rubric is sharpened and events recoded once before lock; if κ remains below 0.6, §6.9.3 is demoted to exploratory (Outcome 9 then routes as above). Recorded in `docs/amendments.md`.
- **A locked auxiliary dataset (§11) cannot be obtained or fails integrity verification.** The dependent test is demoted to exploratory or omitted, the dependency recorded; no outcome requiring it can be asserted.
- **Any other calibration failure** discovered during tuning triggers a formal amendment to this document, dated and justified, before any main-set analysis runs.

---

## 11. Reproducibility

- All code, configurations, and intermediate results released as an open-source repository at `<URL TBD>` under a permissive licence.
- A single command (`just reproduce-all`) regenerates every figure and table in the final paper from the raw GCP archive. Compute is provisioned for accuracy and bounded only by available institutional compute; reproduction is not tied to any particular machine (amended 2026-07-22, see `amendments.md`).
- The reproducibility seed `gcpsig.config.RNG_SEED` is fixed and committed; all randomness flows through it.
- The git commit hash at the moment of OSF lock-in is recorded at the top of this document.
- Phase 1 data integrity check: the published Stouffer Z = 7.31 must be reproduced from the cleaned archive within rounding tolerance; failure to reproduce triggers a Phase 1 hold and an amendment.

**Auxiliary-data integrity.** The §6.9 battery depends on external auxiliary data. To preserve reproducibility and prevent post-hoc data selection, each *locked* auxiliary dataset is captured at registration, hashed, and frozen:

| Dataset | File | Source (recorded at lock-in) | Integrity |
|---|---|---|---|
| Egg-host metadata | `data/auxiliary/egghosts_locked.csv` | GCP egghosts table; retrieval URL + date recorded | SHA-256 committed |
| Population count | `data/auxiliary/gpw_v4_2015_count_2pt5min.tif` | CIESIN/SEDAC GPW v4.11 UN WPP-adjusted, 2015, 2.5 arc-min; DOI 10.7927/H4PN93PB recorded | SHA-256 committed |
| Event categories | `data/auxiliary/event_category_locked.csv` | double-coded from registry (§6.9.3); raters + date recorded | SHA-256 committed; κ reported |
| Device-family map | `configs/device_family_mapping.yaml` | fixed enumeration mapping (§6.9.1) | committed at lock-in *(pre-lock: not yet present — status below)* |
| Event-category rubric | `configs/event_category_rubric.md` | fixed coding rubric (§6.9.3) | committed at lock-in *(pre-lock: in preparation — status below)* |

- Locked auxiliary datasets are **frozen at lock-in** and never re-fetched; analysis reads only the committed copies. The retrieval URL, version/DOI, access date, and SHA-256 of each are recorded in the repository, and the commit hash is appended at OSF lock.
- The §6.9.8 distance-decay event-origin coding is **exploratory and not locked** (per §6.9.8); it is recorded for reproducibility but carries no lock-in guarantee.
- Any locked dataset that cannot be obtained or fails its hash at reproduction triggers the §10 auxiliary-data contingency.

**Current build status (pre-lock, 2026-07-07).** The rows above are lock-in artifacts; in DRAFT several are not yet materialised, which is expected and not a gap:

- `data/auxiliary/egghosts_locked.csv` — **not yet present** (parsed from the GCP egghosts table at lock-in; archive-gated).
- `configs/device_family_mapping.yaml` — **not yet present**; its free-text→enumeration mapping is partly gated on the frozen egghosts roster (§6.9.1).
- `configs/event_category_rubric.md` — **in preparation** (a DRAFT is being written for review — see the design notes and the §6.9.3/§9.4 coding protocol; not yet wired into any run).
- `data/auxiliary/event_category_locked.csv` — **not yet present** (produced by the §6.9.3 double-coding before main-set unblinding).
- `configs/registered.yaml` — **correctly absent**: it is the lock-time calibration artifact written by §9 and committed at OSF lock, not a pre-lock file.
- `data/auxiliary/gpw_v4_2015_count_2pt5min.tif` — frozen (provenance `docs/auxiliary/gpw_v4_2015_unwpp_provenance.md`, SHA-256-pinned; the 2026-06-15 amendment).
- `configs/event_window_overrides.json` — **present** and committed (the §5.2 registry-parse override table).

---

## 12. Boundary Between Confirmatory and Exploratory

**Confirmatory** (the pre-registered core of this document, *excluding* the items the document itself labels exploratory): the hypotheses in §2, the **primary** tests in §6 with the parameters in Appendix A, the decision criteria in §7, the calibration steps in §9, and the named outcomes in §7.4. The document's own labelled-exploratory content is **not** confirmatory — specifically the §6.7 D² second-moment decomposition, the exploratory battery tests §6.9.5–§6.9.8, and the §7.8 supplementary analyses (each so labelled in situ).

**Exploratory** (anything else, must be explicitly labelled): post-hoc stratifications not specified in §8, alternative truncation depths beyond {4, 5, 6}, alternative window sizes beyond those in §5.3, supplementary analyses using untruncated PDE-kernel methods, exploration of any specific events or event categories not pre-specified, any analysis suggested by inspection of the main-set results.

The line between the two is **maintained explicitly in the final paper.** Every claim is labelled as confirmatory or exploratory.

### 12.1 The multiple-comparison ledger (defined 2026-08-16)

Several sections above consign an analysis to "the multiple-comparison ledger" (§6.7 D², the §6.7 1/IPR participation-ratio variant, the §7.8 supplementary analyses, the exploratory battery tests §6.9.5–§6.9.8). The term was in use before it was defined; this subsection defines it.

**What it is.** A single, exhaustive register of every analysis in this protocol that is labelled exploratory. Its purpose is *disclosure of multiplicity in one place*: a sceptical reader should be able to count how many tests were run without reconstructing the count from prose scattered across §6, §7 and §8.

**What enters it.** Every analysis the document labels exploratory, at the moment it is so labelled — the four categories named above, plus anything added by amendment and marked exploratory. Entry is not a judgement call made at analysis time: if a section says "exploratory", the analysis is in the ledger.

**What is done with entries.**
- Each is reported with its test statistic and its **uncorrected** p-value, together with the ledger's total entry count, so the reader can apply whatever correction they consider appropriate.
- **No entry gates any §7.4 outcome.** This is the property that makes the uncorrected reporting defensible: exploratory results carry no decision weight, so they cannot inflate a confirmatory claim.
- No entry is promoted to confirmatory without an amendment (§13). The §6.7 1/IPR decision is the worked precedent — held exploratory, promotion explicitly deferred to an amendment.
- Entries are reported **whatever their result**, including null ones. A ledger that lists only the interesting exploratory findings would defeat its purpose.

**Where it lives.** A single table in the final paper, mirrored in the released results artifact. The confirmatory tests of §6 are *not* in the ledger; their multiplicity is handled by the §6.2 family-wise control and the §7.2 combination rules.

---

## 13. Amendment Log

Amendments to this document are recorded in `docs/amendments.md`, with format:

```
## YYYY-MM-DD — <short title>
**Section affected:** <section number>
**Original text:** <quoted>
**Amended text:** <quoted>
**Reason:** <free text>
**Status of analysis at time of amendment:** <e.g., "tuning set complete, main set not yet run">
```

Amendments are not retroactive: any analysis run before the amendment is reported under the original protocol.

---

## Appendix A — Locked Hyperparameter Table

| Parameter | Symbol | Value | Section |
|-----------|--------|-------|---------|
| Truncation depths | L | {4, 5, 6} | §6.1 |
| Headline depth | L* | 5 | §6.1 |
| Window sizes | T | {60, 300, 900, 3600} s | §5.3 |
| Headline window | T* | 900 s | §6.1 |
| φ-scaling parameter | c | _selected on tuning set, see §9.1_ | §6.1 |
| φ-scaling selection grid | — | {0.25, 0.5, 1.0, 1.5, 2.0, 3.0} | §9.1 |
| Sub-path scale — headline | τ_s\* | 3 s | §5.1 |
| Sub-path scale — robustness | τ_s | 15 s | §5.1 |
| Permutation count | B | 10,000 | §6.1 |
| MMD kernel — primary | — | linear on φ-weighted signature | §6.1 |
| MMD kernel — robustness | — | RBF (median heuristic σ) | §6.1 |
| Cross-validation (Test C) | — | nested 5 × 5 | §6.3 |
| Test D start-time perturbations | — | ±1, ±5, ±15, ±30 min | §6.4 |
| Test D duration perturbations | — | ±25%, ±50% | §6.4 |
| Anomaly scan window | — | 900 s | §6.6 |
| Anomaly scan stride | — | 300 s | §6.6 |
| Anomaly scan k-NN | k | 50 | §6.6 |
| Enrichment top-k | k | 500 | §6.6 |
| Enrichment p-threshold | — | 0.01 | §6.6 |
| Enrichment precision multiplier | — | 10× base rate | §6.6 |
| Block-bootstrap block length | — | _selected on tuning set, see §9.3_ | §6.6 |
| Baseline matches per event | N_baseline | 10 | §4.5 |
| GCP-scale anchor bracket | [ξ₀, ρ_w] | ξ₀ = 4.26×10⁻⁵; ρ_w(N, T_w) = Z₀/((N−1)√(T_w/2)), Z₀ = 0.334 — 5.4×10⁻⁴ at (30, 900 s) | §6.8.7 |
| Calibration egg count / event count | N_cal / M | 30 / main-set count (nominal 450 pre-Phase-1) | §6.8.7 |
| Decision zone — clean rejection | — | p < 0.005 AND ES > threshold | §7.1 |
| Decision zone — marginal | — | 0.005 ≤ p < 0.05, or p < 0.005 with low ES | §7.1 |
| Decision zone — indeterminate | — | 0.05 ≤ p < 0.20 | §7.1 |
| Decision zone — clean null | — | p ≥ 0.20 AND ES CI contains 0 | §7.1 |
| Decision zone — inconclusive (gap) | — | p ≥ 0.20 AND ES CI excludes 0 | §7.1 |
| Effect-size threshold | — | _selected on tuning set, see §9.2_ | §7.1 |
| Test C zoning p / floor | — | label-permutation p (B = 10,000); AUC floor at §9.2 80%-power injection _(value anchor-gated)_ | §6.3 / §7.2 |
| Phase-5 joint-RBF ES floor | — | joint-RBF MMD² at 80% power vs §9.2 anchor _(value anchor-gated)_ | §6.7 / §7.2 |
| Combination rule | — | exhaustive (A × B × C zones) × Test-D gate; supersedes ≥3-of-{A..E} | §7.2 |
| Genuineness-gate axes (§6.8.6) | — | network-composition / egg-identity / temporal / instrumental (4, pre-named) | §6.8.6 |
| Genuineness-gate trigger subset cap | — | ≤ 10% of event windows (single egg / single year / leverage-decile) | §6.8.6 |
| Genuineness-gate attenuation floor | — | ES_without_s < §9.2 clean-rejection threshold _(value anchor-gated, §9.2)_ | §6.8.6 |
| Directional-locus cut (sign-breaking share) | — | odd share ≳ 0.5 _(c = 0.5, L = 5; fixed by argument and verified 2026-09-18, replacing level-5 ≳ 0.45 ∧ level-2 ≲ 0.10)_ | §7.6 |
| Correlation-locus cut (level-2 share) | — | level-2 ≳ 0.25 ∧ level-5 ≲ 0.15 _(c = 0.5; re-derived 2026-08-24 from the origin-restart §9 re-run)_ | §7.6 |
| Tuning set | — | 1998-08-01 to 1999-12-31 | §4.3 |
| Main set | — | 2000-01-01 to 2014-12-31 | §4.3 |
| Replication set | — | 2015-01-01 to 2015-12-31 | §4.3 |
| Reproducibility seed | RNG_SEED | _fixed at lock-in_ | §11 |

**Appendix A (continued) — Alternative-mechanism battery (§6.9), signature framework (§7.7), supplementary analyses (§7.8)**

| Parameter | Symbol | Value | Section |
|-----------|--------|-------|---------|
| Battery primary tests | — | §6.9.1–§6.9.4 (+ §6.9.9, Outcome-8-scoped) | §6.9 |
| Battery exploratory tests | — | §6.9.5–§6.9.8 | §6.9 |
| §6.9.9 mask-family coordinate | — | primary; Outcome-8-scoped; two-tier (magnitude ∧ sign); mask-phase-gated | §6.9.9 |
| Per-test significance (battery) | α | 0.05 | §6.9, §7.7 |
| Paired bootstrap resamples | B_bs | 5,000 | §6.9.1, §6.9.3 |
| Device families | — | {PEAR_portable, Mindsong, Orion, other} | §6.9.1 |
| Device-family mapping | — | `configs/device_family_mapping.yaml` | §6.9.1 |
| Min eggs per family per event | — | 4 _(provisional; §9.4)_ | §6.9.1 |
| Min events per family | — | 30 _(provisional; §9.4)_ | §6.9.1 |
| Egg-host locked file | — | `data/auxiliary/egghosts_locked.csv` | §6.9.1, §11 |
| Population raster | — | GPW v4.11 UN WPP-adjusted population count, 2015, 2.5 arc-min (`data/auxiliary/gpw_v4_2015_count_2pt5min.tif`) | §6.9.2 |
| Population radius — primary | R | 100 km | §6.9.2 |
| Population radius — robustness | — | {50, 200} km | §6.9.2 |
| Population transform | — | log₁₀ | §6.9.2 |
| Min events per egg (§6.9.2) | — | 30 _(provisional; §9.4)_ | §6.9.2 |
| Min eggs for powered verdict | — | 20 _(provisional; §9.4)_ | §6.9.2 |
| Event categories | — | {broadcast_synchronous, diffuse_onset, scheduled_low_broadcast, unclassifiable} | §6.9.3 |
| Event-category rubric | — | `configs/event_category_rubric.md` | §6.9.3 |
| Event-category locked file | — | `data/auxiliary/event_category_locked.csv` | §6.9.3 |
| Min events per category | — | 30 _(provisional; §9.4)_ | §6.9.3 |
| Inter-rater κ floor | — | 0.6 | §6.9.3, §9.4 |
| Timing/archive metrics | — | missing-trial rate, out-of-bound rate, active-set churn | §6.9.4 |
| Battery MMD permutations | B | 10,000 | §6.9.4 |
| Spectral bands (exploratory) | — | 0.0011–0.01 / 0.01–0.1 / 0.1–0.5 Hz _(provisional; §9.4)_ | §6.9.6 |
| Signature attribution rules | — | precedence-ordered §7.7 rules 1–5 | §7.7 |
| Joint false-positive target | — | ≤ 0.10 | §7.7, §9.4 |
| Bonferroni fallback (battery) | — | α/4 = 0.0125 per primary test; α/5 = 0.010 for a base Outcome 8 | §7.7, §9.4 |
| Battery power target | — | ≥ 80% at α = 0.05 | §9.4 |
| Lagged-kernel lags (suppl.) | τ | {−300,−150,−60,−15,0,15,60,150,300} s | §7.8 |
| Sub-window scan width (suppl.) | — | 120 s | §7.8 |

_Constants marked provisional are subject to §9.4 tuning-set verification and may be raised (or the dependent test demoted) before lock, mirroring the existing table's tuning-selected values (c, effect-size threshold, block length)._

---

**End of pre-registration. Lock-in commit hash:** `<TBD at OSF registration>`
