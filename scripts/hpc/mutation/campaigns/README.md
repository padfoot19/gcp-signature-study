# Chunk-campaign task scripts, as deployed

The per-stage PBS scripts each chunk mutation campaign actually ran, copied from Atlas
(`~/mutxfer_<name>/`, `~/mut_c2.pbs`) byte for byte on 2026-09-23. They are records, not
templates: each pins its own clone, commit and output directory.

They are committed because a campaign's rate depends on selection parameters — the coverage
map, `GCPSIG_MAX_COVERING_TESTS`, the budget — that until now lived only in prose, and the
prose was wrong at least once: `l2/` chunk 2's record did not say its mutants ran at the
default cap of 8 (`docs/study2_l2_diagnostics.md`, 2026-09-13 third entry, corrected
2026-09-23). `campaign_parallel.pbs` runs the three stages of one campaign as one job.

The `acq1`, `acq2` and `cr1` jobs run the packer from a deployed copy, `~/hpc-packers/`, not from
their clone. Its three files — `pack_parallel.sh`, `pack_parallel.pbs`,
`campaign_parallel.pbs` — were checked byte-identical to commit `9797fee` on 2026-09-23 (md5
`418e0224…`, `15943be1…`, `9ec9b664…`), so what ran is pinned by that commit, not by
whatever the repository holds now.

**Reading these campaigns' results:** their clones predate the harness fixes of
2026-09-23. Score them with the current `report.py`, which rescores a kill with no output
(`unrun`) and a collection-error kill (`error`) from the record, and flags timeouts whose
selection had a directory appended.

| campaign | commit | stages here | cap |
|---|---|---|---|
| `acq1` — Study-2 `acquisition/` chunk 1 | `f6656e4` | covmap, merge + baseline, mutants | lifted (`=0`) |
| `acq2` — Study-2 `acquisition/` chunk 2 | `e3e6591` | covmap, merge + baseline, mutants | lifted (`=0`) |
| `l2c2` — `l2/` chunk 2 | `9e8de70` | mutants only | **default 8** |
| `cr1` — `controls/runners/` chunk 1 | `a7076a3` | covmap, merge + baseline, mutants (16 shards, 64 GB for 16 cores) | lifted (`=0`) |
| `cr2` — `controls/runners/` chunk 2 (`aggregator.py`, 464 mutants) | `933c39d` | covmap, merge + baseline, mutants (16 shards, 24 GB for 16 cores, `--timeout 7200`) | lifted (`=0`) |
| `cr3` — `controls/runners/` chunk 3 (`uniformity.py`, `xor_ablation.py`, 197 mutants) | `a48a90e` | covmap, merge + baseline, mutants (16 shards, 24 GB for 16 cores, `--timeout 7200`) | lifted (`=0`) |
| `cr4` — `controls/runners/` chunk 4 (`event_set_calibration.py` whole, and the lines of five modules no earlier campaign mutated; 1,067 mutants) | `c9b41f2` | covmap (`--timeout 14400`), merge + baseline, mutants (16 shards, 32 GB for 16 cores, `--timeout 7200`) | lifted (`=0`) |
| `cr4b` — `cr4` re-run, regenerated at the fix (1,079 mutants: `cr4`'s scope plus the §6.8.4 magnitude lines registered 2026-10-01) | `818059d` | as `cr4` | lifted (`=0`) |
| `cr5` — `controls/runners/` chunk 5 (the four §7.6/§7.8 modules whole, and `uniformity.py`'s lines since `a48a90e`; 795 mutants) | `240a324` | covmap (`--timeout 14400`), merge + baseline, mutants (16 shards, 32 GB for 16 cores, `--timeout 7200`) | lifted (`=0`) |
| `cr6` — `controls/runners/` chunk 6 (the two Phase-4 runner modules whole; the lines added to `aggregator.py` and `calibration_utils.py` since `818059d`, and to `phase4_control_run.py` and `phase4_scan_run.py` since `60d1e06`; 579 mutants) | `159eaa4` | as `cr5` | lifted (`=0`) |
| `s2anomaly` — `study2/gdelt/anomaly/` (572 mutants; run on the workstation, see its README) | `7605da2` | covmap (22 test files), baseline, mutants (6 local shards, `--timeout 1200`) | lifted (`=0`) |
| `refetch` — the GDELT re-fetch round's surface, lines added since `1ea6539` (229 mutants; run on the workstation, see its README) | `852d5b5` | covmap (126 test files, 4 shards), baseline, mutants (4 local shards, `--timeout 5400`) | lifted (`=0`) |
| `ctlrest` — the rest of `controls/`, all three chunks' surface whole, and the lines the round added to `aggregator.py`, `power_sweep.py`, `outcome.py` and `phase4_enrichment_control.py` (2,025 mutants) | `0316745` | covmap (`--timeout 14400`), merge + baseline, mutants (16 shards, 64 GB for 16 cores, `--timeout 7200`) | lifted (`=0`) |

Not retained anywhere: `l2/` chunk 1's scripts (its record states the cap was lifted, and
every covering set there was 7, so the cap could not bite), and every campaign run on the
laptop — `alternatives/`, `audit/`, `network/`, `streaming/` chunks 1–2, Study-1
`acquisition/` chunk 3 — whose commands were not recorded.

**Interpreter shim, added 2026-09-25.** `acq1`'s first run (`1011275`) failed its selection
baseline, 1 of 1,719 tests, so no mutant ran; the gate did what it is for. The failing test,
`tests/study2/gdelt/l2/test_main.py::test_the_pbs_driver_finalizes_a_checkpoint_after_the_l1_tree_is_purged`,
drives `scripts/hpc/l2/run_l2.pbs` with `VENV=$REPO/.venv`, and the pinned clones have no venv of their
own; they run from `~/gcpsig-mut-env`. `acq2`'s selection did not include the test. Each of
`~/gcpsig-mut-acq1` and `~/gcpsig-mut-cr1` now has a one-line `.venv/bin/python` that execs
`~/gcpsig-mut-env/bin/python`: a wrapper, never a symlink, in a gitignored directory, so both clones
stay at their pinned commits with a clean tree. The failed test passes in the `acq1` clone with it. `acq1` was resubmitted
with identical parameters as `1011982`; the failed run's logs are kept at
`/hpctmp/$USER/mutation_acq1/logs/campaign_1011275_baseline_failed`. The test itself now passes the
running interpreter (`sys.prefix`), so later clones need no shim.

**The shim did not reach the mutants (found 2026-09-25, scoring `1011982`).** It let the selection
baseline pass because the baseline runs *in the clone*. The mutants run in `run_slice`'s working
copy, which copies the clone with `.venv` in `COPY_IGNORE`, so there the driver test still failed
for every mutant that selected it. That selection could therefore never survive: 157 `acq1`
mutants selected the test; 126 were killed by another test first, 28 errored at import, and for
**three** the driver test was the only failure, so their `killed` is the environment's. Those
three are re-run in `acq1/rerun_venv_acq1.pbs` (`1012154`): a clone at `f6656e4` plus
`ba7353d`'s one-line fix to the test, nothing else, running `f6656e4`'s own harness. `cr1` and
`acq2` are unaffected — neither selection includes the test (checked in both `baseline_tests.txt`).

Two facts learned while finding this, both measured:
- **pytest does not run the selection in the order given.** It collects by directory, so the
  recorded `tests` list is not the execution order, and `run_slice._cap`'s proximity ranking
  orders nothing. For `span.py:62:25` the list starts with `test_acquire.py`, whose
  `test_parse_utc_handles_naive_and_aware` kills the mutant (replayed at `f6656e4`); pytest ran it
  1,420th, and `-x` stopped at the driver test, 717th — the record's "1 failed, 715 passed,
  1 xfailed" is exactly the 716 before it.
- **`acq2`'s 18 timeouts are budget, not hangs.** Each ran a 9-, 17- or 20-file selection with the
  slow streaming tests and stopped at 2,400 s; the slowest decided mutant took 2,362 s. They are
  re-run at 7,200 s in `acq2/rerun_timeouts_acq2.pbs` (`1012173[]`), same clone and harness.
  **All eighteen decided, all survived** (4,348–6,846 s; `docs/study2_acquisition_diagnostics.md`
  2026-09-26). `acq1`'s three environment kills timed out again at 7,200 s (`1012211`); at HEAD all
  three are killed by named tests.

**`cr1` decided 124 of its 496 mutants (`1011899`, found 2026-09-25).** The job exited 1 after
8 h 52 min. **12 of its 16 mutant shards refused before running anything** (`run_slice` exit 3):
each shard's unmutated control, which runs its first mutant's selection, exceeded the 2,400 s
budget. Those selections were 22 or 9 test paths, and the merge stage's selection baseline over the
whole 22-path union took 6,607 s unmutated on one core. The refusal is the harness working: no kill
was manufactured.

The four shards that ran (7, 13–15) scored 89 killed, 21 survived and 14 timeouts. **Every one of
those 14 was a 16-path selection, stopped at 2,400–2,432 s;** the slowest kill took 1,219 s. So the
386 undecided mutants (372 unrun, 14 timed out) are undecided because of the budget.

They are re-run in `cr1/rerun_cr1.pbs` (`1012217`) at `--timeout 14400`, 2.2× the whole union's
unmutated time. The clone, harness, covmap and cap are the same. The mutants are re-bucketed into 16
shards balanced by selection size, each in the campaign's original order, and run as one 16-core
parallel pack from `~/hpc-packers/a7076a3/` (md5-identical to the clone's packer). The shards, the
pack file and the task script were md5-verified on arrival, and the output is
`/hpctmp/$USER/mutation_cr1/rerun/`. Score the 124 and the re-run together, with the current
`report.py`.

**`cr2` (`1012389`, submitted 2026-09-26).** The chunk-2 campaign runs at `--timeout 7200` from the start: cr1's 2,400 s budget let 12 of 16 shards' unmutated controls overrun (above). Its clone is `~/gcpsig-mut-cr2`: a local clone of `~/gcpsig-mut-cr1` advanced to `933c39d` from an incremental bundle (`a7076a3..933c39d`), with a clean tree. The packer is `~/hpc-packers/933c39d/`, md5-identical to the `9797fee` copies. The bundle, mutant list and stage scripts were md5-verified on arrival (`~/mutxfer_cr2/transfer.md5`).

**`cr3` (`1012846`, submitted 2026-09-27).** The chunk-3 campaign covers `uniformity.py` (109 mutants) and `xor_ablation.py` (88), generated at `a48a90e`, the commit that closed chunk 3's eighth lens. Two of the 197 are hand-written: the rate conjunct's exact binomial is replaced by its normal and its Poisson approximation (`uniformity.py:768:h1`, `:h2`), carried from round 7, where the normal one had passed both suites. Both are killed locally. All 197 were apply- and compile-checked against an archive of `a48a90e`. The clone is `~/gcpsig-mut-cr3`: a local clone of `~/gcpsig-mut-cr2` advanced from an incremental bundle (`933c39d..a48a90e`), with a clean tree. The packer is `~/hpc-packers/a48a90e/`, taken from `a48a90e`. Its `pack_parallel.sh` and `campaign_parallel.pbs` are md5-identical to `933c39d`'s. `pack_parallel.pbs` differs by `37a57d7`'s comment, and the campaign does not run it. The bundle, mutant list, stage scripts and packer were md5-verified on arrival (`~/mutxfer_cr3/transfer.md5`, `~/hpc-packers/a48a90e/packer.md5`). `test_phase4_control_run.py`, which fails outside a git checkout, imports neither module; check that the merged `baseline_tests.txt` does not contain it before scoring.

**`1012846` stopped at the coverage map (2026-09-28), and no mutant ran.** 13 of 16 shards completed. In each of shards 7, 11 and 14, one slow file timed out under coverage at `covmap.py`'s default 3,600 s: `tests/controls/runners/test_phase4_anomaly_scan.py`, `tests/audit/test_mutation_scoring.py` and `tests/anomaly/test_scan.py`. The campaign stopped there, as it should. The first of the three imports the aggregator, which imports `uniformity`, so it can cover chunk-3 import-time lines and cannot be skipped. **Re-run as `1012960`** with `cr3/covmap_cr3_rerun.pbs`, which is `covmap_cr3.pbs` plus `--timeout 14400`. The shards resume and skip what they measured; the merge, baseline and mutant stages are unchanged. The first run's logs are kept at `mutation_cr3/logs_1012846_covmap_timeouts`.

**`cr1`'s survivors replayed at HEAD (`1012464`, 2026-09-26).** `cr1` is scored at 71.3 % at `a7076a3` (346 of 485 decided; 139 survived, 9 unreached, 2 errors). `power_sweep.py` changed after `a7076a3`, and the survivors took 49 core-hours to decide there, so the 144 whose code still exists (135 survivors and 9 unreached) were remapped to `933c39d` by a line-level diff (144 of 144 pass `apply_mutant`'s span check) and are replayed in `cr1/replay_head_cr1.pbs` on the `cr2` clone. Each runs against `933c39d`'s covering set from `cr2`'s merged coverage map, at `--timeout 7200`. The four survivors on lines chunk 1's round-8 L2 rewrote (`48c0010`) are excluded as code changed since.

**`1012464` result (2026-09-27): 60 of 144 decided, 30 killed and 30 survived.** 7 of its 12 shards refused.
- **Shards 0, 10 and 11:** their unmutated control failed one `test_aggregator` test. `_run_amended` spawns a fresh interpreter with `timeout=120`, and on a node running 12 pytest processes the import alone overran it. The timeout is now 1,800 s.
- **Shards 1–4:** `_verdict.py`'s unmutated covering selection overran the 7,200 s budget.

**The 30 survivors, adjudicated at HEAD:**
- **12 closed by new tests**, each replayed and killed:
  - `_verdict.py:249–250`: `capture_output`/`text` flipped. The git test now builds its own repository, because rooted at the test file it failed in a copy that is not a checkout.
  - `power_sweep.py:561`: the target grid guard.
  - `:1196`, `:1326` and `:1332`: a failed verdict carries a reason, and the threshold reason exists exactly when there is no threshold.
  - `:1255`, `:1257` ×2, `:1289` and `:1290`: exact boundary cells.
  - `:1541`: `var` → `std`, killed by the ratio identity on equal draws. Its measured effect was 1–4 %, not equivalent.
- **18 declined or equivalent:**
  - `check` and `timeout` in `_resolve_git_commit`: a failure yields empty stdout, which becomes the sentinel.
  - `:1123`: already recorded as equivalent.
  - `:1199`, `:2092` and `:2264`: reason-text numbers.
  - `:1351` ×2: a prose-only reason branch.
  - `:1520`–`:1521` ×4: the proxy's sample length and seed tag, arbitrary constants that only a change-detector could pin.
  - `:1753` and `:1817` ×4: the `generate_state(1)[0]` family.
  - `:2229`: the clamp, since `_paired_var_num` = d·n − e² ≥ 0 in integers.

**The 84 undecided** (shards 0–4, 10, 11) are decided locally, each replayed against its module's own test files at HEAD first. Only those that survive there need the full covering set.

**The 84, decided locally (2026-09-27).** Each was remapped `933c39d` → HEAD by a line-level diff (84 of 84 mapped, and `apply_mutant`'s span check passed on each). The unmutated controls passed.
- **Pass 1**, the module's own test files: 13 killed, 71 survived.
- **Pass 2**, the covering set from `cr2`'s coverage map plus the module files: 1 more killed.
- **The 40 function-body survivors:**
  - **14 closed** by new tests, each replayed and killed:
    - `_verdict.py:153`: the type guard before the path checks;
    - `power_sweep.py:537`: one path a side is refused before any cell;
    - `:1251–1254` and `:1291`: spectral boundaries at exactly the minimum and the tolerance;
    - `:1599`: the grid-floor boundary;
    - `:1685`: the mean MMD², checked at n = 2;
    - `:2111`: the top power exactly at the Type-I bound is uninformative;
    - `:2160`: empty paired outcomes are refused;
    - `:2209` ×2: an off-lattice far pair is not tied;
    - `:2309`: an off-grid target does not pass.
  - **26 equivalent or declined:**
    - `_verdict:185` ×3: JSON layout, semantically identical and deterministic either way;
    - `:1312`, `:1314`, `:1320` ×2, `:1351–1353` ×6: reason prose, since a failed verdict already carries a reason;
    - `:1522` ×2: the proxy's seed tag;
    - `:1534`, `:1537`, `:1668` ×2 each, and `:1898`: the `generate_state` family;
    - `:2164`–`:2165`: `strict=True` behind an explicit length check;
    - `:2209` `<`: an exact float boundary that lattice inputs never reach;
    - `:2274`: a branch the loop makes unreachable.
- **Pass 3**, the 30 import-time survivors: module constants, decorators and signature defaults. Coverage attributes an import-time line to whichever test first imported the module, so those covering sets are unreliable; the `B=10_000` default at `:1028` survived pass 2 though the source-reading floor ratchet pins it. Each is re-run against all 38 test files that import the modules.
- **Result:** 4 killed, all by the floor-wiring ratchet: the `B=10_000` defaults at `:425` and `:1028`, ±1 each.
- **Of the 26 survivors:**
  - **3 closed by frozen-contract tests:** `_verdict:73`, `:298` and `:1607`.
  - **4 equivalent:** `:1863`, `_PHASE5_WINDOW_START`. Phase 5 never reads `t_start`; it is metadata.
  - **19 declined:** the legacy runners' unregistered defaults:
    - `:190` and `:205` (selection and target magnitudes);
    - `:216` ×3 (`DEFAULT_REALISTIC_RHO`);
    - `:241`, `:247`, `:267` and `:278` (the per-window Outcome-8 grid, variance scale and cuts);
    - `:420`, `:426` ×2 and `:427` ×2 (`run_power_sweep`);
    - `:1027` ×2, `:1029` ×2 and `:1030` (`run_outcome8_control`).

    Nothing outside `power_sweep` reads them, and the lock-in gate ignores both runners' verdicts. Pinning them would only detect change.
- **A hazard found on the way:** `tests/controls/test_phase4_control_run.py::TestRunProvenance::test_a_record_names_its_commit_host_timing_and_the_workers_memory` asserts a 40-hex `git_head`. In a copy that is not a git checkout it reads `'unknown'`, and it failed pass 3's control. It was deselected there. It belongs to another session's surface, so it is flagged, not edited. It is the same class as the `test_verdict` git test fixed in `107befc`.

**`cr1` at HEAD, all 144 undecided-at-`a7076a3` mutants:**

| outcome | count |
|---|---|
| killed at HEAD by existing tests | 48 |
| closed by new tests | 29 |
| equivalent or declined, with a reason each | 67 |
| **total** | **144** |

The four survivors on lines `48c0010` rewrote were excluded earlier as code changed since. **Chunk 1's campaign is adjudicated, and chunk 1 closes.**

**`cr3` scored (`1012960`, finished 2026-09-28): 87.3 %, 172 of 197 decided, 25 survived.** The re-run's coverage map completed at `--timeout 14400`; the merged `baseline_tests.txt` holds 8 files and not `test_phase4_control_run.py`. Scored with the current `report.py` against the campaign's mutant list: `uniformity.py` 84.4 % (92/109), `xor_ablation.py` 90.9 % (80/88). Both hand-written rate-conjunct mutants (`uniformity.py:768:h1`, `:h2`, the normal and Poisson approximations) were killed.

**The 25 survivors, adjudicated at HEAD (`a4932c4`, 2026-09-30).** Each was remapped `a48a90e` → HEAD by a line-level diff (25 of 25 mapped; `apply_mutant`'s span check passed on each) and replayed against the four files that exercise the modules — `test_uniformity`, `test_xor_ablation`, `test_aggregator`, `test_era_uniformity` — after an unmutated control (595 passed). All 25 survived there. The slow Phase-4 files, which import `uniformity` only through the aggregator, were not run; they exercise none of these lines.
- **3 closed by new tests**, each replayed against them and killed:
  - `uniformity.py:134` and `:730`: `frozen=True` → `False` on `UniformityResult` and `TypeIRateCheck` (frozen-contract tests, as chunk 1's);
  - `:769`: `p > alpha` → `>=`. For n ≤ 5,000 the only binomial tail exactly equal to 0.05 is one replicate that rejects, which the test pins.
- **22 equivalent or declined:**
  - `uniformity.py:623` ×2, `:716` ×2; `xor_ablation.py:579` ×2, `:684` ×2, `:709` ×2: the `generate_state(1)[0]` family;
  - `uniformity.py:234`, `:235`, `:350`, `:351`, ×2 each: the null controls' window counts, defaults nothing registers and the gate does not audit (§6.8.2 reads the tuning set's real windows); pinning them would only detect change;
  - `uniformity.py:417`: the date guard's `or` → `and`. A pair with exactly one non-date is still refused as `TypeError`, by the order comparison on the next line, before the Test-A arm. One-sided cases were added to the test anyway; they pin the refusal, not the operator;
  - `:762`: `arr.size == 0` → `== -1`. An empty stream then reaches `scipy.stats.binomtest`, which raises the same `ValueError` at n = 0;
  - `xor_ablation.py:171`: the substrate seed label 1 → 2. Any label distinct from the other gives an independent stream, and distinctness is pinned;
  - `:651`: `< alpha` → `<=`. At the registered B = 10,000, (b + 1)/10,001 never equals 0.05.

| outcome at HEAD | count |
|---|---|
| killed by the campaign at `a48a90e` | 172 |
| closed by new tests | 3 |
| equivalent or declined, with a reason each | 22 |
| **total** | **197** |

**Chunk 3's campaign is adjudicated, and chunk 3 closes.**

**`cr4` (`1014025`, submitted 2026-09-30).** The chunk-4 campaign, generated at `c9b41f2`, the commit that closed chunk 4's eighth lens. It covers `event_set_calibration.py` whole (816 mutants), and, for the first time, the lines no earlier campaign mutated: those added to `aggregator.py` since `cr2`'s `933c39d` (129), to `_verdict.py`, `power_sweep.py` and `calibration_utils.py` since `cr1`'s `a7076a3` (30, 32, 56), and to `xor_ablation.py` since `cr3`'s `a48a90e` (4; `uniformity.py` has none). A mutant is kept when any line of its span is an added line of `git diff -U0 <base> c9b41f2`. All 1,067 were apply- and compile-checked with `run_slice.apply_mutant` against an archive of `c9b41f2`, every file restored byte-identical after. The clone is `~/gcpsig-mut-cr4`: a local clone of `~/gcpsig-mut-cr3` advanced from an incremental bundle (`a48a90e..main` at `c9b41f2`), clean, with no `.venv`. The packer is `~/hpc-packers/a48a90e/`, whose `pack_parallel.sh` and `campaign_parallel.pbs` are md5-identical to `c9b41f2`'s. The bundle, mutant list and stage scripts were md5-verified on arrival (`~/mutxfer_cr4/transfer.md5`), and the harness self-check passed on the login node (unmutated → survived, wrong value → killed). The coverage map runs at `--timeout 14400` from the start, `cr3`'s first run having stopped at the default. 32 GB rather than 24 GB: the event-set tests run the §6.8.7 and Phase-5 engines. Check that the merged `baseline_tests.txt` does not contain `test_phase4_control_run.py` before scoring.

**`1014025` refused 15 of 16 shards (2026-10-01); re-run as `cr4b`.** The coverage map, merge and selection baseline completed (1,816 passed, 2 xfailed, 25 test paths). In the mutant stage, 15 shards' unmutated controls then failed on one test, `tests/controls/test_phase4_control_run.py::TestRunProvenance::test_a_record_names_its_commit_host_timing_and_the_workers_memory`, which asserted a 40-hex `git_head` and so failed in `run_slice`'s working copies, which carry no `.git`. The baseline passed because it runs in the clone, which has one: the hazard `cr3`'s entry named. Each such shard refused, as the gate is built to, and no kill was manufactured. Shard 3's first selection did not include the test, so it ran its 67 mutants; any of them whose selection included the test could have been scored `killed` by the environment, so its results are not scored. The test now compares `git_head` with an independent `git rev-parse HEAD` where the code lives, or the `"unknown"` sentinel outside a checkout (`818059d`), verified failing before and passing after in a copy without `.git`. Before `cr4b` was submitted, the whole 25-file selection union was run locally in a copy without `.git`, at `818059d`, with BLAS at one thread: every file passed (the Phase-4 file 34 of 34). The first run's directory is `/hpctmp/$USER/mutation_cr4`, kept.

**`cr4b` (`1014108`, submitted 2026-10-01).** Regenerated at `818059d` under `cr4`'s scope rule (bases unchanged), so it also mutates the §6.8.4 magnitude lines registered in `6a4734a`: 1,079 mutants (`event_set_calibration.py` 816, `aggregator.py` 129, `calibration_utils.py` 56, `power_sweep.py` 32, `_verdict.py` 30, `xor_ablation.py` 16), all apply- and compile-checked against an archive of `818059d`. The clone is `~/gcpsig-mut-cr4b`, a local clone of `~/gcpsig-mut-cr4` advanced from a bundle (`c9b41f2..main` at `818059d`), clean; the packer is still `~/hpc-packers/a48a90e/`. Bundle, mutant list and stage scripts md5-verified on arrival (`~/mutxfer_cr4b/transfer.md5`); the self-check passed on the login node. 16 cores, 32 GB, 120 h, logs under `/hpctmp/$USER/mutation_cr4b/logs`.

**`cr4b` scored (`1014108`, finished 2026-10-02): 84.5 %, 907 of 1,073 decided, 166 survived.** All 16 shards wrote, 1,079 records for 1,079 mutants; the merged `baseline_tests.txt` holds 25 files, `test_phase4_control_run.py` among them (the test fixed in `818059d` passed). Scored with the current `report.py` against the campaign's mutant list. By module: `power_sweep.py` 68.8 % (22/32), `event_set_calibration.py` 83.3 % (679/815), `_verdict.py` 83.3 % (25/30), `aggregator.py` 90.6 % (115/127), `calibration_utils.py` 94.3 % (50/53), `xor_ablation.py` 100 % (16/16). Five errors (a module-level mutant breaking a test file's import) and one mutant no test reaches.

**The 172 undecided, adjudicated at HEAD (2026-10-02).** Each was remapped `818059d` → HEAD by a line-level diff (172 of 172 on unchanged lines; `apply_mutant`'s span check passed on each).
- **Pass 1**, each module's own test file at `ee7137c`, four copies: 3 killed (the `calibration_utils` import errors, now caught by its own tests), 2 still break their module's import (detected), 167 survived (the 166 survivors and the unreached one).
- **Pass 2**, at `568eb22`, each survivor against the covering files of `cr4b`'s coverage map that changed since `818059d` (only those can decide it differently): 153 run, none killed; 14 had no changed covering file, so the campaign's result stands.
- **54 closed by new tests**, each replayed against them and killed:
  - the 13 result records' `frozen=True` (a frozen-contract test);
  - `_aggregate_point`'s summaries (9): the median Test-A MMD, the share medians and their degenerate count, the summary-power order, D⁽²⁾'s count, its strict `<`, and its all-or-none rule, from four hand-built replicates;
  - the three set-level writers' `allow_overwrite=False` default;
  - §6.8.3's gate in `assemble_event_set_result` (4): the target itself passes, just below fails, a non-monotone curve fails;
  - entry boundaries (11), shown without running a replicate by a spy on the replicate runner: one replicate and two eggs admitted, zero and odd refused, across the Outcome-8 twin, the battery, the selection, the threshold and the orchestrator; and the Outcome-8 dual grid out of order, which the main curve had run before;
  - the orchestrator with Phase 5 never crossing (no floor stage) and one Test-C replicate (3, with the selection's binomial SEs, 2);
  - `_rebuild`'s `strict=True` on a fixed pair;
  - the gate's `_phase5_floor_undefined` on malformed curves (5) and `_d2_powers`' bound (1);
  - `_harness_informative` at zero replicates; `replicates_for_step_allowance`'s tolerance check.
- **113 equivalent or declined, with a reason each:**
  - worker count and serial/pool routing (18): per-replicate seeds, and 1-against-2-worker equality is pinned;
  - spec fields that only key the seed or add outputs nothing reads (14): `c_phi=1.0` in the selection and threshold specs, `with_phase5` / `with_triples` / `B=1` where the stage reads neither;
  - an index or axis on a 1-D, one-element or symmetric object (12);
  - exact grid-point lookup tolerances (9);
  - message prose, with `passed` computed separately, and an exact-binomial level no tail equals (9);
  - `SeedSequence` prefix determinism (8);
  - redundant guards whose curve refuses first, before any replicate (6, among them the Outcome-8 replicate guard pass 3 found redundant);
  - JSON formatting and the git timeout (5);
  - chunk sizes, which bound memory only (4);
  - `run_bracket_curve` defaults every caller passes (4);
  - the final curve at c = 1, which is pass 1's own call (4);
  - a one-level permutation p invariant to c, and D⁽²⁾ set on both arms together (3);
  - `strict=True` on equal-length zips (3);
  - the remaining 14 singletons and pairs: arm slots moved to unused values (distinctness is the contract, pinned); a default the assembler always passes; `n = 1` below every count floor beside the median rule; a warning emitted either way; unscaled weights of 1; the retired whole-window path with D⁽²⁾; a clamp that never binds; a fixed pair of one type; a length mismatch raising inside a guarded `try`; and `_check_blocking_gates`' `and` → `or`, which a probe showed changes no lock-in decision, only adding a message to records the gate already refuses.

| outcome at HEAD | count |
|---|---|
| killed by the campaign at `818059d` | 907 |
| killed at HEAD by pass 1 (former import errors) | 3 |
| still breaking their module's import (detected) | 2 |
| closed by new tests | 54 |
| equivalent or declined, with a reason each | 113 |
| **total** | **1,079** |

The one mutant no test reached at `818059d` is reached at HEAD by `test_aggregator.py` and is among the 113. **Chunk 4's campaign is adjudicated, and chunk 4 closes.**

**`cr5` (`1014587`, submitted 2026-10-01).** The chunk-5 campaign, generated at `240a324`, the commit that closed chunk 5's eighth lens. It covers 795 mutants:
- `era_uniformity.py` whole (380);
- `level_locus_verification.py` whole (190);
- `level_locus_persistence_verification.py` whole (136);
- `lag_structure_verification.py` whole (87);
- the lines of `uniformity.py` added since `cr3`'s `a48a90e` (2: `null_stream_rule`, round 5). A mutant is kept when any line of its span is an added line of `git diff -U0 a48a90e 240a324`.

`supervised/level_locus.py` and `supervised/test_b.py`, which chunk 5 also changed, are not `controls/runners/` and are left to a `supervised/` campaign.

All 795 mutants were apply- and compile-checked with `run_slice.apply_mutant` against an archive of `240a324`, every file restored byte-identical after.

**Before submission, the selection-union hazard `cr4` hit was checked.** Every test file under `tests/controls`, `tests/supervised`, `tests/audit` and `tests/paths` (54 files, a superset of any selection these mutants can make) passed in a copy of `240a324` without `.git`, with BLAS at one thread: 2,759 passed, one skipped (`test_cross_library.py`, its optional library absent).

**Setup on Atlas:**
- The clone is `~/gcpsig-mut-cr5`: a local clone of `~/gcpsig-mut-cr4b` advanced from a bundle (`818059d..main` at `240a324`), clean, with no `.venv`.
- The packer is still `~/hpc-packers/a48a90e/`, md5-identical to `240a324`'s `pack_parallel.sh` and `campaign_parallel.pbs`.
- The bundle, mutant list and stage scripts were md5-verified on arrival (`~/mutxfer_cr5/transfer.md5`).
- The harness self-check passed on the login node: unmutated → survived, wrong value → killed.
- 16 cores, 32 GB, 120 h, logs under `/hpctmp/$USER/mutation_cr5/logs`.

It runs beside `cr4b` (`1014108`); their mutated files are disjoint.

**`cr5` scored (`1014587`, finished 2026-10-02): 80.5 %, 627 of 779 decided, 152 survived.**
- All 16 covmap and mutant shards exited 0, writing 795 records for 795 mutants.
- The merged `baseline_tests.txt` holds 13 files, `test_phase4_control_run.py` not among them; the baseline passed (1,290 passed, 1 xfailed).
- Scored with the current `report.py` against the campaign's mutant list: 627 killed, 152 survived, 7 `unrun`, 5 errors, 2 timeouts, 2 with no covering test (both in `era_uniformity.py`).
- By module: `lag_structure_verification.py` 73.8 % (62/84), `era_uniformity.py` 79.3 % (291/367), `level_locus_persistence_verification.py` 80.9 % (110/136), `level_locus_verification.py` 85.8 % (163/190).
- **Adjudication at HEAD is owed**; chunk 5 closes when it is done.

**`cr6` (`1015051`, submitted 2026-10-02).** The chunk-6 campaign, generated at `159eaa4`, the commit that closed chunk 6's eighth lens. It covers 579 mutants:
- `phase4_enrichment_control.py` whole (382);
- `phase4_anomaly_scan.py` whole (23);
- the lines added to `aggregator.py` since `cr4b`'s `818059d` (98);
- the lines added to `calibration_utils.py` since `818059d` (11);
- the lines this chunk's rounds added to `phase4_control_run.py` (61) and `phase4_scan_run.py` (4) since it opened at `60d1e06`. No campaign had mutated either module.

`uniformity.py`'s six lines since `cr5`'s `240a324` are an import and a call, and yield no mutant. `anomaly/enrichment.py`, `supervised/outcome.py` and `config.py`, which chunk 6 also changed, are left to their own surfaces' campaigns, as `cr5` left `supervised/`. A mutant is kept when any line of its span is an added line of `git diff -U0 <base> 159eaa4`. All 579 were apply- and compile-checked with `run_slice.apply_mutant` against an archive of `159eaa4`, every file restored byte-identical after.

**Before submission, the selection union was run without `.git`.** The run covered every test file under `tests/controls`, `tests/supervised`, `tests/audit` and `tests/paths`, plus the files elsewhere that import `gcpsig.controls`: 61 files, a superset of any selection these mutants can make. It ran in a copy of `159eaa4` without `.git`, with BLAS at one thread. Result: 3,186 passed, xfails only, and one skip (`test_cross_library.py`, its optional library absent).

**Setup on Atlas:**
- The clone is `~/gcpsig-mut-cr6`: a local clone of `~/gcpsig-mut-cr5` advanced from a bundle (`240a324..main` at `159eaa4`), clean, with no `.venv`.
- The packer is still `~/hpc-packers/a48a90e/`, md5-identical to `159eaa4`'s `pack_parallel.sh` and `campaign_parallel.pbs`.
- The bundle, mutant list and stage scripts were md5-verified on arrival (`~/mutxfer_cr6/transfer.md5`).
- The harness self-check passed on the login node: unmutated → survived, wrong value → killed.
- 16 cores, 32 GB, 120 h, logs under `/hpctmp/$USER/mutation_cr6/logs`.

When scoring, score as equivalent what round 8 named: `tod_amplitude` on normal scores; fidelity's `<` → `<=` and Outcome 5's `>` → `>=` (Q is continuous); and the type-I block's `count < 0` conjunct.

**`cr5` adjudicated at HEAD (2026-10-06).** All 168 undecided mutants (152 survived, 7 unrun, 5 errors, 2 timeouts, 2 unreached) were replayed against their module's own test file at the working tree that adds the closing tests. Each pytest ran under a 3 GB address-space cap and a 600-s timeout, so a runaway mutant failed fast rather than being OOM-killed with the copy left mutated, as two were in a first attempt.
- **Remapping.** The four chunk-5 modules are unchanged since `240a324`. `uniformity.py`'s two mutants moved one line and were remapped by a line diff. The four on `run_era_uniformity_check`'s `depth`/`sub_window_tau` defaults sit on lines this adjudication changed: the defaults now read `HEADLINE_DEPTH` and `SUBPATH_TAU_HEADLINE`, the literals they re-typed, so those mutants no longer exist.
- **Decided at HEAD:** the campaign's unrun and error mutants were environment failures, mostly out of memory with 16 shards on 32 GB. Six are killed. Two (`era_uniformity.py:610`) hang the suite, which never completes: detected.
- **74 closed by new tests**, each replayed and killed:
  - every result record's `frozen=True` (14, in the five modules);
  - the three verification harnesses' reported numbers, which no test had read: the lag SEs and lag-1/lag-2 correlation against the Test-B result's own covariance (captured); levels 1–5 of the level and share lists; `summarise_cell` by hand (live strictly above zero, the persistent share at 0.5 inclusive, the NaN-skipping median, z = contrast / SE, the per-level median share); and each verdict summarising every planned cell;
  - the factor-AR generator against its documented construction, draw for draw (the sign flips and `g[0]` variants are equal in law);
  - the within-egg AR draw's `(T, windows, eggs)` axis order;
  - the era module: the audit's row check against a pool as wide as the event count; a zero-baseline epoch merging rather than raising; the era check's α range with a reason, where the registered-configuration audit had refused α = 1.0 first; the synthetic epochs refusing an empty or zero scale and no replicate *before any window is drawn* (a zero scale had been refused later, by the generator, masking the guard); the seed they are given; a unit-scale era drawing the binomial null; and the harness's mean era-match share.
- **82 equivalent or declined, with a reason each:**
  - seed keys and stream derivation (26: `generate_state(n)[0]` prefixes, digest sizes and salts; distinctness is pinned, and the pinned runs' redraw is re-derived from their records);
  - the exploratory scenario harness's geometry, `B`, replicate, `alpha` and worker defaults (13; none registered, each recorded run states its geometry);
  - the empty-eras path (8: an empty set ends in the MMD's n ≥ 2 refusal whatever its width);
  - the synthetic-epoch test helper's defaults and the spec fields it never reads (16);
  - message prose (5);
  - the rest (14): an index on a 1-D or square array, or a one-element list; NumPy reading `reshape(-2)` as `-1`; a strict comparison at an exact zero of a continuous total; `B_SHARES`, which moves no recorded quantity (its own comment); a default every caller passes; and worker routing (one and two workers give equal results, pinned).

| `cr5` outcome at HEAD | count |
|---|---|
| killed by the campaign at `240a324` | 627 |
| decided at HEAD (former unrun or error) | 6 |
| detected: the suite hangs | 2 |
| removed by the one-owner change | 4 |
| closed by new tests | 74 |
| equivalent or declined, with a reason each | 82 |
| **total** | **795** |

**Chunk 5's campaign is adjudicated, and chunk 5 closes.**

**`cr6` scored (`1015051`, finished 2026-10-03): 74.1 %, 413 of 557 decided, 144 survived.**
- All 16 covmap and mutant shards exited 0. The merged `baseline_tests.txt` holds `test_phase4_control_run.py`, which is in scope and passed the no-`.git` union first; the baseline passed (1,485 passed, 1 xfailed).
- Scored with the current `report.py` against the campaign's mutant list (md5 `c78da96a…`, as transferred). 19 are collection or import errors, each a mutant that breaks a module-level constant or guard so the test file cannot load: detected. 3 sit on lines no test reached (the gate's re-derivation's `return False` branches).
- By module: `phase4_enrichment_control.py` 71.2 % (264/371), `aggregator.py` 71.6 % (68/95), `phase4_anomaly_scan.py` 78.3 % (18/23), `phase4_control_run.py` 93.2 % (55/59).

**`cr6` adjudicated at HEAD (2026-10-06).** The modules are unchanged since `159eaa4`, and no test file changed between `159eaa4` and HEAD. Every survivor had passed its full covering set, so only the closing tests can decide it differently, and each of the 147 survivors and unreached mutants was replayed against them alone (same cap and timeout).
- **67 closed by new tests**, each replayed and killed:
  - the gate's re-derivation of (a): seventeen malformed cells, each reading as failed and never as passed or an exception, with a mirror of valid edges (an arm of one replicate, zero rejections);
  - the incomplete-record test asserting the demotion its rank implies;
  - every result record's `frozen=True` (9);
  - recall's three SEs;
  - the null-rate tolerance at one replicate;
  - an arm's rate;
  - an event starting on the main set's first second;
  - an empty replicate range as an empty block;
  - positions at the grid's edges, including an event straddling its end, against the aggregate's rule;
  - the central window clipped at the grid's start;
  - an asymmetric multi-window run keeping its shape and time of day (event 7 is symmetric, so a mirrored run passed);
  - a run with nowhere to go dropped;
  - recall's two-position buffer against a brute-force dilation (captured);
  - the positive block's event mask (captured);
  - only the ToD placement reading the diurnal structure;
  - power exactly at 0.80 reaching the target;
  - the ToD amplitude on a hand-built field (mean, not median; half the range);
  - a full 40-hex commit;
  - the writer refusing to overwrite by default;
  - the re-fit tolerance pinned at the amendment's 1e-12, and a fit whose largest coefficient is negative.
- **80 equivalent or declined, with a reason each:**
  - seed-stream keys (10; distinctness pinned, values re-derived from the Atlas records by sha);
  - strict against non-strict on a continuous or off-lattice quantity (8);
  - `failure_reason` prose and message slices (10; nothing reads `failure_reason`, and `passed` is computed apart);
  - placement draws shifted by one position or draw, the same in law (6), and the draw cap (2);
  - (b)'s magnitude grids (8; code-only, recorded in the Atlas run's plan, which composition refuses to mix);
  - non-record stand-ins that any wrong count reads as failed (7);
  - a rank that keeps the order, or ties two demoting values (4);
  - field defaults always set, and min's default over arms composition requires (6);
  - clips that never bind for an event inside the grid (3);
  - `run_phase4_enrichment_control`, which has no production caller while the production path is pinned (4);
  - the rest (12): NumPy reading `reshape(-2)` as `-1`; an empty or one-window run (none exists); `count < -1` against `np.empty(-1)`'s own refusal; `binomial_fail_at`'s unreachable tail element; `max(0, n)` for n ≥ 1; the default `"record"` source; a sub-second midpoint convention; `isclose`'s tolerance on a sum of three; the buffer from k = 2, which covers the positions one away of runs at least three long.

| `cr6` outcome at HEAD | count |
|---|---|
| killed by the campaign at `159eaa4` | 413 |
| detected: a collection or import error | 19 |
| closed by new tests | 67 |
| equivalent or declined, with a reason each | 80 |
| **total** | **579** |

**Chunk 6's campaign is adjudicated, and chunk 6 closes.** With it every chunk of `controls/runners/` is closed.

**`ctlrest` (`1031066`, submitted 2026-10-30).** The surface's one campaign, as the owner's reduced roster set it: after lenses 1–6 of chunk 1 and 1–3 of chunks 2 and 3, before each chunk's vacuity and linear lenses. Generated at `8a93f37`; the clone is `0316745`, which changes tests only (`git diff 8a93f37 0316745 -- src scripts` is empty). It covers 2,025 mutants: `synthetic.py` 370, `phase4_knn_archives.py` 296, `phase4_fields.py` 288, `phase4_control_run.py` 235, `phase4_scan_run.py` 219, `genuineness.py` 154, `runners/genuineness_validation.py` 134, `calibration_utils.py` 115, `genuineness_control.py` 93, `anchor.py` 53, whole; and from the lines the round added since `9757d6f`, `aggregator.py` 36, `power_sweep.py` 18, `outcome.py` 8, `phase4_enrichment_control.py` 6. A mutant is kept when any line of its span was added.

**Before submission, the selection union was run without `.git`,** on a `git archive` copy at `8a93f37`: `tests/controls`, `tests/supervised`, `tests/audit`, `tests/paths` and the seven other files importing `gcpsig.controls`, 3,886 passed and 9 failed in 21 min on 6 workers. The nine read git, and would have refused the shards as one test refused 15 of 16 of `cr4`'s, so `0316745` fixes them: three scan-run tests stub the commit, and six submit-wrapper tests skip without a clone's git state. All nine re-run clean in the copy.

**Setup on Atlas:**
- The clone is `~/gcpsig-mut-ctlrest`, from a full bundle (74.6 MB), clean, with no `.venv`. A bundle, not a push: nothing went to GitHub.
- The packer is `~/hpc-packers/a48a90e/`, md5-identical to `0316745`'s `pack_parallel.sh` and `campaign_parallel.pbs`.
- The bundle, mutant list and stage scripts were md5-verified on arrival (`~/mutxfer_ctlrest/transfer.md5`).
- The harness self-check passed on the login node: unmutated → survived, wrong value → killed.
- 16 cores, 64 GB, 240 h, logs under `/hpctmp/$USER/mutation_ctlrest/logs`. 64 GB because `cr5`'s unrun mutants were out of memory at 32 GB. Submitted at 120 h and raised with `qalter` while queued: 3.5 times `cr6`'s mutants, and `run_slice.py` does not resume.

**`ctlrest` scored (`1031066`, finished 2026-11-03): 78.0 %, 1,525 of 1,956 decided, 431 survived.** It queued 2.8 days and ran 13.2 h of its 240, at 22 GB of 64, exit 0, every shard's 126–127 mutants recorded. The selection baseline passed on the compute node first: 3,497 passed, 5 xfailed, in 74 min, over the union of 2,025 selections (692 of them a single test file, the largest 54).
- **Undecided, 69.** 64 errors: 47 a test file that failed to import and 17 a fixture raising at collection, each a module-level constant or a guard the mutant made raise, so the suite failed loudly. 3 timeouts, all `phase4_scan_run.py:402`, the condition that sends a scan to the fork pool. 2 lines no test reaches, `phase4_scan_run.py:732` (a mismatch append) and `synthetic.py:1225` (a writer's `close`).
- **By module,** worst first: `runners/genuineness_validation.py` 64.9 %, `anchor.py` 66.7 %, `genuineness.py` and `genuineness_control.py` 68.8 %, `phase4_scan_run.py` and `synthetic.py` 75.8 %, `phase4_knn_archives.py` 80.4 %, `phase4_control_run.py` 82.0 %, `calibration_utils.py` 84.0 %, `phase4_fields.py` 85.2 %; the round's lines elsewhere 94–100 %. Constants carry 296 of the 431 survivors.
- **Kept off purgeable scratch:** the results and the baseline log are copied to `~/mutxfer_ctlrest/` on Atlas. The 431 survivors are adjudicated next, each replayed at HEAD, before the vacuity and linear lenses.

**`ctlrest` adjudicated at HEAD (2026-11-05).** `src/` is unchanged since `0316745` (`git diff 0316745 -- src` is empty), so only the round's new tests can decide a survivor differently. All 436 survivors, timeouts and unreached mutants were replayed against the 11 test files the adjudication changed. Selection used the campaign's coverage map, filtered to those files, plus each module's mirror, which `run_slice.py` always adds. An unmutated control of all 11 files passed first: 1,364 passed, 1 deselected.
- **Each pytest ran under a 3 GB address-space cap,** as `cr5`'s adjudication did, so a runaway mutant fails fast.
- **One test is deselected:** `test_phase4_fields.py::TestBursts::test_burst_windows_carry_up_to_the_full_excess`.
  - Unmutated, it peaks at 6.4 GB RSS, from `_burst_window_fraction`'s per-second arrays at 3,000 days. This 7.8 GB workstation cannot hold it beside a second shard.
  - It cannot change a verdict. It and its helper are AST-identical to `0316745`'s, it is seeded, and every survivor passed it there.
  - It is what sent six `phase4_fields.py` mutants to the kernel's OOM killer in a first attempt. I misread those at first as runaway mutants. Four of the six are killed under the cap, and two survive in the `distribution` class.
- **Three attempts.** WSL restarted twice, and each restart wiped `/tmp` with the attempt's state. The third attempt ran resumably from a durable directory, on 3 shards for 4.5 h, and its verdicts are the record.
- **The coverage map predates the new tests.** A line it does not list is selected by its module's file entry and scored `no_tests` if it survives. So `synthetic.py:1225` reads `no_tests`, although `test_a_failed_year_leaves_no_partial_file` reaches it: dropping the next line's `unlink` fails that test. The map also misses lines run only inside fork-pool workers. `phase4_knn_archives.py:384`, the field writer, was one; both its mutants are killed by a test writing fields into a new directory.
- **195 closed by new tests:**
  - **Counts.** 189 survivors and the unreached `phase4_scan_run.py:732` were killed in the replay. `synthetic.py:1111` (the emitter's `parents=True`) was killed by a test written after it, and the two on `phase4_fields.py:176` by one chunk 2's linear lens prompted, and the two on `genuineness.py:293` and `:294` by one chunk 3's prompted.
  - **By module:** `genuineness.py` 29, `runners/genuineness_validation.py`, `phase4_knn_archives.py` and `phase4_fields.py` 27 each, `synthetic.py` 25, `phase4_scan_run.py` 21, `phase4_control_run.py` 20, `calibration_utils.py` 7, `genuineness_control.py` 6, `anchor.py` 5, `aggregator.py` 1.
  - **The gaps they close:**
    - the leap rule, never tested on a century year (1900, 2000 and 2100 beside 2003 and 2004);
    - the kNN archive's `window_z`, `knn_scores`, per-day lag and `archive_scores`, tested only against the module's own consistency, now against hand-written oracles (brute-force distances, numpy's SVD, the recursion written out);
    - the validation runner's statistic, leave-outs, `n` and shift sign, now against `unbiased_mmd_squared_from_grams` and leave-one-out oracles;
    - the production task table (75 stage-1 tasks and 8 stage-2, the time-of-day placement last), now pinned;
    - the planted-seconds digest, now shown to change with a day's date and its seconds;
    - the sliver's size where tied mass straddles the tertile edge, and the leverage ranking where every term competes;
    - an emitter second with no egg reporting, and an egg offline all day;
    - two anchors within 1e-9 of each other, both kept;
    - boundaries across the surface: thresholds hit exactly, one replicate, one window, one strength.
  - **One of my own tests passed for the wrong reason.** The kNN lag test ran from day 1 of four, where the mutated slice `[first_day : first_day - n_days]` wraps to `[1:-1]` and lands on the right two days. It now starts on day 2, and day 1 carries its own lag.
- **238 equivalent or declined, with a reason each** (`ctlrest/adjudication.tsv`):
  - invariance 88: an index of a one-element block, a pool against its serial loop, a chunk size, a ranking under a shift common to every window;
  - frozen 37: no code assigns to a frozen record;
  - default 22: argument defaults every production caller overrides, or build geometries whose recorded claims hold at the neighbouring values;
  - message 15: text only, and the type is what callers branch on;
  - arbitrary 14: a tolerance, threshold or stream id with room to spare;
  - copy 11: `astype`'s copy flag on results nothing mutates;
  - strict-zip 9: `zip` strictness on equal-length sequences;
  - floor 8: a continuous quantity exactly at its threshold, measure-zero;
  - label 6: a subset's display name, which no rule reads;
  - symmetric 5: a zero-mean Gaussian negated;
  - distribution 5: a burst moved by a second in spans of days;
  - prefix 2 and format 4: a generator's stream past the values read, and JSON indentation;
  - redundant 3: another check raises the same type;
  - the rest 9: metadata 2, kw-only 2, gc-close 2, and sizing, unused and posix 1 each.
- **3 hangs.** The three `phase4_scan_run.py:402` timeouts send `workers=1` to the fork pool, and the suite hangs past 1,800 s here and 7,200 s on Atlas. That is detection, kept out of the rate as the campaign kept it.

| `ctlrest` outcome at HEAD | count |
|---|---|
| killed by the campaign at `0316745` | 1,525 |
| detected: a collection or import error | 64 |
| detected: a hang | 3 |
| closed by new tests | 195 |
| equivalent or declined, with a reason each | 238 |
| **total** | **2,025** |

**87.9 % after the new tests** (1,720 of 1,957 decided), from 78.0 %. *(This read 191 closed, 242 declined and 87.7 % at `6c8dfaf`. Chunk 2's linear lens found the two `prefix` reasons on `phase4_fields.py:176` false: the holdout, structure and placement read that generator next, so one more draw moved every replicate's, and a test now kills both. Chunk 3's found two `invariance` reasons on `genuineness.py:293` and `:294` false in float64: a common term multiplied by m(m-1) or mn instead of divided is coarser than the leverage spread, and a test now kills both; and three `default` reasons on `genuineness_control.py` untrue as stated, now rewritten with what was measured.)* Equivalent mutants stay in the denominator, as in `s2clustering`'s 90.6 %. By module, worst first:
- `genuineness_control.py` 75.3 % (was 68.8);
- `anchor.py` 80.6 % (66.7);
- `synthetic.py` 82.6 % (75.8);
- `phase4_scan_run.py` 85.2 % (75.8);
- `runners/genuineness_validation.py` 85.5 % (64.9);
- `genuineness.py` 89.4 % (68.8);
- `phase4_knn_archives.py` 89.5 % (80.4);
- `phase4_control_run.py` and `calibration_utils.py` 90.6 %;
- `phase4_fields.py` 95.2 %;
- the round's lines elsewhere 94–100 %.

No `src/` defect was found: every gap was in the tests. **The campaign is adjudicated.** Each chunk's vacuity and linear lenses follow.

**`endcamp`, the end-of-review campaign (2026-12-10 to 2026-12-15).** Study 1's one campaign over the deciding functions of the 33 verdict slots (`docs/commitment_registry.yaml`, `coverage.verdict_surface`) and their callees: 2,194 mutants at `9c36b411`. The scripts that ran it are `campaign_vanda.pbs` and `campaign_split_vanda.sh`, one directory up.

- **Where it ran.** On Vanda: coverage `1744645`, merge, self-check and baseline `1748229`, mutants `1748230` (10 h 47 m on 64 cores). An earlier start on Atlas, and a first merge on Vanda that filled the disk (`1746004`), were superseded; no result of theirs is used.
- **The tree has no `.git`.** The harness runs a copy, so tests that call git fail in it. 97 were deselected for the campaign (`end_campaign_pytest.args`), and 103 for the replays at `33103226` (`end_campaign_pytest_33103226.args`). Deselecting can only lose a kill, never make one.
- **As scored:** 1,843 killed, 284 survived, 29 timed out at 2 h, 22 errors, 16 with no covering test.
- **Eight of those kills were false.** `test_polynomial_feature_harnesses.py` and `test_battery_calibration_background.py` each loaded the battery-calibration script and replaced the other's module, so a fork pool could not pickle its worker, in the order the harness runs the files but not in the suite's. One test then failed on unmutated code. Found because seven of the timeouts' re-runs refused at their control. Fixed in `c25a49a2`. Every other kill's test covers the line it killed, checked against the coverage map.
- **Adjudicated in five batches:** the 300 survivors and no-test mutants (A to D), then the 25 still undecided after the 29 timeouts, the 22 errors and the 8 false kills were run again (E).
- **82 were gaps in the tests; none was a defect in `src/`.** 48 could change a verdict and 34 only a record. 75 are closed, each shown to fail with its mutant and pass without it. 7 are declined: 6 would need an assertion on message text, and 1 (`phase4_anomaly_scan.py:597`) needs a continuous statistic exactly at its threshold (`ctlrest`'s `floor`).
- **The replays at `33103226`:** all 73 gaps batches A to D closed, and 18 mutants that only git-dependent tests had killed, are killed by tests that need no `.git` (Vanda `1753827`, 91 of 91). Batch E's two, and a nineteenth of the second kind, were replayed by hand.

| `endcamp` outcome at `a76405fb` | count |
|---|---|
| killed by the campaign at `9c36b411`, false kills taken out | 1,835 |
| killed when run again, by tests batches A to D added | 9 |
| killed by new tests that need no `.git` (a git-dependent test alone killed them before) | 19 |
| closed by new tests | 75 |
| killed in the suite, not in the harness: by a git-dependent test (4) or an audit that reads source (2) | 6 |
| detected: the mutant breaks an import or a test's collection | 22 |
| detected: the mutant loops for ever | 3 |
| not a gap, with a reason each | 218 |
| declined, with a reason each | 7 |
| **total** | **2,194** |

The 218: invariance 99, message 67, unreachable 18, default 17, arbitrary 9, other 8 (a recorded field nothing reads, or the demotions file's JSON format). **89.6 %** of the decided mutants are killed (1,944 of 2,169), from 86.6 % as run, the false kills taken out (1,835 of 2,119). `endcamp/adjudication.tsv` has a row for each of the 359 the campaign did not kill, or killed falsely.

**What it does not show.** A kill is one of the three conditions for pinning a slot; the others are an independent oracle and a degenerate-input battery (`docs/verdict_surface_audit_2026-11-09.md`). Mutation cannot see a guard that was never written.
