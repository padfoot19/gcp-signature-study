# `src/gcpsig/alternatives/` — the generic pass, 2026-09-02

Second round on the §6.9 surface. Branch `review/study1-alternatives` (`f3f2bae`), rebuilt from
`main` `4c9d0d0`; surface 3,152 lines of the 8,098 on the diff.

**This is the round that should have run first.** `docs/review_process.md` §2 listed
`/code-review max` with precondition "always", cadence "every surface"; the 2026-09-01 round ran
three lens agents and the mutation harness and skipped it. Its write-up's "Instruments:" line
reads as complete while omitting the mandated one.

*(Corrected 2026-09-07: this sentence went on to attribute the summary "**The code is correct**"
to that write-up and call it falsified. **The 09-01 write-up does not contain that sentence** —
it is `docs/mmd_review_2026-08-27.md:17`, about a different surface — and its actual summary
claims the opposite, leading with C1, "the round's one defect that would have corrupted a
reported number". A misattributed quotation, in the section of this document that corrects a
different false claim. Found while auditing instrument yield across rounds, not by a reviewer.)*

## 0. Why the generic pass was not redundant

It ran *after* the lenses and a 267-mutant campaign at 93%, on the same code, and found the
class `review_process.md` says only it covers: **boundary and invariant defects**, where a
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
correlated by construction; ~~the `(active-egg × second)` docstring left stale by the previous
day's own amendment~~ (**this claim was false — see §5**); the real-archive xfail running
`c_phi=1.0` while its reason claimed "the locked §9.1 c"; a test asserting `set(range(7)).isdisjoint({100, 200})`, both operands literals;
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


---

## 5. Angle A, run 2026-09-07 — and a false claim in §2 above

The line-by-line scan was lost to a rate limit on 2026-09-02 and is recorded there as still
owed. It ran on 2026-09-07 against the amended code and returned **eight findings, all
verified by re-running them**. Two changed a reported number, and both are in code this round
itself wrote.

### The roster fix did not reach total outage

`build_window`'s `df.empty` branch returns `roster_egg_ids=()` — a roster measured to be
empty, deliberately distinguished from `None`. `from_window` rejected `None` and accepted
`()`, and with `roster_width == 0` every coordinate's denominator is zero, so each falls back
to its healthiest value:

| input | 3-vector |
|---|---|
| perfect 10-egg window | `[0, 0, 0]` |
| 5 of 10 silent | `[0.5, 0, 0]` ← the case the fix catches |
| **total outage** | `[0, 0, 0]` — byte-identical to perfect |

End to end: 24 total-outage event windows against clean baselines gave **joint p = 1.0000,
`rejected = False`**, against p = 0.0020 for the partial case. **That is the same signature
this round's headline fix was written to remove**, surviving in the most extreme realisation
of §6.9.4's own candidate mechanism, because the roster it divides by is itself empty. Both
the `()` roster and `roster_width == 0` are now refused, matching §6.9.6's existing "no active
egg in this window; a periodogram is undefined".

It outlived the round because the test covering that shape asserted
`np.all(np.isfinite(feat))` — true of the wrong answer. §2.1 of `testing_instructions.md`, in
a test written the same day to close a different gap.

### One degenerate window NaN'd every reported §6.9.6 number

A window whose z-series is identically zero has no band share, and `window_band_shares`
honestly returns all-`nan`. `run_spectral_band_analysis` then averaged straight over it, so
**one such window in a ten-window arm turned every band's mean, difference and both CI bounds
into `nan` on both arms** — no error, nothing on the result recording it, and
`share_ci95_low`/`high` returning `nan` despite being typed `float | None`. Reachable from
`build_window`: a span in which one egg delivered a single trial at exactly the theoretical
mean. Now refused, naming the offending indices.

### The rest

`n_baseline_windows` counted matched *sets* after the signature change, and the length guard
forces that to equal the event count — so the only sample-size number `DayOfWeekResult`
carries was identically `len(event_windows)` (14 reported for 42 baseline windows).
`extra_whole_egg_outage_rate` was unvalidated while both siblings were bounds-checked, so a
negative or NaN rate ran §9.4's mandatory second arm as a silent no-op. Its documentation was
pasted into `run_timing_archive_test`'s Parameters block — a function that does not take it —
while the injector that does documented it nowhere. `_difference_ci` still described its
output as a CI on "mean band power", the quantity this round demoted. And
`_tone_window`'s docstring still named `a²·N/4` as the file's designated oracle — the
pre-amendment normalisation, wrong by a factor N/2 = 128 at N = 256, three assertions below a
comment calling that same expression the defect.

### The false claim

§2 above listed "the `(active-egg × second)` docstring left stale by the previous day's own
amendment" among the corrections this round made. **It did not.** The edit was in a script
that aborted on an unrelated failed assertion earlier in the same file, so it never ran, and
the write-up was composed from what I intended to do rather than from the file. The string sat
unchanged through `4c9d0d0` and `40d38a7`, three lines above the comment that retires it, in
the definition-of-record for a primary test's first coordinate.

That is worse than the defect. A stale docstring is found by the next reader; a stale docstring
**recorded as fixed** is not looked at again. The rule this earns: *a write-up's list of
corrections is a claim about the file, and must be read back off the file before it is
written* — the same discipline `docs/amendments.md`'s cascade gate enforces for section
citations, applied to review write-ups.

### What Angle A being late cost, and what it did not

Five of eight findings are in code written on 2026-09-01 or 2026-09-02, which is the
predictable consequence of the newest code having had the least reading — and an argument for
running the line-by-line angle *last* rather than first, once the round's own fixes exist to
be read. The two that changed numbers were both regressions introduced by this round's fixes,
not pre-existing defects the earlier angles missed.
