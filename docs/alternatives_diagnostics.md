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
> **Superseded 2026-09-02** (amendment of that date, `docs/amendments.md`). Three of the
> constructions recorded in this entry have been amended, so the definitions below are the
> dated record of what was *built*, not of what the code now computes:
>
> 1. the **missing-trial denominator** is the window's **roster** (every egg present in the
>    cleaned archive for the span), not the delivering-egg axis — under the old reading a
>    silent egg left numerator and denominator together and whole-egg outage moved no
>    coordinate at all, measured at joint p = 1.0000 on a 20% event-correlated loss;
> 2. the **periodogram** is Parseval-normalised, as §6.9.6's own Analysis clause always
>    specified ("the area under it equalling the series variance") — the recorded
>    `|rfft|²/T` had an area of N/2 × the variance, which also made band power grow with
>    window length;
> 3. §6.9.6's **reported quantity** is the band *share*, not absolute band power, because
>    absolute power is proportional to within-window coverage and §4.5 matches coverage
>    only to ±0.10.
>
> §6.9.5's **baselines** are now restricted to the stratum alongside the events, which this
> entry did not record either way. Measurements in this entry that rest on the old
> constructions are superseded with them.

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

## 2026-09-01 — §6.9 mutation campaign: 85% → 93% kill rate, and the run that measured nothing

> **Re-run owed, 2026-09-02.** The amendment of that date rewrote three of the four modules
> this campaign measured, so the 93% and the 18 equivalence adjudications no longer describe
> the code they name — several are about expressions that no longer exist (the
> `SAMPLING_HZ` pair, the band-edge survivors, the `n_cells` denominator). The campaign is
> re-run below under the amended constructions; this section is kept as the dated record of
> the run that produced the adjudications, and of the two process findings, which stand
> independently of the code.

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

---

## 2026-09-02 — §6.9 campaign re-run under the amended constructions

**Owed by the 2026-09-02 amendment's "Measurements affected" field** (`re-run`), because that
entry rewrote three of the four modules the 2026-09-01 campaign measured. Same instrument, same
broad covmap (six test files referencing `gcpsig.alternatives`), one shard, workdir locked.

| pass | mutants | killed | survived | kill rate |
|---|---|---|---|---|
| 2026-09-01, pre-amendment | 267 | 249 | 18 | 93% |
| first re-run, post-amendment | 318 | 282 | 36 | 89% |
| **final** | **314** | **286** | **28** | **91%** |

Per file, final: `day_of_week.py` 52/56 (93%), `spectral_band.py` 98/109 (90%),
`timing_archive.py` 136/149 (91%). The mutant count moved because the surface did — the amended
code is larger, then smaller once an unreachable guard came out.

**All 28 remaining survivors are adjudicated equivalent.** Twenty-four carry over unchanged from
the 2026-09-01 table (the `SAMPLING_HZ` pair, the `<` → `<=` draws on a continuous variate, the
`SeedSequence` incrementality pair, the redundant `k_b > 0` conjunct, the zero-variance fall-back
constant, the `shape[0]`/`shape[-1]` pair on 1-D arrays, `n_seconds >= 2` against an empty
`np.diff`, the redundant `B < 1` guard, and the four dead contrast-CI seeds). Four are new, from
code this amendment introduced:

| site | mutant | why no input distinguishes it |
|---|---|---|
| `psd[1 : …] *= 2.0` | `psd[0 : …]` | doubles the DC bin, which every band and the total exclude |
| `closer = -1` | `closer = -2` | both are indices no loop position equals |
| `key=(bands[i][2], bands[i][1])` | `…[1], …[1]` | reaching bands necessarily share `f_hi`, so the tie already breaks on `f_lo` |
| `if total <= 0.0` | `< 0.0` | at `total == 0` the division yields `nan` either way — the guard buys a clean `nan` over a warned one, not a different value |

### Four survivors were real, and one of them was dead code I had just written

The first re-run had 36 survivors, not 28. Four were genuine:

- **A guard that could not fire.** The stratified-baseline change added
  `if base.shape[0] < 2: return underpowered`. Every baseline group is validated non-empty
  upstream, so a stratum past `n < 2` has at least two events and therefore at least two
  baselines — the branch is unreachable, and **all five of its mutants survived**, which is what
  unreachable code looks like from outside. Removed. `docs/testing_instructions.md` §2.5 in its
  purest form: a guard nothing can reach is decoration, and a green suite cannot tell.
- **An undecidable tie-break.** `max(reaching, key=f_hi)` survived mutation to `min` — and the
  reason was not a missing test. `claimed` is False only when *no* band has `lo <= top_bin < hi`,
  so every reaching band has `hi == top_bin` and the key ties every time; `max` and `min` both
  reduced to "whichever comes first in the sequence". The tie now breaks on `f_lo` — the
  narrowest bracket — which makes the choice defined *and* testable.
- **`power_difference` was reported and unread**, so `ev - bl` → `ev + bl` survived. The absolute
  powers are reported alongside the shares, which makes their difference a reported number.
- **The whole-egg outage *rate* was unasserted.** `draws < rate` → `draws > rate` silences
  1 − rate of the eggs instead of rate, and the test only asked whether *some* egg was removed —
  true under both. Now pinned at 200 windows × 10 eggs, where ±0.04 is four binomial SEs.

**Why this matters more than the rate.** The 2026-09-01 campaign scored 93% and the amendment it
preceded found five defects that change a reported number, none of which any mutant could have
surfaced. The 91% here is not a worse suite; it is a larger one measured after the defects it
could not see were removed by a different instrument. Read the number as what it is — a statement
about the tests, not about the code.

---

## 2026-09-07 — campaign re-run after Angle A's fixes

Angle A (the line-by-line scan lost to a rate limit on 2026-09-02) ran against the amended code
and its eight fixes changed all three modules, so the 2026-09-02 rate no longer described them.

| pass | mutants | killed | survived | kill rate |
|---|---|---|---|---|
| 2026-09-02, after the amendment | 314 | 286 | 28 | 91% |
| **2026-09-07, after Angle A** | **318** | **291** | **27** | **92%** |

Per file: `day_of_week.py` 52/56 (93%), `spectral_band.py` 100/109 (92%),
`timing_archive.py` 139/153 (91%).

**Twenty-six of the 27 survivors carry over unchanged** from the 2026-09-02 equivalence table.
One was new and real: the upper bound of the freshly-added `extra_whole_egg_outage_rate` guard
(`<= 1.0`) survived mutation to `<= 1.1`, because the out-of-range cases the test parametrised
— 1.5 and 7.0 — sit outside the mutated range too. **A bound is not pinned by values far
outside it**; 1.0 + 1e-9 and 1.05 were added and the mutant dies. Worth naming because the
guard had existed for under an hour: a validation boundary written and tested in the same
sitting is exactly where a test reaches for a comfortably-wrong value instead of a
just-wrong one.

### What the rate did and did not tell us

Angle A found **two defects that changed a reported number** — a total-outage window reading as
a pristine archive on a primary test, and one degenerate window NaN-ing every §6.9.6 number on
both arms — and **the campaign that scored 91% on that same code could not see either.** Both
are missing guards, and mutation perturbs code that exists.

Three campaigns have now been run on this surface at 93%, 91% and 92%, and across them the
instrument has found: four unreachable-or-unpinned expressions, a tie-break that could not
discriminate, and one bound that drifted. Every defect that changed a number came from a
reading agent. That is the division of labour the kill rate should be read against — it
measures how much of the *existing* code the tests hold, and says nothing about what is absent.

---

## 2026-09-08 — campaign after the three interval fixes, and what the fixes broke

Owed by the 2026-09-07 amendment's "Measurements affected" field (`re-run`).

| pass | mutants | killed | survived | kill rate |
|---|---|---|---|---|
| 2026-09-07, after Angle A | 318 | 291 | 27 | 92% |
| **2026-09-08, after the interval fixes** | **356** | **311** | **45** | **87%** |

The mutant count rose by 38 because the window bootstrap is new code. **The rate fell, and
that is the honest signal**: 18 of the 45 survivors were in code written that day, and four of
them were a regression the fixes themselves introduced.

### The n ≥ 8 floor silently gutted three seed tests

`MIN_N_FOR_CI` withholds a CI below eight events. Three tests in `TestPerStratumSeedDerivation`
pin the per-stratum seed derivation **by comparing CIs** — and their fixtures used six events.
After the floor landed, both sides of every comparison were `(None, None)`:

    Thu stratum: n=6  ci=(None, None)  note='CI withheld (underpowered, n < 8)'

so the assertions held while reading nothing. The campaign caught it as four survivors on
`base_seed + d` and the ±100/200 offsets — expressions those tests exist to pin. Fixtures raised
above the floor; all four die again.

**This is the shape worth remembering:** a guard added for a good reason moved a fixture across
a threshold, and the tests on the far side became vacuous *without failing*. Nothing in the
suite could report it. The mutation harness is the only instrument that sees this, and it sees
it only because the harness measures the tests rather than the code.

### The new code arrived unpinned

Everything the amendment added had at least one survivor: `MIN_N_FOR_CI` itself (`8 -> 7`,
`8 -> 9`), the `n >= MIN_N_FOR_CI` comparison in both the helper and the note, the window
bootstrap's percentile level (`2.5 -> 2.75`), its default seed, its empty-arm guard, and the
`max(exposure, 1)` floor in each arm. Twenty-six mutants across those sites; **all 26 now die.**

Two were only reachable through a **zero-exposure arm** — a window whose mask is entirely
invalid — which no fixture had. `n_e and n_b` mutated to `or` yields `nan` rather than `None`,
putting a NaN into a reported diagnostic; the exposure floor mutated to 2 halves a rate and to 0
divides by zero. All three are hand-derivable once the state exists, and none was reachable
before.

### What the rate means here

87% is not a worse suite than 92%. It is a larger suite measured immediately after ~200 lines of
new statistical code landed, before that code had been pinned. The instrument did exactly its
job: of the 45 survivors, 26 were real gaps in one day's work and the remaining 19 are the
standing equivalence table from 2026-09-07, unchanged.

## 2026-11-20 — §6.9.1, §6.9.2, §6.9.3 and §7.7's rules built; on a scratch model the stratified tests rarely read a confound that is not there, and rarely see one that is at the floor

**Why.** Three of the battery's four aggregate-visible primary tests were unbuilt, and so were
§7.7's attribution rules. The owner asked on 2026-11-20 for the battery to be built while the
registered-period measurement runs (`scripts/study1_period_rule.py`). Nothing here reads the
archive, and no verdict is real: the egg-host table, the device mapping and the two raters' coding
are not in the repository.

**What was built.**

| module | what it holds |
|---|---|
| `alternatives/stratified.py` | §6.9.1's and §6.9.3's shared statistic: Test A by stratum, the paired bootstrap over events from per-event sums, the three-way verdict |
| `alternatives/device_family.py` | §6.9.1: a family's window, the four-egg rule, the family read at the window's start |
| `alternatives/event_category.py` | §6.9.3: the two raters' codings reconciled, Cohen's κ, the split by category |
| `alternatives/population_density.py` | §6.9.2: the per-egg Δ, the population within a radius from the frozen raster, the slope and its interval |
| `alternatives/attribution.py` | §7.7's five rules over the verdicts, and §6.9.9's two tiers for a base Outcome 8 |

Every test takes its contrast as an argument. §6.9.4 (`timing_archive.py`) was built on
2026-06-15. §6.9.9, the injection generators and §9.4's calibration are not built.

**A scratch model, and why it was run.** §6.9.1 says of its paired bootstrap that the bias
duplicated events put into the unbiased estimator "largely cancels" in a difference. Amendment
2026-09-07 measured that bias for §6.9.5's interval at tr(Σ)/n, with n a stratum's own event
count, so it need not cancel between strata of unequal size. The core therefore implements four
readings of the bootstrap (baselines following their events or held fixed; each replicate with or
without §6.9.5's correction), and the text as written is the default. Three scratch runs read
them. They are a model, not a measurement of the pipeline:

- *Features are Gaussian.* The null runs draw 20 coordinates with the leading 20 eigenvalues of
  the φ-weighted feature's null covariance at N = 30, c = 0.5. The effect and power runs draw the
  44-dimensional span with generator (ii)'s shift per unit ρ in it. Both come from the basis of
  2026-11-16 (`results/scratch_tree_model_2026-11-16/basis.npz`), which reproduced the central
  rule's measured rates (`docs/phase6_diagnostics.md` 2026-11-16, second entry).
- *The size.* 450 events, 10 baselines an event, 2,000 resamples, three strata.
- *Seeds* 2026112010, 2026112011 and 2026112012, fixed in the scripts. The scripts and their logs
  are in `results/study1_battery_2026-11-20/`.

**Result: no effect anywhere.** Share of 600 sets whose verdict read `consistent`:

| strata, by contributing events | as written | baselines fixed | as written, corrected | fixed, corrected |
|---|---|---|---|---|
| families of 450, 300 and 60, nested | 0.007 | 0.013 | 0.000 | 0.000 |
| families of 450, 450 and 100 | 0.007 | 0.008 | 0.002 | 0.002 |
| categories of 200, 150 and 70 | 0.007 | 0.008 | 0.005 | 0.005 |
| three of 150 | 0.003 | 0.003 | 0.000 | 0.005 |

**Result: one effect of the claimed size in every stratum.** Share of 200 sets read `consistent`:

| case | as written | baselines fixed | as written, corrected | fixed, corrected |
|---|---|---|---|---|
| categories of 200, 150 and 70, ρ_w in each | 0.040 | 0.050 | 0.025 | 0.030 |
| families of 450, 300 and 60 events with equal eggs, ρ_w in each | 0.065 | 0.075 | 0.025 | 0.035 |
| families of 14, 10 and 6 of 30 eggs, one correlation ρ_w among all 30 | 0.025 | 0.030 | 0.025 | 0.030 |

In the last case a family of N_f eggs holds (N_f − 1)/29 of the network's excess, so the
families' mean MMD² were 0.92, 0.39 and 0.21 × 10⁻⁴ with no hardware differing.

**Result: an effect in one stratum alone.** Share of 150 sets read `consistent`:

| case | as written | fixed, corrected |
|---|---|---|
| three strata of 450 events, one at the §9.2 floor (ρ\* = 0.757 ρ_w) | 0.367 | 0.447 |
| three strata of 150 events, one at ρ\* | 0.020 | 0.033 |
| three strata of 450 events, one at 2 ρ_w | 1.000 | 1.000 |

**What it says.**

- **The bootstrap's reading is a minor point.** With no effect every reading reads a confound in
  about 1% of sets or fewer. With a common effect the uncorrected readings read one in 4.0% to
  7.5% and the corrected ones in 2.5% to 3.5%. The three pairs together stay near one test's
  nominal 5%, not three tests'.
- **Unequal egg counts did not read as a confound at the claimed size,** though the families'
  statistics differed fourfold: the test does not resolve differences that small.
- **For the same reason it has little power where §9.4 asks for it.** An effect at the floor in
  one stratum alone was read in 0.37 to 0.45 of sets with 450 events a stratum and in 0.02 to
  0.03 with 150. §9.4 asks 0.80, and §10 demotes a test below it.

**What this does not establish.**

- **The pipeline's rates.** Gaussian features, one geometry, no real windows; the null runs used
  20 coordinates. A measurement needs the injection generators §9.4 names, which do not exist.
- **§6.9.2.** Its slope and interval were not modelled.
- **Unequal egg counts at a larger effect,** where the fourfold difference would be resolved.
- **Anything about the archive.**

**Readings the code makes where the text is silent, each for the owner.**

1. A baseline window with fewer than four active eggs of a family is left out of that family's
   baselines, as an event is (§6.9.1 names events only).
2. A window in which a family's eggs leave no complete sub-path is left out and counted.
3. β's 95% interval is the classical least-squares one (§6.9.2 names none).
4. A demoted test is dropped from a signature that asks it to be not supported, and blocks a
   signature that asks it to be consistent (§10 gives the Outcome 9 example only).

**Where §7.7 disagrees with itself.** For a base Outcome 8 the scope paragraph applies the
signature table to the aggregate-visible outcomes alone, while the base-outcome note, rule 4, the
fallback's divisor and Outcomes 9 and 10 as §7.4 writes them engage §6.9.1 to §6.9.4 for it too.
`attribution.attribute` routes the patterns on which the readings agree and returns the others
as undetermined. §6.9.9's first tier attributes an Outcome-8 signal to the deterministic-mask
route, for which §7.4 has no number.

**What follows.** Nothing in the protocol changes. The questions go to the owner: the bootstrap's
reading, the four silences, the base Outcome 8 clauses, and §9.4's calibration, which is written
on the tuning set's 34 events against minimums of 30 a stratum and, on this model, would demote
§6.9.1 and §6.9.3 at the injection it names.

## 2026-11-20 (second entry) — §6.9.2's classical slope interval covers 0.937 under the null on the egg-host periods, and HC3's 0.950

**Why.** §6.9.2 reads a 95% interval on its slope and names none. The build used the classical
one, with one residual variance for every unit, while units rest on very different numbers of
windows. The owner chose on 2026-11-20 to measure the coverage of the classical interval and of
HC3 before deciding (`scripts/study1_beta_interval.py`).

**The model, fixed in the script before any replicate.**

- *Units*: the egg-host periods with a known site (the snapshot of 2026-11-20 and the draft
  mapping, `gcpsig.alternatives.egghosts`), each clipped to 2000-01-01 to 2016-01-01. End dates
  are mostly absent, so a span runs to the next period or the set's end: an upper bound on each
  unit's windows. An undated start reads as the set's start (eggs 1095 and 3106).
- *Windows*: a unit's event windows are the main set's 468 planned 900-s windows that start in
  its span, and its baselines ten for each.
- *The null*: every trial N(100, 50), so a unit's event mean of ⟨z²⟩ over n windows is
  Gamma(450n, 1/(450n)), drawn exactly, and likewise its baseline mean; β = 0.
- *The regression*: §6.9.2's, over the 152 units with at least 30 event windows and people within
  100 km on the frozen raster. Events behind a unit: 31 to 468, median 340.
- *Seed* 2026112020, 20,000 replicates. Output in `results/study1_beta_interval_2026-11-20/`.

**The oracle.** Var(β̂) is known exactly in this model, Σ(xᵢ − x̄)²σᵢ² / (Σ(xᵢ − x̄)²)². The
replicates give 2.011 × 10⁻⁷ against 2.001 × 10⁻⁷, within their 1% sampling error.

**Result.**

| interval | coverage | its SE | mean half-width |
|---|---|---|---|
| classical, t(n − 2) with one residual variance | 0.9366 | 0.0017 | 8.39 × 10⁻⁴ |
| HC3, the same quantile on the sandwich variance | 0.9504 | 0.0015 | 8.89 × 10⁻⁴ |

**What it says.**

- **The classical interval under-covers here:** a Type-I rate of 6.3% at a nominal 5%, eight
  standard errors off. Units resting on fewer windows have noisier Δ, and one residual variance
  does not carry that into the slope's. Which units drive the shortfall was not measured.
- **HC3 holds its level,** at the price of an interval 6% wider on average.

**What this does not establish.**

- **The archive's windows.** The spans are upper bounds, and eggs the table marks "OFF", "No data"
  or "Never succeeded" are counted as reporting. The real counts are read from the archive.
- **Power.** No effect was injected; §9.4's population-scaled injection is not built.
- **Departures from the trial model** beyond its variance. Δ is a within-unit contrast, so a
  unit's own bias cancels.

**Found along the way.** Two units fall at sea and count nobody within 100 km: 2093 (Saint John,
NB, latitude ~420 km off, "No data") and 4101 (Kamuela, HI, longitude ~520 km off, an egg that
ran). Their coordinates are among those `docs/auxiliary/egghosts_provenance.md` lists as
disagreeing with their own location text, and egg 4101 leaves §6.9.2 unless they are corrected.

**What follows.** Nothing is changed. The interval is the owner's to choose.

## 2026-11-21 — §9.4's battery calibration at both geometries: on the main set §6.9.2 and §6.9.4 clear 80% and §6.9.1 and §6.9.3 do not; on the tuning set only §6.9.4 can run with power; the joint false-positive rate is at most 0.021

**Why.** §9.4 calibrates the primary battery on the tuning set before any main-set analysis:
each of §6.9.1–§6.9.4 must reach 80% power at α = 0.05 on its own injection, sized to the §9.2
threshold, and the joint false-positive rate of §7.7's rules must be ≤ 0.10 over at least 2,000
null resamples. The owner decided on 2026-11-20 to measure it at the tuning set's geometry, as
§9.4 is written, and at the main set's, before deciding anything; the main set's as two cells,
the egg-host periods as an upper bound and thinned to 65 eggs a year; pilot, then submit.

**The design, fixed in the driver before any replicate** (`scripts/study1_battery_calibration.py`,
pinned `c818bd8`; job file `dc1e7f8`; the three re-run tasks at `00b4395`, job file `cb0dbc7`):

- *Geometries.* `tuning`: 42 events, 10 to 37 eggs an event (median 20), 14 events a category.
  `main_upper`: the main set's 468 planned windows, every egg with an egg-host period open at the
  event's start, 37 to 138 an event (median 109). `main_thinned`: the same, each year's roster
  thinned at random to 65 eggs (median 64). Ten baselines an event, on its roster.
- *The battery.* Production's functions throughout: §6.9.1's and §6.9.3's stratified tests in
  all four bootstrap readings on the same draws (matched or fixed baselines, with or without
  the tie correction; matched and uncorrected, the text's, is the verdict), §6.9.2 on units an
  egg at a site with HC3, §6.9.4's joint linear p at B = 10,000, and §7.7's rules on a base
  Outcome 1.
- *Cells and sizing.* As the driver's docstring states the owner's readings: `null`; `family:F`
  (generator (iii) on one family); `population` ((iii) scaled by the unit's log₁₀ population);
  `category:diffuse_onset` ((ii) in one category); `missing_cell` and `missing_outage`
  (§6.9.4's two arms in the event windows). Each injection's magnitude is searched, on 100
  common-random-number replicates, until the median of its target statistic equals the §9.2
  threshold, 2.59e-4: the family's own Test A MMD² for `family`, the category's for `category`,
  the network's for the rest. A stratum that cannot reach its minimum of contributing events in
  the geometry is not sized, and its test is recorded as underpowered by construction.
- *Replicates.* 2,000 null and 500 a cell for power, seed 2026112030.
- *Model choices,* stated in the driver: a baseline carries its event's roster and start;
  rosters are upper bounds, end dates being mostly absent; categories are assigned at random in
  equal thirds (the raters' coding does not exist yet); and windows outside §6.9.4's arms carry no
  missingness, so §6.9.4 is not run there and reads not supported by construction.

**The run.** Vanda, 2026-11-20 to 21: sizing `1598715`–`1598717`, power `1598718`–`1598723`, about
1,120 core-hours against about 1,800 planned. Pack 3 (`1598721`) ended with exit 123: three tasks
of `main_upper|missing_outage` (1055, 1056, 1086) raised in `ols_slope` where silencing left one
unit alone at its regressor, HC3's variance undefined. The fix (`00b4395`, a reading recorded for
the owner in the registry) reads that slope as none and the verdict as underpowered. The three
tasks were re-run (`1600837`) with a fourth beside them as a control.

**Checks.**
- The control, task 1054 (the same cell), is identical at `00b4395` and at `c818bd8` in every
  field of its ten replicates but the processor time; between the two commits `src/` differs
  only in that fix and an option of Test C the battery does not use.
- In the three re-run tasks, 7 of 30 replicates had no defined slope, all at 1 to 8 units; all 30
  read underpowered, as §6.9.2's 20-unit minimum alone would have made them.
- The composition on Vanda and the one on the workstation are byte-identical (SHA-256
  `63a13e96…`); every cell holds its 500 or 2,000 replicates.
- Records, sizing and the composition: `results/study1_battery_calibration_2026-11-20/vanda/full/`.

**Sizing.** Every family, population and category cell was sized at every geometry. Both missing
arms are unreachable at every geometry: the network's median MMD² is below zero at every magnitude
searched, up to 95% of trial cells knocked out or of eggs silenced. Their power cells ran at 95%.

| geometry | family (PEAR / Mindsong / Orion) | population | category ρ |
|---|---|---|---|
| tuning | 0.0148 / 0.0141 / 0.0148 | 0.00262 | 8.72e-4 |
| main_upper | 0.0127 / 0.0127 / 0.0124 | 0.00196 | 1.28e-4 |
| main_thinned | 0.0161 / 0.0122 / 0.0130 | 0.00192 | 2.15e-4 |

**Result: power, the share of replicates whose verdict reads consistent** (the text's reading;
Wilson 95% in brackets; "under" = underpowered in every replicate).

| test, cell | tuning | main_upper | main_thinned |
|---|---|---|---|
| §6.9.1, PEAR_portable | 0.008 | 0.424 (0.381–0.468) | 0.128 (0.102–0.160) |
| §6.9.1, Mindsong | 0.012 | 0.418 (0.376–0.462) | 0.268 (0.231–0.308) |
| §6.9.1, Orion | 0.008 | 0.368 (0.327–0.411) | 0.364 (0.323–0.407) |
| §6.9.2, population | under | 0.986 (0.971–0.993) | 0.886 (0.855–0.911) |
| §6.9.3, diffuse_onset | under | 0.056 (0.039–0.080) | 0.046 (0.031–0.068) |
| §6.9.4, per-cell arm | 1.000 | 1.000 | 1.000 |
| §6.9.4, outage arm | 1.000 | 1.000 | 1.000 |

The other three bootstrap readings, at `main_upper`: §6.9.1 fixed baselines read 0.42 to 0.48,
up to 0.06 above the text's, and the tie correction moves no family by more than 0.032. At
`main_thinned` the correction cuts PEAR_portable from 0.128 to 0.018 and the null's rate from
0.0215 to 0.004. On the main set §6.9.3 lies between 0.044 and 0.086 under all four.

**Result: under no effect.**

| | tuning | main_upper | main_thinned |
|---|---|---|---|
| §6.9.1 consistent | 0.0025 | 0.003 | 0.0215 |
| §6.9.2 consistent | under | 0.041 | 0.052 |
| §6.9.3 consistent | under | 0.001 | 0.003 |
| a mechanism named (joint false-positive rate) | 0 of 2,000 | 6 (0.003) | 41 (0.021) |

Every mechanism named under no effect is rule 3's, instrumental.

**The lines.**
- *Joint false-positive rate ≤ 0.10:* held at every geometry, so the Bonferroni fallback is not
  triggered and power at 0.0125 is not owed.
- *80% power:* on the main set, §6.9.2 and both of §6.9.4's arms hold at both geometries; §6.9.1
  (0.13 to 0.42) and §6.9.3 (about 0.05) fail at both. On the tuning set, as §9.4 is written, only
  §6.9.4 holds; §6.9.1 runs and has no power (about 0.01), and §6.9.2 and §6.9.3 cannot reach their
  minimums (≥ 30 events a unit; ≥ 30 events a category, against 14).

**What it says.**
- **The tuning set cannot calibrate the battery.** At 42 events, two of the four primary tests
  cannot run and a third runs without power. Calibrated there, as §9.4 is written, §6.9.1 to
  §6.9.3 would be demoted by §10 on geometry alone, and the provisional minimums could not be
  checked, because their strata never fill.
- **§6.9.1 and §6.9.3 fall short on the main set too, by the sizing rule's construction.**
  An injection sized so a stratum's own statistic matches a threshold set for the whole set
  leaves the stratum, with fewer events, noisier at that magnitude. The category stratum has a
  third of the events, and §6.9.3 rejects about as often as it would by chance. Which part of the
  shortfall belongs to the sizing rule and which to the tests was not separated.
- **§6.9.4's arms cannot produce the effect they are sized to.** In this model missingness alone
  never moves the network statistic above zero, so the archive layer cannot by itself produce a
  headline effect. §6.9.4 still detects either arm in every replicate at 95%.
- **The outage arm never names its own mechanism.** Rule 1 names archive handling only when the
  other three tests are not supported. Silencing leaves §6.9.1 and §6.9.2 underpowered instead,
  so all 1,500 outage replicates fall to rule 5, which names nothing; the per-cell arm is named in
  90% at the main geometries. This is §7.7 as written: an alternative that could not be tested is
  not excluded.
- **A single-test cell rarely names a mechanism that needs two tests.** The population cell
  names the sociological-electromagnetic mechanism (rule 2, §6.9.2 and §6.9.3 together) in 8 and
  12 of 500, since §6.9.3 has no power; by design no cell injected both.
- **The thinned network raises §6.9.1's rate under no effect** (0.0215 against 0.003), and with it
  the joint false-positive rate; the tie correction removes most of it.

**What this does not establish.**
- **§6.9.4's level.** Windows without missingness are not run, so neither its false-positive rate
  nor its share of the joint rate is measured.
- **Real categories, rosters and sites.** Categories are random thirds; rosters and sites are the
  draft mapping's upper bounds, and the archive's own counts may be smaller.
- **The conditioning.** The joint rate is unconditional, as §9.4 discloses, and every replicate is
  read as a base Outcome 1, whether or not Test A rejects in it.
- **§6.9.9,** whose validation is self-contained and not part of this run.

**What follows.** Nothing is changed. Which geometry §9.4 calibrates on, and what follows for
§6.9.1 and §6.9.3, are the owner's.

## 2026-11-22 — §9.4's follow-up: §6.9.1 and §6.9.3 reach 80% at 1.4 to 2.2 times their sizing, §6.9.4 holds its level on a missing-data null, and the binding text sizes the family and category injections two ways that decide the verdict

**Why.** The owner's decisions of 2026-11-21 on the 2026-11-21 entry. Before choosing between
demoting §6.9.1 and §6.9.3 and re-sizing their injections, measure their power across injection
sizes. And measure §6.9.4's level on a null carrying the same missingness in events and
baselines, which the first run did not draw.

**The design, fixed in the driver before any replicate** (`scripts/study1_battery_calibration.py`,
`b2e1ef8`; job file `51cc6ce`; the plan's geometries the base plan's, so every seed carries over):

- *Geometry.* `main_thinned`, the one §9.4's gates read since amendment 2026-11-21 (second entry).
- *The curve.* Each family cell and the category cell at 1, 1.25, 1.5, 2, 2.5, 3, 4 and 6 times
  its sized magnitude, 300 replicates a point, on its base cell's draws. Each replicate also
  records every pair's Δ and bootstrap interval and the injected stratum's own Test A (B =
  10,000).
- *The missing-data nulls.* §6.9.4's two arms at 0.01, 0.05 and 0.20, on events and baselines
  alike, nothing injected, 1,000 replicates a rate.
- *Lines.* The ×1 points equal the base run's records on every shared key but time; §6.9.4's
  rejections pass an upper-tail test at 0.01 against Binomial(n, 0.05); the joint rate against
  §9.4's 0.10. The curve's 80% crossing, by §6.8.7's rule for ρ\*, is reported with no line.

**The run.** Three pilot tasks (`1601558`–`1601560`), then six whole-node packs, `1601685`–
`1601690`, 2026-11-21: all exit 0, 1,560 tasks, about 1,050 core-hours.

**Checks.**
- *Common draws: held.* All 300 ×1 replicates of each of the four bases are identical to the
  base run's on every shared key but time.
- The composition on Vanda and the one on the workstation are byte-identical (SHA-256
  `df0f100e…`).
- Records and the composition: `results/study1_battery_followup_2026-11-21/vanda/full/`.

**Result: the curve** (power is the text's reading; "own A" is the injected stratum's own Test A
at α = 0.05; statistic is the stratum's median MMD² over the §9.2 threshold).

| cell | ×1 | ×1.25 | ×1.5 | ×2 | ×2.5 | ×3 | 80% at | own A at ×1 | own A 80% at |
|---|---|---|---|---|---|---|---|---|---|
| PEAR_portable | 0.113 | 0.230 | 0.377 | 0.757 | 0.960 | 0.997 | ×2.10 | 0.197 | ×2.03 |
| Mindsong | 0.287 | 0.590 | 0.847 | 0.993 | 1.000 | 1.000 | ×1.45 | 0.910 | ×1 |
| Orion | 0.340 | 0.677 | 0.880 | 0.993 | 1.000 | 1.000 | ×1.40 | 0.897 | ×1 |
| diffuse_onset | 0.043 | 0.117 | 0.287 | 0.717 | 0.953 | 0.993 | ×2.16 | 0.380 | ×1.53 |

Every curve is monotone and reaches 1.000 by ×4. The statistic grows as the square of the
multiple: at each cell's 80% point it is about 2.1 to 2.3 times the threshold for Mindsong and
Orion, about 5 for the category, and about 7 for PEAR_portable. The tie correction costs PEAR_portable most
of its power (0.283 against 0.757 at ×2) and the other cells at most 0.017.

**What limits each test.**
- **Mindsong and Orion: the contrast.** At ×1 the stratum's own Test A finds the effect in about
  90% of replicates; the pairwise Δ's intervals, about three times the threshold wide on each
  side, do not exclude zero until the effect is about twice the threshold.
- **PEAR_portable: the stratum.** Its own Test A finds the ×1 effect in 20%. The family is the
  smallest, 1,034 egg-windows of the thinned geometry's 28,792, and its intervals are about seven
  times the threshold wide on each side.
- **The category: both.** A third of the events; its own Test A finds the ×1 effect in 38%.

**Result: the missing-data nulls.**

| arm, rate | §6.9.4 rejects | upper tail | a mechanism named | of which archive handling |
|---|---|---|---|---|
| per-cell, 0.01 | 0.054 | 0.300 | 0.058 | 46 |
| per-cell, 0.05 | 0.060 | 0.087 | 0.078 | 57 |
| per-cell, 0.20 | 0.050 | 0.520 | 0.063 | 48 |
| outage, 0.01 | 0.063 | 0.038 | 0.086 | 60 |
| outage, 0.05 | 0.057 | 0.172 | 0.068 | 53 |
| outage, 0.20 | 0.052 | 0.406 | 0.005 | 4 |

(1,000 replicates each; the rest of the mechanisms named are rule 3's, instrumental.)

**The lines.** All held. §6.9.4's level holds on every null, the closest at 0.063 (outage, 0.01,
upper tail 0.038). The joint rate stays under 0.10 on every null, the highest at 0.086 (Wilson
0.070–0.105).

**What it says.**
- **With §6.9.4 live, the joint rate is mostly §6.9.4's own.** Missing data in every window lets
  §6.9.4 fire at its level, and a §6.9.4 rejection with the other tests quiet is rule 1's archive
  handling. The joint rate rises from 0.021 (2026-11-21, no missing data) to 0.058–0.086, about
  the two tests' levels together. At 20% outage it falls to 0.005, because silencing leaves
  §6.9.1 and §6.9.2 underpowered and rule 1 cannot fire (the 2026-11-21 entry's finding).
- **80% is reachable for every cell, at 1.4 to 2.2 times the sizing.**

**A finding for the owner: the binding text sizes these injections two ways.** §9.4's bullet
sizes §6.9.1's "so the single-family Test A statistic matches the §9.2 threshold", which the
harness did. §6.9.1's own calibration paragraph says "at the effect-size magnitude that would
reproduce the §9.2-calibrated Phase 3 threshold from one family alone". §6.9.4's says "sized to
reproduce the §9.2-threshold headline effect via the archive layer alone", and the harness sized
§6.9.2 and §6.9.4 on the network's statistic. Read the second way, an injection is sized so the
headline statistic, the network's, reaches the threshold. The same records give that point:

| cell | network median reaches the threshold at | power there |
|---|---|---|
| PEAR_portable | not on the grid (−0.04 to 0.04 of it up to ×6) | — |
| Mindsong | ×2.44 | about 1.00 |
| Orion | ×1.92 | about 0.98 |
| diffuse_onset | ×2.76 | about 0.98 |

So the reading decides the verdict. Sized on the stratum, §6.9.1 and §6.9.3 fail §9.4 and are
demoted by §10. Sized on the headline, Mindsong, Orion and the category pass, and a confound in
PEAR_portable alone cannot produce the headline at any magnitude tried. The 2026-11-20 harness
took the first reading, and its docstring states it. This record does not choose. It notes that
the question is being answered after the power curve was seen.

**What this does not establish.** Real rosters and categories (as the 2026-11-21 entry); missing
data at the archive's own rates; a base outcome other than 1; §6.9.9.

**What follows.** Nothing is changed. Which sizing §9.4 means, and so whether §6.9.1 and §6.9.3
are demoted, and whether the missing-data null enters §9.4's joint rate, are the owner's.

## 2026-11-22 (second entry) — §9.4's gate under its two amendments of the day: every re-sized cell clears 80% on both main geometries, the joint false-positive rate is at most 0.078, and §6.9.4 runs high on one missing-data null, not explained

**Why.** Amendment 2026-11-22 (first entry) sizes every injection on the headline statistic, and
the second reads the joint false-positive rate as the largest over seven nulls of at least 2,000
resamples. The first entry superseded the 2026-11-21 family and category cells, and the second
asked for 1,000 more resamples of each missing-data null than the follow-up ran. This is both.

**The design, fixed before any replicate** (`scripts/study1_battery_calibration.py` `b2cb1ae`;
job file `99262e1`; plans from the base plan's geometries, so every seed carries over):

- *Re-sized cells.* §6.9.1's three family cells and §6.9.3's category cell, sized by the plan's
  `headline` rule, then 500 replicates each, on `main_thinned` (the gate) and `main_upper`.
- *The nulls.* The follow-up's six missing-data nulls taken from 1,000 to 2,000 resamples on
  their own seeds, the first 1,000 the follow-up's own records.
- *Lines.* §9.4's: each re-sized cell's power ≥ 0.80 on the gating geometry; the largest of the
  seven nulls' joint rates ≤ 0.10. The follow-up's, carried over: §6.9.4's rejections on each
  null pass an upper-tail test at 0.01 against Binomial(n, 0.05).

**The run.** Vanda, 2026-11-22: sizing `1605593`, `1605594`; power `1605595`, `1605596`; nulls
`1605597`–`1605599`. All exit 0, 400 and 1,200 records, about 890 core-hours.

**Checks.** Both compositions on Vanda equal the workstation's (SHA-256 `fbebccb8…` and
`03bb8611…`). Records and sizing: `results/study1_battery_resize_2026-11-22/vanda/`.

**Result: the sizing.** Every cell sized, within 3% of the threshold.

| cell | main_thinned | ×stratum sizing | main_upper | ×stratum sizing |
|---|---|---|---|---|
| PEAR_portable | 0.3415 | 21.2 | 0.2934 | 23.1 |
| Mindsong | 0.0289 | 2.38 | 0.0315 | 2.48 |
| Orion | 0.0254 | 1.96 | 0.0248 | 2.00 |
| diffuse_onset (ρ) | 6.2e-4 | 2.89 | 3.5e-4 | 2.74 |

On the gating geometry the multiples agree with the follow-up's reading of its own curve (×2.44,
×1.92, ×2.76). PEAR_portable reaches the headline at a variance scale of 1.34 on its eggs.

**Result: power** (Wilson 95%; the text's reading; the other three bootstrap readings within
0.002 of it).

| cell | main_thinned | main_upper | mechanism named, thinned |
|---|---|---|---|
| PEAR_portable | 1.000 (0.992–1.000) | 1.000 | 0.974 |
| Mindsong | 1.000 (0.992–1.000) | 1.000 | 0.960 |
| Orion | 0.994 (0.983–0.998) | 1.000 | 0.970 |
| diffuse_onset | 0.994 (0.983–0.998) | 0.994 | 0.030 |

In the family cells the mechanism named is rule 3's, instrumental. In the category cell rule 2's
needs §6.9.2 too, and none was injected.

**Result: the seven nulls** (§6.9.4's own rate, and the joint rate).

| null | §6.9.4 | upper tail | joint rate (Wilson) |
|---|---|---|---|
| no missing data (2026-11-21) | — | — | 0.0205 |
| per-cell, 0.01 | 0.0570 | 0.085 | 0.0635 (0.054–0.075) |
| per-cell, 0.05 | 0.0530 | 0.283 | 0.0690 (0.059–0.081) |
| per-cell, 0.20 | 0.0445 | 0.882 | 0.0590 (0.050–0.070) |
| outage, 0.01 | 0.0645 | **0.002** | 0.0775 (0.067–0.090) |
| outage, 0.05 | 0.0525 | 0.318 | 0.0625 (0.053–0.074) |
| outage, 0.20 | 0.0530 | 0.283 | 0.0045 (0.002–0.009) |

**The lines.**
- *Power: held.* All four cells, on both geometries.
- *The joint rate: held.* The largest of the seven is 0.0775, so §7.7's fallback is not adopted.
- *§6.9.4's level: failed on one null.* Outage at 0.01: 129 of 2,000, upper tail 0.002. It read
  0.063 at 1,000 (tail 0.038), and its second 1,000 read 0.066.

**The diagnosis, made after the line was read.**
- **Not ties.** About 53% of that null's windows carry no missing data, so the hypothesis was
  tied permutation statistics split by rounding, the observed statistic being computed by
  `linear_mmd_squared` and the permuted ones from group sums. Two replicates drawn again
  reproduce their recorded p exactly, and in 10,000 permutations each, none ties the observed
  statistic: a tie needs the same non-zero windows in the event group.
- **The design argues against an excess.** Events and baselines are drawn alike and masked
  alike. An event's ten baselines share its roster, so the two groups have the same roster
  composition, which makes a free permutation test exact or conservative, not liberal.
- **The shape.** The excess runs across the low end of the p distribution (0.0155 under 0.01,
  0.115 under 0.10; Kolmogorov–Smirnov p 0.052). All six nulls together read 0.0541 under 0.05
  (649 of 12,000, upper tail 0.022). The three outage nulls share their draws across rates, as
  do the three per-cell ones, so the six are not independent.

**What it says.**
- **§6.9.1 and §6.9.3 pass §9.4 at the headline sizing**, and the battery names the instrumental
  mechanism in about 97% of replicates where a family confound alone reproduces the headline.
- **With missing data in every window the joint rate is about 0.06 to 0.08**, almost all of it
  §6.9.4's false positives reaching rule 1, and under 0.10 on every null.
- **§6.9.4 may be slightly liberal on a lightly-outaged null, or this is a fluctuation**: the
  record cannot tell, and no mechanism was found.

**What this does not establish.** As the 2026-11-21 and 2026-11-22 entries. Whether the outage
excess is real.

**What follows.** Nothing is changed. The gate's two lines hold under the amended protocol.
Whether the §6.9.4 excess is chased, and how, is the owner's.

## 2026-11-22 (third entry) — §6.9.4's excess on the outage null at 0.01 does not replicate: 0.0445 on 2,000 fresh replicates, 0.0545 on all 4,000

**Why.** The second entry of the day found §6.9.4 rejecting 0.0645 of the outage null at 0.01 at
2,000 resamples, upper tail 0.002 against the level line, with no mechanism found. The owner chose
to run the outage nulls on fresh seeds before anything moved (2026-11-22).

**The design, fixed in the driver before any replicate** (`scripts/study1_battery_calibration.py`
`ffb9d6b`, its docstring's "The replication"; job file `42dd8e5`). The three outage nulls on the
gating geometry, 2,000 more each, at replicate numbers 2,000 to 3,999: new seeds under the same
scheme, independent of the first 2,000, which stand as recorded. *The reading:* if the fresh
2,000 at 0.01 pass the level line (upper tail ≥ 0.01 against Binomial(n, 0.05)), the excess is
read as not replicated; if they fail it, as replicated, and it goes to the owner as a
calibration finding.

**The run.** Vanda, `1606168`–`1606170`, 2026-11-22: all exit 0, 1,200 records, about 460 core-
hours. The compositions on Vanda and the workstation are byte-identical (SHA-256 `79f0fa7d…`).
Records: `results/study1_battery_outage_2026-11-22/vanda/`.

**Result** (§6.9.4's rejection rate, Wilson 95%, upper tail; the joint rate).

| outage null | first 2,000 (recorded) | fresh 2,000 | all 4,000 | joint rate, all 4,000 |
|---|---|---|---|---|
| 0.01 | 0.0645, tail 0.002 | **0.0445** (0.036–0.054), tail 0.882 | 0.0545 (0.048–0.062), tail 0.103 | 0.0695 (0.062–0.078) |
| 0.05 | 0.0525, tail 0.318 | 0.0490, tail 0.596 | 0.0508, tail 0.424 | 0.0640 |
| 0.20 | 0.0530, tail 0.283 | 0.0480, tail 0.673 | 0.0505, tail 0.452 | 0.0040 |

The fresh half's p-values at 0.01 are close to uniform (0.0100 under 0.01, Kolmogorov–Smirnov p
0.863).

**The reading: not replicated.** The fresh 2,000 at 0.01 pass the line with room. Over 4,000
the rate is 0.0545, within its interval of 0.05. The first 2,000's failure stands in the second
entry as recorded, and is read as a fluctuation: at an upper tail of 0.002, on one of six nulls
looked at, that is uncommon but not implausible. This agrees with the design argument, which
predicted an exact or conservative test, and with ties having been ruled out.

**What it says.** §6.9.4 holds its level on every missing-data null measured. §9.4's joint rate
is unchanged in kind: at most 0.0775 on any null's first 2,000, and 0.0695 on the outage null at
0.01 over all 4,000, both under 0.10.

**What follows.** Nothing is changed.

## 2026-11-27 — §9.4's battery calibration on the period rule's windows, its sizing: five power cells sized to the sign-keeping half's floor, each 6.4 to 7.3 times below the central calibration's sizing, and both missingness arms unreachable, as on the central window

**Status of analysis at time of measurement:** none on the archive. Synthetic draws only; no
archive file read. **This entry records the sizing stage; it moves no registered value.** The
owner's decisions of 2026-11-26 (amendment 2026-11-26, second and third entries): each injection
sized to the sign-keeping half's floor, 250 replicates a cell, the joint false-positive rate in two
stages.

**What was run.** `scripts/study1_period_battery_calibration.py` (job file pinned `1be0eeb`, run
at `7eb1dcd`, plan md5 `5249d696…`, seed 2026112650): 100 sizing replicates on the central
calibration's `main_thinned` geometry, the 465 main-set events' 23,291 period tiles and five
shadow schedules each, every power cell at the 12 log-spaced points of its range on one draw of
its tiles. Vanda `1635024` and `1635025`, 50 cores each, both exit 0 on 2026-11-27, 100 records.
Composed on the workstation at `a9f60f4` (the driver unchanged since `7eb1dcd`), `sized.json`
md5 `7822d793…`. Records, plan and sizing: `results/study1_period_battery_2026-11-27/vanda/`.

**Nothing since the run reaches it.** Amendment 2026-11-27's standardised Phase 5 construction
changes `network.phase5` and `network.period.tile_triple`; the battery's "network" stratum is the
§5.1 feature on every egg (`period_battery.read_tile`), not the M_b triple, and it imports only
`standardised_blocks`, unchanged. The period-rule changes since `7eb1dcd` add a `sample_set`
argument whose default is the main set.

**Result: the sizing** (the median all-egg sign-keeping statistic against the floor 4.528e-6;
interpolated log-log between the bracketing grid points).

| cell | magnitude | bracket (medians) | central calibration, `main_thinned` | ratio |
|---|---|---|---|---|
| family, PEAR_portable | 0.0510 | 0.0434–0.0922 (3.1e-6, 1.8e-5) | 0.3415 | 6.7 |
| family, Mindsong | 0.00450 | 0.0021–0.0045 (4.4e-7, 4.6e-6) | 0.0289 | 6.4 |
| family, Orion | 0.00347 | 0.0021–0.0045 (1.4e-6, 8.6e-6) | 0.0254 | 7.3 |
| population | 2.67e-4 | 2.0e-4–4.3e-4 (2.4e-6, 1.3e-5) | 1.92e-3 | 7.2 |
| category, diffuse_onset (ρ) | 9.33e-5 | 3.6e-5–1.2e-4 (3.1e-7, 8.8e-6) | 6.2e-4 | 6.6 |
| missing_cell | unreachable: 0.95 | — | unreachable: 0.95 | — |
| missing_outage | unreachable: 0.95 | — | unreachable: 0.95 | — |

The central column is 2026-11-22 (second entry)'s headline sizing for the families and the
category and 2026-11-20's for the population, which 2026-11-22 did not re-size.

**Checks.** Every sized cell's medians rise monotonically from the first grid point above the
null's bias, and each magnitude lies inside its bracket; below it, PEAR_portable's first four
points and diffuse_onset's first three wander between −2.5e-7 and −2.9e-7, the null's bias,
not monotone and not near the floor. The five ratios sit between 6.4 and 7.3, where a statistic quadratic in the
injection's magnitude predicts the square root of the two floors' ratio, √(2.587e-4 / 4.528e-6)
≈ 7.6 (`docs/phase3_diagnostics.md` 2026-11-23, third entry). This is consistency, not a test:
the two sizings read different windows on different statistics. Mindsong's bracket sits at the
top of its interval, so its magnitude is near a grid point; nothing turns on it.

**The missingness arms.** Both arms' medians stay at −1.8e-7 to −3.6e-7 at every grid point up to
95% of cells knocked out or of eggs silenced, the null statistic's own bias: masking data does
not move the sign-keeping half's statistic. The driver's rule, fixed before any replicate, runs
their power cells at the range's top. This is the central calibration's finding (2026-11-20) on
the period rule's windows, not a new one, and §6.9.4's power read there is at that size, not at a
size the floor would give.

**What follows.** The main run, Vanda `1638487`–`1638489` (1,750 tasks: 250 shared replicates of
the power cells and the plain null, then 6 × 250 missing-data nulls; three packs of 72 cores, about
3,700 core-hours estimated), then the composition, and stage two for any null above 14 of 250.

## 2026-11-28 — §9.4's battery calibration on the period rule's windows, stage one: every power cell clears 80% but the population cell, at 0.768; four missing-data nulls run on to 2,000 under the two-stage rule

**Status of analysis at time of measurement:** none on the archive. Synthetic draws only; no archive
file read. **This entry measures; it moves no registered value.** The design and its lines were
fixed before any replicate (`scripts/study1_period_battery_calibration.py`; amendment 2026-11-26,
second and third entries).

**What was run.** The main run on the sizing of 2026-11-27 (`sized.json` md5 `7822d793…`): 250
shared replicates of the power cells and the plain null, then 250 of each of the six missing-data
nulls. Vanda `1638487`–`1638489`, three packs of 72 cores at `7eb1dcd` (job file pinned `1be0eeb`,
plan md5 `5249d696…`), all exit 0 on 2026-11-28, 1,750 records. The records' own wall times: 3.2 h
a shared task, 1.59 h a missing-data null's, 3,191 core-hours in all. Composed on the workstation
(`battery.json`, SHA-256 `d8867d00…`). Records: `results/study1_period_battery_2026-11-27/vanda/`.

### Power (the share of replicates in which the cell's own test reads consistent; line ≥ 0.80)

| cell | test | power | central reading, `main_thinned` |
|---|---|---|---|
| family, PEAR_portable | §6.9.1 | 1.000 | |
| family, Mindsong | §6.9.1 | 1.000 | |
| family, Orion | §6.9.1 | 0.992 | |
| population | §6.9.2 | **0.768** (192 of 250; Wilson 95% about 0.71–0.82) | 0.886 |
| category, diffuse_onset | §6.9.3 | 0.996 | |
| missing_cell | §6.9.4 | 1.000 | |
| missing_outage | §6.9.4 | 1.000 | |

The population cell's 58 misses read "not supported", not "underpowered" (0 of 250). Its median
sign-keeping statistic is 4.44e-6 against the floor's 4.528e-6, so the sizing put the injection
where it meant to. The missingness arms run at the range's top, where their sizing found the floor
unreachable (2026-11-27): their 1.000 is at that size, not at one the floor sets.

### The joint false-positive rate, stage one (§7.7 naming a mechanism; pass at ≤ 14 of 250)

| null | count | rate | 99% upper | stage |
|---|---|---|---|---|
| null | 3 / 250 | 0.012 | 0.040 | within target at 250 |
| missing cell, 0.01 | 20 / 250 | 0.080 | 0.129 | runs to 2,000 |
| missing cell, 0.05 | 8 / 250 | 0.032 | 0.068 | within target at 250 |
| missing cell, 0.2 | 19 / 250 | 0.076 | 0.124 | runs to 2,000 |
| missing outage, 0.01 | 20 / 250 | 0.080 | 0.129 | runs to 2,000 |
| missing outage, 0.05 | 24 / 250 | 0.096 | 0.148 | runs to 2,000 |
| missing outage, 0.2 | 0 / 250 | 0.000 | 0.018 | within target at 250 |

The joint rate is not final: four nulls run to 2,000, and it is the largest of the seven at their
counts against 0.10.

### What it establishes

- **§6.9.1, §6.9.3 and §6.9.4 clear §9.4's power line on the period rule's windows**, each at
  0.99 or more.
- **§6.9.2 does not.** At its sizing on the sign-keeping half's floor it reads consistent in 0.768
  of replicates, below 0.80. §9.4 demotes a primary test below 80% power on its injection to
  exploratory (§10). On this provisional run, at c = 0.5 and the provisional floor, §6.9.2 would be
  demoted where the period rule carries a rejection. The reading that binds is the lock-in run's.

### What it does not establish

- Power at the locked c and floor, which the lock-in run measures.
- Why the population test is weaker here than on the central window (0.768 against 0.886). The two
  are sized on different statistics and windows, and the mechanism has not been diagnosed.

### What drives the four nulls (read from these records, no compute)

On a missing-data null, the joint rate is mostly two tests' own false positives adding up:
- §6.9.4 names "archive handling" in 56 of the six nulls' 1,500 replicates (0.037). That is about
  its own 0.05 level; it never fires on the plain null, which holds no missingness to read.
- §6.9.1 names "instrumental/hardware" in 35 (0.023), against 3 of 250 on the plain null.
- The highest null, outage at 0.05, is 15 and 9 of 250.

So the joint rate sits structurally near 0.08 on every missing-data null, close to the target of
0.10.

### What follows (the owner's decisions of 2026-11-28)

- **Stage two is held until lock.** This run is at the provisional c = 0.5, and a run at another
  locked c would be re-measured anyway. If the joint rate fails 0.10 at lock, §9.4's Bonferroni
  fallback (§7.7 at α/4 a test) is the remedy it already names. It cuts exactly these two tests'
  false positives. Stage two's four nulls, about 11,100 core-hours, are a lock-in reminder.
- **§6.9.2's power is diagnosed before it is read.** A small run records §6.9.2's slope and its
  standard error per replicate in each reading, charged to the personal allocation.

## 2026-11-28 (second entry) — §6.9.2's lower power on the period windows, diagnosed: the test is unbiased and its interval calibrated; the keep-floor sizing puts the injection where its slope's z is 2.98 rather than 3.27

**Status of analysis at time of measurement:** none on the archive. Synthetic draws only; no archive
file read. **This entry measures; it moves no registered value**, and no line was set. It is the
diagnosis the owner asked for before §6.9.2's stage-one power of 0.768 is read (this file,
2026-11-28).

**What was run.** `scripts/study1_population_power_diagnosis.py` (`f8c1bcf`; job pinned `e6514f4`;
plan md5 `ab9399c3…`) rebuilt the period battery's population cell for replicates 0 to 39 as its main
run built them, and recorded §6.9.2's slope and HC3 interval. Vanda `1641310`, charged to
personal-e1353371, exit 0. **All 40 verdicts reproduce their stage-one records.** The central reading
is the central calibration's 500 records at `main_thinned` (2026-11-20), which kept the slope.
Records and composition: `results/study1_population_diagnosis_2026-11-28/`.

### The slope, per reading

| | injection | mean slope | SD across replicates | z = mean / SD | power |
|---|---|---|---|---|---|
| period (40) | 2.67e-4 | 2.73e-4 ± 0.14e-4 | 9.15e-5 ± 1.0e-5 | 2.98 | 0.750 (0.768 on 250) |
| central (500) | 1.92e-3 | 1.90e-3 ± 0.03e-3 | 5.81e-4 ± 0.18e-4 | 3.27 | 0.886 |

- The signal ratio is 6.96, against the magnitude ratio of 7.20, within its error (about ±0.4).
- The noise ratio is 6.35 (about ±0.75).
- The z ratio is 0.91.

### The interval and the shape (period)

- **§6.9.2's HC3 interval is calibrated.** Its standard error averages 9.16e-5, against the slope's
  spread across replicates of 9.15e-5.
- **The slope is near normal** (Shapiro p = 0.35; skew −0.15, excess kurtosis −0.86).
- **The error itself varies from replicate to replicate.** So each replicate's slope over its error
  has an SD of 1.21, not 1, with a mean of 3.08.
- **Implied power.** The mean and SD alone imply about 0.84; with the spread of z, about 0.82. The
  measured 0.75 here and 0.768 on 250 sit below that. At 40 replicates the last few points cannot be
  resolved, and stage one kept verdicts, not slopes.

### What it establishes

- **The test is not at fault.** Its slope tracks the injection without bias on the period windows,
  and its interval is calibrated.
- **The sizing hypothesis holds in direction and explains part of the gap.** The keep-floor sizing
  shrinks the injection 7.2 times and §6.9.2's noise 6.35 times, so the slope's z falls from 3.27 to
  2.98. That takes about 0.06 of the 0.12 drop in power. The replicate-to-replicate spread of the
  test's own error takes a little more. The rest is unresolved at this size.
- **§6.9.2 sits just under §9.4's line on the period windows by construction of the sizing.** It
  does not fail by any defect. Whether it reads below 0.80 at lock depends on the locked c and
  floor.

### What it does not establish

- The last few points of the gap. They would need slopes on a few hundred replicates.
- Power at the locked configuration.

### What follows

Nothing changes. §6.9.2's stage-one reading stands as recorded; it binds at lock, where a test below
80% is demoted to exploratory (§9.4).

## 2026-12-04 — §6.9.9's validation, its design measurement: Phase 5's central reading rejects the genuine simulation in 0.80 of sets at 8.74 × ρ_w at the battery geometry, the provisional point

**Status of analysis at time of measurement:** none on the archive. Synthetic sets only; no archive
file read. **This entry measures; it moves no registered value.** It fixes the provisional point the
validation's lock-in search starts from, measured before R as amendment 2026-12-03 (second entry)
requires: the multiple of ρ_w at which Phase 5's central p rejects the genuine simulation at 0.05 in
0.80 of sets, at 65 eggs, by the period-floor rule.

**What was run.** `scripts/study1_mask_family_validation.py`'s `design` step, the clone at `0adf05e`
(job file `scripts/hpc/calibration/study1_mask_family_validation_vanda.pbs`, pinned `ce77628`): the
genuine simulation (generator (v) on every egg, balanced signs at random) at the battery geometry
(`main_thinned`, 468 events, rosters of at most 65 eggs a year), 40 sets at each of 3, 5.33, 9.49,
16.87 and 30 × ρ_w, each set read on Phase 5's joint headline alone at B = 10,000 against the null
table at 1,000,000 draws a key. Vanda `1692270` (the table), `1692271` and `1692272` (3 and 5.33,
the personal allocation), `1692273`–`1692275` (the rest, CFP05-SF-180 by the owner's decision when
the personal allocation could not cover them); all exit 0. About 30 minutes a set on one core,
about 120 core-hours in all. Records: `results/study1_mask_family_design_2026-12-04/` (md5
`6ee14d66` 3, `813d3996` 5.33, `555f79b2` 9.49, `9a7f6b62` 16.87, `08236b37` 30; plan `959173f4`).

| multiple of ρ_w | rejections at 0.05 | rate |
|---|---|---|
| 3 | 2 / 40 | 0.05 |
| 5.33 | 8 / 40 | 0.20 |
| 9.49 | 36 / 40 | 0.90 |
| 16.87 | 40 / 40 | 1.00 |
| 30 | 40 / 40 | 1.00 |

**The point.** `period_floors.read_crossing` on these five: **8.739 × ρ_w**, between 5.33 and 9.49.
The lock-in search's grid, seven multiples from half to twice it, runs 4.37 to 17.48 and brackets
the whole climb seen here. The plan's `--provisional` held a placeholder of 9.49.

**What it does not settle.** 40 sets a point: the two bracketing rates are 0.20 [0.10, 0.35] and
0.90 [0.77, 0.96] (Wilson 95%), so the point is provisional, as its name says; the lock-in search
re-finds the crossing at 200 sets a multiple. The first pilot (`1687053`–`1687055`) ran before
Phase 5's pooled Gram was hoisted (`docs/optimization_ledger.md` row 23) and recorded no set; it is
superseded. The hoist's claim class is ≤ULP on this CPU, with no p moved.

## 2026-12-06 — §7.7's residual and fraction on §6.9.2's geometry: the residual's interval covers 0.950 to 0.953, a truly zero residual reads substantial in at most 0.3% of Outcome-9 cases, and the fraction's two candidate quantiles differ by 0.8% here

**Why.** Amendment 2026-12-06 (fifth entry) gives an Outcome-9 attribution a residual at the
least-exposed unit, r = α̂ + β̂·x_min, with a 95% interval at t₀.₉₇₅(n − 2) on §6.9.2's HC3
covariance, and routes a residual whose interval lies wholly on Δ̄'s side of zero to §7.5. It gives
the attributable fraction an interval "by the delta method" and names no quantile for it. The build
(`gcpsig.alternatives.population_density.residual_fraction`, branch `s1-attrib-fraction`) uses the
normal quantile there, and the choice is open with the owner. This measures the residual's
interval, its routing when the mechanism is sufficient, and both quantiles for the fraction, on
the geometry §6.9.2's slope interval was measured on (2026-11-20, second entry).

**The model, fixed in the script before any replicate** (`scripts/study1_residual_coverage.py`).

- *Units, windows and noise*: `scripts/study1_beta_interval.py`'s, reused by import. Each Δ is an
  event-minus-baseline difference of exact Gamma means of ⟨z²⟩ under the null, its variance set by
  the unit's windows. **154 units**, not that run's 152: the two units it found at sea (2093, 4101)
  now count people within 100 km, their coordinates corrected since. Snapshot and mapping as
  pinned (`configs/device_family_mapping.yaml`); main set 468 planned windows; x̄ = 6.604,
  x_min = 4.360; t₀.₉₇₅(152) = 1.976 against z₀.₉₇₅ = 1.960.
- *Signal*: Δᵢ = a + b·xᵢ + noise. The residual's error and SE do not depend on (a, b): adding a
  line to Δ adds it to the fit and to r and leaves residuals and leverages alone. So one null cell
  (a = b = 0) measures the residual's coverage. The four effect cells set b / sd(β̂) to 3.27 (the
  central calibration's slope z) or 2.98 (the period's; 2026-11-28, second entry), with sd(β̂) the
  model's exact one, 4.42 × 10⁻⁴, and set a so that the true fraction is 1 (the mechanism explains
  everything, so the true residual is zero) or 0.5.
- *Intervals*: the record's, read through `residual_fraction`, and the fraction's SE scaled by both
  quantiles. Coverage is reported over every replicate, and over those in which §6.9.2 reads
  consistent at 0.05, the only ones an Outcome-9 attribution can rest on.
- *Seed* 2026120605, 20,000 replicates a cell. Output in
  `results/study1_residual_coverage_2026-12-06/residual_coverage.json`.

**Result.** Shares ± their binomial SE; "| consistent" is over the replicates in which §6.9.2 reads
consistent.

| cell | §6.9.2 consistent | residual covers | residual covers, \| consistent | reads substantial, \| consistent |
|---|---|---|---|---|
| null, a = b = 0 | 0.048 | 0.9526 ± 0.0015 | 0.295 ± 0.015 (957) | — |
| z 3.27, f = 1 (r = 0) | 0.892 | 0.9503 ± 0.0015 | 0.9685 ± 0.0013 | **0.0029 ± 0.0004** |
| z 3.27, f = 0.5 | 0.893 | 0.9501 ± 0.0015 | 0.9691 ± 0.0013 | 0.878 ± 0.002 |
| z 2.98, f = 1 (r = 0) | 0.833 | 0.9498 ± 0.0015 | 0.9692 ± 0.0013 | **0.0009 ± 0.0002** |
| z 2.98, f = 0.5 | 0.834 | 0.9511 ± 0.0015 | 0.9692 ± 0.0013 | 0.795 ± 0.003 |

| cell | fraction covers, z | fraction covers, t(n − 2) | z \| consistent | t \| consistent |
|---|---|---|---|---|
| z 3.27, f = 1 | 0.9510 | 0.9526 | 0.9725 | 0.9734 |
| z 3.27, f = 0.5 | 0.9499 | 0.9517 | 0.9700 | 0.9712 |
| z 2.98, f = 1 | 0.9516 | 0.9536 | 0.9743 | 0.9753 |
| z 2.98, f = 0.5 | 0.9515 | 0.9532 | 0.9693 | 0.9706 |

(each ± 0.0012 to 0.0015)

**What it says.**

- **The residual's interval holds its level**: 0.950 to 0.953 in every cell, as the slope's HC3
  interval did on these units. That is the interval whose side routes to §7.5.
- **When the mechanism is sufficient, §7.5's route almost never fires**: a truly zero residual reads
  substantial in 0.29% and 0.09% of the Outcome-9 cases, against a one-sided nominal 2.5%. Given
  §6.9.2 reads consistent, the residual interval over-covers (0.969). This is consistent with a
  selection effect: a slope that reaches significance tends to be an overestimate, which pulls
  r̂ = Δ̄ − β̂·(x̄ − x_min) away from Δ̄'s side. That mechanism was not measured separately.
- **The route detects a real residual of half the effect** in 0.88 and 0.80 of Outcome-9 cases at
  the two sizings. This is one shape only: a line with its residual at x_min.
- **The fraction's quantile is immaterial at this geometry**: the two candidates are 0.8% apart at
  n = 154, and both cover 0.950 to 0.954 unconditionally and 0.969 to 0.975 given §6.9.2. They part
  only where n is small: 7% at §6.9.2's floor of 20 units, which was not measured.
- **Under the complete null, a false Outcome 9 carries a non-null residual**: given a spurious
  consistent slope (957 of 20,000), the residual's interval covers the true zero in only 0.295.
  The residual's reading there is as spurious as the attribution it hangs on. No decision rests on
  this.

**What this does not establish.**

- **Shapes other than a line.** If Δ is not linear in log-population, r is the fitted line's value
  at x_min, not the effect there, and coverage of "the effect at the least-exposed unit" is not
  what was measured.
- **The archive's windows.** The spans are upper bounds, as in the 2026-11-20 run.
- **Small n.** At n = 20 HC3's finite-sample behaviour and the quantile fork both matter more.
  Nothing here is below n = 154.

**What follows.** Nothing is changed by this measurement. It shows that at the main set's geometry
the quantile choice does not move the fraction's coverage by more than 0.002. *Decided the same
day, after the run:* the owner chose t₀.₉₇₅(n − 2), the residual's and β's quantile, for the
fraction (amendment 2026-12-06, seventh entry). The build moved off z₀.₉₇₅. The figures above are
unchanged: they were read from each replicate's SE under both quantiles.


## 2026-12-07 — §6.9.3's inter-rater κ on the 42 tuning events, round 1: 0.358, 24 of 42 alike, below §9.4's 0.6; the contingency fires (the rubric is sharpened and both raters recode once)

**Status of analysis at time of measurement:** none on the archive. Both codings read registry metadata only (rubric §2).

**What was read.**
- **Rater B, the model:**
  - `/home/prayas/gcpsig-sealed/event_coding/rater_b_tuning_round1.json`, sha256 `22ca4a2a6ba1091b5dc9d8e9abcb2747c0b1f9b3ba61fbb70e444bb3297ad85c`;
  - sealed in commit `58e10773` (2026-12-05 13:48 UTC), and the file's hash still matches;
  - it names model `claude-opus-5-5`, stage tuning, round 1, and the rubric's sha256 as it read it, `6496090e…`, which is the committed rubric's;
  - every code's rule agrees with its category.
- **Rater A, the owner:**
  - submitted on the coding page at 2026-12-06 16:08:19 UTC, about 26 hours after B's seal;
  - frozen at 16:10:53 UTC, two and a half minutes later (the dates here are Singapore time, where it was already 7 December), read-only, at `/home/prayas/gcpsig-sealed/event_coding/rater_a_tuning_round1.json`, sha256 `220ca845d09528f3281bac91a0990826fbd8dfd924d543e75c6bbe0a8b426f44`;
  - the frozen file holds the page's `submitted` document, version 1.
- **The same 42 event ids** for both raters. κ was computed by `gcpsig.alternatives.event_category.cohens_kappa`, through the battery runner's `kappa_entry`, at main `091a0916`.

**Result.** κ = **0.358**: 24 of 42 events coded alike (p_o = 0.571).

| A \ B | broadcast_synchronous | diffuse_onset | scheduled_low_broadcast | unclassifiable | A's total |
|---|---|---|---|---|---|
| broadcast_synchronous | 1 | 0 | 7 | 2 | 10 |
| diffuse_onset | 0 | 19 | 2 | 6 | 27 |
| scheduled_low_broadcast | 0 | 0 | 4 | 0 | 4 |
| unclassifiable | 0 | 0 | 1 | 0 | 1 |
| B's total | 1 | 19 | 14 | 8 | 42 |

Reconciled by §6.9.3's rule, a disagreement to `unclassifiable`, the 42 would read 19 diffuse_onset, 4 scheduled_low_broadcast, 1 broadcast_synchronous and 18 unclassifiable.

**Where the 18 disagreements sit.** They are classed by the rubric boundary they turn on, read from B's one-line justifications and A's codes:
1. **Rolling observances, 7.** These are New Year windows averaged over time-zone midnights, and Christmas Eve windows, each window at one zone's evening. A coded `broadcast_synchronous`, B `scheduled_low_broadcast`, citing the rubric's multi-zone heuristic ("`broadcast_synchronous` if a single instant dominates the audience; otherwise `scheduled_low_broadcast`"). §6.9.3's own prototype list names "synchronized New Year broadcasts" under `broadcast_synchronous`, so for a rolling midnight the heuristic and the locked prototype pull opposite ways.
2. **A scheduled moment coded as diffuse onset, 4.** These are a legislative vote, a verdict, a market milestone at a set close, and a planned meditation at a pre-announced time. A coded `diffuse_onset`. B coded `scheduled_low_broadcast` or `unclassifiable`, the latter where it was unsure the live audience was global. Rule 2 asks for an onset that "could have happened at any hour". The rubric does not say outright that a clock time known in advance rules it out.
3. **No world event identified at the window, 5.** The registry title is short, and B found no event at the window's hour (or a balanced one), so it coded `unclassifiable`. A coded a category. The rubric says `unclassifiable` is the default for a description "too sparse", but not how far a rater should look, nor whether the event or the window's hour is what must be identified.
4. **A scheduled sporting moment with a national live audience, 1.** A coded `unclassifiable` (the record-breaking moment was not itself scheduled), B `scheduled_low_broadcast` (the regional-broadcast heuristic).
5. **A scheduled release that became breaking news, 1.** A coded `broadcast_synchronous` (the breaking-news heuristic), B `unclassifiable` (balanced between rules 2 and 3).

The per-event codes stay in the two sealed files and are not tabulated here until round 2 is submitted, so that rater A recodes without B's round-1 answer for any event.

**What it moves.** §9.4 and §10 decide it: κ < 0.6, so the rubric is sharpened and both raters recode the tuning events once before lock. If κ is still below 0.6 after that, §6.9.3 is demoted to exploratory, and Outcome 9 routes per §7.7 / §10. §10 records the contingency in `docs/amendments.md`, together with the sharpening, which the owner decides. B's round 2 runs under the same recorded prompt with the sharpened rubric (`docs/auxiliary/event_category_model_rater.md`) and is sealed before A submits round 2.

## 2026-12-10 — §6.9.3's inter-rater κ, round 2 (final): §9.4's κ, on the 41 tuning windows read once, is 0.516, 29 of 41 alike (corrected 2026-12-12; first recorded as 0.494, on all 42 events), still below §9.4's 0.6; §10 demotes §6.9.3 to exploratory

**Correction (2026-12-12).** This entry first gave κ on all 42 tuning events, 38/77 = 0.494, as §9.4's κ. It is not. §9.4's κ reads a window two events register identically once (amendment 2026-12-08, sixteenth entry; the owner's decision of 2026-12-09, item 3 (a)). #44 registers #43's window and is read through it, so κ reads 41 events. Read by the lock's own path, on the pinned registry (`data/registry/pred_formal_2026-09-26.html`, sha256 `ee5479c1…`), §9.4's κ is **175/339 = 0.516**, 29 of 41 alike (p_o = 0.707):
- `battery_run.tuning_event_ids` gives the 41 events, and `tuning_read_once` gives #44 read by #43;
- `event_category.tuning_kappa` gives the κ exactly;
- `battery_run.kappa_entry` states it as the battery record will. It also gives κ on everything both raters coded, tuning and main set together, 510 events: 0.555 (2026-12-12 entry below).

The first computation passed the frozen files' 42 event ids as the tuning set instead of reading them from `tuning_event_ids`, so neither call applied the read-once rule. Each rater coded #44 as they coded #43 (A `scheduled_low_broadcast`, B `broadcast_synchronous`), so the shared window is one disagreement, counted once. **The verdict does not move:** 0.516 is below 3/5, so §10 demotes §6.9.3. The table, the reconciled counts, the 13 disagreements and the per-event table below are the whole tuning sheet's, 42 events, and stand as recorded. Read the same way, round 1's κ is 402/1099 = 0.366, 24 of 41 alike. The 2026-12-07 entry recorded 0.358 on 42 events, before the read-once rule existed, and amendment 2026-12-08's cascade lists that entry as unmeasured. 0.366 is also below 0.6, so the recode it triggered stands.

**Status of analysis at time of measurement:** none on the archive. Both codings read registry metadata only (rubric §2). This is the one recode §9.4 and §10 allow (amendment 2026-12-07, first entry); its κ is the final κ.

**What was read.**
- **Rater B, the model:**
  - `/home/prayas/gcpsig-sealed/event_coding/rater_b_tuning_round2.json`, sha256 `7fc11dc54176ab1520c3a82cf19c7612625aeb94dc887c450db9564fa0bfedc8`;
  - sealed in commit `ae293acc` (2026-12-06 16:29 UTC), and the file's hash still matches;
  - it names model `claude-opus-5-5`, stage tuning, round 2, and the rubric's sha256 as it read it, `da296b45…`, which is the committed rubric's;
  - every code's rule agrees with its category;
  - it stayed unopened until rater A had submitted round 2.
- **Rater A, the owner:**
  - submitted round 2 on the coding page at 2026-12-10 14:34:11 UTC, about 3 days 22 hours after B's seal, under the rubric at `da296b45…`, from blank codes and without B's round-1 codes;
  - frozen at 14:35:43 UTC, read-only, at `/home/prayas/gcpsig-sealed/event_coding/rater_a_tuning_round2.json`, sha256 `c739046825b3fd26d79a77f02457099afabb07b3b84b39b9b6cac76e08d52b23`;
  - the frozen file holds the page's `submitted` document's `tuning2` field, version 2. The same document's round-1 field equals the frozen round-1 file, code for code.
- **The same 42 event ids** for both raters. κ was computed by `gcpsig.alternatives.event_category.tuning_kappa`, exact, and by the battery runner's `kappa_entry`, at integration `d2ac413d`. The same code reproduces round 1's κ from its two frozen files (421/1177 = 0.358).

**Result.** *(As first recorded: κ on all 42 events, not §9.4's κ; see the correction above.)* κ = 38/77 = **0.494**: 29 of 42 events coded alike (p_o = 0.690). Round 1 read 0.358 with 24 alike. κ is below 3/5, compared exactly as the lock compares it (`battery_lockin.KAPPA_FLOOR_EXACT`).

| A \ B | broadcast_synchronous | diffuse_onset | scheduled_low_broadcast | unclassifiable | A's total |
|---|---|---|---|---|---|
| broadcast_synchronous | 1 | 1 | 5 | 0 | 7 |
| diffuse_onset | 0 | 19 | 1 | 1 | 21 |
| scheduled_low_broadcast | 4 | 1 | 9 | 0 | 14 |
| unclassifiable | 0 | 0 | 0 | 0 | 0 |
| B's total | 5 | 21 | 15 | 1 | 42 |

Reconciled by §6.9.3's rule, a disagreement to `unclassifiable`, the 42 read 19 diffuse_onset, 9 scheduled_low_broadcast, 1 broadcast_synchronous and 13 unclassifiable.

**Where the 13 disagreements sit.** Each turns on how a rater read one of the four rules the owner sharpened on 2026-12-07. They are classed from B's one-line justifications and A's codes and notes:
1. **Rolling New Year windows, 4** (events 17, 42, 43, 44). The windows span every time zone's midnight. B coded `broadcast_synchronous`, citing rule 1's rolling-observance clause: each zone's midnight watched live en masse, the audience read across the zones together. A coded `scheduled_low_broadcast`. The two raters swapped between rounds: A coded these `broadcast_synchronous` in round 1 and B `scheduled_low_broadcast`. The three Christmas Eve windows (14 to 16), each at one zone's evening, are coded `scheduled_low_broadcast` by both.
2. **A scheduled event, and whether its live audience spanned many countries, 5** (6, 11, 13, 22, 27). A coded `broadcast_synchronous`; A's notes on two of them (6, 13) cite broadcasts and front pages across Europe, Asia and elsewhere. B coded `scheduled_low_broadcast`: for the three US events (6, 13, 22), a live audience mainly in one country, failing rule 1(b); for the other two, an anticipated date or a commemoration with no mass live broadcast. So the two read "many countries at once" differently: A counted news coverage abroad, B asked for a simultaneous live audience abroad.
3. **Whether the moment was scheduled, 3** (24, 28, 29). For a record at a set market close (24), B read the close as the scheduled moment (`scheduled_low_broadcast`), A coded `diffuse_onset`. For two war-end announcements on one day (28, 29), B found no pre-announced time (`diffuse_onset`), A coded `scheduled_low_broadcast` and `broadcast_synchronous`.
4. **No world event identified, 1** (10). B found no event matching the title within a day of the window (`unclassifiable`), A coded `diffuse_onset`.

Round 1's classes did not carry over unchanged. The sporting moment (5) and the planned meditation (37) are now coded alike, and B's eight round-1 `unclassifiable` codes all became categories but one (10). The rolling and audience boundaries still split: on the rolling one the two raters read the new clause in opposite ways.

**Per event, both rounds.** Tabulated now that round 2 is submitted; the codes are in the four frozen files. DO = diffuse_onset, BS = broadcast_synchronous, SL = scheduled_low_broadcast, UN = unclassifiable.

| id | registry title | r1 A | r1 B | r2 A | r2 B |
|---|---|---|---|---|---|
| 1 | Embassy | DO | DO | DO | DO |
| 2 | Omagh | DO | DO | DO | DO |
| 3 | Bomb Afghanistan | DO | DO | DO | DO |
| 4 | Swissair 111 Crash | DO | DO | DO | DO |
| 5 | McGwire Record | UN | SL | SL | SL |
| 6 | Clinton Grand Jury | BS | UN | BS | SL |
| 7 | Casitas Collapse | DO | DO | DO | DO |
| 8 | Casitas Flood | DO | DO | DO | DO |
| 9 | Global Vigil JT | SL | SL | SL | SL |
| 10 | 11th Hour Iraq | DO | UN | DO | UN |
| 11 | World Peace UN | DO | UN | BS | SL |
| 12 | Iraq Bombing | DO | DO | DO | DO |
| 13 | Vote Impeachment | DO | UN | BS | SL |
| 14 | Christmas Eve UTC | BS | SL | SL | SL |
| 15 | Christmas Eve EST | BS | SL | SL | SL |
| 16 | Christmas Eve PST | BS | SL | SL | SL |
| 17 | New Year Mean 1998-1999 | BS | SL | SL | BS |
| 18 | New Year 1999 Times Sq | BS | BS | BS | BS |
| 21 | Earthquake Columbia | DO | DO | DO | DO |
| 22 | Clinton Acquittal | DO | UN | BS | SL |
| 23 | Bomb Yugoslavia | DO | DO | DO | DO |
| 24 | Dow Tops 10000 | DO | SL | DO | SL |
| 25 | Pray for Peace | SL | SL | SL | SL |
| 26 | Littleton School | DO | DO | DO | DO |
| 27 | Autonomy PLO | BS | UN | BS | SL |
| 28 | Peace at Last | DO | UN | SL | DO |
| 29 | War Ends Milosevic | DO | UN | BS | DO |
| 30 | JFK Jr Crash | DO | DO | DO | DO |
| 31 | JFK Jr Crash | DO | DO | DO | DO |
| 32 | India Train Crash | DO | DO | DO | DO |
| 33 | Solar Eclipse | SL | SL | SL | SL |
| 34 | Turkey Quake 30-min | DO | DO | DO | DO |
| 35 | Turkey Quake 4-hr | DO | DO | DO | DO |
| 36 | Japan Nuclear Accident | DO | DO | DO | DO |
| 37 | Billion Person Medit | DO | SL | SL | SL |
| 38 | Typhoon India I | DO | DO | DO | DO |
| 39 | Typhoon India II | DO | DO | DO | DO |
| 40 | Earthquake Turkey II | DO | DO | DO | DO |
| 41 | Full Moon Solstice | SL | SL | SL | SL |
| 42 | New Year Mean 1999-2000 | BS | SL | SL | BS |
| 43 | New Year Var 99-00 | BS | SL | SL | BS |
| 44 | New Year Hi - Lo | BS | SL | SL | BS |

**What it moves.** §9.4 and §10 decide it, with no choice left: the rubric was sharpened and the events recoded once, and κ remains below 0.6, so **§6.9.3 is demoted to exploratory**, and Outcome 9 routes per §7.7 / §10. §10 allows no second recode, so the rubric stays at `da296b45…`, and this κ is the one reported. The demotion takes effect at K by the path built for it. The battery's lock-in verdict reads the final κ from the two raters' frozen sheets and demotes §6.9.3 (`battery_lockin`, `KAPPA_FLOOR_EXACT`). §9.4's joint false-positive rate is then read over the tests still primary. The K step records the demotion in `lock_in_demotions.json`, and `gcpsig.supervised.demotion_drafts` drafts its `docs/amendments.md` entry for the owner to commit. The main set is still coded under this rubric (amendment 2026-12-07): §6.9.3 is reported as exploratory, its categories still locked, and a disagreement still reads `unclassifiable`. The sheets the lock reads must carry round 2's tuning codes, since their κ is the one §10 reads; the sheet builder is still owed (registry `s1-event-category-model-rater`).

## 2026-12-12 — §6.9.3's main-set double coding: 335 of 468 events coded alike (κ 0.560, deciding nothing); reconciled, 199 diffuse_onset, 122 scheduled_low_broadcast, 13 broadcast_synchronous and 134 unclassifiable

**Status of analysis at time of measurement:** none on the archive. Both codings read registry metadata only (rubric §2). §6.9.3 is already exploratory (2026-12-10 entry): this records the coding the exploratory test will read. κ on the main set decides nothing. §9.4's κ is the tuning set's.

**What was read.**
- **Rater B, the model:**
  - `/home/prayas/gcpsig-sealed/event_coding/rater_b_main_round1.json`, sha256 `c4858fa3657b4d548df6e77cb553ae6b4f1ae63779475aa9b7b22f6e3a8c573a`;
  - sealed in commit `01229922` (2026-12-10), and the file's hash still matches;
  - it names model `claude-opus-5-5`, stage main, round 1, and rubric `da296b45…`, which is the committed rubric's;
  - every code's rule agrees with its category (rules 1 to 4, 45, 216, 174 and 33 codes);
  - every code carries a justification;
  - it stayed unopened until rater A's main set was frozen and its hash committed (`6cf6080c`).
- **Rater A, the owner:**
  - submitted the main set on the coding page at 2026-12-12 07:04:16 UTC, under rubric `da296b45…`;
  - frozen read-only at `/home/prayas/gcpsig-sealed/event_coding/rater_a_main_round1.json`, sha256 `bf14607ccabfa39631c48e6c1469a9e4fb0a91c61a4ec3a5518b52fbbd5b42b3`;
  - the frozen file was written from the database read's own transcript record, with no code retyped;
  - the page's two tuning fields still equal the two frozen tuning files.
- **The same 468 event ids** for both raters: 45 to 513, except 508. Computed with `event_category.cohens_kappa` and `reconcile`, and `battery_run.kappa_entry`, at integration `bcab00e5`, on the pinned registry (`ee5479c1…`).

**Result.** κ = 26393/47141 = **0.560**: 335 of 468 coded alike (p_o = 0.716). Over everything both raters coded, round 2's 42 tuning events with the 468, `kappa_entry`'s `all_coded` κ is 0.555, on 510 events. §9.4's κ on the 41 tuning windows is 0.516 (2026-12-10 entry, corrected). None of these decides anything now: §6.9.3 is demoted on the tuning κ.

| A \ B | broadcast_synchronous | diffuse_onset | scheduled_low_broadcast | unclassifiable | A's total |
|---|---|---|---|---|---|
| broadcast_synchronous | 13 | 17 | 51 | 15 | 96 |
| diffuse_onset | 0 | 199 | 1 | 7 | 207 |
| scheduled_low_broadcast | 32 | 0 | 122 | 10 | 164 |
| unclassifiable | 0 | 0 | 0 | 1 | 1 |
| B's total | 45 | 216 | 174 | 33 | 468 |

Reconciled by §6.9.3's rule, a disagreement to `unclassifiable`, the 468 read **199 diffuse_onset, 122 scheduled_low_broadcast, 13 broadcast_synchronous and 134 unclassifiable**.

**What it means for the exploratory test.** `broadcast_synchronous` holds 13 events, below the 30 events a stratum must hold (`stratified.MIN_EVENTS`, §6.9.3's provisional minimum). So the category whose excess the broadcast mechanism predicts has too few events for its contrast to be read. The `diffuse_onset` and `scheduled_low_broadcast` strata clear the minimum. This is a count of codes, read on no trial value. What the exploratory run does with a stratum under the minimum is the code's, as built and tested, not decided here.

**Where the 133 disagreements sit.** Classed from B's one-line justifications and A's codes (A left no note on the main set). They are the tuning set's classes again:
1. **Rolling New Year windows, 30** (A `scheduled_low_broadcast`, B `broadcast_synchronous`). Every New Year window in the main set, 30 of them. B cites rule 1's rolling-observance clause, as it did at tuning. Two more events split the same way: Live Earth (244) and the 2011 royal wedding (376).
2. **A scheduled event with a live audience mainly in one country, or no single mass-broadcast moment, 51** (A `broadcast_synchronous`, B `scheduled_low_broadcast`). Examples: elections, inaugurations, national funerals; organised meditations and observances; multi-day visits. B read each as failing rule 1(b)'s global audience, or rule 1's single broadcast moment.
3. **Unscheduled news, 17** (A `broadcast_synchronous`, B `diffuse_onset`). Deaths, falls of governments and surprise announcements, which B read as news spreading over hours with no scheduled moment.
4. **B unclassifiable, 32** where A chose a category (15 BS, 10 SL, 7 DO). In 8, B found no world event matching the title (for example 66, 83, 199, 224, 355, 386). In the rest, B judged the window to bracket no identifiable moment, or to sit between rules.
5. **One other** (342, the 2010 Oval Office address ending the Iraq combat mission): A `diffuse_onset`, B `scheduled_low_broadcast`.

Both raters coded #185 (International Day of Peace with a hurricane in Haiti) `unclassifiable`.

**Event 471 ("Portal Activation", 2013-11-23).** B's run disclosed one search result showing a GCP statistic for this event (`docs/auxiliary/event_category_model_rater.md`, the main-set run). Both raters coded it `scheduled_low_broadcast`, so it enters that stratum by agreement. A coded it on the page before B's file was opened, and B's code cannot have reached A. **Decided by the owner on 2026-12-12: the disclosure is the whole treatment, and 471 keeps the category both raters chose.** The alternative, forcing it to `unclassifiable`, was not taken. The battery checks that the locked coding equals the two sheets reconciled (`battery_run.coding_failure`), so that would have needed an amendment and a code change.

## 2026-12-08 — The central battery's network stratum against Test A's statistic: bit-identical on one machine; across OpenBLAS kernels and thread counts at most 2.2 ε of the estimator's terms, which sets the tie's tolerance at 1e-12 of them

**Status of analysis at time of measurement:** none on the archive. Every window is synthetic.

**Why it was measured.** Round 8's reuse lens (R4) found that the battery rebuilds Test A's central contrast with its own window builder (`battery_run.headline_events`), and nothing tied the rebuild to the contrast Test A read. The fix holds the central battery's `network_mmd2` to the Phase-3 record's `test_a_decision.statistic` before the record is written (`battery_run.network_tie_failure`, called from `scripts/study1_battery_run.py`). The brief asked for the tie to be measured on the production engine before its tolerance was set.

**What was run.** A scratch pytest harness, not committed, at the branch `s1-r8-fixes` working tree on 2026-12-08, on Vanda.
- **The world** (job 1716898): the battery driver's own end-to-end world (`tests/alternatives/test_battery_run_driver.py`, 14 main-set events, c = 0.5). Phase 3's statistic is computed by `phase3.run.run_test_a_grid`'s path (`run_test_a_on_features` on `contrast_features(...).at_depth(5)`), and the battery's is the `network_mmd2` of the record the driver wrote.
- **The main set's size** (same job): 465 events, 10 baselines each, 60 eggs. Each window is seeded by its start's timestamp: trial sums are Binomial(200, 0.5), and 2% of seconds are invalid. T = 900, τ_s = 3, depth 5, feature dimension 1,364. Phase 3's side is as above. The battery's side is `battery_eval.add_event` plus `stratified.stratum_mmd2` on the network stratum. It was run at c ∈ {0.5, 1.0, 2.0}.
- **The kernels** (job 1719549): the same φ-weighted rows of the 465-event set, through `linear_mmd_squared`, in subprocesses. They ran under each OpenBLAS core type (the node's default, Haswell, SkylakeX, Sandybridge, Nehalem, Prescott) at 1, 4 and 8 threads, at every c of the locked grid. The spread is read in the tie's unit, `stratified.stratum_term_scale`: the larger arm's mean squared norm, which bounds each of the estimator's three terms. Job 1719527 ran the same at c = 0.5 and 2.0, at 1 and 8 threads, in units of the Gram matrices' mean absolute entry.

**Result.**
- **One process: bit-identical.** The world's statistic and record were both −0.0017002902513407747. At the main set's size they were −0.006901487231658621 at c = 1.0, 6.850426405691223e-05 at c = 0.5, and −6.946359139561537 at c = 2.0. Each difference was 0.0.
- **Across kernels and thread counts:**

| c | terms' scale S | distinct values | spread | spread / (ε S) | ULPs of the value |
|---|---|---|---|---|---|
| 0.25 | 0.187 | 2 | 5.6e-17 | 1.34 | 32,768 |
| 0.5 | 1.83 | 3 | 8.9e-16 | 2.19 | 65,536 |
| 1.0 | 105.5 | 1 | 0 | 0 | 0 |
| 1.5 | 3,082 | 2 | 9.1e-13 | 1.33 | 16,384 |
| 2.0 | 42,194 | 1 | 0 | 0 | 0 |
| 3.0 | 1,984,866 | 1 | 0 | 0 | 0 |

  The node's default kernel alone gave one value at 1 thread and another at 4 and 8.

**What it establishes.**
- **Exact equality is the wrong tie.** The two computations are one computation, but a Phase-3 run and a battery run at different thread counts, or on different CPUs, differ by up to 2.2 ε of the terms' scale. At c = 0.5 that is 65,536 ULPs of a value that cancels to 6.9e-5. A ULP count on the value would have to grow with the cancellation.
- **The tolerance is 1e-12 of the terms' scale** (`battery_run.NETWORK_TIE_RTOL`).
  - It is about 2,000 times the widest spread measured.
  - It sits above the a-priori bound for the arithmetic. One 1,364-term inner product rounds within about 1.5e-13 of the product of its rows' norms, and the estimator's term weights sum to 4.
  - A contrast built another way moves the statistic far more. The reuse lens's measurement found one more excluded egg moved it by 5.5% of its value: 0.0025453 against 0.0024050, on eight events with three baselines each.

**What it does not establish.**
- **Real archive windows.** The features here are synthetic, so the spread on real windows is unmeasured. The bound is in the terms' scale, which real features carry with them.
- **Features computed on another machine.** Phase 3 and the battery read their windows on their own machines. Rows that differ in their last bits would add a spread of the same order, unmeasured here.
- **A divergence too small to see.** A divergence that moves the statistic by less than 1e-12 of the scale would pass the tie. Nothing here argues that one exists.

## 2026-12-09 — §9.4's battery harnesses under the owner's option 1 and [D-4]: the recorded runs reproduce bit for bit wherever neither change bites, each main-set event's pool holds 1,708 to 1,845 disjoint windows, the gating background adds about 7% to a central replicate, and under matching the outage arm keeps a full ten baselines for 86% of events at 0.05 and 1% at 0.20

**Status of analysis at time of measurement:** none on the archive. Every trial is drawn. The pools read the pinned registry snapshot (`data/registry/pred_formal_2026-09-26.html`, sha256 `ee5479c1b987e26d…`): event dates and times, no trial value.

**Why it was measured.** The owner decided two things on 2026-12-09 for §9.4's calibration harnesses (`scripts/study1_battery_calibration.py`, `scripts/study1_period_battery_calibration.py`):
- **Option 1.** Every window carries a background of missingness, events and baselines alike, and the central harness matches each event's baselines by §4.5.
- **Amendment draft [D-4].** Every window and tile is admitted as the archive run admits it, through production's predicates (`docs/drafts/amendments_2026-12-09_D.md`, branch `s1-amend-drafts-final`).

The owner fixed the gating background at (b_cell, b_outage) = (0.01, 0.01) for the whole lock-in run, both readings, as a plan parameter with no default in code. The build brief asked for five things: byte-identity at (0, 0) through the steps the lock-in run calls; the pool derived from production's matcher; [D-4]'s [V] measurement reproduced through the built admission; the change priced against the lock-in run's price; and b3's share exposed (the share of events that keep a full ten matched baselines, per replicate and per magnitude, with no top hard-coded).

**What was run.** Scratch scripts, not committed, on the working tree of branch `s1-d23-background` (cut from `0fe13c8d`), on the i7-9750H workstation, one BLAS thread, processor time.
- **The old harnesses** are `0fe13c8d`'s two files, loaded beside the new ones (sha256 `059441fe…` and `d8efb891…`).
- **The plan** is the recorded `results/study1_battery_calibration_2026-11-20/plan.json`. Its main geometries hold 468 events. The registry plan now reads #116 through #115, so 467 events hold a pool. In every matched run the event without a pool is left out, on both sides.
- **The pools.** `candidate_pools` reads every planned 900-second window of the main and tuning sets. It takes §4.5's candidate starts by criteria 1, 2 and 4 on the event's own §4.3 set (`matching.candidate_starts`), keeps those free of every registered window (`matching.registered_occupancy`), and counts the most that do not overlap (`matching.capacity`).
- **Central identity.** The `main_thinned` geometry, its first 12 events, 2 replicates, every cell through `run_block`, old against new.
  - First under the design model: a plan stating no background and no pool.
  - Then matched at background (0, 0).
  - Sized magnitudes are the 2026-11-21 run's. Both arms ran at 0.95, the range top where that run read them, and again at a small magnitude: 0.05 for the per-cell arm, 0.01 for the outage arm.
- **Period identity.** The same geometry's first 6 events, 3 tiles each, 2 replicates. `run_shared` ran with both arms at 0.95, then both at 0.20; `run_missing` ran for each of the six missing-data nulls.
- **The smokes at (0.01, 0.01).**
  - Central: 12 events, 2 replicates, every cell through `run_block`, each event with its real pool.
  - Period: `run_shared` and every `run_missing`, as above.
- **[V].** [D-4]'s probe ran through the period harness's built admission (`kept_block`, which calls `period_rule.kept_positions`). It reads one 65-egg event, 20 tiles a row, at seeds `SeedSequence([7, rep])`, as round 9's `p2_nullbar.py` drew them.
- **The price.**
  - Central: one whole `main_thinned` replicate (467 events, 65-egg rosters) through `run_block`, the null cell at (0, 0) and at (0.01, 0.01) in one process.
  - The draw alone (`simulate` with no view): old, design, matched (0, 0) and matched (0.01, 0.01), interleaved in one process, for the null, `family:Orion` and two missing-data nulls.
  - Period: `run_shared` and one `run_missing`, old against new at (0, 0) and at (0.01, 0.01), interleaved, with the order rotated each replicate.
- **The mutants.** Five, each made at its call site in a scratch copy of the tree and run against `tests/alternatives/test_battery_calibration_background.py`, with the unmutated file run before and after.

**Result.**

*The pools,* derived in 21 s.

| set | events | disjoint windows free of occupancy: min / p5 / median / p95 / max | median without occupancy | median candidate starts |
|---|---|---|---|---|
| main | 467 | 1,708 / 1,737 / 1,787 / 1,830 / 1,845 | 1,872 | 24,028 |
| tuning | 41 | 72 / 72 / 180 / 225 / 231 | 189 | 2,420 |

*Central identity: design model.* Every row is bit-identical, every key, in the null, `family:Orion`, `population`, `category:diffuse_onset`, the outage arm at 0.95 (events dropped 4 and 2 on both sides), both arms at their small magnitudes, and the five missing-data nulls read. The one exception is the per-cell arm at 0.95. There the new harness drops all 12 events of each replicate (15 keys differ), because each event window is over §4.2's bar. This is [D-4]'s intent.

*Central identity: matched at (0, 0).* Rows gain three keys: `background`, `candidate_pools_sha256` and `windows`.
- **Bit-identical on every old key** in the null, `family:Orion`, `population`, `category:diffuse_onset`, `missing_null_cell~r0.01`, `missing_null_cell~r0.2`, `missing_null_outage~r0.01`, and both arms at their small magnitudes. Every candidate was accepted: 120 read for 12 events, none refused. So the ten baselines are the design run's ten, draw for draw.
- **Different, as matching makes them.**
  - The per-cell arm at 0.95: all 12 events are over the bar, as above.
  - The outage arm at 0.95: all 12 events are out, 4 and 2 over the bar (every egg silent) and the rest unmatched. 14,272 candidates were read in replicate 0, every one refused on criterion 3.
  - `missing_null_outage` at 0.05 and 0.20: 8 keys differ, and every event still keeps a full ten. Criterion 3 refused 25 and 29 candidates of 145 and 149 read at 0.05, and 141 and 118 of 261 and 238 at 0.20. The null's arm masks events and candidates independently, so a candidate whose silent count is more than two from its event's is refused, and a different ten is read.

*Period identity.* The design (no background) was compared with the old harness, with `positions_left_out` set aside, since only a background design writes it.
- **`run_shared` with both arms at 0.95:** 7 of 8 cells bit-identical. The per-cell arm differs: 0 blocks against 6, since every tile is over the bar.
- **`run_shared` with both arms at 0.20:** 8 of 8 bit-identical.
- **`run_missing`, all six nulls:** bit-identical in both replicates.

*A replicate §6.9.4 cannot read (corrected the same day).* The per-cell arm at 0.95 leaves no block, and the central arm can leave fewer than two windows a side. §6.9.4 cannot be computed on such a set: production's tests refuse it (`period_battery.run_period_timing_test` below two blocks, `timing_archive.run_timing_archive_test` below two windows a side). In the run measured above, the period harness read such a set as not supported at p = 1, through a change to `battery_eval.evaluate_period`. The coordinator ruled that reading wrong, because §7.7's attribution counts "not supported" as quiet, so a rule could fire on a test that never ran. The change to production was reverted, and production still raises. Each harness now records such a replicate as unread (`timing_unread`). Every verdict the replicate's §6.9.4 feeds reads `unread`, and the attribution names nothing. A power replicate so marked counts as no detection. A null replicate so marked counts as no false positive, both in the harnesses' compositions and in the lock-in's `asserted`. Each composition counts the marked replicates. Only the arms at 0.95 drew such a set here: the per-cell arm in both readings, and the central outage arm under matching. Their counts of events and blocks do not change. The count of differing keys above (15 for the central per-cell arm) was read before this correction. The marked record carries one key more, and its §6.9.4 fields read unread.

*[V] reproduced.* The probe through `kept_block` keeps exactly what [D-4] recorded.

| arm, rate | the old accumulator's rule keeps | the built admission keeps |
|---|---|---|
| per-cell, 0.20 | 1.00 | 1.00 |
| per-cell, 0.30 | 1.00 | 0.55 (9 of 20 out) |
| per-cell, 0.35 | 1.00 | 0.00 |
| per-cell, 0.95 | 1.00 | 0.00 |
| outage, 0.20 / 0.30 / 0.35 | 1.00 | 1.00 |
| outage, 0.95 | 0.95 | 0.95 (1 of 20 out) |

*The smokes at (0.01, 0.01).*
- **Central.** Every cell ran and every event kept a full ten in both replicates.
  - Criterion 3 refused a few candidates: 21 and 2 in the null, 12 and 0 in `missing_null_outage~r0.01`, 148 and 125 in `missing_null_outage~r0.2`.
  - §6.9.4 ran in the null and the missing-data nulls, and read not supported in every one of them but one replicate of `missing_null_cell~r0.2` (p = 0.047).
  - The arms at 0.05 per-cell and 0.02 outage read consistent in both replicates.
- **Period.** Every cell ran and kept 6 blocks, with no position left out. The null's §6.9.4 read not supported at p = 0.55 and 0.25.
- **The whole null replicate.** The null at (0.01, 0.01) through `run_block` read §6.9.4 not supported at p = 0.833. Criterion 3 refused 308 candidates, the rest of 4,978 read were accepted, and all 467 events kept a full ten.

*The price.*
- **Central draw** (seconds, 467 events, replicates 0 and 1):

| cell | old | design | matched (0, 0) | matched (0.01, 0.01) | candidates read at (0.01, 0.01) |
|---|---|---|---|---|---|
| null | 37.2, 35.4 | 39.1, 36.1 | 44.8, 35.8 | 51.4, 45.3 | 4,978, 4,887 |
| `family:Orion` | 46.4, 35.8 | 45.3, 34.5 | 46.5, 36.8 | 59.4, 42.7 | 6,848, 5,228 |

  The background adds about 7 to 13 s to a draw. Matching reads each candidate's cells and predicates, and the design reads 4,670 windows. In `family:Orion`'s replicate 0, 466 of the 467 events kept a full ten. The same script's rows for two missing-data nulls were drawn at rate 0, not the cells' rates, and are not used.
- **Whole central null replicate:** 607.7 s matched at (0, 0) and 642.1 s at (0.01, 0.01). The difference is the background's refused candidates and §6.9.4 now running in the null; until now its artefact-free short cut skipped it there. Against the old harness's replicate (about 600 to 608 s: the same session's 607.7 s, less the 0 to 7.6 s matching cost at (0, 0) in the draw table), the change is about **+6 to +7%** a central replicate.
- **Period:** no overhead resolvable. Over three replicates (6 events, 3 tiles each), `run_shared` took 120.2 s old, 114.7 s new at (0, 0) and 106.9 s new at (0.01, 0.01), and `run_missing` (`missing_null_cell~r0.05`) took 40.0, 39.0 and 38.9 s. A tile's admission reads its cells as the central harness reads a window's, at most about 1.6 ms (the central draw's overhead at (0, 0), which two replicates do not resolve from zero), against about 16 ms a tile feature (`scripts/hpc/lockin/study1_period_reading.pbs`). §6.9.4 already ran in every period cell, so the background adds no test.
- **Against the lock-in run's price** (`scripts/hpc/lockin/study1_battery_lockin.pbs`: central 1,000 to 2,000 core-hours; period power about 1,300, nulls' first stage about 2,400, with every period null at 2,000 about 15,000 to 20,000 in all): the central reading's share is **about +70 to +140 core-hours**, and the period reading's is within the noise of a few percent of its runs. The run stays at about 15,000 to 20,000 core-hours, about 1% more. The outage arm's sizing under the current range is the exception, below.

*The outage arm under matching* (b3).
- **At 0.20** (whole `main_thinned` replicate, the arm's events at the gating background): 4 of 467 events kept a full ten, 446 were dropped, and 830,257 candidates were read, 830,144 of them refused on criterion 3. That cost 898 s for the draw and §6.9.4 alone, about 1.0 ms a candidate. At 0.20 an event's window has about 13 of 65 eggs silent. Its candidates carry the background alone, about 0.65 silent, and criterion 3 accepts only those within 2 active eggs.
- **The share across magnitudes** (`matching_shares`, replicate 0, 467 events, at (0.01, 0.01), draw only):

  | outage arm | events keeping a full ten | short | unmatched | candidates read | refused on criterion 3 | draw, s |
  |---|---|---|---|---|---|---|
  | 0.00025 | 467 (1.000) | 0 | 0 | 4,910 | 240 | 39.5 |
  | 0.005 | 467 (1.000) | 0 | 0 | 5,306 | 636 | 41.2 |
  | 0.01 | 466 (0.998) | 1 | 0 | 9,528 | 4,864 | 45.4 |
  | 0.02 | 460 (0.985) | 6 | 1 | 24,662 | 20,022 | 55.6 |
  | 0.03 | 448 (0.959) | 16 | 3 | 55,136 | 50,585 | 66.7 |
  | 0.05 | 400 (0.857) | 45 | 22 | 171,296 | 167,099 | 156.9 |
  | 0.20 | 4 (0.009) | 17 | 446 | 830,257 | 830,144 | 898 (with §6.9.4) |

  No candidate was refused on any other rule. The share falls as the arm's silent count moves away from the background's: about 0.65 of 65 eggs silent at (0.01, 0.01), against 3.25 more at 0.05. These are one replicate each; the lock-in run reads them on its own replicates.

*The mutants.* Each was killed by a failed assertion (pytest exit 1). The unmutated file passed 44 of 44 before and after.

| mutant | killed by |
|---|---|
| the background dropped from the baselines' candidates only | `TestTheBackgroundReachesEveryWindow` (null cell: 0 baselines with missing cells, against 6) |
| the missing-data nulls drawn by the design path, unmatched | `test_a_missing_data_null_s_baselines_are_matched_against_its_events` |
| criterion 3's `<=` read `<` (`matching.active_eggs_match`) | `test_criterion_3_refuses_three_eggs_apart_and_takes_two` |
| criterion 5's `<=` read `<` at the harness's call site | `test_criterion_5_takes_a_coverage_exactly_a_tenth_apart_and_refuses_one_cell_more` |
| [D-4]'s bar skipped for the event window | `test_an_event_window_over_the_bar_leaves_before_it_is_matched` |

The unread reading's call-site mutants were run the same day, after the correction above, by the same rule: an unmutated control passed before and after (4, 3 and 3 deciding tests in the three files).

| mutant | killed by |
|---|---|
| the period harness gives the battery every set (its unread branch removed) | `test_the_per_cell_arm_over_the_bar_leaves_every_block` and `test_a_cell_of_unread_replicates_reads_no_power_and_says_how_many` (production raises) |
| the central record not marked unread | `test_an_event_set_the_bar_empties_is_recorded_unread_through_run_block` and `test_one_event_left_is_unread_where_production_would_refuse_it` |
| the central harness reads §6.9.4 on any set (`unread = False`) | the same two |
| the threshold moved from two windows to three | `test_the_threshold_is_where_production_s_test_refuses` and `test_the_threshold_is_where_the_battery_s_period_test_refuses` |
| the lock-in's `asserted` reads an unread row's verdicts | `test_it_names_no_mechanism_where_the_same_row_unmarked_would` and `test_a_null_counts_it_and_reads_it_as_no_false_positive` |

**What it establishes.**
- **The recorded runs reproduce.** Every run recorded under the old harnesses reproduces bit for bit under the design model, except where [D-4]'s bar bites: the per-cell arm above 0.30. Under matching at (0, 0) the same holds wherever no candidate is refused.
- **The pool refuses no event the archive would match.** No main-set event's pool falls below 1,708 disjoint windows. At the gating background the null and `family:Orion` read 4,978 and 6,848 candidates for 4,670 baselines.
- **The gating background costs about 7% of a central replicate.** Most of that is §6.9.4 now running where the artefact-free short cut skipped it, which is what the background is for.
- **Under matching, the outage arm's readable range is far below its search range.** The share keeping a full ten is 1.000 up to an arm of 0.005, 0.959 at 0.03, 0.857 at 0.05 and 0.009 at 0.20. Its sizing search under the current `MAGNITUDE_RANGE` (guess 0.05, top 0.95) starts where 14% of events are already short or unmatched, and doubles into magnitudes where nearly every event walks its whole pool, about 900 s a replicate. Six readings at 100 replicates (0.05 doubled to 0.95), then power at the top at 400, would cost up to about 250 core-hours, and the arm would read no power at the top: every event out, §6.9.4 cannot reject. [D-5]'s central range, (0, 0.00025], stays far below where criterion 3 bites. The b3 share is recorded so that the outage arm's top can be re-derived at the gating background.

**What it does not establish.**
- **The battery's power and false-positive rates under the gating background.** Only the lock-in run measures those. Every rate recorded before this entry was measured with no background and unmatched baselines.
- **Whether the archive's own gaps resemble (0.01, 0.01).** The archive is not read before lock, and the owner fixed the value.
- **Criterion 6 and the sub-path rule refusing a candidate in these runs.** Both were exercised by tests, not by these runs: no candidate in them was refused on either.

## 2026-12-09 (second entry) — The period battery's network stratum against Test A's period statistic: within 0.9 ε of the terms on one machine and 3.6 ε across OpenBLAS kernels and thread counts, so the central tie's tolerance, 1e-12 of the terms, holds it with a margin of about 1,270

**Status of analysis at time of measurement:** none on the archive. Every window is synthetic.

**Why it was measured.** Round 9's behaviour lens found that the driver ties the battery's network stratum to the Phase-3 record's statistic only where the central rule carries (`battery_run.network_tie_failure`, 2026-12-08 above). Where the period rule carries, §6.9.1 and §6.9.3 stratify its carrying half (§6.9, amendment 2026-11-26, second entry), and the battery reads that half's tiles itself (`battery_run.period_accumulator`). Nothing compared the battery's statistic with Test A's. The fix holds the period battery's `network_keep`, its carrying-half statistic, to the Phase-3 record's `test_a_decision.statistic` before the record is written (`battery_run.period_network_tie_failure`, called from `scripts/study1_battery_run.py`). Its unit is `period_battery.period_term_scale`: the larger arm's tile-weighted mean squared norm on the half's coordinates, which bounds each term of the half's statistic up to the unbiased correction's factor of at most 2. The two computations do not sum alike. Phase 3 adds a schedule's tiles one by one and takes each group's squared norm by a dot product (`phase3.period._schedule_sums`). The accumulator stacks the tiles, sums them with NumPy and takes the squares by `einsum` (`PeriodAccumulator._sums`). So, unlike the central tie, bit-identity on one machine was not expected. The tolerance had to be measured before it was reused.

**What was run.** A scratch pytest harness, not committed, at the branch `s1-r9-fixes` working tree on 2026-12-09, on Vanda (job 1730183, node CN-014, Intel Xeon Platinum 8452Y). A first submission of the same harness (job 1730161) passed, but its printed output was lost to the gate's worker capture. It was re-run to report through its failure message.
- **The world:** 466 blocks, each holding 1 to 99 kept tiles (uniform), with six schedules a block. Each tile's feature is one of a pool of 400 real `paths.features.window_feature` rows: τ_s = 3, depth 5, dimension 1,364, on synthetic 900-second windows of 60 eggs, Binomial(200, 0.5) trial sums, 2% of seconds invalid. The rows were assigned by a seeded draw. The same rows reach both sides, so the measurement is of the arithmetic, not of the window reading.
- **Phase 3's side:** `phase3.period._block`, its `_tile_feature` stood in by the pool, then `BlockSums.at_c` and `period_rule.run_period_test`'s observed statistic on each half.
- **The battery's side:** `PeriodAccumulator.add_block`, then `network(c)` and `period_stratum_statistic` on each half.
- **The kernels:** each in a subprocess, under each OpenBLAS core type (the node's default, Haswell, SkylakeX, Sandybridge, Nehalem, Prescott) at 1, 4 and 8 threads. Both halves, at every c of the locked grid.
- **Contrasts built another way**, on the node's default kernel:
  - one position dropped from one block of the 466;
  - one egg more excluded from every tile (the pool recomputed on 59 eggs);
  - the other half's statistic.
  Each move is in the same unit.

**Result.** For each c and half: the 36 values are the two sides' at 18 kernel and thread settings. The one-process column is the default kernel at 1 thread.

| c | half | terms' scale S | value | distinct of 36 | spread / (ε S) | one process / (ε S) |
|---|---|---|---|---|---|---|
| 0.25 | keep | 0.1865 | 6.366e-09 | 8 | 0.733 | 0.0211 |
| 0.25 | flip | 0.001353 | 1.663e-08 | 7 | 0.0017 | 7.71e-05 |
| 0.5 | keep | 1.827 | 4.809e-08 | 8 | 1.49 | 0.154 |
| 0.5 | flip | 0.01761 | 2.25e-08 | 8 | 0.00325 | 0.00141 |
| 1.0 | keep | 102.4 | −1.666e-05 | 7 | 1.87 | 0.469 |
| 1.0 | flip | 4.376 | 0.0001558 | 7 | 0.00759 | 0.00689 |
| 1.5 | keep | 2,889 | −0.000568 | 6 | 2.26 | 0 |
| 1.5 | flip | 219.8 | 0.009801 | 8 | 0.00476 | 0.000213 |
| 2.0 | keep | 38,670 | −0.007137 | 8 | 2.56 | 0.874 |
| 2.0 | flip | 3,777 | 0.1774 | 6 | 0.00854 | 0.00841 |
| 3.0 | keep | 1,777,000 | −0.2847 | 7 | 3.55 | 0.00691 |
| 3.0 | flip | 213,900 | 10.33 | 4 | 0.00483 | 3.74e-05 |

- **One process:** within 0.874 ε S, not bit-identical, as the summation orders predicted. The largest per-setting difference between the two sides was 2.07 ε S (Sandybridge).
- **Across kernels and thread counts:** at most 3.55 ε S, at c = 3.0 on the sign-keeping half.
- **Contrasts built another way:**
  - Dropping one position moved the statistic by at least 3.3e-10 S (c = 0.25, keep) and at most 2.1e-6 S.
  - Excluding one egg more moved it by at least 1.5e-8 S.
  - The other half's statistic differed by at least 1.4e-8 S.
- **The driver's world** (14 events, c = 0.5, the sign-flipping half; `tests/alternatives/test_battery_run_driver.py`): a period record stating Phase 3's statistic on the world's blocks is written, and one stating the planted 2.5e-6 is refused with nothing written.

**What it establishes.**
- **The central tie's tolerance serves the period tie.** 1e-12 S is 4,504 ε S: about 1,270 times the widest spread measured.
- **It still separates a different contrast.** The smallest move from a contrast built another way, one position of one block in 466, is 330 times the tolerance. The others are over 10,000 times it.
- **The scale is the right unit, as it was for the central tie.** The value cancels to as little as 3e-8 of S (c = 0.25, keep). A tolerance read on the value would have to grow with that cancellation.

**What it does not establish.**
- **The window reading.** The pool hands both sides the same rows. That the battery reads the tiles Phase 3 read, with the same eggs, arm and sub-path rule, is held only on the driver's pseudo-archive world: the written record passes the tie there.
- **Real archive windows.** The features are synthetic, as in the central entry (2026-12-08). The bound is in the terms' scale, which real features carry with them.
- **Features computed on another machine.** As in the central entry (2026-12-08), this is unmeasured.
- **A divergence too small to see.** A divergence that moves the statistic by less than 1e-12 S would pass the tie. Nothing here argues that one exists. The smallest real one built here moved it 330 times further.

## 2026-12-11 — §9.4's period reading: §6.9.4's per-cell arm at its range top, 0.30, under the battery's 1% cell background keeps 0.3% of tiles at most and 1 block of 60; at (0.30 − 0.01)/0.99 about half again

**Why it was measured.** The delta round's behaviour lens on the battery's half (finding I1, 2026-12-11) asked whether the period per-cell arm's top, 0.30, still reads where amendment 2026-12-09 (fifth entry) placed it once the tenth entry's background is drawn on every tile. The fifth entry placed it at "the largest per-cell rate the bar admits", where "the archive run keeps about half its tiles".

**Setting.**
- **Code:** S0 = `63929742`. The probe draws tiles with the harness's own `tile_window` (`scripts/study1_period_battery_calibration.py`) and admits them with production's `period_rule.tile_passes` and `period_rule.kept_positions` (τ = 3), as `kept_block` does.
- **Rosters:** 37, 50 and 65 eggs, all of family "other".
- **Backgrounds:** none, the design runs', and (b_cell, b_outage) = (0.01, 0.01), the lock-in run's (amendment 2026-12-09, tenth entry).
- **Seeds:** fixed in the probe before any replicate (amendment 2026-10-08). Single tiles use `SeedSequence([20261211, n_eggs, i])`, i < 300. Blocks use the harness's own `_seed(7, 0, k, i, 0)` for the event tile and `_seed(SHADOW_SLOT, 0, k, i, j)` for the five shadows.
- **Blocks:** 60 blocks of 43 tiles, about the 17,958 tiles over 414 events of the registry geometry. Rosters run from 37 to 65 eggs across the blocks.
- **Where it ran:** the laptop, on the orchestrator's re-run of the lens's probes. Its numbers equal the lens's to the digit.

**Result 1, single tiles passing §4.2's bar and the sub-path rule (of 300):**

| background, arm | 37 eggs | 50 eggs | 65 eggs |
|---|---|---|---|
| none, 0.30 | 160 (0.533) | 149 (0.497) | 159 (0.530) |
| 1%, 0.30 | 1 (0.003) | 0 | 0 |
| 1%, 0.2929 = (0.30 − 0.01)/0.99 | 168 (0.560) | 152 (0.507) | 164 (0.547) |

**Result 2, blocks (60 blocks of 43 tiles, arm at 0.30):**

| background | blocks keeping a position | positions kept |
|---|---|---|
| none | 60 of 60 | 1,318 of 2,580 (0.511) |
| 1% | 1 of 60 | 1 of 2,580 (0.0004) |

**Exact check.** Under the 1% background a tile's cell is null with probability q = 1 − (1 − 0.30)(0.99) = 0.307. A tile of n eggs passes the bar with P[Bin(900·n′, q) ≤ 0.30·900·n′], where n′ ≈ 0.99n eggs are active. That is 2.8 × 10⁻³ at 37 eggs, 6.4 × 10⁻⁴ at 50 and 1.3 × 10⁻⁴ at 65. A block of 43 tiles keeps any position with probability 0.11, 0.027 and 0.0057.

**Reading.**
- The bar is an absolute share of a tile's cells, and the arm now composes with the background. The largest arm rate the bar admits is therefore (0.30 − b_cell)/(1 − b_cell), not 0.30.
- At that rate about half the tiles pass again, as the fifth entry intended.
- The arm is unreachable within its range (2026-11-27), so §9.4 measures its power at the top. At 0.30 that measurement would read on a few hundredths of a percent of positions.

**Caveats.**
- The rosters are uniform: every egg is family "other" and no egg is silent beyond the background's outage draw. The registry geometry's rosters differ, and the bar reads cells, not eggs, so the shares move little.
- Whether the arm's power at 0.30 would fall below 80% was not measured.
- The central reading's top (0.08) is not exercised here. Criterion 5 reads a difference between event and baseline, and the background sits in both.

**What it decided.** The owner re-cut the period top to 0.29/0.99 (amendment 2026-12-11, second entry), for which this entry is the basis.

**The probes** (run from a checkout at S0, with its `scripts/` on `sys.path` and `PYTHONPATH=<checkout>/src:<checkout>`):

```python
"""Probe: the period reading's per-cell arm at its range top (0.30) under the lock's 1% background.

PREDICTION (written before running):
  no background, arm 0.30      -> P(tile passes) ~ 0.45-0.55 at 37/50/65 eggs (amendment 5th: "about 0.55")
  background (0.01, 0.01), 0.30 -> P(tile passes) < 0.01 at every roster
  background, arm 0.2929        -> P(tile passes) ~ 0.5   ((0.30-0.01)/0.99, the most the bar admits)
"""
import sys, datetime as dt
R = "<checkout>"
sys.path.insert(0, R + "/scripts")
import numpy as np
import study1_battery_calibration as cal
import study1_period_battery_calibration as period
from gcpsig.supervised import period_rule as pr

print("GRID_RANGE missing_cell:", period.GRID_RANGE["missing_cell"])
N = 300
cell = cal.Cell("missing_cell")
for n_eggs in (37, 50, 65):
    spec = cal.EventSpec(event_id=1, t_start=dt.datetime(2005, 1, 1, tzinfo=dt.timezone.utc),
                         eggs=tuple(range(1, n_eggs + 1)), families=("other",) * n_eggs,
                         units=(None,) * n_eggs, category="x")
    x100 = [0.0] * n_eggs
    for label, bg, m in (("none", cal.NO_BACKGROUND, 0.30),
                         ("lock 1%", cal.Background(0.01, 0.01), 0.30),
                         ("lock 1%", cal.Background(0.01, 0.01), 0.2929)):
        passes = 0
        for i in range(N):
            seq = np.random.SeedSequence([20261211, n_eggs, i])
            w = period.tile_window(spec, cell, m, x100, seq, background=bg)
            passes += pr.tile_passes(cal.window_cells(w), tau=period.TAU)
        print(f"eggs={n_eggs:2d} background={label:7s} arm={m:.4f}: tiles passing §4.2+subpath {passes}/{N} = {passes/N:.3f}")
```

```python
"""Probe 2: blocks the archive admission keeps for the period per-cell power cell at its range top.

Mirrors run_shared's loop for the one cell (event tile: missing_cell at m; five shadows: null),
each tile with the design's background, positions kept by production's pr.kept_positions.
PREDICTION (before running): background None -> every block kept, ~50% of positions;
lock background (0.01, 0.01) -> under 5% of blocks keep any position, under 0.5% of positions.
"""
import sys, datetime as dt
R = "<checkout>"
sys.path.insert(0, R + "/scripts")
import numpy as np
from scipy.stats import binom
import study1_battery_calibration as cal
import study1_period_battery_calibration as period
from gcpsig.supervised import period_rule as pr

N_EVENTS, TILES = 60, 43          # 17,958 tiles / 414 events ~ 43 a block on the registry geometry
cell, null = cal.Cell("missing_cell"), cal.Cell("null")
m = period.GRID_RANGE["missing_cell"][1]
for label, bg in (("none (design runs)", cal.NO_BACKGROUND), ("lock 1% (tenth entry)", cal.Background(0.01, 0.01))):
    blocks = positions = 0
    for k in range(N_EVENTS):
        n_eggs = 37 + (k * 28) // (N_EVENTS - 1)          # 37 .. 65, the main-set rosters' span
        spec = cal.EventSpec(1000 + k, dt.datetime(2005, 1, 1, tzinfo=dt.timezone.utc),
                             tuple(range(1, n_eggs + 1)), ("other",) * n_eggs, (None,) * n_eggs, "x")
        x = [0.0] * n_eggs
        sched = [[None] * TILES for _ in range(6)]
        for i in range(TILES):
            w = period.tile_window(spec, cell, m, x, period._seed(7, 0, k, i, 0), background=bg)
            sched[0][i] = cal.window_cells(w)
            for j in range(1, 6):
                s = period.tile_window(spec, null, 0.0, x, period._seed(period.SHADOW_SLOT, 0, k, i, j), background=bg)
                sched[j][i] = cal.window_cells(s)
        keep = pr.kept_positions(sched, tau=period.TAU)
        positions += int(keep.sum()); blocks += bool(keep.any())
    print(f"background {label:22s} arm {m}: blocks keeping a position {blocks}/{N_EVENTS}; positions kept {positions}/{N_EVENTS*TILES} = {positions/(N_EVENTS*TILES):.4f}")

# exact: P(tile passes the bar) under the lock background, by roster (outage bg thins active eggs ~1%)
q = 1 - (1 - m) * (1 - 0.01)
for n in (37, 50, 65):
    cells = 900 * round(n * 0.99)
    p = binom.cdf(int(0.30 * cells), cells, q)
    print(f"exact: {n} eggs, cell rate {q:.4f}: P(tile passes) = {p:.2e}; P(block of {TILES} keeps any) = {1-(1-p)**TILES:.4f}")
```

## 2026-12-19 — §6.9.9's validation at lock-in: Phase 5's central reading crosses 0.80 at 8.836 × ρ_w, where the magnitude tier fires on 0.3775 of instrumental sets, below 0.80; §10 demotes §6.9.9 to exploratory

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic sets only: no archive file is read.

**Why.** §6.9.9's power validation (§6.9.9, "The validation") is a lock-in step. §9.4's battery lock reads its verdict, and the lock-in gate reads it at K. This is its registered run, on the battery lock's own central plan.

**What ran.**
- **Code.** The clone `~/gcpsig-mask699` on Vanda at `2acecc6a`; `src/` and the driver equal R′'s, and the verdict's import manifest reads clean. Its job file `scripts/hpc/calibration/study1_mask_family_validation_vanda.pbs` has two working-copy edits. `PRECOMMIT_SHA` is set to R′. The run step takes a run's name (`NAME`, passed to the driver's `--name`) as well as its index, so a run submitted beside another cannot read a shifted index once that one finishes, as happened to the period floors' runs on 2026-12-18.
- **Input: the battery lock's central plan.** Built by `scripts/study1_battery_calibration.py plan` in the clone `~/gcpsig-batlock` at `2acecc6a`, Vanda job `1780095` (free queue, 38 s):
  - seed 2204527941, `lock_seed("central")`;
  - 65 eggs a year for 2000–2015;
  - background rates (0.01, 0.01), as fixed for the lock-in run (2026-12-09);
  - the registry snapshot of 2026-09-26 and the auxiliary files under their manifest sha256.

  `central_plan.json` sha256 `84ab093eccd50e53b2e11ba85e8a6741faa7b13675c13be3db8f440650737fc3`. Checked before use with the battery lock's own readers: the seed agrees in the plan, the driver, `src/` and §6.9.9's runner. The model, egg-host, geometry, raster and coding-sheet checks all return no failure. All 508 events read are coded (κ 0.516), and §6.9.9's `lock_plan_failures` is empty. `main_thinned` holds 467 events with 37 to 65 eggs.
- **Jobs.**
  - Plan `1780112` (free queue): 467 events, provisional point 8.739, B = 10,000 (`plan.json` sha256 `a9350a48332d4eb2492b69a840c41fa8b4eebe6f852d0d20b222fa7b7d4e79ca`).
  - Null table `1780122`: 36 cores, 28 min, 1,000,000 draws a key (`table.json` sha256 `e309bae8fb9edd36503b3bdae5e9b4a6c8f052b236424f285c9f415d63a5f8c3`).
  - Seven search runs, 200 sets each:
    - −1 `1780125`, +0 `1780126` and +1 `1780127` at 50 cores: 2 h 10 min, 2 h 9 min and 2 h 28 min;
    - −3 `1780267`, −2 `1780268`, +2 `1780269` and +3 `1780270` at 36 cores: 5 h 14 min, 3 h 24 min, 3 h 20 min and 3 h 18 min.

    A search set took 1,469 to 4,059 s on one core. −3's averaged 3,170 s, the others 1,796 to 2,141 s. Four earlier submissions, `1780123` and `1780124` (free queue) and `1780128` and `1780129`, were deleted while still queued, before any set was recorded, because no node had 50 cores free, and were resubmitted as above.
  - Two final runs, 400 sets each, at 72 cores: `1782587` (genuine) and `1782588` (instrumental), 13 min each. A final set reads §6.9.9 alone, 115 to 166 s on one core.
  - Compose `1782599`: 1 core, 19 s.

  All exit 0. About 2.5 GB a worker at most. About 938 core-hours charged in all (search 889, table 17, finals 32), against the 1,100 to 1,700 estimated.
- **Output.** `~/s1_mask_family_validation/mask_family_validation.json`, sha256 `aaca3fb379c8f491473c4679a22ee35936630307c037f8de0d75c1474ce5312e`, at `2acecc6a`, stream 9909. Nothing is copied into a repository path.

**Result.**
- **The point.** Phase 5's central reading rejects the genuine simulation at 0.05 in:

  | multiple of ρ_w | rejections | rate |
  |---|---|---|
  | 4.370 | 10 / 200 | 0.05 |
  | 5.505 | 22 / 200 | 0.11 |
  | 6.936 | 68 / 200 | 0.34 |
  | 8.739 | 158 / 200 | 0.79 |
  | 11.010 | 200 / 200 | 1.00 |
  | 13.872 | 200 / 200 | 1.00 |
  | 17.478 | 200 / 200 | 1.00 |

  The crossing, by linear interpolation in the logarithm of the multiple, is **8.836 × ρ_w**, inside the grid, so no extension was owed. The design measurement's provisional point was 8.739 (2026-12-04).
- **The reading at 8.836 × ρ_w, 400 sets of each simulation.**

  | simulation | magnitude tier fires | Wilson 95% | required | |
  |---|---|---|---|---|
  | instrumental | 151 / 400 = 0.3775 | 0.331 to 0.426 | ≥ 0.80 | **fails** |
  | genuine | 26 / 400 = 0.065 | 0.045 to 0.094 | not shown above 0.05 | passes (one-sided exact binomial p = 0.106) |

- **The mask p's distribution.** Quantiles at 0.10, 0.25, 0.50, 0.75 and 0.90:
  - genuine: 0.087, 0.209, 0.47, 0.739, 0.886;
  - instrumental: 0.006, 0.026, 0.082, 0.254, 0.466.

  On the genuine sets the p's spread roughly evenly. On the instrumental sets they move well down, but not far enough to fire in 0.80 of sets at 0.05.
- **Verdict:** `passed = False`, "the magnitude tier fires on 0.3775 of instrumental sets, below 0.80".

**Limits.**
- **Why the power is low is not measured.** Only the rates at the point were read, so it is not known how the tier's power climbs with the multiple. No further run is made. The verdict is the registered one.
- **One synthetic family-and-phase map.** The instrumental simulation places generator (v)'s correlation on the PEAR and Orion eggs of the battery's thinned rosters, with signs from a synthetic phase map. The test's power on the archive depends on the archive's real family mix, which this does not measure.
- **Central windows only.** Generator (v) is injected over the central windows, so an Outcome 8 the period reading carries is not validated (§6.9.9).
- **The sign tier is not part of the validation.** It is gated for want of mask-phase metadata (§6.9.9).

**Decides.** Under §6.9.9's Calibration paragraph and §10, the power shortfall demotes §6.9.9 to exploratory, a base Outcome 8 routes to §7.5, and lock-in goes ahead. No confirmatory outcome changes: Outcome 8 left the confirmatory set by amendment 2026-12-18 (second entry). §9.4's battery lock reads this verdict: its `plan` step (Vanda `1782662`, `lock.json` sha256 `3261812b2c673b8bf2487ce4551727822e717aa09857b82d4109ac920062813a`) records §6.9.9's `passed` as false. The demotion is recorded in amendment 2026-12-19.

## 2026-12-21 — §9.4 at lock-in: §6.9.1 and §6.9.3 can lock no minimums on the ladder. A power cell's stratum is under them from step 1 and step 0, the sign-flipping half reads every family and category cell near zero, and the composition demotes them only at steps 20 and 10

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic replicates only: no archive file is read.

**What ran.** §9.4's lock-in run, `~/s1_battery_lockin` on Vanda, at `2acecc6a` (code R′'s), lock plan `lock.json` sha256 `3261812b2c673b8bf2487ce4551727822e717aa09857b82d4109ac920062813a`, real, c 0.5. Power at 400 replicates a cell, on each of Test A's three readings (central, period sign-keeping, period sign-flipping), at the provisional minimums (round 11, Vanda `1793143`–`1793148`) and at ladder steps 1 to 3 of §6.9.1 and §6.9.3 (rounds 12–14, `1794060`–`1794065`, `1794838`–`1794843`, `1795544`–`1795549`). Step 4 (round 15, `1796126`–`1796131`) was stopped at the owner's word on 2026-12-21, with amendment 2026-12-21 approved; its 850 records written by then are complete files and are kept. Rounds 12 to 14 cost about 1,300 core-hours each (round 11 about 770); a period task takes about 45 min on one core, a central task about 10 min.

**The read-out.** Free-queue job `1796180`, 2026-12-21: the driver's own `gather` over every record, then the runner's `_test_power` at each step from the provisional minimums, raised by `raise_step`. It writes nothing. Detection rates (the share of 400 replicates reading consistent), central / sign-keeping / sign-flipping:

| Test | Cell | Step 0 | Steps 1, 2, 3 (identical) |
|---|---|---|---|
| §6.9.1 | PEAR_portable | 1.000 / 1.000 / 0.003 | 0.003 / 0.003 / 0.000 |
| §6.9.1 | Mindsong | 1.000 / 1.000 / 0.005 | 1.000 / 1.000 / 0.003 |
| §6.9.1 | Orion | 0.978 / 0.995 / 0.005 | 0.973 / 0.993 / 0.005 |
| §6.9.3 | broadcast_synchronous | 0.005 / 0.005 / 0.000 | the same |
| §6.9.3 | diffuse_onset | 0.642 / 0.627 / 0.005 | the same |
| §6.9.3 | scheduled_low_broadcast | 0.998 / 1.000 / 0.000 | the same |
| §6.9.2 | population | 0.912 / 0.870 / 1.000 | (reached at step 0) |
| §6.9.4 | missing_cell | 1.000 / 1.000 / 1.000 | (reached at step 0) |
| §6.9.4 | missing_outage | 1.000 / 1.000 / 1.000 | (reached at step 0) |

**The composition** (the gate geometry, `main_thinned`, 467 events; read on Vanda on 2026-12-21 with the runner's `gate_composition` from the same `lock.json`; no draw read):
- **Categories:** diffuse_onset 199 events, scheduled_low_broadcast 122, broadcast_synchronous 13. Two categories reach every events-per-category minimum up to 120; at 130 (step 10) one does.
- **Families**, events with at least *e* of the family's eggs:
  - PEAR_portable: 185 at *e* = 4, 4 at 5, 0 from 6;
  - Mindsong: 467 through *e* = 15, 344 at 20, 228 at 23, 181 at 24;
  - Orion: 467 through *e* = 8, 454 at 12, 441 at 15, 386 at 23, 374 at 24;
  - other: 85 at 4, 38 at 5, 31 at 6, 4 at 7, 0 from 8.

  Two families reach the step's minimums through step 19 (23 eggs, 220 events: Mindsong 228, Orion 386); at step 20 (24 eggs, 230 events) one does.

**The period sizing** (`runs/period/sized.json`): on the sign-flipping half every cell was sized unreachable at the top of its range (families 4.0, population 1.0, categories 0.5). §6.9.4's two arms were unreachable on both halves (0.293 and 0.95).

**Reading.**
- A cell whose stratum is under the minimums reads at the test's false-positive rate: PEAR_portable from step 1 (0.000–0.003), broadcast_synchronous at every step (0.000–0.005).
- The sign-flipping half reads every family and category cell at 0.000–0.005 at every step, though §6.9.2 reads 1.000 there. This is why §6.9.1 failed at step 0, where every cell's stratum reached the minimums. Its mechanism is not traced here.
- Steps 1 to 3 read identical counts: a step changes neither test's power.
- Under §9.4 as registered, neither test can lock minimums before the composition demotes it, at step 20 (§6.9.1) and step 10 (§6.9.3): about 20 more test-steps, some 13,000 core-hours. Amendment 2026-12-21 demotes each where a power cell's stratum first falls under the minimums, with the same result.

**Caveats.** The read-out uses the runner's internal `_test_power`, not `decide`; it reads the same records, in the same order. Step 4's records were not complete when it ran.

*Note (2026-12-21, after R″).* The run this entry reads is not the run §9.4's verdict is composed from. The verdict reads records of one commit, drawn at R″'s code, so the battery is drawn again from its plan at `367d4a22` (`docs/amendments.md` 2026-12-21, second entry). This entry's read-out stands as a measurement of the first run's records.

## 2026-12-23 — §9.4 at lock-in: the verdict. §6.9.2 and §6.9.4 survive at the provisional minimums, §6.9.1 and §6.9.3 are demoted where a power cell's stratum falls under them, and the joint false-positive rate is 0.0515 against 0.10. The redrawn records equal the first run's

**Status of analysis at time of measurement:** after R″ (`b124f83e`, amendment 2026-12-21, first entry) and the header commit recording it (`367d4a22`), before K. No main-set file has been requested. Synthetic replicates only: no archive file is read.

**Why.** §9.4's battery lock measures each primary test's power, the joint false-positive rate of §7.7's rules and the adequacy of the provisional minimums, and the lock-in gate reads its verdict at K. The first run's records name two commits, so no verdict could be composed from them, and the battery was drawn again from its plan at R″'s code (amendment 2026-12-21, second entry). This is that run.

**What ran.**
- **Code.** The clone `~/gcpsig-batlock` on Vanda, detached at `367d4a22`; its `src/` and harness scripts are R″'s, and the verdict's import manifest reads clean. The job file `scripts/hpc/lockin/study1_battery_lockin.pbs` has one working-copy edit: `PRECOMMIT_SHA` is set to R″.
- **The plan.** The plan step (Vanda `1798295`) read the same input files as the first run's plan, at the same paths: the event-set verdict, the period floors' verdict, §6.9.9's verdict, the battery's central plan, the main-set calendar, the registry snapshot of 2026-09-26 and both raters' sheets. Its lock plan `lock.json` (sha256 `3261812b2c673b8bf2487ce4551727822e717aa09857b82d4109ac920062813a`; real, c 0.5, κ 175/339, §6.9.9 `passed` false) is byte-identical to the first run's, as are the period designs and the outage top's plan. The first owed step (`1798299`) wrote the first run's 400 round-1 lines, line for line apart from their paths.
- **The driver.** The rounds were driven by a script on the cluster, not in the repository: `~/s1_lockin_inputs/battery_driver_rpp.sh` (sha256 `195e3b15b9ef95d4a28cacd7d4c0fb9b7a1bab7ce361e7295fe955e752a7fd66`), run by `battery_driver_rpp.pbs` (sha256 `9a2f2e9ef030d3740dfa90f0e4a79e8e62d56cbab12a3f095c74ab99611ef3b9`) as a one-core free-queue job pinned to node `cn-160`, since the free queue's `IN-*` nodes refuse job submission. Each round it:
  - checks every owed line is a harness command;
  - splits the lines over at most six charged jobs of 36 cores each, sized from each line class's measured time;
  - waits for every job to exit 0 with no empty record;
  - runs the comparison below;
  - runs the owed step again.

  It stops on a non-zero exit, an empty record, a line that is not a harness command, a failed submission, a difference from the first run, or 20 rounds, and it stops for compose, run by hand, when nothing is owed. Driver jobs:
  - `1798325`: deleted with round 1's first submission (below);
  - `1798689`: stopped at 01:25 on 2026-12-22, when a failed queue query read as a finished job while a round-1 job ran. No record was affected. The driver was changed to read a job as finished only from its recorded state, and to retry reading its exit status;
  - `1801055`: ran from round 1's end to the empty owed list, exit 0.
- **The rounds.** All charged to the project, each job 36 cores unless noted.

  | Round | What it drew | Lines | Jobs | Wall | Core-hours |
  |---|---|---|---|---|---|
  | 1 | outage top's first shares; period sizing, both rosters | 400 | `1798691`–`1798696` | 6.3–7.7 h | 1,436 |
  | 2–8 | the outage top's ladder rungs and the sizing summaries | 102, then 100 a round | `1801061`, `1801096`, `1801109`, `1801124`, `1801184`, `1801208`, `1801232` (24 cores) | 2–4 min each | 8 |
  | 9 | central sizing | 27 | `1801256` (27 cores) | 10 h 48 min | 292 |
  | 10 | power at the provisional minimums | 1,280 | `1806606`–`1806611` | 3 h 27 min–3 h 29 min | 747 |
  | 11 | the nulls' first 250 | 1,850 | `1808683`–`1808688` | 2 h 35 min–2 h 37 min | 563 |
  | 12 | `missing_null_cell~r0.01` on to 2,000, period reading (its first 250 already recorded, so 1,750 ran) | 2,000 | `1809963`–`1809968` | 2 h 45 min–2 h 46 min | 595 |
  | 13 | the unthinned rosters' rows | 2,300 | `1812079`–`1812084` | 7 h 58 min–8 h 7 min | 1,729 |

  Round 1 was first submitted as three 72-core jobs (`1798329`–`1798331`). No whole node was free, since the idle charged nodes were down or offline, and they were deleted before starting, with no record. Round 10 drew 480 central lines where the first run drew 720: under amendment 2026-12-21, §6.9.3 is demoted at step 0 and owes no power cell.
- **Compose.** `1815945`, 1 core, 2 min, exit 0, 4.9 GB at most.
- **Cost.** About 5,370 core-hours, all charged. Reaching the point where the first run stood, the end of the nulls' first stage (round 11), took about 3,046 against the correction's "at most about 2,800". By part: round 1 (the period sizing, both rosters, and the outage top's first shares) 1,436 against about 1,280 (800 and 480), central sizing 292 against about 190, power at the minimums 747 against about 770, and the nulls' first stage 563 against about 590. Round 1's sizing tasks took 6.3–7.7 h on 36-core jobs sharing their nodes, against about 4.0 h (base roster) and 6.7 h (unthinned) on the first run's 72-core jobs.
- **Output.** `~/s1_battery_rpp/battery.json`, sha256 `010eca219980aa5694097310ee1de8c020ff853e96c35534ce37ad11bf1d6432`, with its deposit `battery_deposit/` (`lock_sha256` `3261812b…`, `records_sha256` `ae3915d487c7065c80c0772daa0d83800aff2baf7a4ad651af362e412ccb3aef`, 495 MB). Its `git_commit` and `records_commit` are both `367d4a22`. The run directory, the first run's and the cluster scripts are copied to `/Project_Storage/CFP-05/CFP05-SF-180/study1_battery_2026-12-23/`, read-only, with a SHA-256 manifest for each directory (20,274 files, none mismatched). Nothing is copied into a repository path.

**The comparison with the first run.** The amendment states: "The redrawn records are compared with the first run's, field by field, apart from their commit and timing fields. Any difference beyond floating-point rounding stops the run. The comparison is reported with the verdict."
- **How.** After every round the driver ran `~/s1_lockin_inputs/battery_compare.py` (a cluster script, not in the repository) on each new file with a file of the same path in the first run. It compares every field, floats to a relative 1e-9, setting aside:
  - `commit` and `provenance` (commit, host, start time, wall time, memory);
  - `cpu_seconds` and `finished`, timing;
  - `sized_sha256`, the SHA-256 of a sizing summary. A summary carries its own commit, so its hash differs between the runs by construction. The summaries themselves are compared field by field.
- **Result.** 4,270 files had a first-run counterpart:
  - **4,268 are identical.** No float differs, even to rounding.
  - **2 are expected:** the central plans at the provisional minimums, `plan_00.json` and `plan_01.json`. The first run's list §6.9.3's three category cells, and this run's do not, under amendment 2026-12-21. Every other field is equal. The first run's null plans, drawn after R″, already had no category cells.
  - **None differs otherwise.**

  The 4,051 files of rounds 12 and 13 have no counterpart: the first run did not reach them.
- **Two changes to the script during the run.** Each was made after a check by hand flagged the files, and before the driver compared them.
  1. **2026-12-22, 08:02.** `finished`, a central sizing's end time, was added to the fields set aside. Round 9's first 14 central sizings differed from the first run's in it alone. It is a timing field. The version before this change was not kept; the one after it is kept as `battery_compare_2026-12-22_v2.py` (sha256 `c0f511008b4ec7f4beb82ac5a0f9c6864c7601d88f5021ab751923adcf66f813`).
  2. **2026-12-22, 15:31, at the protocol owner's word.** A power plan (`plan_NN.json`) that is the first run's with some of §6.9.3's category cells removed, from both its cell list and its replicate counts, in the same order and with every other field equal, is counted as expected and listed in the round's report. Any other difference still stops the run (sha256 `177aab9051c03fc962bc607b944206471eb92fab7407e329a6fb2d19d2279f82`). **Under the amendment as written, the run would have stopped after round 10** on the two plans above. They differ because the amended rule owes §6.9.3 no power cell, not because any draw differs: each replicate's seed is fixed by the lock plan, and every record the two plans led to is identical.

**Result.**
- **The tests.**

  | Test | Outcome |
  |---|---|
  | §6.9.1 device family | demoted at step 1: the stratum of its power cell `family:PEAR_portable` does not reach the minimums on the geometry's composition (amendment 2026-12-21) |
  | §6.9.2 population density | survives at the provisional minimums |
  | §6.9.3 event category | demoted at step 0: the stratum of its power cell `category:broadcast_synchronous` does not reach the minimums (amendment 2026-12-21). Its final κ, 175/339 = 0.516, is also below 0.6 |
  | §6.9.4 timing and archive | survives at the provisional minimums |
  | §6.9.9 mask family | demoted: its validation failed (amendment 2026-12-19) |

- **The minimums** stay at the provisional values: 20 contributing eggs, 4 eggs per family per event, and 30 events per category, per egg and per family.
- **Power at the provisional minimums, α = 0.05.** Replicates reading consistent, of 400:

  | Test | Cell | Central | Sign-keeping | Sign-flipping |
  |---|---|---|---|---|
  | §6.9.1 | PEAR_portable | 400 | 400 | 1 |
  | §6.9.1 | Mindsong | 400 | 400 | 2 |
  | §6.9.1 | Orion | 391 | 398 | 2 |
  | §6.9.2 | population | 365 | 348 | 400 |
  | §6.9.4 | missing_cell | 400 | 400 | 400 |
  | §6.9.4 | missing_outage | 400 | 400 | 400 |

  §6.9.1 is below 80% on the sign-flipping reading at step 0, so it climbs to step 1, where it is demoted. §6.9.2 reads 0.9125, 0.87 and 1.0 and §6.9.4 1.0 throughout, so both reach the target at step 0. No §6.9.3 cell was read: the test was demoted before its power.
- **The joint false-positive rate at α = 0.05,** with §6.9.1 and §6.9.3 left out of §7.7's rules. Replicates naming a mechanism:

  | Null | Central | Sign-keeping | Sign-flipping |
  |---|---|---|---|
  | background alone | 11 / 250 | 9 / 250 | 9 / 250 |
  | per-cell missingness 0.01 | 10 / 250 | 103 / 2,000 | 103 / 2,000 |
  | per-cell missingness 0.05 | 9 / 250 | 8 / 250 | 8 / 250 |
  | per-cell missingness 0.20 | 11 / 250 | 10 / 250 | 10 / 250 |
  | whole-egg outage 0.01 | 9 / 250 | 10 / 250 | 10 / 250 |
  | whole-egg outage 0.05 | 2 / 250 | 8 / 250 | 8 / 250 |
  | whole-egg outage 0.20 | 3 / 250 | 10 / 250 | 10 / 250 |

  Every null was within target at its first 250, except per-cell missingness at 0.01 on the two period halves. It had 19 of its first 250, above the 14 that settles a null there, so it ran on to 2,000. The readings' rates are 0.044 (central), 0.0515 and 0.0515. **The battery's rate is 0.0515**, its exact one-sided 99% upper bound 0.064, against the target of 0.10. **The target is met at α, so the fallback is not adopted.**
- **§6.9.4's own rejections on each null** (the counts in the same cells as above): central 11, 11, 9, 11, 10, 2, 3; each period half 9, 105, 9, 11, 10, 10, 10. In every cell they are the same in the two period halves, and the joint count is at most two below them. The halves' statistics differ record by record (checked on the 2,000 records of `missing_null_cell~r0.01`); §6.9.4's counts do not, and the joint counts track them.
- **The unthinned rosters** (geometry `main_upper`; §9.4, Geometry; reported beside the verdict, deciding nothing). Each power cell at 400 replicates, and each null at its first 250 with no second stage:
  - power (central / sign-keeping / sign-flipping): PEAR_portable 1.0 / 1.0 / 0.0025, Mindsong 1.0 / 1.0 / 0.0125, Orion 0.9975 / 0.9975 / 0.0025; population 1.0 / 0.965 / 1.0; §6.9.4's two arms 1.0 throughout;
  - the nulls' rates: central 0.068 (largest null, per-cell missingness 0.05: 17 of 250, upper bound 0.114), each period half 0.056 (whole-egg outage 0.05: 14 of 250, upper bound 0.099).
- **Sizing.** These mechanisms were sized unreachable within their search ranges, and their power was read at the range's top (§9.4):
  - on the sign-flipping half, every family, category and population cell;
  - §6.9.4's two arms on both period halves and on the central reading.

**Limits.**
- **§6.9.1's failure on the sign-flipping half is not traced.** §6.9.2 reads 1.0 on that half, but every family cell reads 0.0025 to 0.005 (2026-12-21 entry). The verdict does not depend on why, since the stratum rule demotes §6.9.1 at step 1 either way.
- **The unthinned report is an upper bound on the rosters** (§9.4, Geometry) and decides nothing. Its central null rate, 0.068, exceeds the gate's 0.044.
- **The comparison script and the driver are not in the repository.** Their copies, with SHA-256s, are under project storage.

**Decides.** Under §9.4 and §10:
- §6.9.2 and §6.9.4 run as primary tests at the provisional minimums. The battery's run reads those minimums from `configs/registered.yaml`.
- §6.9.1 and §6.9.3 are demoted to exploratory, and §6.9.9 stays demoted. §10 records each demotion in the amendment log: the K step drafts the entries for §6.9.1 and §6.9.3 from the lock-in gate's demotions, for the owner to read and commit. §6.9.9's is amendment 2026-12-19.
- The joint false-positive target is met at α = 0.05, with no fallback.

The lock-in gate re-derives the verdict from `battery_deposit/` at K.
