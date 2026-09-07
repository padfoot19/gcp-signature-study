# Power test of the new review roster — 2026-09-07

The 2026-09-07 restructure (`docs/review_process.md`) replaced the generic `/code-review max`
pass with four new custom agents, on the argument that its angles are writable as owned briefs.
**That argument was asserted, not measured.** This is the measurement, applied to the roster the
way this project applies it to a new CI gate: it must find a defect we know is there.

## Setup

`review-invariants` — the E3 lens, the one carrying most of the replaced pass's weight — run
against `src/gcpsig/alternatives/` at **`f004937`**, two commits before the §6.9 rounds, in a
detached worktree with `PYTHONPATH` pinned so it imported the *pre-fix* source (verified before
the run; the editable install otherwise resolves to the current tree, which would have made the
whole test measure the wrong code).

It was given **no closed-findings list** and told to treat the surface as unreviewed.

## Result

**22 candidates constructed, 11 survived execution.** It rediscovered, blind and from the
production seam rather than from the diff, four of the defects the 09-01/09-02 rounds found:

| rediscovered | how it was originally found |
|---|---|
| §6.9.4 blind to whole-egg outage (p = 1.0000) | generic pass, 09-02 |
| band power ∝ coverage, inside §4.5's ±0.10 | generic pass, 09-02 |
| total-outage window reads as pristine; the same shape NaNs §6.9.6 | Angle A, 09-07 |
| DC folded in for any revised band partition | generic pass, 09-02 |

That is the calibration signal: **on this surface the lens reaches the class the generic pass
owned.** One honest caveat — the agent's brief cites several of these as worked examples,
because they are the evidence the brief was written from, so re-finding them tests execution
discipline more than discovery. The uncontaminated part of the result is below.

## It also found three defects that are live on `main`

All three re-verified by hand before adoption.

### P1 — §6.9.5's bootstrap draws with replacement into an *unbiased* U-statistic

`day_of_week.py` `_bootstrap_ci` resamples event rows with replacement and feeds them to
`linear_mmd_squared`, which removes the `i == i'` diagonal but not duplicated rows. Ties put back
exactly the bias the estimator exists to remove: the shift is `tr(Σ̂_X)/n`, confirmed to 4 s.f.
across five configurations and at production dimension (1364-dim φ-weighted signatures).

Consequence, on data where the true per-stratum MMD² is zero: the reported CI excludes zero
**from above** in 25% of replicates at n = 4 and 5% at n = 20, against a nominal 5% — and the
misses are 100% one-directional, always toward asserting an effect.

**This was found on 2026-09-02 and never fixed.** It appears in that round's Tier 2 list and
again in `alternatives_protocol_questions_2026-09-02.md` §5 under "not in scope here" — the
round's follow-through was organised around the four protocol questions, and a finding filed as
*not* one of them fell out. The verification had already been done: null coverage was measured
at 22/18/10/8% that day. **A finding parked in a "not in scope" list is a finding dropped unless
something tracks it.**

### P2 — the out-of-bound Poisson CI assumes a dispersion the metric contradicts

`se_log = √(1/k_e + 1/k_b)` is the log rate-ratio standard error for *independent* Poisson
counts. Out-of-bound means `|sum − 100| ≥ 45`, ≈6.4σ for Binomial(200, ½), so essentially every
flag is a hardware fault — and faults persist across seconds. §6.9.4 says so itself: "its
clustering, if any, is itself informative."

Measured on both arms drawn from one process, true rate ratio 1:

| flag process | var/mean | coverage of RR = 1 |
|---|---|---|
| independent cells | 1.02 | **93.8%** |
| overdispersed (bursts) | 50.5 | **27.7%** |

*My first reproduction did not confirm this* — I clustered flags **within** a window while
keeping the per-window count Poisson, which preserves the aggregate distribution and gives
97.2%. The finding depends on overdispersion at the **window** level. Recorded because the
distinction is the whole finding, and because whether the real archive's flags are overdispersed
is an empirical question the archive's inaccessibility leaves open.

### P3 — maximal event-side clustering is indistinguishable from no flags at all

`rate_ratio` is gated on `rate_b > 0.0`, so 450 out-of-bound flags entirely in the event arm and
**zero flags anywhere** both report `rate_ratio=None, ci=(None, None)` — byte-identical. The
first is the strongest archive-corruption evidence this metric can carry; `k_b = 0` is the
*expected* state for a rare-event metric. The raw counts do survive in the dict, so a human
reading the JSON can recover it, but the statistic §6.9.4 names is absent exactly where it is
most informative.

Degenerate input → healthiest-looking output, again. What a zero-denominator rate ratio should
report is **E1, protocol silent**: Haldane–Anscombe (+½ per cell) and a one-sided exact interval
are both defensible and §6.9.4 picks neither.

### P4 (E1, not executable today) — §6.9.4's headline coordinate is the §4.5 matching variable

Coordinate 1 is bit-for-bit `1 − Window.coverage` (verified: both 0.7 on the same window), and
§4.5 criterion 5 draws each event's baselines to be within ±0.10 of the event's coverage. So the
primary test's first coordinate is attenuated by the sampling design that builds its own
comparison set — if events genuinely carry elevated missingness, §4.5 selects baselines that
also carry it. §9.4 calibrates on tuning-set nulls where no matching intervenes, so the
calibrated power figure would not surface this.

Cannot be executed end-to-end: the §4.5 matcher is not implemented (`grep` for `match_baseline`
returns nothing). The identity is verified; the attenuation is not.

## What this test establishes, and what it does not

**Establishes:** the lens executes rather than asserts (11 of 22 candidates survived, and it
reported the ratio unprompted); it reaches the generic pass's class on this surface; and it
found three live defects two prior rounds and four mutation campaigns missed.

**Does not establish:** that the roster covers the generic pass *in general*. One lens, one
surface, with brief contamination on four of the seven rediscoveries. The calibration rule in
`review_process.md` §6 — one `/code-review max` run after two surfaces under the new roster —
remains the real test and is not superseded by this.
