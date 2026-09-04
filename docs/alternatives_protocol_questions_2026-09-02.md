# §6.9 protocol questions raised by the 2026-09-02 generic review round

**Status: OPEN — decisions required before any Tier-0/Tier-1 code lands.**
Raised by the `/code-review max` pass on `review/study1-alternatives` (`f3f2bae`), the generic
pass that `docs/review_process.md:59` requires on every surface and that the 2026-09-01 §6.9
round omitted. Every measurement below was re-run and confirmed by hand; two agent claims that
did not survive that check are named in §6 so they are not re-litigated.

The pre-registration is DRAFT (not OSF-locked) and the archive has been inaccessible for the
repository's life, so **no recorded measurement is disturbed by any option here**. That is the
cheapest these decisions will ever be.

## 0. Summary

| # | section | question | class | recommendation |
|---|---|---|---|---|
| Q1 | §6.9.4 | What is the missing-trial denominator's **roster**? | **E1** | Producer-side roster (option A) |
| Q2 | §6.9.5 | Are baselines **stratified** with the events? | **E1** | Stratify (option A) |
| Q3 | §6.9.6 | Periodogram normalisation | **E2 — not a question** | Conform to the protocol |
| Q4 | §6.9.6 | Is band power **coverage-normalised**? | **E1** | Report shares (option B) |

Q3 turned out not to be a protocol question at all: §6.9.6 already states the normalisation and
the code does not implement it. It is listed here because it was raised as a protocol question,
because fixing it **also removes** the window-length defect, and because a reader comparing this
document to the round's finding list should not have to wonder why one dropped out.

---

## Q1 — §6.9.4: what is the missing-trial denominator's roster?  **[E1]**

### What the protocol says

Amended yesterday (2026-09-01, third entry), §6.9.4 item 1 now reads:

> fraction of **(roster-egg × second)** cells in the window with null `trial_sum`, where the
> **roster** is the set of eggs the window's own column axis carries (the eggs present in the
> cleaned archive for that window's span), **not** the network-wide union across 1998–2015.

That amendment fixed a real defect — the previous "(active-egg × second)" was degenerate. But it
resolved the roster to "the window's own column axis" on the assumption that the column axis
*is* the set of eggs present in the archive for the span. **It is not.**

### The measurement

`paths/window.py:525` builds the column axis from eggs that **delivered at least one trial**:

```python
has_value = df.groupby("egg_id")["trial_sum"].apply(lambda s: s.notna().any())
active_egg_ids = tuple(int(e) for e in sorted(has_value[has_value].index.tolist()))
```

An egg present in the parquet for the whole span with 900 NaN rows is dropped from the axis
entirely. Numerator and denominator shrink together, so **whole-egg outage moves no coordinate**:

| input | 3-vector |
|---|---|
| perfect 10-egg window | `[0.0, 0.0, 0.0]` |
| 5 of 10 eggs delivered **nothing** all window | `[0.0, 0.0, 0.0]` — byte-identical |

End to end, `B=1000`, event windows each losing 2 of 10 eggs to total outage against clean
baselines:

    joint linear p = 1.0000    rejected = False
    event metric means = [0, 0, 0]    baseline metric means = [0, 0, 0]

The same harness at a **2% per-cell** knockout gives `p = 0.0010, rejected = True`.

### Why this is the most serious item in the round

§6.9.4 is a **primary** test and the **sole trigger for Outcome 10**. Whole-egg dropout is the
flagship data-handling artefact it exists to detect — an egg that stops reporting is a more
natural failure of "network congestion, packet loss, irregular trial delivery" (§6.9.4's own
candidate mechanism) than scattered cell loss.

And §9.4's positive control cannot expose it: `inject_event_correlated_missingness` knocks out
individual **cells** and preserves every column, so the calibration would certify ≥80% power
against an artefact geometry that the production seam discards. A green §9.4 would be evidence
for a power the test does not have.

### Options

**A. Producer-side roster (recommended).** `Window` gains a roster — `has_value.index` at
`window.py:524` already *is* it, one expression before it is filtered away — and
`data_handling_feature` divides by `n_seconds × len(roster)`. This is what the amendment already
says; only the data layer disagrees with it.
*Cost:* a field on `Window`, a `build_window` change, a `from_window` change, and every
hand-built fixture updated (the review's REUSE angle counts 9 factories across 6 files).
*Consequence:* §6.9.4 sees whole-egg outage. §9.4's injector must gain a whole-egg arm or its
power claim stays unfounded.

**B. Redefine the denominator to the delivered-egg axis and disclose the blindness.** Amend
§6.9.4 to say the coordinate measures *within-delivering-egg* missingness, and state in §6.9.4
and §10 that whole-egg outage is invisible to coordinate 1.
*Cost:* one amendment.
*Consequence:* a primary test is knowingly blind to the artefact class it names first. Outcome 10
can be reported "not supported" on data with 20% event-correlated whole-egg loss. I do not
recommend this, but it is honest and it is cheap, and it is the right choice if the roster turns
out not to be recoverable from the cleaned archive.

**C. Add a fourth coordinate: roster-width change.** Keep coordinate 1 as delivered-egg, and add
`(event roster width − baseline roster width) / baseline roster width` as a fourth metric.
*Cost:* changes the 3-vector to a 4-vector — the MMD, `METRIC_NAMES`, `_triple`, the verdict
envelope and §9.4's calibration all move. A larger amendment than A.
*Consequence:* measures the thing directly rather than inferring it, but it is a new
pre-registered quantity, and A already recovers it inside the existing 3-vector.

### Corollary that A does not fix

The §8 fixed-robustness arm (`Window.without_out_of_bound()`) passes `from_window`'s guard and
drives coordinate 2 to identically zero, with the excluded trials reappearing in coordinate 1:

    primary arm  -> [0.000000, 0.019583, 0.000000]
    §8 arm       -> [0.019583, 0.000000, 0.039666]

That is the state the 2026-09-01 C1 fix was written to make unreachable, reached by the
protocol-sanctioned route instead of by `np.zeros_like`. §8 specifies the excluded arm as a
standard report and §6.9 gives battery primaries "equal prominence", so this is a live reading.
**Whichever option is chosen, `from_window` should refuse a window whose `out_of_bound` has been
stripped**, on the same argument its existing guard already makes.

---

## Q2 — §6.9.5: are baselines stratified with the events?  **[E1]**

### What the protocol says

> **Analysis.** Per-stratum effect size via the Test A statistic (§6.1) **restricted to each
> stratum**, with bootstrap CIs.

and, justifying exploratory status:

> Exploratory because **(a) baselines are already day-of-week-matched (§6.x)**, so this does not
> probe an uncontrolled primary-analysis confound

"Restricted to each stratum" does not say *which arm* is restricted. The code restricts the
event arm only (`day_of_week.py:230`, `feats = event_features[mask]`) and passes the **whole**
baseline set to every stratum.

### The measurement

Substrate with a weekend/weekday difference present in **both** arms and **no event effect at
all** — events and baselines on the same weekday drawn from an identical law, baselines
day-of-week matched per event, 70 events, depth 4, c = 0.5:

| | weekday MMD² | weekend MMD² | contrast |
|---|---|---|---|
| as implemented (pooled baseline) | +0.0015 | +0.0146 | **−0.0131** |
| stratified (both arms) | +0.0012 | +0.0050 | **−0.0037** |

Over 5 trials, against a true contrast of **zero**: pooled **−0.0158**, stratified **+0.0016** —
roughly a tenfold bias. Both of §6.9.5's implemented reporting items are affected.

### Why premise (a) decides it

The protocol's stated reason for calling §6.9.5 exploratory is that *baselines are already
day-of-week-matched*. Under the pooled implementation that premise is false: the weekend
stratum's events are contrasted against a baseline pool that is ~5/7 weekday. The matching
§4.5 performs is discarded at the API boundary, because `run_day_of_week_analysis` takes a flat
`Sequence[Window]` with no event↔baseline pairing.

So the protocol does not merely *permit* stratified baselines — its own justification for the
test's status assumes them.

### Options

**A. Stratify both arms (recommended).** Requires the per-event baseline pairing to survive into
the function — either `Sequence[tuple[Window, Sequence[Window]]]` or a parallel index array.
*Cost:* an API change on a public entry point, and §6.9.5's Analysis clause amended to say
explicitly that both arms are restricted.
*Consequence:* the contrast measures what §6.9.5 says it measures.

**B. Keep pooled, amend §6.9.5 to say so, and delete premise (a).** The test then measures
"weekend events versus the whole baseline pool", which is a different and largely uninteresting
quantity, and the exploratory justification has to be rewritten around premises (b) and (c).
*Consequence:* cheaper, but the reported contrast keeps a bias whose size depends on the
weekday/weekend composition of the event set — i.e. on the event registry, which is exactly the
analytical-flexibility surface this project exists to close.

---

## Q3 — §6.9.6: periodogram normalisation  **[E2 — the protocol already answers this]**

Raised as a protocol question; it is not one. §6.9.6's Analysis clause defines the object:

> compute the periodogram of each active egg's z-score series (**the periodogram being the
> empirical power spectral density: variance decomposed by frequency, the area under it equalling
> the series variance**)

That is an explicit Parseval normalisation, stated in the locked text. `spectral_band.py:140`
computes `psd = |rfft(z)|² / n_seconds`, whose area is **N/2 × variance**:

| N | area under the implemented PSD | series variance | ratio |
|---|---|---|---|
| 256 | 132.1441 | 1.0238 | 129.07 |
| 900 | 421.4092 | 0.9355 | 450.47 |
| 1800 | 906.3323 | 1.0066 | 900.39 |

**This single defect is also the cause of the window-length finding.** Because the area grows
with N, band power grows with N: measured `high/T` is constant at 0.3982 / 0.4002 / 0.3997 /
0.4001 for T = 450 / 600 / 900 / 1800. With identical physics, 900 s events against 600 s
baselines returns `low +2.56 (1.86, 3.15)`, `mid +26.6 (24.5, 28.7)`, `high +119.5 (113.1,
126.2)` — every CI excluding zero, a fabricated ~50% "event excess" in every band.

A Parseval-normalised periodogram is **variance-decomposing and therefore length-invariant**, so
conforming to the protocol removes the duration hazard rather than requiring a separate guard.

**No decision needed — this is a conformance fix.** Worth an amendment *entry* only to record
that the reported band-power scale changes, not because the rule changes.

---

## Q4 — §6.9.6: is band power coverage-normalised?  **[E1]**

### The measurement

Even after Q3, band power tracks each egg's within-window coverage, because `z_score` imputes
NaN → 0 and the imputed series genuinely has lower variance. All eggs active (so this is *not*
the `valid_mask.any(axis=0)` defect), same roster, same length:

| coverage | band powers | ratio to full |
|---|---|---|
| 1.00 | [3.888, 40.692, 180.236] | — |
| 0.95 | [3.758, 37.827, 171.323] | [0.966, 0.930, 0.951] |
| 0.80 | [3.119, 31.882, 144.514] | [0.802, 0.783, 0.802] |
| 0.50 | [1.946, 20.057, 90.276] | [0.500, 0.493, 0.501] |

§4.5 criterion 5 matches coverage only to **±0.10**. At an imbalance of 0.08 — *inside* the
allowance — 40 event windows at 92% coverage against 40 baselines at 100%, identical physics:

    low  −0.3744  CI95 (−0.5500, −0.1910)
    mid  −3.5406  CI95 (−4.0923, −2.9738)
    high −15.3797 CI95 (−16.6468, −14.0785)

All three CIs strictly below zero.

### Why §4.5's tolerance does not cover this

§4.5 justifies the ±0.10 tolerance explicitly: *"coverage costs **precision, not scale**"* —
because the §5.1 network average divides by √N(t) using the pre-imputation count, so each second
keeps variance ≈ 1 however few eggs report. **`window_band_powers` does not use the §5.1 network
average.** It takes `z_score(window.trial_sums)` per egg and averages periodograms. The
guarantee the consumer relies on is not the guarantee the producer makes, so a tolerance
calibrated for one statistic is being spent by another.

This is aggravated rather than random: if dropout is event-correlated — which is the §6.9.4
hypothesis, tested one subsection earlier — the imbalance is systematic and signed.

### Options

**A. Normalise each egg's periodogram by its valid-second count** (divide by `n_valid` rather
than `n_seconds`, i.e. treat the imputed zeros as absent rather than as data).
*Consequence:* scale-correct per egg. Still assumes the imputed series' spectrum is unbiased,
which zero-imputation does not guarantee — zeros inject broadband power at the gap edges.

**B. Report band *shares* — band power ÷ total non-DC power (recommended).** A ratio is
coverage-invariant to first order, and §6.9.6's stated purpose is **localisation** — "its
*localisation* in frequency … constrains the mediating mechanism", "slow drift versus fast
structure". A share answers that question directly; an absolute power does not.
*Cost:* amends the Reporting clause; `BandComparison` gains a share field or replaces
`event_mean_power`. The absolute powers can still be reported alongside.

**C. Tighten §4.5's coverage tolerance for the §6.9.6 arm only.**
*Consequence:* does not fix the bias, only bounds it, and re-opens a §4.5 matching criterion to
serve one exploratory test — expensive for the least-load-bearing test in the battery.

Recommendation is **B**: it matches the test's stated purpose, it is the cheapest amendment, and
it makes the reported quantity invariant to the thing §4.5 declined to control tightly.

---

## 5. What is not in scope here

The round's other findings are code or record defects needing no protocol decision: the
`(active-egg × second)` docstring left stale by yesterday's amendment; the `c_phi=1.0`
real-archive xfail contradicting its own stated "locked §9.1 c"; `_weekday_index` reading
wall-clock rather than UTC; the Nyquist band-edge guard firing for any band whose top edge
reaches the top bin; the all-or-nothing active-egg guard; the bootstrap-with-replacement CI on an
unbiased U-statistic; `day_of_week` and `spectral_band` drawing **identical** bootstrap index
streams at the default seed; Outcome 8 marked reachable in `aggregator.py` with no §6.9.9 caveat
though §7.7 requires one. Those are tracked in the round write-up.

## 6. Claims that did not survive verification

Recorded so they are not re-litigated:

- An agent reported the odd-`n` Nyquist case with figures that did not reproduce. **The
  mechanism is real** — a contiguous partition split at `freqs[-1]` double-counts the top bin,
  excess measured at exactly the bin's own power — but its numbers were wrong.
- A second agent adjudicated the same Nyquist behaviour as "a misnomer rather than a defect,
  no behavioural difference". **That is wrong**, per the measurement above.
- The pooled-baseline bias in Q2 was reported at ~100×; measured **~10×** at the configuration
  tested. The mechanism and sign hold; the magnitude is configuration-dependent.
