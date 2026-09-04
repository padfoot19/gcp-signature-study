# `src/gcpsig/alternatives/` — the generic pass, 2026-09-02

Second round on the §6.9 surface. Branch `review/study1-alternatives` (`f3f2bae`), rebuilt from
`main` `4c9d0d0`; surface 3,152 lines of the 8,098 on the diff.

**This is the round that should have run first.** `docs/review_process.md:59` lists
`/code-review max` with precondition "always", cadence "every surface"; the 2026-09-01 round ran
three lens agents and the mutation harness and skipped it. Its write-up's "Instruments:" line
reads as complete while omitting the mandated one, and its summary sentence — "**The code is
correct**" — is falsified below.

## 0. Why the generic pass was not redundant

It ran *after* the lenses and a 267-mutant campaign at 93%, on the same code, and found the
class `review_process.md:69` says only it covers: **boundary and invariant defects**, where a
guard reads a quantity computed at a different pipeline stage than the invariant it protects.

Neither instrument that ran first could have found these. The lenses compare documents to code
and find where they *disagree*; three of these are places the document never said enough. The
mutation harness perturbs code that exists and cannot see a missing duration guard, a wrong
resampling scheme, or a fallback returning the healthiest value. **A 93% kill rate is a
statement about the test suite, not about correctness**, and this round is the demonstration.

## 1. Findings that changed a reported number

| # | site | defect | measured before | after |
|---|---|---|---|---|
| 1 | `timing_archive.py` | denominator was the **delivering**-egg axis, so whole-egg outage moved no coordinate | 20% event-correlated whole-egg loss → **p = 1.0000, not rejected** | p = 0.0010, rejected |
| 2 | `spectral_band.py` | periodogram was `\|rfft\|²/T`; §6.9.6 specifies area = variance | area = **N/2 × variance**; band power ∝ T; 900s-vs-600s on identical physics → all CIs off zero | area = variance exactly (even *and* odd N); length-invariant; CIs contain zero |
| 3 | `spectral_band.py` | absolute band power ∝ within-window coverage | 0.08 imbalance *inside* §4.5's ±0.10 → all three CIs below zero | band shares; CIs contain zero |
| 4 | `day_of_week.py` | every stratum contrasted against the **whole** baseline pool | mean contrast **−0.0158** against a true zero | +0.0008 |
| 5 | `timing_archive.py` | the §8 excluded-out-of-bound arm drove coordinate 2 to a structural zero | `[0, 0.0196, 0]` → `[0.0196, 0, 0.0397]` | refused |

Finding 1 is the round's most serious. §6.9.4 is a **primary** test and the sole trigger for
Outcome 10; whole-egg dropout is a more natural realisation of its own candidate mechanism than
scattered cell loss; and **§9.4's positive control could not have exposed it**, because
`inject_event_correlated_missingness` knocked out cells and preserved every column. A green §9.4
would have been evidence for power the test did not have. The injector now carries a whole-egg
arm and §9.4 requires both to clear the gate.

Three of the five were **protocol under-specification (E1)**, not code bugs, and are settled by
the 2026-09-02 amendment: the roster (1), the stratification of baselines (4), and the reported
spectral quantity (3). Finding 2 was the opposite — §6.9.6 had stated the normalisation all
along and the code did not implement it, so it is **E2**, and fixing it removed the
window-length hazard for free rather than needing a separate guard.

## 2. Findings that did not change a number

`_weekday_index` read wall-clock rather than UTC, so two Windows that compare **equal** landed in
different strata; the Nyquist top-bin closure fired for every band whose top edge reached the top
bin, so a band above Nyquist reported its power and a revised partition double-counted it (§6.9.6
licenses revising the partition); `day_of_week` and `spectral_band` drew **identical** bootstrap
index streams at the default seed, so two exploratory tests reported side by side had CIs
correlated by construction; the `(active-egg × second)` docstring left stale by the previous
day's own amendment; the real-archive xfail running `c_phi=1.0` while its reason claimed "the
locked §9.1 c"; a test asserting `set(range(7)).isdisjoint({100, 200})`, both operands literals;
and `aggregator.py` marking Outcome 8 reachable with no §6.9.9 caveat though §7.7 requires one
recorded — a fourth record omitting §6.9.9, and the only executable one.

## 3. What this round got wrong

- **Two agent claims failed verification.** One reported the odd-`n` Nyquist case with figures
  that did not reproduce (the mechanism was real, the numbers were not); another adjudicated the
  same behaviour "a misnomer rather than a defect, no behavioural difference", which the
  double-count measurement contradicts. A third put the pooled-baseline bias at ~100×; measured
  ~10×. **Every finding here was re-run by hand before adoption**, and that is why.
- **My first attempt at the coverage measurement was a bad experiment.** I left real values under
  the mask, so there was nothing for the imputation to dilute and the effect vanished. The defect
  is only visible when the masked cells are NaN, as `build_window` produces them.
- **I destroyed 116 comments in `commitment_registry.yaml`** by round-tripping it through
  `yaml.safe_load`/`yaml.dump` for a three-entry edit — a 1,751-line diff. Reverted and redone as
  targeted text edits (27 insertions).
- **Five review agents were lost to a rate limit** with no findings, including the line-by-line
  scan (Angle A). One more had completed and its report was recovered from its transcript rather
  than re-run. So this round is six angles of an intended eleven; **Angle A is still owed**, and
  is best run against the amended code rather than the code it was pointed at.

## 4. E1 accounting

**+3 E1** (§6.9.4's roster, §6.9.5's stratification, §6.9.6's reported quantity), all in sections
the 2026-09-01 round had already "reconciled". That is the round's most useful methodological
result and it revises the estimate given the day before:

> reconciling a section against the *document* finds its contradictions; only running the code
> finds where the document never said enough.

The previous round read §6.9 against the code and scored 3 E1 from ten sections. This round read
the same ten sections and found 3 more — so **≈0.3 E1 per newly-reconciled section was too low**,
and a section is not finished when a docs↔code lens has passed over it. The burn-down's ceiling
is unchanged (33): these sections were already counted as reconciled, and E1 found in an
already-reconciled section does not raise the bound, it lowers confidence in the bound's
tightness. That is worth stating plainly rather than absorbing quietly.
