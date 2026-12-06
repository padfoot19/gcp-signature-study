# Event-Category Coding Rubric (§6.9.3)

> **STATUS: pre-lock, round 2 (2026-12-07).**
> This file is the coding rubric the pre-registration (§6.9.3, §11) reserves for
> the double-coded event-category assignment. No module reads it: the raters
> apply it, and the battery runner reads their locked coding. Round 1 of the
> tuning coding ran against its version `6496090e…` and read κ = 0.358, below
> §9.4's 0.6 (`docs/alternatives_diagnostics.md` 2026-12-07). This version is the
> one sharpening §9.4 allows (`docs/amendments.md` 2026-12-07): four boundaries,
> each marked "the owner, 2026-12-07". Both raters recode the tuning events under
> it once. It is frozen at OSF lock-in.

---

## 1. Purpose

Each registry event is assigned exactly one **event category**, used by the
§6.9.3 broadcast-coordination battery test to stratify the headline Test-A
effect by event type. The category is a coordinate of the §7.7 sociological-EM
mechanism signature (Outcome 9); it is **not** itself a consciousness/EMI
adjudication (see §6.9.3 "Interpretive scope (locked)": event-category variation
is *consistent with* broadcast-mediated EMI but does not uniquely indict it).

The rubric exists so that the assignment is **reproducible and blind**: two
raters, working only from registry metadata and only from the rules below,
should reach the same category for the same event without seeing any analysis
output.

## 2. Coding inputs (and only these)

Coding uses **registry metadata only** and is **blind to all main-set outcomes**
(§9.4: "Coding uses registry metadata only and is blind to tuning-set
outcomes"). The permitted inputs, per event, are the GCP Hypothesis Registry
fields (`https://global-mind.org/pred_formal.html`, snapshot pinned at lock-in):

- the event **description / title**;
- the event **date(s)** and window(s) (Begin/End; see also
  `configs/event_window_overrides.json` for parse-repaired windows);
- the registry **recipe** and **statistic** annotations;
- publicly-verifiable **facts about the world event itself** (what happened,
  whether it had a scheduled globally-broadcast moment) — established from
  general reference sources, **not** from GCP result pages.

Explicitly **out of bounds:** any GCP per-event Z / p / effect size, any ranking
or "significant events" list, any figure or table derived from the archive.

**What a rater identifies (the owner, 2026-12-07).** The world event the registry
title names, on the window's date or within a day of it, from general reference
sources. The window's hour matters only where rule 1 asks whether a scheduled
moment falls inside a window, and for the multi-window and aftermath heuristics
below. A short title is not by itself a reason for `unclassifiable`: that is
coded for sparseness only when no world event matching the title can be found.

## 3. Category set

The four categories are locked by §6.9.3; only their operational decision rules
are draftable here.

| Category | One-line definition (§6.9.3) |
|---|---|
| `broadcast_synchronous` | high **simultaneous live global audience at a scheduled moment** |
| `diffuse_onset` | emotional impact **propagating over hours** without a single synchronous broadcast moment |
| `scheduled_low_broadcast` | **anticipated** events **without** intense simultaneous live broadcast |
| `unclassifiable` | not cleanly assignable; **excluded** from §6.9.3, retained in §6.1–§6.7 |

## 4. Decision rules (apply in order; first match wins)

Apply the tests **top to bottom**; assign the first category whose gate is met.
The ordering encodes the discriminating axis: *is there a single, scheduled,
simultaneously-broadcast moment?* → *if not, is onset diffuse or was it a
scheduled low-broadcast observance?*

1. **`broadcast_synchronous`** — assign iff **both**:
   - (a) the event has a **single scheduled moment** (a fixed clock time known in
     advance, not an onset that could happen at any hour), **and**
   - (b) that moment carried a **large simultaneous live global broadcast /
     streaming audience** (television, radio, or streamed live to a mass
     audience at that instant).
   *Prototypes (§6.9.3):* major sporting finals (World Cup / Olympics finals &
   opening ceremonies), state/royal ceremonies (funerals, weddings,
   coronations, inaugurations), televised spectacles, synchronized New Year
   broadcasts.
   *The bar in (b) is judged, not counted (the owner, 2026-11-20).* The rater
   asks whether the moment's live audience was of the prototypes' kind, and
   codes `unclassifiable` when unsure. No audience figure is required: most
   events have none, and a numeric bar would empty the category. The κ gate
   (§5) tests whether the judgement is reliable.
   *"Global" (the owner, 2026-12-07):* a mass live audience in many countries at
   once, of the prototypes' kind. A live audience mainly in one country, however
   large (a national legislative vote, a national sporting record), fails (b), and
   the event is `scheduled_low_broadcast`.
   *Rolling observances (the owner, 2026-12-07):* an observance that falls at each
   time zone's own scheduled moment, such as New Year's midnight, meets (a) and (b)
   when each of the event's windows brackets a zone's scheduled moment that was
   watched live en masse there (a midnight countdown broadcast). The audience in (b)
   is read across the zones together. This follows §6.9.3's prototype "synchronized
   New Year broadcasts". A rolling observance whose windows bracket no such moment
   is `scheduled_low_broadcast`.

2. **`diffuse_onset`** — assign iff the event's impact **spread over hours as
   news propagated**, with **no single pre-scheduled synchronous broadcast
   moment** at onset. The onset time is typically **unpredictable** (it "could
   have happened at any hour").
   *Prototypes (§6.9.3):* sudden disasters (earthquakes, tsunamis), attacks
   (terror events), unexpected deaths announced and absorbed over hours.
   *A scheduled moment is never diffuse (the owner, 2026-12-07):* an event whose
   clock time was known in advance (a vote, a verdict, a market close, a
   meditation or ceremony at an announced time) is never `diffuse_onset`, even
   when its outcome was uncertain or its impact spread over hours afterwards. It is
   `broadcast_synchronous` if rule 1 holds, and `scheduled_low_broadcast`
   otherwise. `diffuse_onset` is for surprises.

3. **`scheduled_low_broadcast`** — assign iff the event was **anticipated /
   scheduled** (rule 2 fails — onset was *not* a surprise) **but** lacked an
   **intense simultaneous live mass broadcast** (rule 1(b) fails).
   *Prototypes (§6.9.3):* eclipses and other astronomical events, pre-planned
   global meditations / synchronized intention events, distributed religious
   observances (a holy day observed across time zones rather than at one global
   instant).

4. **`unclassifiable`** — assign iff none of 1–3 cleanly applies, **or** the two
   raters cannot agree (see §5). Also the default for an event where no world
   event matching its registry title can be found ("What a rater identifies", §2).
   `unclassifiable` events are **excluded from §6.9.3** but **retained** in the
   §6.1–§6.7 headline analysis.

### Tie-break / boundary heuristics (draft — the parts most likely to move at review)

- **Rolling observances** (a New Year across time zones) → rule 1's rolling
  clause. *(Until 2026-12-07 this read: "`broadcast_synchronous` if a single
  instant dominates the audience; otherwise `scheduled_low_broadcast`". That
  contradicted §6.9.3's prototype "synchronized New Year broadcasts" and split the
  raters on every rolling window in round 1.)*
- **A scheduled event that *becomes* a mass-broadcast breaking story**
  (anticipated, but a surprise development draws a live global audience) → judge
  by the **registered window**: if the window brackets the scheduled moment →
  `scheduled_low_broadcast`/`broadcast_synchronous` per rules 1/3; if it brackets
  the surprise development → `diffuse_onset`.
- **Aftermath / memorial windows** for a sudden event (a vigil days later)
  → treat by the *window's* event: a scheduled memorial service broadcast live
  is `broadcast_synchronous`; a diffuse period of mourning is `diffuse_onset`.
- **Sporting events without a globally-simultaneous audience** (regional-only
  broadcast) → `scheduled_low_broadcast` (fails rule 1(b)'s *global* clause).
- **When genuinely balanced between two categories → `unclassifiable`** rather
  than a coin-flip. Do not force a borderline event into a substantive category.
- **A multi-window event** (one registry event with several windows, e.g.
  id 351's 11 days; 15 of the main set's 465) **takes one category if every window
  meets the same rule** — a series of daily meditations is
  `scheduled_low_broadcast` — **and is `unclassifiable` otherwise** (the owner,
  2026-11-20).

## 5. Double-coding protocol & the κ gate (references — not re-specified here)

This rubric is applied under the protocol locked in §6.9.3 and §9.4; it does not
restate or modify it:

- **Two independent raters** code every event from registry metadata **before
  main-set unblinding**: the owner (rater A), and a language model, Claude
  (rater B), run as a fresh agent given only this rubric and the coding sheet,
  its codes sealed by SHA-256 before the owner submits the same events
  (`docs/amendments.md` 2026-12-05, third entry;
  `docs/auxiliary/event_category_model_rater.md`). *(It read "a second person
  the owner names" (the owner, 2026-11-20) until no second person could be
  found before registration. Two sessions of one language model stay ruled
  out, since their κ would measure one model's agreement with itself.)* Each
  codes alone, without seeing the other's codes; the result is frozen in
  `data/auxiliary/event_category_locked.csv` (§6.9.3, §11).
- **Disagreements** are resolved by the pre-specified default: **assign to
  `unclassifiable`** (§6.9.3). Raters do **not** negotiate a substantive
  category post hoc.
- **Reliability gate (§9.4):** inter-rater **Cohen's κ** is computed on the
  tuning-set events. If **κ < 0.6**, this rubric is **sharpened and the events
  recoded once** before lock (§10 contingency); the final κ is reported. If κ
  remains < 0.6 after the single re-code, §6.9.3 is **demoted to exploratory**
  and Outcome 9 routes per §7.7/§10. Round 1 read κ = 0.358
  (`docs/alternatives_diagnostics.md` 2026-12-07); this version is the
  sharpening, and round 2 is the one recode.
- The rubric is committed and SHA-tracked as a locked auxiliary artifact (§11).

## 6. Coding record (per event, for the frozen CSV)

For auditability each event's row should carry, beyond the assigned category:

- `event_id`, `category`, `rater_A`, `rater_B`, `agreed` (bool);
- `rule_matched` (1–4, the first-match rule that fired);
- a one-line free-text `justification` citing the registry description and the
  scheduled-moment / broadcast facts used;
- `resolved_to_unclassifiable_by_default` (bool) for disagreements.

*(Schema illustrative — the exact `event_category_locked.csv` columns are fixed
at coding time, not by this draft.)*

---

**Open questions for review (do not resolve unilaterally):**
1. ~~The "*global* simultaneous audience" threshold in rule 1(b)~~ — **decided
   2026-11-20 by the owner:** judged against the prototypes, `unclassifiable`
   when unsure (rule 1).
2. ~~Handling of **multi-window** events~~ — **decided 2026-11-20 by the
   owner:** one category if every window meets the same rule, else
   `unclassifiable` (boundary heuristics).
3. ~~Four boundaries that split the raters in round 1~~ — **decided 2026-12-07
   by the owner** (§9.4's sharpening): a rolling observance by each zone's moment
   (rule 1); "global" as many countries at once (rule 1); a scheduled moment is
   never diffuse (rule 2); the named event identified by date, and
   `unclassifiable` for sparseness only when none can be found (§2, rule 4).
4. Whether `scheduled_low_broadcast` should be split (astronomical vs
   meditation/observance) — §6.9.3 keeps them together; flagged only. Not put to
   the owner: §6.9.3 locks the four categories, so a split would be an
   amendment.
