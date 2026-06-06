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
