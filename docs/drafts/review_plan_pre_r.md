# Pre-R review plan: the verdict path since `c36e23f9`

*Draft, agent 39, 2026-12-07, measured at `d17d4f41`. This is sizing and planning only: no code was reviewed and nothing was fixed. It binds nothing until the owner adopts it.*

## The answer

- **The verdict path since `c36e23f9` is 123 files: 98 in `src/gcpsig/`, 25 in `scripts/`.** An added line executes in each of them when the tests drive the entry points.
- **22,721 added lines execute.** That is the measured floor, and 20,259 of those lines are inside functions.
- **42,409 lines is the plan's scope.** It counts every added line of the functions that run (36,564), plus functions one static call away (637), plus the battery-period harness steps no test drives through `main` (472), plus module-level code (4,736).
- Against everything added since the base, 82,544 lines of `src/` and `scripts/` (the owner's "82,700"), that is **52%**. The owner's restriction halves the review. It does not shrink it to a few rounds.
- **14 rounds.** Thirteen fall between 2,102 and 3,454 lines. One is the outcome composer, `main_set_outcome.py`, a single file of 4,851 lines that is read in two linear passes. The 24 unpinned slots are pinned alongside 9 of the rounds (8 since 2026-12-07: round 8's four battery slots moved to round 9, §6.1).
- **About 31–42 review-days**, roughly six weeks if review is the only work. The tests these rounds name come to 66,281 added lines. If every lens read them as closely as the source, it would be about 73 days.
- **By files, the path is as wide as the import graph's 120–160.** Almost every module the entry points import runs some line added since the base, because the gate, the outcome composer and the phase runners read nearly every producer built since then. By lines it is narrower. Counting every added line of the 123 files, as the import graph's 53k–65k does, gives 63,253. The plan leaves out about 4,000 of those, in functions no verdict reaches, and 16,810 module-level docstrings, comments, imports and blank lines.

## 1. What this sizes

The owner chose to review, before the lock-in commit R, only code that meets both conditions:

- a reported verdict passes through it;
- it was written or changed since 2026-11-10.

The base is `c36e23f9`, the commit of the paused `supervised/` round's third lens. Drivers that only produced dated measurements are reviewed after R. The 24 unpinned verdict slots are pinned before R. This note gives the file list and the line count, and a round plan to cover them.

## 2. How the path was measured

### 2.1 The entry points

| tier | what | files |
|---|---|---|
| **S**, the brief's list | the archive run and its report: `study1_phase1_run`, `_phase3_run`, `_phase4_run`, `_phase5_run`, `_battery_run`, `_supplementaries_run`, `_outcome` | 7 |
| | the lock-in: `study1_lock_k`, `study1_egghosts_lock`; and `gcpsig.registered*`, the K writer and its check: `gcpsig/registered.py` and `controls/runners/registered_writer.py`, every function an entry | 4 |
| | every script a job in `scripts/hpc/lockin/*.pbs` runs: `study1_battery_lockin`, `_directional_cells_trigger`, `_e_calibration`, `_era_check`, `_generator_battery`, `_generator_routing`, `_genuineness_validation_period`, `_period_floors`, `_period_reading`, `_pseudorandom_control`, `_shuffled_event_control` | 11 |
| | the two harnesses the battery lock-in job's `owed` step runs (`study1_battery_lockin.py` l. 520–585), counted only when `main` runs the `size` or `task` step: `study1_battery_calibration`, `study1_period_battery_calibration` | 2 |
| **X**, beyond the brief | verdict producers the gate or the composer reads whose jobs sit in `scripts/hpc/calibration/` and `scripts/hpc/phase4/`: `study1_event_set_calibration`, `_level_share_directional`, `_xor_verdict`, `_phase4_control_run`, `_genuineness_validation`, `_phase4_arms`, `_mask_family_validation` (every step but `design`) | 7 |

Two of the S scripts only record a measurement: `study1_period_reading` and `study1_generator_routing` (§5). The plan's scope (the **core** tier below) drops lines reached only from those two and adds the X producers.

### 2.2 Coverage, scoped to the entry points

Plain coverage counts every line any test runs, which includes the tests' own fixtures and oracles. So a coverage.py plugin (7.13.5, dynamic contexts) labels each line with the entry it ran under:

- A context opens when a frame enters one of the entry points. These are:
  - any function of an S or X script;
  - any function of the two `registered*` modules;
  - a harness's `main` running `size` or `task`;
  - a function an entry script's code names directly, resolved statically. This is tier `DS` (239 functions) and `DX` (52). It catches the tests that drive a phase through its driver function rather than through `main`.
- The context lasts until that frame returns, so lines run under it are lines that entry point reaches.
- Pool workers are handled two ways. Forked workers find the entry on the inherited stack. Spawned workers read the last entry label from an environment variable the parent sets (§10, item 3).
- Each label also carries the test id. Lines are attributed to scripts, with a `DS` label going to the scripts that name its function. That attribution lets the core tier drop lines reached only from the two measurement scripts.

The run was Vanda job `1711087` (`scripts/hpc/gate/vanda_gate.sh --worktree`, 28 cores, 48 GB, walltime raised to 8 h in a scratch copy) at `d17d4f41` with the plugin added, over:

- `tests/controls`, `tests/supervised`, `tests/network`, `tests/alternatives`, `tests/acquisition`, `tests/mmd`, `tests/eventset`, `tests/paths`;
- `tests/test_registered.py`, `tests/test_atomicio.py`, `tests/test_system_path.py`;
- with `-m "not network"`.

Result: **10,697 passed, 15 skipped, 7 xfailed in 3 h 36 min, exit 0**, and 28,807 distinct contexts. An earlier attempt (`1711055`) failed before any test ran: coverage's subprocess patching broke its SQLite data under xdist. It was resubmitted without that patching (§10, item 5).

### 2.3 Added lines

These are the lines `git diff -U0 -M c36e23f9 d17d4f41` adds. A changed line counts once, a deleted line not at all, and renames are followed. Study 2 is excluded.

### 2.4 The static extension

A function that executes is read whole, including the branches no test took. Its added lines are counted, not just its executed ones. To this the plan adds every function that executed code names but that never ran itself. These are the functions **one static call away**: 637 added lines in 20 files.

The call graph is built from the AST of `src/gcpsig/` and `scripts/` (254 modules, 3,699 functions). It resolves names through:

- imports and re-exports;
- nested definitions;
- `self` and `cls`;
- `Class.attr`;
- module attribute chains.

The graph is static and resolves by name. A heuristic that matches a method by a name unique to one class was computed but used in no count. Following callees transitively instead of one hop adds only about 180 lines more (946 against 770, before the harness trim below), so the choice barely moves the total.

Where the one-hop lines are:

- `study1_battery_calibration` 227: its `size` and `task` steps' callees. Other steps' builders were taken out: `build_plan` 73, `build_followup_plan` 46, `build_resize_plan` 14.
- `phase3/gate.py` 53, `period_gate_on_archive`.
- `phase3/reports.py` 50, `signed_shift` and `signed_shift_seed`.
- `study1_mask_family_validation` 45.
- `acquisition/download.py` 42.
- `controls/phase4_arms.py` 30.
- `phase3/period.py` 25.
- `supervised/supplementary.py` 24.
- `study1_battery_lockin` 23.
- `study1_e_calibration` 22.
- `study1_era_check` 20.
- `network/lagged.py` 16.
- `supervised/ledger.py` 14.
- `study1_phase3_run` 13.
- 33 lines in 6 more files.

Separately, `study1_period_battery_calibration`'s `task` and `size` steps are on the path, because the battery lock-in job runs them, but no test runs them through `main` (§4). Their closure was added from `main`'s `size` and `task` branches: 472 lines, including `main` itself.

### 2.5 The unit

**Plan lines** for a file are the sum of:

- every added line of its functions that execute or sit one hop from executed code, plus the harness steps;
- its added module-level code: constants, class fields and decorators.

Module-level docstrings, comments, imports and blank lines are read with the file but not budgeted. They total 16,810 lines across the 123 files.

The comparison figure, 82,544, counts `src/` and `scripts/` only, so the plan is budgeted on the code side as well. Tests are listed per round and counted apart (§9).

## 3. The result

| measure | files | lines | share of 82,544 |
|---|---|---|---|
| everything added since `c36e23f9` in `src/` and `scripts/` | | 82,544 | 100% |
| added lines in the files on the path | 123 | 63,253 | 77% |
| the same, without the module-level docstrings, comments, imports and blank lines, and without functions no verdict reaches | 123 | **42,409** (the plan) | **52%** |
| added lines of functions that run, or one hop away, plus the harness steps | | 37,673 | 46% |
| **added lines that execute** | 123 | **22,721** | 28% |
| of which inside functions | | 20,259 | 25% |

**The brief's list alone** (tier S) puts 122 files on the path, with 22,747 executed added lines. The plan's core tier differs from it in two ways:

- It drops what only `study1_period_reading` and `study1_generator_routing` reach: those two scripts and `controls/runners/generator_routing.py`. The gate still reads part of `period_reading.py`, so that file stays.
- It adds the X producers' files: `study1_genuineness_validation`, `study1_mask_family_validation`, `study1_phase4_arms` and `controls/phase4_control_run.py`. With them come about 960 more executed lines in files already on the path, chiefly `controls/phase4_arms.py` (+433) and `mask_family_validation.py` (+146).

The net is 123 files and 22,721 executed lines.

In plan lines the core tier also drops the dated pilot of §6.8.6's period arm: `study1_genuineness_validation_period`'s `measure-*` steps and the runner's `measurement_task` and `summarise_pilot`. That is 218 lines, a measurement by the owner's decision of 2026-12-03.

**By package:**

| package | files | added in files | executed | plan lines |
|---|---|---|---|---|
| `supervised/` (without `phase3/`) | 14 | 12,134 | 4,300 | 8,966 |
| `controls/runners/` | 25 | 12,876 | 3,686 | 7,954 |
| `scripts/` | 25 | 13,047 | 4,307 | 7,473 |
| `controls/` (without `runners/`) | 10 | 5,493 | 2,074 | 3,946 |
| `alternatives/` | 12 | 5,461 | 2,207 | 3,844 |
| `acquisition/` | 8 | 3,926 | 1,613 | 2,872 |
| `supervised/phase3/` | 8 | 3,527 | 1,670 | 2,600 |
| `network/` | 6 | 3,039 | 1,184 | 2,217 |
| `eventset/` | 7 | 1,451 | 672 | 963 |
| `registered.py`, `config.py` | 2 | 1,263 | 736 | 849 |
| `mmd/`, `paths/`, `audit/`, `anomaly/` | 6 | 1,036 | 272 | 725 |
| **total** | **123** | **63,253** | **22,721** | **42,409** |

The per-file figures (added, executed, plan lines) are in the round lists of §9. Each file appears there once.

## 4. Surprises

1. **The path is wide.** See the answer above. The gate (`aggregator.aggregate_verdicts`), K's writer, the outcome composer and the phase runners read nearly everything built since the base, so restricting to the verdict path removes about half the lines and few files.
2. **The battery-period harness's `task` and `size` steps run at lock-in, but no test runs them through `main`.** The steps are `scripts/study1_period_battery_calibration.py task|size`, the lines the battery lock-in job's `owed` step emits. No test calls `main` with `task` or `size`. Its driver test calls `main` for `count`, and tests `run_task` and `run_sizing` directly. 35 of `main`'s 121 added lines run in any test. The central harness, `study1_battery_calibration.py`, is driven through `main` for both steps.
3. **In eight unpinned slots, a deciding function the registry names is not one the production path calls.** It is named beside a function the path does call. In detail:
   - `phase4-enrichment`: the registry names `run_phase4_anomaly_scan`. Phase 4's run (`controls/phase4_run.py`) calls `compose_phase4_anomaly_scan` and `write_phase4_anomaly_scan_verdict`, and mentions `run_phase4_anomaly_scan` only in docstrings.
   - `phase1-integrity`: no function in `src/` or `scripts/` calls `acquisition/validate.reproduce_stouffer_z`; `reproduction.py`'s docstring mentions it as the earlier comparison. The Phase 1 run reaches `reproduction.reproduce_published_result` and `reproduction_report`.
   - `battery-device-family`, `battery-event-category`: `run_device_family_test` and `run_event_category_test` have no caller in `src/` or `scripts/`. The battery reaches the same tests through `battery_eval` (`family_contrasts`, `category_contrasts`).
   - `battery-population`: `egg_site_effects` has no caller. `battery_eval` reads `site_effects_from_squares`.
   - `zone-test-c`: `compose_label_permutation_p` has no caller. The Phase 3 script calls `compose_label_permutation`.
   - `level-locus`, `lag-reading`: the three region functions and `classify_lag_structure` are called only by the verification runners (`level_locus_verification`, `level_locus_persistence_verification`, `lag_structure_verification`, `level_locus_followup`). The production reading runs `classify_level_locus` and `classify_lag_readout`.

   A ninth slot is different. `outcome8-direction`'s `signed_shift` is called by `run_phase3`, which runs, but on a branch no test takes through an entry point. `window_netvar` is called only from `signed_shift`.

   This is a sizing finding, not a review finding. It says nothing about whether the code is right. It does mean that pinning starts by re-deriving each slot's deciding functions from the production path, as the 2026-11-10 pins had to for `era-check`.

   *Re-pointed 2026-12-07 (round 0, agent 41).* §6.1 traces each of the eight from the entry points of §2.1, and §6's rows now name what production calls.
   - All four of round 8's battery slots move to round 9, where their period reading's tests are (`period_battery.py`). `battery-timing-archive` named no dead function, but it named only the central route: `run_period_timing_test` was missing from it.
   - A test now takes `signed_shift`'s branch through `run_phase3`.
   - Item 2's `task` and `size` steps, and item 4's two `main`s, are now driven by tests.
4. **Two of the X producers' `main` never runs in any test:** `study1_level_share_directional` and `study1_phase4_control_run`. Neither script has an added line since the base. The library code they call is on the path by other routes. The Phase-4 control re-run is owed after the 2015 fold.
5. **The tests are bigger than the code.**
   - The 123 test files that mirror the plan's files add 66,281 lines since the base, against 42,409 plan lines.
   - `test_main_set_outcome.py` alone adds 7,306.
   - The tests that drive the path through an entry context number 142 files and add 76,580 lines.
6. **Pilot code shares functions with the real run.** `study1_e_calibration`'s pilot is a mode inside the same functions the real §9.5 run uses (`--pilot` against `--real`). It cannot be separated by function, so it stays in round 7's count. The §6.8.6 pilot could be separated and was dropped.
7. **Small remainders.**
   - Four entry functions with added lines are neither executed nor named by executed code: `registered_writer._not_built` and `_unbuilt` (7 lines), `study1_battery_lockin._key_dir` and `study1_shuffled_event_control.record_path`.
   - Eight files are on the path only because a module-level line runs at import, or because their one executed function's added lines did not run:
     - `acquisition/__init__.py`, `acquisition/download.py`, `config.py`, `controls/__init__.py`;
     - `eventset/__init__.py`, `network/matrix.py`, `supervised/phase3/__init__.py`;
     - `supervised/combination.py`, whose `zone_of` and `combined_verdict` run but whose added lines do not.

     Together they hold 83 plan lines.

## 5. The lock-in scripts: which are on the path

The owner's rule puts a lock-in script on the path when its output **sets a value in
`configs/registered.yaml`** (read by `gcpsig.controls.runners.registered_writer`) or **gates a
phase** (blocks lock-in or demotes outcomes in `gcpsig.controls.runners.aggregator`, or holds a
phase run). A script whose output does neither only records a measurement.

### On the path

| script | what its output decides | the line that decides it |
|---|---|---|
| `study1_lock_k.py` | writes K (`registered.yaml` and the lock record) and runs the gate on them | its steps 2–4; `registered_writer.compose_registered` (l. 643), `aggregator.aggregate_verdicts` (l. 1129) |
| `study1_egghosts_lock.py` | writes `data/auxiliary/egghosts_locked.csv`, which §6.9.1 and §6.9.2 read | `scripts/study1_battery_run.py` l. 260, `eh.read_locked(args.egghosts)`. Not a registered value and not a gate: on the path as the locked input of two primary battery verdicts |
| `study1_battery_lockin.py`, with `study1_battery_calibration.py` and `study1_period_battery_calibration.py` (`size` and `task`, the lines its `owed` step emits, l. 520–585) and `study1_period_rule.py` (imported) | §9.4's four battery keys in `registered.yaml`; demotes failing battery tests | `registered_writer._battery` (l. 459); `aggregator._battery_test_demotions` (l. 2715) |
| `study1_directional_cells_trigger.py` | Test B's family-wise control in `registered.yaml`; blocks lock-in when missing or failing | `registered_writer._test_b_family_wise` (l. 350); `aggregator._check_blocking_gates` l. 2444 |
| `study1_e_calibration.py` (imports `study1_battery_calibration`, `study1_battery_lockin`, `study1_period_battery_calibration`, `study1_period_rule`, `study1_tree_power`) | §9.5's E (`era_check.epoch_count`); blocks when missing, unreadable or undecided | `registered_writer._epoch_count` (l. 415); `aggregator._check_blocking_gates` l. 2446 |
| `study1_period_floors.py` | §9.2's period floors in `registered.yaml`; blocks | `registered_writer._period_floor` (l. 367); `aggregator._check_blocking_gates` l. 2445 |
| `study1_era_check.py` | holds Phases 3 and 5, the battery and the supplementaries until its verdict reads, and adopts the era-augmented match mechanically when an epoch fails (§7.8-D2, §10) | `gcpsig.controls.era_freeze.admit_era_verdict` (l. 762), called by `study1_phase3_run.py` l. 210, `study1_phase5_run.py` l. 172, `study1_battery_run.py` l. 169, `study1_supplementaries_run.py` l. 162 |
| `study1_generator_battery.py` | generator (iii) demotes Outcomes {1, 4, 6}, and {6} when not monotone; (i) and (iv) only warn | `aggregator._OUTCOMES_DEPENDING_ON` l. 972–973 |
| `study1_genuineness_validation_period.py` | §6.8.6's period arm demotes Outcomes {1, 4, 6, 7, 12} | `aggregator._OUTCOMES_DEPENDING_ON` l. 1000; `_genuineness_period_failure` (l. 2889) |
| `study1_pseudorandom_control.py` | blocks lock-in (§6.8.1's Test-A arm), and its Phase-5 arm demotes the outcomes read through Phase 5 | `aggregator._check_blocking_gates` l. 2364; `_OUTCOMES_DEPENDING_ON` l. 948 |
| `study1_shuffled_event_control.py` | the same, for §6.8.2 | l. 2364; l. 950 |

### Measurement only

| script | why | the line |
|---|---|---|
| `study1_period_reading.py` | §6.8.7's period reading is reported and gates nothing; a missing or failing verdict only warns. Warning-only by the owner's decision of 2026-12-03 | `aggregator._warning_entries_for_period_reading` (l. 3942) and its docstring |
| `study1_generator_routing.py` | routes generators (ii), (iii) and (v) through §7.4 for the report; "It gates nothing" | its module docstring, l. 9 (lock-in reminder 17) |

Both are reported at lock-in, though neither decides anything. They are left out of the pre-R
rounds by the rule as stated. The gate's own reading of the period reading's verdict stays in: the
gate runs it, and a fault there would stop the gate. If the owner reads "a reported verdict passes
through" to take in a reported reading that decides nothing, these two add about 2,400 added lines:
`study1_period_reading.py` 569, `study1_generator_routing.py` 449,
`controls/runners/generator_routing.py` 579, and about 800 of `period_reading.py`'s 1,232 that the
gate does not reach. That is under one round.

### Verdict producers whose jobs sit outside `scripts/hpc/lockin/`

The brief's list is the jobs in `scripts/hpc/lockin/`. Seven more scripts produce verdicts that the
gate or the outcome composer reads. Their jobs sit in `scripts/hpc/calibration/` and
`scripts/hpc/phase4/`. They were measured as a second tier (`X`) and are in the plan (§10, item 6):

| script | what it decides |
|---|---|
| `study1_event_set_calibration.py` (+ `study1_level_share_directional.py`, the same job) | most of `registered.yaml`: c, the §9.2 threshold, N_cal, the curve (`registered_writer._event_set`, l. 194); gate-phi-selection and gate-effect-size |
| `study1_mask_family_validation.py` (not its `design` step) | demotes §6.9.9 when missing, unreadable or failing (`aggregator` l. 2616–2622) |
| `study1_xor_verdict.py` | control-xor-ablation, a demotion key |
| `study1_phase4_control_run.py` | control-phase4-enrichment, a demotion key; the re-run is owed after the 2015 fold |
| `study1_genuineness_validation.py` | §6.8.6's central arm, a demotion key |
| `study1_phase4_arms.py` | §8's arms of Phase 4, whose verdicts the outcome composer reads (`study1_outcome.py --phase4-arm-verdict`) |

Five of these scripts changed little since `c36e23f9`. `event_set_calibration` added 1 line,
`genuineness_validation` 8, and `level_share_directional`, `xor_verdict` and `phase4_control_run`
none. The other two changed substantially: `mask_family_validation` added 395 and `phase4_arms` 250.
What the tier adds is mostly the library code these scripts reach.

## 6. The 24 unpinned verdict slots

`VERDICT_PIN_CEILING` is 24 (`src/gcpsig/audit/commitments.py`). The unpinned slots are the `verdict_surface` entries of `docs/commitment_registry.yaml` marked `pinned: false`. Group A's nine were pinned on 2026-11-10: genuineness-gate, control-injection-phase5, control-generator-iii, control-outcome8-set, control-xor-ablation, control-phase4-enrichment, gate-phi-selection, gate-effect-size and era-check.

Pinning needs three things (`docs/verdict_surface_audit_2026-11-09.md`):

- an independent oracle;
- a demonstrated mutation kill;
- a degenerate-input battery.

The campaign covers each slot's **whole** deciding functions, not only their delta. The lines of those functions that predate the base come to 1,586 (1,560 since the re-pointing of 2026-12-07, §6.1). They are reviewed only through the campaigns, and appear in §9's round table as "pre-base lines".

A slot is pinned in the round that holds the last of its deciding functions. The functions below are the ones the registry names for each slot, at `d17d4f41`. "Lines / added" is the function's length and how many of its lines were added since the base. The last column says whether each one ran under an entry context. §4, item 3, explains why several do not.

*2026-12-07 (round 0):* eight rows were re-pointed at the functions production calls. A ninth, `outcome8-direction`, was re-derived, and a tenth, `battery-timing-archive`, gained its period route. §6.1 gives each one's call chain. The sizes of the functions added are at `450099a8`, counted the same way as agent 39's: a nested function's lines are its own. Their last column was not re-measured.

| slot | round | deciding functions (registry), lines / added since base | executed through an entry? |
|---|---|---|---|
| `combined-verdict` | 1 | `supervised/combination.py::combined_verdict` 37/2; `supervised/combination.py::zone_for_combination` 13/0 | all |
| `outcome8-direction` | 1 | `supervised/phase3/reports.py::signed_shift` 46/46; `supervised/phase3/reports.py::window_netvar` 9/9; `supervised/phase3/reports.py::signed_shift_seed` 4/4 (re-derived 2026-12-07, §6.1: the stream added) | not at `d17d4f41`: `signed_shift`, `window_netvar`; since 2026-12-07 a test takes the branch through `run_phase3` |
| `test-d-robustness` | 1 | `supervised/test_d.py::run_test_d` 197/43; `supervised/test_d.py::window_robust` 20/20; `supervised/phase3/run.py::run_headline_test_d` 97/60 | all |
| `zone-test-a` | 1 | `supervised/combination.py::zone_of` 48/0; `supervised/phase3/run.py::zone_test_a_two_rules` 7/7; `supervised/phase3/run.py::effect_interval` 21/21; `mmd/bootstrap.py::event_bootstrap_interval` 39/39; `mmd/bootstrap.py::interval_above_zero` 18/18 | all |
| `zone-test-b` | 1 | `supervised/combination.py::zone_of` 48/0; `supervised/phase3/run.py::zone_test_b_two_rules` 17/17; `supervised/test_b.py::TestBResult.max_statistic_p_value` 20/6 | all |
| `zone-test-c` | 1 | `supervised/combination.py::zone_of` 48/0; `supervised/phase3/run.py::read_test_c_two_rules` 26/26; `supervised/test_c.py::permutation_shift_interval` 39/39; `supervised/test_c.py::label_permutation_p` 14/14; `supervised/test_c.py::label_permutation_aucs` 73/73; `supervised/phase3/record.py::compose_label_permutation` 46/46; `supervised/phase3/record.py::run_permutation_block` 25/25 (re-pointed 2026-12-07, §6.1: `compose_label_permutation_p` dropped) | all; not re-measured |
| `attribution-rule` | 2 | `alternatives/attribution.py::attribute` 100/73; `alternatives/attribution.py::per_test_alpha` 24/24; `alternatives/attribution.py::residual_reading` 23/23; `alternatives/attribution.py::attributable_fraction` 53/53; `alternatives/attribution.py::fraction_estimable` 3/3; `supervised/outcome.py::attributed_standing` 62/62; `supervised/outcome.py::gate_standing` 23/23 | all |
| `level-locus` | 2 | `supervised/level_locus.py::classify_level_locus` 27/2; `supervised/level_locus.py::_require_readable` 19/0; `supervised/level_locus.py::LocusQuantities.of` 9/9; `supervised/level_locus.py::LocusQuantities.locus` 13/13; `supervised/level_locus.py::LocusQuantities.in_level_share_region` 3/3; `supervised/level_locus.py::LocusQuantities.in_correlation_region` 3/3; `supervised/level_locus.py::LocusQuantities.in_directional_region` 3/3; `supervised/level_locus.py::_level_share_region` 11/11; `supervised/outcome.py::locus_for` 30/8 (re-pointed 2026-12-07, §6.1: the three module-level region functions dropped) | not re-measured |
| `lag-reading` | 3 | `supervised/lag_structure.py::classify_lag_readout` 27/20; `supervised/lag_structure.py::lag_readout_contrast` 16/15; `supervised/lag_structure.py::_require_lag_readout` 23/13; `supervised/main_set_outcome.py::lag_reading` 31/31 (re-pointed 2026-12-07, §6.1: `classify_lag_structure` and `lag_contrast` dropped, the guard added) | not re-measured |
| `named-outcome` | 3 | `supervised/outcome.py::assemble_base_outcome` 18/18; `supervised/outcome.py::assemble_reported_outcome` 83/83; `supervised/main_set_outcome.py::compose_outcome_report` 256/256 | all |
| `zone-phase5-joint-rbf` | 3 | `supervised/combination.py::zone_of` 48/0; `supervised/outcome.py::phase5_resolution` 21/21; `supervised/main_set_outcome.py::_zone_of_arm` 49/49 | all |
| `lock-in-permitted` | 4 | `controls/runners/aggregator.py::aggregate_verdicts` 171/88; `controls/runners/aggregator.py::_check_blocking_gates` 96/10; `controls/runners/_verdict.py::import_manifest` 39/39; `controls/runners/_verdict.py::import_tie_failures` 25/25; `supervised/lock_in_demotions.py::lock_in_demotions_bytes` 17/17 | all |
| `control-pseudorandom` | 5 | `controls/runners/null_control_verdict.py::compose_null_control` 29/29; `controls/runners/null_control_verdict.py::null_control_verdict_failures` 49/49; `controls/runners/pseudorandom_substrate.py::pseudorandom_replicate` 146/146; `controls/runners/aggregator.py::_check_blocking_gates` 96/10 | all |
| `control-pseudorandom-phase5` | 5 | `controls/runners/null_control_verdict.py::compose_null_control` 29/29; `controls/runners/pseudorandom_substrate.py::pseudorandom_replicate` 146/146 | all |
| `control-shuffled-event` | 5 | `controls/runners/null_control_verdict.py::compose_null_control` 29/29; `controls/runners/null_control_verdict.py::null_control_verdict_failures` 49/49; `controls/runners/shuffled_event.py::read_placement` 139/137; `controls/runners/shuffled_event.py::lock_in_seeds` 7/5; `controls/runners/aggregator.py::_check_blocking_gates` 96/10 | all |
| `control-shuffled-phase5` | 5 | `controls/runners/null_control_verdict.py::compose_null_control` 29/29; `controls/runners/shuffled_event.py::read_placement` 139/137 | all |
| `control-synthetic-injection` | 5 | `controls/runners/event_set_calibration.py::run_generator_battery` 206/33; `controls/runners/event_set_calibration.py::derive_generator_battery` 70/7; `controls/runners/event_set_calibration.py::generator_i_grid` 30/30; `controls/runners/aggregator.py::_generator_iii_failures` 49/4; `controls/runners/aggregator.py::_event_set_test_a_failure` 31/0; `controls/runners/aggregator.py::_warning_entries_for_generator_i` 40/40; `controls/runners/aggregator.py::_warning_entries_for_generator_iv` 49/9 | all |
| `battery-device-family` | **9** (8 until 2026-12-07) | `alternatives/device_family.py::family_contrasts` 82/74; `alternatives/stratified.py::run_stratified_test` 51/51; `alternatives/stratified.py::paired_bootstrap` 52/52; `alternatives/stratified.py::compose_stratified` 81/81; `alternatives/stratified.py::decide` 12/12; `alternatives/battery_eval.py::evaluate_central` 144/144; `alternatives/battery_eval.py::evaluate_period` 112/92; `alternatives/period_battery.py::PeriodAccumulator.family_strata` 23/23; `alternatives/period_battery.py::run_period_stratified_test` 60/60 (re-pointed 2026-12-07, §6.1: `run_device_family_test` dropped, the period route added) | not re-measured |
| `battery-event-category` | **9** (8 until 2026-12-07) | `alternatives/event_category.py::category_contrasts` 54/54; `alternatives/event_category.py::reconcile` 18/18; `alternatives/event_category.py::cohens_kappa` 24/24; `alternatives/stratified.py::run_stratified_test` 51/51; `alternatives/stratified.py::compose_stratified` 81/81; `alternatives/stratified.py::decide` 12/12; `alternatives/battery_eval.py::category_strata` 12/12; `alternatives/battery_eval.py::evaluate_central` 144/144; `alternatives/battery_eval.py::evaluate_period` 112/92; `alternatives/period_battery.py::category_period_strata` 32/32; `alternatives/period_battery.py::run_period_stratified_test` 60/60 (re-pointed 2026-12-07, §6.1: `run_event_category_test` dropped, the period route added) | not re-measured |
| `battery-population` | **9** (8 until 2026-12-07) | `alternatives/population_density.py::run_population_density_test` 88/81; `alternatives/population_density.py::site_effects_from_squares` 38/38; `alternatives/population_density.py::window_mean_squares` 11/11; `alternatives/population_density.py::ols_slope` 26/26; `alternatives/battery_eval.py::evaluate_central` 144/144; `alternatives/battery_eval.py::evaluate_period` 112/92; `alternatives/period_battery.py::PeriodAccumulator.site_effects` 14/14 (re-pointed 2026-12-07, §6.1: `egg_site_effects` dropped, the period route added) | not re-measured |
| `battery-timing-archive` | **9** (8 until 2026-12-07) | `alternatives/timing_archive.py::run_timing_archive_test` 159/0; `alternatives/timing_archive.py::data_handling_feature` 43/0; `alternatives/period_battery.py::run_period_timing_test` 71/71 (added 2026-12-07, §6.1: the period route) | all, for the first two; the third not measured |
| `battery-mask-family` | 9 | `alternatives/mask_family.py::run_mask_family_test` 73/73; `alternatives/mask_family.py::block_excess` 27/27; `alternatives/mask_family.py::magnitude_statistic` 37/37; `alternatives/mask_family.py::pair_class` 8/8; `alternatives/battery_run.py::mask_family_entry` 62/62 | all |
| `phase1-integrity` | 11 | `acquisition/reproduction.py::reproduce_published_result` 35/35; `acquisition/reproduction.py::check_published_record` 81/81; `acquisition/reproduction.py::check_pipeline_against_published` 152/152; `acquisition/reproduction.py::reproduction_report` 97/95; `acquisition/reproduction.py::Phase1Reproduction.reproduced` 4/4; `acquisition/validate.py::evaluate_event` 89/35; `acquisition/validate.py::composite_z` 61/0; `acquisition/phase1_run.py::reproduce` 94/94 (re-pointed 2026-12-07, §6.1: `reproduce_stouffer_z` dropped) | not re-measured |
| `phase4-enrichment` | 13 | `anomaly/enrichment.py::aggregate_enrichment` 125/0; `controls/runners/phase4_anomaly_scan.py::compose_phase4_anomaly_scan` 147/95; `controls/runners/phase4_anomaly_scan.py::check_phase4_inputs` 65/27; `controls/runners/phase4_anomaly_scan.py::write_phase4_anomaly_scan_verdict` 60/6; `controls/phase4_run.py::compose_run` 57/57; `controls/phase4_run.py::_compose_field` 23/23; `controls/phase4_run.py::write_run_verdict` 49/49 (re-pointed 2026-12-07, §6.1: `run_phase4_anomaly_scan` dropped) | not re-measured |

### 6.1 Re-pointed at what production calls, 2026-12-07 (round 0)

**Where a slot's deciding functions are written down.** The registry's slots (`coverage.verdict_surface.slots`) carry `id`, `source`, `alphabet` and `pinned`, and no function. The gate (`_check_verdict_surface`, `VERDICT_PIN_CEILING`) reads only those fields and the count. The functions a pinned slot was pinned on are in `docs/verdict_surface_pins_2026-11-10.tsv` and in the Pins section of `docs/verdict_surface_audit_2026-11-09.md`. For an unpinned slot they exist only in §6's table, which agent 39 derived from the commitments' `symbols`. That table is what was re-pointed. The commitments still name the old functions, which is honest: they are where each commitment was first built.

**Nothing was deleted.** A function production does not call is marked below, and stays. Deleting it is a finding for its round, with `Dependents checked:`.

Each chain starts at an entry point of §2.1. Line numbers are at `450099a8`.

- **`phase4-enrichment`** (round 13, unchanged).
  - Chain: `scripts/study1_phase4_run.py:345 main` → `:232 cmd_compose` → `:251 controls/phase4_run.py:1076 compose_run` → `:1132 _compose_field` (`:1020`) → `:1027 runners/phase4_anomaly_scan.py:428 compose_phase4_anomaly_scan`, which calls `check_phase4_inputs` at `:503` and `aggregate_enrichment` at `:522`.
  - Verdict: `study1_phase4_run.py:253 write_run_verdict` (`phase4_run.py:1258`) → `:1299 write_phase4_anomaly_scan_verdict` (`:577`).
  - Read back by `phase4_run.read_phase4_verdict` (`:1597`, from `main_set_outcome.py:6111`).
  - `run_phase4_anomaly_scan` (`:234`) has no caller in `src/` or `scripts/`: only tests, and its export in `controls/runners/__init__.py`. It composes through the same `compose_phase4_anomaly_scan` (`:344`).
- **`phase1-integrity`** (round 11, unchanged).
  - Chain: `scripts/study1_phase1_run.py:306 main` → `:170 cmd_reproduce` → `acquisition/phase1_run.py:1240 reproduce` → `:1306 reproduction.py:1038 reproduce_published_result`, which calls `check_published_record` (`:1066` → `:629`) and `check_pipeline_against_published` (`:1070` → `:870`).
  - The second calls `validate.route_recipe` (`:941`), `validate.evaluate_event` (`:955`) and `validate.composite_z` (`:979`–`:1011`).
  - The verdict is `Phase1Reproduction.reproduced` (`:1033`). `reproduction_report` is at `phase1_run.py:1311`, and the verdict is read back by `read_phase1_verdict` (`:1458`, from `main_set_outcome.py:6103`).
  - `validate.reproduce_stouffer_z` (`:940`) has no production caller. It is kept on purpose as the acquisition spec's 2004 comparison (`reproduction.py`'s docstring).
  - `route_recipe` (33/0) is a dispatch and decides nothing, so it is not listed.
- **`zone-test-c`** (round 1, unchanged).
  - Chain: `scripts/study1_phase3_run.py:346 compose_label_permutation` (`record.py:118`) → `:351 run_phase3` → `driver.py:496 read_test_c_two_rules`.
  - `compose_label_permutation_p` (`record.py:166`) is a one-line `.p` of the composed record, called only by tests.
- **`battery-device-family`, `battery-event-category`, `battery-population`** (round 8 → **9**).
  - Entry: `scripts/study1_battery_run.py:191 main` → `:318 central_battery_data` (`battery_run.py:197`) or `:323 period_accumulator` → `:377 run_primary` (`battery_run.py:280`) → `:303 battery_eval.evaluate_central` (`:245`) or `:318 evaluate_period` (`:391`).
  - Central route:
    - `evaluate_central` calls `run_stratified_test` itself, with §6.9.1's control on `family_strata` (`:275`, `:283`) and §6.9.3's on `category_strata` (`:203` → `ec.category_contrasts`). The fallback level is at `:347`.
    - Population: `pd_.site_effects_from_squares` and `run_population_density_test` (`:312`–`:313`, `:362`), on the squares `add_event` collects (`:165`–`:166`).
  - Period route:
    - `evaluate_period` reads `acc.family_strata` (`:422`), `pb.category_period_strata` (`:423`) and `acc.site_effects` (`:424`).
    - It runs `pb.run_period_stratified_test` (`:427`, called at `:449`–`:450` and `:472`–`:475`) and `run_population_density_test` (`:439`–`:440`).
  - Both routes compose through `stratified.compose_stratified` and `decide`.
  - `run_device_family_test`, `run_event_category_test` and `egg_site_effects` wrap the same primitives and have no production caller: tests only. `reconcile` and `cohens_kappa` stay listed, because production calls both (`battery_run.py:522`, `:537`; `study1_battery_lockin.py:168`, `:172`).
  - The period route's functions live in `period_battery.py`, a round-9 file, so these slots move there.
- **`battery-timing-archive`** (round 8 → **9**).
  - Its row named only the central route (`run_timing_archive_test`, via `battery_run.production_timing_p`). The period route is `evaluate_period:452` → `pb.run_period_timing_test` (`period_battery.py:707`), on the vectors the tiles carry (`period_battery.py:401`). It is added to the row.
- **`level-locus`** (round 2, unchanged).
  - Chain: `study1_phase3_run.py:351 run_phase3` → `driver.py:533 locus_input` (`run.py:516`) → `:544 phase3_verdict` (`run.py:545`) → `run.py:568 outcome.locus_for` (`:598`) → `:627 classify_level_locus` → `level_locus.py:313 LocusQuantities.of(result).locus()`.
  - `locus()` reads the three region methods (`:195`–`:206`) and `_level_share_region` (`:138`). `_require_readable` guards the record.
  - The module-level `in_level_share_region`, `in_correlation_region` and `in_directional_region` are not dead. The verification runners call them (`level_locus_verification`, `level_locus_persistence_verification`, `lag_structure_verification`, `level_locus_followup`); production does not.
  - `main_set_outcome.locus_profile_failures` (`:1486`, `:1616`) re-reads the record's locus through the same `locus()` and refuses on a mismatch. It is a refusal, not a second decider, so it is not listed (it is in round 3).
- **`lag-reading`** (round 3, unchanged).
  - Chain: `scripts/study1_outcome.py:180 main` → `:282 main_set_outcome.compose_outcome_report` (`:6048`) → `:6299 lag_reading` (`:4777`) → `:4792 classify_lag_readout` and `:4793 lag_readout_contrast`, both behind `_require_lag_readout` (`lag_structure.py:195`), which is added.
  - `classify_lag_structure` and `lag_contrast` are called only by `lag_structure_verification` (a dated measurement) and by tests.
- **`outcome8-direction`** (round 1, unchanged; re-derived).
  - Chain: `study1_phase3_run.py:351 run_phase3` → `driver.py:522 read_two_rules` → `:598`–`:609`: when Test A's zone is in `TEST_A_REJECTING_ZONES` (clean rejection or marginal, `run.py:542`), the driver calls `signed_shift` on the headline echo at T = 900 s and the config's B, on its own stream (`signed_shift_seed`).
  - `signed_shift` → `window_netvar` (`reports.py:152`–`:153`). The result is the record's `signed_shift` field (`driver.py:731`), written by `study1_phase3_run.py:376`.
  - `signed_shift_seed` is added, because the stream is part of what the protocol fixes.
  - The branch is driven since 2026-12-07 by `tests/supervised/phase3/test_driver.py::TestTheSignedShiftThroughTheDriver`.
  - **Open, the owner's question:** nothing downstream reads the field. §7.4 (Outcome 1's direction disclosure, and Outcome 8's note (iii)) says the statistic "is reported alongside the verdict" whenever Test A rejects. `main_set_outcome` and `study1_outcome.py` never read it.
  - *Decided 2026-12-07 (the owner approved reporting it; branch `s1-signed-shift-report`).* The composer now reads the field and states it in the report's `signed_shift_reading` whenever Test A rejects. Where Test A does not reject, the report says S is not stated and why. The reader refuses a record whose S is out of place, comes from another B, is not finite, or whose direction its numbers do not give. The direction rule now has one copy, `reports.py::shift_direction`, which `signed_shift` calls and the composer's guard re-reads. So the slot's row gains `shift_direction` (not re-measured). The composer's functions decide no outcome, so the slot gains none of them. They are read with round 3's file, `main_set_outcome.py`.

**What this does to §9.** Round 8 now pins no slot, and round 9 pins five.

The campaign's pre-base lines were recounted from the re-pointed table by agent 39's rule: a function's length less its added lines, with each function counted in the first round that names it. The rule reproduces the old figures exactly (1,586). The new figures, by round:

| round | old | new |
|---|---|---|
| 2 | 86 | 93 |
| 3 | 39 | 18 |
| 8 | 237 | 0 |
| 9 | 0 | 237 |
| 11 | 146 | 117 |
| 13 | 252 | 269 |
| total | 1,586 | 1,560 |

§9's round table carries the new figures. Its other columns are agent 39's and were not re-run: no file moved between rounds, so the files and plan lines are unchanged.

## 7. What the paused `supervised/` round already read

The round opened on 2026-11-10 at `99b9b92` (`docs/supervised_review_2026-11-10.md`). Its commits
(`git log --grep "review(supervised"`):

| commit | date | what |
|---|---|---|
| `537803d3` | 2026-11-10 | chunk 1, lens 1 (commitments) |
| `ffa18b10` | 2026-11-10 | chunk 1, lens 2 (claims) |
| `c36e23f9` | 2026-11-10 | chunk 1, lens 3 (invariants): **the base of this plan** |
| `d7274245`, `e1d977a5` | 2026-11-11 | chunk 1, lens 4 (seams) |
| `372bb6f2` | 2026-11-12 | chunk 1, lens 5 (reuse) |
| `6582f0a5` | 2026-11-12 | chunk 1, lens 6 (conformance) |
| `50580f82` | 2026-11-13 | chunk 2, lens 1 (commitments) |

No vacuity lens, no linear lens and no mutation campaign has run on any chunk. Chunk 3 (Test C) has
had nothing.

Lines that were added since `c36e23f9` **and** were already read by a lens are those whose
`git blame` commit is an ancestor of that lens's commit: the lens read them as they stand now.

| file | added since base | already read, unchanged since | by |
|---|---|---|---|
| `supervised/test_a.py` | 5 | 0 | |
| `supervised/test_b.py` | 148 | 4 | conformance |
| `supervised/test_d.py` | 272 | 156 | seams 8, reuse and conformance 156 |
| `tests/supervised/test_test_b.py` | 108 | 16 | conformance |
| `tests/supervised/test_test_d.py` | 717 | 441 | reuse and conformance |
| `supervised/combination.py` | 9 | 0 | |
| `supervised/level_locus.py` | 112 | 0 | |
| `supervised/lag_structure.py` | 62 | 0 | |
| `supervised/outcome.py` | 820 | 238 | commitments |
| `tests/supervised/test_outcome.py` | 405 | 351 | commitments |
| `supervised/test_c.py` | 289 | 0 | (chunk 3, never opened) |
| `tests/supervised/test_test_c.py` | 266 | 0 | (chunk 3) |

So about **400 source lines and 810 test lines** of the delta are already read by some lens. None is
subtracted from the round plan below, for two reasons:

1. No line has been read by all eight lenses. A line read by lenses 4–6 still owes lenses 1–3, 7, 8
   and the campaign.
2. Pinning a slot needs a campaign over the **whole** deciding function, not its delta. The
   pre-base lines of chunks 1 and 2 were read by chunk 1's lenses 1–6 and chunk 2's lens 1 only.

What the plan does instead is resume the round where it stopped:

- Chunk 1 owes lenses 7 and 8 and its campaign. Its delta since the base also owes lenses 1–6,
  wherever they did not read it.
- Chunk 2 owes lenses 2–8 and the campaign.
- Chunk 3 owes everything.

Rounds 1 and 2 in §9 run all eight lenses over every delta line of these files.

## 8. How long a round takes

The last three closed rounds, from the commit that opened each to the commit that closed it:

| round | opened | closed | days | chunks | lines | findings | roster |
|---|---|---|---|---|---|---|---|
| Study 2 clustering | 2026-10-17 | 2026-10-20 | 3.0 | 1 | 3,050 | 63 | full + campaign |
| `scripts/` | 2026-10-20 | 2026-10-29 | 9.0 | 5 | 16,187 | 203 | chunks 1–3 full; 4a, 4b three lenses |
| `controls/` | 2026-10-29 | 2026-11-06 | 8.0 | 3 | 10,620 | 153 | reduced (18 passes + one campaign) |
| **together** | | | **20.0** | **9** | **29,857** | 419 | |

That is about **1,490 lines a day**, or **2.2 days a chunk**. A full-roster chunk with its campaign
took about 3 days (clustering), a reduced-roster chunk about 2.7 (`controls/`), a mixed one about 1.8
(`scripts/`).

Two things make that rate optimistic for this plan:

- **Every round here owes a campaign.** Pinning needs one, and the 24 slots are pinned alongside
  nine of the rounds. Group A's 9 pins took about a day (audit 2026-11-09, pins 2026-11-10) of
  replaying 139 survivors, and that was for code whose campaigns had already run. These 24 have had
  no campaign over their delta.
- **Owner decisions on E1 findings gate a round's close.** The three rounds above had 6, 6 and 11.

One thing does not. The paused `supervised/` round did its 7 lens passes in four days, from
2026-11-10 to 2026-11-13, at about two a day. That matches the closed rounds while it ran.

**Applied to this plan.** There are 14 rounds, with 42,409 plan lines and 66,281 lines of mirror tests:

| basis | review-days |
|---|---|
| 2.2 days a round (the three rounds' average) | 31 |
| 3 days a round (full roster with campaign, which pinning needs) | 42 |
| 1,490 lines a day over the plan lines alone | 28 |
| 1,490 lines a day over plan lines and tests together, as `review_process.md` §1's src + tests budget counts them | 73 |

**Best estimate: about 42 review-days**, six weeks if review is the only work. 31 days is the floor. Owner decisions on E1 findings come on top.

The three rounds above recorded 6, 6 and 11 such decisions, and a round cannot close until its decisions are made. Round 3 (the outcome composer, 4,851 lines) is over the budget. Like chunk 5's 4,604 lines in an earlier round, it is read in two linear passes, which is already inside the 3-day figure.

## 9. The round plan

**Run in parallel, batched (owner, 2026-12-07).** The owner moved review to parallel rounds (`docs/review_process.md`, "Parallel rounds"): wave 1's six lenses run together on a frozen commit, wave 2 reads the fixes, up to three disjoint rounds are open at once, and at most 12 agents run in all (8 when the plan was approved; the owner raised it to 12 the same day). The fourteen rounds below are grouped into batches so that code still being built is reviewed last:

| batch | rounds open together |
|---|---|
| 0 | Round 0, a build agent: re-point the 8 off-path slots (§6) at the functions production calls, and drive the battery period calibration's `task` and `size` steps through `main`. Alongside it, the Phase 5 "not run" build (amendment 2026-12-07, second entry) |
| 1 | R1 Phase 3 tests and zones · R11 Phase 1 · R8 battery tests |
| 2 | R2 outcome readings · R13 Phase 4 · R9 battery period rule and mask family |
| 3 | R4 lock-in gate and K · R5 null controls · R10 battery lock-in |
| 4 | R6 calibration gates · R12 Phase 3 driver and supplementaries · R14 Phase 5, once the "not run" build has landed |
| 5 | R3 outcome composer, with its linear pass split in two · R7 era check and §9.5, once the probe's changes have landed |
| 6 | Delta round: every line changed after its round's S0 that no fix-review read |

**Rough estimate, not measured:** 2–3 days a batch, so 2.5–3.5 weeks against about 6 run serially, before the owner's E1 decisions. Batch 1 is the pilot; its measures (days, duplicate share, wave-2 findings against the round's own fixes, agents resumed, `[R]` spot-check failures) go to the owner before batch 2 starts.

The serial mechanics below are as sized on 2026-12-07, before that decision.

*2026-12-08 (owner): reduced roster.* Batch 1 hit the 5-hour usage limit three times. Each round now runs two wave-1 lenses (protocol, behaviour), plus conformance only for a method not yet checked. There is no wave 2 and no linear pass, and at most 4 agents run at once, so two rounds are open together. Batch 1's measurements and what replaces each dropped lens are in `docs/review_process.md` §"Reduced roster". Expected cost is about 1.0 M tokens a round, against about 2.5 M as batch 1 ran; the batch order above is unchanged.


**Budget.** About 3,000–3,500 **plan lines** a round. Thirteen of the fourteen rounds sit between 2,102 and 3,454. Round 3 is one file of 4,851 lines and is read in two linear passes. The unit is the code side, so the figures compare with the 82,544 lines of "all of it".

`docs/review_process.md` §1 budgets src + tests. Each round's brief therefore names its mirror tests, and the vacuity lens and the campaign read them. The other lenses read the tests as the code needs them. That is how the `controls/` round ran its reduced roster. Read at full roster, the tests would roughly double the rounds (§8).

**Mechanics.** These follow `docs/review_process.md`:

- each round is an explicit file list at a named commit on `main`;
- the eight lenses run one at a time, then the campaign;
- the slots listed with a round are pinned when it closes.

**The `supervised/` round** resumes in rounds 1 and 2. Round 1 holds chunk 1's delta and chunk 3's (`test_c.py`) with the rest of Phase 3's tests. Round 2 holds chunk 2's delta. All eight lenses read every delta line (§7). The pre-base lines of those chunks are read only through the slot campaigns.

**Order.** This order is a recommendation. Any order covers the same lines before R.

1. Rounds 1–3 resume where the paused round stopped.
2. Rounds 4–7 take the gate and the verdicts that can block lock-in.
3. Rounds 8–10 take the battery.
4. Rounds 11–14 take the phase runners.

**Lines per round.** "Added in files" is all added lines in the round's files, "executed" is the added lines that ran under an entry context, and "plan lines" is the budgeted scope (§2.5).

| round | what | files | added in files | executed | **plan lines** | mirror tests (added lines) | slots pinned | pre-base lines (campaign) |
|---|---|---|---|---|---|---|---|---|
| 1 | Phase 3's tests and their zones (resumes `supervised/` chunks 1 and 3) | 16 | 4,584 | 1,749 | **3,350** | 15 (4,446) | 6 | 301 |
| 2 | The outcome's readings (resumes `supervised/` chunk 2) | 8 | 3,719 | 1,100 | **2,534** | 7 (4,132) | 2 | 93 |
| 3 | The outcome composer | 1 | 5,952 | 2,405 | **4,851** | 1 (7,306) | 3 | 18 |
| 4 | The lock-in gate and K | 8 | 4,460 | 1,908 | **3,070** | 6 (5,389) | 1 | 169 |
| 5 | The null controls and the event-set calibration's verdict | 16 | 4,104 | 1,221 | **2,328** | 16 (4,441) | 5 | 356 |
| 6 | The calibration gates: Test B's cells, the period floors, §6.8.6's period arm | 10 | 6,116 | 1,637 | **3,097** | 12 (6,146) | 0 | 0 |
| 7 | The era check and §9.5's E | 5 | 4,743 | 1,808 | **3,258** | 6 (3,450) | 0 | 0 |
| 8 | The battery's tests | 11 | 4,289 | 1,855 | **3,069** | 12 (3,906) | 0 | 0 |
| 9 | The battery's period rule and mask family | 6 | 4,656 | 956 | **2,427** | 6 (3,815) | 5 | 237 |
| 10 | The battery lock-in and its central harness | 3 | 3,051 | 922 | **2,102** | 3 (2,365) | 0 | 0 |
| 11 | Phase 1 | 9 | 4,245 | 1,761 | **3,064** | 8 (5,109) | 1 | 117 |
| 12 | Phase 3's driver, the supplementaries and the event sets | 13 | 5,207 | 2,258 | **3,454** | 14 (6,273) | 0 | 0 |
| 13 | Phase 4 | 10 | 4,818 | 1,852 | **3,426** | 9 (5,523) | 1 | 269 |
| 14 | Phase 5 | 7 | 3,309 | 1,289 | **2,379** | 8 (3,980) | 0 | 0 |
| | **total** | **123** | 63,253 | 22,721 | **42,409** | 123 (66,281) | 24 | 1,560 |

*2026-12-07 (round 0):* the last two columns follow §6.1's re-pointing. Round 8's four battery slots, and their campaign's 237 pre-base lines, moved to round 9, and rounds 2, 3, 11 and 13 changed with their slots' functions. The other columns are agent 39's as measured.

### The rounds, file by file

#### Round 1: Phase 3's tests and their zones (resumes `supervised/` chunks 1 and 3) (3,350 plan lines)

Slots pinned with it: `zone-test-a`, `zone-test-b`, `zone-test-c`, `combined-verdict`, `test-d-robustness`, `outcome8-direction`.

| file | added | executed | plan lines |
|---|---|---|---|
| `supervised/phase3/run.py` | 685 | 293 | 475 |
| `supervised/phase3/reports.py` | 639 | 308 | 475 |
| `supervised/phase3/period.py` | 551 | 250 | 440 |
| `scripts/study1_phase3_run.py` | 384 | 134 | 253 |
| `supervised/phase3/features.py` | 352 | 146 | 239 |
| `supervised/test_c.py` | 289 | 91 | 230 |
| `mmd/permutation.py` | 248 | 70 | 220 |
| `supervised/test_d.py` | 272 | 49 | 194 |
| `supervised/phase3/gate.py` | 287 | 114 | 187 |
| `mmd/bootstrap.py` | 226 | 60 | 185 |
| `supervised/phase3/record.py` | 259 | 129 | 173 |
| `paths/features.py` | 178 | 55 | 144 |
| `supervised/test_b.py` | 148 | 42 | 95 |
| `paths/window.py` | 52 | 6 | 36 |
| `supervised/combination.py` | 9 | 1 | 4 |
| `supervised/phase3/__init__.py` | 5 | 1 | 0 |

Mirror tests (15 files, 4,446 added lines): `mmd/test_bootstrap.py`, `mmd/test_permutation.py`, `paths/test_features.py`, `paths/test_window.py`, `supervised/phase3/test_features.py`, `supervised/phase3/test_period.py`, `supervised/phase3/test_record.py`, `supervised/phase3/test_reports.py`, `supervised/phase3/test_run.py`, `supervised/phase3/test_run_test_d.py`, `supervised/test_combination.py`, `supervised/test_test_b.py`, `supervised/test_test_b_family_wise.py`, `supervised/test_test_c.py`, `supervised/test_test_d.py`.

#### Round 2: The outcome's readings (resumes `supervised/` chunk 2) (2,534 plan lines)

Slots pinned with it: `level-locus`, `attribution-rule`.

| file | added | executed | plan lines |
|---|---|---|---|
| `supervised/ledger.py` | 1,001 | 228 | 726 |
| `supervised/outcome.py` | 820 | 227 | 557 |
| `supervised/demotion_drafts.py` | 476 | 117 | 353 |
| `alternatives/attribution.py` | 458 | 197 | 318 |
| `supervised/lock_in_demotions.py` | 452 | 140 | 274 |
| `scripts/study1_outcome.py` | 338 | 143 | 210 |
| `supervised/level_locus.py` | 112 | 32 | 48 |
| `supervised/lag_structure.py` | 62 | 16 | 48 |

Mirror tests (7 files, 4,132 added lines): `alternatives/test_attribution.py`, `supervised/test_demotion_drafts.py`, `supervised/test_ledger.py`, `supervised/test_level_locus.py`, `supervised/test_lock_in_demotions.py`, `supervised/test_outcome.py`, `supervised/test_outcome_lock_in.py`.

#### Round 3: The outcome composer (4,851 plan lines)

Slots pinned with it: `named-outcome`, `zone-phase5-joint-rbf`, `lag-reading`.

| file | added | executed | plan lines |
|---|---|---|---|
| `supervised/main_set_outcome.py` | 5,952 | 2,405 | 4,851 |

Mirror tests (1 file, 7,306 added lines): `supervised/test_main_set_outcome.py`.

#### Round 4: The lock-in gate and K (3,070 plan lines)

Slots pinned with it: `lock-in-permitted`.

| file | added | executed | plan lines |
|---|---|---|---|
| `registered.py` | 1,258 | 735 | 848 |
| `controls/runners/aggregator.py` | 1,048 | 373 | 770 |
| `controls/runners/registered_writer.py` | 729 | 280 | 498 |
| `controls/runners/_verdict.py` | 446 | 183 | 366 |
| `scripts/study1_lock_k.py` | 465 | 191 | 316 |
| `controls/runners/lock_record.py` | 281 | 91 | 196 |
| `audit/post_lock_freeze.py` | 228 | 54 | 75 |
| `config.py` | 5 | 1 | 1 |

Mirror tests (6 files, 5,389 added lines): `audit/test_post_lock_freeze.py`, `controls/runners/test_aggregator.py`, `controls/runners/test_lock_k_driver.py`, `controls/runners/test_lock_record.py`, `controls/runners/test_registered_writer.py`, `test_registered.py`.

#### Round 5: The null controls and the event-set calibration's verdict (2,328 plan lines)

Slots pinned with it: `control-pseudorandom`, `control-pseudorandom-phase5`, `control-shuffled-event`, `control-shuffled-phase5`, `control-synthetic-injection`.

| file | added | executed | plan lines |
|---|---|---|---|
| `controls/pseudorandom_clone.py` | 561 | 224 | 393 |
| `controls/runners/shuffled_event.py` | 493 | 185 | 371 |
| `scripts/study1_shuffled_event_control.py` | 435 | 194 | 278 |
| `scripts/study1_pseudorandom_control.py` | 435 | 193 | 276 |
| `controls/runners/pseudorandom_substrate.py` | 407 | 144 | 261 |
| `controls/runners/event_set_calibration.py` | 230 | 63 | 162 |
| `controls/runners/genuineness_validation.py` | 230 | 53 | 130 |
| `scripts/study1_shuffled_event_study.py` | 720 | 36 | 120 |
| `controls/runners/null_control_verdict.py` | 160 | 50 | 101 |
| `controls/runners/null_control_records.py` | 117 | 39 | 81 |
| `controls/runners/null_stream.py` | 126 | 9 | 66 |
| `controls/genuineness.py` | 86 | 16 | 40 |
| `controls/runners/power_sweep.py` | 60 | 7 | 37 |
| `controls/genuineness_control.py` | 20 | 2 | 5 |
| `scripts/study1_genuineness_validation.py` | 8 | 4 | 4 |
| `scripts/study1_generator_battery.py` | 16 | 2 | 3 |

Mirror tests (16 files, 4,441 added lines): `controls/runners/test_event_set_calibration.py`, `controls/runners/test_generator_battery.py`, `controls/runners/test_generator_battery_job.py`, `controls/runners/test_genuineness_validation.py`, `controls/runners/test_null_control_verdict.py`, `controls/runners/test_power_sweep.py`, `controls/runners/test_pseudorandom_control_driver.py`, `controls/runners/test_pseudorandom_substrate.py`, `controls/runners/test_shuffled_event.py`, `controls/runners/test_shuffled_event_control_driver.py`, `controls/runners/test_shuffled_event_mechanism.py`, `controls/runners/test_shuffled_event_pool_span.py`, `controls/runners/test_shuffled_event_study_driver.py`, `controls/test_genuineness.py`, `controls/test_genuineness_control.py`, `controls/test_pseudorandom_clone.py`.

#### Round 6: The calibration gates: Test B's cells, the period floors, §6.8.6's period arm (3,097 plan lines)

| file | added | executed | plan lines |
|---|---|---|---|
| `controls/runners/genuineness_validation_period.py` | 1,029 | 333 | 655 |
| `controls/runners/period_floors.py` | 862 | 290 | 619 |
| `controls/runners/period_reading.py` | 1,232 | 144 | 419 |
| `controls/runners/directional_cells_trigger.py` | 559 | 184 | 360 |
| `scripts/study1_genuineness_validation_period.py` | 604 | 331 | 306 |
| `scripts/study1_period_floors.py` | 359 | 168 | 255 |
| `scripts/study1_directional_cells_trigger.py` | 237 | 102 | 148 |
| `controls/runners/test_b_fallback.py` | 202 | 60 | 140 |
| `controls/runners/level_locus_followup.py` | 898 | 6 | 127 |
| `controls/runners/level_locus_verification.py` | 134 | 19 | 68 |

Mirror tests (12 files, 6,146 added lines): `controls/runners/test_directional_cells_trigger.py`, `controls/runners/test_directional_cells_trigger_driver.py`, `controls/runners/test_genuineness_validation_period.py`, `controls/runners/test_genuineness_validation_period_driver.py`, `controls/runners/test_level_locus_followup.py`, `controls/runners/test_level_locus_followup_driver.py`, `controls/runners/test_level_locus_verification.py`, `controls/runners/test_period_floors.py`, `controls/runners/test_period_floors_driver.py`, `controls/runners/test_period_reading.py`, `controls/runners/test_period_reading_driver.py`, `controls/runners/test_test_b_fallback.py`.

#### Round 7: The era check and §9.5's E (3,258 plan lines)

| file | added | executed | plan lines |
|---|---|---|---|
| `scripts/study1_e_calibration.py` | 1,260 | 581 | 902 |
| `controls/runners/e_calibration.py` | 1,095 | 367 | 772 |
| `controls/era_freeze.py` | 878 | 294 | 609 |
| `scripts/study1_era_check.py` | 797 | 409 | 567 |
| `controls/runners/era_check.py` | 713 | 157 | 408 |

Mirror tests (6 files, 3,450 added lines): `controls/runners/test_e_calibration.py`, `controls/runners/test_e_calibration_driver.py`, `controls/runners/test_e_calibration_job.py`, `controls/runners/test_era_check.py`, `controls/runners/test_era_check_driver.py`, `controls/test_era_freeze.py`.

#### Round 8: The battery's tests (3,069 plan lines)

Slots pinned with it: none since 2026-12-07. Its four battery slots, `battery-device-family`, `battery-population`, `battery-event-category` and `battery-timing-archive`, are pinned with round 9, where their period route is (§6.1). This round still reads their central route.

| file | added | executed | plan lines |
|---|---|---|---|
| `alternatives/battery_run.py` | 929 | 321 | 734 |
| `alternatives/population_density.py` | 659 | 297 | 482 |
| `alternatives/battery_eval.py` | 522 | 245 | 407 |
| `alternatives/egghosts.py` | 468 | 266 | 358 |
| `alternatives/stratified.py` | 478 | 227 | 352 |
| `scripts/study1_battery_run.py` | 446 | 248 | 316 |
| `alternatives/event_category.py` | 267 | 84 | 136 |
| `alternatives/device_family.py` | 234 | 94 | 124 |
| `alternatives/auxiliary.py` | 128 | 29 | 79 |
| `scripts/study1_egghosts_lock.py` | 141 | 38 | 70 |
| `alternatives/day_of_week.py` | 17 | 6 | 11 |

Mirror tests (12 files, 3,906 added lines): `alternatives/test_auxiliary.py`, `alternatives/test_battery_eval.py`, `alternatives/test_battery_run.py`, `alternatives/test_battery_run_driver.py`, `alternatives/test_battery_run_job.py`, `alternatives/test_day_of_week.py`, `alternatives/test_device_family.py`, `alternatives/test_egghosts.py`, `alternatives/test_egghosts_lock_driver.py`, `alternatives/test_event_category.py`, `alternatives/test_population_density.py`, `alternatives/test_stratified.py`.

#### Round 9: The battery's period rule and mask family (2,427 plan lines)

Slots pinned with it: `battery-mask-family`, and since 2026-12-07 `battery-device-family`, `battery-population`, `battery-event-category` and `battery-timing-archive` (§6.1).

Notes for this round, from round 0 (2026-12-07):

- **A constant typed out twice.** `battery_eval.evaluate_period` passes the control ids as the literals `"§6.9.1"` and `"§6.9.3"` (l. 449–450, 472–475). `evaluate_central` passes `df.CONTROL_ID` and `ec.CONTROL_ID` for the same tests. If one is changed and not the other, the two readings of one test name different controls. This is for the reuse lens.
- **The lock-in reads the period table unconfigured.** `study1_battery_lockin.py` computes the harness's main task table with the harness module's default cells: `_run_commands` l. 575 calls `period.tasks`, and `gather` l. 307 calls `period.read_records`. The harness's `task` step first sets its cells from the design (`configure`). The two tables agree because:
  - the missing-data nulls are the only design-dependent part of the table;
  - `bl.NULL_CELLS` and the harness's `NULL_CELLS` name the same cells in the same order (`~r0.2`).
  
  `test_period_battery_calibration_driver.py::TestTheLockInDrivesTask` pins that agreement end to end. It emits the lock-in's own lines on the real 14,000-task table, and reads them back through `gather`, whose stray check would refuse a mismatch. The seam itself is for the seams lens.

| file | added | executed | plan lines |
|---|---|---|---|
| `scripts/study1_period_battery_calibration.py` | 965 | 73 | 665 |
| `controls/runners/mask_family_validation.py` | 681 | 271 | 506 |
| `alternatives/period_battery.py` | 777 | 245 | 484 |
| `alternatives/mask_family.py` | 524 | 196 | 359 |
| `scripts/study1_mask_family_validation.py` | 395 | 136 | 262 |
| `scripts/study1_period_rule.py` | 1,314 | 35 | 151 |

Mirror tests (6 files, 3,815 added lines): `alternatives/test_mask_family.py`, `alternatives/test_period_battery.py`, `controls/runners/test_mask_family_validation.py`, `controls/runners/test_period_battery_calibration_driver.py`, `controls/runners/test_period_rule_driver.py`, `controls/runners/test_period_rule_production.py`.

#### Round 10: The battery lock-in and its central harness (2,102 plan lines)

| file | added | executed | plan lines |
|---|---|---|---|
| `scripts/study1_battery_calibration.py` | 1,572 | 327 | 958 |
| `controls/runners/battery_lockin.py` | 832 | 306 | 633 |
| `scripts/study1_battery_lockin.py` | 647 | 289 | 511 |

Mirror tests (3 files, 2,365 added lines): `alternatives/test_battery_calibration_driver.py`, `controls/runners/test_battery_lockin.py`, `controls/runners/test_battery_lockin_driver.py`.

#### Round 11: Phase 1 (3,064 plan lines)

Slots pinned with it: `phase1-integrity`.

| file | added | executed | plan lines |
|---|---|---|---|
| `acquisition/phase1_run.py` | 1,917 | 878 | 1,475 |
| `acquisition/reproduction.py` | 1,171 | 480 | 875 |
| `scripts/study1_phase1_run.py` | 319 | 148 | 192 |
| `acquisition/day_of_year.py` | 318 | 135 | 187 |
| `acquisition/validate.py` | 210 | 64 | 169 |
| `acquisition/header_roster.py` | 143 | 38 | 92 |
| `acquisition/download.py` | 109 | 4 | 44 |
| `acquisition/__init__.py` | 40 | 12 | 24 |
| `acquisition/registry.py` | 18 | 2 | 6 |

Mirror tests (8 files, 5,109 added lines): `acquisition/test_day_of_year.py`, `acquisition/test_download.py`, `acquisition/test_header_roster.py`, `acquisition/test_phase1_run.py`, `acquisition/test_phase1_run_driver.py`, `acquisition/test_registry.py`, `acquisition/test_reproduction.py`, `acquisition/test_validate.py`.

#### Round 12: Phase 3's driver, the supplementaries and the event sets (3,454 plan lines)

| file | added | executed | plan lines |
|---|---|---|---|
| `supervised/supplementaries_run.py` | 1,105 | 471 | 828 |
| `supervised/phase3/driver.py` | 749 | 429 | 611 |
| `supervised/supplementary.py` | 888 | 246 | 394 |
| `supervised/period_rule.py` | 548 | 235 | 364 |
| `eventset/epochs.py` | 398 | 159 | 264 |
| `eventset/matching.py` | 388 | 182 | 262 |
| `eventset/index.py` | 294 | 160 | 221 |
| `scripts/study1_supplementaries_run.py` | 312 | 150 | 192 |
| `eventset/plan.py` | 190 | 92 | 122 |
| `controls/period_gate.py` | 154 | 55 | 102 |
| `eventset/admission.py` | 129 | 62 | 73 |
| `eventset/sets.py` | 45 | 16 | 21 |
| `eventset/__init__.py` | 7 | 1 | 0 |

Mirror tests (14 files, 6,273 added lines): `controls/test_period_gate.py`, `eventset/test_admission.py`, `eventset/test_epochs.py`, `eventset/test_index.py`, `eventset/test_index_unpack.py`, `eventset/test_matching.py`, `eventset/test_matching_epochs.py`, `eventset/test_plan.py`, `eventset/test_sets.py`, `supervised/phase3/test_driver.py`, `supervised/phase3/test_driver_strata.py`, `supervised/test_period_rule.py`, `supervised/test_supplementaries_run.py`, `supervised/test_supplementary.py`.

#### Round 13: Phase 4 (3,426 plan lines)

Slots pinned with it: `phase4-enrichment`.

| file | added | executed | plan lines |
|---|---|---|---|
| `controls/phase4_run.py` | 1,829 | 807 | 1,383 |
| `controls/phase4_arms.py` | 1,727 | 608 | 1,241 |
| `scripts/study1_phase4_run.py` | 358 | 172 | 221 |
| `controls/runners/phase4_anomaly_scan.py` | 228 | 47 | 151 |
| `scripts/study1_phase4_arms.py` | 250 | 98 | 135 |
| `controls/phase4_control_run.py` | 189 | 51 | 134 |
| `anomaly/scan.py` | 104 | 27 | 65 |
| `controls/runners/phase4_enrichment_control.py` | 84 | 25 | 57 |
| `controls/phase4_scan_run.py` | 30 | 12 | 29 |
| `controls/__init__.py` | 19 | 5 | 10 |

Mirror tests (9 files, 5,523 added lines): `anomaly/test_scan.py`, `anomaly/test_scan_features_seam.py`, `controls/runners/test_phase4_anomaly_scan.py`, `controls/runners/test_phase4_enrichment_control.py`, `controls/test_phase4_arms.py`, `controls/test_phase4_control_run.py`, `controls/test_phase4_run.py`, `controls/test_phase4_run_driver.py`, `controls/test_phase4_scan_run.py`.

#### Round 14: Phase 5 (2,379 plan lines)

| file | added | executed | plan lines |
|---|---|---|---|
| `network/phase5.py` | 1,020 | 386 | 829 |
| `network/lagged.py` | 746 | 259 | 510 |
| `network/phase5_run.py` | 653 | 313 | 464 |
| `network/inputs.py` | 376 | 139 | 260 |
| `scripts/study1_phase5_run.py` | 270 | 105 | 162 |
| `network/period.py` | 227 | 85 | 154 |
| `network/matrix.py` | 17 | 2 | 0 |

Mirror tests (8 files, 3,980 added lines): `network/test_inputs.py`, `network/test_lagged.py`, `network/test_matrix.py`, `network/test_period.py`, `network/test_phase5.py`, `network/test_phase5_era_match.py`, `network/test_phase5_run.py`, `network/test_phase5_zero_variance.py`.

## 10. Method and its limits

1. **Coverage sees only what tests run, on test inputs.** A branch no test takes is not "executed". The plan reads such branches anyway, because it counts whole functions. A function reached only through an untaken branch is counted when it is one hop from executed code; two or more hops away, only the transitive figure holds it (about 180 lines, not in the plan).
2. **The static graph resolves by name.** It follows imports, re-exports, nested definitions, `self`/`cls`, `Class.attr` and module chains. It misses dynamic dispatch (`getattr`, callables passed in tables or callbacks) except where that dispatch executed. The unique-method-name heuristic was computed and used in no count.
3. **Spawned pool workers are attributed from an environment variable.** It holds the parent's last entry label. If the parent left that context before the worker ran, the worker's lines go to the wrong entry, which can only over-count. 3,380 executed added lines ran only in workers.
4. **Harness scripts count only through `main`'s `size` and `task` steps.** Their tests call the step functions directly, so the period harness's steps were added statically (472 lines). The central harness's one-hop set was trimmed of three other steps' builders by name (133 lines). Its `compose`, `compose_followup` and `crn_check`, which the static split could not separate, stay in round 10 (172 lines).
5. **Scripts that tests launch as subprocesses are not measured.** Coverage's subprocess patching broke its data under xdist (job `1711055`), so it was turned off. A test that runs `python scripts/...` contributes nothing, and its script's lines count only if other tests reach them.
6. **The X producers are beyond the brief's list.** They are included because the gate and the composer read their verdicts. Without them the plan loses 4 files and about 960 executed lines, chiefly in rounds 9 and 13 (`mask_family_validation.py`, `controls/phase4_arms.py`).
7. **Measurement-only code was removed where it could be told apart.** That covers two scripts, by the lines reached only from them, and §6.8.6's pilot, by function (218 lines). §9.5's pilot shares functions with the real run and stays in round 7.
8. **Not every suite ran.** `tests/anomaly`, `tests/audit` and `tests/study2` were not run. 15 tests were skipped, among them 6 that need the 465-event calendar (`test_period_tree_driver.py`) and 1 that needs the GPW raster. Lines only they would reach are not counted. On the path, `anomaly/` has 104 added lines and `audit/` 228.
9. **Module-level lines run at import.** "Executed" therefore includes 2,462 import-time lines. Plan lines count module-level code but not docstrings, comments, imports or blank lines (16,810).
10. **Added lines come from `git diff -U0 -M c36e23f9 d17d4f41`.** A changed line counts as added, and a deletion does not count.
11. **Mirror tests are matched by name in the mirrored directory** (`tests/<pkg>/test_<stem>[_*].py`; any directory for a script's tests). A test of a module filed under another name is missed. The tests that drive the path through an entry context are a wider set: 142 files, 76,580 added lines.
12. **The base is `c36e23f9`, not midnight on 2026-11-10.** 430 lines of `src/` and `scripts/` landed that day before the base. Almost all are in chunk 1's files: `test_d.py` 195, `paths/window.py` 78, `combination.py` 72, `test_a.py` 39, `test_b.py` 29. They fall outside the count by the choice of base. Chunk 1's lenses 4–6 read them after they landed; lenses 7 and 8 have not. Round 1 reaches them only through its slots' campaigns.

The scratch tools are a coverage plugin, a static index, the analysis, and the round builder. They live in the agent's job directory, are not committed, and are not needed to read this plan.
