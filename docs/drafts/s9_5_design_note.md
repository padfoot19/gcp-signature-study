# §9.5 design note

§9.5 requires this note "before any replicate". The pilot's replicates are the first ones, so the note has to be committed whole before the pilot is submitted.

It fixes the planted mechanism, its placement and the replicate counts. It is based on agent 8's draft, with the owner's decisions of 2026-12-06 written in (design notes 2026-12-06: the forks, fourth entry, item 7; the pilot's redraw and the engines, fifth entry, item 3; six of the questions, sixth entry, item 2) and the prices measured on Vanda. The design half also stands as the module docstring of the driver, `scripts/study1_e_calibration.py`. The harness is `src/gcpsig/controls/runners/e_calibration.py`. Both were built on branch `s1-e-calibration`, and no §9.5 replicate has run.

*Edited 2026-12-07 (branch `s1-sizing-sum`), after the note's commit `f4801d6a`:* §6, §10 and §13 (Q12) now record the real run's sizing on the sum engine as built. The decided price table takes it, and the measurement that extends its evidence is described as prepared and not run. §14's count of the real read's records is corrected (about 4.4 million at R = 400, not 15 million), and packing waits on the pilot's compose timing. Nothing about the pilot changed: it was submitted from `f4801d6a` and its sizing scores on production's engine.

**The headline, before the detail.**

- The matcher is no longer the cost. The era check's features are. Every piece has now been measured on Vanda, single-threaded, on synthetic data (`docs/phase6_diagnostics.md` 2026-12-06, second entry); no §9.5 replicate has run.
- On production's engines, §9.5 as recommended (G = 4, R = 400: 8,000 whole checks) would cost about **1.34 million core-hours**, out of reach whatever G is.
- The owner decided on 2026-12-06 that the era check, in §9.5 and in the real check alike, runs on two engine changes (Q9). Both were measured at production scale before being relied on:
  - features at depth 5 without the whole-window echo, which the check does not read: **byte-identical** on 2,035,976 windows, 4.8× cheaper (`docs/optimization_ledger.md` row 25);
  - Test A by sufficient sums, on production's permutation stream, with a guard band that hands near-ties back to production's estimator: **no p changed** in 420 replicates against production, from the merge floor's 2 + 8 to the whole main set's 468 + 4,680, each draw within about six machine epsilons of the terms' scale; 680× cheaper at 468 events (row 26).
- With them §9.5 costs about **51,500 core-hours** at G = 4, R = 400, or about **17,400** at G = 1, R = 100, of which the sizing on production's engine is about 6,060. The owner decided on 2026-12-06 that the real run's sizing moves to the sum engine as well (Q12), which takes it to about 160 and the totals to about **45,600** and **11,500**. The pilot, built before that decision, keeps production's engine for its sizing.
- The pilot runs one redraw (Q8) and costs about **103 core-hours** (§11).

## 1. What §9.5 reads

- **Grid.** E ∈ {1, …, 10}.
- **Rosters.** §9.4's: each egg with a period open on the day in the egg-host locked file, cut by §7.8-D2's rule at each E.
- **Two archives.** A clean one, and one with a planted era imbalance. The plant is sized so that "the headline's pooled Test A Type-I on the synthetic main set is 0.10, twice nominal".
- **Read.** At each E, the check as §7.8-D2 runs it, with the merge rule, 200 replicates per epoch, and both conjuncts unadjusted across epochs. The quantity read is P(adopt) on each archive.
- **Selection.** E = argmax of P(adopt | planted) − P(adopt | clean), with a tie going to the smaller E. It is written to `configs/registered.yaml` at K.
- **Reported.** Both rates at every E, and the real freeze's epoch count after the merge.

## 2. The decided forks, as built

- **(a) Rosters and coverage.** "§9.4's geometry" supplies the rosters and the event times. The baselines are matched by §4.5 on a synthetic per-second coverage index.
  - **Events.** The 468 parsed main-set events at their §5.3 headline windows (T = 900 s), from the pinned registry (`era_freeze.main_set_plan`).
  - **Thinning.** It is §9.4's own draw, drawn once:
    - an event's roster is every egg with an egg-host period open at its start;
    - `study1_battery_calibration.thin_rosters` keeps at most 65 eggs a year, at §9.4's lock-in thinning seed (`study1_battery_lockin.lock_seed("central") + 7`, which is the central plan's seed + 7);
    - a year keeps the eggs on its events' thinned rosters.
  - **Coverage.** Each kept egg reports every second its period is open in that year, and no day is missing (`e_calibration.coverage_of`).
  - **What reads it.** The cut reads each day's roster, meaning the eggs reporting on it (`Coverage.header_rosters`). §4.5's matcher reads the per-second index of the same coverage (`Coverage.index`).
  - **Unsynchronised eggs.** §4.2's seven unsynchronised eggs are dropped from both, as the real header rosters (`header_roster.day_roster`) and the real index drop them. §9.4's thinning draws before that removal, as §9.4's harness does.
  - **The central-plan check.** A real run also reads §9.4's lock-in central plan (`--central-plan`). It refuses unless that plan was built at the lock-in seed and its `main_thinned` events have this plan's start times and thinned rosters.
- **(b) The plant.** A smooth calendar drift in per-egg trial variance, linear over the main set:
  - s(t) = 1 + a·(t − t0)/(t1 − t0), with t0 = 2000-01-01T00:00Z and t1 = 2016-01-01T00:00Z (the second after the main set's last day);
  - it is aligned with no E's cut.
- **How a trial is drawn.**
  - Each (egg, second) trial is drawn by counter from Philox4x64 under the archive's key, at counter (t // 4, egg, 0, 0), lane t mod 4. A second's trial therefore does not depend on which window reads it, and nothing is drawn for an unread second.
  - The clean trial is Binomial(200, ½) by inverse CDF.
  - The planted trial is 100 + √s(t)·(x − 100) on the same uniform. Its mean is 100 and its variance 50·s(t).
  - At a = 0 the planted archive is the clean archive, value for value.
- **(d) Ties.** "A tie going to the smaller E" is exact equality of the two rates' difference, compared as fractions (`select_epoch_count`).

**A choice made in building (b), kept by the owner** (Q4, answered 2026-12-06). The variance law is `VarianceInflationGenerator(s(t))`'s. Its Gaussian marginal is not taken. The scaled binomial keeps every draw shared between the archives, so they differ by the drift alone. A Gaussian on the same uniform (100 + √(50·s(t))·Φ⁻¹(u)) would differ from the clean binomial even at t0.

## 3. What building it found about the decided geometry

**The roster cut falls on 1 January at every E.** The year-by-year thinning redraws each year's 65 eggs independently, so the daily rosters change wholesale at every New Year. Least disagreement then cuts there.

The cuts below are on the draft egg-host snapshot of 2026-11-20 under the draft mapping, at §9.4's lock-in thinning seed. They read no trial value and no archive file. The years 2000 and 2001 keep 45 and 63 eggs, and every later year keeps 65.

| E | epoch starts (all 1 January) | events per epoch |
|---|---|---|
| 1 | 2000 | 468 |
| 2 | 2000, 2005 | 147, 321 |
| 3 | 2000, 2006, 2013 | 167, 228, 73 |
| 4 | 2000, 2005, 2010, 2013 | 147, 127, 121, 73 |
| 5 | 2000, 2004, 2011, 2014, 2015 | 119, 195, 116, 21, 17 |
| 6 | 2000, 2005, 2010, 2011, 2014, 2015 | 147, 127, 40, 116, 21, 17 |
| 7 | 2000, 2004, 2011, 2012, 2013, 2014, 2015 | 119, 195, 47, 34, 35, 21, 17 |
| 8 | 2000, 2005, 2010, 2011, 2012, 2013, 2014, 2015 | 147, 127, 40, 47, 34, 35, 21, 17 |
| 9 | 2000, 2004, 2009, 2010, 2011, 2012, 2013, 2014, 2015 | 119, 121, 34, 40, 47, 34, 35, 21, 17 |
| 10 | 2000, 2005, 2006, 2009, 2010, 2011, 2012, 2013, 2014, 2015 | 147, 20, 73, 34, 40, 47, 34, 35, 21, 17 |

**What this means.**

- In §9.5's geometry, the epochs are drawn by the thinning's annual redraw, not by any change in the network. The real header rosters will have no such structure.
- The plant is unaffected. It is smooth and linear, so it is still aligned with no cut.
- What changes is which epochs the check tests at each E, and so the epoch sizes the selection compares. The owner kept the thinning as written and the artefact is disclosed with the result (Q2, answered 2026-12-06).

## 4. The event count: 468, not 465

- **§9.5 reads 468.** This is §9.4's geometry ("Every parsed main-set event … 468 on the pinned registry"), and the real era check plans the same 468 (`era_freeze.main_set_plan`).
- **Why the real check also reads 468.** It keeps the three events the registry's Include column rejects, as §4.2 keeps them in Phase 3.
- **What 465 is.** The accepted events of Phase 4's registered calendar (amendment 2026-11-15). Agent 8's draft said the real check plans 465. It does not.

## 5. The egg-host file

- **The pilot** reads the draft:
  - `data/auxiliary/egghosts_raw_2026-11-20/markers.xml` (snapshot sha256 `55518bd2…`);
  - under `configs/device_family_mapping.yaml`, the draft mapping, whose `snapshot_sha256` matches it;
  - built by `egghosts.build_periods`, exactly as §9.4's harness reads them.
- **The real run** must read the locked file, `data/auxiliary/egghosts_locked.csv` (`egghosts.read_locked`). That file does not exist yet; it waits on the owner's review of the mapping.
- **Agreement with §9.4.** §9.4's lock-in builds its central plan from the snapshot and mapping, not from the locked file. The real run's `--central-plan` check therefore refuses if the locked file's rosters are not the ones §9.4 read.

## 6. Sizing the plant

- **The test.** The headline's pooled Test A on the synthetic main set:
  - all 468 events at their registered windows, each against its §4.5 baselines matched on the coverage index (registry order, occupancy, `matching.match_contrast` at τ_s = 3);
  - pooled, linear kernel, L = 5, T = 900 s, the selected c, B = 10,000. The real run uses the sum engine (Q12, the owner's decision of 2026-12-06); the pilot, built before it, uses production's engine (`run_test_a_on_features`);
  - Type-I is the share of p < 0.05, Test A's level, read as the null controls read it.
- **The engine, as built** (2026-12-07, branch `s1-sizing-sum`):
  - `e_calibration.sizing_p` takes the engine by name. `"sum"` runs `linear_sum_permutation_test` on the same φ-weighted features at the headline depth, with the same B and the sizing's permutation seed (stream 9_505). `"production"` runs `run_test_a_on_features` as before. An unknown name is refused before any feature is built, and the sum branch refuses a c as production refuses it.
  - The driver fixes the engine by the run's kind (`SIZING_ENGINE`): a real run and a synthetic stand-in, its dry run, size on the sum engine; the pilot on production's.
  - The plan records it (`sizing_engine`), and so does every sizing record (`engine`). `size` refuses a plan whose engine is not its kind's, a plan written before the field existed among them. `compose` refuses a sizing record scored on another engine than the plan's, and the composed result names the engine (`sizing.engine`).
  - Tests pin, through the driver's `main`, a real run's sizing on the sum engine at B = 10,000 with its seed, a stand-in's at B = 39, and the pilot's on production's, each recorded p equal to production's on the features rebuilt from the records. On four small geometries from the merge floor (2 + 8) to 8 + 80, the sum engine's sizing p equals production's on the same draws.
- **The replicates.** 400.
  - Each draws its own match and its own trials, on streams 9_503 and 9_504.
  - Every magnitude reads the same replicates and the same permutation seeds (9_505), so the steps compare paired counts.
- **The bisection** (`sizing_state`):
  - it reads a_max = 4 first;
  - if Type-I there is below 0.10, it stops and reports the target unreachable in the bracket, and that outcome goes back to the owner (Q6, answered 2026-12-06);
  - otherwise it bisects [0, a_max] for 8 reads in all, a resolution of 4/128 ≈ 0.03;
  - a is the smallest magnitude read with Type-I ≥ 0.10, reported with its Clopper–Pearson interval.
- **Its noise.** SE at 0.10 is about 0.015 for 400 replicates.

## 7. The read

**For each E in the grid, and each placement set g of G:**

1. The cut at E (`era_freeze.cut_main_set`), and each epoch's registered events (`events_by_epoch`).
2. Each group's 200 placements, built by `era_freeze.draw_group_placement`, which now takes an optional `rng`. The real check's default stream is unchanged.
   - Each is §6.8.2's within the group's span, with §4.5 baselines from the whole main set.
   - The Phase-5 draw shares the matcher's stream, and an event with an empty match is drawn again.
   - Stream: (9_501, E, g, first epoch, last epoch, replicate).
   - Then §7.8-D2's merge rule on the baseline floors (`merge_plan`). A merged group's placements are drawn when the rule asks for them, as the real driver does.
3. For each trial redraw d, both archives on the key (9_502, g, d), which is the same at every E. The planted archive uses the sized a.
   - Each replicate is scored as the era check's driver scores it: `epoch_replicate`, then `check_epoch_replicate`, then `epoch_replicate_p` at c and B = 10,000, on the check's own permutation seeds. So it runs on the era check's two engine changes, as the real check does (Q9; §10).
   - Each archive's check is `era_check_verdict` on its p-values.

**What is shared (common random numbers).**

- The placements and their matches are shared by both archives and by every redraw. The plant touches trial values, never coverage, so both archives read the same windows with the same valid cells.
- The trial streams are shared by every E.
- The planted archive is the clean one under the plant.
- So every difference the read takes is paired.

P(adopt | archive, E) is the share of the G × (R/G) checks that adopt.

**How the check is composed.** It is composed as `scripts/study1_era_check.py` composes it: one p per replicate, then the verdict.

- It is not a call to `run_era_check`. That function holds every replicate's features at once, about 11 GB at E = 1, and scores them serially.
- The driver's tests show the verdicts equal `run_era_check`'s on the same replicates.

**Recommended counts.** G = 4 and R = 400 per (E, archive), so 100 redraws per set. The price section shows G hardly moves the cost. G and R are the owner's (Q1, Q7).

## 8. Seeds

- **The real run** draws from `RNG_SEED` on §9.5's streams 9_501 to 9_505. These are unused elsewhere: the era check's own streams are 7_821 and 7_823, and §9.4's lock-in streams are 9_401 and 9_402.
  - Test A's permutations in the read use the era check's own seeds (`era_check_seed` under `RNG_SEED`), as the check registers them.
  - So every check of §9.5, across redraws, archives and every E whose epochs share a label, shares those permutation index streams with each other and with the real check. The data they permute differ. The owner kept these shared seeds (Q5, answered 2026-12-06).
- **The pilot** draws everything from `e_calibration.MEASUREMENT_SEED = 2026120621`, a dated measurement's own seed (amendment 2026-10-08), fixed in code before any replicate.

## 9. c, and the order

- **The real run** reads §9.1's selected c from the event-set verdict (`--event-set-verdict`, `result.selection.selected_c`). The order is:
  1. §9.1;
  2. §9.5's sizing, which is read at that c;
  3. §9.5's read;
  4. K, which writes E.
  §9.5's text says only "alongside §9.1–§9.4". The owner confirmed this order (Q3, answered 2026-12-06).
- **The pilot** runs at c = 0.5, the provisional value (`docs/phase6_diagnostics.md` 2026-08-24; register S10). c does not move a price.

## 10. Price (measured on Vanda)

**Where the numbers come from.** Every piece below was measured on Vanda's free queue, single-threaded (one BLAS thread a process, as the era check's jobs run), on synthetic data only. None is a §9.5 replicate.

- **The matcher.** 1.38 s a window plain and 1.59 s with Phase 5's exact-set preference, at T = 900 (`docs/phase3_diagnostics.md` 2026-12-06). It is assumed equal on the synthetic index, where it has not been run at scale. Agent 8's 50 s figure is superseded.
- **The trial side.** The measurement of the era check's two engine changes (`docs/phase6_diagnostics.md` 2026-12-06, second entry; jobs 1705153 and 1705948; seed 2026120622). It ran §9.5's own trial archive (clean and planted) on a coverage of the main set's span with gaps and outages.
  - **A window's features.** 16.9 ms a window at depth 5 without the echo, against 81.5 ms for production's depth-6 build with the echo (4.8×), over 2,035,976 windows. The synthetic trials alone are 4.5 ms of either. The two builds' arrays were equal on every window (lever ii, below).
  - **Test A, per replicate at B = 10,000** (median wall seconds; events + ten baselines an event):

    | events | sufficient sums | production's engine |
    |---|---|---|
    | 468 (the E = 1 epoch) | 9.8 s | 6,646 s (1.85 h) |
    | 147 | 2.6 s | 724 s |
    | 127 | 2.1 s | 548 s |
    | 121 | 1.9 s | 508 s |
    | 73 | 0.99 s | 206 s |
    | 34 | 0.54 s | 54 s |
    | 17 | 0.29 s | 17 s |
    | 5 | 0.18 s | 2.4 s |
    | 3 | 0.15 s | 1.4 s |
    | 2 (the merge floor) | 0.16 s | 0.8 s |

    Production's engine rebuilds three Grams a permutation, so it grows with the square of the rows. The sum engine grows with the rows.

**One era check, one archive, at E.** About 1.03 M windows: 200 replicates × 468 events × 11.

- Features: 4.8 core-h (production's build: 23.3).
- Test A by sums: 0.54 core-h at E = 1 to 0.42 at E = 10; 4.5 summed over the ten E. On production's engine it would be 369 at E = 1, 74 at E = 10 and 1,432 summed.

**§9.5 at the recommended counts** (8,000 checks at G = 4, R = 400 per (E, archive)), in core-hours:

| piece | production's engines | the era check's engines (decided) |
|---|---|---|
| matching (77 per E and set; 10 E × G) | 3,090 (G = 4) / 770 (G = 1) | same |
| check features (2 archives × R × 10 E) | ~186,600 | ~38,700 |
| check Test A (2 archives × R, summed over E) | ~1,145,600 | ~3,600 |
| sizing (72 of matching; 400 replicates × 8 reads of the headline's pooled Test A) | ~6,350 | ~160 (the sum engine, Q12; ~6,060 on production's Test A with depth-5 features) |
| **total, G = 4, R = 400** | **~1.34 M** | **~45,600** (~51,500 with the sizing on production's Test A) |

The decided column at the other counts, with the sizing on the sum engine (in brackets, on production's Test A, as this table read before Q12):

| | R = 400 | R = 100 |
|---|---|---|
| G = 4 | ~45,600 (~51,500) | ~13,800 (~19,700) |
| G = 1 | ~43,300 (~49,200) | ~11,500 (~17,400) |

**Reading the tables.**

- **The features are now the cost.** At R = 400 they are about five sixths of the total, and the matcher and the checks' Test A together about a seventh. (With the sizing on production's Test A, before Q12: about three quarters, and under a seventh.)
- **G barely moves the total.** It moves only the matching, 2,300 core-hours between G = 1 and G = 4.
- **R moves it almost in proportion,** except the sizing, which does not depend on R.
- **The sizing moves to the sum engine for the real run** (Q12, the owner's decision of 2026-12-06). On production's engine it is the headline's pooled Test A at 468 + 4,680 rows, 6,646 s a replicate on Vanda, about 6,060 core-hours, a third of the total at G = 1, R = 100. On the sum engine it is about 160 (9.8 s a replicate). Headline Test A itself, on the archive, stays on production's engine. The pilot keeps production's engine for its sizing, so its sizing price is the old path's. Built 2026-12-07 (§6, "The engine, as built"); the decided tables above take it.
- **The real check, once.** One run at the selected E: 4.8 core-h of features, 0.42 to 0.54 of Test A and 77 of matching.
- **Batching iisignature's calls.** About 300 sub-path calls a window, dominated by per-call overhead, so batching could lower the largest piece. It is unmeasured.
- **The alternative of an amendment** fixing E by rule (Q1) costs nothing to run.

### The two levers, as measured

Both are the owner's decision (design notes 2026-12-06, fifth entry, item 3), applied to the era check in §9.5 and in the real check alike. Headline Test A, Test B and every other caller keep production's engine. Each was measured at production scale before §9.5 relies on it (`docs/phase6_diagnostics.md` 2026-12-06, second entry).

- **(ii) Depth-5 features without the echo** (`contrast_feature_matrices`, called by `era_freeze.epoch_replicate`). Claimed **byte-identical** (`docs/optimization_ledger.md` row 25). On 3,200 event and baseline arrays (2,035,976 windows, 200 replicates × 4 epochs × both archives, a quarter of the windows starting at a gap), production's build and the new were equal bit for bit.
- **(i) Test A by sufficient sums** (`linear_sum_permutation_test`, called by `era_check.epoch_replicate_p`). Claimed **≤ULP, with no p changed** (row 26). The same permutation stream as production. Each draw's statistic comes from the groups' sums. A draw within a guard band of the observed statistic is recomputed by production's own estimator on the permuted rows, so a comparison with the observed statistic is decided as production decides it.
  - **Part B**, Test A's p both ways on the same features at nine geometries from the E = 1 epoch (468 + 4,680) down to the merge floor (2 + 8, 45 labelings), 260 replicates, c ∈ {0.5, 1, 3}: every p identical, every observed statistic bit-equal, and no comparison with the observed statistic flipped. The largest difference in a draw was 1.4e-15 of the terms' scale (about six machine epsilons); the nearest distinct draw to the observed statistic sat at least 8.9e4 times that away.
  - **Part A**, before against after end to end (old features and old engine against new features and new engine) on 160 replicate-epochs, and the new engine on both feature sets on all 1,600: every p identical, and each archive's verdict the same both ways.
  - **Without the guard band** the sum form alone moved 53 of the 90 replicates' p-values, all at three or fewer events, where a redraw of the observed labelling ties it exactly in production and lands a last place off in the sum form. The band handed 8,085 draws back to production's estimator: 8,075 redraws of the observed labelling at three events or fewer, and 10 distinct draws inside the band at 73 and 468 events.

## 11. The pilot

**What it is** (`plan --pilot`, fixed in `PILOT_SHAPE` before any replicate), in line with the owner's answers of 2026-12-06:

- E = 10 alone, chosen because it merges the most and its epochs are the smallest;
- one placement set, **one trial redraw** (Q8), both archives;
- a provisional plant a = 1, doubling the variance by the span's end; the scaled binomial (Q4);
- 4 sizing replicates at the bisection's first two magnitudes, 4 and then 2 if 4 reaches 0.10 (the bracket of Q6, a_max = 4; the pilot reads two of its eight);
- the era check's permutation seeds by the registered construction (Q5), under the pilot's own measurement seed 2026120621;
- §9.4's thinning before the unsynchronised removal (Q11);
- the checks on the era check's engines (Q9), the sizing on production's.

**What each record carries.** Its seed, its commit, and each piece's wall seconds and peak memory:

- `matching` for a placement or a sizing match;
- `features_<archive>` and `test_a_<archive>` for a scored replicate;
- `features` and `test_a` for a sizing p.

**What it gates.** Nothing. It prices the pieces. Its P(adopt) over one check an archive and its sizing Type-I over four replicates are reported, and select nothing.

**The job.** `scripts/hpc/calibration/study1_e_calibration_pilot.pbs`, on `auto_free` (no charge), 72 cores. It is not submitted. Its steps:

- `STEP=place` writes the plan and the placements, with the sizing beside them on 4 cores;
- `STEP=run` scores the checks in one task;
- `STEP=compose` writes `e_calibration.json`.

**Its cost,** from the measurements of §10:

| piece | core-h |
|---|---|
| placements (200 sets × 468 events × (1.38 + 1.59) s) | ~77 |
| checks (one redraw, two archives: features 4.8 + Test A by sums 0.42 each) | ~10.5 |
| sizing (4 matches; 8 pooled Test As on production's engine at 6,646 s, with 88 s of features each) | ~15.7 |
| **total** | **~103 core-h** |

At production's engines and 10 redraws it had been priced at about 2,300 core-hours.

**Read 2026-12-07** (`docs/phase6_diagnostics.md` 2026-12-07): 99.2 core-hours measured. Every piece came within 16% of its price, and matching and features within 9%, so §10's table stands. The four sizing replicates at a = 4 read 0 of 4, which cannot be told from the 0.10 target.

**Walltime.**

- `STEP=place`: the placements are about 1.1 h on 68 cores, but the sizing beside them is about 3.9 h (the matches, then two magnitudes of about 1.9 h one after the other on 4 cores). Submitted at 16 h.
- `STEP=run`: about 10.5 core-h over at most 2,000 replicate units (E = 10's merged epochs × 200, each scoring both archives), about 10 minutes on 72 cores. Submitted at 2 h.
- `STEP=compose`: one core, 2 h.

**Memory.** At most 1.03 GiB a process measured on these pieces; 120 GB is asked of the node.

**The submit lines,** on Vanda, once the note is committed. The PBS header has the full sequence, including the clone and `uv sync`:

```
J=$R/scripts/hpc/calibration/study1_e_calibration_pilot.pbs
P=$(qsub -l walltime=16:00:00 -v STEP=place,REPO=$R,OUTDIR=$OUT,REGISTRY=$REG,SNAPSHOT=$EGG "$J")
Q=$(qsub -W depend=afterok:$P -l walltime=02:00:00 -v STEP=run,TASK=0,TASKS=1,REPO=$R,OUTDIR=$OUT "$J")
qsub -W depend=afterok:$Q -l select=1:ncpus=1:mem=8gb -l walltime=02:00:00 -v STEP=compose,REPO=$R,OUTDIR=$OUT "$J"
```

**Before submitting.** `PRECOMMIT_SHA` in the job pins `c7c07c73`, the last commit that changes `src/` or the driver. If the note's commit changes either, the pin moves to that commit.

## 12. Reported

- **Rates.** Both P(adopt) at every E with Clopper–Pearson intervals, and the paired differences.
- **Spread.** The between-set spread (G > 1).
- **Merges.** Each (E, set)'s merged epoch count.
- **The plant.** The sizing path, the sized a and its Type-I interval.
- **Prices.** Every piece's price.
- **The real freeze.** Its epoch count after the merge is the era check's own output (`study1_era_check.py`'s freeze), reported beside §9.5's.
- **The year-cut artefact (§3),** disclosed: in §9.5's geometry every cut falls on 1 January, an effect of the year-by-year thinning that the real header rosters will not have (Q2).

## 13. Questions for the owner: answered and open

**Answered** (the owner's decision, 2026-12-06):

- **Q2. The year-cut artefact (§3).** *Answered 2026-12-06, the owner's decision (design notes, sixth entry, item 2): keep §9.4's year-by-year thinning as written, and disclose the artefact.* Every synthetic cut falls on 1 January, because the thinning redraws each year's 65 eggs. The alternative, a single thinning over the whole span, is not §9.4's draw and was not taken. The artefact is reported with the result (§12).
- **Q3. The order.** *Answered 2026-12-06, the owner's decision (sixth entry): §9.1 → §9.5 sizing → §9.5 read → K.* It is implied by "Type-I at the selected c"; §9.5's text says "alongside".
- **Q4. The planted marginal.** *Answered 2026-12-06, the owner's decision (sixth entry): the scaled binomial, as built,* with exact pairing between the archives. `VarianceInflationGenerator`'s Gaussian marginal is not taken.
- **Q5. Permutation seeds.** *Answered 2026-12-06, the owner's decision (sixth entry): the era check's registered permutation seeds, shared* across every check of §9.5 and with the real check. The pilot uses the same construction (`era_check_seed`) under its own measurement seed.
- **Q6. The bracket.** *Answered 2026-12-06, the owner's decision (sixth entry): a_max = 4 with 8 reads.* If Type-I at 4 is below 0.10, the target is out of reach in the bracket. That outcome goes back to the owner, and the bracket is not widened by the run.
- **Q8. The pilot's redraws.** *Answered 2026-12-06, the owner's decision (fifth entry, item 3): one redraw.* `PILOT_SHAPE["redraws"] = 1`; its price is in §11.
- **Q9. The engine levers (§10).** *Answered 2026-12-06, the owner's decision (fifth entry, item 3): both levers, applied to the era check in §9.5 and in the real check alike, so §9.5 calibrates the check as it runs. Headline Test A is unchanged.* Each was measured at production scale before it is relied on (§10, "The two levers, as measured").
- **Q11. Thinning before or after the unsynchronised removal.** *Answered 2026-12-06, the owner's decision (sixth entry): §9.4's thinning comes first, as built.*
- **Q12. The sizing's engine.** *Answered 2026-12-06, the owner's decision (design notes, ninth entry): the real run's sizing uses the sum engine,* about 160 core-hours instead of about 6,060. At the sizing's geometry (468 + 4,680) the measurement found every p unchanged in its 20 replicates. Headline Test A on the archive is unchanged. The change is built after the pilot and evidenced before the real run relies on it (`docs/optimization_ledger.md` row 26 extended). The pilot, submitted at the pinned commit, keeps production's engine for its sizing.
  - *Built 2026-12-07 (branch `s1-sizing-sum`), as §6 records:* the engine by the run's kind, a real run and a stand-in on the sum engine and the pilot on production's, written into the plan and every sizing record and refused where they disagree.
  - *The evidence, prepared and not run.* The 20 replicates were Part B's own placements: events uniform over the span, baselines anywhere in it. The extending measurement reads 100 replicates at exactly the sizing's geometry. It uses the driver's own plan on the pinned registry snapshot and the egg-host snapshot (the pilot's inputs), the size step's match on the coverage index, and §9.5's archive at magnitudes on the bisection's path (4, 2, 1, 3, 0.5). c cycles over the locked grid, the values §9.1 can select, and B = 10,000. Each p is read three ways on the same features and seed: the sizing's entry on the sum engine, the engine with its band counted, and production's Test A. Its seed, 2026120634, is its own and fixed in code (`scripts/study1_era_engine_bench.py` part C). The job is `scripts/hpc/bench/study1_sizing_engine_vanda.pbs`: about 210 core-hours on the free queue, 28 cores, about 8.5 h. It is not submitted; when it runs is the owner's decision, since the free queue's two running jobs a user are shared with the pilot. Its result goes in `docs/phase6_diagnostics.md` and extends ledger row 26. Until it is read, the evidence at the sizing's geometry is the 20 replicates.

**Open.** These bear on the real run, not the pilot.

- **Q1. G, or an amendment fixing E by rule.** G moves only the matching, about 2,300 core-hours between G = 1 and G = 4; the checks' features are most of the price (§10).
- **Q7. R = 400 per (E, archive).** With CRN the paired difference's SE is well under 0.035. The checks' price scales with R (§10).
- **Q10. The egg-host locked file** is still unwritten. The real run refuses without it.

## 14. Found and not fixed

- **K's wiring.** *Closed 2026-12-07 (branch `s1-e-to-k`).* This line read: K's `era_check.epoch_count` producer still refuses as not built, and would read `OUT/e_calibration.json`'s `selection.selected` once a real run exists.
  - `compose` now writes `OUT/e_calibration.json` as a lock-in verdict: `ECalibrationResult` under `E_CALIBRATION_ID`, with the plan's construction (`config_echo`), each step's lock state and an import manifest.
  - K's writer reads E from a real run's verdict alone (`registered_writer._epoch_count`). The verdict must be composed by R's code, by the gate's own import tie read against the R that K is composed for. It must also re-derive (`e_calibration.verdict_failures`): its echo is the registered construction, its c is §9.1's selected c, its lock states fall after R and before K, and its sizing, rates and selection are what its own path and checks give.
  - A pilot's or a stand-in's verdict is refused.
  - A verdict whose plant is out of reach in the bracket reads but selects no E. It is refused as *undecided* (`EpochCountUndecidedError`), and no E is picked in its place (Q6).
  - The lock-in gate recognises the verdict. It blocks on a missing verdict, one that does not read, or one that selects no E.
- **The record layout at full scale.** The real read writes one JSON record per entry of `check_units`: (E, set g, redraw d, merged epoch m, replicate r). Each record scores both archives (`_run_one`), and `cmd_run` writes it under `_check_dir(E, g, d, epoch)`, one file a replicate.
  - With R = G × redraws a set (400 at the defaults, 4 × 100), that is the sum over E = 1 … 10 of (merged epochs at E) × 200 × R.
  - That is at most 55 × 200 × 400 ≈ 4.4 million files at R = 400 and ≈ 1.1 million at R = 100, fewer where epochs merge. G does not change it at fixed R.
  - The placements are drawn per set, not per redraw. They and the sizing's records are a small fraction beside the checks.
  - *Corrected 2026-12-07:* this line read "about 15 million". That figure counted each archive separately, though one record holds both, and used E = 10's 2,000 records a check at every E.
  - Packing is not a quota question: Vanda's scratch is shared NFS, with no per-user inode limit visible. The question is resume and compose time over millions of small files on NFS, and that should be measured first. Packing is decided after the pilot's compose timing is read.
  - The pilot writes at most 2,000 check records: E = 10 only, one set, one redraw.
- **The order is not enforced in code.** *Closed 2026-12-07 (branch `s1-e-to-k`).* This line read: the real `plan` does not check the Lock-in order (after R, before K), and the real job, not yet written, must pin R's commit as the era check's job does.
  - A real `plan` and `compose` now exit 3 before their first read unless all of the following hold (`read_lock_state`, `e_calibration.order_failures`):
    - the pre-registration records R;
    - the step's commit contains R;
    - `src/` and the driver are R's;
    - no commit has added `configs/registered.yaml`.
  - Each step records the lock state it was admitted under, and the verdict's reader checks both.
  - The pilot and a stand-in are exempt.
  - The real job is `scripts/hpc/lockin/study1_e_calibration.pbs`, and it is not submitted. It is pinned at R as the era check's job is, and it refuses a clone holding K's file. Until G and R (Q1, Q7) are set in it, it refuses every step. It carries §10's costs, with the sizing at about 160 core-hours on the sum engine.
  - A real plan asking for a bracket other than Q6's (a_max = 4, 8 reads) is refused at plan time.
- **Open, for the owner, found while wiring K (2026-12-07); none of these is decided in code.**
  - **No E discriminates.** §9.5's rule takes the maximum of P(adopt | planted) − P(adopt | clean), a tie to the smaller E. It still selects an E when every difference is zero or negative, for example when no check adopts on either archive, as on the driver tests' six-month set (`tests/controls/runners/test_e_calibration_driver.py`). The verdict records the differences, and the reader takes the rule as written. Whether a non-positive maximum is "no E qualifies", and so goes back to the owner as Q6's outcome does, is not decided.
    - *Decided 2026-12-07 by the owner (amendment 2026-12-07, third entry), built the same day (branch `s1-p5-summaries`):* a largest difference of zero or below selects no E. `select_epoch_count` selects none, the verdict records the cause (`no_selection`), and K's writer and the gate read it as undecided, as Q6's outcome is read.
  - **The sizing's replicate count** (400 a read, §6) is the driver's default. Unlike the bracket, the verdict's reader does not hold it to a value.
    - *Closed 2026-12-07 (branch `s1-p5-summaries`):* the reader holds the echo's count and every read on the sizing path to 400 (`e_calibration.SIZING_REPLICATES`). The real plan still does not refuse another count; compose does. *Later the same day:* the real plan refuses another count too, before it loads the registry.
  - **The egg-host file's hash** (Q10) is echoed and not audited.
    - *Closed 2026-12-07 (same branch):* the reader holds the plan's locked file to the sha256 `configs/auxiliary_manifest.yaml` pins, and refuses with `EggHostsNotLockedError` while the manifest pins none. The real plan does not yet check the file against the manifest; compose does. *Later the same day:* the real plan checks it too, before it loads the registry, with the same error while the manifest pins none.
