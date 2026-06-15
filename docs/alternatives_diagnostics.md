# §6.9 Alternative-Mechanism Battery — Diagnostics

Implementation-level decisions, definitions-as-built, and owed debts for the
§6.9 battery (`src/gcpsig/alternatives/`), in the spirit of the
`phase{N}_diagnostics.md` files. Pre-lock design rationale that touches the
DRAFT pre-registration lives in `preregistration_design_notes.md`; this file
records how the §6.9 statistics were built and validated.

---

## 2026-06-15 — Archive-only-auxiliary tier: §6.9.4 (primary) + §6.9.5/§6.9.6 (exploratory)

This chunk builds the three §6.9 statistics that need **nothing beyond the
cleaned archive's own integrity layer**. The remaining five wait on lock-in
human/metadata artefacts (§6.9.1/§6.9.3), the external GPW raster (§6.9.2), or
unlocked codings (§6.9.7/§6.9.8) — see the §6.9 partition in
`phase5_diagnostics.md` (2026-06-15 entry).

### Polarity: `alternatives/` populates, `controls/` gates

The new `src/gcpsig/alternatives/` package is parallel to `controls/` but with
the **opposite polarity**. The §6.8 controls *gate* signal outcomes — a control
rejection is bad news that demotes a signal claim, and feeds the lock-in
aggregator's demotion sets. The §6.9 battery *populates confound outcomes* — a
battery rejection is evidence *for* a mechanism-attribution outcome (per the
§7.7 signature mapping), not a demotion. So battery tests do **not** enter the
aggregator's `_OUTCOMES_DEPENDING_ON` / blocking gates; their verdicts are
recognised and provenance-audited, but feed the (later) §7.7 attribution rule.

### §6.9.4 timing/archive integrity — definitions as built

**The 3-vector** (`data_handling_feature`), per window, from the archive's own
integrity layer (the only data-handling signals second-resolution data admits —
no sub-second timing): (1) **missing-trial rate** — fraction of (active-egg ×
second) cells with null `trial_sum`; (2) **out-of-bound rate** — fraction of
non-null trials flagged `out_of_bound`; (3) **active-set churn** — egg
online↔offline transitions across consecutive seconds, normalised by window
length × mean active-egg count. They span the three archive failure modes:
dropout, corruption, roster instability.

**Statistic.** Joint MMD on the 3-vector distribution, event vs matched-baseline
windows, **linear kernel headline / RBF robustness** (`gcpsig.mmd`, B = 10,000) —
the *inverse* of Phase 5's joint, and deliberately so. The kernel follows the
shape of the alternative: archive artefacts rise *directionally* during events
(more missingness / flags / churn, same direction), so the effect lives in the
mean triple and a mean-distance (linear) kernel is the most powerful match —
whereas Phase 5 went RBF-primary precisely because Outcome 8's sign-balanced
coupling cancels in the mean. Per-metric univariate linear MMDs are the
breakdown.

**Standardisation (recorded judgment call — the spec is silent).** The 3-vector
is coordinate-standardised on the pooled event+baseline sample before the joint
MMD, exactly as Phase 5's joint does. Without it the linear/RBF statistic is
dominated by whichever coordinate has the largest raw variance — almost always
missingness — and the other two contribute nothing. Pooled standardisation is
permutation-invariant (same argument as `gcpsig.mmd.kernels`' median-heuristic),
so it does not break the null. Recorded here because the §6.9.4 text does not
mandate it.

**Out-of-bound rare-event diagnostic.** Out-of-bound flags are sparse, so their
*rate* is a noisy MMD coordinate but their *count ratio* is interpretable. The
total event-vs-baseline out-of-bound count is reported separately as a Poisson
log rate-ratio with 95% CI, **outside** the continuous MMD (so one sparse
coordinate does not destabilise the joint). CI bounds are `None` when either
count is zero.

**§9.4 positive control.** `inject_event_correlated_missingness` raises the
data-handling-metric rates in the *event* windows only — the analogue of the
(ii)-reject check: "if the entire observed headline signal were actually an
archive artefact, would §6.9.4 catch it?" Validated at both poles (unit tests):
artefact-free synthetic → joint MMD null (Type-I); event-correlated missingness
injected → joint MMD rejects, all three coordinates lifted. Per §9.4 the
production calibration sizes the injection to the §9.2-threshold headline effect
and requires ≥ 80% power; that tuning-set run is a §9.4 artefact (out of scope).

**The `out_of_bound` adapter seam (real-data hookup).** `Window` carries
`valid_mask` (→ missingness + churn) but **not** `out_of_bound`, so §6.9.4
consumes an `ArtefactWindow` adapter (the Phase-4-chunk-5a pattern) carrying both
masks. This localises the archive-schema dependency to one seam: when the
archive returns, the adapter wires `out_of_bound` to **the cleaned archive's
`out_of_bound` column** (written by `gcpsig.acquisition.clean`); fixtures
synthesize it. The real run additionally needs the §4.5 matched-baseline
orchestration (deferred project-wide while the archive is under repair).

### Outcome-10 wiring — trigger coordinate, not selection

§6.9.4 is the **sole trigger** for Outcome 10 (the only test whose rejection
points at archive-handling), but **not sufficient**: §7.7 rule 1 makes Outcome
10 a *conjunction* — §6.9.4 **consistent** AND §6.9.1 ∧ §6.9.2 ∧ §6.9.3 all
**not-supported** (otherwise the signal can't be attributed specifically to
archive-handling rather than one of those channels). So this chunk does **not**
clear Outcome 10. (This corrects the chunk-A shorthand "§6.9.4 alone clears 10",
which the §6.9.4 build + a direct read of §7.7 rule 1 surfaced as wrong.)

Aggregator changes (all surfaced in the diff):
- `TIMING_ARCHIVE_CONTROL_ID = "§6.9.4"` added to `KNOWN_CONTROL_IDS` and
  `PREREGISTERED_DEFAULTS` (audited config: locked `alpha = 0.05`, `B = 10_000`).
  Hardcoded literal, not imported, to avoid the `aggregator` ↔ `alternatives`
  ↔ `controls.runners._verdict` import cycle (the same device as
  `PHASE4_ANOMALY_SCAN_CONTROL_ID`); a sync test pins it to the runner's value.
- §6.9.4 enters **no** gating set: not a blocking gate, absent from
  `_OUTCOMES_DEPENDING_ON` (no demotion). A test asserts a §6.9.4 verdict that
  *rejects* leaves reachability unchanged — recognised-and-audited, not gating.
- Outcome 10 **stays** in `_NOT_YET_IMPLEMENTABLE`, reason **refined** from
  "§6.9.4 not implemented" to the §7.7 rule-1 conjunction (needs §6.9.1/2/3 +
  the §7.7 rule). The reasons for 7 and 9 were likewise refined to record the
  specific inputs each still owes (9 ← §6.9.2 ∧ §6.9.3 + §7.7 rule 2; 7 ← §6.9.1
  + a Phase-6 window-subset diagnostic + §7.7 rule 3).

**Standalone §6.9.4 verdict is reportable as an input.** A §6.9.4 rejection on
its own is a meaningful finding — "archive-integrity metrics differ
event-vs-baseline; the archive layer is *not* clean" — which conditions how
every other result is read, regardless of whether the full Outcome-10
conjunction holds. So the module emits and audits the verdict now; the
*outcome-level* claim waits for §7.7. The verdict's `criterion` records this
scope explicitly (`outcome_10_scope`).

### §6.9.5 / §6.9.6 — exploratory, descriptive, no-gate (enforced in code)

- **§6.9.5 day-of-week** (`day_of_week.py`): per-stratum Test A signature MMD²
  restricted to each day-of-week stratum vs the shared baselines, with bootstrap
  CIs and the weekday/weekend contrast. Reuses `_stack_phi_signatures` so the
  bootstrap (resampling stratum events) recomputes only the linear MMD² on
  feature rows — no re-signaturing. Inherits Test A's raw MMD² scale.
- **§6.9.6 spectral band** (`spectral_band.py`): egg-averaged periodogram of the
  z-score series (DC excluded), integrated into observable sub-bands (provisional
  low/mid/high; reported, revisable), event-vs-baseline band-power distributions
  with bootstrap CIs. A unit test injects a mid-band sinusoid into the event
  windows and confirms the mid-band event power and its event-minus-baseline
  difference dominate — the periodogram localises injected structure to its band.

Both are **exploratory**: no sharp null, no verdict, gate nothing. Enforced in
code, not just intent (the §7.8-supplementary discipline): the result dataclasses
carry **no** `rejected` / `passed` / `verdict` field (a test asserts this), they
emit no verdict file, and an aggregator test pins their identifiers
(`§6.9.5`, `§6.9.6`, `day_of_week`, `spectral_band`) **absent** from
`KNOWN_CONTROL_IDS` and `_OUTCOMES_DEPENDING_ON`. Each module also carries an
`EXPLORATORY = True` marker. §6.9.6's real run depends on the Phase-2
NaN-imputation policy for gap-free per-egg series (noted in its xfail reason).

### Archive posture

All three statistics build + unit-test on fixtures now; the **real runs are
xfail-until-archive-restoration** (3 new xfails, mirroring the
acquisition/anomaly/Phase-4 pattern), each pointing at `data/processed/` via
`build_window`. The real hookups: the §4.5 matched-baseline orchestration
(deferred), §6.9.4's `out_of_bound` column, §6.9.6's NaN-imputation. They xpass
when the archive is restored and a cleaned-parquet subset is materialised.

### Out of scope (this chunk)

§6.9.1/§6.9.2/§6.9.3/§6.9.7/§6.9.8; the §7.7 attribution-rule text and the §9.4
joint-false-positive calibration; the §9.1/§9.2 production φ / effect-size
selection; the Outcome-8 positive-detection injector; anything Study 2 / GDELT.
