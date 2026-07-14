# Adversarial review — response ledger

**What this is.** The project was put through a deliberately hostile, skeptical review — the posture being "assume the result is an artifact and hunt for the analytic choice that produced it." This ledger records, finding by finding, how each was dispositioned, verified against `main` at **c902b3e** (2026-07-14). It is the skeptic-facing companion to `docs/amendments.md`: the amendments *make* the changes; this ledger maps them back to the objections that motivated them.

**Scope.** The review ran in **three passes**: (1) philosophical coherence + mathematical correctness; (2) code faithfulness; (3) constant-robustness. This ledger reconciles **Pass 1 in full** (its inventory is preserved in-session and below). Passes 2–3 were delivered as reports and are **not tracked in the repository**; one Pass-3 item that is referenced in passing — the Outcome-1-vs-Outcome-8 routing discrimination ("Pass-3 finding 9") — was in fact addressed by the event-set calibration engine (which now measures that routing at honest scale; `docs/phase6_diagnostics.md` 2026-07-12/13). A full Pass-2/Pass-3 reconciliation is **owed** and needs those passes' finding lists recovered from their sessions.

**Bottom line (Pass 1).** Of the substantive findings: **16 resolved and verified on `main`**, **1 resolved on the unmerged Translation-A branch** (arrives with its merge), **2 open** — the §7.6 threshold recalibration (substantive; being finalized data-backed, 2026-07-14) and the era/epoch exchangeability disclosure. **No open finding blocks the calibration or alters a result; all are pre-lock, no real-archive analysis has run.**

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

---

## Resolved on the Translation-A branch (arrives with its merge)

- **[MINOR] Translation-A's exchangeability rationale error (F19)** — the claim that within-stratum permutation is "exchangeable only if scores are stratum-flat." *Fixed on branch `study2-translation-a`* (commit 088e891, "correct the F19 exchangeability claim"). The Translation-A module is deliberately held off `main`, so both the erroneous text and its correction live only on that branch; the fix lands whenever Translation-A is merged. Nothing to do on `main`.

---

## Open — recommended actions

- **[SERIOUS · in progress] §7.6 level-share threshold recalibration.** The level shares are computed on c-weighted features, so the 60/40 cut is c-dependent — flagged provisional and disclosed (amendment 2026-07-07, with c = 1 shares reported alongside), which is the *disclosure* half. The *recalibration* half is being finalized (2026-07-14): the τ_s = 3 §9 re-run showed the **correlation branch is c-robust** — level-1 share ≈ 0 under both c = 0.5 and c = 1 for the GCP-shaped effect (the c-dependence lives inside the level-2+ block that §7.6 lumps together, never reaching its verdict). The one open piece is the **directional branch** (Outcome 12, level-1 > 60%): the sub-path construction's lead-lag mixing spreads a directional effect across levels, so its level-1-dominance cut needs a directional-injection level-1-share measurement before it is set. That measurement is being run; the amendment follows data-backed.

- **[SERIOUS–MINOR · disclosure] Era / epoch exchangeability.** Study 1's pooled permutation null rests on §4.5 matching that fixes season (±45 d) but not egg-identity or acquisition era, and the shuffled-event control validated it only on the 1998–99 tuning era; Study 2's aggregate sweep arm lacks the roster-epoch strata its §15 correlation arm has. No explicit disclosure was added. **Action:** a §7.8 (or §4.5) disclosed-limitation entry, and — when the archive returns — a measured era-uniformity check on main-set-era null windows. The mitigations the review itself noted (within-matched-block permutation as an alternative primary; the §15 roster rule as a template) make this a disclosure/measurement task, not a redesign.

---

## The review's "checked-and-sound" list still stands

The review separately verified a large body of mathematics as correct under adversarial checking — the equicorrelation / sign-balanced algebra, the Marchenko–Pastur usage and numbers, the App B backbone and Tier-1 stratified moments, the φ-scaling ⇔ path-scaling equivalence, Test B's level additivity + max-statistic FWER, Phipson–Smyth applied consistently, the XOR independent-mask reasoning, and the structural blinding tests. None of the resolutions above disturbed any of that; the route-(c) work in particular reused those verified pieces (the analytic moments, the permutation scaffolding, the φ-as-reweighting argument) verbatim.

---

## Owed follow-ups (summary)

1. **§7.6 recalibration amendment** — in progress (2026-07-14): correlation branch measured c-robust; directional-branch level-1-share measurement running, amendment to follow.
2. **Era/epoch exchangeability disclosure** — a §7.8/§4.5 note now; a measured check when the archive returns.
3. ~~Proposal erratum + §7.8 truncation-scope note (F16); one-line gcp3 primary-line fix (F17)~~ — **done 2026-07-14** (§7.8-D1, proposal erratum, gcp3 line).
4. **Pass-2 (code faithfulness) and Pass-3 (constant robustness) reconciliation** — recover those passes' finding lists and give them the same treatment as this Pass-1 ledger.
