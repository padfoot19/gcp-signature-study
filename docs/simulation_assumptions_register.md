# Simulation assumptions register (Study 1)

Compiled 2026-11-17 from the dated measurement records and the drivers' docstrings, at the owner's request. It binds nothing and registers nothing. The protocol is `docs/pre_registration.md` with `docs/amendments.md`, and a measurement's record is its dated entry in `docs/*_diagnostics.md`. Where this register and a record disagree, the record is right and the register is corrected.

## 1. What this is for

Many of Study 1's values and rules were chosen on simulated data. Four decisions were taken on it: Test D's reading on 2026-11-18 (amendment of that date) on R01–R03 and R23, Test C's interval on 2026-11-19 (amendment of that date) on R06 and its second tier (`docs/phase6_diagnostics.md` 2026-11-19, second entry), the genuineness gate's rule on 2026-11-19 (that date's second amendment) on R23 and R25, and the reading of §6.1's grid on 2026-11-19 (that date's third amendment) on R04. A simulation answers one conditional question: if the data were like this, what would the registered procedure report? This register states, for each simulation a decision rests on, what "like this" was:

- the world it drew;
- how much of the real pipeline it ran;
- what it varied;
- what it never varied.

Section 6 collects the last of these into the list of assumptions no simulation has moved.

**Scope.** A Study 1 simulation is entered when one of these rests on it: a registered value, a registered rule, a recorded gate verdict, a scope disclosure of §7.8, or a decision that is open. Section 8 lists what is left out, Study 2 included.

## 2. What a simulation can support

§7.8-D3 divides what the design imports into two sides, and the same division applies to every entry here.

- **The false-positive side does not rest on a simulation.** Tests A and B and Phase 5 are permutation tests, Test C's p is a label permutation, and Phase 4's null is a calendar shift. Each is exact under its own condition: for the permutation tests, that event and baseline windows are exchangeable under no effect; for Phase 4, that the score field's law is unchanged by the shift. Whether those hold is a fact about the archive. For Test A the protocol commits to checking it on real structure or real non-event data, after registration and before any event result is read: §6.8.1 (the pipeline on a clone of the archive with every value redrawn), §6.8.2 (the tuning set under permuted event dates) and §7.8-D2 (i) (non-event windows of the main-set era, epoch by epoch). None has run. The archive is unread.
- **The sensitivity side rests on simulation entirely.** Power, the effect-size floor, the selected c, and the labels a rejection gets from Test D, the gate and the level locus are properties of the simulated effect in the simulated noise. No archive run can check them, since no real effect is known to check against.

One caution. Several *rates under no effect* are simulation numbers too: the tree's 1.6% (R14) and the share of chance rejections a Test D reading calls robust (R02, R03). They are rates in a world that is exchangeable by construction.

**Terms.** *Production code* is a function under `src/gcpsig/` that the archive run will call. *The engine* is `gcpsig.controls.runners.event_set_calibration`, the registered calibration's own code (§9). It computes Tests A and B and Phase 5 for a synthetic set through `replicate_outcome`. The archive run's Test A is `supervised.test_a.run_test_a_on_features`. The two were compared on one draw of 450 against 4,500 windows and gave the same p and the same statistic to ten digits (`docs/phase3_diagnostics.md` 2026-11-17).

## 3. The simulated worlds

Three worlds recur. An entry names its world and states only where it departs from it.

### 3.1 World S: the synthetic main set

The world of §6.8.7's "synthetic main-set replication", of §9's calibration, and of every outcome-tree run.

| # | The simulation assumes | The archive | Where the protocol states it | Moved by |
|---|---|---|---|---|
| S1 | Under no effect, each egg's value each second is an independent Binomial(200, ½) draw: mean 100, variance 50, no dependence between eggs or seconds. | Hardware RNG output of three device families after XOR, standardised by the theoretical mean and variance, (x − 100)/√50. Real per-device moments are unmeasured. | §7.8-D3 (i); `BinomialNullGenerator`'s notes | R13 (bias and autocorrelation as detection substrates); R22 (variance scaled by era). Never as a property of baselines at production scale. |
| S2 | The effect is generator (ii): every pair of eggs correlated at ρ through one common Gaussian factor a second, nothing carried between seconds, marginals unchanged. | Unknown. The GCP reports an inter-RNG correlation on a 1-second scale. | §7.8 preamble; §7.8-D3 (iv) | R12, R13, R19, R21 for Test A, Test B or Phase 5. Through Test D, the gate and the tree only as R23's one-egg carrier, a mean shift with no correlation. |
| S3 | The claimed size is ρ_w(N, 900 s) = Z₀ / ((N − 1)·√450) with Z₀ = 0.334: the whole per-event Z inside the analysed 15 minutes. At N = 30 it is 5.43×10⁻⁴, a 1.6% rise in the variance of the per-second network score. | Unknown. The GCP's measured correlation over whole registered periods is ξ₀ = 4.26×10⁻⁵, 12.7 times smaller at N = 30. | §6.8.7; §7.8-A4 | R08 (the bracket grid, ξ₀/3 to 3 ρ_w); R01–R04, R15, R21 (multiples). |
| S4 | The effect is constant across the analysed window and absent outside it. | Unknown. Registered periods are hours long. | §7.8-A2, A3, A4 | R01, R03, R04 (spread and sustained shapes); R02, R03 (edges); R21 (bursts). |
| S5 | Every event carries the same effect. | Unknown. | §7.8-A7, C1 | R20, at a small geometry, Test A only. R23, at size: the total in every second or every fourth event, and in one year's events. |
| S6 | Baselines are fresh independent draws of the no-effect world, of the event windows' length and egg count, ten an event. Events and baselines are exchangeable by construction. | Stretches of the archive outside every registered window, no two sharing a second, matched on time of day, weekday, egg count ±2, season and coverage. Not matched on year or egg identity. | §4.5; §7.8-D2 | R22 (an era imbalance); R10 and, at size, R23 (data missing from one arm). R37, at size: null baselines at whole-week shifts in the replicate's own archive, beside its events. |
| S7 | Thirty eggs report in every window, the same thirty throughout. | A roster that grows, churns and differs between an event and its baselines. | §6.8.7 (N_cal = 30, "era-typical"); §7.8-D2 | R15 (N = 10 and 65, Test A only, at 17 events). R23 and R25 (N = 10 and 65 at size, one count throughout a set). |
| S8 | Every egg reports every second. | Outages and missing trials. §5.1 reads complete sub-paths only and §4.5 matches coverage. | §4.5; §5.1 | R10. R23, at size, in the events only. R24, at size, one blank block in either arm. |
| S9 | 450 events, 4,500 baselines, T = 900 s, τ_s = 3 s, L = 5, the linear kernel, B = 10,000. | 465 accepted events on the pinned registry; the calibration is re-run at the exact count before lock. | §6.8.7 | R04 (T, L, kernel); R09 (τ_s); R15 (17 events). |
| S10 | c = 0.5, the effect floor 2.587×10⁻⁴, the AUC floor 0.540 and the Phase-5 floor 2.239×10⁻³: the provisional values of 2026-08-24, measured in this world. | Re-derived at lock, in this world again. | §9.1, §9.2 | R08 (c over its grid). No run has moved a floor. |
| S11 | In an effect cell the events are Gaussian and the baselines integer counts. | Integer counts throughout. | `InterEggCorrelationGenerator`'s notes | R18: Tests A and Phase 5 do not see it; the Phase-4 scan does. R37, at size: Gaussian throughout, events and baselines alike. |
| S12 | Features come from production `stack_window_features`; the statistic from the engine. Acquisition, cleaning, window extraction and §4.5's matching are not run. | The whole pipeline. | — | — |
| S13 | Phase 4 is not run. Its enrichment is taken present and absent. | Phase 4 scans the archive. | amendment 2026-11-14 (third entry) | R37: Phase 4 refitted exactly on each replicate's archive, beside Phases 3 and 5 on the same archive. |
| S14 | Test C's p is the replicate's AUC against a pool of AUCs from no-effect replicates, not its own label permutation. | Test C's own label permutation, B = 10,000. | amendment 2026-11-14 (third entry) | R06's second tier (`docs/phase6_diagnostics.md` 2026-11-19, second entry): on each replicate's own permutations the interval matched the pooled stand-in's, width ratio 1.008. |
| S15 | The gate's integrity metrics are independent uniform draws, so its sliver is 15 random windows. Its years are the calendar's. An egg leaves the events' network path and the baselines' features are kept. | Real metrics; re-matched baselines for each leave-out. | §6.8.6 | R05 (a sliver that tags the carrying windows, or half of them). R23 and R25 (an effect carried by one egg or one year, through production's gate; R25 at three egg counts). R26 (R05's rows read under the rule of a third; the validation's two arms through production's gate). |

**Two rows carry most of the weight.** S3: every power figure, and every rule tuned for power, is at the most detectable reading of the claim. At ξ₀ the measured power is 0.05 (§9.2), and for the claimed total spread over the registered seconds Test A rejects in about 0.1 (R01, R04). S6 with S1: they are the false-positive side's only exposure, and the checks of section 2 are what test them.

### 3.2 World P: the Phase-4 score field and the synthetic archives

The world of §6.6's design measurements and of §6.8.5's control.

| # | The simulation assumes | The archive | Moved by |
|---|---|---|---|
| P1 | At score level, a stationary score field with the overlap of the scan's shared seconds stands in for a scan. Neighbouring windows correlate at 2/3 and 1/3. | The real scan's kNN score reads 0.593 and 0.265, which §6.8.5 (a-iv) reports. | R17 (kNN archives beside the score-level arms) |
| P2 | Structure the null must survive is modelled: era drift, seasonality peaking in December and in March, a New-Year feature, weekly and diurnal structure, and all together with bursts, each at once the GCP-scale excess. Twelve weekday arms were measured in the design. | Unknown. The records call the models "stress levels, not estimates". | R16, R17 |
| P3 | A synthetic archive draws the per-second network z from the network-level law. Binomial discreteness at archive scale is not modelled. | Integer counts per egg. | — |
| P4 | Events sit where the registered calendar puts them. | The same calendar. It was re-registered on 2026-11-15 with 465 events on 5,844 days, and the control is owed a re-run on it. | R37: re-measured on the 465-event calendar, for power, not level. The control's level re-run is still owed. |
| P5 | The recall plant is generator (ii) in integer form. Its central placement plants in the window the `central` rule reads. | Unknown. That placement "flatters `central` and the min-p" (`docs/phase4_diagnostics.md` 2026-10-16). | R16 (twelve placement cells) |
| P6 | Windows left unscored for missing data are not modelled as the archive will have them. Two records: the mechanism alone, then its effect on §6.6 under four outage models. | "The real archive's outages, which nobody has measured" (`docs/phase4_diagnostics.md` 2026-11-13); "whose alignment with events is unknown until it is read" (2026-11-27). | R36 |

### 3.3 World T: small-geometry mechanism checks

Some findings were made at a small size, to see a mechanism quickly: 40 event windows of 60 s on 12 eggs with B = 200 (R20), 40 against 80 windows on 20 eggs (R10), 20 against 20 (R13, the size §6.8.4 registers). A rate measured there is not a rate at World S's size. An entry in this world says so.

## 4. Entries: decisions that are open

**R01. The confirmatory tree under a true effect.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-16 (second entry); pilot, 2026-11-16.
- *Driver.* `scripts/study1_tree_power.py` (`c24d686`; records at `b04894f`). Vanda, 4,000 replicates.
- *Steers.* §6.4's criterion, amended on 2026-11-18, and §7.2's cap, which stands. It also first showed the gate's triggers at the claimed size (R05).
- *World.* S. Ten cells of 400: no effect; ρ_w and 2 ρ_w in the analysed 900 s; the claimed per-event total over each event's registered seconds at 1, 2 and 4 times; ρ_w at every second Test D reads at 1, 1.5, 2 and 3 times.
- *Production code.* Test D's window placement and band rule, the gate, the level locus, Test C, the outcome assembly. *Its own:* the per-second correlation profile and the event draw.
- *Varied.* Where the effect sits in time (S4) and its size (S3).
- *Not varied.* S1, S2, S5–S10, S13–S15.
- *Limits the record states.* Nothing about the archive; provisional floors; no cell between 1 and 1.5 ρ_w; 450 of 465 events; one seed.
- *Status.* Recorded. It is the finding behind amendment 2026-11-18, which replaced the band criterion it measured.

**R02. Test D read as six of the eight overlapping perturbations.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-17.
- *Driver.* `scripts/study1_test_d_rule.py` (`49fd328`; records at `c46b6ea`). Vanda, 4,800 replicates.
- *Steers.* The same decision. The candidate was read from R01's rows, so this run drew fresh ones against criteria fixed beforehand.
- *World.* S. Four cells: no effect (4,000); ρ_w in the window (400); the window shape's total, and three times it, in the window's first 60 s (200 each).
- *Production code.* As R01.
- *Varied.* S4, by a one-minute artefact at the leading edge; its size, at two levels.
- *Not varied.* As R01. Also: the artefact's width, its end of the window, and any spread shape.
- *Limits the record states.* Power on the anchor's shape only; a 60-s artefact at the leading edge only; which counting rule is best; the tree's null rate with Phase 4 run; anything about the gate.
- *Status.* Criteria met. Not adopted: the owner chose R03's reading (amendment 2026-11-18).

**R03. Test D read under the four smallest perturbations.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-17 (second entry).
- *Driver.* `scripts/study1_test_d_small.py` (`9561037`; records at `ffa4eaf`), through R02's steps and R01's replicate. Vanda, 5,200 replicates.
- *Steers.* The same decision: this reading, R02's, or neither.
- *World.* S. Ten cells: no effect (2,000); ρ_w in the window and ρ_w sustained (800 each); four times the claim over the registered seconds (400); three times the total in the first and in the last 60 s (200 each); three times the total in the first 2, 3 and 5 minutes, and the claimed total in the first 5 (200 each).
- *Production code.* As R01.
- *Varied.* S4, by spread and sustained shapes, both edges, and the edge's width.
- *Not varied.* As R01. Also: a wide edge at the trailing end; widths between 2 and 3 minutes; an artefact inside the window; an edge at any size but three times the total, or once it for the 5-minute edge.
- *Limits the record states.* The above, and that the 0.85 bar for the spread cell was this run's own choice.
- *Status.* Criteria met. Its reading is §6.4's criterion since amendment 2026-11-18.

**R04. §6.1's robustness grid, and its no-effect follow-up.**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-17 and 2026-11-17 (second entry), and 2026-11-19, the same run counted by window. Another session's run.
- *Driver.* `scripts/study1_robustness_grid.py` (`f845228`, records at `b6c124e`; the follow-up `a5a52b6`, records at `b22f6cc`). Vanda, 400 sets, then 800 no-effect sets.
- *Steers.* §6.1's reading of its table of 24, decided on 2026-11-19 (that date's third amendment): one reading a window, no count of rejecting combinations, the other windows against the measured rates. It also showed the proposal's Outcome 1 asking for a rejection across the windows, which the claimed effect gives in 13 sets of 400; the phrase was struck.
- *World.* S. Six cells in each set: no effect; ρ_w in the window; the claimed total over the registered seconds; ρ_w sustained at 1, 1.5 and 2 times. Each at four windows (60, 300, 900, 3,600 s), three depths and both kernels. A set's cells share their baselines at each window.
- *Production code.* The features. The statistic at each combination is the driver's and the engine's, checked against production Test A on one draw (section 2).
- *Varied.* S9 (window length, depth, kernel); S4 and S3 by the six cells.
- *Not varied.* S1, S2, S5–S8, S10. The follow-up drew only the no-effect cell, at 900 and 3,600 s.
- *Limits the record states.* Generator (ii) only; provisional c and N; the τ_s = 15 s rung and Tests B and C off the headline unmeasured.
- *Status.* Recorded. The first run's high no-effect row at 3,600 s (36 of 400) did not recur (46 of 800). Its rates are bound into §6.1 at the provisional c and N, and are owed again if §9 locks other values.

**R05. The genuineness gate.**
- *Record.* `docs/phase6_diagnostics.md` 2026-10-30. The gate's readings at the claimed size are in R01–R03's records.
- *Driver.* `scripts/study1_genuineness_sliver.py` (the simulator of `1df23aa`). Workstation: 200 replicates on the window axes, 20 on the egg axis.
- *Steers.* Amendment 2026-10-30 (seventh entry): the sliver is chosen on integrity, and the gate's validation is specified. And the open question R01–R03 raised: at ρ_w the gate triggers on 0.24 to 0.33 of the evenly spread rejections it applies to.
- *World.* S. A uniform effect at ρ\*, ρ_w, 1.5 ρ_w and 2 ρ_w; an effect carried by 15 windows; no effect. On the egg axis, a uniform effect at 2 ρ_w and a single-egg carrier (a mean shift of 0.02 to 0.5 SD). Its years are 15 equal random groups, and baselines are not re-matched for a leave-out.
- *Production code.* Its own effect-size and leave-out functions, which the record checked against production's to 10⁻¹⁶. R01–R03 run production `genuineness_gate`.
- *Varied.* S3; concentration in 15 windows; concentration in one egg; whether the metric flags all the carrying windows or half.
- *Not varied.* The egg axis at ρ_w, which R01–R03 ran first and where it is the main trigger; real integrity metrics; concentration in a year; S7 and S9; re-matched baselines.
- *Limits the record states.* "Near the floor the gate is noisy whatever chooses the sliver"; the egg rows are 20 replicates.
- *Status.* The registered validation (`scripts/study1_genuineness_validation.py`: a uniform effect at 2 ρ_w must survive and a single-egg carrier must trigger, 200 replicates each) is built and not run. A reading of R01–R03's rows by distance from the floor was made on 2026-11-17 and is not yet a dated entry. The gate read by the share a subset carries is R23 (at a half) and R25 (at a third, on fresh replicates). Amendment 2026-11-19 (second entry) made the reading at a third §6.8.6's rule. This entry's counts were read against the floor and its rows were not kept. R26 drew them again on the recorded seeds, read the sliver-carried effect under the rule, and ran the validation's two arms at the provisional floor under a seed of its own.

**R06. Test C's interval.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-12, and its second tier 2026-11-19 (second entry).
- *Driver.* `scripts/study1_test_c_interval.py` (`2ef4906`, pinned at `d5fae41`). Atlas, 1,000 replicates an arm. The second tier at `f93ccc5`: 100 effect replicates, each with its own 1,000 label permutations, on Atlas (`1040558[]` and the serial retry `1045118[]`).
- *Steers.* Amendment 2026-11-09 (decision 2): Test C's interval is replaced by a calibrated one, chosen by the owner on this comparison. Decided on 2026-11-19 (amendment of that date): the permutation shift, read off the label permutations Test C's p reads.
- *World.* S. Two arms, no effect and an effect; four interval constructions on the same replicates; Test C's nested 5 × 5 cross-validation once a replicate.
- *Not varied.* Everything but the construction. The record: "coverage at any other ρ, geometry or depth".
- *Limits the record states.* The archive's AUC distribution; for the permutation-shift candidate, the difference between a replicate's own permutation null and the across-replicate null standing in for it (S14), which the second tier measured: on 100 effect replicates the own-null interval covered its target in 95, with a median width 1.008 times the stand-in's. The second tier did not run the null arm on its own permutations, and its quantiles came from 1,000 permutations, not 10,000.
- *Status.* Both tiers recorded.

**R23. Test D's two readings and the gate where the egg count, the events, the coverage and the carrier change.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-18.
- *Driver.* `scripts/study1_tree_stress.py` (`cf22d1c`; records at `e2ea6b4`), through R02's steps and R01's replicate. Vanda, 8,300 replicates.
- *Steers.* Test D's reading, decided on 2026-11-18, and the gate's rule, decided on 2026-11-19. It also bears on two the run was not built for: §4.5's coverage criterion and Phase 5's coverage tolerance.
- *World.* S, with one assumption moved in each of five blocks and none in a sixth. Ten eggs and sixty-five, each at its own ρ_w(N); the set's total in every second or every fourth event; 8% of each event's seconds reported by no egg, the baselines complete; an effect carried by one egg (a mean shift of 0.04 or 0.05 SD, no correlation) or by the 33 events of one year (12 or 15 ρ_w). Each block has its own no-effect cell where its world differs under no effect.
- *Production code.* As R01, and the feature's rule for a second no egg reports, Phase 5's M_b with a missing trial at zero, and `genuineness_gate` on the carriers. *Its own:* the gate's two share readings, computed from production's stored effect sizes.
- *Varied.* S5, S7, S8 with S6, and S15 by the carriers. Twenty-five lines were fixed beforehand.
- *Not varied.* S1, S3, S4 (the anchor's shape and a one-minute leading edge only), S9, S10 (the floors are thirty eggs' at every count), S13, S14. No two assumptions together; no roster that changes within a set; missing seconds in one dose, one shape and one arm; a carrier in one egg or one year only.
- *Limits the record states.* The above; how often the archive holds a second no egg reports; that its reading of why Test A leaves its level is a calculation the spread fits and not an experiment; a cut other than one half for the share reading.
- *Status.* 21 of 25 lines held. Not held: Test A's level with the missing seconds (0.069 at 0.05, p above 0.95 in 0.167), both readings' share of a real effect kept in that world (0.835, 0.832 against 0.85), and six of eight with the effect in every second event (0.843). Reported with no line: the share reading triggers on 0.28 of even effects at ten eggs, and gives up the registered gate's hold on the null's chance rejections; Phase 5 reads a clean rejection in every replicate of the missing-data world. §6.4 was amended on 2026-11-18 to the four smallest; the gate is unchanged.

**R24. The tolerance of §4.5's sixth criterion: the share of complete sub-paths.**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-18, which carries a dated note on R23's measurement beyond its range.
- *Driver.* `scripts/study1_share_tolerance.py` (`1810238`; run at `f93ccc5`). Atlas `1040557[]`, 200 replicates. Design: `docs/preregistration_design_notes.md` 2026-11-12, fixed before any replicate.
- *Steers.* The open decision on the sixth criterion's tolerance (lock-in reminder 26). The pre-fixed rule's bound is 1/60, so the choice is the owner's. Four options are listed in the record.
- *World.* S at §9's geometry (450 against 4,500, 30 eggs, T = 900 s, L = 5, c = 0.5), with B = 200. A thinned window has one block of 1/60, 3/60 or 6/60 of its seconds in which no egg reports, on the 15-second grid.
- *Production code.* Test A through `run_test_a_on_features`, on the linear and RBF kernels, at τ_s = 3 and 15 s.
- *Varied.* S8, with S6 broken in one arm, in one block shape. All events or all baselines are thinned, and 5% or 20% of events at 6/60.
- *Not varied.*
  - S1–S5, S7, S9–S15.
  - Scattered missing seconds: R23 drew those, at 8% in the events only, and its 0.22 imbalance in the share is past this record's largest.
  - A dose between the arms; another T, N or number of events.
- *Limits the record states.* That at 200 replicates the bar of 0.08 is about two standard errors; how many baselines a tolerance leaves an event, which needs the archive; power; §6.6's scan.
- *Status.* The linear tests held at every imbalance tried, up to 6/60. RBF failed at τ_s = 3 from 3/60 and at τ_s = 15 at 6/60. Beyond this record's range, R23's scattered 8% moved the linear headline off its level (0.069 at 0.05 against the benchmark's 0.054; p above 0.95 in 0.167).

**R25. The gate read by share at a third, on fresh replicates.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-19, and that date's third entry for the cut's range.
- *Driver.* `scripts/study1_gate_share.py` (`aea08ff`; records at `2b71c3d`), through R23's worlds and pools, R02's steps and R01's replicate. Vanda, 11,000 replicates.
- *Steers.* The gate's rule, decided on 2026-11-19: §6.8.6 reads the share at a third (that date's second amendment). The cut was read from R23's rows after that run, so this run drew fresh ones against lines fixed beforehand.
- *World.* S at ten, thirty and sixty-five eggs. At each count: no effect; an even effect at the count's own ρ_w; one egg's mean raised (0.04 SD at thirty eggs, and at thirty also 0.05; scaled by √(N/30) at the other counts); and 12 ρ_w in the 33 events of one year (15 too at thirty eggs).
- *Production code.* As R01, with `genuineness_gate` on the carriers and Test D read by `window_robust`, §6.4's criterion since amendment 2026-11-18. *Its own:* the share readings, computed from production's stored effect sizes.
- *Varied.* S7 by the count, and S15 by the carriers, each at three counts.
- *Not varied.* S1–S6, S8–S10 (the floors are thirty eggs' at every count), S13, S14. No roster that changes within a set; no carrier in two eggs or a few years, or beside an even effect; no missing data or uneven events on fresh replicates.
- *Limits the record states.* The above; that 0.05 and 0.90 are this run's own bars and a third one of three cuts read; that whether a gate should also stop chance rejections is not a measurement.
- *Status.* 14 of 14 lines held: the reading triggers on none of 504 even-effect rejections at thirty and sixty-five eggs and on 0.019 at ten, and on 0.949 to 1.000 of carried ones. With no effect it lets 19 positive verdicts in 8,000 through against the registered gate's 6; they read Outcome 12, and none reads Outcome 1 or 4. The owner adopted the reading on 2026-11-19. The cut has no source and is not derived: read afterwards on these rows and on R23's, both lines hold for cuts from about 0.23 to 0.38, a third is inside that range and a seventh is not (third entry). That range is this world's, and its two bars are choices.

**R26. The rule of a third on the sliver's arms and on the validation's two.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-19, fourth entry.
- *Driver.* `scripts/study1_gate_third_arms.py` (`3235ee6`; run at `c76ffd0`). Vanda, one node: R05's 200 and 20 replicates drawn again on their recorded seeds, and 200 replicates of each validation arm under the measurement's own seed.
- *Steers.* Nothing new. The owner asked for it on 2026-11-19, after adopting the rule: the two cases the amendment's record named as not read under it.
- *World.* S. Part S is R05's world and rows: all 57 of that record's counts against the floor are reproduced. Part V is the registered validation's plan at the provisional floor and c: a uniform effect at 2 ρ_w and a 0.1-SD shift on one egg, 450 events, thirty eggs, 16 years.
- *Production code.* Part S: R05's own effect-size and leave-out functions. Part V: `validation_replicate`, with production's `genuineness_gate` and its reading of the carrier. *Its own:* the two readings of part S's rows, and the floor reading beside production's verdict in part V.
- *Varied.* As R05: S3, concentration in 15 windows or in one egg, and whether the metric flags all the carrying windows or half.
- *Not varied.* As R05: real integrity metrics, a metric that flags under half of the carrying windows, concentration in a year, S7 and S9, re-matched baselines. In part V, the floor, c and the two arms' sizes.
- *Limits the record states.* Part V is not §10's verdict: the registered driver takes its floor and c from §9's event-set verdict and draws the control's own streams. The egg rows are 20 replicates. A metric that flags 6 of the 15 carrying windows would leave about 0.36 of the effect, over the cut; that is arithmetic, and no such arm was drawn.
- *Status.* 11 of 11 lines held. At a third the sliver's removal catches a sliver-carried effect in 185 of 187 at the smallest arm and in 200 of 200 at the four larger; no even effect is read as carried in 655, where the floor reading triggered on 66; a half-flagged sliver is caught in 0.82 to 1.00, where the floor reading's catch fades to none as the effect grows. Both validation arms pass on 200 of 200 at a third, and on 200 and 199 against the floor. The registered validation is still built and not run.

**R27. A second window rule: Test A over the registered periods (stage 1).**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-20; pilot `1597310`, 2026-11-20.
- *Driver.* `scripts/study1_period_rule.py` (`53783d2`; job file `b65df50`). Vanda, 1,200 sets read in eleven cells.
- *Steers.* Whether Phase 3 adds the registered-period rule beside §5.3's central window, its baselines and its weighting, and so Outcome 13's reading (the owner's decisions of 2026-11-20; nothing amended).
- *World.* S, on the main set's 465-event registered calendar, tiled at 900 s. Plain sets (null; spread over the registered periods at 0.5 to 1.5 times the claimed total; in the window; over an hour; a field at 30 eggs), structured sets (year terms and bursts: null, spread), and a field at 65 eggs.
- *Production code.* §5.1's feature and the engine's linear level permutation test for the central rule. *Its own:* the tiles, the shadow schedules, the block null and the two weightings.
- *Varied.* Where the effect sits in time (S4), its size (S3), the background (structured terms), the egg count at one cell, and the shadows read (two, five, ten).
- *Not varied.* S1, S2, S5–S10, S13–S15; one tile length; one combination rule.
- *Limits the record states.* Stage 2 (Test D, the gate, Phase 5 on the rule) unmeasured; the archive; the central rule's own excess on the structured background (§7.8-D2).
- *Status.* All four lines held: level, spread 0.925, window 0.970, weighting event. The decision is the owner's.

**R29. The registered-period rule's stage 2: floors (2a) and the confirmatory tree (2b).**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-21 (2a) and 2026-11-22 (2b); pilots `1599750`, `1599751`.
- *Driver.* `scripts/study1_period_tree.py` (`16f2178`, fixed `c9f7aea`; job file `cd0420f`). Vanda: 200 floor sets, then 2,000 tree sets in five cells.
- *Steers.* Whether Phase 3 adopts the period rule beside §5.3's central window, and with it Outcome 13's reading (the owner's decisions of 2026-11-21; nothing amended).
- *World.* S, on the main set's 465-event calendar tiled at 900 s, as R27; plain background only.
- *Production code.* Test D's perturbations, the genuineness gate, §7.6's locus, §7.2's zones and verdicts, the outcome assembly, Phase 5's reading and Test C with folds grouped by event. *Its own:* the tiles, the shadow schedules, the block null, the period readings of Phase 5 (a linear block statistic) and Test C (one row a schedule), and the floors.
- *Varied.* Where the effect sits in time, and its size at two points for the spread.
- *Not varied.* The structured background; egg counts; Test D's reading of the combination; the floor rule.
- *Limits the record states.* The archive; the tree on a structured background.
- *Status.* Level held (0.0015). Spread failed: 0.7125 against 0.80 (central alone 0.010). Window failed: 24 of 400 lost against 20 allowed. Diagnosed: the doubling at Test D's perturbations and the period rule's own fragility when tiles are shortened. The decision is the owner's.

**R33. Stage 2b's records read again, and a window-level calculation by sign half.**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-23.
- *Driver.* `scripts/study1_period_tree_pointers.py`. Workstation: R29's 2,000 tree records, and 4,000 windows a kind drawn for the two window-level steps.
- *Steers.* The owner's instruction of 2026-11-23 to measure the parity reading of Test A on fresh sets before deciding on the period rule (`scripts/study1_parity_rule.py`, `e580089`); and that run's push multiples. Nothing amended.
- *World.* S, as R29, for the recounts. For the window-level steps: single windows of 900 s and thirty eggs, the binomial null, generator (ii) at four times ρ_w, and a consistent push at four times Z₀.
- *Production code.* §5.1's feature, `sign_flip_odd_mask`, and stage 2's classification, which the recounts vary. *Its own:* the alternative readings of the conjuncts; the deflection ratio μᵀWμ / √tr((ΣW)²).
- *Varied.* How Test D, the floor, Test C and the combination's weights are read; the coordinates kept; c.
- *Not varied.* Everything R29 did not; the effect is direction-free but for the one push.
- *Limits the record states.* Every reading was chosen after stage 2b's result, so none is a measurement; the halves are a window-level calculation, checked against ten set-level ratios (largest gap 7%); no level is measured.
- *Status.* Pointers only. No reading of the conjuncts clears 0.80 with room (0.805 with Test D removed). The sign-flipping half holds 74% of Test A's null variance and none of a direction-free effect's signal; the other half alone has 1.97 times the whole's deflection by this calculation. Measured on fresh sets it is 1.8, and worth less than that in power (R34).

**R34. Test A read by sign parity, on both window rules.**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-23 (second entry); pilot `1611580`.
- *Driver.* `scripts/study1_parity_rule.py` (`e580089`; job file `bc6cfab`). Vanda, 1,000 sets read in fourteen cells.
- *Steers.* Whether Test A is read by its two sign halves, on the period rule or on both, and with it whether the period rule can meet stage 2b's spread line (the owner's instruction of 2026-11-23; nothing amended).
- *World.* S, on the main set's 465-event calendar tiled at 900 s, as R27. Plain sets: null; a spread effect and a window effect at four multiples each; the hour; a consistent push in the window and one spread, at 0.4 and 0.45 of Z₀. Structured sets (year terms and bursts at 1×): null, and the spread effect.
- *Production code.* §5.1's feature, `sign_flip_odd_mask`, the engine's level permutation test for the central rule, and Test B's standardised max-statistic. *Its own:* stage 1's tiles, shadows and block null; the split into halves; the push draw.
- *Varied.* The reading (whole, each half, the pair, the max-statistic); where the effect sits and its size; whether it has a direction; the background.
- *Not varied.* S1, S2, S5–S10, S13–S15; thirty eggs; the structure's size; a push of one sign only; no drift between an event and its shadows.
- *Limits the record states.* The tree is unmeasured under any of these readings; which background the archive is nearer is unknown; the mixed reading (the pair on the period rule alone) is post hoc.
- *Status.* Level, spread (0.980) and window (0.990) held; direction failed (the pair 0.058 to 0.063 below the whole on three of four readings, 0.05 allowed). On the plain background the combination's rate at the clean cut rises from 0.658 to 0.847 on the spread effect; on the structured background the pair gains nothing (0.777 against 0.790) and raises the combination's false-rejection rate from 0.105 to 0.138. The decision is the owner's.

**R35. The tree with the period rule read by its sign halves, on two backgrounds (option 2).**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-23 (third entry, the floors) and 2026-11-25 (the tree). Pilots `1615783` (floors) and `1616151` (tree); packs `1615941`–`1615943` and `1616152`–`1616158`.
- *Driver.* `scripts/study1_parity_tree.py` (`6ec047a`; job file `ec41dbd`). Vanda: 200 floor sets, then 2,000 tree sets in seven cells.
- *Steers.* Whether Phase 3 adopts the registered-period rule read by its sign halves beside §5.3's central window, with Test D on the carrying rule's own p (the owner's decision of 2026-11-23; nothing amended).
- *World.* S, on the main set's 465-event calendar tiled at 900 s, as R27. Plain sets: null; a spread effect, an in-window effect and an hour-long one at the claimed size; a consistent push spread at 0.45 of Z₀. Structured sets (year terms and bursts at 1×; an event and its shadows share its year's term, a central baseline has its own): null, and the spread effect.
- *Production code.* As R29, with §5.1's feature split by `sign_flip_odd_mask`. *Its own:* the tiles, shadows and block null; the halves and the pair; the period readings of Test C and Phase 5; the floors at each half's own point; the structured background on blocks with margins.
- *Varied.* Where the effect sits, its direction, and the background; four readings of every set on the same draws.
- *Not varied.* Effect size (one point a shape); egg counts; the structure's size; a variance that drifts between an event and its shadows; a push whose sign differs by event.
- *Limits the record states.* The reading was chosen after the parity run (R34) and is measured here on fresh sets; the push point's floor sits at 0.750 power, not 0.80; the archive's variance structure is unknown.
- *Status.* Floors measured; both points pass their check (0.775 and 0.750, each interval containing 0.80). Tree measured: all four lines hold on the candidate (level 2/1,200 and 15/800; spread 0.870; window 3/400 lost; direction 0.0375 below `whole_d`). On the structured background every reading sits near half (candidate 0.465, `whole_d` 0.4825). Nothing amended; the decision is the owner's.

**R36. §6.6's scan on windows with few complete sub-paths, under outage models and floors.**
- *Record.* `docs/phase4_diagnostics.md` 2026-11-13 (stage 1, the mechanism) and 2026-11-27 (stage 2). Design: `docs/preregistration_design_notes.md` 2026-11-13, both stages, fixed before any replicate.
- *Driver.* `scripts/study1_phase4_partial_windows.py` (stage 1 at `f80a25d`; stage 2 at `3179eeb`). Stage 1 ran 3 archives on the workstation. Stage 2 ran 1,000 on Atlas (`1045670[0-2]`, helper `1047201`).
- *Steers.* Whether §6.6 scores a window below a share of complete sub-paths, and at which floor (lock-in reminder 27). The rule recommended floor 1, and the owner adopted it: amendment 2026-11-27 (second entry).
- *World.* P at the main set's geometry with a null per-second network z (stage 2: 5,844 days and the registered 465-event calendar). Outage episodes have no egg reporting, with durations log-uniform on [3 s, 4 h]. Stage 2's four models: independent (A), by event era (B), and coincident with 0.5% or 2% of headline windows (C0.5, C2).
- *Production code.* The exact 44-dimensional span with §5.1's mean over complete sub-paths, the kNN-Mean (k = 50) on the holdout's variance norm, `build_aggregate_score_field`, the enrichment test's `full` and `central` rules under whole-week shifts, and Outcome 5's Q. *Its own:* the outage models, and the floors applied by refitting the corpus and norm.
- *Varied.* The outage model and the floor (none, 1/3, 1/2, 2/3, 0.9, 1).
- *Not varied.* Any effect; scattered single missing seconds; partial-egg coverage, which changes no feature; another k, stride or window.
- *Limits the record states.* The real archive's outages; power under an effect; outage shapes beyond these episodes.
- *Status.* Stage 1: the score rises steadily as the share falls. Stage 2: every floor holds under A and B. Coincident outages read as enrichment (C2 with no floor: mean T `full` +2.07, p < 0.01 in 0.34). Only floor 1 holds under every model, at about 0.8% of scored windows under A and B.

**R37. The joint Outcome-1 run: Phases 3, 4 and 5 read on one archive a replicate.**
- *Record.* `docs/phase6_diagnostics.md` 2026-12-11. Design: `docs/drafts/outcome1_joint_reach_design.md`, whose reading rule was fixed before any replicate.
- *Driver.* `scripts/study1_outcome1_joint.py`. Tasks ran `d93510a1`'s code and wrote their records at `49c97bac`; the compose ran `99dd34a6`'s driver. Pilot on Atlas (3 replicates); the 400 pass on Vanda (`1727944`), composed by `1738399`.
- *Steers.* What Outcome 1's reach is when every phase reads the same archive. It supersedes lock-in reminder 34's products, and §6.6's stated power for the 465-event calendar (that sentence is the owner's to amend). Nothing amended.
- *World.* S and P together, on the 465-event calendar at N = 30:
  - one Gaussian network archive a replicate, with per-egg data derived from it by Matheron's rule;
  - central baselines at whole-week shifts in the same archive;
  - shadows at production's shadow weeks, shared between events where they fall together;
  - Phase 4 refitted exactly on the archive.
  
  Cells: null; the window and spread shapes at the claim and at ρ* = 0.757×.
- *Production code.* `assemble_base_outcome`; Phase 4's exact refit and `aggregate_enrichment`, with M3's shortcut beside them; §6.6's two rules. *Its own:* the archive and its derivation, the plants, the tree's stand-ins for Phase 5, Test C and the gate, and the provisional floors at c = 0.5.
- *Varied.* The effect's shape and size.
- *Not varied.* S1, S5, S7–S10, S14, S15; the structured background; N; an hour-long effect or a push.
- *Limits the record states.* A synthetic Gaussian archive. R1 is conditional on §6.8.1, §6.8.2, §6.8.5, §9.1 and §7.7. The floors and c are provisional.
- *Status.* V1–V4 hold. Outcome 1 is reached in 0.5375 (window) and 0.70 (spread) at the claim, 0.21 and 0.33 at ρ*, and 0 of 400 null replicates. The phases are positively dependent in every effect cell. An observation outside the reading rule: the null cell's period rule rejects 0.0925 at 0.05, in the first reading of it with shared shadows. It is under diagnosis (`docs/drafts/outcome1_null_period_diagnosis.md`), and nothing is amended.

**R38. The period rule's null excess, diagnosed: four arms on the joint run's archives.**
- *Record.* `docs/phase6_diagnostics.md` 2026-12-12. Design: `docs/drafts/outcome1_null_period_diagnosis.md`, whose arms, checks and statements were fixed before any replicate.
- *Driver.* `scripts/study1_outcome1_null_diag.py`. Records at `6dc50216`, composed at `2061f0f9`. Vanda `1738649` (pilot) and `1742472` (400 pass), composed by `1743459`.
- *Steers.* The owner's response to R37's null-cell figure. Nothing amended.
- *World.* R37's archives, replicates 0–399, with each schedule's events and shadows read either from the replicate's archive or from an archive of the schedule's own (arms AA, AF, FA, FF).
- *Production code.* None of the period rule's: the harness's stand-ins, as in R37.
- *Varied.* Which sharing between schedules is kept.
- *Not varied.* Everything R37 holds fixed; the read-once rule is absent throughout.
- *Limits the record states.* The harness predates §5.3's read-once rule (amendment 2026-12-09, seventh entry), so it reads sharing production's rule partly removes. A synthetic Gaussian archive.
- *Status.* D1 and D2 hold. With nothing shared the rule holds its level (FF 0.055 at 0.05). Both kinds of sharing add to the excess (+0.035, +0.0425), and neither alone moves the rate (AF 0.0575, FA 0.050).

**R39. The GCP's network-variance statistic on the joint run's archives.**
- *Record.* `docs/phase6_diagnostics.md` 2026-12-12 (second entry).
- *Driver.* `scripts/study1_outcome1_template.py` (`a2104792`). Vanda `1743605`/`1743606` (pilot), `1743610` (400 pass), composed by `1743611`.
- *Steers.* How a correctly guessed template compares with the project's tests. Nothing amended.
- *World.* R37's archives and cells, regenerated exactly; the statistic read over each event's whole registered period.
- *Production code.* The reproduction module's per-event conversion and Stouffer; the joint run's decisions through its own readers.
- *Varied.* Nothing beyond R37's cells.
- *Not varied.* Everything R37 holds fixed.
- *Limits the record states.* The statistic matches the plant exactly, so its power is an upper bound for a template.
- *Status.* V1–V3 hold. Spread: 1.000 at both sizes. Window: 0.6175 at 0.05 and 0.305 at 0.01 at the claim, against Phase 4's 0.600 at 0.01.

**R40. The period rule's null excess under §5.3's read-once rule: arm AA_RO on the joint run's archives.**
- *Record.* `docs/phase6_diagnostics.md` 2026-12-12 (third entry). Design: Part 6 of `docs/drafts/outcome1_null_period_diagnosis.md` (`8770f284`), fixed before any replicate.
- *Driver.* `scripts/study1_outcome1_null_diag.py --arms read_once`, pinned at `cc8e4cfd`, run from `262d9750`. Vanda `1743807` (pilot) and `1743994` (400 pass), composed by `1743996`.
- *Steers.* The owner's response to R37's null-cell figure, after R38. Nothing amended.
- *World.* R37's archives, replicates 0–399, events and shadows read from the replicate's archive (R38's arm AA), with and without production's read-once pass on the plan's schedules.
- *Production code.* `gcpsig.supervised.period_rule.read_once`, called as `period_floors.read_once_positions` calls it. The period statistic is still the harness's stand-in, as in R37.
- *Varied.* Whether the read-once pass runs before the statistic.
- *Not varied.* Everything R37 holds fixed; the partial overlaps, which the pass keeps.
- *Limits the record states.* A synthetic Gaussian archive; the partial overlaps are not separated; the joint run's power cells were read without the pass, so the period rule's power under read-once on that design is unmeasured.
- *Status.* D1–D3 hold. Under read-once the rule rejects in 0.0675 [0.047, 0.096] at 0.05, so S4 ("holds its level") as fixed; the pass lowers the rate by 0.025 [0.0025, 0.0475]. The point estimate stays above 0.05.

**R41. The period rule's power, and Outcome 1's, in the joint run's planted cells under §5.3's read-once rule.**
- *Record.* `docs/phase6_diagnostics.md` 2026-12-13. Design: Part 7 of `docs/drafts/outcome1_null_period_diagnosis.md` (`b828960e`), fixed before any replicate.
- *Driver.* `scripts/study1_outcome1_null_diag.py --arms planted_read_once` (`90ae8683`), run and composed from `28402b25`. Vanda `1745110` (pilot) and `1746007` (400 pass), composed by `1746008`.
- *Steers.* Nothing directly: the owner's decision of 2026-12-12 changed nothing in the period rule and asked for its power under read-once. Nothing amended.
- *World.* R37's archives and four planted cells, replicates 0–399, regenerated by the joint run's code; the period rule's Test A and Test B read with and without production's read-once pass; the rest of each stored record kept, and read by the joint run's own classifier.
- *Production code.* `gcpsig.supervised.period_rule.read_once`, as R40. The period statistic is still the harness's stand-in, as in R37.
- *Varied.* Whether the read-once pass runs before the period rule's Test A and Test B.
- *Not varied.* Everything R37 holds fixed; Test D's period p's, the period gate and locus, the period's Phase 5 and Test C, and the floors, all read without the pass.
- *Limits the record states.* A synthetic Gaussian archive; read-once in Test A and Test B only; 0 replicates short, so the missing-field fill does not move a figure.
- *Status.* P1–P4 hold. The period rule's share falls in every cell (0.04–0.0925 at 0.05). Outcome 1: unchanged in the window cells (0.5375, 0.2125); 0.70 → 0.6625 at the claim spread and 0.3275 → 0.2475 at ρ* spread.

**R42. Outcome 1's power with the effect at ξ₀ spread over every registered second, the period rule under §5.3's read-once rule.**
- *Record.* `docs/phase6_diagnostics.md` 2026-12-14. Design: Part 10 of `docs/drafts/outcome1_joint_reach_design.md` (`b8fbf5e9`), fixed before any replicate; X5 restated before the pass (Part 10.9, `4d343ba8`) and accepted by the owner before any record of it existed (`5344b709`).
- *Driver.* `scripts/study1_outcome1_xi0.py` with the joint driver's field cell (`0d372d20`), run from `f0564e86`, composed from `72126513` (pin `1f5bc665`). Vanda `1745183` (pilot), Atlas `1057655[0–2]` and `1058184[0–3]` (400 pass), composed by Vanda `1753914`.
- *Steers.* Nothing directly: the second half of the owner's 2026-12-12 decision to measure the period rule's power under read-once. Nothing amended.
- *World.* R37's archives, replicates 0–399, with a field cell: ρ = ξ₀ = 4.26 × 10⁻⁵ at every second of the union of the 465 events' registered windows, once where windows overlap, 0 elsewhere; read-once over the field cell's whole period reading, the period rule's Test A and Test B also read over every tile on the same seeds.
- *Production code.* `gcpsig.supervised.period_rule.read_once`, as R40; `assemble_base_outcome` for Outcome 1. The period statistic, gate and Test C are the harness's stand-ins, as in R37.
- *Varied.* Nothing across arms but read-once in the period rule's Test A and Test B (paired).
- *Not varied.* Everything R37 holds fixed; the floors (the joint run's, without read-once); ξ₀ constant in time.
- *Limits the record states.* A synthetic Gaussian archive; ξ₀ spread evenly, without Bancel's fluctuations about it; floors predate read-once; 794 of 824 records written on Atlas nodes (X1's reported offsets up to 1.1 × 10⁻³ relative, every p equal).
- *Status.* X1–X5 hold. Outcome 1 0.0075 [0.003, 0.022] (S1 "fewer than half"); Phase 4 at 0.01 0.15; Δ "no dependence resolved"; the period rule's Test A whole at 0.05 0.2925 with read-once against 0.3825 over every tile, −0.09 [−0.125, −0.055] (S3 "read-once lowers"). 378 of 400 fail first at the §7.2 verdict.

**R28. §9.4's battery calibration at the tuning set's geometry and the main set's.**
- *Record.* `docs/alternatives_diagnostics.md` 2026-11-21; pilots 2026-11-20.
- *Driver.* `scripts/study1_battery_calibration.py` (`c818bd8`; three tasks re-run at `00b4395`). Vanda, 24 cells at three geometries, 2,000 null and 500 power replicates each.
- *Steers.* Which geometry §9.4 calibrates on, and whether §6.9.1–§6.9.3 are demoted, re-sized or kept (the owner's decisions of 2026-11-20; nothing amended).
- *World.* T at the tuning set's 42 events; S at the main set's 468 planned windows, rosters from the egg-host periods (upper bound, and thinned to 65 eggs a year). Binomial null trials; generator (iii) on one family or scaled by log-population, (ii) in one category, and §6.9.4's two missingness arms.
- *Production code.* §6.9.1–§6.9.4's tests and §7.7's rules. *Its own:* the geometries, the random category thirds, the sizing search, and the fast joint-linear p for §6.9.4.
- *Varied.* Geometry (event count, roster size), the mechanism injected, the bootstrap reading.
- *Not varied.* Real categories, sites and rosters; missingness outside §6.9.4's arms (so §6.9.4's level is unmeasured); a base outcome other than 1; injections of two mechanisms together; the sizing rule.
- *Limits the record states.* §6.9.4's level; the conditioning on a Test A rejection; §6.9.9.
- *Status.* Joint false-positive rate 0 / 0.003 / 0.021, under the 0.10 target. Power: §6.9.2 and §6.9.4 clear 0.80 on the main set; §6.9.1 (0.13–0.42) and §6.9.3 (~0.05) do not; on the tuning set only §6.9.4 runs with power. The decision is the owner's.

**R30. §9.4's follow-up: power over injection size, and §6.9.4's level on a missing-data null.**
- *Record.* `docs/alternatives_diagnostics.md` 2026-11-22; pilots `1601558`–`1601560`.
- *Driver.* `scripts/study1_battery_calibration.py` (`b2e1ef8`; job file `51cc6ce`). Vanda, the gating geometry: 32 curve cells of 300 replicates and 6 nulls of 1,000.
- *Steers.* Whether §6.9.1 and §6.9.3 are demoted or their injections re-sized, and whether the missing-data null enters §9.4's joint rate (the owner's decisions of 2026-11-21; nothing amended).
- *World.* S at the main set's geometry, rosters thinned to 65 eggs a year, as R28.
- *Production code.* As R28, and the engine's level permutation test for a stratum's own Test A. *Its own:* the multiples, the missing-data nulls on events and baselines.
- *Varied.* Injection size (×1 to ×6); missing-data arm and rate.
- *Not varied.* As R28; the sizing rule itself, which the record finds the binding text states two ways.
- *Limits the record states.* As R28; missing data at the archive's own rates.
- *Status.* Every line held. 80% at ×1.40 (Orion), ×1.45 (Mindsong), ×2.10 (PEAR_portable), ×2.16 (category). §6.9.4's level 0.050–0.063; joint rate with it live 0.005–0.086. Sized on the headline statistic instead, Mindsong, Orion and the category pass and PEAR_portable cannot reproduce the headline. The decision is the owner's.

**R31. §9.4's gate under the two amendments of 2026-11-22.**
- *Record.* `docs/alternatives_diagnostics.md` 2026-11-22 (second entry).
- *Driver.* `scripts/study1_battery_calibration.py` (`b2cb1ae`; job file `99262e1`). Vanda: the four re-sized cells on both main geometries, 500 replicates each; the six missing-data nulls taken to 2,000.
- *Steers.* §9.4's verdicts for §6.9.1 and §6.9.3 and its joint false-positive rate, as amended 2026-11-22.
- *World.* As R28 and R30.
- *Production code.* As R28. *Its own:* the headline sizing search, the missing-data nulls.
- *Varied.* Geometry; the missing-data arm and rate.
- *Not varied.* As R30.
- *Limits the record states.* As R28; whether §6.9.4's excess on the outage-0.01 null is real.
- *Status.* Power ≥ 0.994 for every re-sized cell on both geometries; joint rate at most 0.0775 of seven nulls. The carried-over level line for §6.9.4 failed on one null (0.0645, tail 0.002), not explained: not ties, and the design argues for an exact or conservative test. It did not replicate on fresh seeds (R32).

**R32. The replication of §6.9.4's outage excess.**
- *Record.* `docs/alternatives_diagnostics.md` 2026-11-22 (third entry).
- *Driver.* `scripts/study1_battery_calibration.py` (`ffb9d6b`; job file `42dd8e5`). Vanda: the three outage nulls, replicates 2,000 to 3,999.
- *Steers.* Whether R31's excess on the outage null at 0.01 is a §6.9.4 calibration finding (the owner's decision of 2026-11-22; reading fixed beforehand).
- *World.* As R31.
- *Status.* Not replicated: 0.0445 on the fresh 2,000 (tail 0.882), 0.0545 on all 4,000. Nothing changed.

## 5. Entries: registered values and rules, and scope disclosures

**R07. Test B's family-wise p.**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-13; 2026-11-12.
- *Driver.* `scripts/study1_test_b_fwer.py` (`d408b00`). Workstation, 200 replicates.
- *Steers.* Amendment 2026-11-13: single-step maxT on standardised level statistics.
- *World.* S, over the generators and the six-point c grid; the geometry is in the record.
- *Limits the record states.* τ_s = 15, L of 4 and 6, another T, generator (iv); 15 of the 24 generator cells had fewer than 20 clean-Test-A replicates.

**R08. §9's calibration: c, ρ\*, and the floors.**
- *Record.* `docs/phase6_diagnostics.md` 2026-08-24, the authoritative provisional set; 2026-07-10 for the first run at the corrected anchor.
- *Driver.* `scripts/study1_event_set_calibration.py`; the engine. Atlas.
- *Steers.* c = 0.5; ρ\* = 4.11×10⁻⁴; the effect floor 2.59×10⁻⁴, the median set-level MMD² at ρ\*; the AUC and Phase-5 floors. Every zone, the gate's floor and every later run in World S read these (S10).
- *World.* S exactly. Generator (ii) on the 11-point bracket grid; the Type-I arm is binomial against binomial; 2,000 replicates at the selection.
- *Varied.* ρ over the grid; c over six values.
- *Not varied.* Everything else in S. The feature weighting and the floor are tuned to generator (ii) at N = 30.
- *Limits the record states.* c = 0.5's Type-I is 0.0500, on the gate's boundary by construction.
- *Status.* Provisional. Re-run at lock at the exact event count.

**R09. §5.1's feature: sub-paths of 3 s, restarted at the origin.**
- *Record.* `docs/phase6_diagnostics.md` 2026-07-10 (its sub-records of 2026-07-11, 07-12/13 and 07-16); 2026-08-19.
- *Driver.* `scripts/study1_subpath_signature_exploration.py`. B = 2,000, 50 replicates a cell, at World S's size.
- *Steers.* Amendments 2026-07-11 and 2026-08-19; §7.8-A5 and A6.
- *World.* S.
- *Varied.* τ_s, c, ρ.
- *Not varied.* S2. The whole-window feature had power at the level α at the corrected anchor; the sub-path scale was chosen for power against generator (ii).

**R10. §5.1's rule for a second no egg reports.**
- *Record.* `docs/phase3_diagnostics.md` 2026-11-11.
- *Driver.* `scripts/study1_empty_second_feature.py`. Workstation.
- *Steers.* Amendment 2026-11-11 (fourth entry).
- *World.* T: 40 event and 80 baseline windows, 20 eggs, T = 900 s, B = 200, 400 replicates, nothing planted. An arm removes 8% of a window's data from one side: single cells, one block of seconds, or scattered seconds.
- *Production code.* `run_test_a_on_features` and both feature constructions.
- *Varied.* S8, and S6 by the imbalance.
- *Limits the record states.* "How often the archive holds an empty second, and in what shape. The archive is unread."

**R11. §6.4 read as p-value bands.**
- *Record.* `docs/phase3_diagnostics.md` 2026-10-07.
- *Driver.* `scripts/study1_test_d_band_reading.py`. Workstation, 16 s.
- *Steers.* Amendment 2026-10-07 (third entry).
- *World.* Not S: a Gaussian quadratic-form approximation of the null from 1,200 windows; the perturbations "modelled by the 900/T′ rescaling, not run"; the effects one recorded run's 400 replicates at ρ_w.
- *Status.* It compared two readings of "the same decision zone". How often either holds under an effect was first measured in R01, which ran the perturbed windows. The band criterion it steered was replaced by amendment 2026-11-18.

**R12. §7.6's level locus.**
- *Record.* `docs/phase6_diagnostics.md` 2026-09-18, 2026-09-18 (second entry), 2026-09-19, 2026-10-06.
- *Driver.* `scripts/study1_level_locus_verification.py`, `scripts/study1_level_locus_persistence_verification.py`, `scripts/study1_lag_structure_verification.py`. Atlas, at World S's size; plans fixed in `docs/preregistration_design_notes.md` beforehand.
- *Steers.* The §7.6 rule (amendments 2026-09-18, 2026-09-19, 2026-10-06).
- *World.* S, with directional, sign-mixed and persistent effects beside generator (ii).
- *Limits the records state.* "A synthetic-injection verification of a decision rule, not evidence about the archive"; rates at one operating point; the weakest cells rest on one and two events.

**R13. §6.8.4's XOR ablation.**
- *Record.* `docs/phase6_diagnostics.md` 2026-10-01 and 2026-10-01 (second entry).
- *Driver.* `scripts/study1_xor_edge.py`; `scripts/study1_xor_verdict.py` (`bb28a2a`). Atlas.
- *Steers.* Amendment 2026-10-01: the registered magnitudes, a bias offset of 2.323×10⁻⁴ and an AR coefficient of 7.433×10⁻².
- *World.* T at the size §6.8.4 registers: N = 30, 20 against 20 windows, T = 900 s, B = 10,000, 400 simulations a substrate.
- *Limits the record states.* "The check validates the level bookkeeping, not an effect."

**R14. The tree under no effect.**
- *Record.* `docs/phase6_diagnostics.md` 2026-10-10; 2026-11-06 for Outcomes 2 and 11.
- *Driver.* `scripts/study1_protocol_null_rate.py` (`11df6a8`). 1,920 replicates.
- *Steers.* Amendment 2026-11-10 (sixth entry): "Phase 5 rejects" is its clean-rejection zone. Amendment 2026-11-06: Outcomes 2 and 11 as written.
- *World.* S, no effect only; Phase 4's rate from World P's stationary arm, combined as independent.
- *Not run.* Test D, the gate, the locus and the battery; Test C's p emulated (S14).
- *Limits the record states.* "No era, roster or weekday structure."

**R15. The replication set.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-14.
- *Driver.* `scripts/study1_replication_power.py` (`218adb7`).
- *Steers.* Amendment 2026-11-15: the set is removed and 2015 joins the main set.
- *World.* S at 17 events against 170 baselines. Cells at N = 10 and 65, at 2 and 4 times their own ρ_w, Test A only.
- *Limits the record states.* Test D not simulated; the real 2015's egg count, missing data and baseline pool unknown; generator (ii) uniform in the window only.

**R16. §6.6's test.**
- *Record.* `docs/phase4_diagnostics.md` 2026-09-19, 2026-09-20, 2026-10-08, 2026-10-09.
- *Driver.* `scripts/study1_phase4_power_gcp_scale.py`, `scripts/study1_phase4_knn_aggregate.py`, `scripts/study1_phase4_combined_design.py` (`6f1a0da`), `scripts/study1_phase4_maxt.py`. Atlas.
- *Steers.* Amendment 2026-09-25 (fifth entry), which replaced the top-500 count; amendment 2026-10-10, the min-p of the `full` and `central` rules under whole-week shifts.
- *World.* P.
- *Varied.* P2's structure models; where in an event the effect sits (twelve cells); day shifts against week shifts as the null.
- *Limits the records state.* "The real archive's structure is unknown. Both Type-I models are stress levels, not estimates"; the weekday profiles are unmeasured on the re-registered calendar.

**R17. §6.8.5's control.**
- *Record.* `docs/phase4_diagnostics.md` 2026-10-16; 2026-10-21 (second entry).
- *Driver.* `scripts/study1_phase4_control_run.py` (records at `95acd4d`; the fresh streams fixed in `14e3bac`). Atlas.
- *Steers.* The control's recorded verdict, which keeps Outcomes 1, 4, 5 and 13 confirmatory (§10).
- *World.* P: score-level arms of 9,900 replicates and 7,000 kNN archive fields, on the calendar registered before 2026-11-15.
- *Limits the records state.* "Anything about the real archive"; an effect concentrated away from the window's centre.
- *Status.* Passed. A re-run on the 465-event calendar is owed before lock (amendment 2026-11-15).

**R18. Generator (ii)'s Gaussian marginal.**
- *Record.* `docs/phase6_diagnostics.md` 2026-09-28; `docs/phase4_diagnostics.md` 2026-09-27.
- *Driver.* `scripts/study1_splice_visibility.py` (clone at `965a374`): production `run_bracket_curve` at ρ = 10⁻⁹, 1,000 replicates at each of two c.
- *Steers.* §9 keeps the Gaussian form (S11); Phase 4's recall plant takes the integer form (P5).
- *World.* S.
- *Limits the record states.* Why the scan sees what Test A does not; generator (v), also Gaussian, was not run.

**R19. The Outcome-8 control.**
- *Record.* `docs/phase6_diagnostics.md` 2026-07-10 (its sub-record of 2026-07-18).
- *Driver.* The engine's `run_outcome8_verdict_discrimination` (`5692409`); 100 replicates a point.
- *Steers.* Amendment 2026-07-19: the clean Outcome-8 window is absent under the locked thresholds, reported as a finding.
- *World.* S, with generator (v) in place of (ii).

**R20. An effect carried by a minority of events.**
- *Record.* `docs/phase6_diagnostics.md` 2026-07-29.
- *Driver.* `scripts/study1_window_heterogeneity.py`.
- *Steers.* §7.8-A7.
- *World.* T: 40 windows of 60 s, 12 eggs, B = 200.
- *Varied.* S5.
- *Not run.* World S's size; Test D; the gate.

**R21. Burst shapes.**
- *Record.* `docs/phase6_diagnostics.md` 2026-11-10; pilot, 2026-11-08.
- *Driver.* `scripts/study1_burst_power.py` (`81c72d4`). Atlas, five arms on the 11-point grid, 800 replicates a point.
- *Steers.* Amendment 2026-11-10: §6.8.7's disclosure states the result.
- *World.* S.
- *Varied.* S4 within the window, and a fluctuating correlation.
- *Limits the record states.* Several bursts a window, or a window that misses its burst; the RBF kernel, Test B, Phase 4; another N or T. "ρ\*, c, the threshold and every gate stay as measured on generator (ii)."

**R22. Exchangeability across eras.**
- *Record.* `docs/phase6_diagnostics.md` 2026-07-10 (its sub-record of 2026-07-18); 2026-10-01 (third entry) and (fourth entry).
- *Driver.* `scripts/study1_era_uniformity_validation.py`; `gcpsig.controls.runners.era_uniformity`.
- *Steers.* §7.8-D2: the era-augmented match is the mechanical response if the committed check fails.
- *World.* A harness of its own windows. A planted era imbalance raised the pooled Type-I to 0.41, and the era-augmented match brought it to 0.04.
- *Limits the record states.* "The drift model is marginal variance scaling only"; "nothing here measures the archive's actual era structure"; the real-path run is at a tiny geometry and one seed.

## 6. What has been moved, and what never has

"At size" means at World S's or World P's production size. The last column is the runs behind the decisions on Test D, the gate and the grid (R01–R05, R23, R25, R26).

| Assumption | Moved anywhere | At size | Through Test D, the gate or the tree |
|---|---|---|---|
| S1 ideal devices | R13, R22 | no | no |
| S2 the effect's mechanism | R12, R13, R19, R21 | yes | no |
| S3 its size | R01–R04, R08, R15, R21 | yes | yes |
| S4 where it sits in time | R01–R04, R21 | yes | yes |
| S5 every event alike | R20, R23 | yes | yes |
| S6 exchangeable baselines | R10, R22, R23, R37 | by missing seconds; and positioned in one archive (R37) | by missing seconds; and positioned in one archive (R37) |
| S7 thirty eggs, one roster | R15, R23, R25 | the count; never the roster | the count; never the roster |
| S8 complete data | R10, R23 | yes, in the events only | yes, in the events only |
| S9 geometry | R04, R09, R15 | yes | no |
| S10 c and the floors | R08 (c only) | yes | no |
| S11 Gaussian events | R18, R37 | yes | yes (R37) |
| S12 the calibration engine's path | one draw | — | no |
| S13 Phase 4 not run | R37 | yes | yes (R37) |
| S14 Test C's pooled null | R06 (second tier) | yes, on 100 effect replicates | no |
| S15 the gate's inputs | R05, R23, R25, R26 | partly | partly: carriers in one egg and one year, at three egg counts, and the validation's two arms |

**Never moved by any run.**

- A roster that changes within a set, or differs between an event and its baselines. R23 moved the count, the same in every window of a set.
- Missing data in the baselines, in both arms, in blocks, or in some eggs only, through Test D, the gate or the tree. R23 drew single seconds no egg reports, in the events only, at one dose.
- Events that differ in size at random, or by anything but which events carry the whole effect.
- Two of these assumptions moved together.
- Devices that depart from the ideal, as a property of baselines at production size.
- A baseline set drawn from other years than its events, in those runs.
- The floors. Every zone and the gate read 2.587×10⁻⁴, and no run has asked what a floor ten percent higher or lower does to an outcome.
- An effect present in the baselines.
- The archive run's own Test A path over a full run of replicates.

**Candidate stress runs for the open decisions.** These are candidates, not plans, and none is owed by a registered text. R23 ran the first four on 2026-11-18, the third in one of R10's shapes. The fifth has not been run.

1. Test D's two readings and the gate at N = 10 and N = 65, each at its own ρ_w.
2. The same with the effect in half and in a quarter of the events, at the same total.
3. The same with data missing from one side, in the shapes of R10.
4. The gate with a single-egg and a single-year carrier at sizes near the floor, beside a uniform effect at ρ_w.
5. The gate and the zones with the floor moved by a tenth either way.

## 7. Where a simulated world, or a reading of one, has been wrong

Each was found by a later measurement, and each is on the record cited.

- **The effect was 123 times the claimed size.** The first anchor, ρ = 0.067, read a per-event Z as a per-second correlation (§6.8.7's retired anchor; amendment 2026-07-10).
- **The registered feature had no power at the corrected size.** The whole-window signature rejected at the level α across the bracket (`docs/phase6_diagnostics.md` 2026-07-10), which led to R09.
- **A gate was deciding a hyperparameter on Monte Carlo noise.** At 200 replicates the Type-I arm excluded the highest-power c (2026-08-24).
- **The scan could see the simulated effect's values, not its correlation.** A Gaussian plant with no correlation scored apart from integer windows (`docs/phase4_diagnostics.md` 2026-09-27; R18).
- **A sliver chosen on the statistic collapsed a uniform effect** (`docs/phase6_diagnostics.md` 2026-10-30; R05).
- **Test C's interval covered 0.5 on 83.5% of no-effect replicates,** not 95% (`docs/phase6_diagnostics.md` 2026-11-09; R06).
- **An outage in one arm read as an effect.** A no-effect Test A rejected in 400 of 400 replicates until the feature left such seconds out (R10).
- **The linear headline was read as holding its level with scattered seconds missing from one arm.** At 40 windows against 80 it read 0.058 against a reference of 0.062 (R10), and §4.5 quotes that. At 450 against 4,500 a no-effect Test A rejects in 0.069 of 2,000 replicates and reads p above 0.95 in 0.167 (R23).
- **A reading was chosen without running what it reads.** R11 modelled Test D's perturbed windows. R01 ran them and found no rejection of the claimed effect robust under the band rule.

## 8. Not in this register

- **Study 2.** Its simulations rest on a different protocol (`docs/proposal_study2.tex`) and other generators. They have a register of their own, `docs/study2_simulation_assumptions_register.md` (compiled 2026-11-18). None is entered here.
- **Study 1 records that bear on an assumption and have no entry yet.** Phase 5's summaries against the egg count and the coverage (`docs/phase5_diagnostics.md` 2026-09-08, first, second and fourth entries: S7, S8); the generators (iii) and (iv) of the Phase-5 battery (`docs/phase6_diagnostics.md` 2026-09-27 (third entry), 2026-09-28 (second entry): S2); §4.5's coverage measurements (`docs/phase2_diagnostics.md`: S8). The tolerance of §4.5's sixth criterion at production size has an entry since 2026-11-18 (R24).
- **Build notes, cost and sizing pilots, mutation campaigns and numerical-stability records.** They steer no protocol decision.

## 9. Keeping it current

Proposed practice, not a registered rule.

- A simulation that steers a decision gets an entry here in the commit that records its result, in the form of sections 4 and 5.
- A run that moves an assumption of section 3 for the first time updates that row and section 6.
- A report of a simulated result names its world and the assumptions it did not move.
- The register is not machine-checked. Its references were checked by script when it was compiled: every dated entry it cites resolves to a heading, every driver exists, and every commit is in the history.
