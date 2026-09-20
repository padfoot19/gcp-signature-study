# Conceptual model notes

**Status: interpretive. Not binding, and not a result.** This file records the *pictures* the project
works with — the mental models of what the GCP hypothesis says is happening, what an egg is supposed
to be detecting, and what each picture would predict. Nothing here constrains an analysis. Where a
picture prompted a measurement, the measurement is cited to its dated `docs/*_diagnostics.md` entry
and the *record there governs*; where it prompted a protocol change, the change is in
`docs/amendments.md` and *that* governs. A picture is not evidence and cannot license a cut: this
file has no authority over `docs/pre_registration.md`, `docs/proposal_v2.tex` or
`docs/proposal_study2.tex`.

It exists because the substance of these discussions was ending up only in chat transcripts. The
project lead asked on 2026-09-20 for the 2026-09-17 discussion to be written down, with follow-up
ideas to come once the Phase-4 verdict is settled. Entries are dated, newest last, and are appended
rather than rewritten — a superseded picture stays on the page with what superseded it, the same way
the diagnostics files work.

---

## 2026-09-17 — the LED table, the collimated detectors, and the paramagnet→ferromagnet question

Source: the project lead's message of 2026-09-17, and the discussion that followed it the same day.
Recorded here 2026-09-20 from the session transcript; the measurements it triggered were recorded
the same week (§11 below).

### 1. The picture, as the lead drew it

The picture this replaces — **buoys in the ocean**: eggs bobbing randomly, an event a passing boat
whose wavefronts disturb them in an orderly way for a moment. The lead's objection to it is the
reason for the new picture: *the events themselves don't make the eggs behave weirdly; people do.*
The event acts on people, and people's emotional state is what is hypothesised to act on the eggs.
A boat wake goes straight from event to detector and skips the only link the hypothesis is actually
about.

The replacement:

- **A large tabletop scattered with LEDs.** Each LED is a person. It is very sensitive to local
  temperature — its own circumstances — and emits a colour accordingly. As in *Inside Out*, colour
  is emotion: yellow joy, red anger, purple grief, and so on.
- **In ordinary times the LEDs are uncorrelated.** A man who has just fallen in love shines yellow
  for weeks; that is not weird, it is normal, and it says nothing about his neighbour, who is
  shining something else entirely. The table is a static screen — white noise made of pixels.
- **A global event aligns them.** On 9/11, you, your girlfriend and your neighbours all shine the
  same colour at the same time, for an extended period. One person's grief is not statistically
  significant. *A bulk of people in the same state at the same time for an extended period* is what
  the 7.31σ is supposed to be.
- **A parallel plane above the table carries a grid of photoelectric detectors** — the eggs. Each
  sits at the top of a long vertical pipe, open below, so it can only be reached by light from the
  LEDs directly beneath it. (The lead's aside: it could just as well be a grid of human eyes looking
  down; photodetectors are easier to imagine as instruments.)
- **The direct analogue offered: ferromagnetism.** People are Ising spins; the global event is the
  external field (or a neighbouring magnet) that aligns the moments; the question is whether an
  *emotional field* of that kind exists.

### 2. This is closer to the founders' picture than the buoys were

The network was first called the EGG project, for *electrogaiagram*, a pun on EEG — the eggs
imagined as electrodes on the planet's scalp
([global-mind.org/eggname.html](https://global-mind.org/eggname.html)). So the buoys were the odd
one out.

EEG and MEG are the real-world version of the lead's table: sensors above a population of neurons,
which register activity only when many neurons fire in step. In-step contributions add like *N*,
out-of-step ones like √*N*. That is exactly the lead's point that one sad LED means nothing and a
crowd of them means a lot, and it is the correct reason for it.

### 3. Three corrections to the picture as drawn

- **7.31σ is not one event.** It is roughly 500 events, each averaging about a third of a sigma
  (§6.8.7's anchors: Z₀ = 0.334 per event; a measured inter-RNG pair correlation over registered
  periods of ξ₀ = 4.26 × 10⁻⁵, or 5.4 × 10⁻⁴ if the same per-event signal is concentrated into one
  900-second window). Each event is a faint photograph; 7.31 is what stacking them gives. Any
  picture that explains a *visible* alignment is explaining something far larger than what is
  claimed.
- **Study 2's six families are not six emotions.** They are attention, emotion, geography, event
  type, human impact and surprise. Only one is about feeling, and it scores intensity, not valence.
  The LED colours map onto that one family's bundles (fear, grief, anger, joy), not onto the six.
- **The Ising model is statistical mechanics, not percolation theory.** Related — one model contains
  both as limits — but distinct.

### 4. Where the extraordinary part of the claim actually sits

The picture has three links, and they are not equally supported:

| Link | Status |
|---|---|
| event → people | ordinary; GDELT measures the coverage that carries it |
| people → people | emotional contagion, documented but weak |
| **people → detectors** | **the entire hypothesis**, and the link the picture sketches most lightly |

The word *field* is doing two jobs. The field that aligns people **exists in a mundane sense — it is
the news**. A field *produced by* aligned people that an RNG could pick up has no candidate in known
physics: the brain's magnetic field at the scalp is tens to hundreds of femtotesla, about a
billionth of Earth's, and falls off with the cube of distance. The GCP's own account of the name
says they never set out to measure electrical effects.

The useful conclusion is not that the picture is wrong. It is that the Ising picture should be used
to predict **statistics, not mechanism** — and its statistical predictions can each fail a test
whatever the mechanism turns out to be. That is the form in which the rest of this entry uses it.

### 5. The XOR mask, and what it does to this picture

A photodetector responding to light is a *field* model: the light pushes the raw bits. Each egg
applies a fixed alternating mask to its 200 raw bits before counting them, and that erases a push:
tilt every raw bit toward 1 and the flipped half tilts toward 0 by the same amount, leaving the
expected count exactly 100.

The bit-level simulation is recorded in `docs/phase6_diagnostics.md` 2026-09-17 §1 (30 eggs, 200
bits, 6,000 trials, alternating masks). Its content, as a picture:

- **A tilt that lasts a whole second is erased before the mask — including its correlation.** The
  count is 100 whatever the tilt, so a shared tilt gives two eggs nothing in common to vary on.
- **A tilt that changes bit by bit survives, but with a sign set by the masks.** Pairs whose masks
  agree correlate positively, pairs whose masks disagree negatively, and the two cancel in the
  network total. Only a pair-by-pair analysis sees it — Phase 5, Outcome 8 — and the proposal
  classes that route as instrumental.
- **Anything acting after the mask survives intact.**

The GCP reports a positive correlation *visible in the network total* at the one-second scale. Only
the "after the mask" rows produce that. This is Bancel's argument in full, and it bears directly on
the picture: **as drawn, the table of LEDs predicts a signal the hardware erases.** For the picture
to produce what is reported, the light has to act on the *recorded numbers*, at which point it is no
longer a detector responding to light — which is precisely where Bancel leaves field models for the
goal-oriented reading.

> **A correction that was made in the course of this discussion.** The first version of this answer
> said the mask "weakens" a physical influence acting before it. That was too weak: such an
> influence **cannot produce the reported pattern at all**, correlation included. The surviving
> version of the lead's picture treats the table's slow coherence as *a dial on how much of the
> eggs' recorded jitter is shared* — a coupling, not a light.

### 6. Hanbury Brown–Twiss: the right analogy, and where it breaks

What survives the mask is eggs fluctuating *together* with no change in their averages. The optical
instrument with that signature is the HBT intensity interferometer: two detectors far apart, average
counts unchanged, fluctuations correlated. So the detector in this picture has to sense **coherence,
not brightness**.

Three things the analogy gives, in order of usefulness:

1. **The shape carries over.** Averages fixed, fluctuations correlated, is what the GCP reports.
2. **Its sharpest lesson: a perfectly steady source gives no correlation at all.** HBT works on
   chaotic light; a laser shows none. *"Everyone steadily purple for hours"* is the laser. At most
   it moves averages — and the mask erases those. Correlation requires the shared state to **jitter
   in step at one-second resolution**, and anything that survives the mask physically has to jitter
   at the *bit* rate. A population's emotions do not plausibly do either.
3. **Where it breaks.** In HBT the shared fluctuation is physically present in the light arriving at
   both detectors. In an egg, the mask sits between any physical influence and the recorded number.

### 7. Coherence and a push live on different coordinates — exactly

This is the part of the discussion that turned out to be a theorem rather than an analogy, and it is
the reason the picture had protocol consequences.

Each §5.1 signature coordinate is a word in four letters: two time channels and two path channels
(lead and lag). Flip the sign of the network path and a word flips sign exactly when it contains an
odd number of *path* letters. Checked on the real feature map: all 1,364 coordinates at L = 5 behave
this way, **682 flipping and 682 not** (`docs/phase6_diagnostics.md` 2026-09-17).

- **Coherence has no preferred direction.** Flipping the path leaves its statistics unchanged, so
  every sign-flipping word averages to zero with or without the effect. Coherence can only move the
  non-flipping words. This is exact, not approximate.
- **A push has a direction**, and at small sizes moves only the flipping words.

So "coherence, not brightness" is not a metaphor here: the two effects occupy **disjoint sets of
coordinates**, and the feature already separates them. What it does *not* separate them by is
**level** — every level above 1 contains both kinds of word, and a level *share* adds them together.
That gap is what the 2026-09-18 amendments went on to close (§11).

### 8. Paramagnet or ferromagnet — and why the distinction is testable

**As drawn, the table is a paramagnet, not a ferromagnet.** The news acts on each person directly;
there is no coupling between neighbours in the picture as stated. People line up only while the
field is on.

A ferromagnet needs contagion between neighbours, and that changes the observable predictions:

| | Prediction | Where the project would see it |
|---|---|---|
| **Paramagnet** | signal rises and falls with coverage | Study 2's attention family, and the salience sweep as a dose-response curve |
| **Ferromagnet** | effect amplified; mood outlasts the coverage; alignment can appear with **no event at all** | the last case is Phase 4's Outcome 5 — anomalies matching no event |

Either way the picture predicts a **shape in time**: alignment sharpest as the news breaks, fading
as people's own circumstances pull them apart again. And because each pipe sees a whole block of
LEDs, the matrix of egg-egg correlations is a *blurred copy* of the matrix of person-person
correlations — which is why a random-matrix reading of that matrix is the natural tool, and what
Phase 5's spectral summaries (off-diagonal mean, spectral radius, participation ratio) are for.

### 9. What the picture implies for the three studies

**(a) Under this picture, Study 1 is not the decisive test.** "Aligned for hours" is Bancel's field
reading, and the pre-registration already says a Study 1 null says nothing against it: §6.8.7 and
§7.8-A4 bracket the total detectable signal at about 7σ if the effect is concentrated inside the
analysed window, but only about 0.6–1.3σ — below detection — if it is spread evenly over the event.
A peak at the moment the news breaks, missed by windows not aligned to it, falls under A2 and A4
together. All of that was written before any data, so it is not an after-the-fact excuse.

**(b) The pipes break a premise in the protocol — and this is still open.** Outcome 9 ("consistent
with electromagnetic coupling") is declared when §6.9.2 (population near the egg) and §6.9.3 (event
category) both fire. §6.9.3's locked interpretive-scope paragraph justifies the EMI attribution on
the grounds that *"a consciousness effect has no clear reason to scale with population proximity to
the egg"*. **The lead's pipes supply exactly that reason.** Under this picture a real effect would
fire both tests and be labelled the mundane explanation. Nothing in the archive cleanly separates
them: the spectral test cannot reach mains frequencies at one sample per second, and the successor
design's answer is to log electromagnetic conditions at each node. The likely honest fix is a
disclosure that the premise is model-dependent, in the same form as the existing disclosure for the
goal-oriented alternative. **No text has been changed; it is the lead's call** (§12).

**(c) Study 2 fits the picture naturally.** GDELT is a second camera pointed at the LED table — it
photographs the coverage, a stand-in for the colours, not the LEDs. Sweeping the salience cutoff is
the dose-response curve. The arm comparing uniform against clustered inter-egg correlation is a test
of the pipes. And the "travelling front" question, deferred to future per-egg instruments, is the
buoy wave restored to the right medium: a wave moving through the *population* as news spreads and
as day moves around the planet, not through the space between eggs.

### 10. The prediction ledger

What the picture commits to, and what could refute each item. This is the part worth keeping: a
picture that cannot lose anywhere is not doing work.

| # | Prediction of the picture | Would be refuted by |
|---|---|---|
| 1 | The effect is **correlational**, not directional — coherence survives the mask, a push does not | a directional §7.6 reading (Outcome 12) at a scale where it can fire |
| 2 | The shared state must **jitter at the one-second scale**, not merely persist | a persistent, slowly varying excess — which §7.6's persistence conjunct (2026-09-18) now separates, and §7.8-C2's lag reading (2026-09-19) resolves further |
| 3 | Effect size **tracks attention/coverage** (paramagnet) | flat response across Study 2's salience sweep |
| 4 | If contagion matters (ferromagnet), alignment **outlasts coverage and can occur with no event** | Phase 4 Outcome 5 finding nothing — though see the Phase-4 power problem, §12 |
| 5 | Egg-egg correlation is a **blurred copy** of a population structure — so it is **not spatially uniform** | Study 2's correlation-structure arm (`proposal_study2.tex` §pipeline-structure) reading *uniform* on its two pre-named discriminants, rather than clustered |
| 6 | Emotions are colours, and a **photoelectric detector has a threshold frequency** — taken literally, eggs would respond to some emotions and not others | the GCP pools celebrations with tragedies and reports both; §6.9.3's category stratification is where this is visible |

Prediction 6 is the one the lead's choice of instrument smuggles in. It is worth keeping in view
precisely because the literal reading is almost certainly *not* what was intended — but it is what a
photodetector does.

### 11. What this discussion changed in the repository

The picture is interpretive; its consequences were not. Audit trail, in order:

| Record | What it settled |
|---|---|
| `docs/phase6_diagnostics.md` 2026-09-17 | the XOR bit-level table; the 682/682 sign-flip parity; §7.6's directional region unreachable at GCP scale; a sign-mixed push reading as *correlational* |
| `docs/phase6_diagnostics.md` 2026-09-17 (second entry) | the three exact level-2 identities (D², Q, C), the persistence share π, and what the correlation label is to mean |
| `docs/preregistration_design_notes.md` 2026-09-17, 2026-09-18, 2026-09-18 (second entry) | the three rebuild proposals — directional region, persistence conjunct, lag reading — each with its threshold fixed by argument and its verification pre-committed |
| `docs/amendments.md` 2026-09-18 | §7.6's directional region re-based on the sign-flip parity |
| `docs/amendments.md` 2026-09-18 (second entry) | §7.6's correlation region gains the one-second timescale conjunct |
| `docs/amendments.md` 2026-09-18 (third/fourth entries) | Outcome 4 given its own leaf; §6.6 discloses what the Phase-4 scan can see |
| `docs/amendments.md` 2026-09-19 (second entry) | §7.8-C2's lag reading — flat versus decaying persistence |

Two claims made during the discussion were **withdrawn in the course of it**, and both are recorded:
the mask "weakens a pre-mask influence" (§5 above), and a "≈6×" size limit that supposedly protected
the correlation label from a sign-mixed push. The second was wrong on units — the GCP's 0.334 is a
*netvar* figure, so the matched push is 0.0229σ per egg, 11× larger, at which size a sign-mixed push
gives Test A about **10.5×** the signal at the 80%-power point and would have been labelled
correlational. That is why the correlation branch was amended and not merely disclosed.

### 12. Open threads

1. **Outcome 9's premise (§9b above).** The picture supplies the "clear reason" §6.9.3 says does not
   exist. Owner decision; nothing edited. Per the project's standing rule, an E1 that contradicts
   binding protocol goes to the lead with evidence and options before any edit.
2. **Prediction 4 depends on a Phase 4 that currently has no power** at the GCP's reported size
   (`docs/phase4_diagnostics.md` 2026-09-19). Whatever the Phase-4 verdict is, it decides whether
   the ferromagnet arm of this picture is testable *in this project* at all.
3. **The picture's own next questions** — the lead has follow-up ideas to raise once the Phase-4
   verdict is settled. They belong in this file as the next dated entry.

---

*Conventions for later entries: date the heading; attribute the picture; state plainly what is
interpretation and what is measured; cite every number to a dated diagnostics entry rather than
restating it here; and when something said earlier turns out to be wrong, correct it in place with
the correction visible, never by deletion.*
