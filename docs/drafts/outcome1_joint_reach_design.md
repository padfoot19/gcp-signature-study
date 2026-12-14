# Outcome 1 measured jointly: the design and cost of one run (draft, 2026-12-07)

**Status.** This is a draft for the owner and binds nothing. Run so far: the sizing probe
(`scripts/study1_outcome1_joint_probe.py`), on the workstation, and its tests; then, after the
owner chose the 400-replicate pass, the joint driver's 3-replicate pilot on Atlas (Part 9). The probe reads no archive file. It uses the 465-event calendar
(`calendar_465_events.json`, sha256 `6fac79fc…`, the pin `MAIN_SET_CALENDAR_SHA256`) and synthetic
draws. Branch `s1-outcome1-reach`, from `main` at `d17d4f41`.

**Numbering.** "§" always names a section of the pre-registration. This note's own sections are
"Part 0" to "Part 10".

**The question.** Outcome 1 (§7.4) needs Phase 3, Phase 4 and Phase 5 to agree on one event set.
Their rates under a true effect have been measured, but never on the same replicate:

- Phase 3 and Phase 5, with the gate and the §7.6 locus, were measured by the parity tree (R35), with
  Phase 4 taken as present and as absent (register S13).
- Phase 4 was measured by the M3/M4 harness on the 409-event calendar (phase4 2026-10-09).

The owner asked for one run that measures how often Outcome 1 is reached under today's rules. The
same injected effect drives both phases, at the claimed size. This note gives the run's cells and
core-hours before anything is submitted.

## Part 0 — The answer in brief

- **Cells.** Two shapes (`window`, `spread`) at two sizes (1× the claim, and ρ\* = 0.757× of it),
  plus a null cell. All at N = 30, on the 465-event calendar, with 1,100 replicates. Every cell
  reads the same replicate, which gives ±0.03 at 95% on any rate.
- **Cost.**
  - The full run is **12,900–14,300 Vanda core-hours** (Part 5).
    - Phase 3 costs ≈ 9.5 core-h a replicate. This is the parity tree's recorded step times,
      rescaled to these cells, with the ρ\* cells charged as 1× cells.
    - Phase 4 costs ≈ 2.2–3.5 core-h a replicate, measured by the probe at full size: the null
      scored once, and four cells each refitted and re-scored.
  - A first pass at 400 replicates (±0.05) costs 4,700–5,200 core-h.
  - A 3-replicate pilot (≈ 40 core-h) comes before either.
  - The run is 16 whole-node jobs of 72 replicates, about 15 h each: about 2.5 days at four jobs
    at once, or about 10 days one at a time.
  - Queue: `auto_free` costs nothing, but it has a per-user running-job limit and was short of
    nodes on 2026-12-06. CFP05 cannot hold the full run: about 14,100 on 2026-11-30, before the
    §9.5 pilot's debits.
- **Build.** About 1,000 new lines and 450 lines of tests: a new driver that reuses the parity tree
  and production's Phase-4 code, after one seam is cut in `run_set`. The new piece is an
  archive-keyed source:
  - one synthetic network archive a replicate, planted per cell;
  - per-egg data derived from it, by Matheron's rule, wherever Phase 3 reads.
- **Reading rule** (Part 4, fixed now). The headline is the Outcome-1 rate per cell, with Wilson
  intervals. Beside it go the Phase-3/5 and Phase-4 rates, their product, and the dependence Δ.
  Three statements are worded in advance. Validity checks are read first. No cut moves on the
  result.
- **Effect-model assumptions** (Part 1.4). Six are flagged as uncertain:
  - the excess adds where events overlap;
  - baselines sit at whole-week shifts, standing in for §4.5's matcher;
  - the data are Gaussian throughout;
  - Phase 5 and Test C use the tree's stand-ins;
  - the floors are the provisional ones at c = 0.5;
  - `spread` at ρ\* is read as the same multiple of the claim.
- **Unreachable by construction?** At the claimed size, no.
  - Every conjunct is jointly satisfiable. The measured marginals are 0.82–0.84 for Phase 3/5 and
    0.53–0.75 for Phase 4, and no precedence rule pre-empts Outcome 1.
  - At ρ\*, Outcome 1 is bounded well below one half **by construction**. Each effect-size floor is
    its statistic's median at its reading's own 80%-power point. Phase 4 at 0.757× is at roughly
    0.35–0.5 by interpolation; that figure is not measured.
  - Three things outside the run demote a phase that Outcome 1 needs, whatever the data hold
    (Part 7.3): the §6.8.1/§6.8.2 Phase-5 arms, the §6.8.5 re-run owed on the 465-event calendar, and
    §7.7's battery rule.

## Part 1 — The effect model

### 1.1 One archive, read by every phase

Each replicate draws one synthetic main-set archive: the per-second network z on 5,844 days. Each
14-day chunk is drawn from its own seed, so any second can be drawn again without the rest. A cell
plants its effect by scaling every second:

> Z_c(t) = √(1 + a_c(t)) · Z₀(t), with a_c(t) = (N − 1) ρ_c(t), the netvar excess.

This is M3's netvar plant, and in law it is exactly generator (ii) at network level. Phase 4 scans
Z_c.

Phase 3, Phase 5 and the gate read per-egg data. Wherever they read, at every second, the per-egg
values are derived from the archive by Matheron's rule:

> z_i(t) = Z_c(t)/√N + √(1 − ρ_c(t)) · (ε_i(t) − ε̄(t)), with ε i.i.d. N(0, 1).

Here ε is keyed by the archive second and is shared across cells (common random numbers). Three
things follow:

- Σ z_i/√N = Z_c exactly.
- The conditional covariance given Z_c is (1 − ρ)(I − 11ᵀ/N).
- So the egg vector's joint law is generator (ii), (1 − ρ)I + ρ11ᵀ.

The probe checks all three (`derive`, 10⁶ seconds at ρ = 50 ρ_w):

- the residual of the sum is 2.7×10⁻¹⁵;
- the mean off-diagonal covariance is 0.02725 against ρ = 0.02715;
- the diagonal is 0.9997.

The tests check the same three against the law at ρ = 0.3. A derivation without the centring fails
them.

**What this buys.** Phase 3 and Phase 4 read the same planted seconds. Their nulls also read the
same unplanted ones:

- The period rule's shadows are whole-week shifts of the event's own tiles.
- §6.6's null is the whole calendar shifted by whole weeks.
- §4.5's central baselines share the event's weekday and time of day.

So any dependence between the phases, positive or negative, is measured, not assumed away. The
lock-in reminder's products (Outcome 1 ≈ 0.42 on the window shape) assumed it away.

### 1.2 Shapes and sizes

These are the same shapes the tree and the Phase-4 harness use, with one placement corrected.

- **`window`.** ρ = m · ρ_w(30, 900) in the 900 s §5.3 analyses. Those are the median-second
  window's centred T-window, starting ⌊L/2⌋ − 450 s after the window's start (production
  `centred_window_start`, used as the oracle in the tests). The excess is a = m · Z₀√(2/900), the
  same for every N.
  - The M3/M4 harness planted this shape at the first window's centre, which cost 0.002–0.003 of
    power (phase4 2026-10-09). Here it sits where §5.3 and §6.6's `central` rule read.
- **`spread`.** ρ_e = m · ρ_w(30, S_e) on every registered second of event e, where S_e is the
  event's registered seconds. The excess is a_e = m · Z₀√(2/S_e).
  - This is the per-event budget Z₀ spent evenly over the registered period. It is the same as the
    tree's `rho_block` and the harness's `effect_parameter`.
  - On the calendar, ρ_e runs from 1.8×10⁻⁵ to 2.1×10⁻³, with median 1.1×10⁻⁴ (≈ ρ_w/5).
- **Sizes.**
  - m = 1 is the claimed size.
  - m\* = ρ\*/ρ_w = 4.11/5.43 = 0.757 is §9.2's ρ\*, where the central reading's power crosses
    0.80. It is applied to both shapes as a multiple of the claim. The period floors sit at 0.708 of
    the claimed spread, so at 0.757 the period statistics are a little above their floors' medians.
  - The excess is the same at every N, so **Phase 4's half of a replicate does not depend on N**.
    An N cell adds only Phase-3 cost (Part 3, optional cells).

### 1.3 What the calendar says about the construction

The probe's `calendar` step counted these on the 465-event calendar; its record is in the
appendix:

- **Events overlap.** 1,347,120 of the 19,609,445 registered seconds (6.9%) belong to two or more
  events, and 1,345,020 tile-seconds are shared between two events' tile schedules.
  - The tree drew every event's blocks independently.
  - Here, overlapping events read the same seconds, and the excess adds where they overlap. This is
    how the harness's `effect_segments` adds it; the assumption is flagged below.
- **Shadows overlap each other.** The probe used production's `shadow_weeks`, with every day held.
  Of the 104,557,500 shadow tile-seconds, 16,535,113 are covered by two or more events' shadow
  schedules. That is 19% of the 86.3 M-second union.
  - The tree drew each event's shadows independently, so the period rule's block null has never
    been read with shared shadows.
  - The null cell reads it here for the first time. This is a by-product, not the question.
- **No shadow touches an event's tiles** (0 seconds shared). Shadows are admissible against every
  registered window, so no shadow carries the effect.
- **Event #223 has fewer than five admissible shadows** and is read by the central rule only, as
  production reads it.
- **What a replicate reads.** Phase 3 reads ≈ 1.26×10⁸ seconds a set (tiles with their 120-s
  margins, and their shadows), plus 4.2×10⁶ seconds of central baselines. That is a quarter of the
  5.05×10⁸-second archive.

### 1.4 The assumptions, against the register

| | Assumption in this run | Register row | Status here |
|---|---|---|---|
| J1 | Devices are ideal; under no effect each egg-second is N(0, 1) | S1, P3 | Kept, **in Gaussian form** (J5) |
| J2 | The effect is generator (ii): one common factor a second, nothing carried between seconds | S2 | Kept |
| J3 | The size is the claim (Z₀ = 0.334 per event) or ρ\*'s multiple of it | S3 | Kept; ρ\* added for `spread` as a multiple (**uncertain**: no registered text defines ρ\* for a spread) |
| J4 | Two shapes: the analysed 900 s (`window`), or every registered second (`spread`). The excess **adds where events overlap** | S4 | Kept; the overlap rule is new (**uncertain**: 6.9% of registered seconds) |
| J5 | **Gaussian throughout**: events, shadows, baselines and the archive | S11, P3 | **Moved.** S11's splice (Gaussian events, integer baselines) is visible to the scan (phase4 2026-09-27, R18), so it is removed, not kept. Binomial discreteness is not modelled (**uncertain**, but R18 finds Tests A and Phase 5 blind to the marginal) |
| J6 | Baselines and shadows are the archive's own null seconds at their positions. Shadows follow production's `shadow_weeks`. Central baselines sit at **random admissible whole-week shifts** of §5.3's window inside the main set | S6 | **Moved**: no longer fresh draws. The matcher's ±1 h time-of-day tolerance and its coverage criteria are **approximated** (inert at 30 complete eggs; **uncertain** for the weekday-and-hour coupling with §6.6's null) |
| J7 | Thirty eggs, the same thirty, every second | S7, S8 | Kept (the archive has no gap: `held_days` is every day, so §6.6's floor of 1 and the Phase-5 degenerate-window amendments are inert) |
| J8 | Every event carries the same budget | S5 | Kept |
| J9 | Production's features and statistics; acquisition and §4.5 matching not run | S12 | Kept |
| J10 | **Phase 4 is run**: production's exact 44-dimensional kNN-Mean (k = 50) on the holdout's variance norm, its keep mask, the H field and §6.6's min-p under 834 whole-week shifts, on the replicate's own archive | S13; the register's section 6, "Phase 4 run on the same replicate" | **Moved**: both entries are discharged by this run |
| J11 | The corpus and norm are **refitted on each planted archive**, as production fits the holdout, event windows included. M3's shortcut is read beside it: touched windows re-scored against the null corpus | P5 | New. The probe measures the two readings' difference (Part 5.2) |
| J12 | Test C's p is from the pooled null; Phase 5 is standardised pooled | S14; amendment 2026-11-27 | Kept (**uncertain**). The amendment states the pooled triples equal the per-window construction under one affine map at 30 eggs and complete data. Not re-measured |
| J13 | The gate's integrity metrics are uniform draws | S15 | Kept |
| J14 | The floors are the provisional pre-lock values at c = 0.5: central 2.587×10⁻⁴, 0.540, 2.239×10⁻³; period 4.528×10⁻⁶, 7.403×10⁻⁶, 0.5241, 1.437×10⁻³ | S10 | Kept (**uncertain**: re-measured at lock if c or N_cal changes, §9.2) |

## Part 2 — What exists, what is missing, how big the build is

### 2.1 Reused unchanged

- **Phase 3, Phase 5, the gate and the locus.** `scripts/study1_parity_tree.py` at `6ec047a` (R35's
  pin) and its stage-2 and tree modules: `run_set`, `schedule_stats`, `central_stats`,
  `central_phase5`, `period_phase5`, Test C, Test D via production `test_d._perturbed_span`, the
  gate, `locus_row`, and the per-cell classification with Phase 4 taken both ways.
- **Phase 4.** Production `gcpsig.controls.phase4_knn_archives`:
  - `monomial_block_sums`, `feature_span`, `window_z`, `whitener`, `knn_scores`, `archive_scores`;
  - `phase4_fields.production_keep_mask` and `score_frame`;
  - `gcpsig.anomaly.enrichment`: `build_aggregate_score_field`, `aggregate_enrichment`,
    `aggregate_event_arms(...).headline`.
- **Geometry.** Production `period_rule.schedule_tile_starts` and `shadow_weeks`,
  `eventset.matching.Occupancy`, `paths.window.centred_window_start`, and `load_calendar` with its
  pinned sha.
- **Outcome assembly.** Production `supervised.outcome.assemble_base_outcome` (`OutcomeInputs`
  takes `phase4_enrichment: bool`).
- **The probe's own pieces.** `chunk_seconds`, `null_block_z`, `planted_block_z`, `effect_segments`
  and `derive_eggs`. They are tested (10 tests; five planted faults each caught).

### 2.2 Missing

| | Piece | Lines (est.) |
|---|---|---|
| B1 | **Archive-keyed source.** The replicate's archive, planted per cell. Per-egg float32 trial sums at any absolute second range, by `derive_eggs`, with ε keyed by (replicate, hour) so only the read seconds are drawn | 150 |
| B2 | **Absolute geometry.** Each plan block mapped to its archive second, through production's tiles. Shadow j is the j-th nearest admissible week (`shadow_weeks`, every day held). Ten central baselines an event at random admissible whole-week shifts (J6). Test D's moved blocks read through the margins as the tree reads them | 150 |
| B3 | **The seam in `run_set`.** The tree draws through `block_stream` and `baselines` inline. Cut one `Source` argument whose default is today's draw, and check the cut byte-identical against a stored R35 record | 100 changed |
| B4 | **Phase 4 a replicate.** The null scored once. Per cell: plant, exact refit, re-score, `aggregate_enrichment`, the carrying rule, and M3's shortcut beside it (the probe's `phase4` step, kept) | 120 |
| B5 | **Outcome.** `assemble_base_outcome` with `phase4_enrichment = p < 0.01` on the cell's own archive. Both the base outcome and the tree's two candidates are recorded | 60 |
| B6 | **Plan, task table, record, compose, the Part-4 reading in code, and a PBS job file** (auto_free or CFP, whole-node, 72 replicates a job, PACK index) | 350 |
| B7 | **Tests** | 450 |

For B7, the oracles are named in advance:

- the tree byte-identical under the default `Source`;
- the derivation identity at every block a pilot replicate reads;
- block positions against production's `schedule_tile_starts`, `shadow_weeks` and
  `centred_window_start`;
- Phase 4's p against production on stored scores;
- the compose run on the **real** task table, with fake rows (memory: compose the real task table);
- the reading rule worked by hand on built records.

**Size.** About 1,000 new lines, 100 changed in `study1_parity_tree.py`, and 450 lines of tests. One
build agent can do it, with a Vanda gate and a 3-replicate pilot before the run. It needs no change
to `src/`.

## Part 3 — Cells and replicates

| Cell | Shape | m | ρ in the analysed 900 s (N = 30) | Phase 4 | Purpose |
|---|---|---|---|---|---|
| `null` | — | 0 | 0 | the null archive | Outcome 1's joint false-positive rate; §6.6's level on the 465-event calendar; the period rule's level with shared shadows |
| `window_1` | window | 1 | 5.43×10⁻⁴ | planted | Outcome 1 at the claim, central-carried |
| `spread_1` | spread | 1 | ρ_w(30, S_e) | planted | Outcome 1 at the claim, period-carried |
| `window_star` | window | 0.757 | 4.11×10⁻⁴ (ρ\*) | planted | at the floors' 80% point |
| `spread_star` | spread | 0.757 | 0.757 ρ_w(30, S_e) | planted | likewise |

- **Replicates.** All five cells read every replicate, with one archive and one ε, so the cells are
  paired.
  - With **1,100 replicates**, a rate's 95% Wilson half-width is at most 0.0295 (at 0.5), and 0.021
    at 0.15.
  - With **400 replicates** it is at most 0.049. This is offered as a cheaper first pass.
- **N.** The core is N = 30, the registered N_cal. The optional cells are `window_1` and
  `spread_1` at N = 10 and again at N = 65, with 400 replicates each. They reuse the core's Phase-4
  half exactly, because the excess does not depend on N. Their Phase-3 cost is **unmeasured**: an N = 65 cell is roughly 2.5×
  an N = 30 cell (65 egg leave-outs in the gate, 2,080 Phase-5 pairs), and N = 10 about half. A
  pilot would price them.
- **Not proposed.**
  - `hour` at 1×. Phase 3 reaches a positive verdict on only 0.130 of its sets (R35), so Outcome 1
    there is bounded by 0.13 from the records.
  - The structured background (year terms and bursts). It needs P2's structure in the archive and
    in the per-egg data alike. It would be a second family at about the same cost again, and the
    owner can add it later.

## Part 4 — The reading rule (fixed before any replicate)

This is a **dated measurement**. It will be recorded as a dated entry in
`docs/phase6_diagnostics.md` with a register entry, and it **moves no cut, floor, rule or Phase-4
parameter**. A change it prompts is a separate dated amendment, argued after the mechanism is
diagnosed.

**V. Validity checks, read first.** A run that fails one is reported as failed, not read.

- **V1.** Every replicate's record holds all five cells and every step. Each cell's Phase 4 reports
  834 shifts and the headline's 429 events.
- **V2.** On the pilot's replicates, the derived eggs sum to the archive's network z at every
  second read, to 10⁻⁹.
- **V3.** On three replicates, each cell's Phase-4 p is recomputed from the stored scores by
  production's `aggregate_enrichment` and matches exactly. *(2026-12-09: the code now reads this
  as written. The p's, `significant` and `n_shifts` match exactly and the two statistics to a
  relative 10⁻¹²; see Part 9.5.)*
- **V4.** The null cell's Outcome-1 count is at most 3 of 1,100. Outcome 1 under the null needs a
  §7.2 positive verdict (≤ 2/1,200 on R35) and p < 0.01 together, so more than 3 means the
  replicate's phases are coupled by a fault.

**R. What is reported, per cell.**

- **R1 (headline).** The share of replicates whose base outcome is **Outcome 1**, with its 95%
  Wilson interval. The base outcome is production's `assemble_base_outcome` on the replicate's own
  §7.2 verdict, Test D, gate, §7.6 locus, Phase-5 zone and Phase-4 bool.
- **R2.** The share meeting every Phase-3/5 conjunct of Outcome 1: R35's "Outcome 1 or 4" candidate.
- **R3.** Phase 4's rejection share at 0.01, and which rule, `full` or `central`, carried it.
- **R4.** The product R2 · R3, and **Δ = R1 − R2 · R3**, with a paired bootstrap 95% interval over
  replicates (10,000 resamples, the seed fixed in the driver before the run).
- **R5.** The full base-outcome distribution, and Outcome 1's losses by the first conjunct that
  fails, in §7.4's order.
- **R6.** M3's shortcut beside the exact Phase 4: the number of replicates whose Phase-4 bool
  differs.
- **R7.** In the null cell, Phase 4's rejection share at 0.01 and the period reading's at 0.05, with
  Wilson intervals. They are reported, not read as §6.8.5 or as a calibration of the period rule:
  each has a registered design of its own.

**S. Statements fixed now.**

- **S1.** "Outcome 1 is reached in most sets" only if R1's interval lies above 0.5. "In fewer than
  half" only if it lies below. Otherwise "about half".
- **S2.** "The phases are positively dependent" only if Δ's interval lies above 0, "negatively" only
  if below, otherwise "no dependence resolved".
- **S3.** R2 at 1× is set beside R35's (0.8425 `window_1`, 0.8225 `spread_1`). A difference beyond
  three standard errors is reported as a finding about the construction (J4–J6), named by
  mechanism. It changes nothing in R35's record, and no rate is adjusted for it.

## Part 5 — Cost

### 5.1 Phase 3, from the records

The parity tree's 400 heavy sets on Vanda each held five cells: `null`, `spread_1`, `window_1`,
`hour_1` and `push_spread`. They took a mean 30,358 process-seconds a set (p95 41,508). The 800
null-only sets took 2,844, of which 1,603 are shared (shadows and central baselines).

The cost per cell comes from a least-squares fit of each step's seconds on the number of cells that
triggered it, over all 1,200 plain records:

- Test D ≈ 286 + 2,915 s a cell that runs it;
- the period gate ≈ 8,284 s a period-carried cell;
- the central gate ≈ 193 s a central-carried cell;
- ≈ 655 s for events, the tests and Test C in any cell.

Each cell's own trigger rates in R35 then give `null` ≈ 1,130 s, `window_1` ≈ 3,760 s, `spread_1`
≈ 11,640 s, `hour_1` ≈ 3,950 s and `push_spread` ≈ 7,780 s.

A joint replicate swaps `hour_1` and `push_spread` for the two ρ\* cells. The ρ\* cells are charged
at their 1× costs, an upper bound, since fewer of their cells reach Test D and the gate. That gives
30,358 − 11,730 + 15,400 ≈ **34,000 s ≈ 9.5 Vanda core-h a replicate** (p95 ≈ 12.5 h, by the same
swap on the heavy sets' p95).

The archive-keyed derivation replaces the tree's draws and is cheaper than them. Per 10⁶
seconds × 30 eggs, the probe measured 1.28 s for the derivation against 2.07 s for the tree's
binomial null draw (`derive`), so it adds nothing.

### 5.2 Phase 4, from the probe

One replicate ran at the main set's full size, single-threaded on the workstation. That is
5,844 days and 1,683,072 grid windows, of which 1,514,763 were scored and 168,307 were in the
holdout, with the headline's 429 events and 834 whole-week shifts. Process seconds by step:

| Step | Process s |
|---|---|
| The null archive drawn, chunk by chunk | 83 |
| The corpus and norm fitted, and every scored window scored (`archive_scores`) | 2,640 |
| The field and §6.6's min-p | 4 |
| A cell's plant | 53–79 |
| A cell's exact refit and full re-score | 2,314–2,360 |
| A cell's shortcut (touched windows against the null corpus) | 6 (`window`), 86 (`spread`) |
| A cell's field and min-p, each reading | 2–3 |

Peak resident memory was 2.27 GB. A replicate with four planted cells, read exactly with the
shortcut beside it, takes **12,535 s here: 3.5 h, or ≈ 2.2 Vanda core-h** at Part 5.3's factor. The
shortcut alone would take 0.9 h here, ≈ 0.56 Vanda core-h.

**The two readings agree to the third decimal.** On this replicate:

| | `window` exact | `window` shortcut | `spread` exact | `spread` shortcut |
|---|---|---|---|---|
| min-p | 0.00479 | 0.00479 | 0.01796 | 0.01796 |
| t, `full` | 0.03868 | 0.03763 | 2.45897 | 2.45535 |
| t, `central` | 2.94451 | 2.94389 | 0.89690 | 0.89594 |
| windows re-scored / of them in the holdout | 2,481 / 285 | | 59,739 / 6,633 | |
| largest move of an untouched window's score | 8.3×10⁻⁷ | | 5.9×10⁻⁶ | |

At 1,461 days the spread's p differed by one shift in 208 (0.4163 against 0.4115). One replicate
says nothing about power. Here `window` rejected (p = 0.0048, carried by `central`) and `spread` did
not (0.018, with `full` alone at 0.0096).

**Recommendation.** Read every replicate exactly, as production fits the holdout, and record the
shortcut beside it (R6). The exact reading adds ≈ 1.6 core-h a replicate, ≈ 1,800 over 1,100. If
the owner prefers to save that, the alternative is the shortcut on every replicate with the exact
reading on the first 200. R6 would then be measured there only.

### 5.3 Speed of this machine against Vanda

The probe's `calibrate` step re-ran one of the parity tree's set-0 shadow schedules here: 488 s,
against the 308 s Vanda's record gives a schedule (`shadows` ÷ 5; set 0 ran on CN-079, by the
record's own provenance, which the step did not copy). So this workstation is **1.59× slower** than
that Vanda node. The full-size Phase-4 probe ran at the same time, so both were measured under the
same load: this machine's 12 cores were shared with other sessions, at a load average of about 2.5.
The factor comes from Phase-3 code, which is why Part 5.4 gives Phase 4 as a range. Phase-4 times
above are divided by it.

### 5.4 Totals

Phase 4 is given as a range. The low end applies Part 5.3's factor; the high end is the
workstation's own speed, in case the kNN's BLAS work gains less on Vanda than the tree's code did.

| Run | Replicates | Phase 3 | Phase 4 (exact + shortcut) | Total, Vanda core-h |
|---|---|---|---|---|
| Pilot | 3 | 29 | 7–10 | ≈ 40 |
| First pass, ±0.05 | 400 | 3,800 | 880–1,390 | **4,700–5,200** |
| Full run, ±0.03 | 1,100 | 10,450 | 2,420–3,830 | **12,900–14,300** |
| Optional N = 10 and N = 65 cells, 400 replicates each | 400 | ≈ 5,700 (rough, unmeasured) | 0 (shared with N = 30) | ≈ 5,700 |

**Job shape.**

- One whole-node job (72 cores, 480 GB) runs 72 replicates, one to a core.
- A replicate runs its Phase 3 (peak 3.6 GB in R35's record) and its Phase 4 (2.3 GB) in turn, so
  72 of them fit.
- A replicate takes ≈ 11.7 h on one core (p95 ≈ 15 h). Request about 48 h of walltime, three to
  four times the measured time.
- The full run is 16 such jobs, the 400-replicate pass 6.

**Wall time.** With four jobs running at once, the full run is four waves of about 15 h, about
2.5 days of running. One at a time, it is about 10 days. Queue time is extra either way.

**Queue.**

- `auto_free` charges nothing. Its jobs route to `cpu_parallel`, which has a per-user
  running-job limit, and it was short of nodes on 2026-12-06: the §9.5 pilot was moved to
  `batch_cpu` that night.
- CFP05-SF-180 held about 14,100 core-h on 2026-11-30, before the §9.5 pilot's debits. A
  72 × 48 h job debits 3,456 at its start. So:
  - the full run would take nearly all of the allocation, and cannot run more than three or four
    jobs at once on it;
  - the 400-replicate pass fits.
- Recommended: the pilot on `auto_free`, and the run on `auto_free` unless the owner wants it
  sooner and charges it.

## Part 6 — What the run cannot tell us

- **The archive.** It does not show:
  - devices that depart from the ideal (S1), or binomial discreteness (J5);
  - rosters that change, or outages (S7, S8);
  - year terms, bursts and the seasonal structure of the real archive (the structured family is not
    proposed);
  - the matcher's own baselines (J6).
- **The effect.** It covers only the two shapes and two sizes. Not:
  - an effect in some events only (S5);
  - an hour-long or burst effect;
  - a push, generator (i), which Phase 4 cannot see at all (M4: ≤ 0.013).
- **The lock.** R1 is read at the provisional floors and c = 0.5 (J14). A different locked c
  re-owes it, as it re-owes every rate measured at c = 0.5.
- **Demotions outside the run** (Part 7.3) are conditioned on, not measured. R1 is Outcome 1's rate
  *given* that §6.8.1, §6.8.2 and §6.8.5 pass, §9.1's gate passes, and §7.7's battery attributes
  nothing.
- **The gate and Test C** keep their tree stand-ins (S14, S15).
- **It is not a test of the hypothesis.** It says how often the design would name Outcome 1 if the
  claimed effect were real and shaped as modelled.

## Part 7 — Findings by construction, with evidence

### 7.1 At the claimed size, nothing zeroes Outcome 1

Outcome 1 (§7.4) needs:

- a §7.2 positive verdict;
- Test D robust;
- the §6.8.6 gate survived;
- §7.6's correlation locus;
- Phase 4 significant;
- Phase 5 in the clean-rejection zone (§7.4's preamble).

Each has been measured well above zero at 1×:

- R35: a positive verdict on 0.870 (`spread_1`) and 0.875 (`window_1`) of sets; every Phase-3/5
  conjunct on 0.8225 and 0.8425;
- M4: Phase 4 on 0.748 (spread) and 0.525 (concentrated).

No precedence rule takes Outcome 1's cell:

- Outcome 13 needs Test A null or indeterminate.
- Outcome 5 needs Phase 4 not enriched.
- Outcome 4 needs Phase 4 *not* enriched, so it cannot hold beside Outcome 1 (§7.4: Outcomes 1, 4
  and 6 do not overlap, amendment 2026-09-18, third entry).

The independence products are ≈ 0.62 (spread) and ≈ 0.44 (window). The run replaces them.

### 7.2 At ρ\*, Outcome 1 is held well below one half by how the floors are made

§9.2 makes each effect-size floor the median of its statistic at its reading's own 80%-power point.
Test A's central floor is the median at ρ\* itself, so at `window_star` Test A clears its floor about
half the time, by definition. Below its floor, Test A is marginal, and a positive verdict then needs
class P. Test B cannot be clean there: its effect measure is Test A's own statistic against the same
floor (§7.2). So it needs Test C clean, and Test C's AUC floor is likewise its median at the 80%
point.

Phase 4 at 0.757× is unmeasured. Between M4's ½× (0.180 spread, 0.100 concentrated) and 1× (0.748,
0.525), interpolation linear in log m gives ≈ 0.52 and ≈ 0.35. That is arithmetic, not a
measurement, on the old calendar.

The ρ\* cells therefore measure how far below one half Outcome 1 sits at the size the floors are
built at. This is a property of the floor rule, not a defect. It is stated here so that a low ρ\* rate
is not read as news.

### 7.3 Outside the run, three things can demote a phase Outcome 1 needs

These apply whatever the data hold:

- **§6.8.1/§6.8.2's Phase-5 arms.** A calibrated pipeline fails one arm in 0.093 of arms (phase6
  2026-11-28, third entry). If the two arms are independent, that is about 0.18 for either
  (arithmetic). A failed arm demotes Phase 5, and Outcome 1 goes with it (lock-in reminder 34(d);
  amendment 2026-12-07, second entry).
- **§6.8.5's re-run on the 465-event calendar is owed** (P4). Until it passes, Phase 4's
  eligibility is unproven.
- **§7.7's battery** re-routes a base Outcome 1 when an engaged test is supported. Its joint
  false-positive rate is at most 0.078 over seven nulls (R31). That was not measured under an
  effect.

### 7.4 Two facts about the calendar that the separate runs could not see

These are not blockers. 6.9% of registered seconds belong to two or more events, and 19% of
shadow tile-seconds are shared between events' shadow schedules (Part 1.3).

## Part 8 — What it supersedes: the measurement cascade

If the run is read, these change. The disposition each would take is given.

- **§6.6's stated power**, 0.748 (spread) / 0.525 (concentrated) (`docs/phase4_diagnostics.md`
  2026-10-09; 409 events, 782 weeks, first-window plant). It is *superseded* for the 465-event
  calendar by R3 at 1×. The pre-registration's sentence is the owner's to amend.
- **Lock-in reminder 34's products** (Outcome 1 ≈ 0.42 window; ≈ 0.62 spread by the same
  arithmetic). *Superseded* by R1.
- **Register.**
  - S13 and the register's section-6 line "Phase 4 run on the same replicate as Phases 3 and 5" are *moved*.
  - S11 is *moved*: Gaussian throughout.
  - S6 is *partly moved*: positioned null baselines.
  - P4 is *re-measured* on the 465-event calendar, for power, not level.
  - A new entry, R37, records the run.
- **R35** (`docs/phase3_diagnostics.md` 2026-11-25) stays the Phase-3 record, *unaffected*. Its use
  as an Outcome-1 rate, with Phase 4 taken present, is *superseded*. If S3 finds a difference beyond
  three standard errors, R35 is *re-measured* under J4–J6 and both stand, each with its
  construction.
- **phase6 2026-11-19** (the gate-share run, 321/400 Outcome 1 or 4, with Phase 4 taken present):
  as for R35.

## Part 9 — The build, and the 3-replicate pilot on Atlas (2026-12-07/08)

The owner chose the 400-replicate pass first, with the exact Phase-4 refit and without the N = 10 /
N = 65 cells, on Atlas (2026-12-07). This part records what was built and what the pilot measured.
It reads no rate: three replicates estimate nothing, and the reading rule was not run on them as a
reading.

### 9.1 What was built

- `d93510a1`: `scripts/study1_outcome1_joint.py` (the archive, the plants, Matheron's derivation, the
  geometry checked against production's tiles and §5.3's window, the joint source, both phases, the
  plan / task / packs / compose steps, the reading rule of Part 4 and the seed 2026120741, all fixed
  before any replicate), the source seam in `scripts/study1_parity_tree.py`'s `run_set`, and tests.
- `49c97bac`: the Atlas job `scripts/hpc/calibration/study1_outcome1_joint.pbs`, pinned at
  `d93510a1`, guarding `src/`, the driver and the six `scripts/` modules it imports.
- `5c8488f0`: a probe test compared bit for bit two projections that take different BLAS kernels;
  it failed on Vanda and now compares to rtol 10⁻¹².
- Mutants: 20 planted faults in the reading rule, the source and the seam, each killed (pytest
  exit 1) against unmutated controls (exit 0). Of 4 in the job's guard, 3 are killed by the job's
  tests and all 4 by the guard audit; the fourth (the working-tree diff guard dropping the
  imported modules) changes no behaviour, since the untracked-file check also refuses a modified
  tracked file.
- Vanda gate (job 1712064, at `5c8488f0`'s tree): 1,413 passed.

### 9.2 The seam against a stored R35 record

- On the tiny plan, the seamed `run_set` writes what the pre-seam one wrote, byte for byte (the test
  fixture).
- R35's set 560 (a null-only set of the plain family, written on Vanda's CN-079 at `ec41dbd8`) was
  re-run here twice: through the pre-seam driver (`d17d4f41`'s file) and through the seamed one.
  They agree with each other byte for byte. Both differ from Vanda's record in the same 20 values:
  - 19 in the last bits (relative 10⁻¹⁶ to 3×10⁻⁹; the largest are period group statistics near
    zero, absolute about 10⁻¹⁷);
  - Test C's central AUC, **0.517806 here against 0.519114 on Vanda** (relative 2.5×10⁻³).
  - Every p-value and every verdict is equal.
- So the seam changes nothing. Test C's AUC moves in the third decimal between machines, which a
  run on one machine type does not see. A Test C reading whose AUC sits within a few thousandths
  of its floor (0.524) could read differently on another machine.

### 9.3 The pilot

Job 1054641 (parallel, 12 cores, 36 GB), one pack of replicates 0–2 (tasks 0, 1, 2, 400, 401,
402), on one node, `cnode-33-43-36` (AWS hpc6a.48xlarge), from a clone made from a git bundle at
`49c97bac`. Plan sha256 `a81edbc1…`, byte-identical to the workstation's plan on the same calendar
(sha256 `6fac79fc…`). Every task exited 0. The job ran 16.8 h of wall time.

**The validity checks.** The compose step (`--first 3`) was run here on copies of the records, since
the Atlas compose job 1054642 waits in the serial queue.

- **V1 held**: every cell and step present, 834 shifts and 429 headline events in every Phase-4 cell.
- **V2 held**: the derived eggs miss the network z by at most 2.7×10⁻¹⁵ over 9.6×10⁹ seconds read.
- **V4 held**: no null replicate reached Outcome 1 (limit 0 at n = 3).
- **V3 failed, on this machine, by last bits of one statistic.** Of 15 stored Phase-4 results, 11
  recompute with `t_full` differing by 1–3 ulp (relative ≤ 3×10⁻¹⁵). Every p, `p_full`,
  `p_central`, `t_central`, `significant` and `n_shifts` recomputes exactly. `t_full` is a sum whose
  order follows the CPU's SIMD dispatch, so the check as coded compares the machine, not the run.
  Part 4's V3 asks that the p matches exactly; the code compares every field. With `t_full` compared
  to a relative 10⁻¹² (a diagnostic, not the run's reading), V3 holds and the rest of the reading
  runs end to end on the real records without error. Whether the Atlas compose passes depends on
  the node it lands on. The correction is a compose-only change, and compose does not require its
  own commit to be the records': it is the owner's to decide before the 400 pass is composed.

**Cost on Atlas, per task, single-threaded:**

| Task | Wall | User | System | Peak RSS |
|---|---|---|---|---|
| Phase 3, replicate 0 | 10.27 h | 36,599 s | 365 s | 3.74 GB |
| Phase 3, replicate 1 | 10.47 h | 37,149 s | 537 s | 3.74 GB |
| Phase 3, replicate 2 | 16.79 h | 60,019 s | 390 s | 3.75 GB |
| Phase 4, each of 3 | 4.47 h | 7,874–8,281 s | 7,793–8,215 s | 2.20 GB |

- Phase 3's spread is the period gate: 19,348 and 20,277 s on replicates 0 and 1, 41,139 s on
  replicate 2. Its mean, 12.5 h, sits at the design's p95 (Part 5.1: 9.5 Vanda core-h, p95 12.5 h).
- **Phase 4 spends half its time in the kernel.** Each task took 5.1×10⁹ minor page faults, about
  20 TB of fresh pages. Production's `knn_scores` allocates its 128 × 168,307 distance block, and a
  partitioned copy of it, afresh for every batch of 128 queries: about 344 MB a batch, 11,834
  batches a scoring, five scorings a task. A fresh page costs about 0.41 s/GB on the Atlas login
  node against 0.14 s/GB here; disabling transparent huge pages for the process changed nothing.
  The workstation's Phase-4 tests spend 4% in the kernel, and the level-locus follow-up's tasks on
  Atlas 0.2%. Reusing the two buffers would roughly halve Phase 4 on Atlas. It is a change to
  `src/`, so it would move the pin and need its optimisation-ledger row; it is not made here.
- The pilot charged 12 cores × 16.8 h ≈ 201 core-h for 50.9 core-h of task time.

### 9.4 The 400 pass, sized from the pilot

The 794 tasks left (397 of each kind) at the pilot's per-task times:

| | Per replicate | 397 replicates |
|---|---|---|
| Phase 3 | 10.4 h (replicates 0 and 1) to 12.5 h (all three) | 4,120–4,960 core-h |
| Phase 4 | 4.47 h | 1,775 core-h |
| Task time | | **≈ 5,890–6,740 core-h** |

Four packs of 24 cores (the 96-core, four-job cap) deal the tasks round-robin, Phase 3 first in
each line: about 199 tasks and 1,470–1,690 core-h a pack, so **about 65–75 h of wall time** if all
four run at once, and about 6,200–7,200 core-h charged. The first wave is 24 Phase-3 tasks at
3.75 GB, 90 GB, so a pack asks 136 GB (measured + 50%). Walltime 240 h, over three times the
expected. If fewer than four packs can run at once, the wall time scales up accordingly.

### 9.5 V3 read as written (2026-12-09)

The owner decided item 11 of the R1–R8 batch on 2026-12-08, as recommended. V3 compares the p's,
`significant` and `n_shifts` exactly, and the statistics at relative 10⁻¹². The change touches only
the reproducibility check. No cut, floor, rule or reading moves, and no rate has been read: three
replicates estimate nothing, and the 400 pass (Atlas 1055557[]) was still queued when this was
written.

**The mechanism.** `t_full` and `t_central` are §6.6's standardised sums of the de-seasonalised
scores (`aggregate_enrichment`). Their summation order follows numpy's SIMD dispatch on the CPU that
runs them, so a recomputation on another CPU lands a few ulp off. The p's count the whole-week shifts
whose statistics reach the observed ones (Phipson & Smyth, then the min-p over the two rules). An
offset of a few ulp moves a p only where a shift's statistic lies within that offset of the observed
one. None did in the pilot; if one does, V3 fails, as the written rule asks. The code as built
compared every field to the last bit, so V3 measured which CPU composed, not whether the stored
scores reproduce. Part 4's text asks only that "the p matches exactly".

**The pilot's offsets.** The records were written on Atlas's `cnode-33-43-36` (AWS hpc6a.48xlarge)
and recomputed on the workstation. The local copies are md5-identical to Atlas's nine files.

| Replicate | Cell | Stored `t_full` | Recomputed | Relative | ulp |
|---|---|---|---|---|---|
| 0 | null | −0.08768135638916716 | −0.0876813563891669 | 3.0×10⁻¹⁵ | 19 |
| 0 | window_1 | 0.7303351572795244 | 0.7303351572795246 | 3.0×10⁻¹⁶ | 2 |
| 0 | spread_1 | 3.1745007402273298 | 3.174500740227332 | 7.0×10⁻¹⁶ | 5 |
| 0 | window_star | 0.5285317147559367 | 0.5285317147559366 | 2.1×10⁻¹⁶ | 1 |
| 1 | null | −1.5584384384728933 | −1.5584384384728938 | 2.8×10⁻¹⁶ | 2 |
| 1 | window_1 | −0.7199308207892658 | −0.7199308207892661 | 3.1×10⁻¹⁶ | 2 |
| 1 | window_star | −0.9266118889678568 | −0.9266118889678571 | 2.4×10⁻¹⁶ | 2 |
| 1 | spread_star | 0.9113940246144021 | 0.9113940246144022 | 1.2×10⁻¹⁶ | 1 |
| 2 | null | −1.1323916296442935 | −1.1323916296442944 | 7.8×10⁻¹⁶ | 4 |
| 2 | window_1 | −0.2969554347278037 | −0.296955434727804 | 9.3×10⁻¹⁶ | 5 |
| 2 | window_star | −0.5029121598181323 | −0.5029121598181325 | 4.4×10⁻¹⁶ | 2 |

- The other four cells recompute `t_full` exactly. Every cell's p, `p_full`, `p_central`,
  `t_central`, `significant` and `n_shifts` recompute exactly.
- "ulp" is the offset in units of the stored value's spacing. Part 9.3 and the batch item gave
  "1–3 ulp"; that undercounts. The offsets are 1 to 19 ulp. The relative bound, 3.0×10⁻¹⁵, is
  as stated.
- The tolerance, 10⁻¹², sits about 330 times above the largest relative offset seen.

**What changed.**

- `99dd34a6`, in the driver: `v3_misses` compares `p`, `p_full`, `p_central`, `significant` and
  `n_shifts` exactly. It compares `t_full` and `t_central` within 10⁻¹² of the larger of the two
  values. A field in neither list, or on one side only, is a miss. V3 now reports the tolerance and
  the largest statistic offset it saw.
- `99dd34a6` also adds `check_task_code`, for compose. The records now come from a different
  commit than the composing code, so compose refuses records whose commit is not a full sha, or
  whose `src/` or one of the seven task drivers differs from `d93510a1`'s, blob by blob. The result
  names the composing commit beside the records' commit.
- `f93dd7fa`, in the job: the pin depends on the step.
  - Plan and run still require `src/`, the driver and its six imported modules to be `d93510a1`'s.
  - Compose requires `src/` and the six imported modules to be `d93510a1`'s, and the driver alone
    to be `99dd34a6`'s.
  - So a clone whose driver is the compose pin's runs no task. The pass's clone, which keeps the
    task pin's driver, does not compose.
  - A test reads both pinned commits from git. It checks that they hold the same `src/` and
    imported modules, and that the driver's top-level definitions that differ are exactly V3's,
    the task-code check's and `compose`'s. `compose`'s body differs only by the check's call and the
    composing commit it records.

**The pilot under the new rule.** Composed on the workstation from the local copies (`--first 3`,
at `041de56b`'s tree with the driver change uncommitted): V1, V2, V3 and V4 held. V3 checked 15,
with no failure and a largest statistic offset of 3.0×10⁻¹⁵. The records' commit, `49c97bac`,
passed the task-code check. Nothing in the cells was read.

The 400 pass's V3 reads these same three replicates (`SCORED_REPLICATES` = 3; their records are in
the pass's record directory). Its outcome therefore depends on the compose node only through
offsets of this kind.

**The compose procedure** for the 400 pass is in the job file's header, step 4. Compose runs from a
clone of its own at `f93dd7fa` or later, made beside the pass's clone. The pass's clone is never
moved while a task can run: a task whose HEAD moves fails its end check, and the guard refuses the
pack's next task.

## Part 10 — The ξ₀ field cell with read-once (2026-12-12, fixed before any replicate)

**Why.** The owner approved this measurement on 2026-12-12 ("proceed with your recommendation"):
Outcome 1's power with the effect at ξ₀ spread over each event's registered period, with §5.3's
read-once rule (amendment 2026-12-09, seventh entry) in the period reading. ξ₀ = 4.26 × 10⁻⁵ is
the GCP's directly measured inter-RNG pair correlation over registered event periods
(`gcpsig.controls.anchor.GCP_ANCHOR_XI0`, Bancel 2015's reduced set). It is 12.7 times smaller
than ρ_w(30, 900) = 5.43 × 10⁻⁴. This is a dated measurement. It moves no cut, floor, rule,
construction or protocol text, and it decides nothing.

### 10.1 The cell

- **`field_xi0`**: ρ(t) = ξ₀ at every second of the union of the calendar's registered windows (each
  row `[start, end)`), and 0 at every other second. The netvar excess is a = (N − 1)ξ₀ =
  1.2354 × 10⁻³ at N = 30, planted as the other cells are planted: Z_c = √(1 + a) · Z₀, with the eggs
  derived by Matheron's rule (Part 1.1).
- **A field, not a budget.** Where two events' windows overlap, ρ is ξ₀ once; it is not added.
  That is 1,347,120 of the 19,609,445 registered seconds (6.9%, Part 1.3). The `spread` shape adds
  there, because it spends a per-event budget (J4); a field is a property of a second. On every
  second covered by one event, the cell is `spread` with the per-event multiple ξ₀ / ρ_w(30, S_e),
  where S_e is the event's registered seconds.
- **The multiples on the calendar** (S_e as `spread` reads it, the sum over the event's windows):
  - minimum 0.020 (a 60-s event);
  - tenth percentile 0.157;
  - median 0.384;
  - ninetieth percentile 0.769;
  - maximum 2.34 (802,920 s);
  - mean 0.476.
  Over the 465 events the field's per-event total is 0.475 of the claim's. For comparison, a
  1-hour event reads 0.157× and a 24-hour event 0.769×.
- **For comparison only, not read:** the GCP's own statistic, netvar, at this plant, by the first-order
  route of `scripts/study1_outcome1_template.py` (`analytic`). Each event reads ξ₀ on its whole
  period, so its mean Z is (N − 1)ξ₀ √(S/2), with S its period's seconds.
  - Over all 465 events the mean Stouffer is **3.42**, with null SD 1.035 (the events that share
    seconds).
  - Over Phase 4's 429 headline events it is 3.16, with null SD 1.003.
  - The analytic power at 0.05 is 0.957 and 0.934. At 0.01 it is 0.856 and 0.797.

### 10.2 Keys: adding the cell moves no other cell's draws

- **Outside the plan.** The cell sits outside `CELLS`, in `EXTRA_CELLS`. So the plan (`plan.json`,
  digest `f3c6c023…`) is the joint run's, unchanged, and so are `check_plan` and every default path.
- **Draws by key.** Its index is 5, the next after the five cells, and it is keyed by the joint run's
  own scheme (seed 2026120741):
  - Each 300-s block's Z₀ and ε are keyed by (replicate, block) alone, so the cell reads the same
    archive and the same ε as the five cells.
  - Phase 4's keep mask and the central baselines' weeks are keyed by the replicate alone, so they
    are the same too.
  - Only the tree's test seeds carry the cell's index, as each cell's carry its own:
    `SeedSequence([SEED, 5, replicate, test, 5, …])`, with `test` the tree's tag for the test and 5
    the cell's index.
- **A selector.** A run reads only the cells it names. A selected cell's shared reads (shadows,
  baselines, moved shadows) are drawn again from the same keys, so they hold the same values; this
  costs time, not draws. The default reads the five cells, by the path every stored record ran.
- **Phase 4 for the field alone.** The field's archive is planted and refitted exactly, as each
  planted cell's is. M3's shortcut is not computed, since it needs the null corpus's fit and is not
  part of any verdict (R6 of Part 4 is the five cells').

### 10.3 Read-once, applied to the field cell's whole period reading

- **The pass.** Production's `gcpsig.supervised.period_rule.read_once` is called as Part 6 of
  `docs/drafts/outcome1_null_period_diagnosis.md` calls it, through that driver's own
  `read_once_pass`. It reads the plan's period schedules alone, before any trial value. On the plan
  it takes out 5,277 of 23,235 positions and empties 50 of the 464 blocks; the kept masks' sha256 is
  `cf81bb65…`.
- **Where it applies.** §5.3, item 2, takes a position out of the whole block, so no reading of the
  period rule reads it. The field cell's period side therefore reads each block's kept tiles only, in
  all six schedules. That covers:
  - Test A's period statistic and its p's (whole, even, odd, max-t, and the pair);
  - Test B;
  - the period Phase 5;
  - the period Test C;
  - Test D's moved period readings;
  - the period gate and the period locus.
  A block is weighed by its kept tiles. A block the pass empties leaves the rule, so 414 blocks are
  read. The central rule, its baselines and Phase 4 are not the rule's to change, and they read as
  before.
- **One read, summed twice.** Every tile's features are computed once, from one archive read. Over
  every tile they also give the period rule's Test A (whole, even, odd, max-t, pair) and Test B as
  the harness read them before the rule, on the same permutation seed. Those are recorded beside the
  read-once reading, so the rule's effect at ξ₀ is paired by archive and by tile.
- **The code.** The read-once period reading is `run_set` (the parity tree's) with its period side
  read from the kept tiles. With every position kept it is `run_set` byte for byte, and a test holds
  it there.
- **Test C's null pool.** The central pool is the joint run's null cell's central AUCs (its stored
  records, all 400 replicates). The period pool must be read under the same rule as the field. So
  the null cell's period reading is read in this run on every replicate, with read-once and without:
  Test A, Test B, and, under read-once, Test C's AUC, each on the joint run's null-cell seeds. A
  field row is not a null row, so no AUC of its own is left out.
- **Floors.** The floors are the joint run's provisional ones at c = 0.5 (J14). They were measured
  without the rule, and they are not re-measured here (**uncertain**).

### 10.4 Validity checks, read first

A run that fails one is reported as failed, not read.

- **X1: the existing cells are unchanged.** This is checked on replicates 0–2, the pilot's, and on
  replicate 3, a control whose stored records Vanda's IN nodes wrote.
  - Each of the five cells is read alone by the selector. The period reading is the one the field
    cell reads, with every position kept.
  - Phase 4 is read by its default path, five cells.
  - The comparison is against the joint run's stored records. Every p, string and integer must be
    exactly equal. Every other number (statistics, AUCs, effect sizes, shares, t's) must be within a
    relative 10⁻¹² where both records were written on Vanda IN nodes; elsewhere it is reported, not
    gated. This is the host rule of the null diagnosis's D1, its §5.
  - On every replicate of the pass, the null cell's period Test A and Test B over every tile, read in
    the field task, must reproduce the joint run's stored null-cell period reading, by the same rule.
- **X2: the plant is ξ₀.**
  - At compose, the field plant is built as the tasks build it and evaluated at every second of the
    5,844 days. The union of the calendar's windows is computed independently there, by a sort and
    merge of its rows. ρ = a/(N − 1) must be within a relative 10⁻¹² of ξ₀ at every second of the
    union, and exactly 0 at every other second.
  - Every field record, Phase 3's and Phase 4's, must name that plant by its digest (its edges and
    levels), so what was read is what was checked.
  - Phase 4's touched blocks must be the 300-s blocks that meet the union.
  - The derived eggs must sum to the network z to 10⁻⁹ at every second read (V2's rule).
- **X3: the read-once pass is the plan's.** At compose the pass is made again by the same call. Its
  counts must be the ones above:
  - 464 blocks, 23,235 positions, 23,235 in the set;
  - 5,277 taken out, 17,958 kept;
  - 414 blocks kept and 50 emptied.
  Its kept sha256 must be `cf81bb65…`, and every field record must name that same pass.
- **X4: every record is complete.** Each field record must hold every part's p's.
  - Phase 3: the field cell's central and period readings (Test A's p's, Test B, Phase 5, the Test C
    AUCs), Test D wherever it runs, the gates and loci wherever they apply, the period rule's Test A
    and Test B over every tile beside the read-once ones, and the null cell's period reading both
    ways.
  - Phase 4: the field cell's exact reading, over 834 shifts and 429 headline events.
- **X5: read-once is applied as the reviewed arm applied it.** On every replicate, the null cell's
  period Test A and Test B under read-once, read in the field task, must reproduce the read-once
  diagnosis's stored arm AA_RO (Vanda 1743994, `~/s1_o1_null_diag_ro`). The p's must be exactly
  equal, and the statistic is read by X1's host rule.

### 10.5 What is reported, per replicate set (400, with 95% Wilson intervals)

- **R1.** Outcome 1's share. This is production's `assemble_base_outcome` on the field cell's
  candidate-reading verdict, Test D, gate, locus, Phase-5 zone, and Phase 4's p < 0.01 on its own
  archive (Part 4's R1).
- **R2.** The share meeting every Phase-3/5 conjunct, and beside it the share with a positive §7.2
  verdict.
- **R3.** Phase 4's share at §6.6's 0.01, and the rule (full or central) that carried it.
- **R4.** R2 · R3, and Δ = R1 − R2 · R3 with a paired bootstrap 95% interval (10,000 resamples).
- **R5.** The base-outcome distribution, and Outcome 1's losses by the first conjunct that fails, in
  §7.7's order.
- **R6: the period rule.**
  - Test A's whole, its pair and Test B, at 0.05 and at 0.01, both under read-once and over every
    tile.
  - At 0.05, the paired table for each (rejected under both, under read-once only, over every tile
    only, under neither), and the paired difference (read-once minus every tile) with a paired
    bootstrap 95% interval.
  - Beside them: the central rule's Test A, and Test A's combined p (the candidate reading), each at
    0.05 and at 0.01.
- **Beside the readings, not read.** The joint run's recorded R1 at `spread_1` (0.700) and
  `spread_star` (0.3275); and 10.1's analytic netvar.

**Statements fixed now.** Nothing else is stated.

- **S1**, as Part 4's: "most" only if R1's interval lies above 0.5; "fewer than half" only if it lies
  below; otherwise "about half".
- **S2**, as Part 4's: "positively dependent" only if Δ's interval lies above 0; "negatively" only if
  it lies below; otherwise "no dependence resolved".
- **S3**: "read-once lowers the period rule's rejection at ξ₀" only if the paired difference's
  interval (Test A's whole at 0.05) lies below 0; "raises it" only if it lies above 0; otherwise "no
  change resolved".

**Choices left to the build, stated.**

- A rejection at a level is p < level.
- The bootstrap draws one set of replicate indices for Δ and for every paired difference.
- **Seed: 2026121241**, fixed in code before any replicate, for the bootstraps only
  (`SeedSequence([2026121241, tag])`). Every archive draw is the joint run's, at seed 2026120741.

### 10.6 Replicates, cost and the pilot

- **The 400 pass.** 400 replicates, every one of the joint run's.
  - Priced from the joint 400 pass's mean step times for one cell, a replicate costs about 0.7 h
    when nothing rejects: the shared reads (about 1,550 s), the two cells' events (about 650 s), and
    the tests and Test C (about 400 s).
  - When the period rule moves Test D and carries the verdict, add about 3 h: Test D's moved
    shadows and events (about 5,500 s) and the period gate (about 5,000 s).
  - Phase 4 costs about 0.7 h (one planted refit).
  - So a replicate costs about 1.4–4 core-h.
- **The pilot.** Replicates 0–2 of the field cell, and the X1 tasks on replicates 0–3, on `auto_free`.
  It checks X1–X5 on those replicates and measures each task's time and memory. It reads no rate.
- **The gate on the pass.** The 400 pass is submitted only if X1–X5 hold on the pilot and the pilot
  prices the pass at no more than 2,400 core-h.
- **The build.** `scripts/study1_outcome1_joint.py` gains the cell, the selector and the read-once
  switch, each off by default, so its plan, records and default paths are unchanged. The run itself
  (its tasks, records, X1–X5 and the reading above) is a driver of its own,
  `scripts/study1_outcome1_xi0.py`, which imports the joint run's driver and the null diagnosis's
  pass. Records go to `~/s1_o1_xi0/` on Vanda; the joint run's and the read-once diagnosis's
  records are read, never written.

### 10.7 What it cannot tell

- **Synthetic, not production.** It reads a synthetic Gaussian archive with ideal devices, as Part 6
  says, through the tree's stand-ins for the gate and Test C.
- **ξ₀ is an average.** It is a time average over Bancel's events. Here it is spread evenly over
  every registered second, which is the field model's simplest form. Bancel's Test 3 measures
  minutes-long fluctuations about it, and this cell does not model them.
- **The floors predate read-once** (10.3).

### 10.8 The build and its checks before the pilot (2026-12-13)

- **Commits.** `b8fbf5e9` fixed 10.1–10.7. `0d372d20` built the cell, the selector and the switch in
  the joint driver, with the run's driver `scripts/study1_outcome1_xi0.py`. `7ceec880` added the
  Vanda job (`scripts/hpc/calibration/study1_outcome1_xi0.pbs`, pinned at `0d372d20`) and the tests.
  `f0564e86` made one test-only fix (below). The pilot's clone is at `f0564e86`, and its `src/` and
  drivers are `0d372d20`'s.
- **Tests** (`tests/controls/runners/test_outcome1_xi0_driver.py`):
  - The field plant is checked against Bancel's ξ₀, typed in, and against the calendar marked
    second by second.
  - The five cells' draws are unmoved.
  - The default paths are byte for byte the code at `TASK_CODE` (`d93510a1`), which wrote every
    stored record.
  - A cell read alone reads as it does among the five.
  - The read-once reading equals `run_set` byte for byte with every position kept, through every
    branch (Test A's level set to 1 to force Test D and both gates).
  - The kept tiles are read as the harness reads a plan of them alone, each tile a block of its own.
  - The null cell's reading equals the reviewed arms AA_RO and AA.
  - Read-once is checked at its real call site.
  - Each of X1–X5 fails through `compose` on a fault of its own.
- **Mutants.** Three were planted at call sites: the task's kept masks replaced by every position,
  `read_tiles` ignoring the mask, and the field's overlap merge removed. Each was killed (pytest exit
  1) and restored.
- **Gate.** Vanda 1745151 at the job's commit failed one test, 2,017 passed. The default-path test
  had loaded `TASK_CODE`'s driver, which imported whichever parity-tree module the import system then
  held. Under xdist another test file had loaded that module afresh, so Test C's stand-in did not
  reach it. The fix (`f0564e86`) changes the test only. Vanda 1745167 then passed 2,018, exit 0.
  `ruff format --check`, `ruff check` and `mypy src tests` (with both scripts) are clean.
- **X2 and X3 on the real plan, on the workstation** (no replicate read):
  - The field plant is exactly ξ₀ at every one of the union's 19,609,445 registered seconds, and 0
    at every other second of the keys' range.
  - It touches 65,399 blocks, the same blocks as `spread_1`.
  - The read-once pass takes out 5,277 positions, keeps 17,958, empties 50 blocks, and has kept
    sha256 `cf81bb65…`.

## Appendix: the probe's records

The probe ran on the workstation, `-n 0`, single-threaded BLAS, seed 2026120740, on 2026-12-07.
Outputs are in `~/.claude/jobs/agent40/tmp/probe/`.

**Which code ran.** The `calendar`, `derive`, `calibrate` and full-size `phase4` steps ran from the
working copy before commit `13607902`. That commit changed only the lap timer (a closure became a
class), an `int()` around a rounded second, two unused imports and formatting. The 1,461-day
`phase4` run used the committed logic.

**Output md5s.**

| File | md5 |
|---|---|
| `calendar.json` | `4060195d…` |
| `derive.json` | `0cb03765…` |
| `calibrate.json` | `35165ac4…` |
| `phase4_rep0_5844d.json` | `ba9f6abb…` |
| `phase4_rep0_1461d.json` | `f2de595f…` |

`/usr/bin/time -v` on the full-size step read 6,325 s user and 1,316 s system, 2:07:24 wall, and a
2,269,888 kB maximum resident set.

- `calendar.json`:

  ```
  {
    "events": 465,
    "headline_events": 429,
    "registered_seconds": {
      "sum": 20967365,
      "union": 19609445,
      "covered_twice": 1347120
    },
    "event_tiles": {
      "n": 23291,
      "seconds": 20961900,
      "union": 19606080,
      "shared": 1345020
    },
    "shadow_tiles": {
      "seconds": 104557500,
      "union": 86301707,
      "shared": 16535113
    },
    "event_and_shadow_tiles_shared": 0,
    "events_without_five_shadows": [
      223
    ],
    "phase3_block_seconds_per_set": 126197640,
    "central_baseline_seconds_per_set": 4185000,
    "archive_seconds": 504921600,
    "registered_share_of_archive": 0.038836613446523185,
    "spread_rho": {
      "rho_w": 0.0005429279653248434,
      "quantiles": {
        "min": 1.817721435969742e-05,
        "q10": 5.5412353422222705e-05,
        "median": 0.00011082470684444541,
        "q90": 0.0002714639826624217,
        "max": 0.002102750967893396
      }
    }
  }
  ```

- `derive.json` (10⁶ seconds, 30 eggs, ρ = 50 ρ_w):

  ```
  {
    "seconds": 1000000,
    "derive_process_seconds": 1.2798151000000002,
    "tree_null_process_seconds": 2.0682216,
    "max_network_sum_residual": 2.6645352591003757e-15,
    "rho": 0.02714639826624217,
    "mean_offdiagonal_covariance": 0.027252153220291588,
    "mean_diagonal_covariance": 0.9996804839373963,
    "trial_dtype": "float32"
  }
  ```

- `calibrate.json`:

  ```
  {
    "local_process_seconds": 488.1290676,
    "vanda_seconds_per_shadow": 307.7862975932,
    "local_over_vanda": 1.5859350186055337,
    "vanda_host": null,
    "host": "DESKTOP-F70A9CJ"
  }
  ```

- `phase4_rep0_5844d.json`:

  ```
  {
    "rep": 0,
    "n_days": 5844,
    "n_windows": 1683072,
    "n_scored": 1514763,
    "n_holdout": 168307,
    "headline_events": 429,
    "null": {
      "p": 0.6910179640718563,
      "significant": false,
      "p_full": 0.8,
      "p_central": 0.46347305389221555,
      "t_full": -0.8102779011787707,
      "t_central": 0.0723167586606848,
      "n_shifts": 834
    },
    "window": {
      "touched_blocks": 1839,
      "rescored_windows": 2481,
      "holdout_windows_planted": 285,
      "shortcut": {
        "p": 0.004790419161676647,
        "significant": true,
        "p_full": 0.4682634730538922,
        "p_central": 0.0023952095808383233,
        "t_full": 0.03762883920305128,
        "t_central": 2.9438894612016773,
        "n_shifts": 834
      },
      "exact": {
        "p": 0.004790419161676647,
        "significant": true,
        "p_full": 0.4682634730538922,
        "p_central": 0.0023952095808383233,
        "t_full": 0.03868409011046628,
        "t_central": 2.9445050550805294,
        "n_shifts": 834
      },
      "max_abs_score_change_untouched": 8.321887889298912e-07
    },
    "spread": {
      "touched_blocks": 65399,
      "rescored_windows": 59739,
      "holdout_windows_planted": 6633,
      "shortcut": {
        "p": 0.017964071856287425,
        "significant": false,
        "p_full": 0.009580838323353293,
        "p_central": 0.1664670658682635,
        "t_full": 2.455347000527425,
        "t_central": 0.895936168045123,
        "n_shifts": 834
      },
      "exact": {
        "p": 0.017964071856287425,
        "significant": false,
        "p_full": 0.009580838323353293,
        "p_central": 0.1664670658682635,
        "t_full": 2.4589709551197276,
        "t_central": 0.8969022420496764,
        "n_shifts": 834
      },
      "max_abs_score_change_untouched": 5.864241919097124e-06
    },
    "process_seconds": {
      "generate_null": 82.96995390000001,
      "fit_and_score_null": 2640.3263059,
      "aggregate_null": 3.8539990999997826,
      "refit_null_corpus_for_shortcut": 1.5975209000002906,
      "plant_window": 79.37705770000002,
      "shortcut_window": 5.752868000000035,
      "aggregate_window": 6.0168008000000555,
      "exact_window": 2360.1977856999997,
      "plant_spread": 52.90384549999999,
      "shortcut_spread": 86.26427220000005,
      "aggregate_spread": 4.609936399999242,
      "exact_spread": 2314.2673564000006
    },
    "peak_rss_gb": 2.16473388671875,
    "host": "DESKTOP-F70A9CJ",
    "finished": "2026-12-07T01:35:21.157159+00:00"
  }
  ```

### 10.9 The pilot read, and X5 restated before the pass (2026-12-13)

- **The pilot.** Vanda 1745183 (replicates 0–2 of the field cell, and X1's replicates 0–3), 10 × 3
  cores on `auto_free`, every one of its 30 tasks exit 0, composed by 1745184 (exit 0).
  `result_pilot.json`, sha256 `b7deb9dc82aa2b9b72483af415dc6fec6e0c828541e671d9f1c0ffb58ea56734`.
  A field replicate's Phase 3 took a median 11,731 s (2,240–12,138; 3.2 GB), most of it the period
  gate (5,453 s) and Test D (4,496 s), and its Phase 4 a median 2,076 s (1.8 GB): about 1,250–1,800
  core-hours for the 400.
- **X1 held.** 27 cell-replicates, every p exact. The statistics are gated on replicate 3, whose
  stored records Vanda IN nodes wrote, with offset 0 in every cell and in Phase 4. Replicates 0–2
  were stored on Atlas: their statistics are reported, the largest relative offset 1.1 × 10⁻³ (a
  statistic near 0), every p equal.
- **X2, X3 and X4 held**, as 10.8 found X2 and X3 on the workstation.
- **X5 failed as written.** On all three replicates the null cell's read-once p's (whole, even,
  odd, maxt) and Test B's p equal the stored arm AA_RO's exactly, and the odd part's statistic agrees
  to 2 × 10⁻¹⁵. The whole and even statistics differ by at most 6.2 × 10⁻¹⁰ relative, against X1's
  1 × 10⁻¹².
- **The mechanism, diagnosed before any change.** The offsets sit in the even groups (2, 4, 6, 8),
  whose values are small beside their terms: the largest relative offset is on a group of
  2.1 × 10⁻⁸ when the largest group is 7.0 × 10⁻⁷. In absolute terms no group or statistic differs by
  more than 4.4 × 10⁻¹⁶. The two readings are different code on the same tiles: this run's
  `read_tiles` and `kept_plan` leave the 50 emptied schedules out of the arrays, and the diagnosis's
  `schedule_stats_read_once` keeps them at weight 0 and drops them through `keep`. Arrays of
  another length are summed in another order, so their roundings differ by an ulp, and a group that
  is a small difference of larger terms carries that ulp as a large relative offset. The p's being
  exact on every part shows the same tiles, the same weights and the same permutations. X1's
  relative rule was written for the same code run twice, where IN/IN gives 0. It does not fit a
  comparison between two implementations.
- **X5 as the pass's compose reads it, restated here before the pass is submitted.** The p's
  (whole, even, odd, maxt) and Test B's p equal AA_RO's exactly, as before. Each statistic and each
  group agrees within **1 × 10⁻¹⁴ absolute**, about 20 times the largest offset the pilot shows and
  six orders of magnitude below the smallest group value it shows (2.1 × 10⁻⁸). The relative offsets are
  reported beside it. Nothing else in 10.4–10.7 changes. The compose that reads the pass runs this
  rule from a commit of its own; the pass's tasks run `0d372d20`'s code, unchanged.
- **The pilot composed again under the restated X5** (Vanda 1746035, from `~/gcpsig-o1-xi0-compose`
  at `72126513`, whose job file pins compose at `1f5bc665`; the records' commit `f0564e86`): X1–X5
  hold, status `pilot`. X5's largest offsets are 4.4 × 10⁻¹⁶ absolute on a statistic and on a group
  (6.2 × 10⁻¹⁰ relative, reported). `result_pilot_x5restated.json`, sha256
  `eba7e90bb036df07b54885cdf27ab640c168e329f2eb93108a17c8eae1a771d4`. The affected-test gate at
  `1f5bc665`: Vanda, 2,019 passed. The 400 pass is Vanda 1746019 (794 tasks, 10 × 12 cores × 72 GB,
  48 h, `auto_free`), submitted without its compose.
- **The pass moved to Atlas (2026-12-13), at the owner's request.** Vanda 1746019 waited about
  6 hours on `auto_free` ("Insufficient amount of resource: node_pool") and was deleted while
  queued: no task started, and `records/` still holds the pilot's 30. The same 794 tasks run on
  Atlas as 1057655[0–3], one array of four packs on the parallel queue, each 24 cores × 128 GB,
  96 h. The pack file (sha256 `60142fff…`) is the driver's `packs --packs 4` over the pilot's
  records, the same index set as Vanda's `packs_400.txt`. The clone is `~/gcpsig-o1-xi0` at
  `f0564e86`, the pilot's commit. The records come back to Vanda's `records/` for the compose.
  - **The environment.** Atlas cannot install the lock (glibc 2.17: pyarrow and libcst do not
    build). The tasks run Atlas's micromamba env `~/gcpsig-mm`, the one the joint run's pilot used
    (Part 9), behind a `--system-site-packages` venv that adds `~/p4ctl-extra` (pyyaml, bs4,
    soupsieve, pinned to `uv.lock`) on a `.pth`. Its versions are the lock's: numpy 2.4.6,
    scipy 1.17.1, scikit-learn 1.8.0, pandas 3.0.3, pyarrow 24.0.0 and iisignature 0.24. They are
    conda-forge builds (OpenBLAS 0.3.34), on Python 3.11.16 against Vanda's 3.11.15.
  - **What that changes, measured before submitting, on records already stored.**
    - The null cell's period reading: the joint run's replicates 0–2 (written on Atlas,
      cnode-33-43-36) against this pilot's (Vanda IN). Every p is equal; statistics differ by at
      most 2.7 × 10⁻¹⁶ absolute and groups by 2.2 × 10⁻¹⁶. That is X5's quantity, inside its
      1 × 10⁻¹⁴ by about 37 times, and X1's every-tile reading, whose p's must be exact.
    - Vanda's CN and IN nodes are bit-identical on that reading: offset 0 on all 128 replicates
      with one record on each (the read-once run's arm AA against the joint run's stored record).
    - On the other Phase-3 fields of the same 15 cell-replicates, every p is equal, and one
      statistic moves beyond the last digits: Test C's AUC, by up to 1.1 × 10⁻³ relative (central)
      and 7.2 × 10⁻⁴ (period). The next largest is 1.1 × 10⁻⁷ relative, on a period group.
  - So the field cell's replicates 3–399 carry Atlas's builds, and their Test C AUCs can sit about
    10⁻³ from what Vanda would write. The result reports each record's host. No rule in 10.4–10.7
    and no check changes.
  - **The pass started on Atlas** at 10:40 ([0]), 10:58 ([1]) and 11:17 ([2]) SGT, on
    cnode-33-43-25 and cnode-33-43-23; [3] was still queued at 11:30. No record of the pass
    existed then.
- **The owner accepted the restated X5 (2026-12-13, about 11:35 SGT),** before any of the pass's
  records existed: p's (whole, even, odd, maxt) and Test B's p exact; each statistic and each group
  within 1 × 10⁻¹⁴ absolute; relative offsets reported. The compose that reads the pass runs it,
  from `1f5bc665`.
