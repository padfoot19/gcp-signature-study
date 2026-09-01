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

> **Correction 2026-09-01 (§6.9 review, K3).** "The remaining five" is **six**, and
> the omitted one is **§6.9.9**, a *primary* test — created 2026-07-08, after this
> entry, by an amendment whose cascade did not reach here. Nor is §6.9.9 blocked the
> way the sentence implies: its synthetic power validation is "runnable now" per its
> own Calibration paragraph; only its two real verdicts wait on lock-in metadata. The
> identical error stood in `phase5_diagnostics.md` ("All eight sub-batteries") and in
> `alternatives/__init__.py` — every record that enumerates the battery. See the
> correction note on the 2026-06-15 partition in `phase5_diagnostics.md`.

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

---

## 2026-09-01 — §6.9 mutation campaign: 85% → 92% kill rate, and the run that measured nothing

**What this measured.** Suite power over `src/gcpsig/alternatives/` — whether a test
fails when the code is deliberately broken. Instrument: `scripts/mutation/run_slice.py`,
266 mutants (generic + domain operators), selected against a **broad** covmap: every test
file referencing `gcpsig.alternatives`, plus `tests/audit/test_permutation_floor_wiring.py`,
`tests/controls/runners/test_aggregator.py` and `tests/paths/test_window.py` — six files.
Broad rather than mirror-only on purpose: selecting too few tests *invents* survivors.

| pass | mutants | killed | survived | kill rate |
|---|---|---|---|---|
| baseline | 266 | 226 | 40 | 85% |
| after closing the real gaps | 267 | 246 | 21 | 92% |
| **final** | **267** | **249** | **18** | **93%** |

Per file, final: `day_of_week.py` 51/55 (93%), `spectral_band.py` 75/79 (95%),
`timing_archive.py` 123/133 (92%). **All 18 remaining survivors are adjudicated
equivalent** — the table below is the complete list, and no mutant on this surface is
currently an open test gap.

**Per file, baseline:** `day_of_week.py` 47/56 (84%), `spectral_band.py` 64/77 (83%),
`timing_archive.py` 115/133 (86%).

### The first run measured nothing, and said 98%

Two `run_slice.py` processes shared one `--workdir` for ten minutes. A `nohup … &` inside
a backgrounded shell let the wrapper report exit 0 while the job kept running; a second
launch against the same workdir then ran alongside it.

**The corruption inflates the kill rate.** Process B's mutation is live while process A's
tests run, A's tests fail, and A records `killed` — power the suite does not have. That run
reported 226/232 killed with 6 `error`s; the same mutants run once, cleanly, gave 40
survivors. **The six errors were the only signal**, and they existed only because those
mutants happened to land on spans the other process had already rewritten. On disjoint
lines it finishes clean and the number goes in a write-up.

`run_slice.py` now takes an exclusive `flock` on `--workdir` and exits 2 rather than
sharing (verified: a second shard is refused while the first holds it). Recorded as a rule
in `docs/testing_instructions.md` §6, beside the stale-`.pyc` incident — the two are a
matched pair, one inventing survivors and one inventing kills.

### Adjudication of the 40 baseline survivors

**Real gaps (19 mutants), closed.** Grouped by what was missing:

- **Protocol constants nobody pinned.** `DEFAULT_BANDS` — the §6.9.6 sub-band partition —
  took four mutants to its edges with no test noticing. Now literally pinned, plus a
  structural test (contiguous, spans to Nyquist, starts above DC) that catches a *wrong*
  revision as opposed to a changed digit. `n_boot = 2000` defaults on both exploratory
  entry points, likewise.
- **A real edge defect in a test written the day before.** `f_hi >= nyquist` → `<=`
  survived. Flipped, the guard fires for *every* band below Nyquist, so the low and mid
  bands each absorb the Nyquist bin's power. The 2026-08-31 test checked only that the
  *high* band gains it — true under both readings. A pure 2-second tone discriminates.
- **Metadata claims nothing read** — `"exploratory": True`, `"standardised": True`,
  `"nyquist_hz": 0.5`, each a literal typed beside a constant it could have read, free to
  disagree with it. Fixed in the source rather than the tests: the echoes now read
  `EXPLORATORY`, `STANDARDISED` and `0.5 * SAMPLING_HZ` (a new constant; the sampling rate
  had been a bare `d=1.0` in one place and a hand-copied `0.5` in another). This is
  `testing_instructions.md` §2.1 in miniature — the constant had a test, the copy did not,
  and the copy is the one a write-up quotes.
- **The recorded seed.** `seed is None` → `is not None` survived: every explicit seed would
  be echoed as `RNG_SEED`, and the default path would raise `int(None)`. No test read
  `config_echo["seed"]`, and none called the function without a seed. A wrong echoed seed
  fails nothing — it makes a §6.9.4 result unreproducible while looking reproducible.
- **Two safety defaults**, untested because callers always passed them explicitly:
  `allow_overwrite=False` on the verdict writer, and the `B < 1` floor.
- **Immutability.** `frozen=True` on all five result dataclasses, and `eq=False` on
  `ArtefactWindow` — load-bearing, since a synthesized `__eq__` over numpy arrays raises
  "truth value is ambiguous" at whatever call site first tries it.
- **Degenerate window shapes.** A zero-second window made `vm.sum(axis=1).mean()` a mean
  over an empty axis: NaN churn into the 3-vector, out as a NaN statistic.

**Equivalent (21 mutants), no test can kill them.** Recorded so the next campaign does not
re-adjudicate:

| site | mutant | why no input distinguishes it |
|---|---|---|
| `timing_archive.py` `if n_seconds >= 2` | `>= 1` | `np.diff` on one row is empty; `sum() == 0`, the else-branch value |
| `inject_…` ×2 | `<` → `<=` | `rng.random()` is continuous; equality has measure zero |
| `_child_seeds(seed, 5)` | `6` | `SeedSequence.spawn` is incremental — the first five children are identical |
| `_child_seeds` `generate_state(1)[0]` | `(2)`, `[-1]` | same first word either way |
| `_standardise_pooled` `np.where(std > 0, std, 1.0)` | `1.1` | the numerator is 0 in a zero-variance column; `0/1.0 == 0/1.1` |
| `_out_of_bound_diagnostic` `k_b > 0` ×2 | `>= 0`, `> -1` | implied by `rate_ratio is not None`, which requires `rate_b > 0` |
| `_difference_ci` `shape[0]` ×2 | `shape[-1]` | the arrays are 1-D |
| `day_of_week` `base_seed + 100/200` ×4 | `±1` | these are the *contrast's* calls, whose CIs are discarded; only `.mmd_squared` survives, computed before drawing |
| `timing_archive` `if B < 1` | `B < 0` | `permutation_test` raises the same `ValueError` for the same input |
| `spectral_band` `SAMPLING_HZ` ×2 | `*` ↔ `/` | the constant is `1.0` |

Two of these are worth naming as *decisions* rather than facts.

**The `day_of_week` contrast seeds.** The source already stated these are unpinnable — the
contrast recomputes two `_effect`s whose bootstrap output is thrown away. That claim was
itself untested, and it is what makes four survivors equivalent rather than defects, so
losing it would silently invalidate the adjudication. It is now pinned by
`test_the_contrast_is_seed_independent_as_the_source_claims`: two runs at different seeds
must give the identical contrast.

**The `B < 1` guard.** Behaviourally redundant with `permutation_test`'s own. Kept — it
fires before the feature matrices are built and names §6.9.4 in the traceback — and
annotated as deliberately redundant so it is not "fixed" twice. Killing its mutant would
require pinning message wording, which `CLAUDE.md` forbids: an exception's type is
behaviour, its text is not.

**One "closed" gap was closed against the wrong input.** `transitions = 0`, the
else-branch of the `n_seconds >= 2` churn guard, took two mutants (`= 1`, `= -1`). The test
written for it built a **zero**-second window — the most degenerate shape available, and
the one that cannot discriminate: at `n_seconds == 0` the churn denominator is 0, so the
guarded division returns 0.0 whatever `transitions` holds. Both mutants survived the test
written to kill them. The discriminating input is a **one**-second window, where the
denominator is the active-egg count and a nonzero `transitions` leaks into a reported churn
(1/3 instead of 0). Re-run against the corrected test: both killed.

This is `testing_instructions.md` §2.7 — the experiment run where the cause could not
appear — and it is worth recording because the failure was invisible without a second
campaign pass. A suite showing 109 green tests included one that had been written for a
named mutant and did not kill it. **Re-running the campaign after fixing is not a
formality**; it is the only thing that checks the fixes.

**The `SAMPLING_HZ` pair is a cost this entry pays honestly.** Naming the constant removed
two hand-copied claims *and created two new equivalent mutants*, because `1.0 * x == 1.0 / x`.
That is a real (small) loss of mutation resolution bought for a real gain in single-sourcing,
and it is the kind of trade a survivor count alone would misreport as a regression.

**What this does not establish.** A kill rate is a statement about the *test suite*, not
about correctness: it says the suite would notice these specific perturbations. It says
nothing about defects no operator generates — a wrong formula, a missing protocol clause, a
mis-specified band — which is why the lens agents ran alongside it and found the round's only
consequential defect (C1, the zeroed out-of-bound mask), which no mutant could have.
