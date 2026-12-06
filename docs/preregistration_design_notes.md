# Pre-Registration Design Notes

Rationale for draft-stage edits to `pre_registration.md` while the protocol is in DRAFT status (pre-OSF-lock). Formal post-lock amendments are logged separately in `amendments.md` per §13. These notes record decisions made under uncertainty and the reasoning for under-specified points, in the spirit of the `phase{N}_diagnostics.md` files.

---

## 2026-05-29 — §7.4 expansion to twelve named outcomes

**Change.** Replaced the eight-outcome §7.4 list with twelve named outcomes plus a "limits of enumeration" paragraph.

**Rationale.** The original list named two clean (Phase 3, Phase 4, Phase 5) truth-table cells (Outcomes 1, 2) plus modifier-driven outcomes (3, 4, 5, 6, 8), leaving several interpretable cells unnamed. Audit against the proposal's §7.1 "recognisable scientific stories" criterion (not truth-table completeness) found one significant asymmetry: the Bancel–Nelson-*contradicted* pattern (Phase 3 rejects, Phase 5 null — Outcome 7) was named, but the Bancel–Nelson-*confirmed* pattern (Phase 3 null, Phase 5 rejects) was not. Added as Outcome 9.

**New outcomes.** 9 (pure network-coordination signal, Bancel–Nelson confirmed); 10 (sociological-electromagnetic coupling, the §6.9 EMI-signature attribution); 11 (archive-handling artefact, §6.9.5 isolated rejection); 12 (insufficient resolution — elevates the §7.3 "inconclusive" combination rule to a named outcome so an underpowered grey-zone result is declared explicitly rather than forced into an interpretation).

**Decisions under uncertainty.**
- *Outcome 11 vs Outcome 8 kept separate.* Outcome 8 is hardware-instrumental (Phase 6 diagnostics); Outcome 11 is software/pipeline (§6.9.5 timing/archive). Distinction is real and reversible; flagged for revisit if it proves too fine-grained in practice.
- *Truth-table cells deliberately left unnamed* (e.g., Phase 3 reject + Phase 4 enrich + Phase 5 null) where they did not constitute a distinct scientific story; handled by §7.5, per the proposal's stated philosophy. Expanding to full 8-cell (or 27-cell with marginal zones) enumeration was rejected as contrary to §7.1.
- *Outcomes 4 and 7 cross-reference §7.8* (forthcoming) for the bidirectional-signal and simultaneity-assumption interpretive caveats respectively.

**Forward references introduced:** §7.7 (signature framework, modifier rules), §7.8 (implicit-assumptions / signal-shape limitations). Both to be drafted later in Phase A.

---

## 2026-05-29 — §6.9 alternative-mechanism battery (preamble)

**Change.** Added a new `### 6.9` subsection after §6.8 (Phase 6), introducing a pre-registered battery of alternative-mechanism tests.

**Motivation.** The headline tests (§6.1–§6.7) establish whether event-correlated structure exists but are agnostic to mechanism. Without pre-registered tests of specific non-consciousness mechanisms, a positive headline result remains vulnerable to "you didn't test X" dismissals — the failure mode that has limited the GCP literature's mainstream traction. The battery converts a bare positive result into "signal present; the following specific alternatives were tested and not supported."

**Three-criterion inclusion filter.** A mechanism is tested only if it is (1) socially event-correlated via human collective response, (2) physically coupled to RNG hardware, and (3) XOR-surviving. The filter was developed iteratively; ~20 candidate mechanisms were considered and most excluded. Criterion 1 excludes physically-real-but-event-uncorrelated mechanisms (solar/geomagnetic/tidal/weather) — these affect continuous-null behaviour, caught by §6.8.2, not the event contrast. Criterion 2 excludes socially-correlated-but-physically-uncoupled mechanisms (e.g. city water usage during sports events). Criterion 3 excludes mechanisms whose sole effect is common-mode marginal bias, cancelled by unsynchronised XOR masks.

**XOR mechanics (literature-verified, 2026-05-29).** Confirmed against GCP reg-design documentation and Bancel's published analysis:
- XOR cancels per-egg marginal bias AND (via unsynchronised masks across eggs) inter-egg correlations from common-mode pre-XOR bit shifts. This was the basis of Bancel's rejection of the simple field-consciousness model.
- Hardware-family-dependent: PEAR/Orion (simple 1010 mask) preserve within-egg autocorrelation; Mindsong (560-bit mask) additionally cancels short-lag autocorrelation. 200-bit trial-summing further attenuates short-lag structure.
- Four surviving channels: (a) post-XOR data-handling, (b) mask-source-dependence violation, (c) within-egg temporal structure / trial-sum variance, (d) post-XOR inter-egg correlation.
- Correction to an earlier informal characterisation: cross-egg correlations from common-mode pre-XOR effects do NOT survive XOR (they are cancelled); what survives are channels (a)–(d). The mask-independence assumption (channel b) is the most under-characterised link; the filter is necessary-not-sufficient, with actual sensitivity assessed in §9.4.

**Interpretation framework.** Chose the §7.7 signature-pattern framework over Bonferroni-at-α/k. Rationale: the battery tests are not independent probes of unrelated hypotheses but multiple coordinates on a smaller number of mechanism signatures; the joint verdict pattern is more informative and interpretively sharper than a per-test threshold correction, and it is internally consistent with the §7.4 outcome-truth-table approach. Per-test α = 0.05; joint false-positive rate calibrated under synthetic null in §9.4. Trade-off accepted: less reviewer-familiar than Bonferroni, but more aligned with the scientific structure. Fallback to Bonferroni remains available if §9.4 calibration is problematic.

**Battery renumbering.** Conversation-era test numbers (6.9.1, .2, .5, .14, .15, .18 for primary) were artefacts of the ~20-candidate iteration. Renumbered contiguously for the locked draft:
- Primary: 6.9.1 device-family, 6.9.2 population-density, 6.9.3 frequency-content, 6.9.4 event-category, 6.9.5 timing/archive, 6.9.6 day-of-week.
- Exploratory: 6.9.7 local-time-at-egg, 6.9.8 distance-decay, 6.9.9 regional grid load, 6.9.10 mains-frequency.
§7.4 Outcome 10 (EMI signature) references §6.9.2/.3/.4; Outcome 11 references §6.9.5.

**Implementation note for Claude Code.** Modules under `src/gcpsig/alternatives/`, parallel to `controls/`; shared `_verdict.py` envelope; caller-supplied adapter pattern (Phase 4 chunk 5a). Circular-import watch-point per Phase 4 chunk 6 applies if `alternatives/` runners import transitively from `_verdict` through `controls/`.

**Limits of enumeration** explicitly stated in the preamble, mirroring the §7.1 philosophy: the battery is not provably exhaustive; non-matching patterns fall to §7.5.

---

## 2026-05-29 — Spectral test demoted to exploratory (Nyquist limitation); battery renumbered

**Change.** The frequency-content test (conversation §6.9.5; provisionally §6.9.3 "frequency-content alignment") is reframed as an observable-band spectral comparison and **demoted from primary to exploratory**. Battery renumbered: primary now §6.9.1–§6.9.5 (device-family, population-density, event-category, timing/archive, day-of-week); exploratory §6.9.6–§6.9.10 (spectral comparison, local-time-at-egg, distance-decay, regional grid load, mains-frequency).

**Reason.** The recorded archive is one trial-sum per second; Nyquist frequency = 0.5 Hz. Mains harmonics (50/60 Hz), ELF, and VLF — the bands where the EMI mechanism's spectral signature is sharpest — are above Nyquist and unobservable. (50/60 Hz are integer multiples of the 1 Hz sampling rate, so they alias to DC, not a detectable periodicity; trial-timing jitter smears even that.) Mains EMI instead manifests as trial-sum variance inflation / within-egg autocorrelation, already tested by §6.9.2 (⟨z²⟩) and Test A. What remains observable (0–0.5 Hz, periods 2–900 s) carries only weak, mechanism-nonspecific predictions, and its sharp null largely duplicates Test A's rejection condition. The test's genuine value — frequency localisation of a signal *conditional on one existing* — is diagnostic, not an independent sharp hypothesis test, so exploratory is the honest home.

**Effect on Outcome 10.** EMI signature drops from three coordinates to two (§6.9.2 population-density + §6.9.3 event-category), with §6.9.6 spectral localisation as exploratory corroboration. Two-coordinate signature is still coherent: effect scaling with population proximity AND concentrating in broadcast-synchronous events.

**GCP-3.0 hook.** This Nyquist limitation is a concrete argument for high-rate sampling (raw-bitstream capture at kHz–MHz, or high-rate trial logging) in a successor instrument, which would make the mains/ELF/VLF bands observable and let the spectral test perform the mechanism discrimination the 1 Hz archive forecloses. Record in Appendix B (GCP 3.0) when drafted.

---

## 2026-05-29 — Day-of-week stratification demoted to exploratory

**Change.** Day-of-week stratification moved from primary to exploratory (now §6.9.5, first member of the exploratory block). Primary battery is now four tests (§6.9.1–§6.9.4); exploratory is six (§6.9.5–§6.9.10). §7.4 untouched (Outcome 10 already rests on §6.9.2 + §6.9.3; Outcome 11 on §6.9.4). Only the preamble count changed.

**Reason.** (a) Baselines are already day-of-week-matched, so the test does not probe an uncontrolled primary-analysis confound. (b) Day-of-week is strongly correlated with event-category (§6.9.3) — weekend events skew broadcast-synchronous — so it cannot separate a calendar-activity effect from the event-type effect already captured. (c) Event-category is the more direct probe of the same broadcast/engagement axis. No fatal flaw (unlike the spectral test's Nyquist problem), just weak and redundant — the exploratory profile.

**Resulting primary battery (4 strong, non-redundant).** device-family → Outcome 8 + XOR-diagnostic; population-density → Outcome 10 (spatial); event-category → Outcome 10 (engagement); timing/archive → Outcome 11. Judged better-calibrated than six primaries with two weak members.

---

## 2026-05-29 — Grid-load and mains-frequency tests dropped (data-availability); battery final at 4+4

**Change.** The two grid-data-dependent exploratory tests are dropped from the §6.9 battery:
- **Regional grid load** (would have been §6.9.9): dropped. Accessible historical grid-load series (ENTSO-E, EIA-930) begin ≈2015, postdating the 2000–2014 main window; usable only for the 2015 replication tail — too thin for a slot.
- **Mains-frequency variation** (would have been §6.9.10): dropped. Same data wall (grid-frequency series also begin ≈2015). Additionally, any *in-data* signature is already captured by §6.9.6: mains at 50/60 Hz aliases to DC under 1 Hz sampling, but a deviation to (50+δ) Hz aliases to δ Hz — a wandering low-band peak that §6.9.6's periodogram comparison would detect. No standalone slot warranted.

**Final §6.9 battery: 4 primary (§6.9.1–§6.9.4) + 4 exploratory (§6.9.5–§6.9.8) = 8 tests.** Each remaining test is non-redundant and pulls its weight; the pruning (frequency-as-primary→exploratory, day-of-week→exploratory, grid-load dropped, mains-frequency dropped) was judged better than retaining weak/limited tests.

**GCP-3.0 items banked (for Appendix B).** Three EMI-mechanism ideas the 1 Hz archive cannot support but a successor instrument could, all pointing to the same instrumentation upgrade — **high-rate raw-bitstream capture (kHz–MHz) plus co-located environmental logging**:
1. Direct frequency-domain EMI test (mains/ELF/VLF observable above the 0.5 Hz archive Nyquist) — the full-strength version of §6.9.6 and the demoted frequency-content primary.
2. Co-located regional grid-load logging across the whole deployment (not a 2015 tail) — full-strength §6.9.9 idea.
3. Co-located mains-frequency logging / direct frequency-excursion coupling test — full-strength §6.9.10 idea.
These join the earlier-noted gigahertz-sampling argument; together they form the "frequency-domain EMI characterisation" rationale for GCP 3.0 instrumentation.

---

## 2026-06-14 — Phase 5 (§6.7): participation ratio frozen to spectral PR; leading-eigenvector localisation added as a named exploratory diagnostic

**Change.** §6.7's "participation ratio" is pinned to the **spectral** participation ratio PR = (tr K)² / tr(K²) = (Σλᵢ)² / Σλᵢ² — the effective number of significant eigenvalues of the egg×egg kernel matrix (1 = one dominant mode, N = flat spectrum). Separately, the **leading-eigenvector inverse participation ratio** 1/IPR, with IPR(v) = Σᵢ vᵢ⁴ / (Σᵢ vᵢ²)² for the eigenvector v of the largest eigenvalue, is added as a **named exploratory diagnostic** (defined and logged, not a Phase-5 primary).

**Rationale.** Spectral PR is the natural reading of §6.7 and matches §7.8 B1's "one dominant **mode**" (low PR + high spectral radius). But B1 invokes a second, distinct idea — "few **eggs** carrying the coordination" — which spectral PR cannot measure: it counts dominant *modes*, not how many *eggs* load on a mode. On a fixture with one rank-1 mode supported on 2 of 6 eggs, spectral PR ≈ 1.5 ("≈ one mode") while 1/IPR = 2.0 ("on 2 eggs") — different quantities. The global-vs-clustered distinction is exactly the discriminant the Study 2 correlation-structure arm depends on, so 1/IPR is defined now and inherited ready-made; it is the quantity B1's "localised coupling rather than absence of signal" reading needs.

**Decision under uncertainty.** 1/IPR is held to exploratory (logged, descriptive, in the multiple-comparison ledger), *not* promoted to a Phase-5 primary summary, so the frozen triple (off-diagonal mean, spectral radius, spectral PR) is unchanged. Promotion would require an amendment.

**Pre-registration clarification (proposed).** §6.7 step 2: after "participation ratio", add "(spectral participation ratio PR = (tr K)² / tr(K²))". §7.8 B1: append a sentence noting the leading-eigenvector inverse participation ratio is logged as an exploratory diagnostic of how many eggs carry the dominant mode — spectral PR registers the dominant mode, eigenvector localisation registers its spatial concentration across eggs.

> **Discharge status (2026-09-08, `network/` review round).** The first clarification was applied — §6.7 step 2 reads "participation ratio (the spectral participation ratio PR = (tr M_b)² / tr(M_b²))". **The second was not, for twelve weeks**, and the code cited the missing text four times: `gcpsig.network.statistics.leading_eigenvector_participation` called 1/IPR "the global-vs-clustered discriminant of §7.8 B1" and both module docstrings carried it in their `References`, while §7.8 B1's only named discriminant was "low participation ratio + high spectral radius" — the *spectral* PR. A sceptic checking whether 1/IPR was pre-committed would have found nothing in the section the code names. Applied to §7.8 B1 on 2026-09-08; the diagnostic's status is unchanged (exploratory, logged, in the §12.1 ledger, promotion still requires an amendment per the *Decision under uncertainty* paragraph above). **Half a recorded clarification is the failure mode here: the discharged half made the undischarged half look done.**

---

## 2026-06-14 — Phase 5 (§6.7): kernel frozen to the RAW inner product, with a magnitude-domination measurement gate

**Change.** The Phase-5 kernel matrix is the **raw** inner product K_ij = ⟨S^{≤5}(Xᵢ), S^{≤5}(Xⱼ)⟩, not cosine-normalised K_ij/√(K_ii K_jj). A magnitude-domination check is added as a **gate** (below), enforced and recorded in `phase5_diagnostics.md`.

**Rationale.** RAW is the spec's reading (§6.7 writes the raw inner product) and is required for internal consistency: the level-decomposition's linear-coupling prediction (level-n inter-egg cross-term ∝ ρⁿ by Wick pairing) is a statement about *raw* cross-terms; cosine normalisation rescales each level non-multiplicatively and breaks the ρⁿ prediction the §6.7 exploratory decomposition rests on. The implemented per-egg path is the 4-channel time-augmented lead-lag transform (τ_lead, S_lead, τ_lag, S_lag), two of whose channels (τ) are deterministic and egg-independent; this injects a deterministic floor into K (at level 1, the off-diagonal mean is of the form 2c_τ² + 2Tρ — a deterministic τ-floor plus a cumsum cross-term ∝ Tρ). That floor is identical for event and matched-baseline windows, so it **cancels in the event-vs-baseline contrast** — RAW is safe for the MMD. (Its bias on *absolute* ρ̂ is handled in the residual statistic, which works on the event−baseline difference; see the phase5_diagnostics residual entry.)

**Decision under uncertainty (the gate).** The raw diagonal ‖Sᵢ‖² varies with per-egg activity, so off-diagonal mean and spectral radius can in principle be driven by signature magnitude rather than inter-egg structure (a contrived fixture with a 34× spread in ‖Sᵢ‖² gave a raw spectral radius ~four orders of magnitude above the cosine value). Whether this is severe on *real* per-egg paths — where z-scoring equalises per-second variance and the spread comes mainly from dropout — is a measurement, made on the faithful per-egg-path fixture in the validation battery: the diagonal-norm spread across eggs and the alignment between the leading eigenvector's egg loadings and per-egg signature norm are logged. **If the dominant mode is explained by norm rather than coupling, Phase 5 stops and reports for a pre-registration clarification — it does not switch to cosine unilaterally**, since that would silently change the level-decomposition's meaning.

**Pre-registration clarification (proposed).** None. RAW is already §6.7's literal reading; this entry records the freeze and the gate. Any switch away from RAW would be an amendment triggered by the gate.

---

## 2026-06-14 — Phase 5 (§6.7): joint triple test headlined on the RBF kernel (deliberate asymmetry with Test A's linear headline)

**Change.** The four Phase-5 p-values are pinned as: **p_joint** (MMD on the 3-vector triple) headlined on the **RBF kernel** (median-heuristic σ), linear reported alongside; **p_offdiag, p_specrad, p_PR** (the per-summary tests) headlined on the **linear kernel**, RBF as robustness companion. All operate on the **coordinate-standardised** triple (standardisation computed on the pooled event+baseline sample, hence permutation-invariant). The three per-summary p-values are the **descriptive decomposition** of the joint verdict — which aspect of K moves — not co-primaries; the joint MMD is the primary Phase-5 verdict.

**Rationale.** This deliberately departs from §6.1's linear headline, and the asymmetry is the point. Test A's linear headline lives on the φ-weighted signature of the *aggregate* path, where a consistent-direction mean displacement is the target. The Phase-5 joint lives on a 3-vector whose entire reason to exist is **Outcome 8** — sign-balanced or spatially-structured coupling where the off-diagonal *mean* cancels in the scalar aggregate while spectral radius and participation ratio still move. A linear MMD² on the triple is an L2 distance between mean triples, weakest in precisely that regime (mean cancels, spectrum does not). The RBF kernel on the standardised triple is sensitive to the full distributional shift, not just the mean shift, so it is the better-matched headline *for this object*. The per-summary tests retain the linear headline because each scalar summary's alternative under coupling is a directional shift (off-diagonal mean ↑, spectral radius ↑, PR ↓), for which the linear/mean-shift kernel is the natural, most powerful choice; MMD² is direction-agnostic, so the sign is read off the observed means descriptively.

**Decision under uncertainty.** Coordinate standardisation is required because the three summaries are on incommensurable scales (a single global median-heuristic σ on raw units would be dominated by spectral radius); it is computed on the pooled sample so it does not break permutation validity, consistent with the existing median-heuristic invariance argument in `mmd/kernels.py`.

**Pre-registration clarification (proposed).** §6.7, MMD paragraph: append that the joint test on the triple uses the RBF kernel (median-heuristic σ) on coordinate-standardised feature vectors as headline, with the linear kernel reported alongside, while the three per-summary tests use the linear kernel (RBF as robustness); and that the RBF headline for the joint — departing from §6.1's linear headline — is deliberate, because Outcome 8's sign-balanced coupling can null the off-diagonal mean while moving the spectral summaries, a distributional shift the RBF kernel captures and a mean-triple L2 distance does not.

---

## 2026-06-14 — Phase 5 (§6.7 / §4.5): matched baselines prefer an exact active-egg-set match

**Change.** For Phase 5 specifically, each event's matched baselines are drawn preferring baselines whose **active-egg set equals the event's**, falling back to §4.5's "active-egg count within ±2" criterion (with the existing §4.5 fewer-than-10-matches sensitivity flag) when the archive cannot supply an exact-set match. The event-vs-baseline distributions of N and of active-set Jaccard overlap are logged as a diagnostic.

**Rationale.** Spectral radius and participation ratio scale with N (e.g. equicorrelation λ_max = 1 + (N−1)ρ; PR ∈ [1, N]), so the event-vs-baseline contrast is only clean if the N-distributions coincide. §4.5's per-event ±2 count-matching, with each event's N represented ~10× in its baseline pool, already makes the **pooled** event and baseline N-marginals coincide up to ±2 — so the marginal N-dependence largely cancels by construction. Requiring the exact active-egg *set* removes the residual ±2 wobble and, more importantly, makes the kernel matrices index-comparable egg-for-egg, so λ_max and PR compare like with like. This is a refinement of §4.5's matching tailored to Phase 5's spectral statistics; it does not relax §4.5 (the exact-set pool is a subset of the ±2 pool) and inherits its sensitivity-flag fallback.

**Decision under uncertainty.** Exact-set matching can shrink the available baseline pool below N_baseline = 10; the existing §4.5 shortfall rule (use the maximum available, flag the event in the sensitivity stratum) governs that case unchanged. The fallback to ±2 count-matching is recorded per event so the proportion of events on the tightened vs the fallback criterion is auditable.

**Pre-registration clarification (proposed).** §6.7 (or as a §4.5 Phase-5 note): for Phase 5, matched baselines are drawn preferring an exact active-egg-set match to the event window; where the archive cannot supply one, the §4.5 ±2 active-egg-count criterion applies, with the §4.5 shortfall flag — cancelling the N-dependence of the spectral-radius and participation-ratio summaries in the event-vs-baseline contrast.

---

## 2026-06-14 — Phase 5 (§6.7): primary kernel reversed from raw full-K to the cosine-normalised level-1 kernel (def-2 gate fired) — supersedes the def-2 RAW-for-primary freeze

**Superseded (2026-06-24) — primary corrected to the per-second correlation matrix M_b (`docs/amendments.md` 2026-06-24).** This entry's "cosine level-1 signature similarity is, to leading order, the classical inter-egg correlation" holds for the **off-diagonal mean** but **not the spectrum**: the generator-(v) build measured C⁽¹⁾'s spectrum as common-mode-pegged (λ_max ≈ N, PR ≈ 1 every window — the §5.1 time-augmentation + drift channels dominate it), blinding the spectral summaries (and Outcome 8). The primary is corrected to M_b — the per-second de-meaned-increment correlation (Study-2 §15's object), λ_max = 1 + (N−1)ρ — which is what this entry's prose always meant by "classical inter-egg correlation." The def-2 magnitude-domination gate result below (raw-vs-cosine, +18σ (iii) vs ≤0.6σ (ii)) stands and motivates retiring the raw-K⁽ⁿ⁾ levels; only the *cosine-level-1-signature-kernel as primary* is superseded.

**Change.** The Phase-5 primary object changes from the raw, unscaled depth-5 kernel K (frozen in the def-2 entry, this date) to the **cosine-normalised level-1 kernel** C⁽¹⁾, where C⁽¹⁾_ij = K⁽¹⁾_ij / √(K⁽¹⁾_ii · K⁽¹⁾_jj) and K⁽¹⁾_ij = ⟨S⁽¹⁾(Xᵢ), S⁽¹⁾(Xⱼ)⟩ is the level-1 (total-increment) signature inner product. The primary triple — off-diagonal mean, spectral radius, spectral participation ratio (def-1) — is now computed on C⁽¹⁾. The MMD framework, the RBF-headline-joint / linear-per-summary split (def-3), the coordinate standardisation, and the exact-active-set baseline preference (def-4) are unchanged; only the matrix the triple is computed on changes. This **reverses the RAW-for-primary freeze of def-2**, triggered by def-2's own magnitude-domination gate.

**Rationale (the gate result).** The def-2 gate — "if the dominant mode is explained by norm rather than coupling, stop and report; do not switch to cosine unilaterally" — fired. On faithful per-egg paths (generators → per_egg_paths → per-level kernels; 120 windows/condition, T = 900 s, N = 6), the raw full-K triple fails the §6.8 (ii)-vs-(iii) discrimination that is Phase 5's reason to exist: against the null baseline the raw full-K off-diagonal-mean shift is **+18σ for generator (iii)** (individual-egg variance inflation, non-relational) but only **≤ +0.6σ for generator (ii)** (inter-egg correlation, the GCP effect), with bootstrap SE ≥ the point estimate (the spectral-radius (iii) shift is +38 ± 32σ). The raw depth-5 kernel is dominated by ‖Sᵢ‖², which scales with per-egg variance/activity, so (iii)'s variance inflation moves it more — and with the wrong sign — than (ii)'s genuine correlation: exactly the Outcome-1-vs-6 confusion §6.8 forbids. Per-level cosine normalisation removes this — every cosine object holds the (iii) and (iv) shifts at ≤ 0.3σ across all three summaries. Among cosine objects, **level 1 is selected**: levels 2 and 4 contribute ≈ 0 relational signal; levels 3 and 5 carry a clean (ii)-margin comparable to level 1, but a marginal table cannot show they add information *incremental* to level 1 — under Gaussian common-factor coupling the level-n cross-term is a deterministic ∝ ρⁿ image of the same ρ that drives level 1 (Wick pairing), so a clean odd-level (ii)-margin is what level-1 coupling alone predicts, re-expressed at higher level and higher estimation variance. Level 1 is also §6.7's own stated locus (the Tρ cross-term) and the Bancel–Nelson inter-egg-correlation locus. C⁽¹⁾ is therefore the cosine object with the cleanest claim to inter-egg structure without paying estimation variance for signal not shown to be independent.

**Explicit narrowing of the Phase-5 primary claim.** Cosine level-1 signature similarity is, to leading order, the **classical inter-egg correlation** (the windowed-increment correlation). The measurement shows the higher signature levels carry no relational information beyond what level 1 encodes (redundant) or are magnitude-noise (raw) on these paths. So the Phase-5 *primary* does **not** recover signature-geometry coupling beyond the standard inter-egg covariance; that ambition is not supported by the data and is withdrawn from the primary. Phase 5's primary localises a detected effect to relational inter-egg structure versus individual-variance inflation (the Outcome-1-vs-6 job, which C⁽¹⁾ does cleanly), at the level of correlation. The higher-order-coupling question moves entirely to the exploratory arm. §6.7 and the paper must state this narrowing plainly; claiming higher-level signature novelty would be claiming the magnitude-noise the gate caught.

**Consequence for (iv) / Outcome 8 and the def-5 validation target.** The off-diagonal-mean triple — raw or cosine, *any* level — does not detect generator (iv) shared-volatility (≤ 0.1σ everywhere), as expected: (iv) is a second-moment coupling with zero linear correlation, invisible to a linear off-diagonal mean. Therefore **Outcome 8's purely-nonlinear-coupling branch is not carried by the primary triple at all**; it lives entirely in the exploratory arm. The exploratory level decomposition (def-5) stays on **raw** K⁽ⁿ⁾ (the ρⁿ Wick prediction requires raw cross-terms — unchanged), but its (iv) validation target is **corrected**: "level-2 present under (iv)" must be tested on a **second-moment / squared level-2 statistic**, not the off-diagonal mean of K⁽²⁾, which this measurement shows is null on (iv). This corrects the def-5 validation plan set this date; building the (iv) check against the off-diagonal mean would fail by misspecification, not by a real absence of the effect.

**Power caveat at realistic ρ.** At the archive-relevant strength (ρ ≈ 0.067 for a ≈ 1/3-σ network-variance effect at N = 6; and the operative pairwise ρ at the real N ≈ tens is *below* that, since ρ ≈ effect/(N−1)), the per-window (ii) margin on C⁽¹⁾ is ~ +0.3–0.4σ — sub-σ per window. Detection rests on aggregation across event windows via the MMD, consistent with the study's small-effect premise, but Phase 5's a-priori power at GCP scale is modest. The §9.2 Phase-5 effect-size/power calibration must run against generator (ii) at this realistic ρ, **not** the ρ = 0.5 where the margins look healthy; if it shows Phase 5 underpowered at realistic ρ, this measurement already anticipates it.

> **Correction pointer (2026-07-10, anchor amendment).** The conversion in this paragraph — "ρ ≈ 0.067 for a ≈ 1/3-σ network-variance effect at N = 6", via "ρ ≈ effect/(N−1)" — is the anchor error's origin: it reads the per-*event* Z₀ ≈ 1/3 σ (Bancel 2015: Z₀ = 0.334) as a per-*second* sustained correlation, omitting the √(T₀/2) time-aggregation (≈ 155× at registered durations) and converting at N = 6 (≈ 10×). Corrected: the §6.8.7 bracket [ξ₀ = 4.26×10⁻⁵, ρ_w(N, T_w) = Z₀/((N−1)·√(T_w/2))] — `pre_registration.md` §6.8.7 (amendment 2026-07-10), `docs/references/bancel_anchor_provenance.md`. The paragraph's qualitative conclusion (sub-σ per window; aggregation carries detection) is strengthened, not weakened. Text preserved unmodified.

**Normalisation split by purpose (the def-2 tension resolved).** def-2 froze RAW partly because cosine breaks the ρⁿ level-decomposition. Resolution: **cosine for the primary (level 1 only); raw K⁽ⁿ⁾ for the exploratory decomposition.** The primary asks "do eggs align in signature direction" (scale-free, magnitude removed); the exploratory asks "how does the level-n cross-term magnitude scale with ρ̂" (raw, ρⁿ preserved). Same per-level matrices, two readouts, different normalisations because they ask different questions — a coherent split, not a fudge.

**Pre-registration clarification (proposed).** §6.7 steps 1–2, the unscaled-kernel paragraph, and the exploratory paragraph are edited to make the primary the cosine-normalised level-1 kernel, record the primary's restriction to inter-egg correlation, and state the second-moment (iv) target. Surgical changes in the §6.7 diff; composes with the def-1/3/4 edits already committed.

---

## 2026-06-14 — Phase 5 (§6.7 exploratory): the (iv)/Outcome-8 level-2 statistic pinned to D⁽²⁾ (cosine correlation of squared increments)

**Change.** The corrected def-5 level-2 target — the "level-2 present under (iv)" test for purely-nonlinear coupling — is the **off-diagonal mean of D⁽²⁾**, the cosine-normalised cross-egg correlation of de-meaned squared per-second increments: u_i(t) = z_i(t)² − ⟨z_i²⟩_t; M⁽²⁾_ij = ⟨u_i, u_j⟩; D⁽²⁾_ij = M⁽²⁾_ij/√(M⁽²⁾_ii M⁽²⁾_jj). It is the second-moment analogue of the primary C⁽¹⁾ (correlation of increments vs correlation of squared increments), exploratory, in the multiple-comparison ledger. Because D⁽²⁾ also responds to a linear correlation's ρ² echo, the (iv)-specific reading is **C⁽¹⁾ null + D⁽²⁾ present**.

**Rationale (the A0 measurement).** On the committed generators (120 windows/cond, T=900, N=6, null-σ units, bootstrap SE), D⁽²⁾'s off-diagonal mean is **blind to (iii)** individual-variance inflation (+0.0σ at variance×3, +0.1σ at ×10 — the false-positive twin) and **sensitive to (iv)** shared-volatility, scaling monotonically (+2.1/+7.7/+14.8/+22.7σ at σ_logsd 0.2/0.4/0.6/0.8). The cosine earns its place in two stages: de-meaning removes the (iii) mean bias and the raw K⁽²⁾ magnitude floor (the level-2 signature kernel's null off-diagonal sits at ~1.1×10⁶, the second-moment echo of the τ-floor); cosine then stabilises the cross-window scale (uncosined M⁽²⁾'s (iii) bootstrap SE reaches ±8.8σ at ×10, D⁽²⁾'s stays ±0.1σ). The **naive raw "square of K⁽²⁾"** (the level-2 signature kernel's off-diagonal mean) fails by conflation — it fires on (iii) (+8.8σ at ×3, +121.7σ at ×10) while blind to (iv) (≤+0.3σ): it detects the false twin and misses the target. D⁽²⁾'s null off-diagonal mean is −0.0004 (no floor, no drift). This is the (iv)-vs-(iii) discrimination, the second-moment twin of the (ii)-vs-(iii) check that selected the primary.

**Power note.** Unlike (ii) (anchored to the GCP network-variance effect at ρ≈0.067), (iv) is a hypothesised nonlinear mechanism with no established GCP-scale anchor; D⁽²⁾ has good margin across σ_logsd ∈ [0.2, 0.8] (+2.1σ at the weakest tested), so its reach is reported descriptively, not against a fixed target.

> **Correction pointer (2026-07-10, anchor amendment):** "(ii) anchored … at ρ≈0.067" — the retired anchor; (ii) is now anchored to the §6.8.7 bracket [ξ₀, ρ_w] (see the pointer under the 2026-06-14 power caveat above). (iv)'s no-anchor status is unchanged.

## 2026-07-15 — Headline cell L\* = 5 / T\* = 900 s and the depth tightening {2..6} → {4, 5, 6}: recorded rationale (Pass-2 F19)

**Context.** The locked design reports every L ∈ {4, 5, 6} × T ∈ {60, 300, 900, 3600 s} combination (§8), naming **L\* = 5 / T\* = 900 s** the headline cell (§5.3/§6.1). The headline choice and the tightening of the proposal's L ∈ {2, …, 6} to {4, 5, 6} were frozen pre-data but their rationale was not written down; this records it. Disclosure, not inference — all 24 combinations are mandatorily reported and §8 carries the depth/window robustness read, so no single cell is load-bearing.

**Depth.** Signature dimension grows as Σ_{n=1}^{L} 4ⁿ (340 at L = 4, **1364 at L = 5**, 5460 at L = 6); L = 5 is the largest depth whose feature vector stays comfortably CPU-tractable at the archive's window count while still admitting a **top level well above** the level-2 (correlation) and level-4 (σ⁴) coordinates the route-(c) construction uses (§7.6). The tightening drops L ∈ {2, 3}: the correlation locus sits at level 2 and the directional read at the top level (§7.6), so only depths that resolve the two with headroom are informative — L ≥ 4 gives ≥ 2 levels between them, which {2, 3} cannot — and {4, 5, 6} brackets L\* symmetrically for the §7.8-D1 truncation-robustness report without spending the reported-comparison surface on shallow depths that separate nothing.

**Window.** T\* = 900 s is the interior of the locked window sweep {60, 300, 900, 3600 s}: long enough for ample within-window sub-path replication (m = T/τ_s = **300** sub-paths at τ_s\* = 3 s — a well-estimated expected signature) yet short enough that matched baselines stay plentiful (§4.5) and the median ~4 h registered periods are not grossly under-sampled (§7.8-A4). The 60 s / 3600 s ends bracket it for the window-robustness read.

**Decision under uncertainty.** These are balances struck pre-data, not derived optima; the arbitrariness is mitigated structurally (freeze + mandatory all-cell reporting + the §8 robustness reads), so the residual is disclosure — addressed here.

## 2026-07-17 — τ_s\* = 3 under challenge: the omnibus-vs-oracle price quantified, and a sup-τ_s selection rule considered and declined

**Context.** Two connected questions raised while drafting the route-(c) advisor exposition (`docs/route_c_report.tex`), recorded because both touch the locked τ_s\* = 3 constant and its "fixed by amendment, not tuning-selected" status (amendment 2026-07-11). Nothing here changes the protocol; the value survives the challenge and the reasoning is the record.

**1. What the √(T/2τ_s) shortfall is the price of (framing corrected).** At τ_s\* = 3 the construction retains 1/√3 ≈ 58% of the τ_s → 1 aggregation efficiency against generator (ii) (from the oracle SNR ≈ (N−1)ρ·√(T/2τ_s); `docs/phase6_diagnostics.md` 2026-07-11). An exposition draft called this "the price of remaining a signature method" — wrong framing, corrected: the τ_s = 1 member of the *same family* is essentially netvar plus marginal moments (a single increment per sub-path; the mean level-2 diagonal is the mean per-second z²), so netvar is the corner of our own τ_s-hierarchy, not a rival method. The √3 is the price of retaining **temporal cross-moments** (lag-1/lag-2 dependence, lead–lag asymmetry), and the purchase has *measured* content: a temporal correlation with unit marginal variance — an XOR-surviving channel — leaves the per-second marginal law, hence netvar's expectation, untouched (first-order invisible to netvar), while the τ_s = 3 construction detects it at level-≥2 power **1.00** for τ_corr ≤ 30 s (§6.8.4 arm, 2026-07-13). Nor is the claimed alternative under-served in the portfolio: Phase 5's off-diagonal statistic — essentially Bancel's ξ̄, the near-oracle at generator (ii) — detects at ρ\*_P5 = 2.90×10⁻⁴, dominating Test A there exactly as an oracle should. The duties are split by design: Test A carries the omnibus law-level question with graded interpretation; Phase 5 carries the oracle duty at the claimed structure. The √3 is the audited cost of testing the *law* rather than the claimant's statistic, and the headline clears its 0.80 gate with measured power 0.95 regardless. *(Method-devotion check, for the record: the design demonstrated it would demote the signature primary if unfit — routes (a)/(b) of the 2026-07-10 failure fork were demotion/re-scope paths, seriously drafted; measurement, not loyalty, selected route (c).)*

**2. Proposed and declined: select τ_s as sup{τ_s : power(τ_s) ≥ threshold}.** The proposal: re-run the calibration over a τ_s grid (e.g. {3, 3.5, 4, …, 6}) and lock the largest τ_s clearing 0.95 — maximise temporal reach subject to headline power. Declined, six reasons, recorded so the "fixed, not tuning-selected" status is on record as having survived an explicit challenge rather than never having faced one:

1. **It selects τ_s\* = 3 anyway.** Power is monotone decreasing in τ_s against generator (ii) (0.96 / 0.80 / 0.14 / 0.10 at τ_s = 3/5/15/60, c = 0.5, dev sweep; 0.95 at τ_s = 3 at production B = 10,000), so sup{τ_s : power ≥ 0.95} = 3 on the measured curve. The rule changes the justification, not the value — and the justification for the worse, per 2–6.
2. **The threshold is a new free parameter.** 0.95 is the *measured value* at τ_s = 3, not the gate (§6.8.3 requires 0.80). Sup clearing 0.80 returns 5; sup clearing 0.95 returns 3 — the answer is determined by a threshold with no independent justification. The selection latitude does not disappear; it relocates one meta-level up.
3. **Winner's curse at the boundary.** A sup-rule selects the point *at* the constraint boundary, where the power estimate's sampling error is maximal — systematically admitting τ_s values whose true power is below threshold. (The §9.1 c-procedure's within-2-SE-tie → smallest rule exists precisely to avoid boundary-noise chasing.)
4. **Objective mis-specified.** The constraint is measured against generator (ii) — white in time, for which larger τ_s is pure dilution — while the benefit (shrinking the §7.8-A5 blind band (τ_s, T]) lives at *temporally structured* alternatives, where the marginal value of τ_s = 3 → 5 is measured ≈ 0 (AR detection already 1.00 for τ_corr ≤ 30 s at τ_s = 3; meaningful band-shrinkage needs minutes-scale τ_s, where pooled power has cliffed to 0.14 — §7.8-A6). The coverage–power trade is brutally concave; there is no attractive interior point. The design answers the two-objective problem with a *portfolio* (τ_s = 3 headline / τ_s = 15 rung read at the level decomposition / RBF robustness kernel / §6.9.6 spectral / whole-window echo), not a compromise scalar.
5. **The margin is load-bearing.** 0.95 is measured on clean synthetic; real data (era structure, missing-data patterns, non-Gaussian marginals) erodes power relative to synthetic. A headline *selected* to sit at the boundary spends its safety margin above the 0.80 gate buying coverage of the one process class — long-lag structure with no short-lag structure — that the AR arm shows is opposite to the documented ~1-second phenomenon.
6. **Discipline precedent.** τ_s\* = 3's rationale is structural and measurement-free — the smallest scale with nontrivial temporal geometry (lag-1 and lag-2) at maximal within-window replication — so it cannot have chased noise and answers a sceptic in one line. A calibrate-and-select rule reopens the latitude the 2026-07-11 amendment closed, squares the audit surface jointly with the c-selection, and is the same move §7.8-A6 declined at the robustness rung (τ_s = 15 not swapped for the higher-power τ_s = 5). Amendment discipline: route (c) was justified by a *defect* (α-level power — the primary tested nothing); a τ_s-selection rule would re-optimise a passing choice — the precedent most corrosive to line-by-line lockedness.

*Practical footnotes:* the §5.1 divisibility preference (τ_s divides every locked T and every §6.4 perturbation, all multiples of 15 s) restricts natural candidates to {1, 3, 5, 15} — τ_s ≤ 2 fails the geometry floor, and the proposed fine grid (3.5, 4, 4.5, 6, …) forces the dropped-remainder clause; each production calibration point costs ≈ a laptop-day.

**Resolution.** τ_s\* = 3 stays fixed-by-argument; its power is *verified at* the fixed value, not *optimised into* it — the distinction between calibration and tuning on which the project's credibility rests. Exposition of both halves of this thread: `docs/route_c_report.tex` (§4 corrected honest-note paragraph; §7 declined-selection bullet). Related: §7.8-A5/A6 (the τ_s scope trades), §7.8-D3 exposure (b) (structure-conditional tuning), the 2026-07-11 amendment (τ_s fixed).

## 2026-07-17 — Physical reading of the §9.1 selection c = 0.5 over c > 1 (recorded)

**Context.** §9.1 and the 2026-07-11 amendment carry only the mechanical rationale for extending the c-grid below 1 ("the informative coordinates sit at levels 2/4; mild down-weighting of the top levels recovers pooled power"). The *physical* interpretation of the selected c = 0.5 was discussed during the route-(c) advisor exposition but never written down; this records the condensed version (fuller text: `docs/route_c_report.tex`, the §9-re-run c-selection bullet).

**The reading.** The φ-weight on level n is exactly cⁿ (`gcpsig.paths.features`), and level-n signature terms are n-homogeneous — S⁽ⁿ⁾(cX) = cⁿ·S⁽ⁿ⁾(X) — so choosing c is choosing the **amplitude at which the path's geometry is read**; in the linear MMD², level n then carries weight c²ⁿ (c = 0.5 suppresses each successive level 4×). The selection is therefore a statement about where the physics lives: the GCP-scale effect is a weak second-moment perturbation whose signature images sit at level 2 (σ²) and level 4 (σ⁴), while the top levels carry only the sampling noise of high-order geometric functionals — the same noise that drove the 2026-07-10 whole-window median MMD² negative. **c < 1 is the denoising direction**: it concentrates the statistic's variance budget on the degrees the effect can reach. Both ends fail on the measured curve: c > 1 aims at fine high-order geometry that is pure noise at bracket scale (power 0.86 → 0.18 monotone above 0.5), and c → 0 collapses the statistic onto level 1 — null for a variance effect — hence 0.26 at c = 0.25. c = 0.5 is the interior balance point where levels 2/4 dominate both the level-1 side and the level-3/5 noise. The measured §7.6 level shares are this re-weighting in action (level-2-dominant at c = 0.5: (−0.05, 0.68, 0.04, 0.27, 0.01); level-4-dominant at c = 1: (−0.00, 0.11, 0.03, 0.74, 0.11)).

**Guards (why the story is honest).** c was selected by the pre-committed §9.1 two-pass procedure — the interpretation *explains* the selection, it did not drive it; the unscaled c = 1 dual is reported everywhere alongside (the 2026-07-07 obligation), so nothing depends on the down-weighting; and the scaled kernel applies to the Phase-3 network-path tests only — Phases 4 and 5 use the standard kernel (§9.1).

---

## 2026-08-24 — Both 2026-07-17 entries above: numbers re-measured, conclusions unchanged

The two entries above are left as written — they record decisions taken on the evidence available in
July, and rewriting their figures would misrepresent what was known when the decisions were made.
Two later corrections moved the numbers they quote, and neither changed what they concluded.

*What moved.* (i) The 2026-08-19 amendment restarted each sub-window's cumulative sum at the origin;
before it the §5.1 feature was exactly invariant to each sub-window's first second. (ii) The §9.1
Type-I arm went from 200 to 2,000 replicates. Re-run under both (Atlas job 990257): power-by-c
{0.25: 0.44, 0.5: 0.92, 1.0: 0.82, 1.5: 0.65, 2.0: 0.53, 3.0: 0.41} against the
{0.25: 0.26, 0.5: 0.86, 1.0: 0.79, 1.5: 0.54, 2.0: 0.35, 3.0: 0.18} quoted above; level shares
c = 0.5 (−0.02, 0.47, 0.08, 0.38, 0.04) and c = 1 (−0.00, 0.05, 0.03, 0.65, 0.27) against the
(−0.05, 0.68, 0.04, 0.27, 0.01) / (−0.00, 0.11, 0.03, 0.74, 0.11) quoted above.

*What did not.* c = 0.5 is still selected, still by the pre-committed two-pass procedure, and the
physical reading holds in the same form: power still decays monotonically above c = 0.5 (0.92 → 0.41
across the grid), c → 0 still collapses onto a level that is null for a variance effect (0.44 at
c = 0.25), and the level shares are still level-2-dominant at c = 0.5 and level-4-dominant at c = 1.
The τ_s\* = 3 monotonicity argument is likewise unaffected in direction.

*One thing the re-run added, which the entries could not have known.* At n = 200 the Type-I estimate
has SE 0.0154, and a 200-replicate arm put c = 0.5's Type-I at 0.080 — excluding the highest-power c
and selecting c = 1.0. At n = 2,000 every c sits at or below 0.05. The selection was being decided by
Monte Carlo noise at the gate, which no entry above anticipated; the residual fragility (c = 0.5's
Type-I is exactly 0.0500) is disclosed in the pre-registration §9.1 result block.

---
## 2026-09-01 — §7.6 correlation branch: the level-5 ≲ 0.15 conjunct considered for widening and **retained**

**The decision.** The §7.6 correlation branch keeps `level-2 ≳ 0.25 ∧ level-5 ≲ 0.15` unchanged.
No amendment is filed because nothing moves; this entry exists so a later reader finds the
question already asked and answered rather than re-opening it, and so the *reasoning* for the
retention is on the record as legibly as a change would have been.

**What prompted it.** At production geometry the correlational level-5 share crosses its own
≲ 0.15 conjunct in the tail — maximum 0.1614 over 200 replicates (2026-08-26) and 0.1919 over an
independent 400 (2026-09-01). Ground truth in those cells is *correlation*, so a crossing costs a
mechanism label: the branch cannot fire and the result falls to "neither dominant". Widening the
conjunct to ≲ 0.20 was the obvious repair and was **not** taken as a side effect of the run that
exposed it (`CLAUDE.md` do-not list; the §9.1 Type-I fragility is the precedent).

**The diagnosis, which reversed the expected fix.** Shares are a ratio, so the crossing could have
been a near-zero *denominator* — a plausible story, since the §9.2 stage measures 1% of replicates
with a non-positive total at ρ\*. Had the cut simply been widened, the accompanying explanation
would have been that story, and the "proper" fix a guard on the total. Atlas job 994645 measured
it (reading pre-committed in the PBS header before the job ran):

| ρ_w cell, c = 0.5, n = 400 | Spearman ρ | p |
|---|---|---|
| total MMD² vs level-5 share (**the denominator story**) | **+0.272** | 3e-08 |
| level-5 MMD² vs level-5 share (**the numerator**) | **+0.779** | 1e-82 |

The denominator story predicts a strong *negative* correlation; the measurement is positive, and
the crossing replicates sit at total percentiles 62.7 / 21.0 / 50.0 / 12.8 / 41.0 — mid-distribution,
not in the low tail — carrying level-5 numerators 2.2–4.7× the median. **A denominator guard would
have been the wrong fix.** The 5·ρ_w control shows neither correlation and no crossings.

**Why retained rather than widened.** Four reasons, in the order they weigh:

1. **The failure has never produced a wrong answer.** The branch fires on 392/400 (98.0%) at ρ_w
   and 400/400 at 5·ρ_w, with **zero** misclassifications in 800 replicates. A crossing replicate
   cannot be read as directional — that needs level-5 ≳ 0.45, and nothing correlational approaches
   it. The cost is an abstention, which is a *reported* outcome under §7.3, not a silent error.
2. **Widening cannot reach the residual.** Of the eight abstentions, five fail on level 5 and three
   on level 2 (minimum 0.189). ≲ 0.20 and ≲ 0.30 both give 99.25%; the remaining 0.75% is the other
   conjunct, so the widening buys 1.25 points and then stops.
3. **It would loosen the study's expected branch.** Correlation is the anticipated outcome, making
   it the branch where a post-hoc loosening is least defensible to a sceptical reader — the precise
   analytical-flexibility critique this design exists to answer.
4. **The cut is not chasing a threshold that has to be exact.** Its job is to keep the correlation
   region clear of the directional one at ≳ 0.45. It does that with a wide margin at 0.15 and would
   still do it at 0.30, so nothing about the observed tail indicates the number is *wrong* — only
   that it is strict.

**What would reopen this.** A correlational replicate reaching level-5 ≳ 0.45 with level-2 ≲ 0.10
(an actual misclassification, none seen in 800); or an abstention rate materially above the measured
2% at an operating point the study relies on; or the real-data decomposition landing in the
abstention region, where the honest report is the full level profile per §7.6's "borderline read is
reported with the full profile, not forced" and *not* a retrospective adjustment of the cut.

**Provenance.** Measurement: `docs/phase6_diagnostics.md` 2026-09-01 (job 994645) and 2026-08-26
(job 991982). Decision recorded in `pre_registration.md` §7.6. Endorsed by the project lead
2026-09-01 on the recommendation to retain.

---

---

## 2026-09-08 — §3.3 licenses the Phase-1 reproduction over the whole archive; §4.3 holds 2015 out completely. §11 wins, and here is why

**Decision under uncertainty, recorded pre-lock (`acquisition/` review round, chunk 1).**

Two clauses conflict and both are unqualified:

- **§3.3:** *"All work prior to OSF registration is restricted to: — Phase 1 (data acquisition,
  validation, Stouffer Z reproduction)."*
- **§4.3, replication row:** *"Held out completely until main analysis is complete and frozen."*

§11's target is the **full-archive** cumulative Z = 7.31, so satisfying the Phase-1 integrity
gate requires reading 2015 — which §4.3 forbids. `reproduce_stouffer_z`'s
`through_date: date | None = None` resolves this in §3.3's favour by default, silently, and
`StoufferReport.per_event_chi2` then returns a per-event statistic for every 2015 event.
Nothing recorded the resolution: `grep -ci replication docs/phase1_diagnostics.md
docs/phase1_acquisition_spec.md` → 0 and 0.

**Resolution: §11 wins.** The alternative — defaulting `through_date=date(2014, 12, 31)` —
forfeits the comparison the gate exists to make, since 7.31 is not a 1998–2014 number. There is
no Phase-1 gate that both respects §4.3 and tests §11.

**Why this is not unblinding, and the limit of that claim.** What the reproduction reads is
*GCP's own published per-event results* — the registry, the recipes, and the cumulative Z are
all public, and reproducing them reveals nothing this project generated. It touches **no**
pre-registered statistic: no signature, no MMD, no permutation, no §7.1 zone. Nothing in
Phases 3–5 is computed, and §4.3's own rationale is about *our* analysis being frozen before
the replication set is examined, not about whether GCP's published arithmetic can be
re-executed.

**The residual, stated rather than argued away.** `per_event_chi2` does hand an analyst a
per-event number for 2015 events, and an analyst who studied that distribution before freezing
the main analysis would have learned something about the replication set — from public data,
but learned it. §4.3's protection is procedural, and this is the seam in it. The mitigation is
that no code consumes `per_event_chi2` (`grep -rn reproduce_stouffer_z src/` outside
`acquisition/` → 0), so the exposure is a human one and is now disclosed here rather than
discovered later.

Per `CLAUDE.md`'s first integrity rule — *"a sceptical reader should be able to tell, line by
line, which decisions were locked before unblinding"* — this is that line. Post-lock, any change
here goes to `docs/amendments.md` per §13, not here.

## 2026-09-10 — §4.2 is silent on GCP's Include column, and Phase 1 and Phase 4 want opposite answers. Both arms stated, **neither adopted**

`acquisition/` chunk 3 (finding S3, then the close-out sweep) found that
`anomaly.enrichment.from_event_registry` carried `include_excluded: bool = False`, so the
**Phase-4 enrichment contrast silently inherited GCP's own curation of the event set** — every
event GCP marked `No` was dropped before the contrast was computed.

§4.2 does not authorise that. Its four exclusions are rotten-egg trials, out-of-bound trials
(flagged and *retained*), events with > 30 % null trials, and events "without a clearly-specified
start time, end time, or analysis recipe". The word "Include" occurs in §4.2 **zero times**
(measured). So the filter is an unregistered event-set decision on a primary contrast, which is
the analytical-flexibility critique the whole project is built to answer — post-hoc event
curation is one of the four `CLAUDE.md` names.

**Why this is a genuine fork and not an oversight.** The two consumers of an `EventRegistry`
need opposite things, and one rule was serving both:

| consumer | what it needs | why |
|---|---|---|
| `validate.reproduce_stouffer_z` (§11) | **must** honour the Include column | §11 asks it to reproduce GCP's *published* Z = 7.31. That is a reproduction of someone else's analysis, and reproducing it on a different event set makes the gate meaningless. |
| `enrichment` (§6.6, Phase 4) | arguably must **not** | §6.6 asks whether an unsupervised, label-independent scan coincides with events. Filtering the contrast by GCP's curation reintroduces the labels one level up, and the label-independence of the unsupervised phase is the defence being offered. |

### The two arms

**Arm A — inherit GCP's curation (`include_excluded=False`).** Faithful to the published event
set; the Phase-4 result is then directly comparable to GCP's own claims. Cost: it imports
whatever selection produced that column. If GCP excluded events after seeing results, Phase 4
inherits that flexibility, and no diff can show it.

**Arm B — label-independent (`include_excluded=True`).** The scan's event set is the registry as
published, unfiltered by anyone's later judgement, which is what §6.6's pitch actually claims.
Cost: the contrast includes events GCP itself considered unusable — redundant predictions, "Bad
data period", "Indp Part" — so a null result is weaker evidence and a positive one invites the
objection that it rests on events the originators disowned.

A third option exists and may be the right one: **report both**, as §8 already does for the
out-of-bound retention — that bullet's whole design is "make the exclusion a reported
sensitivity analysis rather than an invisible pre-processing step", and this is the same shape.

### What was done, and what was deliberately not

**Not decided.** Adopting either arm here would be choosing an event set for a primary contrast
at the keyboard, and the number that should inform it does not exist: the 2026-05-05 scrape
recorded the recipe and resolution vocabularies but **no Include-column counts**, so how many
events GCP rejected — and therefore how much this moves — is unknown until the registry page is
reachable again (`global-mind.org` has returned HTTP 404 since 2026-05-06,
`docs/freeze_provenance.md` §2).

**Done:** the choice can no longer be made silently. `include_excluded` is now a **required
keyword with no default**, matching the precedent `phase4_anomaly_scan` already sets for
`synthetic_stand_in` ("Required, no default — explicit at the call site"). There is no
production caller yet — `phase4_anomaly_scan` takes `events` from its caller and mentions the
adapter only in prose — so the first caller to exist must state its arm, and `mypy --strict`
enforces it. Registered as `s1-phase4-event-set-curation`.

This is the pre-registration discipline arriving **before** the decision rather than being
retrofitted after it, which is the only order in which it means anything.

## 2026-09-10 — A hedged `Yes?` in the Include column: the bit preserved, the routing left open

The same sweep found that a bare `Yes?` parsed to `include_status="accepted"`,
`include_note=None` — **byte-identical to a bare `Yes`** — so a hedged acceptance was
unrecoverable from the record. `Yes?` is a real registry value: the committed real-data-derived
fixture carries `Yes? Post Facto Analysis`, scraped 2026-05-05, and
`docs/phase1_diagnostics.md` item 8 names that form independently of the parser.

`EventRecord` now carries `include_hedged: bool`. It is **not** folded into `include_status`,
and that is the point: whether a hedged verdict should route to `accepted`, to
`accepted_with_note`, or to a status of its own is the open question
`s1-hedged-include-verdict`, and minting a status would decide it. §4.2 enumerates its
exclusions and says nothing about a hedged verdict; §11's five open items have no
Include-column counterpart. Nothing reads the flag yet, and `is_excluded` is unchanged.

The reason to keep it now rather than when the question is decided is that the information is
**destroyed at parse time**. Recording it makes the question answerable by counting the moment
the full page is reachable; discarding it means the count can never be taken from a stored
registry. Exactly one of the eleven committed rows is hedged (event 17), which is the only
frequency evidence that exists — the scrape recorded no Include-column counts.

*Decided 2026-12-05 by the owner: a hedged acceptance is an acceptance with a note
(`docs/amendments.md` 2026-12-05, §4.2). On the 2026-09-26 snapshot the one hedged row is #17,
whose comment already made it one.*

---

## 2026-09-17 — §7.6 directional region: rebuilt on the sign-flip parity, its threshold fixed by argument, its verification pre-committed

**Status: proposed, not adopted.** §7.6 keeps its 2026-08-24 directional cut until the verification
below has run and `docs/amendments.md` records the change. This entry is the pre-commitment: the
quantity, the threshold, the cells, the sizes, the seed, the pass criteria and the fallback are all
fixed here, in the same commit as the code that implements them, before any replicate at the
verification geometry has run.

**What prompted it.** `docs/phase6_diagnostics.md` 2026-09-17 measured what §7.6's directional
region (level-5 share ≳ 0.45 ∧ level-2 share ≲ 0.10, at c = 0.5) does across effect sizes. It
reaches its region only above **≈ 0.375σ per egg — about 60σ per 900-s window**. Its calibration
cells were 0.5σ and 1.0σ (82σ and 164σ per window). At the GCP's scale — whichever way that is
sized, a window whose mean z is Z₀ (δ = 0.00203σ) or one whose netvar Z is Z₀ (δ = 0.0229σ) — a
consistent shift reads **"neither"**: its level profile is [0.43, 0.11, 0.35, 0.05, 0.07], its energy
at levels 1 and 3. Confirmed through the real harness: 0 directional reads in 52 small-shift
replicates. §7.6's stated reason — the sub-path lead-lag "moves a directional effect's signature
energy to the top levels" — describes a steep ramp, true only far above the scale that matters, so
Outcome 12 was unreachable exactly where it would be read.

The project lead's decision (2026-09-17): record the measurements first, then rebuild the directional
rule in its own dated amendment, with its own argument and calibration.

### The quantity: the sign-breaking share of the detected difference

A level-*n* signature coordinate of the §5.1 lift is an iterated integral over a word of *n* letters
from four channels — two time, two path (`S_lead`, `S_lag`). It is multilinear in the increments of
the channels its word names, and negating the network z-series negates the path channels and fixes
the time channels. So a word with *k* path letters obeys

    S^w(lift(−z)) = (−1)^k · S^w(lift(z)),

and the whole feature map satisfies `f(−z) = D·f(z)` with `D = diag(±1)`. Checked on the real feature
map: all 1,364 coordinates at L = 5 are exactly ±1 under negation, 682 each way.

The consequence is exact. If an effect leaves the law of the z-series unchanged under negation — it
has no preferred direction — then every sign-flipping ("odd") coordinate has expectation zero in the
event windows *and* the baselines, and so contributes **exactly zero** to the expected linear-kernel
MMD², at every size. Inter-egg correlation, variance inflation, temporal correlation, and a shift
whose sign varies evenly across events are all of this kind. Only a direction-preferring effect can
put expected MMD² on the odd coordinates. *(Corrected 2026-10-01, amendment 2026-10-01, third entry:
the shift qualifies when each event's sign is an independent fair coin. An exactly balanced
half-up, half-down set is not identically distributed, and the unbiased estimator's odd part then has
expectation −‖a‖²/(n − 1); the verification's sign-mixed cell was that case. Review, chunk 5,
claims C2.)* The rule reads

    odd_share = Σ_n MMD²_(n),odd / MMD²_{≤5}

computed from Test B's observed statistic on the same φ-scaled blocks (`TestBResult.odd_share`).

**Why this is not size-dependent the way level shares are.** A level share asks *where across levels*
an effect's movement lands, which for a shift depends on how nonlinear the shift's contribution is at
its size — linear terms dominate a faint tilt, high powers a steep ramp. The odd share asks *which
kind of coordinate* moved, and the answer is fixed by the effect's symmetry, not its size. Measured
in expectation at L = 5, c = 0.5 (K = 300,000 sub-paths, common random numbers; diagnostics
2026-09-17): a consistent shift gives **0.9999** at δ = 0.00203σ, **0.985** at the netvar-matched
0.0229σ, falling to a minimum of **0.59** at 0.25–0.3σ, and rising again to **0.86** at 1σ.
Direction-free effects give 0 (Monte Carlo residue ~10⁻⁵).

### The threshold, fixed by argument: `odd_share ≥ 0.5`

"Directional dominant" is read literally: the sign-breaking part is the **majority** of the detected
difference. The number follows from that meaning, not from a calibration run, which removes the one
choice a verification could otherwise be accused of steering. Its expected margins are 0.09 below the
lowest pure-shift value (0.59) and 0.5 above every direction-free effect. Whether finite samples
respect those margins at the production geometry is the question the verification answers; it does
not get to move the number.

The retired cut was calibrated on the only two shift sizes it had been measured at; reading them
again under the new rule, both remain directional (0.67 and 0.86), so no case the old region
classified as directional is lost.

### The correlation region is unchanged; one tie-break is added

Level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15 stays exactly as re-derived 2026-08-24 and retained
2026-09-01. With the directional region now reading a different quantity, the two regions are no
longer disjoint by construction: a mixture of the two mechanisms can carry a correlational level
profile while most of its detected difference breaks sign symmetry. In expectation that happens in a
narrow band — coherence at 5ρ_w plus a shift of 0.005σ, 0.0065σ, 0.008σ and 0.012σ has odd share
0.41, 0.54, 0.63 and 0.77, with level-2 shares 0.31, 0.26, 0.23 and 0.18, so only the 0.0065σ mixture
sits in both regions.

**A profile both regions claim is reported as neither.** Handing it to either branch would put a
single mechanism label on a profile that singles out neither. Abstaining is a reported outcome under
§7.3, and — the property that decides it — the clause can only *remove* a correlational label, never
add one, which is the safe direction for the branch that carries the study's expected outcome
(2026-09-01's third reason, applied the other way round). The verification gates that the clause
binds on at most 1% of the correlation branch's own calibration cells.

### Scope

The rule is defined at L = 5 and c = 0.5 — where §7.6 already is — and the implementation refuses any
other depth or c. The parity identity holds at every depth and c, but the directional lower bound
(0.59) was measured only at L = 5, c = 0.5.

**What the rebuild does not fix.** A shift whose sign varies evenly across events has odd share 0, so
it is correctly *not* directional: pooled over events it has no direction. But its level profile
matches inter-egg correlation ([0.00, 0.49, 0.09, 0.38, 0.04] against [0.00, 0.46, 0.10, 0.39, 0.05]),
and at the GCP's own netvar size it is detected (Test A 20/20 at 450/1,500 windows) and labelled
correlational by §7.6 (20/20). That is a limitation of the **correlation** branch, recorded in the
2026-09-17 diagnostics with the discriminator that would address it — within level 2, coherence
raises the squared 3-second displacement and the sum of squared steps equally, while a window-long
shift raises the first three times as much — and left as a decision of its own. §7.8-C2 already
discloses the Outcome-4 ambiguity it belongs to.

### The verification, pre-committed

Implemented in `src/gcpsig/controls/runners/level_locus_verification.py` (plan, generators, per-
replicate measurement through `run_test_b_on_features` and `classify_level_locus`, criteria) and run
by `scripts/study1_level_locus_verification.py`. The rule under test is the one in
`src/gcpsig/supervised/level_locus.py`, not a copy of its thresholds.

**Geometry:** production — N = 30 eggs, T = 900 s, 450 event and 4,500 baseline windows, τ_s = 3,
L = 5, c = 0.5. **Replicates:** 200 per cell. **Seed:** 2026091703, combined with each cell label
through `blake2b` (never the salted `hash()`) and the replicate index. B = 100: neither the shares nor
the odd share depend on it.

| cell | injection | role |
|---|---|---|
| `push_mean_z_matched` | shift δ = 0.00203σ (window mean z = Z₀) | directional, **reported** |
| `push_netvar_matched` | shift δ = 0.0229σ (window netvar Z = Z₀) | directional, gated |
| `push_0.1`, `push_0.3`, `push_0.5`, `push_1.0` | shift δ | directional, gated |
| `coherence_rho_w`, `coherence_5rho_w` | generator (ii) at ρ_w, 5ρ_w | direction-free, gated (+ non-interference) |
| `mixed_push_netvar_matched` | half the windows +0.0229σ, half −0.0229σ | direction-free, gated |
| `variance_inflation_1.03` | generator (iii), scale 1.03 | direction-free, gated |
| `temporal_ar_0.02` | per-egg AR(1), lag-1 correlation 0.02 | direction-free, gated |
| `coherence_5rho_w_plus_push_{0.005, 0.0065, 0.012}` | both mechanisms | mixture, **reported** |

The weakest directional anchor is reported rather than gated because it carries only ≈ 5× the
expected signal of the design's 80%-power point, so a shortfall there is a power statement, not a
misclassification. The mixtures are reported because no pass criterion can score a profile that
carries both mechanisms fairly; they exist to show the threshold and the tie-break acting.

**Pass criteria — all must hold:**

1. **Sensitivity.** Every gated directional cell reads directional in ≥ 95% of its non-degenerate
   replicates.
2. **Specificity.** Every gated direction-free cell reads directional in ≤ 1% of its non-degenerate
   replicates.
3. **Non-interference.** In each coherence cell, both regions hold in ≤ 1% of non-degenerate
   replicates.
4. **Completeness.** Every gated cell has exactly 200 replicates, at most 10% with a non-positive total.

**Fallback.** If any criterion fails, the rule is not adopted: §7.6 keeps its 2026-08-24 cut, the
failure is recorded in the diagnostics, and §7.6 gains a disclosure that its directional region
cannot be reached by a directional effect at the scale the study is built for.

**What the unamended protocol would have produced** is recorded on every replicate
(`retired_region`), as the lock-in clause asks of any change.

**Provenance.** Measurements: `docs/phase6_diagnostics.md` 2026-09-17 and
`scripts/study1_level_locus_parity.py`. Decision to rebuild: the project lead, 2026-09-17. A smoke
run of every cell at 20 event / 40 baseline windows checked the pipeline before this commit; no
replicate at the verification geometry had run.

---

## 2026-09-18 — §7.6 correlation region: a persistence conjunct for the 1-second timescale, its threshold fixed by argument, its verification pre-committed

**Status: proposed, not adopted.** §7.6's correlation region keeps its 2026-08-24 form until the
verification below has run and `docs/amendments.md` records the change. This entry is the
pre-commitment, made in the same commit as the code, before any replicate at the verification
geometry. It is a proposal of its own, separate from the directional rebuild of 2026-09-17, and can be
adopted or refused independently of it.

**What prompted it.** `docs/phase6_diagnostics.md` 2026-09-17 (Finding 5): a push whose sign varies
evenly across events has the level profile of inter-egg correlation, is detected at the GCP's own
netvar size (Test A 20/20), and §7.6 labels it the correlational — Outcome 4 / Outcome 1 — locus
(20/20). The project lead asked on 2026-09-17 for it to be fixed by its own amendment under the same
discipline. The measurements the design turned on are the 2026-09-17 second entry.

### What the label is to mean — decided before the rule was written

Those measurements showed the fix could not be scoped to the push. A push constant over a window with
a random sign per event is inter-egg correlation whose shared factor never refreshes within the
window; it lies at one end of a continuum whose other end is the fresh-each-second correlation §7.4
names ("the network variance (inter-egg correlation) … consistent with Bancel–Nelson (2008)"), and
every persistent effect — within-egg temporal correlation, inter-egg correlation with a persistent
shared factor — reads "correlation" under the 2026-08-24 rule. So the choice was what the label means,
and it was put to the lead with three options: the 1-second timescale; push-only via level-3 lag
structure; disclosure only. **The lead chose the 1-second timescale** — the reading of Bancel & Nelson's
blocking result ("driven by inter-RNG correlations on a 1-second time scale"). Everything below
follows from that choice; none of it chose it.

### The quantity: the persistence share

Per τ_s = 3 sub-path, exactly: `S^{lead,lag} − S^{lag,lead}` is the sum of squared steps Q, and
`S^{lag,lead}` is the sum of cross-second products C (lead-lag area and shuffle identities; error
3.6 × 10⁻¹⁵ through the real feature map). From the event-minus-baseline mean differences of those two
coordinates, in z units:

    q̂ = Δ̂Q  (fresh each second),   p̂ = 2·Δ̂C  (carried over between seconds),
    persistence share π̂ = |p̂| / (|p̂| + |q̂|).

For a stationary effect with per-second variance excess v and cross-second covariances γ₁, γ₂, exactly
q = 3v and p = 2(2γ₁ + γ₂). So π = 0 for inter-egg correlation and variance inflation (any effect fresh
each second); 2/3 for a window-long shift of either sign; 1 for within-egg AR; and for inter-egg
correlation whose shared factor has lag-1 autocorrelation φ, π rises continuously with φ, reaching 0.5
at φ = 0.5652 (N = 30). For a blend of coherence and a sign-mixed push, π < 0.5 exactly when the push's
share of the netvar excess is the smaller.

It is computed in Test B (`TestBResult.persistence_share`, with `level2_persistent_excess` and
`level2_contemporaneous_excess`), from the observed samples only, like the level shares.

### The rule and its threshold, fixed by argument

    correlation region := level-2 share ≥ 0.25 ∧ level-5 share ≤ 0.15 ∧ persistence share < 0.5

**The fresh-each-second part must be the majority** of the level-2 second-moment excess — the same
"majority" reading that fixed the directional threshold, and strict, because exactly half is not a
majority. The 0.25 and 0.15 cuts are untouched. The conjunct can only **remove** a correlational label,
never add one.

### What changes, stated so the amendment cannot present it as incidental

- A sign-mixed push, within-egg temporal correlation, and inter-egg correlation whose shared factor
  persists past φ ≈ 0.57 (correlation time beyond ≈ 2 s) leave the correlation locus and read
  **neither**, with π reported beside the full level profile.
- §7.8-C2's disclosure — that "level-1 null + level-2+ reject" admits a temporal-structure reading and a
  bidirectional mean-shift reading — becomes a separation: both readings now sit outside the label, and
  C2's supplementary per-category level-1 check still bears on the second. `proposal_v2.tex` §3.6's
  second source of a correlational signal (correlated changes in within-egg temporal structure) would no
  longer produce the correlational label. Both are cascades for the adoption amendment.
- Variance inflation (generator (iii)) keeps the label, exactly as now; Phase 5 still separates
  Outcome 1 from Outcome 6.

### Independence from the directional proposal

The rule is two predicates in `src/gcpsig/supervised/level_locus.py` — `in_correlation_region` and
`in_directional_region` — joined by the tie-break (both → neither). Every criterion below reads the
correlation region only, conditioned on the 2026-08-24 correlation region holding, so the verdict
means the same whichever directional region is adopted.

**If both proposals are adopted,** one interaction remains: a direction-free replicate that the
directional verification (5c82b21, array 1008732[]) counted as *neither* by the tie-break — odd share
≥ 0.5 and inside the old correlation region — would read *directional* once the conjunct removes it from
the correlation region. That verification records `directional_region` on every replicate independently
of the tie-break, and that count is an upper bound on the combined rule's directional reads. **The
adoption amendment for whichever proposal is adopted second reports the combined rule's directional
specificity from those recorded counts**, against the same ≤ 1% criterion; no re-run is needed to know
it.

### The verification, pre-committed

Implemented in `src/gcpsig/controls/runners/level_locus_persistence_verification.py`, run by
`scripts/study1_level_locus_persistence_verification.py`, reading the rule through
`in_correlation_region` itself. **Geometry:** production (N = 30, T = 900 s, 450 event / 4,500 baseline
windows, τ_s = 3, L = 5, c = 0.5). **Replicates:** 200 per cell. **Seed:** 2026091704 (blake2b of the
label, replicate index). B = 100, which moves nothing read here.

| cell | injection | expected π | role |
|---|---|---|---|
| `coherence_rho_w`, `coherence_5rho_w` | generator (ii) | 0 | retain, gated |
| `variance_inflation_1.03` | generator (iii) | 0 | retain, gated |
| `coherence_5rho_w_factor_ar_0.2` | (ii) with AR(0.2) shared factor | 0.233 | retain, gated |
| `mixed_push_netvar_matched` | half +0.0229σ, half −0.0229σ | 0.668 (2/3; see below) | exclude, gated |
| `temporal_ar_0.02` | within-egg AR(1) | 1 | exclude, gated |
| `coherence_rho_w_factor_ar_0.9` | (ii) with AR(0.9) shared factor | 0.643 | exclude, gated |
| `coherence_rho_star` | generator (ii) at ρ* | 0 | reported |
| `coherence_rho_w_factor_ar_0.2`, `_0.5` | persistent factor at the weak anchor | 0.233, 0.463 | reported |
| `coherence_rho_w_plus_mixed_push_{half,equal,double}` | blends at push:coherence netvar 1:2, 1:1, 2:1 | 0.40, 0.50, 0.57 | reported |
| `mixed_push_rho_star_equivalent` | the mixed push only just detectable (0.01275σ) | 0.668 (2/3; see below) | reported |

*(Corrected 2026-10-01: the push π is 2/3, 0.66670 under the generator's 1 − δ²/200 trial variance;
0.668 came from a 1 − δ²/8 model, 25× too large (`docs/phase6_diagnostics.md` 2026-09-17 correction;
review, chunk 5, claims C7). No criterion reads it.)*

Reported cells are those where finite-sample noise at a weak anchor, or the boundary itself, decides —
no pass criterion scores them fairly. The retention cell for a persistent factor is placed at 5·ρ_w,
where the signal makes π̂ informative; the same factor at ρ_w is reported.

**Pass criteria — all must hold.** For each gated cell, *base* = live replicates (positive total) in
which the 2026-08-24 correlation region holds; *removed* = base replicates with π̂ ≥ 0.5.

1. **Retention.** Every retain cell: removed ≤ 1% of base.
2. **Exclusion.** Every exclude cell: removed ≥ 95% of base.
3. **Coverage.** Every gated cell: base ≥ 50% of live replicates.
4. **Completeness.** Every gated cell: exactly 200 replicates, at most 10% with a non-positive total.

The 1% and 95% bounds are the directional verification's, carried over rather than chosen again.

**Fallback.** If any criterion fails, the conjunct is not adopted: the correlation region stays as
written, the failure is recorded in the diagnostics, and §7.6 gains a disclosure that its correlation
label cannot tell fresh-each-second structure from persistent structure — including a sign-mixed push —
with the persistence share reported beside the label.

**Every replicate also records** the 2026-08-24 reading, both directional regions and the combined
locus, so the report can say what the unamended protocol would have produced.

**Provenance.** Measurements: `docs/phase6_diagnostics.md` 2026-09-17, both entries;
`scripts/study1_level_locus_parity.py persistence`. Scope decision and the request for this amendment:
the project lead, 2026-09-17. A smoke run of every cell at 20 event / 40 baseline windows checked the
pipeline before this commit; no replicate at the verification geometry has run.

## 2026-09-18 (second entry) — §7.8-C2: a lag reading that separates the two persistent mechanisms, its thresholds fixed by argument, its verification pre-committed

**Status: proposed, not adopted.** §7.8-C2 keeps its adopted text — including the disclosed limit this
entry addresses — until the verification below has run and `docs/amendments.md` records the change.
This entry is the pre-commitment, made in the same commit as the code, before any replicate of the
verification's plan beyond one smoke replicate.

**What prompted it.** Adopting the persistence conjunct (`docs/amendments.md` 2026-09-18, second entry)
left a disclosed limit in §7.8-C2: the conjunct moves a window-long bidirectional push and within-egg
temporal correlation out of the correlation locus, but "does **not** … tell those two apart from each
other — they differ in how the cross-second excess depends on lag, which the level-2 coordinates sum
over". On 2026-09-18 the project lead asked for that to be taken care of. The measurements this design
turned on are `docs/phase6_diagnostics.md` 2026-09-18, third entry.

### What this is not

It is **not** option 2 of 2026-09-17 ("push-only via level-3 lag structure"), which would have changed
what the correlation label means. The lead chose the 1-second timescale; that stands, and nothing here
touches §7.6. This adds a reading *inside* §7.8-C2, among profiles the conjunct has already removed from
the correlation locus, to say which persistent mechanism they carry. **It moves no §7.4 outcome and no
§7.6 region.**

### The quantity: per-lag excesses, recovered exactly

The quadratic signature coordinates (words with two path letters) of the §5.1 lift are an exact linear
image of a τ_s = 3 sub-path's six moments x_i x_j; from depth 4 the image is injective, and its inverse
returns those moments to 3.4 × 10⁻¹³ with no distributional assumption. Level 2 alone sees only the two
totals, which is the disclosed limit; level 3 is where lags 1 and 2 separate. Averaging by separation
gives, per window, the mean products at lags 0, 1 and 2; differencing event against baseline gives the
excesses γ̂₀ (variance), γ̂₁, γ̂₂, with their sampling covariance from the per-window spread
(`TestBResult.lag_excess`, `lag_excess_covariance`, `lag_decay_ratio = γ̂₂/γ̂₁`; computed only when the
caller passes τ_s, and refused at τ_s = 15, where no readout exists).

A push of either sign adds μ² to every product in its window, so **γ₂ = γ₁**. Temporal correlation with
per-second decay φ gives **γ₂ = φ·γ₁**. That is the separation the level-2 total cannot make.

### The reading, and its thresholds fixed by argument

    d = γ̂₂ − γ̂₁/2,    SE(d) from the covariance
    FLAT        if γ̂₁ > 1.96·SE(γ̂₁)  and  d >  1.96·SE(d)
    DECAYING    if γ̂₁ > 1.96·SE(γ̂₁)  and  d < −1.96·SE(d)
    UNRESOLVED  otherwise

- **½** — "at least half the lag-1 excess survives one more second", i.e. a correlation time of
  1/ln 2 ≈ 1.44 s: the persistent part either carries across the second or it does not, on the same
  one-second scale the lead gave the correlation label. It is the midpoint of the flat case (1) and a
  structure that has gone within a second (0), and it is not selected from any run.
- **1.96** — the protocol's α = 0.05, two-sided: a reading is given only when its interval excludes the
  threshold, and the lag-1 excess must itself be resolved, so there is a persistent part to read.
- **Why an interval, not a point cut on γ̂₂/γ̂₁**: measured (diagnostics §4). For a flat effect whose γ₁
  is three standard errors, the point cut reads "decaying" one time in six; the interval, one time in 645,
  saying "unresolved" instead of guessing. The ratio has no usable error when its denominator is noisy,
  and the contrast's error needs the lag covariance, which a push makes non-zero.

It lives in `src/gcpsig/supervised/lag_structure.py` (`classify_lag_structure`, `lag_contrast`).

### What changes, if adopted

- §7.8-C2: the per-category level-1 check stops being the only disambiguator. Among profiles the
  persistence conjunct removes, **FLAT** indicates a window-long push — bidirectional if the §7.6
  sign-breaking share is small, directional if it is large (those already read *directional*) — and
  **DECAYING** indicates temporal correlation on the one-second scale. The per-category check remains
  as corroboration of the bidirectional reading, from an independent direction (labels, not lags).
- Test B reports the three lag excesses and their covariance at the headline τ_s.
- Nothing else.

### What it cannot do — disclosed with the reading, not after it

- **Slow decay reads flat.** A shared factor with φ = 0.9 has γ₂/γ₁ = 0.9 and is FLAT by definition. With
  lags 1 and 2 only, decay slower than about 0.7 per second cannot be told from none; τ_s = 15 cannot help.
- **Within-egg and inter-egg temporal correlation both read DECAYING.** Their lag-0 excess differs and
  is reported; no reading is built on it.
- **Mixed and consistent pushes both read FLAT**; the sign-breaking share separates them.
- **On the boundary** (φ = ½) the reading is decided by noise and is mostly UNRESOLVED.

### The verification, pre-committed

Implemented in `src/gcpsig/controls/runners/lag_structure_verification.py`, run by
`scripts/study1_lag_structure_verification.py`, reading through `classify_lag_structure` itself.
**Every injection is a cell the two §7.6 verifications already ran**, referenced by label from their
committed plans and drawn by their own generators, so no size is re-derived. **Geometry:** production
(N = 30, T = 900 s, 450 / 4,500 windows, τ_s = 3, L = 5, c = 0.5). **Replicates:** 200 per cell.
**Seed:** 2026091805 (blake2b of the label, replicate index). B = 100, which moves nothing read here.

| cell | source plan | expected | predicted flat / decaying (diagnostics §4) | gated |
|---|---|---|---|---|
| `mixed_push_netvar_matched` | persistence | flat | 0.752 / 1 × 10⁻⁶ | misread + resolution |
| `push_netvar_matched` | directional | flat | 0.752 / 1 × 10⁻⁶ | misread + resolution |
| `push_0.1` | directional | flat | ≈ 1 / 0 — not in §4; estimated: γ₁ = N·δ² = 0.30, some 120 SE even allowing for the push's own variance | misread + resolution |
| `coherence_rho_w_plus_mixed_push_equal`, `_double` | persistence | flat | 0.752, 0.9995 / ≤ 1 × 10⁻⁶ | misread + resolution |
| `coherence_rho_w_plus_mixed_push_half` | persistence | flat | 0.248 / 5.5 × 10⁻⁴ | misread |
| `mixed_push_rho_star_equivalent` | persistence | flat | 0.060 / 2.6 × 10⁻³ | misread |
| `temporal_ar_0.02` | persistence | decaying | 0 / 0.896 | misread + resolution |
| `coherence_5rho_w_factor_ar_0.2` | persistence | decaying | 2 × 10⁻⁴ / 0.374 | misread |
| `coherence_rho_w_factor_ar_0.2` | persistence | decaying | 1.1 × 10⁻³ / 0.034 | misread |
| `coherence_rho_star`, `_rho_w`, `_5rho_w`, `variance_inflation_1.03` | persistence | fresh | labelled 0.0028 | fresh |
| `coherence_rho_w_factor_ar_0.5` | persistence | — (on the threshold) | 0.023 / 0.025 | reported |
| `coherence_rho_w_factor_ar_0.9` | persistence | — (flat by definition) | 0.503 / 5 × 10⁻⁵ | reported |

**Pass criteria — all must hold.** Every replicate is read; the reading does not depend on the MMD
total.

1. **No misreading.** Every flat cell: DECAYING in ≤ 1% of replicates. Every decaying cell: FLAT in ≤ 1%.
2. **Resolution.** Every resolution-gated cell: its expected reading in ≥ 50% of replicates — at the
   disguise's own size the reading must resolve more often than not, or it does not do the job it is
   built for.
3. **Fresh stays unlabelled.** Every fresh cell: FLAT or DECAYING in ≤ 5% — the two-sided resolution
   level itself.
4. **Completeness.** Every gated cell: exactly 200 replicates.

The 1% misread bound is the directional verification's specificity bound, carried over. Its tightest
cell is the push at the ρ* size (predicted 0.26% decaying), where chance alone fails the criterion about
one time in 60 — accepted, because the claim being tested is exactly that a flat effect is rarely read
as decaying, and that is where it is hardest.

**Fallback.** If any criterion fails, the reading is not adopted: §7.8-C2 keeps its disclosed limit,
Test B still reports the per-lag excesses and their covariance, and the per-category level-1 check stays
the only disambiguator. The failure is recorded in the diagnostics.

**Every replicate also records** the persistence share, the odd share and the correlation region, so the
report can give the reading's rates among the replicates the conjunct actually removes. *(Corrected
2026-10-01: the records carry the adopted region's verdict but no 2026-08-24 base flag or level shares,
so the conjunct's removals cannot be rebuilt from them; the reported rates counted persistence share
≥ 0.5 over every replicate. The exact rate is owed from a re-run with the base flag. Review, chunk 5,
claims C1; amendment 2026-10-01, third entry.)*

**Provenance.** Measurements: `docs/phase6_diagnostics.md` 2026-09-18, third entry;
`scripts/study1_level_locus_parity.py lag`. Request: the project lead, 2026-09-18. Before this commit the
pipeline was checked by the unit tests at 8 / 12 windows and by one replicate of `temporal_ar_0.02` at
the verification geometry (seed 2026091805, replicate 0, which the run will recompute identically). It
read DECAYING — γ̂₁ = 0.0210 at 10.5 standard errors, contrast at −4.0 — in 136 s and 1.6 GB on one core.
Disclosed because it was seen before this commit; no other replicate at the verification geometry has
run.

## 2026-09-21 — Phase 4's fate: the owner chose the `full` window rule, and what that forces

**Status: decisions recorded, nothing amended.** §6.6 keeps its adopted text. This entry records three
owner decisions of 2026-09-21, the tension between two of them, and the pre-committed measurement that
has to run before any of it can reach the protocol.

**What prompted it.** Job 1009265 found Phase-4 enrichment has no power at the GCP's reported size, and
the lead asked whether the phase should be trimmed. The measurements that followed — 1009364[], 1009365,
1009481[], and 1009608[] — are recorded in `docs/phase4_diagnostics.md` 2026-09-19 (both entries) and
2026-09-20. On 2026-09-21 the options were put to the lead with those numbers.

### The decisions

1. **Phase 4 pursues the `full` window rule** (option B of four). The literature-supported aggregation
   route replaces the top-500 count, and the target is the configuration that weights *every* window of
   an event's registered run — the one with 0.925/0.840 power against effects **spread** over the
   registered period — rather than the `central` rule, which is already calibrated but sees only
   concentrated effects. *Rationale (the lead's): it is the only option that would extend the design's
   reach past the §7.8-A4 scope limit, under which a null is uninformative against the uniform-field
   reading.*
2. **The fixed-date exposure is handled by a pre-registered exclusion sensitivity**, not by an event-set
   change made silently and not by disclosure alone: the 34 events recurring 29 Dec – 4 Jan get an arm
   that reports the analysis with them removed.
3. **Outcome 1 keeps its Phase-4 enrichment conjunct**, with the disclosed scope that it can fire for a
   concentrated effect and, until the `full` rule is calibrated, not for a spread one. No §7.4 amendment.

### The tension in 1 + 2, and why it is not a formality

`full` is **not calibrated**: its Type-I reaches 0.050 at a nominal 0.01 under a 0.3× New-Year bump, and
harmonic de-seasonalisation does not repair it (0.048; `docs/phase4_diagnostics.md` 2026-09-20). A
*reported* sensitivity arm does not calibrate a headline. So decision 1 needs the repair **inside** the
headline, while decision 2 as stated leaves the headline's event set intact.

The candidate repairs are not interchangeable, and the reason is a confound that no method can undo:

> **A fixed-date instrument artifact and a genuinely recurring annual event are the same object to any
> label-free statistic.** The 34 events are largely New Year celebrations — a registered event class.
> Both are elevated at the same day-of-year, every year.

That has three consequences, and they decide the shape of the whole repair:

- **A day-of-year profile removal deletes the effect it is meant to protect.** Pooling the window
  statistic by day-of-year across the archive's 15 years — the natural fix, and the one `dsh` cannot
  perform because annual + semiannual harmonics cannot represent a one-week bump — would subtract
  exactly the elevation a real New-Year effect would produce. It is the Study-2 de-diurnalisation
  pattern applied to the wrong axis: there, the removed structure is a nuisance by assumption; here it
  is a candidate signal.
- **Excluding the events removes the confound and the events together**, which is honest and is the only
  operation that does not pretend to separate them. 1009481 said as much already: no label-free method
  can separate a recurring event from a date-fixed instrument feature.
- **Therefore the coherent form of decisions 1 + 2 is the lead's arm with its priorities swapped**: the
  **excluded-event set becomes the calibrated headline**, and the **all-events result is the reported
  sensitivity arm**. Nothing is discarded, both numbers are published, and the number carrying the
  decision is the one whose Type-I is nominal. This is a *proposal*, put to the lead only after the
  measurement below — it depends on exclusion actually restoring calibration, which has not been
  measured.

### The pre-committed measurement

One array, evaluating candidate repairs of the `full` rule. All of them are re-aggregations of the same
archive-wide normal scores, so the expensive part — one kNN pass per replicate, ~35 core-min — is shared,
and the marginal cost of each extra repair, null and event geometry is negligible.

**Repairs measured (all label-free):**

- **`excl`** — the event set with every event whose registered run overlaps 29 Dec – 4 Jan removed
  (M 443 → 409 at the 2026-09-19 registry snapshot). The headline candidate.
- **`dsy`** — a day-of-year profile of the normal scores, pooled across years, **leave-one-year-out** so
  a day's own year does not estimate its own baseline, smoothed over ±3 days. Measured *despite* the
  confound above, because it bounds what the confound costs: the gap between its Type-I repair and its
  power loss on a concentrated effect is the price of subtracting a candidate signal.
- **`year`** — the 798-shift whole-year ± 28 d null, carried forward from 1009481 for reference; it
  repaired smooth seasonality there and failed under era drift.
- **`raw` and `dsh`** — the two already measured, as the comparison column.

**Cells:**

- **Type-I**, 400 replicates each: the New-Year bump at **0.1×, 0.3× and 1.0×** (a dose-response, which
  1009481 flagged as owed and which fixes the tolerance), plus `era_1`, `seasonal_0.3` and `mix_1` as
  regression checks that a repair does not break a case already nominal.
- **Power**, 200 replicates: the 12 cells of 1009608 under the `full` rule, so the power cost of each
  repair is measured on the same effects — in particular whether `excl` costs more than the √(409/443)
  = 0.96 that event count alone predicts.

**Pre-committed readings.** A repair is *adequate* if Type-I ≤ 0.015 at α = 0.01 and ≤ 0.06 at α = 0.05
on every model above, at the 0.3× bump; its *tolerance* is the largest bump size at which it stays
adequate; its *cost* is the mean power drop across the 12 cells. Adequacy at 0.3× is a screening bar,
not a pre-registered cut: nothing in §6.6 moves on this run, and whichever repair is adopted will need
its own §9-style calibration through the production pipeline.

**What the run cannot settle.** Whether the real archive carries any fixed-date structure at all — the
archive has been unreachable since 2026-05-06, so the tolerance this run measures is what a Phase-1
day-of-year diagnostic would eventually be compared against, and that diagnostic remains owed. Nor can
it separate the confound: it measures what each repair costs, not which of the two mechanisms is real.


## 2026-09-23 — Phase 4's `full` rule: settle the `era_1` cell before the design, with a reading sized to its own resolution

**Status: owner decision recorded, measurement pre-committed, nothing amended.** §6.6 keeps its adopted
text. This entry is committed in the same commit as the code that implements it, before any production
replicate.

**What prompted it.** Job 1010189 (`docs/phase4_diagnostics.md` 2026-09-23) found the New-Year exclusion
repairs the `full` rule at every bump size, and that `dsh` · `excl` · `full` has the right profile on
every model measured but one. Under `era_1` the excluded-event test read 7 of 200 at α = 0.01 against 2
expected, while the full p-value distribution was uniform and a first-order model at the measured era
size predicted a nominal cell. On 2026-09-23 the options were put to the lead — adopt now with the cell
disclosed, settle it first, or revisit `central` — and **the lead chose to settle it first.**

### Two rules, fixed before any replicate

1. **The replicates that raised the question do not vote on the answer.** The decision is read from
   **1,200 fresh `era_1` archives, replicates 1000–2199**. Not 200–1199: jobs 1009364 and 1009481
   generated `era_1` archives 0–999 from this seed family and read them with the targeted statistics, so
   starting at 1000 means no archive in the decision set has been read by any statistic in this
   project. The original 200 contribute nothing to the verdict.
2. **The reading is sized to its own resolution.** 1010189's bar was not: at 200 replicates a perfectly
   calibrated repair would have passed it 22% of the time (`docs/phase4_diagnostics.md` 2026-09-23 §5).
   This reading has three outcomes per α and states its operating characteristics in advance:

| Reading | Rule | α = 0.01 | α = 0.05 |
|---|---|---|---|
| INFLATED | one-sided binomial tail ≤ 0.005 | ≥ 23 of 1,200 | ≥ 81 of 1,200 |
| NOMINAL | one-sided 95% Clopper–Pearson upper bound within 0.02 / 0.07 | ≤ 15 | ≤ 69 |
| UNRESOLVED | neither | 16–22 | 70–80 |

- A truly calibrated cell reads NOMINAL at both levels with probability **0.781**, and INFLATED at
  either with at most **0.008**. The remaining ~21% is UNRESOLVED — an honest outcome, stated here so
  that it is not later read as a failure.
- A true rate of 0.035, the one observed, reads INFLATED at α = 0.01 with probability **1.000**; a true
  0.020 (double nominal) with **0.610**.
- The per-test false-inflation rate 0.005 keeps the two decision tests' family rate ≤ 0.01.

### The decision

- **Decision cell:** `dsh` · `excl` · `full` · day null — the combination put to the lead. **Verdict:**
  ERA-INFLATED if it reads INFLATED at either α; ERA-NOMINAL if NOMINAL at both; UNRESOLVED otherwise.
- `raw` · `excl` — the cell that raised the flag — and every other cell are reported and decide nothing.
- **An audit precedes the reading:** task 0 re-runs `era_1` replicates 0–49, and their p-values must
  equal job 1010189's task 28 exactly in every cell. Verified locally before submission — identical at a
  reduced corpus, and shown able to fail on a 10⁻⁴ perturbation of one p-value.
- A partial run prints counts and **no verdict**; the thresholds hold only at 1,200.

### What each outcome leads to — fixed now

- **ERA-NOMINAL** → `dsh` · `excl` · `full` has passed every Type-I model measured. The adoption
  amendment is put to the lead, with its own §9-style calibration through the production pipeline and
  the §6.6 cascade (the odds-ratio bar has no top-k to live on; the exhaustive 5,473-shift null against
  the B ≥ 10,000 rule).
- **ERA-INFLATED** → the `full` rule has a second calibration failure that no measured repair fixes.
  The options go back to the lead: measure an era-invariant construction (a slow detrend of the normal
  scores, or a null that preserves era), or revert to `central`.
- **UNRESOLVED** → disclosed with the rate's interval; the lead decides with that interval in hand.

**Implementation:** `scripts/study1_phase4_era_resolution.py`, calling the frozen replicate of
`scripts/study1_phase4_fullrule_rescue.py` (unchanged since `ec6f8b4`) by import. 25 array tasks
(1 audit + 24 fresh, 50 replicates each), ~2,400 core-hours.

---

## 2026-09-24 — §6.8 item 3's "power monotone in each generator's magnitude": measured for (iii) and (iv) through the full battery, at set level

**Status: owner decision recorded; the build and its runs are owed. Nothing amended.** §6.8 keeps
its text. This entry fixes how an under-specified commitment is read, before the code that will
measure it exists.

*Status, 2026-09-27:* the runner, the grids and the verdict route are built. The owner decided the
three points this reading left open: both curves are monotone, (iii)'s Phase 5 is gated at 0.10,
and the grids are matched and anchored (amendment 2026-09-27, third entry). The Atlas runs are
still owed, after chunk 4's fixes.

**What prompted it.** The `controls/runners/` chunk-1 commitments lens (finding K4,
`docs/controls_runners_review_2026-09-24.md`) found the requirement measured for only two of the
five generators:
- **(ii):** the event-set curve's monotonicity, and the legacy sweep.
- **(v):** Phase 5, via `run_outcome8_control`.
- **(i):** runnable only as a verdict the lock-in aggregator refuses.
- **(iii) variance inflation and (iv) shared volatility:** not swept anywhere.
  `run_power_sweep` raises `ValueError` for them. Reproduced 2026-09-24.

The text does not say *which* test's power, or at *what* geometry. §6.8 does say the generators
are "pushed through the full Phase 3–5 pipeline". Registered as
`s1-synthetic-injection-monotone-each-generator`, status `absent`.

**The decision (the lead, 2026-09-24): full battery, set level.** For (iii) and (iv), power is
measured as **verdict-level power through the full Phase 3–5 battery, at the §6.8.7 set geometry**.
This is the same instrument and geometry as the §6.8(v) set-scale control
(`event_set_calibration.run_outcome8_verdict_discrimination`). The monotonicity requirement then
applies to that curve over each generator's magnitude grid. The two alternatives considered were:
- measuring each generator only through the test it is designed to reach, that is (iii) through
  Test A and Phase 5's Outcome 1-against-6 separation, and (iv) through Phase 5's exploratory
  decomposition;
- descoping "each generator" to the two that gate calibration.

**What is owed, in order:**
1. A set-level runner for (iii) and (iv), beside the (v) one in `event_set_calibration` (chunk 4 of
   the review).
2. A magnitude grid for each, fixed and committed before any run.
3. Production runs on Atlas.
4. A verdict route into the lock-in aggregator (chunk 2; the same wiring gap as finding K2).

A failure is a §6.8 control failure and is handled under §10, as the text already says.

**Timing (the lead, 2026-09-24).** Each piece is built with the review chunk whose code it
touches, so the new code is reviewed with the rest of its chunk and nothing runs on Atlas before
that chunk's fixes land:
- the verdict route, during chunk 2 (`aggregator`), with K2's event-set verdict. It has a slot per
  generator, and a slot left unmeasured blocks lock-in;
- the runner and its magnitude grids, at the start of chunk 4 (`event_set_calibration`), before
  that chunk's lenses run;
- the Atlas runs, after chunk 4's fixes, batched with any §9 re-runs that chunk requires.

## 2026-09-26 — §6.8.1/§6.8.2 on the real substrate: what a replicate is, left open and to be studied first

*(Note, 2026-11-10: §6.8.1's half is settled by amendment 2026-11-10, fifth entry. GCP's pseudorandom dataset no longer exists; the substrate is a clone the project builds, drawn afresh for each replicate and read on the tuning set's registered event windows. Its replicates are independent by construction, so the study below is not needed for §6.8.1. §6.8.2's half stays open as written.)*

**The question** (`controls/runners/` review, chunk 3, finding K5; the owner decided on 2026-09-26). §6.8 items 1–2 require "at least 200 replicates" and a K–S test for uniformity. The 200 was derived from **independent** replicates (`docs/phase6_diagnostics.md` 2026-09-25 §3). The synthetic stand-ins draw them that way. On the real substrates, the replicates are not independent:
- §6.8.1's substrate is the pseudorandom dataset over the 518-day tuning span. Every replicate re-reads that span, so 200 replicates re-use seconds, their p-values are dependent, and K–S at α = 0.05 assumes they are i.i.d.
- §6.8.2 does not say:
  - whether dates are permuted among the tuning events' own dates or drawn uniformly within tuning;
  - what happens when a shuffled window lands on a real event window;
  - how the §4.5 baselines are re-matched for each permuted window.
- `proposal_v2.tex`'s shuffled-event item says the permutation keeps time of day fixed. §6.8 item 2 does not carry that.
- §6.8.1 does not say what the "event" windows are in the pseudorandom dataset.

**Decision: registered as open, studied before it is specified.** The owner declined to fix a scheme now. Any scheme chosen before the substrate's size and dependence are measured would be a guess with a binding cut attached. The question is registered as an absent commitment (`s1-null-control-real-substrate-replicates`) so that it cannot be forgotten, and its options are on record:
- **(a)** Disjoint replicates. The feasible count is capped by the substrate, possibly below 200, and the floor must say what happens then.
- **(b)** Overlapping replicates, with the K–S band recalibrated for their dependence, for example by block resampling of the same substrate.
- **(c)** A fixed permutation scheme, collision rule and per-window §4.5 re-matching. This is needed under either (a) or (b) for §6.8.2.

**What the study needs before the owner decides:**
1. The tuning event count. No document records it.
2. How many disjoint 11-window replicates the tuning span holds.
3. On synthetic data with the tuning span's geometry: K–S's size under overlapping replicates, against the nominal 0.05.

Both substrates are archive-gated, and the GCP data CGI has returned 404 since 2026-05-06. So this blocks nothing now. It blocks lock-in exactly as the absent substrates already do: the gate refuses a synthetic stand-in for either control.

**Why this goes in the design notes and not in an amendment.** Nothing in §6.8 changes. The protocol stays as written, and the gap is recorded as a gap. When the study lands and the owner picks a scheme, that choice is an amendment.

## 2026-09-27 — §6.9.9's mechanism needs a bit-synchronous modulation: open, for §6.9's review

**The question** (`controls/runners/` review, chunk 3, conformance finding F2; the owner decided on 2026-09-27). §6.9.9's candidate mechanism is a shared common-mode modulation, re-expressed as sign-balanced pairwise correlation by the fixed relative phases of period-2 masks (PEAR `1010`, Orion `01`). The text said "slow". But a modulation constant within a 200-bit trial is erased before the mask, pairwise correlation included. Only its bit-rate component survives into the 1 Hz sums: ±0.015 with sign sᵢsⱼ in the simulation, against ±0.003 for a slow one (`docs/phase6_diagnostics.md` 2026-09-17 and 2026-09-27).

The wording is corrected by amendment 2026-09-27. What it leaves open is the premise:
- The simulation aligns bits across eggs.
- The real network does not: each egg's bit clock runs independently.
- A modulation reaches two eggs' bits in the same phase only if it varies at the bit rate and the eggs' bit clocks happen to line up for the duration of a trial.

Whether any physical route delivers that is a question for §6.9's review. The possible answers:
1. §6.9.9's coordinate stays: it tests an alternative mechanism that is possible, if unlikely.
2. The coordinate is kept but reported as low-prior.
3. The mechanism is judged unrealisable and the coordinate is demoted.

**Nothing changes now.** §6.9.9's rule stands as registered. This note exists so the next review of §6.9 starts from the measurement rather than from the "slow" wording.

## 2026-10-07 — Phase 4's combined design (`full` + `central`) and its weekday remedy: the measurement plan

**Status: APPROVED by the owner on 2026-10-07, as drafted: D1 the exact min-p, D2 (b) each
registered window's central 900 s, D2′ an unscored central window drops the event. Nothing in the
protocol moves.** Committed with M1–M2's code (`scripts/study1_phase4_combined_design.py`) before any
production replicate; M3's code (`scripts/study1_phase4_combined_power.py`) follows before its own run.
*(It read "DRAFT, awaiting the owner's approval" in `fb48b7b`.)*

**Read out 2026-10-08** (`docs/phase4_diagnostics.md`, 2026-10-08): every weekday remedy is calibrated
on all 17 arms. **R1 reads min-p · HW · D**, at 0.381 mean power over the eight non-push cells, against
0.345 for min-p · H · W. The paired difference of 0.036 (SE 0.004) is outside the 0.02 tie-break. R2
does not apply and R3 stays ruled out. Adoption awaits the owner.

**What prompted it.** Two findings of 2026-10-07 (`docs/phase4_diagnostics.md`):
- *Second entry:* §6.6's whole-day-shift null is protected against the modelled weekend shape only. A
  low Tuesday or a high Friday, at the size (a-ii) already models, inflates the headline to 0.061 and
  0.041 at 0.01.
- *Third entry:* adding the `central` rule to `full` as **one** decision buys about 60 points of power
  against a concentrated effect for about 4 against a spread one. Two separate decisions would inflate
  Type-I.

The owner asked for this plan before choosing a weekday remedy, so that one measurement, one amendment
and one re-run of §6.8.5 cover both changes.

### What it answers

1. **The combined design.** Is a single decision over `full` and `central` calibrated on every Type-I
   model, weekday structure included? What power does it have at GCP scale, on the production
   construction?
2. **The weekday remedy.** Which of the candidates below makes each rule calibrated under weekday
   structure, and at what power cost?
3. **The no-remedy route.** Up to what weekday size does the current construction stay calibrated? Does
   Outcome 5's Q see every size at which it does not?

### Decisions the owner makes before the run

- **D1. The combined statistic.** *Proposed:* the exact single-step min-p over the shift group (Westfall
  & Young 1993). At every shift k (the registered calendar is k = 0), each rule's p is its statistic's
  rank among all shifts, as `_shift_p_value` computes it. m(k) is the smaller of the two, and the
  combined p is (1 + #{k ≠ 0 : m(k) ≤ m(0)}) / (1 + #shifts). It is exact under the same shift
  invariance the current test rests on, and it is never less powerful than Bonferroni (either p ≤
  0.005), which is reported beside it. Decision at p < 0.01, as now.
- **D2. The central window of a multi-window event.** 12 of the 410 headline events have several
  registered windows (2 to 11). §5.3 centres a window on "the registered event window's midpoint", in
  the singular, and fixes nothing for several. The control's `central_position` and the September
  scripts use the first registered window. Two options:
  - (a) **the first registered window's** central 900 s, as the code does now;
  - (b) **each registered window's** central 900 s, the event's statistic being their sum over its
    null SD (the `full` rule's own standardisation, applied to the central windows only).

  *Proposed: (b).* Each registered window is a period GCP specified, and the `full` rule already reads
  every one of them; (a) discards the rest. Either choice must also be made for Phase 3's Test A, which
  reads the same §5.3 window, so it is decided once for both.
- **D2′. An unscored central window** (the 10% holdout, or an outage) drops the event at that position,
  as the `full` rule drops an event with no scored window (§6.6). There is no search for a substitute
  window.

### The configurations

Every replicate is read under **12 configurations**: rule {`full`, `central`, combined} ×
de-seasonalisation {**H**: annual + semiannual harmonic, as now; **HW**: the same fit plus six
day-of-week indicators} × null {**D**: all 5,478 whole-day shifts, as now; **W**: whole-week shifts}.
`full` · H · D is the adopted test.

- **HW** removes any weekday-mean profile, label-free, in the same OLS on day means. It reads the
  calendar, never the registry.
- **W** shifts the calendar by whole weeks, which keeps each event's day of week as well as its time of
  day. It is Outcome 13's pre-committed diagnostic, made exact here. The 5,479-day circle is padded with
  two unscored days to 783 whole weeks, so every shift keeps the weekday, including for events that wrap.
  That gives 782 shifts and a smallest attainable p of 1/783.

### Measurements

**M1. Exactness, before any production replicate** (local, then inside every task as a fatal guard):
- `full` · H · D reproduces the production records bit for bit: the first 12 replicates of each of the
  eight §6.8.5 (a) arms (`~/s1_phase4_control/records`), and of job 1017375's two weekday arms.
- `central`, W, HW and the min-p each agree with a brute-force transcription (loops over shifts, events
  and windows) on a small grid with gaps, and each is shown able to fail on a one-line change.
- HW removes a planted pure weekday profile exactly (residual at rounding). Under W a pure weekday
  profile gives the same statistic at every shift, on a grid with no gaps and away from the padding.

**M2. Type-I at score level.** The production score-level replicate (null field, production gaps, the
fitted structure response), **9,900 replicates per arm**, all 12 configurations on each replicate:
- the eight registered (a) arms, each on its own streams;
- weekday arms on `weekly_1`'s streams, each shape at the weekend shape's size (zero mean, SD √0.4 in
  A_W units). Shapes, chosen by the first-order proxy for either rule: Tuesday low, Friday high, Friday
  + Saturday high, all at 1×; Tuesday low and Friday + Saturday high at 0.1×, 0.2× and 0.3×.

That is 17 arms. Outcome 5's Q is recorded on every replicate, at no extra cost.

**M3. Power at GCP scale.** Job 1010189's synthetic kNN archives (its frozen generators, imported
unchanged), now scored as production scores them: the 10% holdout is the corpus and is never scored.
The 12 effect cells (netvar, volatility and push; spread and concentrated; 1× and ½×), **400
replicates**, all 12 configurations on each. *Control:* with the production gaps switched off,
replicates 0–24 reproduce 1010189's `dsh` · `excl` p-values for `full` and `central` exactly.

### Readings, fixed now

- **Calibrated:** fewer than 133 rejections at 0.01 in each of the 17 M2 arms, (a)'s own rule. A
  perfectly calibrated configuration fails one of 17 arms with probability about 0.006 (0.00036 per
  arm on the day-shift lattice, `docs/phase4_diagnostics.md` 2026-10-02; less on the week-shift one).
- **R1, the combined design.** If at least one combined configuration is calibrated on every arm, the
  recommendation is the calibrated combined configuration with the highest mean M3 power over the
  eight non-push cells. A paired difference under 0.02 is settled toward fewer changes: H before HW,
  D before W. *(Clarified 2026-10-07, 19:40 +08, the owner's decision, before any M3 power result was
  read: the rule above points both ways between H · W and HW · D, each one change from the adopted
  test. Within 0.02 of each other, **H · W, the week-shift null, is preferred**. It is invariant by
  construction to every weekday-locked structure, as the day-shift null is to time of day; HW removes
  weekday means only; and it adds no fitted term. Its coarser lattice, 783 shifts, still resolves 0.01.
  At this time M2 had read 16 of its 17 arms. M3's task 0 had finished, but its file had not been
  opened.)*
- **R2.** If no combined configuration is calibrated on every arm, the failing arms are reported per
  configuration, and the options go back to the owner (`full` alone with a weekday remedy; the
  tolerance route below).
- **R3, the tolerance route** (H · D, no weekday remedy). Its tolerance is the largest ladder size at
  which it stays under 133 on every weekday arm. The route is viable only if Outcome 5's Q exceeds 18.42
  in at least 99% of replicates at every ladder size above that tolerance, so that any weekday
  structure large enough to inflate the test would announce itself on the real archive.
- **Push** stays invisible to every configuration by construction; its cells are reported, not read.
- **Nothing is adopted by the measurement.** Adoption is the owner's decision, followed by an amendment
  (§6.6; §6.8 item 5; §5.3 if D2 changes Phase 3; Outcome 13's diagnostic, if W is chosen or defined;
  Appendix A), the production build and a full §6.8.5 re-run.

### Cost

- **M1:** local, minutes.
- **M2:** about 13 s per replicate for two fields and twelve statistics (production's aggregate takes
  4.0 s per evaluation; `all_1`'s field 8.5 s). So 17 × 9,900 replicates is roughly 600–800 core-hours,
  to be sized on the cluster before submission. *(Sized on the laptop at approval: about 10 s per
  replicate at three workers, so about 500 core-hours.)*
- **M3:** job 1010189's power tasks cost about 430 core-hours per 200 replicates, so 400 replicates are
  about 900–1,000.
- **Total before adoption:** about 2,000 core-hours.
- **After adoption:** the §6.8.5 re-run is about 13,000 core-hours, nearly all of it the kNN cross-check
  (the first run kept only p-values). This time each kNN archive's normal-score field is kept: float32,
  about 6.3 MB an archive, 44 GB for 7,000, on `/hpctmp`. A later change to the statistic then costs
  minutes, not 11,000 core-hours.

### What this plan does not settle

- **The real archive's weekday structure**, unknown until Phase 1.
- **A concentrated effect away from the event's centre.** Neither rule sees it.
- **Weekday shapes outside the list.** HW and W are immune to every weekday-mean profile by
  construction, to first order. Only the no-remedy route depends on the shapes chosen, which is why R3
  reads the worst ones.

## 2026-10-08 — Phase 4's weekday remedy: three weekday-locked arms before R1's reading is adopted (M2b)

**Status: APPROVED in outline by the owner on 2026-10-08** ("continue with your recommendation": add
noisier-weekday arms, then decide).

**Read out 2026-10-08** (`docs/phase4_diagnostics.md`, 2026-10-08, second entry): min-p · HW · D fails
`fri_sat_bursts_1` (139 of 133) and is not calibrated. **R1 over all 20 arms reads min-p · H · W**,
the week-shift null (0.345; min-p · HW · W 0.346 is within 0.02, so the one with fewer changes). Adoption
awaits the owner. The design below was fixed after that approval and committed with
its code (`scripts/study1_phase4_combined_design.py`) before any production replicate. It is a
measurement only. Nothing in the protocol moves, and the 2026-10-07 plan's readings stand.

**Why.** M2 and M3 read out on 2026-10-08 (`docs/phase4_diagnostics.md`, 2026-10-08): R1 reads
**min-p · HW · D**, 0.036 above the week-shift null. But all nine of M2's weekday arms are weekday-mean
profiles, and HW removes weekday means only. W is invariant to every weekday-locked structure; HW · D
is not. M2 therefore cannot tell the two remedies apart on anything except a mean profile. This
measures HW · D where it is exposed before it is adopted.

**The mechanism.** Within the score-level model every structure enters as a per-window shift in the
score. A weekday-locked structure leaks through HW · D only in what is left after its weekday means are
removed. That part leaks only through the calendar's uneven weekday composition, because each whole-day
shift changes which weekday every event lands on. The headline calendar is uneven: 18.1% of events
start on a Friday and 17.5% on a Saturday, against 14.3% for even spread; Tuesday has 10.6%. Friday +
Saturday is its most over-represented pair of days, 35.6% against 2/7 (`full` rule; `central` 35.7%).

### The arms

All three run on `weekly_1`'s streams, as the nine weekday arms do, at the modelled sizes: (a-ii)'s burst
process and `diurnal_1`'s 1× amplitude, moved onto chosen days, as the mean-profile arms move the
modelled weekend shape.

- **`fri_sat_bursts_1`: some weekdays noisier.** The modelled burst process (Poisson at one per 30 days
  over the span, exponential durations of mean 6 h, the variance raised by 10 A_W), with every burst
  starting on a Friday or Saturday. The span holds as many bursts as under the modelled process, on two
  days of the week. After HW removes the Friday and Saturday means, what remains is extra spread on
  those days.
- **`fri_sat_diurnal_1` and `sun_thu_diurnal_1`: a weekday-locked shape within the day.** The modelled
  24-h cosine at 1×, present on windows starting on a Friday or Saturday, or on Sunday to Thursday. The
  two are exact complements and sum to `diurnal_1`. Their leak through HW · D is equal and opposite,
  so both signs are measured, since the test is one-sided.

### Checks, inside every task (M1, fatal)

- The diurnal arms' covariates equal production's `diurnal_1` covariates on their days, exactly, and
  are zero elsewhere. The two masks sum to `diurnal_1` exactly. A wrong day mask is shown to fail.
- Every locked burst starts on a Friday or Saturday, in 2,000 draws. The mean count matches the modelled
  rate within 4 standard errors. The unrestricted process is shown to fail the day check.
- Under W, a weekday-locked within-day pattern gives the same statistic at every shift, on a grid with
  no gaps and a whole number of weeks; under D it does not.
- Before its arm, each task reproduces `weekly_1`'s production record bit for bit on the first 12
  replicates, from the clone it runs in. The clone is at current main, whose `src/` differs from M2's
  `0bcd8a7`. Every definition that survives in the drifted modules M2 imports is identical in the AST
  (`anomaly/enrichment.py`: 36 of 36). The loaded event set's digest is unchanged (`e34d7c83…`).

### The reading, fixed now

R1 is re-applied over all **20** arms: "calibrated" means under 133 rejections at 0.01 on every one of
the 17 M2 arms and these three. M3's powers do not change, since these are Type-I arms.
- If min-p · HW · D stays under 133 on all three, R1's reading stands and **min-p · HW · D** is the
  recommendation.
- If it reaches 133 on any, it is not calibrated. R1 then picks among the configurations still
  calibrated on all 20 arms, with the same 0.02 tie-break and the owner's preference for H · W.
  min-p · H · W (0.345) and min-p · HW · W (0.346) are within 0.02 of each other, so H · W, the one
  with fewer changes, would be the recommendation.
- If no combined configuration is calibrated on all 20, R2 applies: the failing arms are reported and
  the options go back to the owner.
- Every configuration and Outcome 5's Q are reported on all three arms.

### Cost

The diurnal arms cost about 2 h each at 12 workers, about 25 core-hours each. The burst arm carries
`all_1`'s burst arithmetic, about 11 GB a worker, so it runs at 4 workers in 64 GB: about 10 h, about
45 core-hours. The total is about 100 core-hours.

## 2026-10-09 — Phase 4: max-T under week shifts, with §5.3's centre, measured before adoption (M4)

**Read out 2026-10-09** (`docs/phase4_diagnostics.md`, 2026-10-09): both candidates are calibrated on
all 20 arms, and max-T53 − min-p53 = +0.0175 (SE 0.0036), under the 0.02 margin. **The reading is
min-p · H · W with §5.3's centre.**

**Status: APPROVED by the owner on 2026-10-09** ("proceed with your recommendation"), after the options
were set out:
1. measure max-T under week shifts first, with the adopt-or-fall-back rule below fixed in advance;
2. follow §5.3 for the centre of a multi-window event;
3. then the amendment, the production build, and the §6.8.5 re-run on the corrected calendar, keeping
   the kNN fields.

This entry is committed with its code (`scripts/study1_phase4_maxt.py`) before any production
replicate. It is a measurement only; nothing in the protocol moves.

**Why.**
- **The rule's reading.** After M2b, R1 reads min-p · H · W (`docs/phase4_diagnostics.md`, 2026-10-08,
  second entry).
- **Where the min-p loses power.** Under week shifts it lost 0.035 of mean M3 power to its day-shift
  twin, while each rule alone lost 0.007.
  - With 783 positions, a p-value moves in steps of 1/783, so the smaller of two p-values often ties.
  - The min-p counts ties against the calendar, and both rules' top places count against it.
- **The alternative.** The single-step **max-T** (Westfall & Young 1993) compares the larger of the two
  statistics instead.
  - Both statistics are Σ z_e / √M, standardised by construction, so the larger of the two is a
    like-for-like comparison.
  - That number is continuous, so it does not tie.
  - It is exact under the same shift invariance: p = #{k : max(T_full(k), T_central(k)) ≥ the
    calendar's} / 783.

**The centre (decision 2, the owner's, 2026-10-09).** The `central` rule follows §5.3 as amended on
2026-10-08 (seventh entry).
- It reads one 900-s window per event: the central grid window (`central_position`) of the registered
  window holding the event's median registered second, the window `paths.window.centred_window_start`
  centres on.
- One-window events are unchanged.
- 12 of the 410 headline events have several windows. For 9 of them the selected window is not the
  first.
- D2 (b), each registered window's centre, is what M2, M2b and M3 measured. It is computed here as the
  control.

### The configurations (all H · W)

- `full`;
- `central`, D2 (b);
- `minp` and `maxt` of `full` + `central`;
- `central53`, §5.3;
- `minp53` and `maxt53` of `full` + `central53`.

The first three are M2's and M3's own `full`, `central` and `minp` under H · W, recomputed by the same
engine on the same fields.

### Measurements

- **M4a, Type-I.** M2's 20 arms, the same 9,900 replicates each, from the same streams.
- **M4b, power.** M3's 400 replicates on the same archives.
- **Controls, fatal:**
  - `full`, `central` and `minp` equal M2's and M3's recorded p exactly, on every replicate and in
    every cell;
  - M3's replicates 0–199 still reproduce job 1010189, M3's own control.
- **M1 checks, fatal, inside every task:**
  - max-T against a brute-force transcription, able to fail;
  - the §5.3 window against production's `centred_window_start` on every headline event and on a
    hand-computed case, where a first-window selection is shown to fail;
  - `central53` is one of D2 (b)'s windows for every event, and equals it for one-window events;
  - the week-shift engine on `central53` against brute force.

### The reading, fixed now

- **Calibrated:** fewer than 133 rejections at 0.01 on each of the 20 arms.
- **max-T · H · W (`maxt53`) is adopted** if it is calibrated and its mean M3 power over the eight
  non-push cells exceeds min-p · H · W (`minp53`)'s by at least 0.02, as a paired mean over the same
  replicates.
- **Otherwise min-p · H · W (`minp53`) is adopted,** if it is calibrated.
- **If neither is calibrated,** R2 applies: the failing arms go back to the owner.
- **The D2 (b) configurations are reported, not read.**
- **A note on comparing the two candidates.** M3's archives (job 1010189's generators) plant a
  concentrated effect at the *first* registered window's centre.
  - For the 9 events whose §5.3 window is another, `central53` does not read that plant.
  - Both candidates use `central53`, so the comparison between them stays fair.
  - Their concentrated power reads slightly lower than under D2 (b). That reflects where the generator
    plants the effect, not a loss on real data.

### Cost

- **M4a** reads only week shifts on M2's fields, but rebuilds each field: about 7 s a replicate
  (measured locally), so about 400 core-hours.
- **M4b** is dominated by regenerating M3's archives: about 900 core-hours.
- **Total:** about 1,300 core-hours, roughly a day on Atlas.

## 2026-10-30 — §6.8.7's burst-shape power measurement: the design, fixed before any code or replicate

**Status: adopted by the owner, 2026-10-30, the same day** (arm F included, the full 11-point grid,
the seed and the reporting rule approved; amendment 2026-10-30, third entry). Nothing is built or
run. It discharges
`s1-burst-shape-power-disclosure` (absent), owed before lock-in, gating nothing (amendment
2026-10-30, second entry, the owner's decision on the `controls/` round's conformance finding F1).
The owner chose to run it after the `controls/` review closes, with the generator built before the
surface's mutation campaign so the campaign and chunk 1's last two lenses cover it.

**The question.** Every power figure in the protocol is measured on injections uniform in time
within the window. At the same per-window mean correlation, and so the same expected per-window
event Z, does delivering it unevenly in time change set-level Test A or Phase 5 power, and which
way? It is descriptive: the answer fills in §6.8.7's disclosure and moves no registered value. The
selected c, ρ\*, the §9.2 threshold and every gate stay as measured on generator (ii).

### What Test 3 can and cannot fix

Bancel 2015's Test 3 (pp. 12–14; `bancel_anchor_provenance.md` §4.7) gives two figures: the lag-1
autocorrelation of the pair correlations, E[ξ_ij(t)ξ_ij(t+1)] = 2.1×10⁻⁵ (Z = 3.02; Z = 2.22 on the
post-2006 data he retains), and a positive integrated autocorrelation out to about 8–10 minutes
(Fig. 2). For a one-factor injection with independent seconds the statistic is the mean of
ρ(t)ρ(t+1). Two more figures constrain any shape: Z₀ itself, and the spread of event Z in Table 1
(SE 0.058 over 356 events, so SD 1.094, an excess variance of 0.198 over the null's 1). Measured
2026-10-30 (closed forms, checked numerically; the mean registered period is 48,050 s, provenance
§5 item 9):

1. **Concentrating the mean cannot reach Test 3.** Under the selection reading, with the whole Z₀
   in one 900-s window, the most concentrated delivery possible, a single 2-s burst at ρ = 0.244,
   gives a lag-1 statistic over the registered period of 1.24×10⁻⁶, 1/17 of Test 3's. Under the
   field reading, with ξ₀ as the period's mean, matching it takes about 2 burst-seconds per period
   at ρ ≈ 0.99; any burst of 3 s or longer cannot fit.
2. **A zero-mean fluctuation can.** ρ(t) = ρ̄ + η(t), with η a stationary AR(1) of lag-1
   correlation φ and variance σ², gives the statistic ρ̄² + φσ². Matching 2.1×10⁻⁵ costs event-Z
   variance (k − 1)²σ²(1 + φ)/(2(1 − φ)), least at φ = √2 − 1 = 0.414 (σ = 7.12×10⁻³): 0.051, 0.147
   and 0.251 at k = 30, 50 and 65 active eggs, against Table 1's 0.198. It leaves Z₀ unchanged in
   expectation.
3. **The persistence cannot be at the lag-1 amplitude.** The same fluctuation with a 10-minute
   memory (φ = 1 − 1/600) would cost 10.6, 30.3 and 51.7 in event-Z variance, an event-Z SD of 3
   to 7 against the observed 1.09. If Fig. 2's tail is real it is a much smaller component, and its
   amplitude is not readable from the text extraction (the figure is an image), so it is not
   matched here.

So Test 3 does not fix one shape. The design measures a small named family: three bursts carrying
the mean, which answer the disclosure's question as it is worded, and the one fluctuation that
reproduces Test 3's lag-1 figure within the event-Z spread up to 57 active eggs (item 2 gives its
cost by N: 0.051 at the measurement's N = 30, 0.251 at 65).

### The arms

Every arm is a Gaussian equicorrelation injection, as the uniform curve's generator (ii) is, so
timing is the only difference from it. Each 900-s window draws its own placement from its own seed.

| arm | ρ(t) within a window | per-window mean | amplitude at ρ_w | lag-1 statistic in the window, at ρ_w |
|---|---|---|---|---|
| **U**, uniform (the control) | ρ throughout | ρ exactly | 5.43×10⁻⁴ | 2.95×10⁻⁷ |
| **L**, one 600-s burst | ρ/f in one contiguous run of 600 s, f = 2/3; 0 elsewhere | ρ exactly | 8.14×10⁻⁴ | 4.42×10⁻⁷ |
| **M**, one 60-s burst | the same, 60 s, f = 1/15 | ρ exactly | 8.14×10⁻³ | 4.35×10⁻⁶ |
| **S**, one 3-s burst | the same, 3 s, f = 1/300 | ρ exactly | 0.163 | 5.90×10⁻⁵ |
| **F**, Test 3's fluctuation | ρ + η(t), η AR(1), φ = 0.414, σ = 7.12×10⁻³, stationary from the window's first second | ρ in expectation; SD 3.69×10⁻⁴ about it | — | ρ² + 2.1×10⁻⁵ |

- **L** is Test 3's persistence figure, **S** the most concentrated burst a window can carry
  without crossing into single seconds, and **M** between them. A burst's start is uniform over the
  window's whole-second positions that fit it.
- **U is generator (ii) bit for bit**, and that is tested. The burst generator makes generator
  (ii)'s two draws in its order (the common factor, then the idiosyncratic terms) and its
  placement draw after them, so U at a seed is `InterEggCorrelationGenerator` at that seed. L, M and
  S share U's draws at each seed, and their differences from U are paired.
- **F needs a second construction**, since η is negative half the time and a one-factor loading
  needs ρ(t) ≥ 0: z = √(1 − ρ(t))·(e − ē·1) + √(1 + (N − 1)ρ(t))·ē·1, with e independent
  standard normals and ē their mean, exact for any ρ(t) in [−1/(N − 1), 1]. At N = 30 the lower
  bound sits 4.9σ below the mean; ρ(t) is clipped there and every clipped second counted (an
  expected 0.2 per replicate across its 450 injected windows). F is compared with U unpaired.
- *L's lag-1 statistic is (ρ/f)²·599/899 = 4.42×10⁻⁷. The table read 4.41×10⁻⁷, a rounding slip the
  generator's test found on 2026-10-30.*
- **F is not a burst.** §6.8.7 says "a burst-shaped injection". F is the shape Test 3 supports
  (item 2 above). Including it would add "or Test 3's fluctuation" to that sentence by a dated
  note. That is open for the owner (below).

### Points, geometry and statistics

- **The registered 11-point grid**, `bracket_grid(n_eggs=30, T_w_seconds=900)`: nine log-spaced
  points over [ξ₀/3, 3ρ_w], 1.42×10⁻⁵ to 1.63×10⁻³, and both anchors, so each arm is a whole
  curve on the uniform curve's own points. *(Proposed as three magnitudes, ξ₀, the provisional
  ρ\* = 4.11×10⁻⁴ and ρ_w; the owner chose the grid, at about 3.7 times the cost.)* The lock-in
  gate does not read the result.
- **The geometry is the uniform curve's:** N = 30, T = 900 s, M = 450 events with 10 matched
  baselines each, τ_s = 3, L = 5, c = 0.5, B = 10,000, the Phase-5 arm on the same draws, through
  `event_set_calibration.run_bracket_curve` with the new injection kinds.
- **Replicates:** 800 per point, the curve floor (`CURVE_REPLICATE_FLOOR`); SE ≤ 0.018 at any
  power. Five arms × 11 points = 44,000 replicates.
- **Seed: 2026103001**, fixed now, before any code, and recorded with the result (the
  dated-measurement rule, amendment 2026-10-08). Arms share each replicate's seed.
- **Generator checks, before any power run**, each with its closed form: a burst arm's every
  window holds mean ρ exactly; each arm's lag-1 statistic matches the table, measured over at
  least 10⁶ s; F's marginal variance is 1, its pairwise correlation ρ̄, its lag-1 φ; U equals
  generator (ii) bit for bit.

### What is reported, fixed now

For each arm and point: Test-A power and Phase-5 joint power, each with a 95% Wilson interval; for
L, M and S, the paired difference from U with its matched-pairs SE
(`power_sweep._paired_var_num`); for F, the unpaired difference and the clipped-second count. Each
power is read against the registered target 0.80, as the uniform curve's is.

Each arm being a whole curve, its 80% crossing is read too, by the registered ρ\* rule: the first
grid interval whose upper point reaches 0.80, interpolated linearly in log₁₀ ρ
(`event_set_calibration.interpolate_crossing`, amendment 2026-09-30), as `run_bracket_curve`
returns it. That gives Test A's crossing and Phase 5's, each with its at-grid-floor flag, "not
reached" where the curve stays below 0.80, and the curve's monotone flag. Each crossing is set
beside U's as a ratio. A band beside each comes from the same rule applied to the pointwise 95%
Wilson bounds: the upper bounds' curve crosses first, the lower bounds' last. It is a pointwise
band, not a confidence interval for the crossing, and is reported as such. *(Added 2026-10-30, the
owner's decision the same day; the rule as first approved read powers point by point only.)*

§6.8.7's disclosure then states the measured powers and crossings, in whichever direction they
fall. No threshold is set on them,
and no arm moves ρ\*, c, the threshold or any gate. A gate would need its own amendment.

### Cost

95 to 313 core-seconds per replicate (the two recorded figures, `docs/phase6_diagnostics.md`
2026-08-22 and 2026-09-28; the cause of the difference is not isolated), so 1,161 to 3,826
core-hours, budgeted at the upper figure: about 40 h at 96 cores, packed one replicate block a
task on Atlas's parallel queue. A pilot of 5 replicates per point times it first. *(317 to 1,043
at the three proposed magnitudes.)* *(The pilot, 2026-11-08: 95–116 core-seconds a replicate and 0.77 GB a task, so
1,308 core-hours, about 15 h at 96 cores; `docs/phase6_diagnostics.md` 2026-11-08.)* *(The run, 2026-11-09 and 2026-11-10: `docs/phase6_diagnostics.md` 2026-11-10.)*

### What it will not establish

- Whether Test 3 is real. One statistic at Z = 2.22, with its lag chosen after looking.
- Any shape outside the five, such as several bursts per window, a window that misses its event's
  burst, or Fig. 2's long tail.
- Power under the RBF kernel, Test B, or Phase 4's label-free scan; only Test A and the Phase-5
  joint are read.
- Anything at another N or T_w.

### The code it needs (reviewed before the mutation campaign)

- `synthetic.BurstInterEggCorrelationGenerator(rho, burst_seconds)`: arms U, L, M, S.
- `synthetic.FluctuatingInterEggCorrelationGenerator(rho, sigma, phi)`: arm F, with the clip
  count.
- Four injection kinds in `power_sweep.Injection`, through `_generate_window_trial_sums`.
- A driver, `scripts/study1_burst_power.py`, and a packed PBS job under `scripts/hpc/calibration/`.
  It is listed in the anchor quarantine (it reads ρ_w).
- Tests for each generator check above, and for U's bit-identity.

*(Built 2026-10-30: the two generators, the four kinds and their tests. A burst's lag-1 statistic
is checked on the true ρ(t) path, because at ρ_w its SE from the output is about 5×10⁻⁵ at 10⁶ s, an
order above the statistic: "measured over at least 10⁶ s" holds for F's path, and the output is tied
to each path at a stronger ρ. The clip count needs a pass over the replicates' window seeds, since
the curve runner does not report it.)*

*(Built 2026-10-30, while the surface's mutation campaign ran: the driver and its packed job, not
yet run. A block is 20 replicates on one core, 2,200 tasks. U reproduces `run_bracket_curve` exactly
at the same seed and geometry, which a test pins. Its pilot sizes the run, including memory, which
no record here measures.)*

### Decided (the owner, 2026-10-30)

1. **F is included.** §6.8.7's disclosure names it beside the bursts (amendment 2026-10-30, third
   entry).
2. **The full 11-point grid**, not the three proposed magnitudes.
3. **The seed, 2026103001, and the reporting rule** above are approved as written.
4. **Each arm's 80% crossing is read**, Test A's and Phase 5's, by the registered ρ\* rule, with a
   pointwise band from the Wilson bounds (added to the reporting rule above, the same day).

## 2026-11-09 — Test C's AUC interval: the candidates, the measurement and the rule, fixed before any replicate

**Why.** Test C's per-fold t-interval contained 0.5 on 83.5% of 480 complete-null replicates (`docs/phase6_diagnostics.md` 2026-11-09). Amendment 2026-11-09 (decision 2) replaces it before lock, by a construction the owner chooses on a measured comparison under the null and under the §9.2 injection. The owner approved this plan on 2026-11-09, in three tiers, and its run on Vanda.

### The candidates

1. **Per-fold t**, Test C's own: the fold AUCs' mean ± t(0.975, 4)·sd/√5. The baseline.
2. **Nadeau–Bengio**: the same with the fold variance scaled to sd²·(1/5 + 1/4), the corrected resampled variance at five folds (Nadeau & Bengio 2003). Recomputed from the recorded intervals, it contained 0.5 on 92.7% of the 480.
3. **DeLong on the pooled scores**: the out-of-fold scores of all five folds pooled, their AUC ± 1.96 times DeLong's standard error (DeLong et al. 1988). It ignores the variability of the fits, which `docs/phase3_diagnostics.md` names as its fault.
4. **Permutation shift**: the AUC less the label-permutation null's spread about 0.5, [AUC − (q₉₇.₅ − 0.5), AUC − (q₂.₅ − 0.5)]. In production it would read the 10,000 permutations Test C's p already needs. Here the null arm's AUCs stand in for each replicate's permutations, so its null coverage is near 95% by construction and the effect arm decides it.

### The measurement

- **Arms.** *null*, the binomial null in both groups; *effect*, generator (ii) at ρ* = 4.11×10⁻⁴ in the event group, §6.3's provisional ρ*, where Test C's AUC floor is read.
- **Replicates.** 1,000 an arm, through `event_set_calibration.run_test_c_auc_floor`'s own draws (its arm slot and spawn order), under the seed **2026110901**, fixed here before any replicate. A test pins that a replicate at the production seed reproduces the floor stage's AUC.
- **Geometry.** §9's: 450 event and 4,500 baseline windows, N = 30, T = 900 s, τ_s = 3, L = 5, Test C's nested 5 × 5 CV once a replicate (`test_c.nested_cv_out_of_fold`, byte-identical to Test C's fits).
- **Targets.** Under the null, 0.5. Under the effect, each estimator's mean over the other effect replicates: the fold mean for 1, 2 and 4, the pooled AUC for 3.
- **Reported, each candidate and arm.** Coverage of the target with its Wilson interval, misses below and above, the median half-width, and the share of intervals wholly above 0.5. Also the effect arm's AUC SD over the null arm's, which candidate 4 assumes is near 1.
- **Driver.** `scripts/study1_test_c_interval.py`, packed one block of 10 replicates a task, 200 tasks.

### The decision rule

1. **Eligible:** null coverage of 0.5 within [0.94, 0.96], the band's ends included.
2. **The leader:** of the eligible, the one whose effect coverage is nearest 0.95.
3. **A tie:** within 0.005 of the nearest, the narrowest median effect interval leads.

The composition reports what the rule reads. The choice is the owner's, as its own amendment, and a choice against the rule is stated as one.

### Tiers (the owner, 2026-11-09)

1. **Core, run now.** The 2,000 replicates above.
2. **If candidate 4 leads:** a direct check, 100 effect replicates with 1,000 label permutations each, so its interval reads each replicate's own null.
3. **If no candidate is eligible:** an event bootstrap of the nested CV, 200 replicates an arm with 200 resamples each, with the inflation that duplicates across folds bring measured beside it.

### Cost

One replicate at this geometry took 176 core-seconds and 0.45 GB peak on the workstation (at a sizing seed, not the design's). The core tier is about 100 core-hours, one 72-core Vanda node for about 2 h, charged to `personal-e1353371`. Tier 2 is about 4,900 core-hours and tier 3 about 3,900, each budgeted before it runs.

### What it will not establish

- Coverage at any other ρ, geometry or depth.
- The real archive's AUC distribution.
- For candidate 4, the difference between each replicate's own permutation null and the across-replicate null standing in for it, which tier 2 measures.

## 2026-11-12 — §4.5's sixth criterion: the tolerance on the share of complete sub-paths, the measurement and the rule, fixed before any replicate

**Why.** Amendment 2026-11-11 (fourth entry) took the scale artefact of a second no egg reports out of the §5.1 feature and left precision: a window with fewer complete sub-paths is a noisier estimate, and §4.5's coverage criterion bounds cells, not that share. At 40 events against 80 baselines an imbalance of 0.08 to 0.10 in the share moved no statistic, 0.22 raised the RBF report to about 0.09, and 0.72 broke it (`docs/phase3_diagnostics.md` 2026-11-11). The owner decided on 2026-11-12 to add a sixth matching criterion on the share, with its tolerance checked at production size before the amendment is written. This note fixes that check.

### The criterion under test

A baseline's share of complete sub-paths is within ±t of its event window's, at τ_s = 3 s and at τ_s = 15 s, read on the primary analysis's cells. The proposed t is 0.10, criterion 5's.

### The measurement

- **Null.** Binomial(200, ½) trials, N = 30 eggs, T = 900 s, 450 event windows against 4,500 baselines, §9's geometry, nothing planted. L = 5, c = 0.5, B = 200, through `run_test_a_on_features`.
- **Four statistics.** Test A on the linear and the RBF kernel, at τ_s = 3 and at τ_s = 15.
- **A thinned window.** One block of δ · 900 seconds, on the 15-second grid at a random position, in which no egg reports. Its share of complete sub-paths is then 1 − δ at both scales exactly. δ is 1/60, 3/60 or 6/60: 15, 45 or 90 seconds. A window's three blocks are nested, and the same draws serve every arm.
- **Nine arms.** The reference, nothing thinned. Total imbalance at each δ, in each direction: every event thinned against complete baselines, and every baseline thinned against complete events, six arms. Prevalence at δ = 6/60: the first 5% and the first 20% of the events thinned against complete baselines, two arms.
- **Replicates.** 200, one a task, under the seed **2026111201**, fixed here before any replicate.
- **Reported, each arm and statistic.** The share of replicates with p < 0.05, with its Wilson interval, and the share with p < 0.005.
- **Driver.** `scripts/study1_share_tolerance.py`, 200 one-replicate tasks. A production-size Test A took 177 s on the linear kernel and 292 s on the RBF on the workstation, so a replicate is about 2.4 core-hours there and the run about 800 core-hours on Atlas. *(Note 2026-11-13: these Test A timings were probably taken with the workstation's BLAS threads free. Measured the same day single-threaded, as the Atlas tasks run, a nested CV took 304 s against the 68 s recorded for Test C, so this estimate may be several times low. The Atlas array's time limit was raised from 16 to 48 hours before its queued packs started; the first pack had already started at 16 hours. No design value changes.)*

### The rule

1. **A statistic holds in an arm** when its share of replicates with p < 0.05 is at most 0.08: the nominal 0.05 and two of its standard errors at 200 replicates.
2. **The bound** is the largest δ of the grid at which all four statistics hold under total imbalance in both directions, and hold at every smaller δ.
3. **The tolerance.** ±0.10 if the bound is 6/60, and ±0.05 if it is 3/60. If the bound is 1/60, or no δ holds, the choice goes back to the owner with the prevalence arms beside it: a tolerance that tight is close to exact matching, and buys the reports' protection with the events whose windows hold an outage.

The composition reports what the rule reads. The choice is the owner's, as its own amendment, and a choice against the rule is stated as one.

### What it will not establish

- The bound at another T, N or number of events.
- An arrangement of empty seconds that gives the two scales different shares. Under the null a window's feature depends on its missing seconds only through the two shares, and the criterion bounds each.
- An effect's power under the criterion, or how many events it leaves with fewer than ten baselines, which needs the archive.
- §6.6's scan, which matches nothing.

## 2026-11-12 — Test C's interval, tier 2: the permutation shift on each replicate's own label permutations; the details, fixed before any replicate

**Why.** The core tier's rule reads the permutation shift as the leader (`docs/phase6_diagnostics.md` 2026-11-12). There the null arm's AUCs stood in for each replicate's label permutations. The 2026-11-09 design's tier 2 checks the interval on each replicate's own permutations, and the owner approved its run on 2026-11-12. That design fixed the size, 100 effect replicates of 1,000 permutations. This note fixes the rest.

- **Replicates.** The core tier's effect-arm replicates 0 to 99, redrawn from the same seeds. Each one's observed fold AUCs must be the core tier's record of it to within 10⁻³ a fold, or the composition is refused: one pair of scores changing order on another node moves a fold AUC by about 10⁻⁵, and another draw moves it by about 10⁻². The largest difference is reported.
- **A permutation.** The 4,950 labels are permuted, 450 events and 4,500 baselines as before, and the full nested 5 × 5 CV is run again on the same features with the replicate's own CV seed. Its AUC is the mean of its five fold AUCs. These are the fits §6.3's label-permutation p will run. Permutation k of replicate r draws from `SeedSequence(2026110901, spawn_key=(2, r, k))`.
- **The interval.** [AUC − (q₉₇.₅ − 0.5), AUC − (q₂.₅ − 0.5)], the quantiles those of the replicate's own 1,000 permutation AUCs.
- **The target.** As in the core tier: the mean fold-mean AUC of the core tier's other 999 effect replicates.
- **Reported.** Coverage of the target with its Wilson interval, misses below and above, the median half-width, and the share of intervals wholly above 0.5. Beside each, the stand-in interval's value on the same 100 replicates. Also the own-null half-width over the stand-in's (median, 5th and 95th percentiles), the share of replicates on which the two intervals agree about lying wholly above 0.5, and the mean of the own nulls' centres less 0.5.
- **The reading.** Candidate 4 is confirmed when 0.95 lies in its own-null coverage's Wilson interval and the median half-width ratio lies in [0.90, 1.10]. Otherwise the entry says which failed. Either way the choice is the owner's, with Nadeau–Bengio the other eligible candidate.
- **Driver and cost.** `scripts/study1_test_c_interval.py`, steps `tier2-plan`, `tier2-task` and `tier2-compose`: 1,000 tasks of 100 permutations. On the workstation one nested CV took 68 s, a permutation's 74 s and the features 72 s. Atlas ran the core tier at 277 s a replicate against about 140 s there, so a permutation is about 135 s on Atlas and the tier about 3,750 core-hours, under the 4,900 approved. *(Note 2026-11-13: wrong by about 3.5. The workstation figures were taken with its BLAS threads free. Single-threaded, as every Atlas task runs, the features took 151 s, the nested CV 304 s and three permutations 298, 320 and 378 s; a permutation costs what a nested CV does. On Atlas, 24 tasks to a node, 119 completed tasks took a median 467 s a permutation (90% between 330 and 506 s), so 48-task packs overran their 24-hour limit in their second round. The tier is about 13,000 core-hours in all. The owner chose the full design on 2026-11-13. The held packs' limit was raised to 40 hours and they were released, and the first four packs' unfinished tasks are retried. No design value changes.)*

**What it will not establish.** Coverage under the null with each replicate's own permutations, which exchangeability gives up to the CV's own randomness and which is not run. The quantiles at B = 10,000. With 100 replicates a coverage of 0.95 is read to within about ±0.05.

## 2026-11-12 — Test B's family-wise p: the scale of the maximum, compared across generators and the c grid; the measurement and the rule, fixed before any replicate

**Why.** Test B's zone p is single-step maxT on the raw c-weighted level statistics. Because level n carries c^{2n}, the c that §9.1 selects for Test A, on the tuning set after registration, also decides which level Test B follows. At c = 1 at the §9 geometry, raw maxT read Test B clean in 5 of 15 clean-Test-A replicates on generator (ii), where minP, standardised maxT and Bonferroni read all 15 (`docs/phase3_diagnostics.md` 2026-11-12; the `supervised/` round, chunk 1, lens 6, F1). That run had 60 replicates and two generators. The owner chose to measure across the generators and the c grid before choosing (2026-11-12). The procedure has to be fixed before c is known, so the comparison is read over every c the selection could return.

### The measurement

- **Geometry.** §9's: 450 events against 4,500 baselines, N = 30, T = 900 s, L = 5, τ_s = 3. The §5.1 feature comes from `event_set_calibration._simulate_group`.
- **Arms.** The baselines are null and shared by every arm of a replicate, so the arms are paired.
  - null;
  - (i), a mean shift of 0.0009 σ an egg, whose expected MMD² the 2026-09-17 ratio puts near ρ*'s;
  - (ii), inter-egg correlation at ρ* = 4.11×10⁻⁴;
  - (iii), variance inflation at scale 1 + 29ρ* = 1.011919, the network variance of (ii) at ρ*;
  - (v), sign-balanced correlation at 9ρ_w = 4.886×10⁻³, near where §7.4 Outcome 8's note puts the peak of its pattern.
  - (iv) is not run: no magnitude for it is recorded at which Test A resolves anything.
- **Permutations.** B = 10,000, through `fast_linear_level_permutation_test`, which `TestTheFastPathIsProductionTestB` pins to Test B. One pass serves every c and every procedure, so they are compared on identical permutations.
- **c.** Every value of §9.1's grid: 0.25, 0.5, 1, 1.5, 2 and 3.
- **The procedures.** Each p is (1 + #{permutations at least as extreme}) / (B + 1).
  - **Raw maxT(c):** the maximum over levels of c^{2n}·MMD²ₙ. This is Test B's zone p as built.
  - **Standardised maxT:** each level's statistic centred and scaled by the mean and SD (ddof = 1) of its B permuted values, then the maximum.
  - **minP:** each level's p among its B + 1 values, observed included, then the minimum; calibrated by the permutations' own minima.
  - **Bonferroni:** min(1, L · the smallest unadjusted p).
  - **Test A(c):** the sum of the c-weighted levels.
  - Standardised maxT, minP and Bonferroni are invariant to c. They are read at c = 1, and the driver checks on every replicate that every other c agrees to within one permutation count, since a rescaled near-tie can move one in floating point.
- **Replicates and seed.** R = 200; replicate r draws from `SeedSequence(2026111202, spawn_key=(r,))`. The seed is this measurement's own, under the dated-measurement exception.
- **Driver.** `scripts/study1_test_b_fwer.py`, one replicate a task, run on the workstation from a clean checkout of the pinned commit. Run 1 took about 170 s a replicate-arm, so this is about 50 core-hours.

### Readouts

For each arm, c and procedure, the driver reports:
- the share of replicates with p < 0.005 and with p < 0.05;
- the number with Test A(c) at p < 0.005, and among them the number with the procedure's p < 0.005. This is what moves §7.2's verdict, since Test B's effect measure is Test A's statistic;
- for raw maxT, which level owns the top 5% of the null maximum at each c.

### The rule

1. **Eligibility.** A procedure is eligible if, under the null, its share of p < 0.05 is at most 0.080 at every c. That is 0.05 plus 1.96 standard errors at 200 replicates.
2. **The criterion.** For each eligible procedure, take its worst conditional corroboration: the share of clean-Test-A replicates in which it reads Test B clean. The worst is over arms (i), (ii), (iii) and (v) and every c, counting only cells with at least 20 clean-Test-A replicates. The procedure must be chosen before c is known, so the worst cell over the grid is the right reading.
3. **The reading.**
   - The procedure with the highest worst cell leads.
   - If standardised maxT is within 0.03 of the leader, it is the recommendation, because it keeps the "max-statistic" of §6.2 and §7.2.
   - If raw maxT leads, the recommendation is to keep it, stated as §6.2 now reads.

The composition reports what the rule reads. The choice is the owner's, as its own amendment.

### What it will not establish

- **Other geometries.** τ_s = 15, L ∈ {4, 6}, another T, and generator (iv).
- **§10's per-level trigger.** It is reported per level, and the trigger is still read at §9.
- **Test B's effect-size conjunct when Test A is marginal.** Not recorded.
- **Clean Test A, defined by p alone.** At T = 900 the §9.2 threshold sits on the p = 0.005 cut (`docs/phase3_diagnostics.md` 2026-10-07).

## 2026-11-13 — §6.6's scan on windows with few complete sub-paths, stage 1: the mechanism; fixed before any replicate

**Why.** Amendment 2026-11-11 (fourth entry) made §5.1's feature the mean over a window's complete sub-paths: those with a reporting egg in every second. §6.6 leaves unscored only a window with none. A window that keeps a few complete sub-paths is scored, and its feature is a mean over fewer of them, so it is noisier. A nearest-neighbour distance grows with a query's own noise, so such a window may rank high. Lock-in reminder 27 asks for this to be measured before the real scan. A floor on the share would be a new rule and belongs before registration. The owner asked for the measurement on 2026-11-13.

**Two stages.** Stage 1, this note, measures the mechanism alone: how a window's score and normal score move with its share of complete sub-paths, under the production score. Stage 2 would measure what the mechanism does to §6.6's enrichment test and to Outcome 5's Q under outage models, with candidate floors. It is designed after stage 1's result is recorded and goes to the owner with its cost before it runs. Stage 1 decides nothing on its own.

### The measurement

- **Archive.** The main set's production geometry: 2000-01-01 to 2014-12-31, 5,479 days, 1,577,952 grid positions at a 300-s stride, and 900-s windows.
  - The per-second network z is i.i.d. N(0, 1), the null. A second in which no egg reports is the only gap that changes a window's feature. A second with some eggs missing leaves the network z's law unchanged (§4.5).
  - Features come through the exact 44-dimensional span of `controls.phase4_knn_archives`, with each window's coordinates the mean over its complete sub-paths. A test pins that mean to production's `paths.features.window_feature` on a real `Window` with an outage.
- **Score.**
  - The production kNN-Mean, k = 50, on the variance norm fitted on the 10% holdout (`production_keep_mask`). A holdout window with no complete sub-path is left out of the corpus, as `anomaly.scan.fit_holdout_scorer` leaves it.
  - Normal scores come from `anomaly.enrichment.build_aggregate_score_field`, de-seasonalised, as the enrichment test reads them.
- **Outages.** Each archive has 3,000 episodes in which no egg reports.
  - Starts are uniform over the span's seconds, and durations log-uniform on [3 s, 4 h] in whole seconds; overlapping episodes merge.
  - That gives windows at every share from 1/300 to 299/300, some thousands of them, and windows wholly inside an episode, which are unscored.
  - The design reads the mechanism. It is not a model of the real archive's outages, which no one has measured.
- **Replicates and seed.** 3 independent archives. Archive r draws from `SeedSequence(2026111301, spawn_key=(r,))`, a seed of this measurement's own under the dated-measurement exception.
- **Driver.** `scripts/study1_phase4_partial_windows.py`, one archive a task, run on the workstation from a clean checkout of the pinned commit. Each archive takes about one to two core-hours.

### Readouts

Per archive and pooled, by share bin (1; [0.9, 1); [2/3, 0.9); [0.5, 2/3); [1/3, 0.5); [0.1, 1/3); (0, 0.1)), the driver reports:
- the number of scored windows;
- the mean normal score;
- the share at or above the top 1% and the top 0.1% of the standard normal (2.326 and 3.090);
- the median score relative to the median of the complete windows.

It also reports the windows with every sub-path complete that overlap a partial window, as a control. It reports the counts of unscored windows and of partial windows in the corpus.

**Prediction, recorded before running.** A window's own feature noise scales as 1/(300·share), and its distance to its nearest neighbours is dominated by that noise. So the score rises steadily as the share falls. Windows below a share of about one half sit mostly in the top 1%. Windows above 0.9 are close to the complete ones.

**What it will not establish.** The effect on enrichment or on Q, which stage 2 measures. The real archive's outage structure, which is unknown until it is read. Partial-egg coverage, which changes no feature.

## 2026-11-13 — §6.6's scan on windows with few complete sub-paths, stage 2: what partial windows do to the enrichment test, and which floor removes it; fixed before any replicate

**Why.** Stage 1 (`docs/phase4_diagnostics.md` 2026-11-13) found that a partial window's normal score rises steadily as its share of complete sub-paths falls: about +0.08 at a share of 0.9 or more, up to +3.5 below 0.1.
- §6.6's whole-week shift null is exact for a score field placed independently of the event calendar, so outages independent of events cost only noise.
- Outages that line up with registered events, or are denser in years with more events, would read as enrichment.
- A floor would treat a window below a share f as one with no complete sub-path: not scored, and out of the corpus. That would remove the mechanism.

The owner chose full kNN archives on Vanda, charging `personal-e1353371`, at this scale (2026-11-13). Lock-in reminder 27.

### The measurement

- **Archives.** As stage 1:
  - the main set's geometry, with a null per-second network z;
  - features through the exact 44-dimensional span, as the mean over a window's complete sub-paths;
  - the production kNN-Mean (k = 50) on the variance norm fitted on the 10% holdout;
  - normal scores from `build_aggregate_score_field`.
- **The event calendar.** The pinned main-set calendar, `load_main_set_calendar`, and its headline set, `aggregate_event_arms(...).headline`. It is read only to place the model's outages and to run the production test. Each archive is a null, so it carries no event effect.
- **Outage models.** Episodes in which no egg reports; durations log-uniform on [3 s, 4 h] unless stated.
  - **A, independent:** 3,000 episodes with starts uniform over the span, as in stage 1.
  - **B, era:** 3,000 episodes. Each episode's year is drawn with probability proportional to the number of headline events starting in that year, and its start is uniform within that year.
  - **C0.5 and C2, coincident:** A's 3,000 episodes, plus one episode in each of a share π (0.005 and 0.02) of the headline set's distinct `full`-rule window positions, drawn without replacement. Such an episode has a duration log-uniform on [3 s, 600 s] and a start uniform within that window's 900 s. The realised share of headline windows left partial is recorded; it is larger than π, since an episode also touches neighbouring windows.
- **Floors.** none (the current rule: a share above 0), 1/3, 1/2, 2/3, 0.9 and 1 (every sub-path complete).
  - A window below the floor is not scored and leaves the holdout corpus, as a featureless window does.
  - Each floor is scored exactly: the corpus and the variance norm are refitted, and every kept window is re-scored.
- **Read per archive and floor.**
  - the headline min-p;
  - `full`'s and `central`'s standardised statistics T;
  - Outcome 5's Q (`cross_day_structure`) and whether it exceeds 18.42;
  - the number of scored windows, and of headline `full`-rule windows scored.
- **Replicates and seed.** 250 archives per model, 1,000 in all. Model m's archive r draws from `SeedSequence(2026111302, spawn_key=(m, r))`, with m = 0, 1, 2, 3 for A, B, C0.5 and C2. The seed is this measurement's own.
- **Where.** Vanda, one archive a task, 72 to a node, charged to `personal-e1353371`. About 3 core-hours an archive and 3,000 in all, budgeted at 4,000.

### The rule

1. **A floor holds under a model** when the means over its 250 archives of `full`'s T and of `central`'s T are each at most +0.15. That is about the standard error ×2.4, and the shift at which a one-sided test at 0.01 reaches 1.47× its nominal size.
2. **Under model A every floor should hold.** If one does not, the result goes back with that flagged.
3. **The recommendation** is the least strict floor that holds under B, C0.5 and C2. It is reported with what it costs: the share of scored windows and of headline windows it drops under each model.
4. **Reported beside every cell, deciding nothing:**
   - the empirical rate of p < 0.01, with its Wilson interval;
   - the rate of Q above 18.42;
   - the mean negative shift where there is one, which would cost power.
5. **If no floor holds,** the result goes to the owner.

The owner decides, as an amendment.

### What it will not establish

- **The real archive's outages,** whose structure is unknown until it is read. The models bracket plausible alignments.
- **Power under an effect.** The windows each floor drops stand in for it.
- **Outage shapes beyond these episodes,** such as scattered single seconds, which leave shares near 1.


**Re-pointed at the folded main set (2026-11-15, the owner's decision).** Amendment 2026-11-15 (first entry) folded 2015 into the main set and re-registered Phase 4's calendar: 465 accepted events on 2000–2015, 5,844 days. Its "In flight" line had stage 2 continue on the 445-event calendar and 5,479 days with the record saying so; the owner chose instead to measure on the registered calendar.
- **What changes:**
  - Stage 2's span is the main set's, `STAGE2_GEOMETRY`: 2000-01-01 on 5,844 days.
  - Its calendar is the re-registered file (sha256 `6fac79fc…`), which `load_main_set_calendar` already pins.
  - The records go to a fresh directory.
- **Pack 0 is set aside.** Its 72 records (job 1554598, model A, archives 0–71, at `685fae7`) were run on the old calendar and span. Their design record carries the old geometry, so compose refuses them, and they are kept, not composed.
- **What does not change:** the models, the episode counts, the floors, the seed (2026111301), the rule and the reported quantities. *(Correction 2026-11-27: stage 2's seed is 2026111302, as the measurement above and the driver's `SEED2` fix it; 2026111301 is stage 1's. The records were drawn from 2026111302.)* Each model keeps its 3,000 episodes a span, as this note fixed them. On a span 6.7% longer that is about 6% fewer a day, stated here rather than rescaled. Stage 1's span stays at 5,479 days (`STAGE1_GEOMETRY`), the span its records hold.
- **The cost, measured:**
  - Pack 0 took 5.60–5.70 hours an archive, against the 3 this note estimated, with a peak of 1.5 GB.
  - Scaled by the span, an archive now takes about 6.1 hours, and the 1,000 archives about 6,100 core-hours, against the 4,000 budgeted.
  - The 408 core-hours pack 0 used are spent.

**Moved to Atlas (2026-11-19, the owner's decision).** The Vanda personal allocation is nearly spent, so stage 2 runs on Atlas instead. Nothing in the design changes: the same driver at the same pinned commit (`3179eeb`), the same 1,000 tasks, seed and calendar (sha256 `6fac79fc…`, checked on arrival).
- **How it runs:** one archive per one-core subjob on Atlas's `serial` queue, at most 40 running at once, under `scripts/hpc/calibration/study1_phase4_partial_windows_stage2_atlas.pbs`. The Vanda file packed 72 to a node.
- **The interpreter:** Atlas's calibration environment (`~/gcpsig-mm` with `~/p4ctl-extra`), as Test C's tier 2 ran. Vanda's would have been the uv-synced one. Each record names the commit and its provenance.
- **Throughput:** about 25 rounds of 40 tasks of about 6 hours, so roughly a week if the queue keeps its 40 slots.
- **No stage-2 record exists on Vanda** (`~/pw_stage2_v2/records` is empty), so nothing is split between the clusters.
- **Packed on the `parallel` queue, the same day (the owner's decision).** The `serial` queue proved to be one 96-core node shared by every user, with 1 GB free. The serial array (`1045651[]`, 0–899) was deleted before any subjob started.
  - The same job file now runs, unchanged, once an index, inside three 24-core packs (`scripts/hpc/pack_parallel.pbs`), one index in three to each pack.
  - Three, not four: Atlas runs four `parallel` jobs a user, and the fourth slot is the Study 2 L2 run's.
  - Throughput: 72 cores, about 14 rounds of 24 tasks of about 6 hours, so 3–4 days once the packs start.
  - A task refused by its end-of-task git check (a git read racing in the shared clone) leaves no record, and one more pack of the missing indices finishes it.
- **As it ran (read 2026-11-23).** The packs started on 2026-11-20 at 11:17 and 12:36, and on 2026-11-21 at 00:13. By 2026-11-23 13:38 they had recorded 385 tasks.
  - **Task time:** a task took a median 10.8, 15.0 and 9.7 h in packs 0, 1 and 2. That is 1.6–2.5× Vanda's 6.1 h, so the run costs about 12,000 core-hours, not 6,100.
  - **Pack 1** has 14 rounds of about 15 h, about 210 h against its 240 h walltime.
  - **The git check:** 11 tasks were refused, all in pack 0 on one node. Ten were refused at the end of the task and one at its start, all with git status unreadable (`dirty=None`).
    - The clone's index had not been written since 2026-11-19, so no write raced.
    - The likelier cause is the check's 30-second git timeout on a loaded node over network storage. The same command took 0.8 s on the login node.
    - The refused indices are rerun in one more pack.
- **A helper pack (2026-11-23, the owner's decision).** A fourth 24-core pack, `scripts/hpc/calibration/study1_phase4_partial_windows_stage2_helper.sh` run by the same packer, takes the first `parallel` slot that frees once the L2 finalize has started (`-W depend=after:` on it).
  - **What it runs:** every task a pack has tried and failed, and pack 1's tasks from the top of its list down.
  - **The margin:** it starts a pack-1 task only while at least 36 of pack 1's tasks below it are unstarted, one and a half of pack 1's rounds. So pack 1 cannot reach a task the helper is still computing.
  - **What does not change:** each task it runs is the unchanged stage-2 job file, with the same guards, driver and record.
  - **The test:** `tests/controls/runners/test_phase4_partial_windows_stage2_helper.py`, on the real 1,000-task table, through `pack_parallel.pbs`. Four mutants are killed.
- **Pack 0 requeued (read 2026-11-25).** At 22:22 on 2026-11-24, `1045670[0]` was killed by a node fault: its node's PBS daemon reported it could not clean up the job's control groups. PBS requeued the job, with exit status −4.
  - **What was lost:** pack 0 had recorded 222 tasks, and its 24 running tasks were lost.
  - **The restart:** on restart, the packer reruns every index without a record, its 14 refused ones included. It also empties its `exits.txt`.
  - **The helper's list:** pack 0's indices were dropped from the helper's list before the helper started, so the two cannot run one task at once. The list is now pack 2's indices, then pack 1's in descending order. The old list is kept beside it.
- **Read (2026-11-27).** All 1,000 records came in at `3179eeb`, and the 14 refused tasks and the 24 lost to the node fault were rerun. Composed, the rule recommends **floor 1**: only it holds under B, C0.5 and C2 (`docs/phase4_diagnostics.md` 2026-11-27). The owner adopted it the same day: amendment 2026-11-27 (second entry).

## 2026-11-14 — The real-archive driver: Phase 3, and the event-set layer it shares with Phases 4 and 5; the design, for the owner, before any build

**Why.** Lock-in reminder 29 asks for the headline's exclusion at τ_s = 15: an event whose window has no complete 15-second sub-path leaves that scale's run, and is reported. The rule is built (`window_feature` raises `NoCompleteSubpathError`). What is missing is the driver that runs Phase 3 on the archive, catches that per scale, and reports it. That driver does not exist, nor does §4.5's baseline matcher, and 24 Study 1 registry entries wait on one or both. The registration commit R holds "all the analysis code" (the Lock-in clause), so the driver is owed before registration. The owner chose on 2026-11-14 to see the design first, then build it in pieces with a review round before R.

**What exists.**
- Windows: `paths.window.build_window` (it reads a span and excludes §4.2's unsynchronised eggs), `Window.coverage`, `Window.reported_seconds`, `exceeds_null_bar` (§4.2's 30%), and `centred_window_start` (§5.3's placement).
- Features: `paths.features.stack_window_features` and `window_feature` (§5.1, complete sub-paths), and `whole_window_echo`.
- Tests: `run_test_a_on_features`, `run_test_b_on_features` and `run_test_c_on_features`. `run_test_d` admits perturbed windows by §6.4's rules and takes a baseline factory.
- Decisions: `combination.zone_of` and `combined_verdict`, `level_locus`, and `outcome.assemble_base_outcome`, which takes the Phase 3 zones beside Phases 4 and 5, the §6.8.6 gate and §11.
- Inputs: the registry with its override table (499 accepted events, amendment 2026-11-13, fourth entry), §11's two checks, and the cleaned archive's reader.

**What does not.**
- An event set: which events, at which T, after §4.2's rules.
- §4.5's matcher and its pool.
- The driver that runs Tests A to D over the 24-cell grid, with §8's arms.
- The reports §5.1, §4.2, §4.5, §6.4, §8 and §12.1 owe.
- The hand-off into `OutcomeInputs`.

Phase 4's run driver (`s1-phase4-run-driver`), Phase 5's run and the §6.9 battery's run are absent too. They read the same event windows and, for Phase 5 and the battery, the same baselines.

### Scope

Two layers, built in that order.

1. **The event-set layer**, shared by every real-archive run:
   - the events and their set;
   - their T-windows;
   - §4.2's admission;
   - the archive index the matcher and the admission read;
   - §4.5's matcher.

   Phases 4 and 5 and the §6.9 battery take their windows and baselines from it, so the four runs read one definition.
2. **The Phase-3 driver**: features, Tests A to D, the zones and verdict, §7.6's locus on a rejection, §8's arms, the reports, and a Phase-3 record that the top-level assembly reads.

The Phase-4, Phase-5 and battery drivers, and the top-level run that fills `OutcomeInputs` from all of them, are the next pieces. They are not designed here, beyond the interface they read.

### Facts read from the registry (no RNG data)

Read on the snapshot of 2026-09-26 with the override table at `dbc9151`.
- **510 parsed events, 499 of them accepted.** §4.2 keeps the 11 GCP rejects in every analysis but Phase 4's, so Phase 3 reads all 510 (#19 and #20 fail to parse and fall to §4.2's unspecified-event rule). The accepted events' registered windows read the tuning set alone for 32 events, the main set alone for 446 and the replication set alone for 17. Four straddle a boundary, all New Year events: #42 and #43 (1999 into 2000), and #494 and #495 (2014 into 2015).
- **The centred T-window settles all four.** At each of T = 60, 300, 900 and 3600 every parsed event's centred window lies wholly in one set: 42 tuning, **451 main**, 17 replication (accepted events alone: 34, 448, 17). #42 and #43 centre on 1999-12-31, and #494 and #495 on 2014-12-31. *(Corrected 2026-11-14: this gave the accepted events' counts as the event set's.)*
- **451 is an upper bound on Phase 3's M.** §4.2's null bar and §4.5's matching remove events only once the archive is read, which is why §6.8.7's re-run waits for the exact M. The registered calibration geometry is M = 450.
- **The pool is large.** The registered windows of all parsed events, accepted or not, cover 4.02% of the main set's minutes; accepted events alone, 4.01%. Durations: median 6 hours, 90th percentile 24, largest 719 (#25, in the tuning set).

### The design, step by step

1. **Events and sets** (§4.2, §4.3). The accepted events after the override table. §4.2's unspecified-event rule leaves the events with no well-ordered window or a blank or non-answer recipe, which are counted and named (none on this snapshot). Each event's set is the set its centred T-window reads (decision D1).
2. **T-windows** (§5.3). For each T in {60, 300, 900, 3600}, `centred_window_start`, then `build_window` on the cleaned archive with the seven unsynchronised eggs excluded. A window whose T exceeds the registered duration is counted as the sub-duration case.
3. **§4.2's admission, per T-window** (decision D5). More than 30% null cells takes the event out of that T's formal analysis, into the separate stratum with its count, IDs and Test A against its own baselines. Each τ_s is then read separately: a window with no complete sub-path at τ_s leaves that scale's run and is reported. That is reminder 29: at τ_s = 15 the headline loses such an event, and at τ_s\* = 3 §4.2's bar excludes it first.
4. **The archive index**, built once per §8 arm from the cleaned archive.
   - It holds, per second, the number of reporting eggs, and per egg and minute the number of seconds reported.
   - It answers each candidate window's active-egg count, coverage and complete-sub-path share without reading the window's trials.
   - It is the one input that makes matching affordable. A pool read window by window would read the main set about 450 × 4 times.
5. **§4.5's matcher**, for one window. The candidates are the T-second windows of the event's own set:
   - which overlap no registered window of any parsed event (D2);
   - whose start lies within ±1 hour of the window's start, by time of day, on the same weekday, and within ±45 days of its day of the year, in any year of the set;
   - which start on the candidate grid (D3).

   The index then applies criteria 3 and 5, and the sixth criterion if one is adopted, and passes over a candidate with no complete sub-path at the τ_s being run. Ten are drawn without replacement from what remains, from the run's seeded stream (D4). Fewer than ten are all used and flagged; none takes the event out of the contrast, reported under §10. The number short because of criterion 5 alone is reported. The matcher is a function of the window, so Test D's factory and Phases 4 and 5 call the same one.
6. **Features.** `stack_window_features` at τ_s\* = 3 and τ_s = 15, computed once at depth 6, with depths 4 and 5 taken as its leading levels. Whether that is byte-identical to computing each depth is checked, and recorded in the optimisation ledger, before it is relied on; until then each depth is computed.
7. **Tests.**
   - **A.** The 24 cells (4 T × 3 L × 2 kernels) at the selected c, B = 10,000.
   - **B.** At the headline: per-level p, the standardised single-step zone p, shares at the selected c and at c = 0.5, and the lag excesses at τ_s = 3. At τ_s = 15, the level decomposition that §7.8-A6 reads.
   - **C.** At L = 5: the nested 5 × 5 CV AUC, the label-permutation p at B = 10,000, the per-level AUCs, and the interval the owner chooses from tier 2.
   - **D.** The 12 perturbations at T = 900, L = 5, linear, through `run_test_d`, with the matcher as its factory.

   Then `zone_of` for A, B and C, `combined_verdict` with Test D's robustness, and §7.6's locus when the verdict rejects.
8. **§8's arms.** The out-of-bound arm and the error-list arm re-run A, B and C (Phases 4 and 5 re-run in their own drivers), on the primary analysis's matches (D6). The active-egg strata re-read the headline contrast within [4, 15), [15, 40) and 40 or more. Every arm result goes into one table with its count.
9. **The reports and the record.**
   - **Exclusions:** each excluded event, with the rule that excluded it.
   - **Counts:** the sub-duration count and the criterion-5 count.
   - **Echo:** the echo with its left-out count.
   - **Signed shift:** S, when Test A rejects.
   - **Test D:** its curve, with each perturbation's exclusions.
   - **§12.1's ledger** entries.

   It also writes a Phase-3 record: zones, verdict, locus, and every p and statistic. Each test writes it under the verdict envelope's provenance: the import manifest, its seed streams, and a clean tree.
10. **The replication set.** The same driver on the 2015 set, headline tests only (§7.3). Its event set comes from step 1's set rule. *(2026-11-15: removed. Amendment 2026-11-15 folded 2015 into the main set and retired §7.3, so there is no replication run. The main set is 2000–2015, with 468 parsed events.)*

### Decisions for the owner

*(Decided 2026-11-14, the recommendation on each, with two more the owner was asked the same day: §4.5's criteria are read on the analysed window, not the registered start (D7), and an event whose centred window reads two sets is excluded at that T and reported. Amendment 2026-11-14 writes all eight into §4.2, §4.3, §4.5 and §8.)*

- **D1. An event's set.**
  - *Recommended:* the set its centred T-window reads. On this snapshot that is one set at every T, and it puts #42/#43 in the tuning set and #494/#495 in the main set.
  - *Alternatives:* the set holding its registered start; or excluding an event whose registered window straddles a boundary.
- **D2. "Non-event periods."**
  - *Recommended:* time outside every registered window of every parsed event, rejected ones included, with no buffer. A rejected event's window is still a window GCP marked.
  - *Alternatives:* accepted events only, or a buffer around each window.
- **D3. The candidate grid.**
  - *Recommended:* starts on the window's own second within each minute, every minute. The ±1-hour criterion is far coarser than a minute, and the per-minute index then answers each candidate exactly.
  - *Alternative:* every second, which multiplies the pool by 60 and changes nothing §4.5 states.
- **D4. Overlap among baselines.**
  - *Recommended:* no two baselines of the whole contrast share a second. Draw event by event in registry order, each from what earlier draws left. Windows are §6.1's exchangeable units, and two that share seconds are not independent draws.
  - *Alternatives:* no overlap within an event only, or none checked.
- **D5. §4.2's bar, per T-window.**
  - *Recommended:* each T-window is admitted on its own cells, as §6.4 admits each perturbed window, so an event can be in at T = 900 and out at T = 3600.
  - *Alternative:* admission at the headline T, carried to every T.
- **D6. The error-list arm's matches.**
  - *Recommended:* the primary analysis's, as §8 states for the out-of-bound arm, with the arm then removing its trials from the windows and baselines alike.
  - *Alternative:* re-matching on the arm's cells.

### Cost, roughly, and where it runs

- **Matching:** the index is one pass over the set, about 2 billion rows a year for late years, streamed by day.
- **Features:** about 4,900 windows per T, 1,600 sub-paths each on average at τ_s = 3, so of order 10⁷ depth-6 signatures. Cheap beside the tests.
- **Test A:** 24 cells of B = 10,000 on a 4,928-row Gram, minutes each.
- **Test C dominates.**
  - Each label permutation is a nested 5 × 5 CV. Single-threaded that took 304 s on the workstation, and the median on Atlas was 467 s (this file, 2026-11-12, Test C's interval, tier 2, its note of 2026-11-13).
  - B = 10,000 is therefore about 850–1,300 core-hours per run.
  - The headline, the two arms and the replication set make four runs, about 3,400–5,200 core-hours. This is the run's largest line. It is to be priced again from the driver's own pilot. *(2026-11-15: three runs since amendment 2026-11-15, on a main set of 468 events over 16 years, not 451 over 15.)*
- **Test D:** 12 Test A runs with matching.
- **Runs** on Atlas or Vanda, from a clone pinned at R, with the run records the lock-in suite uses.

### Pieces, in build order

Each piece gets tests against synthetic archives first, and the round reviews them together.
1. The event set and T-windows (steps 1–3).
2. The archive index (step 4).
3. The matcher (step 5).
4. The features and the depth check (step 6).
5. The test runs, zones and verdict (step 7).
6. The arms and reports (steps 8–9).
7. The Phase-3 record and its job scripts.

### What this note does not settle

- §4.5's sixth criterion, which waits on the share-tolerance measurement on Atlas (`1040557[]`).
- Test C's interval, which waits on tier 2 (`1040558[]`).
- The selected c and the §9 floors, which the lock-in suite at R writes into `configs/registered.yaml`.
- How the Phase-4, Phase-5 and battery drivers read this layer, beyond the matcher being a function of the window.

---

## 2026-11-28 — §6.8.2 on its real substrate: two of the open rules decided, the replicate scheme to be studied

*Follows the 2026-09-26 entry above ("what a replicate is, left open and to be studied first"),
whose §6.8.2 half was still open.* The archive is served again (2026-11-07), so §6.8.2 now sits on
the lock-in path. The owner was asked on 2026-11-28 and decided:

- **Dates: new dates, time of day kept.** Each tuning event keeps its registered windows' times of
  day and durations, and its whole schedule moves by a whole number of days, drawn uniformly
  among the shifts that keep it inside the tuning span. This is `proposal_v2.tex`'s reading
  ("keeping time-of-day fixed"), which §6.8 item 2 does not carry. It was preferred over swapping
  the events' own dates because placements then spread over all 518 days rather than re-reading
  the same 41.
- **Collisions and unmatched windows: redraw the date.** A shifted event whose window gets no
  §4.5 baseline, or overlaps a real registered window, is drawn again, so every replicate keeps
  all of the tuning set's events. §7.8-D2's era check fixes each pseudo-event set at its epoch's
  registered count and refuses a short one, so this is the rule it needs. A redraw reads metadata
  only, never a trial value, so the null is untouched. Redraws are counted and reported. Dropping
  the event, as the headline drops one with no match, was the alternative.
- **The replicate scheme: studied first, as decided on 2026-09-26.** The owner chose to have the
  study designed, its cells and cost brought back before anything runs.

Nothing in §6.8 changes yet. When the study lands and the owner fixes the scheme, the whole of
§6.8.2's specification, these two rules with it, is one amendment.

**Two facts the 2026-09-26 entry asked for, now known.** The tuning set holds 41 planned events at
the headline T on the 2026-09-26 registry snapshot (808 period tiles). One replicate reads about
0.4 million seconds for the central reading (41 events and up to 410 baselines of 900 s) and about
4.4 million for the period reading (808 tiles in six schedules): 0.9% and 9.7% of the span's 44.8
million. So at most about ten replicates of the full pipeline fit the span disjointly. Option (a),
disjoint replicates, cannot reach 200; the study is of option (b), overlapping replicates.

## 2026-11-28 (second entry) — §6.8.2's replicate scheme: the study, its cells and its line; fixed before any replicate

*The owner approved this design on 2026-11-28, with the four choices below.*

**The question.** Do 200 shuffled placements sharing the one tuning archive fail §6.8.2's arms
more often than 200 independent replicates? Placements are drawn independently given the archive,
and each placement's permutation p is valid within it if its windows' labels are exchangeable, so
overlap may cost little. But every placement shares the archive's own departures from the null law,
the effect the split levels' measurement found in its pools (`docs/phase6_diagnostics.md`
2026-11-27, second entry). The study measures which dominates.

**The substrate** (synthetic, no archive file read): the tuning span's 518 days, each day's roster
the egg-host table's open periods as the battery calibration reads them, 1998-08-01 to 04 absent as
in GCP's listing, Binomial(200, ½) trials, every second valid. §4.2's seven eggs are excluded as in
production.

**A placement** (the runner's rules, decided 2026-11-28):
- Each of the 41 tuning events at the headline T (registry snapshot 2026-09-26), in registry order,
  moves its whole schedule by a whole number of days, uniform among the shifts that keep it inside
  the span.
- It is drawn again if any of its windows overlaps a real registered window or another event of
  the placement, or if its T-window is not admitted or gets no §4.5 baseline.
- An event with fewer than five admissible shadow weeks is read on the central rule only, as the
  headline reads one. It is counted.
- Test A's baselines are §4.5's draw. Phase 5's are its own, preferring the exact active-egg set.
- Every permutation, central and period, is drawn from the placement's own seed (the owner's
  choice; production keys the period reading's on the block count alone, which on one archive
  would give every placement the same permutations).

**What a placement reads.** The runner's whole pipeline: Test A's central p and both period
halves'; Phase 5's central joint headline (exact-set baselines, read event by event) and its
period reading, each triple standardised; the split levels (Test A at α/3, Phase 5 at α/2).
- **B = 1,000** for every permutation test, declared. Both cells read the same B, so B does not
  enter the comparison.
- **Phase 5's standardisation** reads one table of 1,000,000 draws per egg count. Every window here
  is all-valid, so this is the construction's limit, declared.

**Cells.**
- **Overlap:** 100 synthetic archives, each with 200 placements. Each archive gives one verdict per
  arm.
- **Independent:** 100 arms of 200 placements, each on a fresh archive of its own. Everything else
  is the overlap cell's.
- **Stage 2,** only where stage 1 is ambiguous for an arm: 400 per cell, the first 100 the stage-1
  records.

**The line** (owner, 2026-11-28; each arm read on its own). d is the false-block rate under
overlap minus the independent cell's, with its 99% interval (Newcombe's hybrid score method).
- **Overlap stands** for an arm if the interval's upper end is below 0.05.
- **It fails** if the lower end is above 0.05. A remedy is then the owner's decision.
- Otherwise stage 2 runs, and at 400 the same reading decides. Its third outcome is reported as
  ambiguous for the owner.

**Reported, with no line:**
- Each stream's K–S and rate-conjunct rejection rates at its split level, in each cell.
- Each stream's between-archive spread of its share below 0.05, in the overlap cell, against the
  binomial's 0.05·0.95/200: the mechanism.
- The pooled p-values' K–S, per cell and stream.
- Redraws per placement, by cause, and events read on the central rule only.

**Seed** 2026112801, fixed here before any replicate (amendment 2026-10-08).

**Cost.** About 1,300 Vanda core-hours for stage 1 on CFP05. The overlap cell is about 480, with
each archive's tile features computed once and cached, which leaves the output unchanged. The
independent cell is about 820. A stage 2 adds about 3,900.

**Built so the runner is measured, not a copy.** The placement rules go into production as the
§6.8.2 runner's placement step, and the study's driver calls them. The real runner then reads the
same code on the archive's tuning files.

## 2026-11-28 (third entry) — §6.8.2's study: the second entry's line could not be met at its sizes; the owner chose a direct test of the mechanism

*Corrects the second entry, before any replicate ran.* Building the study found two things.

- **Its line was mis-sized.** It said a comparison of false-block rates at 100 arms a cell was
  resolvable. It is not. With a two-sided 99% interval and rates near 0.10, the interval's half-width
  is about 0.11 at 100 a cell and 0.055 at 400. With no true difference, "stands" (upper end below
  0.05) almost never happens at 100, and only about half the time at 400. The study would have run to
  stage two, about 10,000 Vanda core-hours, and could still have ended ambiguous. The claim was the
  design's error, not a measurement's.
- **A placement costs about 162 s on the workstation, about 227 on Vanda.** Signature features for
  the 4,848 period tiles and 451 central windows take about 100 s of it, matching about 29, Phase 5's
  central test about 22. Stage one as designed was about 2,500 Vanda core-hours, not 1,300.

**The owner's decision (2026-11-28): test the mechanism directly.** The independent cell is dropped.
Within one archive the placements are drawn independently, so if overlap does no harm each stream's
per-archive results have exact laws: its K–S p-value over 200 placements is uniform, and its count
below 0.05 is at most Binomial(200, 0.05). The study tests those across 100 archives of the overlap
cell. The false-block rate is reported against the measured independent reference
(`docs/phase6_diagnostics.md` 2026-11-27, second entry). About 1,250 Vanda core-hours.

**What comes before its line is fixed.** The new line is a significance test, not a confirmation, so
an underpowered study would stand by default. Its power is to be sized on a cheap model, with no
cluster time, against archive-level deviations large enough to raise the arm's false-block rate by
the owner's tolerance of 0.05. The line and its level are then brought to the owner and fixed here
before any replicate. Everything else in the second entry stands: the substrate, the placement,
what a placement reads, B, the null table, the seed.

## 2026-11-28 (fourth entry) — §6.8.2's study: its line, fixed before any replicate

*Approved by the owner on 2026-11-28, on the sizing of `docs/phase6_diagnostics.md` 2026-11-28 (second entry).*

**The cell.** The second entry's overlap cell alone: 100 synthetic archives with 200 placements
each, the second entry's substrate, placement, readings, B = 1,000, null table and seed. About 1,260
Vanda core-hours on CFP05.

**The line.** For each of the five streams (Test A's central, keep and flip; Phase 5's central and
period), a one-way ANOVA F-test across the 100 archives of the placements' probit p-values,
Φ⁻¹(p − ½/(B + 1)), each at 0.01, a family of 0.05.
- **Overlap stands** if no stream rejects. §6.8.2 then reads 200 overlapping placements of the one
  tuning archive, and its arms keep §6.8's rule.
- **It fails** if any stream rejects. A remedy, such as a band recalibrated for the dependence, is
  then the owner's decision.
- On the sizing model the line false-alarms at about 0.035, and catches the arms' false-block rate
  rising by the owner's tolerance of 0.05 in about 94% of studies.

**Reported, with no line:**
- each stream's estimated intra-archive correlation, with its interval;
- the dispersion χ² of its per-archive counts below 0.05;
- the K–S of its per-archive K–S p-values;
- the arms' false-block rates over the 100 archives, against the measured independent references
  (Test A's 0.097; Phase 5's 0.093, from the standardised re-measurement, `docs/phase6_diagnostics.md`
  2026-11-28, third entry);
- redraws by cause, events read on the central rule only, and Phase 5 fallbacks.

## 2026-11-29 — §6.8.2's study: Test A's central stream replicated; fixed before any replicate

*The owner's decision of 2026-11-29.* The study failed on Test A's central stream alone
(`docs/phase6_diagnostics.md` 2026-11-29), and the fixed-time-set mechanism was not supported (its
second entry). The line false-alarms in about 0.035 of studies on the sizing model, so the rejection
may be chance. This replication separates the two.

**The run.** The study's design (this file, 2026-11-28, second and fourth entries), on 100 fresh
synthetic archives: archive seeds (2026112801, 21, archive) and placement seeds keyed on cell code 21,
none of the first study's. Each placement is the runner's own, through the same placement step,
and reads Test A's central stream only, at B = 1,000 through production's contrast and test. The
period tiles and Phase 5 are not read.

**The line.** The central stream's one-way ANOVA of its probit p-values across the 100 archives, at
0.01, the level each stream read in the first study.
- **Replicates** if it rejects: the effect is real, and a remedy is the owner's decision.
- **Does not replicate** if not: the first study's rejection is read as the line's own false alarm,
  and overlap stands for the central stream as it does for the other four.

**Reported:** the central stream's estimated intra-archive correlation with its interval, alone and
pooled with the first study's archives.

## 2026-12-03 — Pre-R pilots of §6.8.6's period arm and §6.8.7's period reading: a dated measurement, fixed before any replicate

*The owner's decision of 2026-12-03.* Both lock-in jobs refuse to run until they are pinned at R
(`scripts/hpc/lockin/study1_genuineness_validation_period.pbs`,
`scripts/hpc/lockin/study1_period_reading.pbs`), and their streams, drawn from `RNG_SEED`, are the
lock-in run's. Neither has run on Atlas. The owner chose to pilot each now, before R, as a dated
measurement, so that the lock-in run is sized from Atlas's own figures rather than the
workstation's.

**Purpose.** Two things, and only these.
- Atlas's real wall time and peak memory a task, for each construction.
- An early end-to-end check: a replicate runs at the full construction (the main calendar's 464
  admitted events, five shadow schedules, B = 10,000), writes its record, and the record is read
  by the verdict's own audit of a record (`record_failures`: for §6.8.6 the gate recomposed from
  the record's subsets through `genuineness_gate`; for §6.8.7 the decision re-derived from its
  three p by production's `pair_p` and `combined_p`).

**Seeds.** Each fixed in code here, before any replicate, and recorded in every task's record and
in the summary (CLAUDE.md's seed rule; amendment 2026-10-08).
- §6.8.6's period arm: 2026120301 (`genuineness_validation_period.MEASUREMENT_SEED`). A draw
  descends from `SeedSequence(2026120301, spawn_key=(the arm's stream, half, replicate))`, where
  the lock-in run's descend from `RNG_SEED`.
- §6.8.7's period reading: 2026120302 (`period_reading.MEASUREMENT_SEED`). A replicate's root is
  `[2026120302, the placement's slot, ρ, c, replicate]`, where the lock-in run's is
  `[RNG_SEED, …]`.

Neither pilot draws a stream the lock-in run draws (tested: every pilot task's root against the
lock-in run's, written out by hand).

**Cells and task counts.**
- §6.8.6: the arm's two halves, replicates 0 and 1 of each: **4 tasks**
  (`MEASUREMENT_TASKS`: uniform 0, uniform 1, carrier 0, carrier 1). The plan is the dry run's:
  §9.2's provisional period floors (4.528 × 10⁻⁶ sign-keeping, 7.403 × 10⁻⁶ sign-flipping,
  `docs/phase3_diagnostics.md` 2026-11-23, third entry), c = 0.5 and N = 30, on the pinned
  calendar's 464 admitted events (#223 left to the central rule). Every other value is the
  registered construction: generator (ii) at 2ρ_w, the 0.1-SD carrier shift, B = 10,000, L = 5,
  τ_s = 3.
- §6.8.7: the four points (the window placement at ξ₀, ρ* and ρ_w; the field placement at ξ₀),
  replicates 0 and 1 of each: **8 tasks**. The plan is the dry run's: c = 0.5, N = 30 and the
  recorded ρ* = 4.11 × 10⁻⁴, M = 465 and the period rule's 464 events, 10 baselines an event,
  B = 10,000.

**What is read.**
- Each task's wall time and peak resident memory, in-process (`run_provenance`: `ru_maxrss` of the
  task's own process, so the calendar, the imports and the whole replicate) and from the job log's
  `/usr/bin/time -v` as a cross-check; and the host. The summary gives each figure's least,
  median and most.
- Whether every task completes and its record reads: the summary lists every failure of the
  record audit, and an empty list is the check passing.
- The held counts (§6.8.6) and the rejection counts (§6.8.7), as counts of two. **Two replicates a
  half or a point learn no pass rate and no power**, and nothing is read from them.

**What it may change.** The lock-in jobs' requests only: if a measured peak reads above the
sizing in the lock-in job's header (§6.8.6 2.5 GB a task, §6.8.7 3 GB), stage 1's request is
re-set at the measured peak plus about 50%, and the walltime and cost estimates are re-read from
the measured hours. It moves no registered value.

**It gates nothing.** It is not §10's verdict for §6.8.6 nor §6.8.7's reading. Its summary is
written under an id of its own (`MEASUREMENT_ID`), never the lock-in control's, to
`pilot_summary.json`: placed among the verdicts, the lock-in gate refuses it as a control it does
not know, and relabelled as the arm's verdict it is refused on its seed (tested through
`aggregate_verdicts`). Its plan carries the same id, so the lock-in steps refuse the pilot's
directory, and the pilot's steps refuse a lock-in plan.

**Where it runs.** Atlas's parallel queue, one 12-core pack each (its minimum):
`scripts/hpc/calibration/study1_genuineness_validation_period_pilot.pbs` and
`scripts/hpc/calibration/study1_period_reading_pilot.pbs`, each pinned to the commit holding this
measurement mode, from a clone at that pin; the submit lines are in each job's header, and the jobs
fetch nothing at run time. The result goes in `docs/phase6_diagnostics.md` as a dated entry, with
the seeds.

## 2026-12-05 — eight build forks decided by the owner: A1 on both window sets, and the other seven as recommended

*The owner's decisions of 2026-12-05.* Each fork was left open by a build of 2026-12-04 or 2026-12-05 and built at its recommended value behind a named constant that refuses any other value. None is a protocol commitment: each is a choice the binding documents leave open in R's code, recorded here as the supplementaries' forks were on 2026-11-29 (`adf2504`), with no protocol text. Each constant's comment and its registry entry cite this entry.

1. **§7.8-A1's windows (`supplementaries_run.A1_WINDOWS`): both.** A1 reads Phase 5's central windows and their matched baselines always. When Phase 5's period reading carries, it also reads Phase 5's period tiles against their shadow schedules. §7.8 reports A1 "alongside the zero-lag Phase 5 result", and since amendment 2026-11-25 that result has a period reading of its own, so a central-only A1 could sit beside a reading that did not decide. The recommendation was central. The owner chose both after the price (`docs/phase3_diagnostics.md` 2026-12-05: about 135 to 340 workstation core-hours, the period tiles nearly all of it). Only the central half is built. The constant moves to `"both"` when the period half is built; until then the post-lock run would read the central windows alone, so the period half is owed before the run. *(Built the same day, merged as `1353a45`: `A1_WINDOWS` is `"both"`, and the post-lock run reads the period half wherever Phase 5's period reading carries.)*
2. **§7.8-A2's windows (`supplementaries_run.A2_WINDOWS`): central, as recommended.** §7.8 defines the scan "within each event window" against "baseline maxima computed identically", which is the central contrast: an event window against its matched baselines. The period rule has shadow schedules, not matched baselines, and a maximum over every tile of an event is a different look-elsewhere null that the protocol does not define. A burst outside the central window is §7.8-A4's concern, which the period rule addresses.
3. **The demotion drafts' unit (`demotion_drafts.DRAFT_UNIT`): one draft per failing control, as recommended.** One failure can demote several outcomes and is one amendment.
4. **The error-list arm's cleaning span (`phase1_run.ARM_SPANS["error_list"]`): the whole span only, as recommended.** §8's arm reads the primary analysis's whole span; nothing reads a tuning-set cleaning under the arm.
5. **The day-of-year diagnostic's baseline (`day_of_year.BASELINE`): every other day of the span, as recommended.** The fixed-date model multiplies the window's days against all others.
6. **Its interval and reading (`day_of_year.CLUSTER`, `day_of_year.READING`): a day the independent unit, and the 95% interval read against each tolerance band, as recommended.** The module's tests show an interval by the second under-covers under day-level structure, and a point estimate alone would read noise as a verdict.
7. **Its unit A_W, the fixed-date model's (`day_of_year.new_year_departure`'s `fixed_date_unit`): from `configs/registered.yaml`, as recommended.** A_W is anchor-derived, Z0·√(2/900) with Z0 = 0.334 (`scripts/study1_phase4_targeted_power.py`), and §7.8-D3 lets an anchor-derived value reach a real-data path only through `registered.yaml`. `registered_writer` writes it from `gcpsig.controls.phase4_fields.A_W`, and the diagnostic's caller reads it through `fixed_date_unit`. *(Corrected the same day: this read "from `gcpsig.controls.anchor`'s Z0". Appendix A's §6.8.5 row fixes the unit "at 0.334, not §6.8.7's Z₀" (amendment 2026-10-22, second entry), so only `phase4_fields`' copy stays in the design measurements' units if Z₀ is ever amended. The two agree today. Found by the s1-fold-2015 session when it built the key.)* The writer, loader and schema change is the s1-fold-2015 session's, agreed 2026-12-05; the caller is unwired until then.
8. **Which p a Test D row is read beside in §8's table (`main_set_outcome.TEST_D_ROWS_BESIDE`): its own rule's unperturbed p, as recommended.** §6.4 reads each perturbation on its own rule. The choice moves only the reading on the twenty rows that decide nothing.

## 2026-12-05 (second entry) — The §7.6 / §7.8-C2 follow-up measurement: four owed rates in one run; the design, fixed before any replicate

*Built 2026-12-05 on branch `s1-level-locus-followup`; not run, not pushed, nothing submitted.* This entry is the design that goes to the owner before any replicate runs. Every value below is fixed in code at the commit the job pins. The forks at the end are built at the value named, and the owner may change any of them before the run.

**What it measures.** The registry owes four synthetic measurements (`docs/commitment_registry.yaml`), each reported and none gating. The registry asks for them in one follow-up run.
1. **Conditional specificity** (`s1-level-locus-conditional-specificity`; amendment 2026-10-01, second entry). This is how often the adopted §7.6 rule reads a direction-free injection as directional, counting only replicates where Test A rejects. It is measured for generator (ii) at ρ* = 4.11 × 10⁻⁴ and for the sign-mixed push at the size matched to it (δ = 0.012750 SD; `docs/phase6_diagnostics.md` 2026-09-17). The persistence verification (Atlas 1008810[]) read them directional on 4 of 198 and 2 of 157 live replicates. It counted every live replicate and recorded no Test A, but §7.6 is read only after Test A rejects.
2. **The random-sign push** (`s1-level-locus-random-sign-push`; third entry, C2). This is the directional rate when each event window's sign is an independent fair coin, at the netvar-matched size δ = 0.02291 SD. The verification's sign-mixed cell split its windows exactly half up and half down. That is the most favourable case: the odd part's expectation is −‖a‖²/(n − 1), where under independent signs it is zero.
3. **The removed population** (`s1-lag-reading-removed-population`; third entry, C1). This is the §7.8-C2 lag reading among the replicates the persistence conjunct actually removes. A replicate is removed when the 2026-08-24 correlation region holds, with its cuts frozen at level-2 share ≥ 0.25 and level-5 share ≤ 0.15, and its persistence share is ≥ 0.5. It is read on the seven push-like cells of the lag verification (1009207[]'s FLAT cells), whose records carried no base region.
4. **The lag reading under the period rule** (`s1-lag-structure-reading`; the owner's decision of 2026-12-04). When the period rule carries Test A, the lag reading reads the period rule's Test B, which has one row per schedule. Its covariance treats an event's five shadows as independent rows. 1009207[] verified the reading only on the central Test B. Here its sixteen cells are read through the period rule's construction and counted as that verification counted them.

**The arms.** One harness (`gcpsig.controls.runners.level_locus_followup`) and one job, in two arms.
- **Central: nine cells.** These are the seven push-like cells, generator (ii) at ρ*, and the new random-sign cell. The ρ*-matched sign-mixed push is one of the seven, so it serves measurements 1 and 3.
  - *Geometry:* each replicate is 465 event windows and 4,650 baselines (§6.8.7's M since amendment 2026-11-30, third entry), N = 30 eggs and T = 900 s. The §5.1 feature is taken at τ_s = 3 and L = 5.
  - *Test B:* run through its own entry point at c = 0.5 with B = 100. No quantity read here enters a permutation, as in the three verifications.
  - *Readings:* the §7.6 locus (`classify_level_locus`), the lag reading (`classify_lag_structure`), and the 2026-08-24 region with its cuts frozen (`retired_region_2026_08_24`).
  - *Test A:* the event-set engine's linear level permutation at B = 10,000 (`fast_linear_level_permutation_test`). Its p is read at every c of §9.1's grid {0.25, 0.5, 1, 1.5, 2, 3} from one pass.
  - *Draws:* each lag cell comes from its source verification's own generator; only the seed differs.
- **Period: the sixteen cells of 1009207[].**
  - *Construction:* each replicate runs the period rule on the pinned main-set calendar. That is the 464 events the rule admits (#223 is left, amendment 2026-11-25, item 2), each with its §5.3 tiles (23,235 in all) and five shadow schedules of the same tile count.
  - *Tiles:* every event tile is a 900-s window of the cell's generator, and every shadow tile is the binomial null.
  - *Signs:* in a sign-mixed cell, all of an event's tiles share the event's sign. The first ⌊464/2⌋ events rise and the rest fall, as the central cell splits its windows.
  - *Test B:* each schedule's mean tile feature is one row (production's `period_rule.block_sums`). Test B reads the 464 event rows against the 2,320 shadow rows at c = 0.5 and τ_s = 3, as `period_locus_result` reads them.
  - The period arm has no Test A.

**Seed.** 2026120501 (`level_locus_followup.SEED`), fixed in code before any replicate (amendment 2026-10-08). It is distinct from the three verifications' seeds (2026091703, 2026091704, 2026091805) and from `RNG_SEED`.
- A replicate's root is `[2026120501, arm (1 central, 2 period), blake2b-32(label), replicate]`.
- A central replicate's children are, in order: the event windows, the baselines, Test B's permutations and Test A's permutations.
- A period replicate's children are its draws and Test B's permutations. Its draws have one child per event, and each event's child has one child per schedule, the event's own first.

**Replicates.** 200 a cell, the three verifications' count. That is 25 cells and 5,000 tasks: tasks 0–1,799 are central and 1,800–4,999 are period. Task k is replicate k mod 200 of cell k // 200.

**The reading rule, fixed here.** Every count is reported with its two-sided 95% Clopper–Pearson interval.
1. **Conditional specificity, per cell.** Count the replicates whose Test-A p is strictly below α. Among them, count those §7.6 reads directional. Both counts are taken at every c and at two values of α:
   - α = 0.05, §6.1's level;
   - α/2 = 0.025, the level at which the combined decision rejects when the central rule carries it (twice the smaller of the central p and the period pair, §5.3 item 6).

   The headline is c = 0.5 at α = 0.05. Beside it is the unconditional rate over live replicates (a positive total), as 1008810[] counted it.
2. **The random-sign push.** The same counts as measurement 1. Also reported are the quantiles of the live replicates' odd shares and of each replicate's count of rising windows.
3. **The removed population, per cell and pooled over the seven.** Reported for each cell:
   - how many replicates are removed;
   - their FLAT, DECAYING and UNRESOLVED counts;
   - how many have persistence share ≥ 0.5;
   - how many have the live level-share predicate disagreeing with the frozen region (zero while the cuts are 0.25 and 0.15).
4. **The period lag reading, per cell.** Reported for each cell:
   - the reading's counts, overall and among the persistent replicates, in `lag_structure_verification.summarise_cell`'s form;
   - the removed population, as in 3;
   - the §7.6 locus counts.

   1009207[]'s four criteria are then applied to the sixteen cells and reported as whether they would pass, with their failures. They decide nothing here.

**What it may change.** Nothing, by itself. A rate outside what §7.6 or §7.8-C2 states is a disclosure to the owner. Any re-cut is a separate, dated amendment, made after the mechanism is diagnosed (CLAUDE.md's do-not list). The summary is written under the measurement's own id (`MEASUREMENT_ID`), never a control's, so the lock-in gate refuses it among the verdicts. The result goes into `docs/phase6_diagnostics.md` as a dated entry, with the seed.

**Cost.** Measured on the workstation on 2026-12-05, with one BLAS thread and another session running.
- *Central replicate:* 264 s and a 1.79 GB peak. Of that, the events take 10 s, the baselines 111 s, Test B 109 s and Test A 34 s.
- *Period replicate:* 139,410 tile features (23,235 event tiles × 6 schedules) at 23.6 ms each (measured earlier the same day) to 38.6 ms each (on the calendar's largest event, 892 tiles), plus about a minute of Test B. That is 0.93–1.51 h, with a 0.51 GB peak.
- *Atlas, at 3× the workstation* (as the pilot jobs' headers read the event-set engine): about 400 core-hours for the central arm and 8,900–14,500 for the period arm. Counting the packs' idle cores, about 9,500–15,100 core-hours are charged, about $95–151.
- *Vanda:* the period floors' figure of 0.79 core-hours per six-schedule set of these tiles (`scripts/hpc/lockin/study1_period_floors.pbs`) gives about 2,500 for the period arm.

The arithmetic, packs and memory are in the job's header.

**Where it runs.** `scripts/hpc/calibration/study1_level_locus_followup.pbs`, pinned to the commit that holds the harness. Its steps are plan, then the central packs, then the period packs, then summary, and the submit lines are in its header. The job refuses any `src/` or driver that differs from the pin. A cluster run needs a branch push that the owner approves.

**The forks, decided by the owner on 2026-12-05, before any replicate.** Each was built at the value named below, and the owner kept every one:
- The period arm runs on Atlas at 200 replicates a cell, as built (fork 1).
- Generator (ii)'s cell runs now at the provisional ρ* = 4.11 × 10⁻⁴, the value every pre-lock harness uses. It was measured at M = 450, and §9's calibration fixes the 465-event ρ* only at lock. That ρ* was an unlisted seventh fork: the session reviewing this build raised it, and the owner chose to run now rather than wait for K. The diagnostics entry records it as provisional, and a re-run at K's ρ* stays open.
- Forks 2–6 stand as built.

The forks as built:
1. **The period arm's size, which is 96% of the cost.** Built: 200 replicates for each of the sixteen cells, about 8,900–14,500 Atlas core-hours. Alternatives:
   - (a) run it on Vanda, about 2,500 core-hours;
   - (b) 100 replicates a cell, half the cost, with a 2-in-100 rate's interval at 0.24–7.0% against 200's 0.55–5.0% for 4 in 200;
   - (c) drop the two report-only cells (AR 0.5 and AR 0.9), cutting the cost by 2/16;
   - (d) share one draw of the five shadow schedules across the sixteen cells within a replicate index. This cuts the draws to about a fifth. Each cell's rate stays unbiased, but the cells become correlated. Not built.
2. **The conditional rate's headline c: 0.5,** §9.1's provisional selection (`scripts/study1_period_reading.py`, `PROVISIONAL`). Every c is recorded, so the headline can follow the c that K locks without a re-run.
3. **The α at which Test A "rejects": 0.05 as the headline,** with 0.025 reported beside it.
4. **The conditional rate is conditioned on the central Test A.** When the period rule carries the decision, §7.6 reads the period rule's Test B. Its conditional rate would need the period rule's Test A at B = 10,000 in the period arm, which this build does not have. Measurement 4 reports the period arm's locus counts unconditionally.
5. **The period arm's sign split is by event,** with all of an event's tiles sharing its sign, mirroring the central cell's split by window. A sign drawn per tile would be a different injection.
6. **Replicates a cell: 200,** the verifications' count.

**Tests** (`tests/controls/runners/test_level_locus_followup.py` and `…_driver.py`), each with its oracle named in the test:
- **The plan:**
  - the cell labels, typed by hand;
  - the seed, which no other run uses;
  - the task table, every task exactly once.
- **The draws:**
  - every random-sign window reads its own sign back;
  - the rising-window count spreads as binomial(n, ½), not as a balanced split;
  - the blend's first half equals the persistence plan's own draw;
  - a raised and a lowered blend at one seed differ by exactly 2δ√50.
- **Test A:** equal to the reference permutation test on the φ-scaled features, at the replicate's fourth child seed, on a fixture whose p sits off the floor.
- **Period Test B:** equal to `period_locus_result` on every quantity read.
- **The reading rule:**
  - its boundaries, including a persistence share of exactly 0.5 and p = α;
  - the Clopper–Pearson interval against the registry's 4 of 198 → 0.55–5.1%.
- **The driver:** the real 5,000-task table is composed from planted records to hand-counted totals, and every guard is driven through `main`.
- **The job:** its steps are run against a stand-in clone.

## 2026-12-05 (third entry) — §6.8 item 3's monotone requirement, read for each generator; generator (i)'s set-level run built, fixed before any replicate, with four forks for the owner

*Built 2026-12-05 on branch `s1-monotone-each-generator`, not run. Nothing here is a protocol
commitment or a result.* **The owner accepted every fork as built, 2026-12-05, before any replicate.** That covers set
level, the netvar-matched grid, both curves monotone, liveness read as (iv)'s, and Vanda
`CFP05-SF-180` at 72 workers, which can still be changed at R. The run is a lock-in job,
refused until R. The registry entry `s1-synthetic-injection-monotone-each-generator` read
`absent`. §6.8 item 3 requires "power monotone in each generator's magnitude — no step down between
adjacent magnitudes larger than 0.05", and §10's map says what a failure does. Generator (i), the
network mean shift, had no curve the lock-in gate could read. Its one route was the legacy sweep
(`run_power_sweep(injection="mean_shift")`), and the gate ignores that verdict with a warning. This
entry records, for each generator, where the check lives and what is still owed, and it fixes (i)'s
run before any replicate.

**Where each generator's check lives.** Every check uses one rule:
`calibration_utils.monotone_within` at `MONOTONE_TOLERANCE = 0.05`, decided exactly on the counts.
- **(ii)**, the event-set verdict, has two curves:
  - Test A: `aggregator._event_set_test_a_failure`, BLOCKING.
  - Phase 5: `_event_set_phase5_failure`, which demotes {1, 4, 6}.
  - Recorded at M = 450 on 2026-08-24 (`docs/phase6_diagnostics.md`), both monotone.
  - The re-run at M = 465 is owed under `s1-calibration-exact-m-rerun`. The gate refuses 450.
- **(iii)**: `event_set_calibration.derive_generator_battery`, read by
  `aggregator._generator_iii_failures`. A failure demotes 6.
  - Before this build it had no job and no run.
  - The job built here runs it.
- **(iv)**: the same derivation, read by `_warning_entries_for_generator_iv`. A failure is
  reported and demotes nothing.
  - The registered run read both curves monotone at M = 450, c = 0.5 and 800 replicates
    (`docs/phase6_diagnostics.md` 2026-11-28, Vanda job 1559960).
  - The gate's own reader (`_generator_battery_flags`) re-derives the same flags from that
    verdict's curve. The largest step down is 1/800 on Test A and 6/800 on Phase 5.
  - The record therefore answers monotonicity. What is owed is admission: the gate refuses 450,
    so the run must be repeated at 465 under `s1-calibration-exact-m-rerun`. The same job does it.
- **(v)**, the set-level §6.8(v) verdict:
  - The check is its Phase-5 curve's flag, `derive_outcome8_window.phase5_monotonic`, read by
    `_warning_entries_for_outcome8_power_control` as a reported finding.
  - Recorded monotone on 2026-08-24 (job 990257).
  - The re-run at 465 is owed under the same entry.
- **(i)**: built here. A failure is reported and demotes nothing.
  - This is fixed by the binding text, not a fork. §10's map reads "§6.8.3 generators (i) and
    (iv) | none: (i) is a reference" (amendment 2026-09-25, fourth entry).
  - `aggregator._warning_entries_for_generator_i` names, in one finding of `aggregate_verdicts`'
    record, whichever of these hold:
    - the verdict is missing;
    - its curve cannot be read;
    - the harness measured nothing, since flat curves pass the monotone rule vacuously;
    - Test A's or Phase 5's curve is not monotone;
    - Phase 5 detects (i).

**What is measured, for (i).** Test A's power and the Phase-5 M_b joint's power at each grid point.
- Both are read on the same draws, through `run_generator_battery(generator="i")`, the (iii)/(iv)
  instrument.
- The geometry is §6.8.7's set geometry: M = 465 events, 10 baselines an event, N = 30, T = 900 s,
  τ_s = 3, L = 5, B = 10,000, at §9.1's selected c.
- (i) is `MeanShiftGenerator`, drawn per egg-second with p = 0.5 + δ√50/200.
- The verdict is filed as `§6.8.3 generator (i) (event-set)`, and the gate audits it like (iii) and
  (iv): geometry, grid, injection, c, replicate floor and M.
- The instrument is itself a choice. §6.8 item 3 names only "(iii) and (iv)" as "measured at set
  level"; (i)'s curve came from the per-window sweep, whose verdict the gate no longer reads. The
  set-level battery was chosen for this build so that all of §6.8 item 3's batteries read one
  instrument at the registered geometry. Re-admitting the sweep's (i) curve is the alternative.

**The grid (fork 1).** Built: `generator_i_grid`, δ = (N − 1)ρ/√(2N) over the §6.8.7 bracket's 11 ρ.
- The match: generator (ii) at ρ gives a window the GCP's netvar Z, (N − 1)ρ√(T/2). A mean shift δ
  gives a window mean z of δ√(NT). This grid makes the two equal.
- At ρ_w, δ = Z₀/√(NT) = 0.00203σ, the §7.6 verification's mean-z-matched push. The grid spans
  5.3 × 10⁻⁵ to 6.1 × 10⁻³.
- Expected position on the power curve: E[MMD²] scales as δ² at fixed c. Read against
  `docs/phase6_diagnostics.md` 2026-09-17's profile table (5.0× ρ*'s E[MMD²] at 0.00203σ), the
  grid runs from about 0.003× to 45× ρ*'s. Test A should therefore cross 0.80 inside it, near
  δ ≈ 9 × 10⁻⁴. That is an extrapolation from a population table, not a pilot.
- Alternatives:
  - (a) (iii)'s literal analogue, matching network variance: δ = √((N − 1)ρ/N), 0.0037σ to
    0.040σ. It starts near 17× ρ*'s E[MMD²] and reaches 658× at ρ_w's 0.0229σ, so the curve would
    sit at power 1 and a monotone curve would show nothing.
  - (b) The legacy sweep's grid.
- No binding text gives (i) a grid. The gate holds a (i) verdict to the built one (`GENERATOR_I_GRID`).

**The reading (fork 2).** Both curves are each required monotone, the owner's 2026-09-27 decision
for (iii) and (iv).
- Phase 5 is expected at its null rate on (i): a correlation matrix ignores a per-egg constant
  (tested at a tiny geometry).
- A null curve fails the rule rarely. An adjacent step's SD is about 8.7 counts in 800, so a step
  down of 41 is a 4.7-SD event, about 10⁻⁵ over ten steps.
- Alternative: Test A's curve alone.

**Liveness (fork 3).** Built: (iv)'s reading. Some point of the two curves together must be
significantly above α, by an exact binomial with Bonferroni correction over all 22 points
(`power_sweep._harness_informative`).
- Alternative: (iii)'s reading, Test A reaching 0.80 somewhere.
- On the built grid the two should agree. They differ only if the grid misses the crossing.

**Seed.** `RNG_SEED` (20260506) on seed arm 13 (`event_set_calibration._ARM_GEN_I`), which no other
arm takes in the module or in a script. The arm-slot tests check this.
- A replicate's root is `SeedSequence([RNG_SEED, 13, round(δ·10¹²), round(c·10⁶), replicate])`.
- This is a lock-in control verdict, which the gate audits at `seed = RNG_SEED`, as it does (iii)'s
  arm 9 and (iv)'s arm 10. It is not a dated diagnostics measurement with a seed of its own.

**Replicates.** 800 a point (`GENERATOR_I_REPLICATE_FLOOR`).
- 800 is the registered floor for a 0.05 step allowance (`replicates_for_step_allowance`), above
  the 400 that Test A's 0.80 target needs.
- 11 × 800 = 8,800 replicates, with no positive control and no D⁽²⁾.

**Cost.** Priced from (iv)'s registered run on Vanda: 165.9 core-hours for 6,400 replicates at
M = 450, which is 93 core-s a replicate with D⁽²⁾.
- At M = 465 the windows grow by 3.3% and the Gram by about 6.8%, so about 100 core-s a replicate.
  (i) computes no D⁽²⁾, so that rate is high for it.
- (i): 8,800 × 100 s = 244 core-hours, about 3.4 h on 72 workers.
- The same job runs (iii)'s first run, 10,800 × 100 s = 300 core-hours, and (iv)'s re-run at 465,
  6,400 × 100 s = 178 core-hours. Together that is about 720.
- At the slowest recorded event-set replicate (313 core-s on Atlas, 2026-08-24, × 1.068) the three
  would be 817, 1,002 and 594 core-hours, about 2,410 together. That is the figure to budget at.

**Where and when it runs (fork 4).** `scripts/hpc/lockin/study1_generator_battery.pbs`, one
generator a job.
- Built for Vanda, single node, 72 workers, 96 GB, charged to `CFP05-SF-180`.
- Walltime 12 h for (i), 16 h for (iii) and 10 h for (iv), set on the qsub line. That is 3.5 to 4
  times the priced figure, because a walltime kill loses the whole generator.
- It is pinned at R (`PRECOMMIT_SHA="set-at-R"`, refusing until set) and runs after §9's selection
  and before K. It is typed the selected c, and the gate refuses any other.
- Alternatives:
  - (iv)'s own run used the personal allocation;
  - Atlas packs. The runner is one process per generator and is not packable as built.

**What it may change.** Nothing registered. A (i) finding demotes nothing. If the owner decides
fork 1, 2 or 3 otherwise, the built value moves in `event_set_calibration` (`generator_i_grid`,
`derive_generator_battery`), and the gate follows it, since it reads the producer.

## 2026-12-05 (fourth entry) — three battery-runner forks decided by the owner, each as recommended

*The owner's decisions of 2026-12-05,* on forks the battery's archive runner (`scripts/study1_battery_run.py`, `gcpsig.alternatives.battery_run`) left open. The second and third apply text already binding (§10's auxiliary-data contingency, §11's frozen datasets, §6.9.3's locked file) and add no rule of their own. The first fills a silence in how a primary test reads, so it is the one a reader should weigh as a commitment made here: it is fixed before R in R's code (`battery_run.UNDEFINED_READING`), and it can be moved into the protocol's text by amendment if the owner wants it there.

1. **§6.9.9 with an undefined statistic reads demoted.** §6.9.9's permutation test is undefined when no event of Phase 5's carrying reading holds a read deterministic pair, or none holds a read any-Mindsong pair. §6.9.9 and §7.7 say how a magnitude and a sign tier read, and nothing of a test that cannot be computed. The entry reads `demoted`, with the reason "not evaluable". A base Outcome 8 then stands with no mask-route attribution, and with no claim that it survived §6.9.9. This is how §10 reads a test whose input cannot be had. The rejected alternative was to read it as the test's `not_supported` ("neither"), under which Outcome 8 would stand as a battery-survivor of a test that never ran. *(Corrected 2026-12-06, second entry, fork A: "A base Outcome 8 then stands" disagreed with §7.7 rule 4, which reports a result whose every engaged test is left out under §7.5, with the caveat that the battery could not have attributed it. The demoted reading stands; what follows from it is §7.5, and `UNDEFINED_READING` now says so.)*
2. **The auxiliary datasets' hashes are frozen at R, and a failed hash demotes only the tests that read that dataset.** §11 has each locked dataset "captured at registration, hashed, and frozen", with "the commit hash … appended at OSF lock", and a dataset that "fails its hash at reproduction triggers the §10 auxiliary-data contingency". So the expected SHA-256s sit in a manifest committed at R (`configs/auxiliary_manifest.yaml`, read by `gcpsig.alternatives.auxiliary`), not in `configs/registered.yaml`, which is K's and holds what §9 calibrates. The raster's entry is the SHA-256 frozen on 2026-06-15 (`population_density.GPW_SHA256`, a test holding the two equal), and the others read `null` until their files are frozen. The runner checks each input against the manifest before reading it. A mismatch, a file that cannot be read, or a dataset with nothing frozen for it (`null`, which a run reads as a dataset that cannot be obtained) demotes the tests that read it and stops nothing else. A failed dataset is not read at all, and its stand-in is the empty reading: no egg-host period puts no egg in a family or at a site, no raster gives no population, no coding reads every event `unclassifiable`, so the tests it does not feed compute exactly what they compute without the failure. Two cases still refuse the run, because neither is §10's: a frozen file the code cannot parse (the defect is the reader's, and should be seen), and a frozen coding the operator did not pass to a run that reads §6.9.3. The readers: the population raster → §6.9.2; the event-category coding → §6.9.3; the egg-host file → §6.9.1 and §6.9.9 (families) and §6.9.2 (sites). Until this decision a raster mismatch stopped the whole run, which §10 does not ask for. The rejected alternative was that any failed dataset demotes every primary test.
3. **The runner reads the locked category file.** §6.9.3 has the reconciled coding "frozen in `data/auxiliary/event_category_locked.csv`", with Cohen's κ reported. The runner reads that file, hash-checked against the manifest. It computes κ from the two raters' sheets, which are frozen in the manifest beside it, since κ is read from them. The locked file must be the sheets' reconciliation under §6.9.3's default (a disagreement reads `unclassifiable`) and must code every event the run reads. One that is not, or does not, fails §6.9.3's own check and is treated as a failed hash: §10 demotes §6.9.3 and the run goes on, since after R a frozen dataset cannot be corrected. Until this decision the runner reconciled the two sheets at run time and read no locked file. The file's columns beyond `event_id` and `category` stay the coders' to fix at coding time, as `configs/event_category_rubric.md` §6 leaves them.

## 2026-12-05 (sixth entry) — The pre-R pilot of the generator routing at the zones: a dated measurement on Vanda, fixed before any replicate

*The owner's decision of 2026-12-05:* "Pilot now on Vanda — one small pack, a few core-hours; it
reads each record and times the bootstraps, so the lock-in run's sizing rests on a measurement;
recorded as a dated diagnostics entry." The lock-in job (`scripts/hpc/lockin/study1_generator_routing.pbs`,
registry `s1-generator-routing-at-zones`) refuses until R. Its price, about 245 core-hours for
3,400 tasks, is assembled from the tree pilot's parts (`docs/phase6_diagnostics.md` 2026-11-16),
and the two 10,000-resample event bootstraps each generator replicate runs are not in it: they
have never been timed. This entry fixes the pilot before any replicate, on the pattern of the
2026-12-03 entry.

**Purpose.** Two things, and only these.
- The lock-in run's price from measurement: each task's wall time and peak resident memory, by
  arm, and the wall time of each piece of a replicate: the draws, the control's own Tests A and B
  and Phase 5, Test C's nested CV, the linear event bootstrap of the effect interval, Phase 5's
  RBF event bootstrap, and §7.6's locus where it runs.
- An end-to-end check: a replicate of every arm runs at the full construction, writes its record,
  and the record passes the composer's own record audit.

**Seed.** 2026120503 (`generator_routing.MEASUREMENT_SEED`), fixed in code here before any
replicate and recorded in every record the pilot writes (`measurement_seed`), as CLAUDE.md's seed
rule allows a dated measurement (amendment 2026-10-08). Grepped across the repository and every
branch on 2026-12-05: no other use. 2026120501 (the §7.6 / §7.8-C2 follow-up), 2026120301 and
2026120302 (the 2026-12-03 pilots) are taken. A replicate's root is
`[2026120503, the arm's slot, ρ, c, replicate]`, where the lock-in run's is
`[RNG_SEED = 20260506, …]`, so the pilot draws none of the lock-in run's streams (tested against
roots written out by hand). The driver refuses any other measurement seed, `RNG_SEED` included.

**c = 0.5, typed.** No event-set verdict exists before R, and the lock-in job reads c from it. The
pilot types c = 0.5, as the 2026-12-03 pilots' dry runs did. c does not move the cost: it weights
signature levels already computed. The null arm runs at c = 1 by construction either way.

**Tasks.** Eight: the lock-in plan's tasks 0, 1, 800, 801, 1600, 1601, 2500 and 2501, which are
replicates 0 and 1 of the null arm, (ii), (iii) and (v), the indices the lock-in job's header
names for its pilot. Every other value is the lock-in construction: M = 465 events, ten baselines
an event, N = 30, T = 900 s, τ_s = 3, L = 5, B = 10,000, both bootstraps at 10,000 resamples, and
the locus at its B = 100 where Test A's p < 0.05. One Vanda job of eight cores, one task a core,
each task under `/usr/bin/time -v`.

**What is read.**
- Each task's provenance: `wall_s`, `cpu_s` and `peak_rss_self_gb` (`ru_maxrss` of the task's own
  process), the host, and `piece_wall_s`, each piece's wall seconds, added to the record's
  provenance for this purpose. The job log's `/usr/bin/time -v` lines are the cross-check on time
  and peak memory. Wall time is read beside CPU time: a Vanda node shared with stray processes ran
  a pilot at half speed (2026-11-18).
- Whether every record passes the composer's own record audit: each record well formed for its
  arm (`generator_routing.record_failures`), and the records one run's (one commit, one c across
  the generator arms, one seed). The driver's `audit` step reads it and writes
  `pilot_audit.json`: the failures, and each arm's cost and pieces. An empty failure list is the
  check passing.

**What it may change.** The lock-in job header's memory, walltime and cost figures, and nothing
else, by the 2026-12-03 rule. A request is re-set to the measured peak plus about 50% only if a
measured peak reads above the header's sizing (1.10 GB a task measured in the tree pilot; 3 GB a
task, 160 GB for 36 tasks, sized). The walltime and cost estimates are re-read from the measured
times. It moves no registered value.

**What is not read.** Any p, power, interval or routing count. Two replicates an arm learn nothing
about a rate, and `pilot_audit.json` carries none of them. The routing is never composed from the
pilot's records: `compose` refuses any record that carries a measurement seed, so a pilot record
cannot enter the lock-in routing, mixed with the lock-in run's records or alone.

**It gates nothing.** It is not the routing and writes no verdict. The lock-in run stays as built:
at R, drawn from `RNG_SEED`, at the event-set verdict's c.

**Where it runs.** NUS Vanda, charged to `personal-e1353371`:
`scripts/hpc/calibration/study1_generator_routing_pilot.pbs`, pinned to the commit holding the
measurement mode, from a fresh clone at that pin (`~/gcpsig-routing-pilot`), output under
`/scratch/e1353371/s1_routing_pilot`. The submit lines are in the job's header. The result goes in
`docs/phase6_diagnostics.md` as a dated entry, with the seed.

## 2026-12-06 — §8's Phase-4 arms: the holdout fit refitted on each arm, as recommended; three fixes to build

*The owner's decision of 2026-12-06* ("take the refit fork and build the three fixes"), on the arms built 2026-12-05 (`288d43a3`, merged into main `3e26e2d7`, not run).

1. **The arm's holdout fit (`phase4_arms.ARM_HOLDOUT_FIT`): `"refit"`, as recommended.** Each arm refits the scan's 10% holdout fit on its own trials, at the primary run's holdout positions, and scans and composes on that fit. §8 removes an arm's trials "from the windows and their baselines alike", and the holdout corpus is the scan's baseline; a corpus keeping the removed trials would score the arm's windows against the primary's data. Priced in `scripts/hpc/phase4/study1_phase4_arms.pbs` from `docs/phase4_diagnostics.md` 2026-09-26 (third entry): both arms ≈1,157–1,561 core-hours, against ≈1,107–1,485 had the primary's fit been reused; ≈51–95 h wall at the four-job cap. The constant already held this value and refuses any other; nothing in the code changes but the record of the decision.

2. **Three fixes, owed by the build and not protocol changes:**
   - *The primary Phase-4 fit checks its archive against Phase 1.* `src/gcpsig/controls/phase4_run.py` (about line 703) checks only that the archive is a directory and is not labelled a clone; it never reads Phase 1's clean record of it, so the out-of-bound arm, whose archive is the primary's, inherits an unverified one. The registry already says "NOT ENFORCED: which archive ran".
   - *A refused arm leaves a record.* A refused arm writes no verdict, so the composer reports the generic not-run reason and cannot tell an arm refused under §8's rule from one never submitted.
   - *The outcome report's schema version moves to 2.* `main_set_outcome.OUTCOME_REPORT_SCHEMA_VERSION` stayed at 1 while the arms changed the report's shape (`arms.not_run.phase4` a dict, `phase4_rows` and `phase4_rules` added, `ArmsTableRow.p_value` and `headline_p` optional, `band` and `headline_statistic` added).

   With them, the registry's stale "(absent)" for `s1-phase4-run-driver` (three places) is corrected.

**Not decided here:** the build's four open readings (a window the removal leaves partly complete is refused; §6.6's row read at §6.6's 0.01; the Q row without a p, rejecting above the band; §6.6's own sensitivity arms not re-run on §8's arms) stay as built and open, listed in the registry entry `s1-phase4-section8-arms`.

*Built 2026-12-06 on branch `s1-phase4-arm-fixes`:* the archive checked against Phase 1's clean record `9f61c417`; a refused arm's record `31474b4f`; the report's version `19cc8162`; the registry's corrections in the commit that adds this line.

## 2026-12-06 (second entry) — two forks of the composer's §7.7 attribution, decided by the owner as recommended

*The owner's decisions of 2026-12-06* ("yes to A and B"), on forks the main-set composer's §7.7 build (`4a65fcbb`, `main_set_outcome.battery_attribution_report`) left open. A corrects code and a design note to the binding text and adds no rule; B fills a silence, so it is the one a reader should weigh as a commitment made here, fixed before R in R's code.

1. **Fork A: a demoted or undefined §6.9.9 on a base Outcome 8 is reported under §7.5.** §7.7 rule 4 reads "If every test is left out, the result is reported under §7.5 with the caveat that the battery could not have attributed it", and §6.9.9's Calibration paragraph says the same of one demotion in particular: a power shortfall demotes §6.9.9, and "a base Outcome 8 then routes to §7.5 per §7.7 scope". For a base Outcome 8 the one engaged test is §6.9.9, so its demotion, whether by K, by a failed egg-host file or by an undefined statistic, leaves every test out. The composer already read it so, through `attribution.attribute`. The runner's reason `battery_run.UNDEFINED_READING` and item 1 of 2026-12-05's fourth entry said the Outcome 8 "stands with no mask-route attribution"; both now say §7.5, and the reading of an undefined statistic as demoted is unchanged. The rejected alternative, reading "stands" as retaining Outcome 8, would need an amendment to rule 4.
2. **Fork B: an attributed outcome takes the gate's standing for its own number, joined with its base outcome's demotions.** Rules 1 to 3 turn a base outcome into Outcome 10, 9 or 7, and no clause says how §10's demotions apply to the attributed number. The composer gave it none (`ATTRIBUTED_STANDING_NOT_READ`). It now reads as: the lock-in gate's standing for the attributed outcome's own number, joined with every demotion of the base outcome it was attributed from, so an attributed result is never more confirmatory than the base it came from, nor than its own number's standing. The rejected alternatives were to not attribute an exploratory base (which hides what the battery found), and to report the facts without a standing until the gate reads the battery (the state as built). **To build:** this touches the lock-in gate, and is built after the K-step wiring in progress on `s1-k-wiring` lands.

*Fork B built 2026-12-06 on branch `s1-standing-b1`, commit `92530a5a`:* the lock-in gate reads Outcomes 7, 9 and 10 through §10's map, which names 7 (§6.8.6's gate-validation rows) and names neither 9 nor 10, so `aggregator._NOT_YET_IMPLEMENTABLE_OUTCOMES` is empty; `outcome.attributed_standing` joins the gate's standing for the attributed number, read from K's demotions file, with the base outcome's demotions; the report states both and the join (`battery_attribution.attributed_standing`, schema 5). A triggered gate's Outcome 7 now takes its §6.8.6 standing where it read undetermined.

## 2026-12-06 (third entry) — four lock-in forks decided by the owner as recommended, among them the plan §6.9.9's validation runs on

*The owner's decisions of 2026-12-06* ("Yes to 1, 3, 4", then "agree to (a)" for the plan), on forks left open by the K-step wiring (agent 12, `6545b876`, `8660a7fc`) and the battery audit (agent 15, `3df60b62`). None adds a rule to the binding text. The first decides how a check is built; the second and third read §10 where it sets no deadline and no granularity; the fourth fills a silence in amendment 2026-12-03, so it is the one a reader should weigh as a choice made here, fixed before R in R's code.

1. **§9.4's battery outcomes are re-derived at the gate, not taken as written (agent 15's option A).** The lock-in driver deposits `battery_lockin.decide`'s inputs beside its verdict: the records it read, by sha256, and the lock with the composition, the coding, κ and §6.9.9's `passed`. The gate re-runs `decide` on them and compares the result field by field. The verdict also echoes the rule constants, and the gate refuses a §6.9.9 validation file other than the one the battery lock read. The rejected alternatives were B, which adds the missing pieces to the verdict and splits `decide` so it can run on counts (two forms of one logic, free to drift apart), and C, which checks only that the recorded counts agree with the outcomes (blind to a composition demotion, to a null's entry into its 2,000 stage, and to a forgery whose numbers agree). **To build:** on branch `s1-battery-rederive`.
2. **No machine check that each demotion has its `amendments.md` entry before the main-set runs (agent 12's option A).** §10 says each demotion is recorded in `docs/amendments.md` and sets no deadline. K writes one draft entry for each demotion to `lock_in_demotion_drafts.md` beside its outputs (`scripts/study1_lock_k.py`) and never writes to `amendments.md`; the owner commits the entries, as with the OSF filing. The one failure that must be amended before the main set, a calibration failure §10 has no rule for, the gate already refuses. The rejected alternative was a check inside the main-set drivers, which would cost 100–200 lines plus a dependency on a document that keeps changing. The optional follow-up D, where the composer refuses the final report while an entry is missing, was not taken up.
3. **One draft amendment entry for each demoted battery test**, not one for each failing control, as built. Each primary test's §9.4 power target is its own calibration, so each demotion is its own §10 event.
4. **§6.9.9's validation runs on the battery lock's central plan, built at `lock_seed("central")`, as built (`3df60b62`).** Amendment 2026-12-03 fixes the geometry ("§9.4's battery geometry: the main set's calendar, each year's roster from the egg-host table thinned to 65 eggs a year, families from §6.9.1's map") but not the thinning draw, and the draw matters: on the plan of 2026-11-22 the thinning changed the rosters of 414 of the 468 events, and §6.9.9's power turns on each event's mix of PEAR/Orion and Mindsong eggs. §9.4 holds §6.9.9's validation to be "a §9.4 gate for every other purpose", so it is read on the same draw as the battery's power cells and nulls, one draw for the whole verdict, fixed by `RNG_SEED` before any result. The battery lock's `plan` step refuses a validation whose `battery_plan_sha256` is another plan's. The design measurement of 2026-12-04 (`docs/alternatives_diagnostics.md`) ran on the plan of 2026-11-22 (sha256 `41a61b5f…`, seed 2026112030); it only centres the search grid at 8.739, and the lock-in search re-finds the crossing on the lock's plan at 200 sets a multiple. The rejected alternatives were the plan of 2026-11-22 (power read on rosters the rest of the battery does not use) and a plan on a seed of its own (two draws in one §9.4 verdict). The owner asked for the choice to be set out, then took it.

## 2026-12-06 (fourth entry) — six more forks decided by the owner: the day-of-year diagnostic's caller, the era check's commit chain, how far the era match reaches, the repo split's history, the ledger's left-out tests, and §7.7's attributable fraction

*The owner's decisions of 2026-12-06* ("1A, 2B, 3A, … 5 keep, 6A, 7A, 8 yes"), each the recommended option. The third and the sixth fill silences in the binding text, and each goes to the owner as a draft amendment before it is applied. The others choose how something already required is built.

1. **The day-of-year diagnostic (§6.6, "a label-free Phase-1 profile", reported alongside) is a step of its own in the Phase-1 driver, with its own record.** It reads the whole span's primary cleaning, keeps the main set's days and reads A_W from `registered.yaml`'s `day_of_year.fixed_date_unit`. The composer reads its record as an optional input, beside §6.6, or reports it not run. The rejected alternatives were a field of Phase 4's verdict, which would change the verdict §6.8.5's control shares and contradicts "Phase-1", and a standalone script without the Phase-1 driver's contact-order checks.
2. **The era check's single-commit chain accepts an earlier commit whose only difference from the freeze commit F is the freeze file.** Phase 1's cleaning, clone and reproduction are each held to one commit, and a real era check must read the freeze committed at F. The chain stays strict about everything else. The rejected alternatives were re-cleaning and rebuilding the clone at F (an unmeasured cost), and keeping the freeze out of the repository, which amendment 2026-12-05 (second entry) forbids.
3. **The era match reaches Phase 5 too; the §6.8.1/§6.8.2 controls are not re-run under it.** §10 adopts §7.8-D2's mitigation (ii) by adding the frozen epoch to "the §4.5 match before the headline run", and is silent on whether Phase 5's §4.5 match takes it. The worry D2 names, an era-imbalanced baseline pool, is the same for both phases. The controls finish before K and the era check runs after it, so re-running them would be a calibration after K; the report discloses that they calibrated the unrestricted match. The rejected alternatives were re-running the controls under the era match, and Phase 3 alone, as built. **Owed:** a draft amendment to §7.8-D2 and §10, then the build.
4. **The repo split keeps the Study 2 fragments in kept files' history** (the 10 quoted lines of `adversarial_bugs.py`, and review excerpts) rather than rewriting their blobs.
5. **§12.1's ledger lists every primary battery test that is left out as a demoted entry with its reason and no statistic:** one K demoted, a §6.9.9 read "not evaluable" (amendment 2026-12-06, first entry), and a test whose auxiliary dataset failed (§10). Until this decision only K's demotions were listed. §6.9.5's entry carries both of its day-of-week schemes, as §6.9.5 has both reported.
6. **§7.7's "fraction of the headline effect attributable to the matched mechanism's gradient", and its "substantial residual" routing to §7.5, go to the owner as a draft amendment with options.** Neither the quantity nor "substantial" is defined, so nothing reports either. Until then the report discloses that neither is computed.
7. **§9.5's design forks, as recommended** (the owner, the same day, "go with the recommended forks"). The fourth entry's answers above leave §9.5 standing, priced again on a cached matcher before its replicate count is chosen. Three of the forks in its design note are decided:
   - (a) "§9.4's geometry" supplies the rosters and the event times, and the baselines are matched by §4.5 on a synthetic per-second coverage index: each egg reports every second its egg-host period is open, with the 65-egg-a-year thinning drawn once;
   - (b) the planted era imbalance is a smooth calendar drift in per-egg trial variance, linear over the main set's span, aligned with no E's cut. The rejected alternative was a variance offset by device family, which is roster-driven, so it would favour the roster cut it calibrates;
   - (d) "a tie going to the smaller E" is read literally, as exact equality.
   
   The number of placement sets G waits for the pilot's measured prices. Before any replicate the design note is committed whole, as §9.5 requires: the pilot's replicates are its first.

## 2026-12-06 (fifth entry) — the ledger's §6.9.5, a battery record not given, §9.5's two engine changes and its pilot, and Phase 5's missing §8 refusal

*The owner's decisions, the same evening*, on forks agents 18, 19 and 21 reported:

1. **§6.9.5 in the ledger (option (c)).** As built, the seven-way scheme's three ledger statistics repeated the weekday/weekend scheme's: `run_day_of_week_analysis` computes the weekday/weekend contrast and its two MMD² values whatever the scheme. §6.9.5's Analysis asks for "per-stratum effect size". The ledger enters the contrast once, and each scheme's per-stratum effect sizes: two for weekday/weekend and seven for seven-way. The rejected alternatives were keeping the duplicates, and adding the per-stratum values beside them.
2. **A battery record not given.** The ledger lists the battery's archive run as unread only where the composed outcome engages the battery: a base Outcome 1, 4, 6 or 12 (§6.9.1–§6.9.4), or 8 (§6.9.9), as §7.7's rule 4 engages them. Elsewhere no record is owed, and the count stays complete. The rejected alternative was listing it unread whenever no record is given.
3. **§9.5 goes ahead on two engine changes, then a pilot of one trial redraw.** Agent 21's pricing put §9.5 as recommended at about 1.74 M core-hours, nearly all of it Test A's production engine. The changes:
   - (i) the era check's Test A by sufficient sums: the row-18 fast path, ≤ULP against Test B at production geometry, which the optimisation ledger had declined on a saving of about 25 core-hours;
   - (ii) depth-5 features without the whole-window echo, byte-identical to depth 6's leading coordinates, since the check reads only depth 5.

   The engine applies to the era check in both §9.5 and the real check, so §9.5 calibrates the check as it runs. Headline Test A is not changed. Before any replicate, (i) is measured against Test A's p-values at production geometry, not only Test B's statistic. The pilot runs one trial redraw (the design note's Q8). The design note is committed, with its remaining questions answered, before the pilot's first replicate.
4. **Phase 5 has no §8 refusal.** An arm's eggs removed from a window can leave Phase 5's D² undefined (`network.phase5._second_moment` raises): an egg with fewer than two measured seconds, or no egg pair holding a value. This goes to the owner as a draft amendment with options: (a) §8's per-window refusal, as Phase 3 has it, or (b) the arm recorded as not run.

## 2026-12-06 (sixth entry) — Phase 5 under §8's arms takes option (b), the primary included; §9.5's design note takes the recommended answer to six of its questions

*The owner's decisions, the same night.*

1. **Phase 5 on a window its matrices cannot read: option (b), the primary included.** In every reading, an egg whose series in a window has zero variance is not one of that window's Phase-5 eggs. That is an egg with no measured second, or measured seconds all at the expectation. It is left out of M_b and D² for that window, and the count left out is reported. The departure from the matched egg set is declared, as the error-list arm's already is. Only a window or tile left with fewer than two eggs refuses the arm's Phase-5 run, listed refused. D² follows §6.7's pairwise-complete reading: an egg with fewer than two measured seconds has no valued pair, and a window with no valued pair has no D², is left out of D²'s contrast and is counted.
   - The rejected alternatives were (a) refusing the arm's run on any such window, and (c) recording the arm's Phase 5 as not run.
   - Including the primary changes its computation only where it has no result today, since `correlation_matrix` raises on a zero-variance series.
   - The amendment entry goes to the owner for approval before it is applied.
2. **§9.5's design note: the recommended answer to six questions** (the draft note's §13):
   - Q2: §9.4's year-by-year thinning as written, with the year-cut artefact disclosed;
   - Q3: the order §9.1 → §9.5 sizing → §9.5 read → K;
   - Q4: the planted trial a scaled binomial, as built;
   - Q5: the era check's registered permutation seeds, shared;
   - Q6: a_max = 4 with 8 reads; a target out of reach comes back to the owner;
   - Q11: §9.4's thinning before the unsynchronised removal, as built.

   Q8 (one redraw) and Q9 (both engine changes) were answered in the fifth entry. Q1 (G, or E fixed by rule), Q7 (R) and Q10 (the egg-host locked file) bear on the real run, not the pilot, and stay open.

## 2026-12-06 (seventh entry) — the composer accepts a run set at the freeze commit F, where F differs from K only by the freeze

*The owner's decision, the same night ("Yes"), on agent 24's finding (a).* `main_set_outcome.commit_failures` accepted a run set only if every input named one commit, R or K. §7.8-D2 commits the epoch freeze as a file in the repository ("written with their inputs' hashes and committed before Phase 1 computes any statistic of a trial value"), and keeping it outside the repository is ruled out by amendment 2026-12-05 (second entry). So the headline runs at the freeze commit F, and the composer would have refused every real run set.

The composer now also accepts F, where F's only difference from K is the freeze file (`configs/era_freeze.json`, added or modified). This is the rule the owner chose for the era check's chain (fourth entry, item 2), and it is read through the same helper (`audit.post_lock_freeze.commit_chain_failures`). Everything else stays strict: one commit across the inputs, tied to R, with any other difference from K refused. The rejected alternative was a freeze kept outside the repository, so that the runs happen at K.

The same build, under amendment 2026-12-06 (fourth entry: "every §4.5 match the main-set analyses make"), wires the era match into the supplementaries' and the battery's rebuilds of Phase 3's and Phase 5's matches, and requires the era-check field on real Phase-3 and Phase-5 records.

## 2026-12-06 (eighth entry) — six forks from the composer's and the fraction's builds, decided as recommended

*The owner's decisions, the same night ("yes, take the recommended option on all six").*

1. **A primary Phase-5 window or tile with fewer than two Phase-5 eggs** is left out of Phase 5's event-versus-baseline contrast, and the number left out is reported, as §4.5 leaves out an event with no baseline. Admission has no egg-count floor, so such a window is reachable. The rejected options were refusing the primary run, which is what the code did, and a two-egg admission floor, which would change the event set for every phase.
2. **D² with fewer than two windows with a value on either side of its contrast** is recorded as not run. It is exploratory and decides nothing, so it does not take Phase 5's confirmatory tests down with it.
3. **The zero-variance rule reaches the §7.8-A1 lagged correlation and §6.9.9's mask-family pairs.** An egg with no correlation is left out of that window and counted, as §6.7 leaves it out of M_b (amendment 2026-12-06, sixth entry).
4. **Confirmed:** in the primary reading, `baselines_off_event_set` counts Phase-5 egg sets, so an egg left out for zero variance is counted there without a shortfall declaration. Only the arms declare one (§8).
5. **A substantial §7.7 residual makes the result a §7.5 mixed pattern, not Outcome 9.** Outcome 9's reading is stated beside it, as §7.5 states a demoted reading. §7.5 says "No fitting of mixed results into the nearest named outcome", and §7.7 sends the partial case there. The rejected alternative kept Outcome 9 with a §7.5 report beside it.
6. **The seventh amendment entry's "Measurements affected"** now names `docs/alternatives_diagnostics.md` 2026-12-06 as unaffected. It had read "none", written before that measurement reached the repository.

Items 1–3 and 5 change binding text and go to the owner as draft amendment entries before they are applied. Item 6 is applied. Item 4 changes nothing.

## 2026-12-06 (ninth entry) — §9.5's sizing runs on the sum engine in the real run; the pilot is submitted as pinned

*The owner's decisions, the same night ("submit the pilot. Regarding Q12, switch to the fast sum engine.").*

1. **Q12: the sizing's engine.** In the real run, §9.5's sizing scores its pooled Test A with the sufficient-sum engine (`mmd.permutation.linear_sum_permutation_test`, `docs/optimization_ledger.md` row 26), about 160 core-hours instead of about 6,060. At the sizing's geometry, 468 + 4,680, every p was unchanged in the 20 measured replicates (`docs/phase6_diagnostics.md` 2026-12-06, second entry). Headline Test A on the archive keeps production's engine (fifth entry, item 3). The change is built and its evidence extended before the real run relies on it.
2. **The pilot** was submitted from a clone at the design note's commit, `f4801d6a` on branch `s1-e-calibration`, which holds the pinned `c7c07c73`'s `src/` and driver unchanged. It was submitted to Vanda's free queue as jobs 1709210 (place), 1709211 (run) and 1709212 (compose), at its own measurement seed, and the owner moved all three to the charged `batch_cpu` queue the same night (project CFP05-SF-180), to leave the free queue to the agents' test runs. A charged job is billed for the cores it holds: the place step holds 72 cores for about 3.9 h, so the pilot bills about 290 core-hours for its 103 of work. Built before Q12 was answered, it scores its sizing on production's engine, so its sizing price is the old path's. It gates nothing.

## 2026-12-06 (tenth entry) — "its own standing", for Outcome 9 stated beside a §7.5 mixed pattern, is the attributed standing

*The owner's decision, the same night ("yes" to the recommended reading).*

The ninth amendment entry of 2026-12-06 has §7.7 say that, where the residual is substantial, "Outcome 9's reading is stated beside it, with its own standing, as §7.5 states a demoted reading." The composer's build (agent 31, branch `s1-residual-composer`) found two readings of "its own standing":

- **(a), taken:** the attributed standing, the rule already decided for an attributed outcome (`ATTRIBUTED_STANDING_RULE`): the gate's standing for Outcome 9, joined with every demotion of the base outcome;
- **(b):** the gate's standing for Outcome 9 alone.

The two differ only where the base outcome is demoted, and then they change only the standing stated beside the §7.5 result and its §12.1 ledger entry; the reported outcome is the §7.5 mixed pattern either way. (a) is taken because Outcome 9 stated beside the result is still an attribution from the base outcome, and carries what demoted that outcome. It is what the composer builds (`outcome_beside.standing`), tested under four gates in `tests/supervised/test_main_set_outcome.py::TestTheResidualAndTheFraction`.

## 2026-12-07 (first entry) — the eighth entry's build: three readings kept as built, two gaps amended; §9.5's no-E case; the evidence job; the push

*The owner's decisions of 2026-12-07.*

1. **Kept as built** (agent 30, branch `s1-amend8-code`), where the eighth amendment entry of 2026-12-06 is silent:
   - a short tile in the period reading takes its position out of all six schedules, and a block leaves the reading only when no position is left, as §5.3 already does for a tile that fails §4.2's null bar;
   - a window of §7.8-A1's lagged correlation left with fewer than two eggs is left out of that reading's contrast and counted, mirroring §6.7;
   - §6.9.9's "pairs so left out" counts, in each window read, the pairs the statistic reads that hold a zero-variance egg, summed over every event and baseline window.
2. **Amended** (amendment 2026-12-07, second entry): a Phase-5 reading left without a contrast is recorded not run. With one reading left, Phase 5 is read by it alone; with neither, §10's Phase-5 demotion applies.
3. **Amended** (amendment 2026-12-07, third entry): §9.5 selects no E when no E separates the archives or the plant is out of reach, and lock-in waits for the owner.
4. **§9.5's sizing evidence** (agent 34's job, 100 replicates at the sizing's geometry) runs on the charged queue, so the free queue stays with the agents' test runs: Vanda job 1710654, from a clone at `1476fe38`, submitted 2026-12-07.
5. **Main pushed** at `1476fe38`, after the full Vanda suite passed there (12,118).
