# GCP 3.0 — instrument and protocol design notes

**Status: exploratory. Binding on nothing, and not part of either study.** This file collects design
ideas for a *prospective* successor experiment, each one derived from something this project measured
rather than from taste. It constrains no analysis here, and it is not a proposal: no hardware is
costed, no collaboration is assumed, and every item would need its own pre-registration.

Two pointers, because the names mislead:

- `docs/gcp3_exploratory_design_notes.md` is **not** about GCP 3.0 instruments. It is Study 2's
  salience design notes under an older title.
- The **binding** handoff to a successor study is the §future paragraph of `proposal_study2.tex`:
  retain per-egg series, tag them with geolocation and with news-arrival time, log electromagnetic
  conditions per node, and treat the travelling-front question as the thing Study 2 hands forward.
  Nothing here replaces that; items 3 and 4 below sharpen it.

Written 2026-09-21 at the project lead's request, out of the conceptual thread in
`docs/conceptual_model_notes.md`. The lead's own starting list — RNGs on satellites for a uniform
global grid at several altitudes, GPS-synchronised nanosecond timing, several RNG physics per site —
is a refinement of the 1998 design. The items below are the ones that are not.

---

## 1. The XOR mask never destroyed the field channel. The *summation* did.

**This is the one to take seriously**, because it is algebra rather than intuition.

A recorded bit is `r = b XOR m` for mask bit `m`. If something tilts the raw bits so that
`P(b = 1) = ½ + ε`, then

```
E[r − ½] = (−1)^m · ε
```

Summing 200 bits with half the mask set therefore cancels ε **exactly** — that is Bancel's
XOR argument, and `docs/phase6_diagnostics.md` 2026-09-17 §1 measures it at the bit level. But the
**mask-signed sum**

```
S = Σ_i (−1)^{m_i} (r_i − ½)     with     E[S] = 200 ε
```

recovers it at **full efficiency**. Nothing was lost in the hardware. The loss is in the statistic:
every egg since 1998 has reported the one linear combination of its bits that is blind to a
pre-mask influence.

**Why the existing archive cannot be re-read this way.** The archive stores per-second 200-bit
*sums*, not bits, so `S` is unrecoverable from it. This is strictly a new-hardware item. The
pairwise version *does* survive in 1 Hz sums — a bit-rate-varying pre-mask influence shows up as
inter-egg correlation whose sign follows whether two devices' mask phases agree (measured: ±0.041,
cancelling in the network total), which is the Phase-5 / Outcome-8 route the protocol already
classes as instrumental. What the archive cannot see at all is a *steady* pre-mask tilt: its mean is
cancelled and it adds no shared variance, so it is invisible in every channel the archive supports.

**What logging the mask buys: a mechanism discriminator the field has never had.**

| Channel | Sensitive to | The reading it supports |
|---|---|---|
| plain 200-bit sum | influences acting on the **recorded number** | goal-oriented / experimenter-linked |
| mask-signed sum `S` | influences acting on the **physical noise source** | field |

Bancel moved from field models to the goal-oriented reading *because* the XOR made the field
version unfalsifiable on this hardware. Two channels make it falsifiable again, and the result is
informative whichever way it falls: a signal in `S` with none in the plain sum is a physical
influence on the source; the reverse is an influence on the record; both quiet is a null with real
teeth, since the field channel's sensitivity is no longer forfeited.

**The upgrade: make it a lock-in.** Drive the mask from a recorded pattern — a fixed frequency
incommensurate with mains and its harmonics, or a logged pseudorandom sequence — and demodulate
synchronously. Then a pre-mask influence lands at the reference frequency while thermal drift, mains
hum and supply artifacts sit at DC and 50/60 Hz, orthogonal by construction. This is an ordinary
chopper measurement; the novelty is only that nobody has treated the mask as the chopper.

**Assumptions, stated.** `S` isolates influences acting *before* the mask is applied. On a device
that XORs in firmware after digitisation, "before the mask" means "on the physical noise source",
which is exactly what a field model claims — so the discrimination is meaningful. On a device where
the mask is applied in the analogue path the boundary moves, and the design must document where it
sits. Also: `S` is a *signed* statistic, so it inherits the direction problem of item 2 — it sees a
consistent tilt, not a sign-mixed one.

*Descends from:* `docs/phase6_diagnostics.md` 2026-09-17 §1; `docs/conceptual_model_notes.md`
2026-09-17 §5.

## 2. Break the sign-blindness in hardware, not in statistics

Every label-free score on this feature is **even** under `x → −x` — 682 of 1,364 coordinates flip
sign, and all of them average to zero for a direction-free effect. Job 1009608 measured the
consequence: a push is invisible in all eight of its cells at GCP scale, and **no aggregation rule
can repair it.** This is not a statistic that needs improving.

The instrument can supply what the statistic cannot: **co-locate two devices with inverted
mappings** — reversed comparator polarity, or an inverted bit → ±1 convention. A directional
physical influence then makes them *anti*-correlated; shared environmental noise makes them
*correlated*. The difference channel carries signal, the sum channel carries environment, and no
pre-registered guess at the sign is needed.

*Descends from:* `docs/phase6_diagnostics.md` 2026-09-17 (the parity, 682/682);
`docs/phase4_diagnostics.md` 2026-09-20 (the push invisible in every cell).

## 3. Bit-rate timing and g⁽²⁾(τ) — which is *why* nanosecond timing is worth paying for

The Hanbury Brown–Twiss lesson is that a perfectly steady source yields no correlation at all; only
a fluctuating one does. Correlation requires the shared state to jitter **at the bit rate**, and one
sample per second integrates precisely that away.

So capture raw bits at full rate with GPS-disciplined timestamps, and compute the second-order
coherence **g⁽²⁾(τ)** between device pairs over lags from nanoseconds to seconds. Two payoffs:

- it measures the coherence observable directly rather than through a 1 Hz proxy;
- **light-travel time becomes a control.** A physical influence propagating at *c* implies a
  pair-specific delay — about 33 ms across 10,000 km. A g⁽²⁾ peak at the delay a baseline predicts,
  absent at delays it does not, would be an extraordinary signature. A peak at τ = 0 for every
  baseline regardless of separation argues the other way: toward the analysis, the environment, or a
  common clock artifact.

Nanosecond timing is already on the lead's list; this is the observable that *uses* it rather than
merely aligning the existing one.

*Descends from:* `docs/conceptual_model_notes.md` 2026-09-17 §6 (the HBT correction, and the laser
that gives no correlation).

## 4. Invert the geometry: density beats coverage

**The item that is not a refinement.**

The collimated-detector picture has each device seeing only the people near it, and the criterion of
`docs/conceptual_model_notes.md` 2026-09-21 says what matters is

```
(number of people) × (their synchrony) × (their proximity to the detector)
```

A uniform global grid — satellites most of all — **minimises all three at once.** It maximises
coverage, which is the one factor the picture says does not help. Under the picture, the 1998 design
is close to the worst geometry available.

The inversion: put detectors **inside dense, synchronous crowds**.

- A stadium at a penalty kick: ~60,000 people in attentional lockstep inside one second, at a
  timestamp known to the millisecond.
- **Repeatable** — a few hundred comparable moments a season, which is a real N rather than a
  curated event list.
- **A control built into the design**: the same crowd, same venue, same hardware, ten minutes
  earlier. Within-session, within-device, within-weather.
- Other venues of the same shape: cinemas at a climax, mass religious services, an exam hall at the
  start bell, a concert drop.

**The population side comes free.** Crowd audio amplitude is a high-rate, perfectly synchronised
proxy for collective arousal on the same clock as the RNG. That is the LED table's own state
*measured*, not inferred from news coverage — the quantity Study 2 has to approximate with GDELT,
and the axis `docs/conceptual_model_notes.md` 2026-09-21 (second entry) §4 names as genuinely
missing. It also supplies a within-session dose-response.

**It happens to fix the confound decided today.** These moments are *scheduled but not
calendar-locked*, so a date-fixed instrument artifact cannot mimic them — unlike the New-Year
cluster, where a recurring event and a date-fixed artifact are the same object to any label-free
statistic (`docs/preregistration_design_notes.md` 2026-09-21).

**⚠️ It changes the hypothesis.** This tests local coupling to dense synchronous attention, not
global consciousness. That is the point: it is the version that can lose. It should be presented as
a different claim, not as the GCP's claim with better hardware.

*Descends from:* `docs/conceptual_model_notes.md` 2026-09-17 §§1, 8–9 (the pipes, and the blurred
correlation matrix) and 2026-09-21 (the synchrony criterion);
`docs/preregistration_design_notes.md` 2026-09-21 (the fixed-date confound).

## 5. Three cheaper additions

- **A co-located deterministic stream.** A hardware pseudorandom generator at every site, logged
  through the identical pipeline. Anything that appears in it is analysis or environment. Stronger
  than an analysis-level pseudorandom control, because it shares the site, the clock, the power
  supply and the code path — the three things an analysis-level control cannot share.
- **Choose physics with known differential susceptibility, and anchor on radioactive decay.**
  Several RNG types per site is on the lead's list; the sharpening is to select sources whose
  susceptibility to a candidate coupling differs in a *known* way, and to include a decay-based
  source, since decay-rate constancy is among the best-tested constancies in physics. The **ratio**
  across source types then becomes the observable: an environmental artifact scales with the
  environment, a coupling with the susceptibility.
- **Test the threshold prediction.** The photoelectric analogy smuggles in a real prediction —
  a detector with a threshold frequency responds to some emotions and not others
  (`docs/conceptual_model_notes.md` 2026-09-17 §10, prediction 6). A crowd design can *choose*
  matched-size sessions of mass grief, mass joy and mass fear. The GCP pools celebrations with
  tragedies and therefore cannot.

## 6. Which items change the hypothesis

| Item | Same hypothesis, better instrument | Different hypothesis |
|---|---|---|
| 1 mask-signed channel | ✓ — and it makes the field reading falsifiable | |
| 2 complementary pairs | ✓ | |
| 3 g⁽²⁾(τ) and light-travel control | ✓ | |
| 4 detectors inside crowds | | **✓ local coupling, not global consciousness** |
| 5 deterministic stream, susceptibility ratio | ✓ (controls) | |
| 5 valence-specific classes | | ✓ tests a prediction the GCP's pooling denies |

## 7. What none of this fixes

- **A sign-mixed push stays invisible** to any unsigned statistic, and item 2 only helps where the
  direction is consistent across devices at a given moment. If different people push different ways,
  the pooled effect has no direction and only second-moment channels see it at all.
- **Effect size.** The GCP's own anchor is 0.334σ per event (§6.8.7). Better geometry can raise
  concentration, but nothing here promises a large effect, and item 4's appeal is precisely that it
  raises the per-session concentration rather than the assumed effect.
- **The mechanism.** Every item above discriminates *where* an influence acts — on the source, on
  the record, at a propagation delay — not what it is.
- **Nothing here is evidence for the hypothesis.** These are designs that could return an
  informative null, which the 1998 geometry largely cannot: under §7.8-A4 a null from the current
  design says nothing against the uniform-field reading.

## 8. Provenance

Every item traces to a measurement or an exact result in this repository, not to a preference:

| Item | Source |
|---|---|
| 1 | bit-level XOR table, `phase6_diagnostics.md` 2026-09-17 §1 |
| 2 | sign-flip parity 682/682, same entry; push blind in 8/8 cells, `phase4_diagnostics.md` 2026-09-20 |
| 3 | HBT correction, `conceptual_model_notes.md` 2026-09-17 §6 |
| 4 | the pipes and the blurred correlation matrix, ibid. §§1, 8–9; the synchrony criterion, ibid. 2026-09-21; the fixed-date confound, `preregistration_design_notes.md` 2026-09-21 |
| 5 | threshold prediction, `conceptual_model_notes.md` 2026-09-17 §10 |
| 7 | §6.8.7 anchor and §7.8-A4 scope limit, `pre_registration.md` |
