# Adversarial review — response ledger

**What this is.** The project was put through a deliberately hostile, skeptical review — the posture being "assume the result is an artifact and hunt for the analytic choice that produced it." This ledger records, finding by finding, how each was dispositioned, verified against `main` at **c902b3e** (2026-07-14). It is the skeptic-facing companion to `docs/amendments.md`: the amendments *make* the changes; this ledger maps them back to the objections that motivated them.

**Scope.** The review ran in **three passes**: (1) philosophical coherence + mathematical correctness; (2) completeness + constant/calibration robustness; (3) code faithfulness. This ledger reconciles **all three passes in full** (Pass 1's inventory preserved in-session; Pass 2's and Pass 3's recovered and reconciled 2026-07-15, in their sections below). The Outcome-1-vs-Outcome-8 routing discrimination referenced in passing (Pass-3 finding 9) is **materially mitigated** by route (c)'s set-level Test-A power (`docs/phase6_diagnostics.md` 2026-07-12/13); its residual verdict-level measurement is logged owed below (follow-up 5).

**Bottom line (Pass 1).** Of the substantive findings: **18 resolved and verified on `main`**, **1 resolved on the Translation-A branch, now merged to `main`** (merge 32dfd48, 2026-07-15), **0 open**. Two items carry an archive-gated *measurement* tail (the era-uniformity check and, generally, any real-data confirmation), tracked under owed follow-ups; none blocks the calibration or alters a result, and all are pre-lock — no real-archive analysis has run.

---

## Resolved — verified on `main`

- **[CRITICAL] GCP-scale effect-size anchor mis-derived (F1).** The anchor read the GCP's per-*event* Z (≈ ⅓ σ) as a per-*second* correlation, omitting the √(T₀/2) time-aggregation factor and using N = 6 for a tens-of-eggs network — ~1,500× too large, and contradicting the project's own Study-2 figure. *Resolved by the whole anchor + route-(c) arc:* the two-quantity §6.8.7 bracket [ξ₀ = 4.26×10⁻⁵, ρ_w(N,T)] sourced from Bancel & Nelson 2008 / Bancel 2015 (hash-pinned, `docs/references/bancel_anchor_provenance.md`); the 80%-power criterion restated at the **event-set** level; and — because the corrected anchor exposed the primary test as α-level-powered — the §5.1 primary redesigned to the τ_s-scale sub-path expected signature, which restores set-level power to 0.95 at ρ_w and passes the §6.8.3 gate. Commits 021bb3a…c902b3e; `docs/pre_registration.md` §6.8.7/§5.1/§9.1/§9.2, `docs/amendments.md` 2026-07-10 & 2026-07-11, `docs/phase6_diagnostics.md`.

- **[SERIOUS] §6.8.4 XOR-ablation criterion empirically unachievable.** The symmetric level-1-null-on-(ii) clause fails under the locked cumsum path (AR variance inflation). *Resolved:* restated to the directional half-criterion actually enforced (amendment 2026-07-07), then re-verified under the sub-path construction — where it not only holds but is *sharper*, and partially restores the level-1-null property (`docs/phase6_diagnostics.md` 2026-07-13; commit 40292de). §6.8 item 4.

- **[SERIOUS] §7.7 signature-matrix vs attribution-rules contradictions.** Table/rule mismatches (O9 §6.9.4 cell; rule 5's unreachable example; rule 3 missing §6.9.4). *Resolved:* the attribution rules declared normative and the table regenerated from them (amendment 2026-07-08, commit b367121). Verified: precedence-ordered rules + the corrected table are present.

- **[SERIOUS] §9.4 carried a stale δ = 0.1 σ mean-shift anchor** contradicting the amended §9.2. *Resolved by the anchor amendment* (the pending-anchor marker resolves to the §9.2 set-level threshold). Verified: no "δ = 0.1 σ" reference remains in the pre-registration.

- **[SERIOUS] §7.2 combination rule referenced the removed Test E ("≥ 3 of {A,B,C,D,E}"); Tests C and D had no zone mapping.** *Resolved:* §7.2 rewritten as an exhaustive (A × B × C × D) truth table with explicit per-test zoning; the {A..E} form appears only as labelled superseded history (amendment 2026-07-08). Verified.

- **[SERIOUS] §7.1 decision zones did not partition** (p ≥ 0.20 with ES-CI-excluding-zero unclassified). *Resolved:* a fifth cell, "Inconclusive (power/estimation tension)," added with an explicit §7.2 treatment rule (amendment 2026-07-08). Verified present.

- **[SERIOUS] Outcome taxonomy not a partition + cross-document conflict** (O1 ∧ O4 co-satisfiable; pre-reg vs proposal §8 tree divergence). *Resolved:* a §7.4 precedence rule (strictly-larger satisfied-conjunct-set wins) plus a normative declaration that §7.4 governs the proposal tree, with a visible proposal erratum (amendment 2026-07-08). Verified.

- **[SERIOUS] Phase-4 enrichment null ignores diurnal/weekly periodicity; §9.3 first-crossing block rule blind to it; no control exercised the enrichment path.** *Resolved:* §9.3 changed to the sup-window rule; §6.6 gains a conditional time-of-day-preserving bootstrap; a new §6.8.5 enrichment control (null-path + two-generator) was added (amendment 2026-07-08, commit b3921ac). Verified.

- **[SERIOUS] Translation-B "frozen function" asserted without a committed artifact.** *Resolved:* the content-novelty measure is now a frozen spec on `main` — `docs/study2_translation_b_measure_spec.md` (commit a2f8f0c), including the Hellinger sampling-bias handling the review flagged (the (b-article) fixed-a\* subsample). Verified present.

- **[SERIOUS] §6.7 RBF-headline rationale mathematically wrong** ("an L2 distance between mean triples does not detect (v)" — false). *Resolved:* the incorrect necessity sentence was removed and the RBF headline rejustified as distributional-robustness (2026-06-25 characterisation correction). Verified: the wrong sentence is gone.

- **[MINOR–SERIOUS] Outcome 7 attribution keyed to an unspecified post-hoc Phase-6 procedure.** *Resolved:* the §6.8.6 genuineness gate now specifies the O6/O7 boundary mechanically (four pre-named axes, ≤10% admissibility, the R_s attenuation statistic; amendment 2026-07-08). Verified: §6.8.6 present.

- **[MINOR] XOR scoping — phase-locked period-2 masks give a sign-balanced pairwise route mimicking Outcome 8.** *Resolved:* a "What XOR does *not* cancel" preamble correction plus the new §6.9.9 mask-family-resolved coordinate (amendment 2026-07-08). Verified both present.

- **[NITPICK] amendments.md generator-(v) prose: odd-N zero-loading unit-variance claim wrong.** *Resolved:* a "Construction correction (2026-07-07)" note records the per-egg √(1−lᵢ²) scale the code actually uses. Verified present.

- **Named minors, all verified fixed:** §2.2 "hypergeometric /" leftover (gone); §12 "everything in this document" overclaim (reworded to exclude the labelled-exploratory items); §7.8-A1 window grid mis-attributed to "Test D" (now explicitly "Test A's locked window set, §5.3 — **not** Test D"); §5.1 "2D path" vs the implemented 4-channel construction (now the 4-channel/1364-dim construction, since further amended to sub-path).

- **[MINOR] "Characteristic / universal / statistic-free" rhetoric vs the deployed truncated statistic (2026-07-14).** *Resolved:* a §7.8 scope entry **D1 — Finite signature-truncation order** now records that the primary is a finite-depth moment projection (universality is asymptotic in L), with the locked multi-depth reporting L ∈ {4, 5, 6} as its finite-order robustness; a proposal erratum retires the stale raw-Kⁿ level-decomposition description in favour of the M_b / D² pair. `docs/pre_registration.md` §7.8-D1; `docs/proposal_v2.tex` §exploratory-coupling.

- **[MINOR] `gcp3_exploratory_design_notes.md` mischaracterised Study 1's primary (2026-07-14).** *Resolved:* the "aggregated φ-MMD / MMDAgg-finite IS the right primary" line corrected — Study 1 selects and locks a single tuning-set c (§9.1; c = 0.5), it does not aggregate over c.

- **[SERIOUS] §7.6 level-share threshold recalibration — the level-1 rule did not survive route (c) (F2) (2026-07-14).** The 2026-07-07 rule routed the mechanistic read on the level-1 share (> 60% directional / < 40% correlation), a mapping inherited from the whole-window signature where a network mean shift lands at level 1. *Resolved:* the direct F2 measurement (`scripts/study1_level_share_directional.py`, commit 61889e7; `docs/phase6_diagnostics.md` 2026-07-14) showed the §5.1 sub-path construction moves a directional effect **off** level 1 — level-1 share ≈ 0 for **both** a network mean shift and inter-egg correlation — so the level-1 rule was a whole-window artifact (its directional branch unreachable). §7.6 is re-based on the **level-2 share** (correlation / Bancel–Nelson → Outcome 4/1) and the **top-level level-5 share** (surviving directional shift → Outcome 12), with §9-calibrated anchor-gated cuts, the c = 1 shares retained alongside, and the level-5 directional branch explicitly graded weaker (noisiest coordinate). Amendment 2026-07-14 (§7.6, §7.4-O12/O4, Appendix A). A genuine cross-amendment interaction — route (c) silently invalidated §7.6's level-1 discriminator — now closed.

- **[SERIOUS–MINOR] Era / epoch exchangeability — disclosure added (F10) (2026-07-15).** Study 1's pooled permutation null (§6.1/§6.2, Phase 5) rests on §4.5 matching that fixes season / time-of-day / day-of-week / egg-count but **not acquisition era or egg-identity**, and the §6.8 item-2 shuffled-event control validated null-uniformity only *within* the 1998–99 tuning era; Study 2's aggregate sweep arm lacks the roster-epoch strata its §15 correlation arm has. *Resolved (disclosure half):* a §7.8-D2 scope entry now records the cross-era exchangeability assumption, its calibration risk (the §15 "permutations mixing roster compositions" miscalibration, transposed), the validation gap, and three named mitigations — a measured era-uniformity check, the §15 roster-epoch-augmented matching template (metadata-before-values), and within-matched-block permutation as an alternative primary — plus a §4.5 pointer. Amendment framing: disclosure + deferred measurement, not a redesign. *Archive-gated tail:* the measured era-uniformity check runs on main-set-era null windows when the archive returns (owed follow-up 2).

---

## Resolved via the Translation-A branch (merged to `main` 2026-07-15)

- **[MINOR] Translation-A's exchangeability rationale error (F19)** — the claim that within-stratum permutation is "exchangeable only if scores are stratum-flat." *Fixed on branch `study2-translation-a`* (commit 088e891, "correct the F19 exchangeability claim") and **now on `main`** (merge **32dfd48**, 2026-07-15). The same branch's label sweep (088e891/ae41b4d) also landed the enriched→associated rename that addresses Pass-3 finding 13.

---

## Open — recommended actions

*None open (Pass 1).* Every Pass-1 finding above is resolved on `main` or on the Translation-A branch. What remains is **owed** work, not open findings: the archive-gated *measurement* tails (below) and the Pass-2 / Pass-3 reconciliation.

---

## The review's "checked-and-sound" list still stands

The review separately verified a large body of mathematics as correct under adversarial checking — the equicorrelation / sign-balanced algebra, the Marchenko–Pastur usage and numbers, the App B backbone and Tier-1 stratified moments, the φ-scaling ⇔ path-scaling equivalence, Test B's level additivity + max-statistic FWER, Phipson–Smyth applied consistently, the XOR independent-mask reasoning, and the structural blinding tests. None of the resolutions above disturbed any of that; the route-(c) work in particular reused those verified pieces (the analytic moments, the permutation scaffolding, the φ-as-reweighting argument) verbatim.

---

## Owed follow-ups (summary)

1. ~~§7.6 recalibration amendment~~ — **done 2026-07-14**: the F2 measurement showed the level-1 rule is a whole-window artifact (level-1 ≈ 0 for both mechanisms under route (c)); §7.6 re-based on the level-2 (correlation) / level-5 (directional) shares, amendment 2026-07-14.
2. ~~Era/epoch exchangeability disclosure~~ — **disclosure done 2026-07-15** (§7.8-D2 + §4.5 pointer). The **measured** era-uniformity check on main-set-era null windows remains archive-gated (runs when the archive returns); the §15 roster-epoch matching and within-matched-block permutation are the named ready mitigations if it fails.
3. ~~Proposal erratum + §7.8 truncation-scope note (F16); one-line gcp3 primary-line fix (F17)~~ — **done 2026-07-14** (§7.8-D1, proposal erratum, gcp3 line).
4. ~~Pass-2 and Pass-3 reconciliation~~ — **both done 2026-07-15** (Pass 2: 17 stale-resolved, 3 minor cleared. Pass 3: 11 stale-resolved, 1 minor logged-owed, 2 branch-scoped, 2 nitpicks; sections below). Pass 3 **discharged** the Pass-2 carry-forward on `run_outcome8_control`'s three poles (verified sound); the §9.2 `mean_mmd_grid` interpolation and §6.9.4 churn normalisation were **verified sound 2026-07-16** (Pass 3 section — the confirmatory threshold is measured not interpolated; churn normalisation is scale-immaterial to the verdict).
5. **Verdict-level {1 vs 8} discrimination at set scale (Pass-3 finding 9)** — the Outcome-8 control validates routing on the deterministic aggregate-variance-ratio proxy, not the live Test-A verdict, with the invisibility pole at c = 1. Route (c)'s restored set-level Test-A power (0.95 at ρ_w) materially mitigates the routing-leakage (true-(ii) + underpowered per-window Test A → looks like Outcome 8), but a **set-level verdict-level 1-vs-8 discrimination through the Outcome-8 control (at the selected c) is owed**; `event_set_calibration` / `study1_event_set_calibration.py` is the machinery. §6.8(v) is deliberately left untouched until that measurement runs (2026-07-15 decision). **Ran 2026-07-18 (clean O8 window absent — the pre-committed reported-finding branch); §6.8(v)/§7.4 updated via the 2026-07-19 B-lite amendment (direction-of-shift disclosure; sign-aware routing recorded as deferred). Owed item 5 fully closed.**

---

## Pass 2 — Completeness & Constant/Calibration Robustness (reconciled 2026-07-15)

**How reconciled.** Pass 2's 20-finding inventory was verified against `main` at HEAD, not against the (stale) line numbers it cites. **The review ran against a pre-2026-07-08 checkout** — before the amendment batch that closed most of Pass 1 — so **17 of 20 findings were already resolved**; **3 MINOR doc-hygiene items were genuinely live and are cleared in the same commit as this entry.** No CRITICAL or SERIOUS finding survived; none blocked a result; all pre-lock.

**Stale — already resolved on `main` (verified in situ):**

- **F1 (CRITICAL) — anchor 0.067 vs §15's 10⁻⁴–10⁻³** = Pass-1 F1. `0.067` retired to `RETIRED_REALISTIC_RHO`; the live constant is `DEFAULT_REALISTIC_RHO = rho_window_equivalent(30, 900)` = ρ_w; `phase5_diagnostics.md` carries the 2026-07-10 correction pointer; §6.8.7 derives the error; §15's figure is **vindicated** (ρ_w = 5.4×10⁻⁴ ∈ 10⁻⁴–10⁻³).
- **F2 (CRITICAL) — gate 0.5 / select 0.1.** The confirmatory calibration moved to `event_set_calibration.py` (gate at ρ_w; two-pass c-selection at ρ\*₍c₌₁₎); §9.1 explicitly retires the fixed ρ = 0.1 point. `power_sweep`'s 0.5/0.1 are the whole-window **echo**, not a confirmatory path.
- **F3 (CRITICAL) — Translation-B spec uncommitted.** `docs/study2_translation_b_measure_spec.md` is on `main` (Hellinger-bias handling + prefix-collapse rule); the review's zero-grep reflects its checkout.
- **F4 (CRITICAL) — Outcome-8 battery powerless + XOR pairwise.** §6.9.9 mask-family coordinate; the §6.9 preamble's "cancellation is marginal/aggregate, **not** pairwise" correction + the "does not cancel" note; §7.7 scope ("§6.9.1–4 uninformative for a base Outcome 8 → routes through §6.9.9 / §7.5").
- **F5–F14, F16, F17, F20 (SERIOUS / MINOR)** — all present on `main`: §6.8.5 enrichment control + `phase4_enrichment_control.py` + aggregator marker (F5); §6.8.6 genuineness gate (F6); §7.2 exhaustive A×B×C×D zoning for Tests B/C/D + §6.7 Phase-5 joint-RBF ES floor 2.82×10⁻³ (F7); §6.8.4 directional + §7.6 re-based (F8); §9.3 sup-window rule (F9); δ = 0.1σ removed (F10); §7.4 precedence (F11); Test E removed / §7.2 rewritten (F12); §7.3 extended to null/inconclusive branches (F13); §5.1 4-channel/1364-dim (F14); §9.1 2-SE tie rule + auditable power spread (F16); §5.2 override-file disclosure (F17); the §6.9 exclusion **table** with the honest *"reason not recorded pre-review"* marker + "Limits of enumeration" (F20 — the review's requested soften-the-promise, already done).

**Live — cleared in this commit:**

- **F15 (MINOR) — enrichment constants.** k = 500 / ≥ 10× base rate / p < 0.01 carried no stated principle, and §6.6 was silent on holdout scope. *Cleared:* a §6.6 "Constant rationale" note — k = 500 = order of the main-set event count M; 10× = a pre-frozen large-effect bar; p < 0.01 = the §6.8.5 control's Type-I nominal (thresholds coincide); the variance-norm holdout is not excluded from ranking (matches the code). The power-vs-k curve was already a §6.8.5 deliverable.
- **F18 (MINOR) — §11 status inconsistency.** The auxiliary table marked `device_family_mapping.yaml` / `event_category_rubric.md` "committed" while the same section's prose lists them "not yet present" / "in preparation." *Cleared:* the two table rows now read "committed at lock-in *(pre-lock: pending — status below)*." (Authoring the rubric remains a real pre-lock task, tracked as "in preparation.")
- **F19 (MINOR) — headline-cell rationale.** No recorded reason for L\* = 5 / T\* = 900 s or the {2..6} → {4, 5, 6} tightening. *Cleared:* a design-notes entry (2026-07-15) — depth bounded by CPU-tractable feature dim while admitting a top level above the level-2/4 coordinates; the tightening drops shallow depths that cannot resolve the correlation (level 2) and directional (top) reads with headroom; T = 900 s balances sub-path replication against baseline availability. Disclosure only; freeze + all-cell reporting already mitigated the inference risk.

**Part C ("checked-and-sound", 14 items) stands** — amendment discipline, the Outcome-8 control, aggregator machine-visibility, blinding, the anomaly-scan numerics, the Study-2 constant discipline, threshold uniformity — nothing above disturbs it. **Pass-3 carry-forwards named by the review:** the §9.2 threshold interpolation over `mean_mmd_grid`, §6.9.4's churn normalisation, that `run_outcome8_control` implements the amendment's three poles, and a domain-expert read on the physical plausibility of a slow common-mode δ(t) reaching multiple eggs (the §6.9.9 route is structural, unquantified). The F1 √(T/2) convention the review flagged for an expert is **resolved** (the §6.8.7 derivation).

**Bottom line (Pass 2):** 17 stale-resolved · 3 minor cleared · **0 open.**

---

## Pass 3 — Code Faithfulness (reconciled 2026-07-15)

**How reconciled.** Pass 3's 16 findings + 6 verify-or-refute verdicts were checked against `main` at HEAD. Its "checked-and-sound" list shows it ran **after** the M_b amendment chain (2026-06-24/25) but its findings describe state **before** the 2026-07-07 batch and the anchor/route-(c) arc — a mid-arc checkout. So, as with Pass 2, the doc-lag exposures it flags were closed by the same later work: **11 stale-resolved, 1 genuinely-live MINOR (logged owed, not doc-touched), 2 branch-scoped (arrive with the Translation-A merge), 2 nitpicks.** Gates were independently re-verified green (ruff/mypy clean; pytest 1209 passed / 10 xfailed).

**The meta-verdict is strongly positive and stands on current `main`:** the code is faithful to the amended spec. Pass 3 verified — deeply, not by spec-mapping — that **Phase 5 is genuinely on M_b end-to-end** (the most-feared failure, a live stale signature-Gram, **did not materialise** — it is dead outside its own test); the "same code" pledge is literal (`correlation_matrix` serves §15 and Phase 5); Tests A/B/D and generators (i)–(v) match their specs; the Outcome-8 control implements the corrected 2026-06-25 logic (this **discharges** the Pass-2 carry-forward on `run_outcome8_control`'s three poles); aggregator severities are right; blinding is real (import-graph BFS + AST attribute bans + one-unblinder); φ-scaling is Phase-3-only; archive gating raises loudly; no `data/`/`results/` is tracked.

**Stale — resolved on `main` (verified in situ):**

- **F1-code (CRITICAL) — power anchor in code.** `DEFAULT_REALISTIC_RHO = rho_window_equivalent(30, 900)` (0.067 → `RETIRED_REALISTIC_RHO`); the confirmatory gate/selection moved to `event_set_calibration.py` (set-level, ρ_w / ρ\*); `power_sweep` is annotated as the whole-window echo pointing there.
- **F2 (SERIOUS) — §6.8.4 null clause / missing amendment.** The amendment the review says "has not been written" was written 2026-07-07 (directional criterion) and re-verified under the sub-path construction 2026-07-13.
- **F2b (SERIOUS) — §7.6 c-dependent fork.** §7.6 flagged provisional (07-07) then re-based on the level-2/level-5 shares (07-14); unscaled (c = 1) shares reported alongside.
- **F9 (SERIOUS) — refuted §6.7 RBF-vs-L2 clause.** Gone, and soundly rejustified: §6.7 now reads *"the RBF joint kernel is the headline not because a linear statistic would miss Outcome 8 — it would not — but for distributional robustness"* — exactly the complementarity fix requested. (Pass-1's "the wrong sentence is gone" was correct; Pass 3's checkout predates the removal.)
- **F6 (SERIOUS) — dead network/matrix.py claiming §6.7.** Re-docstringed *"Phase-5 signature-Gram kernel matrix — **retired** (kept for provenance)"* with the 2026-06-24-amendment cross-reference.
- **S5 (SERIOUS) — stale C⁽¹⁾/cosine labels + two retired-characterisation docstrings.** Swept: no C⁽¹⁾/cosine labels remain on `power_sweep`/`aggregator`/`uniformity` (the `phase5`/`statistics` "cosine" refs are the legitimate D² and correctly-labelled-retired ones); the flagged docstrings now say e.g. *"not a (retired) 'offdiag weak'"*.
- **findings 7, 8, 10, 12, 14 (MINOR / NITPICK)** — §6.8 "all four required to pass" replaced by the demote-vs-block distinction the aggregator implements (7); §9.1 Type-I source folds into the resolved F1 (8); `registered.yaml` disclaimed "correctly absent" pre-lock, `justfile` likewise (10); the amendments.md (v) √(1−lᵢ²) "Construction correction (2026-07-07)" is present (12 / F14); `test_d` says "12 perturbations" and the 23 h block-length slack is documented in §9.3 (14).

**Live — logged owed (per the 2026-07-15 decision, not doc-touched):**

- **finding 9 (MINOR) — Outcome-8 discrimination control validates on a proxy axis.** `run_outcome8_control` (whole-window `power_sweep`, still consumed by the aggregator) validates the {1,6,8} routing against the **deterministic aggregate-variance ratio** as its aggregate-visibility ground-truth, not the live Test-A verdict, and runs the invisibility pole at `_OUTCOME8_C = 1.0`. Defensible when Test A was whole-window/α-powered; but route (c) restored **set-level** Test-A power (0.95 at ρ_w), so the verdict-level 1-vs-8 split now works at set scale and the control was not re-pointed at it. Core routing-leakage materially mitigated by route (c); a set-level verdict-level 1-vs-8 discrimination through the O8 control (at the selected c) is owed → **owed follow-up 5.** §6.8(v) deliberately left untouched until it runs.

**Branch-scoped — now landed via the Translation-A merge (32dfd48, 2026-07-15):**

- **finding 11 = Pass-1 F19** — the within-stratum exchangeability rationale (3 locations) — fixed on-branch (088e891), **now on `main`**.
- **finding 13 (NITPICK)** — the two-sided |ρ| verdict named a strong *negative* association "enriched"; the branch's 088e891/ae41b4d label sweep renamed enriched→associated (and the complement zone), **now on `main`**.

**Nitpicks:**

- **finding 15 (NITPICK)** — the blinding guards enforce import/attribute paths (accident-proof) but would not catch `getattr(u, "salience")` or a raw events-CSV read (not adversary-proof). Genuine; a one-sentence scope acknowledgment in the blinding docs is the fix — **done 2026-07-19**: §3.2 gains the accident-guard-not-adversarial-sandbox scope paragraph (covering the Study-2 salience-blinding AST guard by reference), matching the acknowledgment the enforcement tests already carry in their docstrings.
- **finding 16 (NITPICK)** — the sup-envelope studentization is leading-order not exact; negligible at B = 10⁴ and already bounded by `test_sup_envelope_is_level_alpha`. **No action.**

**Deferred deeper-verification wants — checked 2026-07-16, both CONFIRMED SOUND (no defects, no code change):**

- **§9.2 threshold interpolation.** `mean_mmd_grid` lives only in the **retired** `power_sweep` (whole-window echo, non-confirmatory). The confirmatory §9.2 threshold (`event_set_calibration.run_threshold_batch`) is **measured, not interpolated** — the median of a fresh 200-replicate batch at ρ* (`grid=[rho]`; + IQR, rejection rate, level shares). The only interpolation in the live path is ρ* itself (`interpolate_crossing`): log-linear first-upward-crossing with `p_lo < target ≤ p_hi` guaranteed (i is the *first* crossing, so `powers[i-1] < target`), the grid-floor case flagged `at_grid_floor=True`, and a never-crossing curve returning `None` (the §9.2 deliverable-(b) failure — reported, never extrapolated). Sound.
- **§6.9.4 churn normalisation.** churn = transitions / (n_seconds × mean_active) = transitions / active-egg-seconds (algebraically `valid_mask.sum()`); `transitions = |diff(valid_mask, axis=0)|.sum()` counts each online↔offline flip once; normalised for both window length and network size, with transient/blinky eggs scoring high as intended (guards handle n_seconds<2 and empty windows). More: it is **scale-immaterial to the verdict** — the joint 3-vector MMD is coordinate-standardised (`_standardise_pooled`, pooled mean/std, zero-variance coordinates passed through unscaled) and the per-metric MMD is a single-coordinate permutation test (p-value invariant to any positive scaling), so the normalisation constant affects only churn's descriptive value, never validity or a p-value. Sound.

The reviewer's F2b share-distortion-magnitude want is substantially addressed by the directional-share measurement (the level shares are now measured at c = 0.5 and c = 1; `phase6_diagnostics.md` 2026-07-14).

**Bottom line (Pass 3):** 11 stale-resolved · 1 minor logged-owed · 2 branch-scoped · 2 nitpicks · **0 open on `main`** (finding 9 is a pre-lock owed measurement, not a defect in a result).
