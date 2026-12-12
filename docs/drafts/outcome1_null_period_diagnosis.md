# The period rule's null excess in the joint Outcome-1 run: a diagnosis (draft, 2026-12-11)

**Status.** Design, fixed before any replicate. The owner chose this diagnosis on 2026-12-11, with
its companion simulation, from the options taken to them the same day. It is a **dated
measurement**. It moves no cut, floor, rule, construction or protocol text. A change it prompts is a
separate dated amendment, argued after the mechanism is diagnosed, and the owner decides it.

## 1. What it diagnoses

The joint Outcome-1 run's 400 pass (`docs/drafts/outcome1_joint_reach_design.md`; Vanda 1727944,
composed by 1738399, `result.json` sha256 `2830bfa4…`, seed 2026120741) read the period rule in its
null cell. That cell was the first time the rule was read with shadows that events share and with
events that overlap (design note, Part 1.3):

- 16,535,113 of the 104,557,500 shadow tile-seconds (19% of the 86.3 M-second union) are covered by
  two or more events' shadow schedules;
- 1,347,120 of the 19,609,445 registered seconds (6.9%) belong to two or more events.

The rule's Test A rejected in 37 of 400 null replicates at 0.05 (0.0925, Wilson 95% [0.068,
0.125]). Its p's were not uniform (KS p = 0.0008). Test B rejected in 41 of 400 (0.1025) and the
pair reading in 39 of 400 (0.0975). The central rule, read on the same archives, rejected in 17 of
400 (0.0425), with uniform p's (KS p = 0.34). The design note's R7 records the figure as a by-product,
read neither as §6.8.5 nor as a calibration of the period rule. This diagnosis asks where it comes
from.

**The hypothesis (from the estimator's form; untested).** `study1_period_rule.block_statistics`
is a weighted unbiased MMD². It removes each tile's own squared norm once, which is correct only
when every tile is distinct. A tile that two blocks share, or two tiles that share seconds, sit on
the same side in the observed labelling: both shadows, or both events. A permutation of the block
null splits them some of the time. The observed statistic is then biased upward against its
permutation null, so the test rejects too often. If this is the mechanism, removing the sharing
removes the excess, and each kind of sharing carries a part in proportion to its size.

## 2. Tier B: the four arms at full fidelity

**What a replicate reads.** Replicates 0–399 of the joint run: the same plan (`plan.json`, sha256
`f3c6c023…`), the same archives, the null cell only, the period rule's events only
(`Geometry.period_events`), Test A and Test B only. Test C, Phase 5, Test D, the gate and the locus
are not read. Each arm uses the permutation draws the joint run used (`int_seed(5, ci, 1)` in
`study1_parity_tree.run_set`), so the arms are paired twice over: by archive and by permutation.

**The arms.** X is where events are read, Y where shadows are read. A is the replicate's archive
(`JointSource`, null plant), and F is fresh:

| Arm | Events | Shadows | Sharing left |
|---|---|---|---|
| AA | archive | archive | both kinds: the joint run as it ran |
| AF | archive | fresh | events' overlap only |
| FA | fresh | archive | shadows' sharing only |
| FF | fresh | fresh | none between schedules |

**Fresh.** Schedule (kind, e, j) is read from an archive of its own. That archive is built by the
joint run's own generator (`Archive`: each 300-s block's network z and egg noise by its key, eggs
derived by `egg_trial_sums`, null plant) under a key independent of every key the joint run used.
Each block is read at its true position, with its margins. So a fresh read has the archive's
distribution exactly, and keeps whatever its schedule shares with itself (adjacent blocks'
margins). It shares no second with any other schedule. The tree's own fresh draws (`TreeSource`,
`period.null_seconds`) are **not** used: they draw the binomial null, not this archive's Gaussian
one, and an arm that mixed the two would not be a null.

**Validity checks, read first.** A run that fails one is reported as failed, not read.

- **D1.** Arm AA reproduces the stored record of every replicate: the period rule's p's (`whole`,
  `even`, `odd`, `maxt`) and `test_b_p` exactly, its statistic to a relative 10⁻¹². AA runs on the
  integration branch's `src/`, which carries the batched sub-path signatures (lever 1,
  `docs/optimization_ledger.md`, claimed byte-identical). D1 is therefore also a 400-replicate check
  of that claim through the tree's path. If D1 fails, the cause is diagnosed first: the run is
  repeated on `d93510a1`'s `src/`, and the failure is reported as a finding about lever 1.
- **D2.** Every replicate's record holds all four arms, each with all five p's, the statistics and
  the permutation summaries below.

**R. What is reported, per arm.**

- **R1.** The rejection share at 0.05 and at 0.01 of the period rule's Test A whole, its pair
  reading (`parity.pair` of even and odd), and Test B, each with a 95% Wilson interval. Also the
  KS distance of the whole's p's from uniform, with its p, and their mean.
- **R2.** The paired differences r_AA − r_AF (the shadows' sharing, with events as they are),
  r_AA − r_FA (the events' overlap, with shadows as they are), r_AF − r_FF and r_FA − r_FF, for
  the whole at 0.05. Each has a paired bootstrap 95% interval over replicates (10,000 resamples,
  the seed below).
- **R3.** The mechanism. For each arm, the whole statistic's standardised excess over its own
  permutation null, (observed − mean of the B permuted) / their SD. Reported as its mean over
  replicates with a bootstrap interval. The hypothesis predicts it is positive in AA and near 0 in
  FF.

**S. Statements fixed now** (on the whole at 0.05; r is a rejection share, Δ a paired difference):

- **S1.** "Shared shadows add to the excess" only if r_AA − r_AF's interval lies above 0. "Not
  resolved" otherwise.
- **S2.** "Overlapping events add to the excess" only if r_AA − r_FA's interval lies above 0. "Not
  resolved" otherwise.
- **S3.** "With no seconds shared between schedules the rule holds its level" only if r_FF's
  Wilson interval contains 0.05. "An excess remains with nothing shared, so sharing does not explain
  it all" if the interval lies above 0.05.

Nothing else is stated. Rates at 0.01, the pair reading and Test B are reported beside the
statements without one of their own.

**Replicates and cost.** 400: all of the joint run's, paired with its stored records. Priced from
those records' step times, the four arms cost about 1.04 core-h a replicate at their speed and
about 0.7 with the batched signatures: **≈ 280–420 core-h**, on Vanda's free queue (`auto_free`,
nothing charged). Memory is about 4–5.5 GB a task. A 3-replicate pilot comes first. It checks D1 on
those three replicates and measures each task's time and memory; the 400 pass is packed from it.
The pilot reads no arm's rate.

## 3. Tier A: the companion simulation, without signatures

**What it is for.** The same four arms, at the real sharing geometry, with the signature step
replaced by a model of a tile's feature. It costs a small fraction of tier B, so it can be read
early and, later, can screen candidate fixes at thousands of replicates. It does not replace tier
B, and none of its rates is read as the rule's level.

**The model.** Tiles are placed exactly as the plan places them, events and shadows alike, so
identical tiles are identical and tiles that share seconds share them in proportion. A tile's
feature is built from contributions of the seconds it covers, so two tiles' features are correlated
in proportion to the seconds they share. Those contributions are Gaussian, with the mean and
covariance of real null tile features. The covariance is measured once on null tiles computed
through the production feature path, at the plan's τ, L and N. A reduced form is allowed only
where it keeps what the hypothesis says decides the size of the bias against the null's spread:
each part's trace and effective rank, (tr Σ)² / ‖Σ‖²_F. The builder states the form chosen and
tests it against the measured covariance. The statistic is the tree's own (`period_groups`,
`period_reading`, B = 10,000).

**The arms** are tier B's: a fresh read gives a schedule's seconds contributions of their own.

**Validity check, read first.**

- **A1.** Arm AA's rejection share at 0.05 lies within the stored null cell's Wilson interval,
  [0.068, 0.125]. If it does not, the model does not reproduce the excess: tier A is reported as
  failed and none of its arms is read.

**Reported:** R1–R3 per arm, as in tier B. There are no statements of its own; where tier A and
tier B both read, tier B's figures are the record.

**Replicates and cost.** 1,000 replicates if the pilot prices them within about 50 core-h, and
otherwise as many as fit, but not fewer than 400. The count is set from the pilot's cost alone,
before any arm's rate is read. Free queue.

## 4. Seed, record and what it cannot tell

- **Seed: 2026121141**, fixed in code before any replicate. It keys every fresh archive (tier B),
  every model draw (tier A) and both bootstraps, under tags of their own. It is recorded in every
  record and in each result.
- **The record.** The readings go to `docs/phase6_diagnostics.md` as a dated entry with the seed,
  and in the simulation-assumptions register. The joint run's own 400-pass entry is written first.
- **What it cannot tell.**
  - **Synthetic, not production.** It reads the harness's period rule (the tree's stand-ins) on a
    synthetic Gaussian archive. Production's period reading shares its shadows the same way
    (`shadow_weeks`, Part 1.3 of the design note), but the registered checks of the rule's level
    are §6.8.1 and §6.8.2 on the archive's clone. Those run after registration.
  - **No fix is chosen here.** It names a mechanism. A fix (for example, a permutation that
    moves shared tiles together, or shadows that no two events share) is a separate design,
    measured on its own, and the protocol text is the owner's decision.

## 5. Changes after the pilot (dated)

**2026-12-11: D1's statistic is gated by host. Owner's decision, made after the tier-B pilot and before any of the 400 is read.**

- **What the pilot showed (Vanda 1738649, replicates 0–2).** Arm AA's five p's and `test_b_p` equal the stored records exactly. The statistic misses D1's relative 10⁻¹² in the `whole` and `even` parts: 1.1 × 10⁻⁸ (r0), 3.1 × 10⁻¹⁰ (r1) and 4.5 × 10⁻¹⁰ (r2). Absolute, at most 2.7 × 10⁻¹⁶; the `odd` part agrees to 1.7 × 10⁻¹⁵.
- **The mechanism, diagnosed before the check was changed.**
  - **The machine.** Those three stored records were written on Atlas (cnode-33-43-36); the pilot ran on Vanda's IN nodes.
  - **Why only the even part.** Even-word coordinates have a nonzero null mean, so their MMD² is a small difference of large kernel averages, and a different summation order moves it by about one ulp of the kernel's scale.
  - **The control held.** Replicates 3–5, whose stored records Vanda's IN nodes wrote, reproduced with offset 0 (1738775).
- **Lever 1 is not the cause.** As §2 prescribes for a D1 failure, replicate 0 was repeated on `d93510a1`'s `src/` (1738982): every field is byte-identical to the branch's run, with the same offsets against the Atlas record.
- **The rule now.**
  - All five p's equal the stored record's exactly on every replicate.
  - The statistic is held to a relative 10⁻¹² where the stored record and the diagnosis record were both written on Vanda IN nodes (`host` matching `IN-\d+`).
  - Elsewhere, Atlas's three and CN-159's 99 (a node of unknown CPU type), the statistic's offset is reported per replicate with its host pair, not gated.
  - A missing statistic fails D1 on every host.
  - The tolerance itself is unchanged, and so are D2, R1–R3 and S1–S3.
- **Tier A's A1 (2026-12-11) is not affected and was not revisited.** Arm AA rejected 66 of 1,000 (0.066), below the interval's lower edge of 0.068, so tier A is reported as failed and no arm of it was read (Vanda 1738779, composed 1738854).

## 6. The read-once arm (2026-12-12, fixed before any replicate)

**Why.** Tier B (§2, read in `docs/phase6_diagnostics.md` 2026-12-12) read the joint run's period harness as it ran (the parity tree's `run_set` with `scripts/study1_period_rule.py`'s estimator, pinned `8050923b`). That harness predates §5.3's read-once rule (amendment 2026-12-09, seventh entry; `docs/pre_registration.md` §5.3, item 2, "**A tile is read once**"). This arm asks whether the period rule, as the protocol now defines it, holds its level in this null cell. The owner approved the measurement on 2026-12-12. Like §2 it is a dated measurement: it moves no cut, floor, rule, construction or protocol text, and decides nothing.

**The arm.** **AA_RO**: arm AA (events and shadows both read from the replicate's own archive, exactly as tier B's AA) with production's read-once rule applied to the period rule's positions before the statistic. Arm AA is computed again alongside, from the same archive reads. The replicates are the joint run's 400 (plan `f3c6c023…`, archives at its seed 2026120741), the null cell only, the period rule's Test A and Test B only, paired by replicate with tier B and with the joint run's stored records.

**How read-once is applied.**
- **Production's call, reused.** The pass is `gcpsig.supervised.period_rule.read_once` itself, called as its calendar caller `gcpsig.controls.runners.period_floors.read_once_positions` calls it. For each of the plan's period schedules (`Geometry.period_events`): the event's tile starts by production's `schedule_tile_starts` on its calendar windows; each of its five shadows moved by the plan's week (`moved`); the positions read are those whose every tile lies in the main set (`positions_in_span`). Registry order and time order are `read_once`'s own. It reads the schedules alone, before any trial value.
- **The harness's positions.** The driver refuses an event whose tile starts are not where the plan's absolute geometry reads its tiles, so a position of the pass is the harness's tile, block by block.
- **What the statistic reads.** Each tile's features are computed once, from one archive read. AA sums them all, as `ptree.schedule_stats` does. AA_RO sums each block's kept positions only, in all six schedules. A block is weighed by its kept tiles, as production's `block_sums` counts the tiles it reads. A block the pass empties leaves the rule. AA_RO's permutations are `draw_choices` on the blocks it keeps, under AA's seed (`int_seed(5, ci, 1)`), so the two arms are paired by archive and by tile, not by permutation. Tiles that only partly overlap are kept, as the rule keeps them.
- **The data rules.** Production's other position rules, §4.2's null bar and the sub-path admission, read trial values. On this synthetic archive no trial is missing and every tile passes both, so read-once is the only production rule that takes a position out here.

**The geometry, and why D3's counts are not the registry's.** The joint plan's geometry is the pinned calendar's (`calendar.json`, sha256 `6fac79fc…`), not the pinned registry's.
- The calendar holds 465 events. Its calendar step rejected #66, #81 and #116, whose windows still count as registered time (they are in the occupancy the plan's shadow weeks were admitted against), but which are not events of the plan.
- The registry's count (`docs/phase3_diagnostics.md` 2026-12-09, second entry: 5,359 of 23,317 positions, 52 blocks emptied) reads #66's and #81's blocks too. Both are among its 52 emptied blocks, so all of their 82 positions are among its 5,359.
- #223 has fewer than five admissible weeks in both and leaves the rule in both. Every day is held in both.
- So on the plan: **464 blocks and 23,235 positions, all in the main set; 5,277 taken out (5,359 − 82); 17,958 kept in 414 blocks; 50 blocks emptied (the 52 less #66 and #81).** The same figures are on record for the calendar, from `period_floors.read_once_tiles` (`docs/phase3_diagnostics.md` 2026-12-09, third entry, "§9.2's floors' calendar": 414 events and 17,958 tiles after the rule, 464 and 23,235 before, 50 left as `tiles_read_once`).
- **Checked before the pilot**, on the workstation, reading the joint plan (`plan.json`, digest `f3c6c023…`) and the pinned calendar only. The pass on the plan's schedules gives exactly these counts. Its kept masks are identical, block by block, to `period_floors.read_once_positions` on the pinned calendar with its rejected windows. The plan's shadow weeks are production's `shadow_weeks` on the calendar's occupancy. Beside the gated counts: 1,324 positions go for a shared event tile and 3,953 for shadow tiles only; 4 were read first by two blocks and 274 by an earlier position of their own block; 44 pairs of blocks keep partly overlapping tiles, 3,705 tile pairs sharing 1,667,473 seconds. The kept masks' sha256, as the driver digests them, is `cf81bb65…`.

**Validity checks, read first.** A run that fails one is reported as failed, not read.
- **D1**, as tier B's (§2, with §5's rule), unchanged: arm AA reproduces the joint run's stored record of every replicate, every p and `test_b_p` exactly, the statistic to a relative 10⁻¹² where both records were written on Vanda IN nodes and reported elsewhere.
- **D2**, as tier B's, for the arms this run writes: every replicate's record holds AA and AA_RO, each with its five p's, the pair, the statistics and the permutation summary.
- **D3 (new).** The read-once pass on the joint plan's schedules is production's. At compose the pass is made again by the same call on the plan. Its counts must equal those above: 464 blocks, 23,235 positions, 23,235 in the set, 5,277 taken out, 17,958 kept, 414 blocks kept, 50 emptied. Every record must name that same pass: its counts, its kept masks' sha256 and its emptied blocks. The other counts are recorded, not gated.

**What is reported, per arm (AA and AA_RO).**
- **R1** as tier B's: the rejection share of Test A's whole, its pair reading and Test B, at 0.05 and at 0.01, each with a 95% Wilson interval; the KS distance of the whole's p's from uniform, with its p, and their mean.
- **The paired difference** r_AA − r_AA_RO of the whole at 0.05, with a paired bootstrap 95% interval over replicates (10,000 resamples).
- **R3**, the whole statistic's standardised excess over its own permutation null, for AA_RO, with AA's beside it: the mean over replicates with a bootstrap interval, on the same resamples.
- **The read-once counts**, as D3 records them.
- **Seed:** 2026121141, the bootstrap under a tag of its own, `SeedSequence([2026121141, 24])`, clear of tier B's 21–23 and tier A's 41001–41005.

**The statement.**
- **S4.** 'With the read-once rule the period rule holds its level' only if r_AA_RO's Wilson interval (whole, 0.05) contains 0.05. 'An excess remains under read-once' if it lies above 0.05.

Nothing else is stated.

**Choices left to the build, stated.** As in tier B: a rejection at a level is p < level; R3's SD is the B draws' sample SD; one bootstrap draw serves the difference and both R3 means. S4 states nothing if r_AA_RO's interval lies wholly below 0.05, since no wording is fixed for it.

**Replicates and cost.** 400. A 3-replicate pilot comes first (replicates 0–2, `auto_free`). It checks D1, D2 and D3 and measures each task's time and memory; it reads no arm's rate. Priced from tier B's records, a replicate costs the archive reads (about 200 s for events and 1,000 s for shadows), two tests of about 5 s and the pass (about 30 s on the workstation): about 1,250 s, so about 140 core-h for 400. The 400 pass is submitted only if the pilot prices it at no more than 400 core-h.

**What it cannot tell.**
- **Synthetic, not production.** It reads the harness's period rule, the tree's estimator, on a synthetic Gaussian archive, with production's read-once pass in front of it. The registered checks of the rule's level are §6.8.1 and §6.8.2 on the archive's clone, after registration.
- **The partial overlaps.** The rule keeps them, and so does this arm, reading their shared seconds from the archive as they are. It does not separate their part of any excess that remains.
- **No fix is chosen here.**
