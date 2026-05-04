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

Test statistic: hypergeometric / block-bootstrap enrichment p-value at k = 500 (§6.6). Calibration: block bootstrap with block length determined on tuning set (§9).

### 2.3 Secondary hypotheses

- **H₀ˡᵉᵛᵉˡ_n** for n ∈ {1, ..., L}: the level-n contribution to MMD² between event and baseline distributions is zero. Tested via the level-decomposed MMD (Test B, §6.2). Family-wise error controlled by max-statistic permutation across levels.
- **H₀ᶜˡᵃˢˢ:** truncated-signature features cannot discriminate event from non-event paths above chance. Tested via L2-regularised logistic regression with nested 5×5 cross-validation (Test C, §6.3).
- **H₀ʷⁱⁿᵈᵒʷ:** the supervised MMD test result is robust to small perturbations of event window boundaries. Tested via Test D (§6.4).
- **H₀ᵉˣᵖ:** signal magnitude in Nelson-selected events equals signal magnitude in other-selected events. Tested via Test E (§6.5).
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

The full GCP raw archive (1998-08-01 through 2015-12-31), downloaded from `https://noosphere.princeton.edu/extract.html` under the GPL licence. The associated Hypothesis Registry of formal events is downloaded from the same source.

### 4.2 Inclusion and exclusion

- Trials flagged as "rotten egg" by the GCP's published criteria are excluded.
- Out-of-bound trials (trial sum > 145 or < 55) are flagged but retained, per GCP convention. A sensitivity analysis with these trials excluded is run as a robustness check (§8).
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

### 4.4 Sample size

The main set contains the majority of the GCP's 500+ formal events. No power analysis is performed to set an event count threshold; the available number of events is fixed by the archive. Synthetic-injection power analysis (§9.2) determines the effect size at which the test achieves 80% power and reports observed effect sizes against this benchmark.

### 4.5 Baseline matching

For each event, baseline paths are sampled from non-event periods matched on:

1. Time-of-day (within ±1 hour of event start).
2. Day-of-week.
3. Number of active eggs (within ±2 of the event's active-egg count).
4. Calendar season (within ±45 days).

For each event, **N_baseline = 10** matched baseline windows are drawn at random from the pool of non-event periods satisfying all four criteria. If fewer than 10 matches exist, the maximum available are used and the event is flagged in a sensitivity analysis stratum.

---

## 5. Variables

### 5.1 Path construction (deterministic)

For each window of duration T with N active eggs, the multivariate path is constructed as follows (proposal §5.1 Phase 2):

1. **Z-score normalisation:** zᵢ(t) = (xᵢ(t) − 100) / √50 for each egg i and second t.
2. **Cumulative sum:** Sᵢ(k) = Σ_{t ≤ k} zᵢ(t).
3. **Time augmentation:** append a normalised time coordinate τ(k) = k / T.
4. **Lead-lag transformation:** apply Morrill et al. (2021) lead-lag, producing a 2D path per egg.
5. **Piecewise-linear interpolation** between samples.

For the supervised tests (Phase 3), the **network path** Z_net(t) = (1/√N) Σᵢ zᵢ(t) and its cumulative integral are constructed as a single 2D path per window.

For Phase 5, individual egg paths are retained and pairwise signature kernels are computed.

### 5.2 Event windows

Each event window is the start time, end time, and analysis recipe as specified in the GCP Hypothesis Registry, with no modification.

### 5.3 Window sizes for Test A

Test A is run at fixed window durations T ∈ **{60 s, 300 s, 900 s, 3600 s}**, regardless of the registry-specified event duration. For events shorter than 3600 s, the longest available window centred on the event is used; this case is reported but does not change the locked window set.

---

## 6. Analysis Plan

### 6.1 Test A — Truncated signature MMD (primary supervised test)

For each window size T ∈ {60, 300, 900, 3600} seconds and each truncation depth L ∈ {4, 5, 6}:

1. Compute truncated signatures S^{≤L}(X) for all event paths and matched baseline paths using `iisignature`.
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

Truncated signatures S^{≤L}(X) at L = 5 are used as features for L2-regularised logistic regression. Performance is measured by AUC under nested 5 × 5 cross-validation. Chance-level performance (95% CI of AUC contains 0.5) constitutes evidence consistent with H₀ˢᵘᵖ.

Also reported: per-level AUC using only the level-n signature features for n ∈ {1, ..., 5}.

### 6.4 Test D — Window robustness

For each event, Test A is re-run at the same depth L = 5 and kernel (linear) under systematic boundary perturbations:

- Start time shifts: ±1, ±5, ±15, ±30 minutes.
- Duration changes: ±25%, ±50%.

The MMD² statistic and p-value are plotted as functions of perturbation. A genuine signal produces a smooth, slowly-varying curve centred on the registered window; sharp sensitivity is flagged as window-fragility.

**Window-robustness criterion:** the Test A result is robust if the p-value remains in the same decision zone (§7.1) under all 9 perturbations.

### 6.5 Test E — Experimenter-selection replication

The event set is partitioned into:
- Nelson-selected events: events whose registry attribution is to Roger Nelson.
- Other-selected events: all remaining events.

Test A is run on each subset independently with the same locked parameters. The **effect-size difference** between the two subsets (Δ = MMD²_Nelson − MMD²_other) is reported with a 95% bootstrap confidence interval over events.

A sub-sample power adjustment is applied: if the other-subset Test A is null but its sample size yields < 80% power to detect an effect of magnitude MMD²_Nelson, the result is reported as **underpowered null**, not as evidence of selection effect.

### 6.6 Phase 4 — Unsupervised anomaly scan

Sliding windows of duration **T = 900 s** with stride **300 s** cover the full archive. For each window:

1. Compute the truncated signature S^{≤5}(X) of the network path.
2. Compute the SigMahaKNN anomaly score (Shao et al. 2023): variance-norm-weighted k-nearest-neighbour distance in signature feature space, with **k = 50** nearest neighbours and the variance norm computed on a holdout 10% of windows sampled uniformly from the main set.

Windows are ranked by anomaly score (descending). Event labels are merged **only after the ranking is finalised**.

Enrichment test:
- **k = 500** top-ranked windows.
- Test statistic: number of registered events whose registry-specified window overlaps any top-k window.
- Null calibration: **block bootstrap** with block length selected per §9.3, B = 10,000 resamples.
- Decision criteria: bootstrap p < 0.01 **and** precision-at-k ≥ 10 × the base rate of events in the archive.

### 6.7 Phase 5 — Cross-egg network-correlation analysis

For each event window and matched baseline:

1. Compute pairwise truncated-signature linear-kernel values k_{ij} = ⟨S^{≤5}(Xᵢ), S^{≤5}(Xⱼ)⟩ between all egg pairs (i, j).
2. Form the kernel matrix K and extract three summary statistics: off-diagonal mean, spectral radius, participation ratio.
3. Treat the triple as a feature vector per window.

Apply the same MMD framework (B = 10,000 permutations) to the distribution of these feature vectors between event and baseline windows. Report p-values for each summary statistic individually and for the joint MMD on the triple.

### 6.8 Phase 6 — Controls and validation

The following controls are run **before** any main-set analysis. All four are required to pass for the main analysis to proceed:

1. **Pseudorandom control.** Run Phase 3 Test A on the GCP's algorithmic pseudorandom dataset over the tuning-set date range. Required: empirical p-value distribution is uniform on [0, 1] under K-S test at α = 0.05.
2. **Shuffled-event control.** Apply the tuning-set event windows to randomly permuted dates within tuning. Required: empirical p-value uniform under K-S at α = 0.05.
3. **Synthetic injection.** Inject mean shifts δ ∈ {0.01, 0.05, 0.1, 0.3, 0.5} σ into Binomial(200, 0.5 + δ/200) data. Required: power curve monotonically increasing in δ; power at δ = 0.5 ≥ 0.80.
4. **XOR ablation.** Synthetic data with (i) pure marginal bias and (ii) pure temporal correlation. Required: level-1 MMD detects (i) but is null on (ii); level-2+ MMD detects (ii).

Any control failure triggers the contingency in §10.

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

### 7.2 Combination rules across Phase 3 tests

| Combined verdict | Definition |
|------------------|------------|
| **Strong rejection** | ≥ 3 of {A, B, C, D, E} in clean rejection, including Test A |
| **Suggestive confirmation** | Test A clean rejection + ≥ 2 marginal in others, **or** Test A marginal + ≥ 2 other clean rejections |
| **Suggestive null** | Test A clean null + clean null or indeterminate in all others |
| **Inconclusive** | Any pattern not matching the above |

Inconclusive results are reported as such; no claim in either direction is made.

### 7.3 Replication-set rule

If the main analysis reaches **strong rejection**, the replication set must show at least **suggestive confirmation** for strong rejection to stand as the final conclusion. Otherwise the conclusion is downgraded to suggestive confirmation. If the main analysis reaches suggestive confirmation, the replication set is reported alongside but does not upgrade the claim.

### 7.4 Named outcomes

The following are the recognised outcomes (per proposal §7.2). The primary tests must place the result in **exactly one** named outcome for it to be reported as such; otherwise §7.5 applies.

1. **Strong confirmation** — supervised strong rejection + window-robust + Phase 4 enrichment significant + Phase 5 matrix-level signal + experimenter disparity reduced.
2. **Full null** — all tests clean null; original Stouffer Z = 7.31 nonetheless reproduced on the same cleaned data.
3. **Fragile signal** — supervised marginal/rejection that fails Test D window robustness or fails Phase 4 enrichment.
4. **Signal in higher-order structure (XOR-compatible)** — level-1 MMD null but level-2+ rejects (per §7.6 interpretation rule).
5. **Experimenter-selection isolated** — Nelson-subset clean rejection + other-subset clean null with adequate power + Δ effect-size CI excludes zero.
6. **Event-independent anomaly structure** — Phase 4 identifies anomalous periods that do not enrich for events.
7. **Individual-path signal without inter-egg coordination** — Phase 3 rejects but Phase 5 matrix-level null.
8. **Apparent signal traced to instrumental confounds** — Phase 3 rejects but post-hoc Phase 6 diagnostics identify the rejection as driven by a subset of windows with unusual instrumental characteristics.

### 7.5 Mixed and unanticipated patterns

The named outcomes do not exhaust the possible joint result patterns. Per proposal §7.1:

- Joint patterns falling cleanly into one named outcome are reported under that interpretation.
- Joint patterns falling between or mixing named outcomes are reported as **"mixed patterns"** with explicit post-hoc discussion clearly labelled as such. No fitting of mixed results into the nearest named outcome.
- Joint patterns not anticipated by any named outcome are reported as **"unanticipated patterns"** with full description and exploratory interpretation explicitly labelled.

The distinction between primary (pre-registered) decisions and interpretive (post-hoc) discussion is maintained throughout the final paper.

### 7.6 Level-decomposition interpretation rule (conditional on rejection)

If Test A rejects, the level-decomposition (Test B) is interpreted as follows:

- Level 1 contributes **> 60%** of MMD²_{≤5} → consistent with field-consciousness mean-shift model; contradicts Bancel's XOR-cancellation argument.
- Level 1 contributes **< 40%** → consistent with temporal-structure model surviving XOR.
- Otherwise → reported as "total MMD elevated, no single level dominant"; no mechanistic claim.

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

On the tuning set with synthetic mean-shift injection at δ = 0.1 σ (the proposal's reported per-event effect size), evaluate Test A power at c ∈ {1.0, 1.5, 2.0, 3.0}. Select the c that maximises power subject to the constraint that Type-I error under the pseudorandom control (§6.8) remains below 0.05. The selected c is locked.

### 9.2 Synthetic-injection effect-size threshold

The effect-size threshold for the "clean rejection" zone (§7.1) is set as the MMD² value at which Test A achieves 80% power on synthetic-injection at δ = 0.1 σ on the tuning set. This number is locked at calibration.

### 9.3 Block-bootstrap block length for Phase 4

The block length for the Phase 4 enrichment block bootstrap is selected on the tuning set such that the bootstrap reproduces the autocorrelation structure of the anomaly-score time series. The first lag at which autocorrelation drops below 0.1 is used as the block length, capped at 24 hours. The selected length is locked.

---

## 10. Contingencies for Calibration Failure

- **Phase 6 control fails (§6.8).** The corresponding phase is **demoted** to exploratory supplementary analysis. Its results are reported descriptively, not inferentially. The named outcomes that depend on the demoted phase are correspondingly modified (e.g., Outcome 1 without the Phase 5 component if Phase 5 is demoted). The demotion is recorded in `docs/amendments.md`.
- **Phase 4 block bootstrap fails calibration.** Phase 4 enrichment p-values are reported with an explicit calibration caveat and are descriptive only; Outcome 6 requires stronger descriptive evidence than a formal p-value.
- **Test B level permutations correlated across levels.** Family-wise error control switches from max-statistic permutation (specified in §6.2) to Bonferroni; this change does not require an amendment as both are pre-specified alternatives.
- **Any other calibration failure** discovered during tuning triggers a formal amendment to this document, dated and justified, before any main-set analysis runs.

---

## 11. Reproducibility

- All code, configurations, and intermediate results released as an open-source repository at `<URL TBD>` under a permissive licence.
- A single command (`just reproduce-all`) regenerates every figure and table in the final paper from the raw GCP archive on a single laptop CPU.
- The reproducibility seed `gcpsig.config.RNG_SEED` is fixed and committed; all randomness flows through it.
- The git commit hash at the moment of OSF lock-in is recorded at the top of this document.
- Phase 1 data integrity check: the published Stouffer Z = 7.31 must be reproduced from the cleaned archive within rounding tolerance; failure to reproduce triggers a Phase 1 hold and an amendment.

---

## 12. Boundary Between Confirmatory and Exploratory

**Confirmatory** (everything in this document): the hypotheses in §2, the tests in §6 with the parameters in Appendix A, the decision criteria in §7, the calibration steps in §9, and the named outcomes in §7.4.

**Exploratory** (anything else, must be explicitly labelled): post-hoc stratifications not specified in §8, alternative truncation depths beyond {4, 5, 6}, alternative window sizes beyond those in §5.3, supplementary analyses using untruncated PDE-kernel methods, exploration of any specific events or event categories not pre-specified, any analysis suggested by inspection of the main-set results.

The line between the two is **maintained explicitly in the final paper.** Every claim is labelled as confirmatory or exploratory.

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
| Decision zone — clean rejection | — | p < 0.005 AND ES > threshold | §7.1 |
| Decision zone — marginal | — | 0.005 ≤ p < 0.05, or p < 0.005 with low ES | §7.1 |
| Decision zone — indeterminate | — | 0.05 ≤ p < 0.20 | §7.1 |
| Decision zone — clean null | — | p ≥ 0.20 AND ES CI contains 0 | §7.1 |
| Effect-size threshold | — | _selected on tuning set, see §9.2_ | §7.1 |
| Level-1 dominant threshold | — | > 60% of MMD²_{≤5} | §7.6 |
| Level-1 minor threshold | — | < 40% of MMD²_{≤5} | §7.6 |
| Tuning set | — | 1998-08-01 to 1999-12-31 | §4.3 |
| Main set | — | 2000-01-01 to 2014-12-31 | §4.3 |
| Replication set | — | 2015-01-01 to 2015-12-31 | §4.3 |
| Reproducibility seed | RNG_SEED | _fixed at lock-in_ | §11 |

---

**End of pre-registration. Lock-in commit hash:** `<TBD at OSF registration>`
