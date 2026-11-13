# `supervised/` — review, opened 2026-11-10

The first round over Study 1's decision layer since August. It is scoped by the verdict surface,
not by the directory: the verdict-surface audit (`docs/verdict_surface_audit_2026-11-09.md`) found
nine of its slots one criterion short and in this package, and the round's goal is to pin them.

| slot | what it lacks (the audit) |
|---|---|
| zone-test-a, zone-test-b, zone-test-c, zone-phase5-joint-rbf | a mutation campaign; the degenerate-input checks this round opened with |
| combined-verdict | a campaign; the same checks |
| test-d-robustness | a campaign |
| named-outcome | a whole-module campaign |
| level-locus | a campaign: `cr5` left it "to a `supervised/` campaign", which never ran |
| lag-reading | a campaign, and a named oracle |

Pinning them would take the ceiling from 24 to 15. It would not make them run on the archive: the
zones' effect inputs (`s1-zone-effect-inputs`), Test C's label-permutation p and the §7.7 overlay
are building, not review, and are out of this round.

Classes are `E<class> · <stake> · <latent|actual>` (`docs/finding_taxonomy.md`,
`docs/review_process.md` §5a).

## The surface

**9,039 lines (4,539 src, 4,500 tests) at `99b9b92`, in three chunks by dependency, leaves first.**
Chunk 2's modules import Test B's result (`level_locus`, `lag_structure`, `outcome`), so its seams
lens reads a producer chunk 1 has settled.

| chunk | files | lines |
|---|---|---|
| 1 | `test_a.py` (376), `test_b.py` (704), `test_d.py` (402); `test_test_a.py` (361), `test_test_b.py` (1,215), `test_test_d.py` (604) | 3,662 |
| 2 | `combination.py` (290), `level_locus.py` (268), `lag_structure.py` (176), `outcome.py` (596); `test_combination.py` (337), `test_level_locus.py` (416), `test_level_locus_parity_script.py` (72), `test_lag_structure.py` (204), `test_outcome.py` (1,032) | 3,391 |
| 3 (deferred) | `test_c.py` (572), `__init__.py` (155); `test_test_c.py` (857), `conftest.py` (193), `test_features_entries.py` (178), `test_no_experimenter_statistic.py` (31) | 1,986 |

Chunk 1 is about 160 lines over budget; its linear lens takes two passes if one cannot cover it.
**Chunk 3 waits** for Test C's replacement interval (`s1-test-c-calibrated-interval`) and its
label-permutation p (`s1-test-c-label-permutation`). Reading it now would read code about to change.

## Preconditions, computed before spending

| lens | chunk 1 | chunk 2 |
|---|---|---|
| 1 commitments | fires: §6.1, §6.2 and §6.4 name Tests A, B and D | fires: §7.1, §7.2, §7.4, §7.6 and §7.8-C2 |
| 2 claims, 3 invariants, 4 seams | always | always |
| 5 reuse | fires: `event_set_calibration.fast_linear_level_permutation_test` re-derives Test B's per-level statistic for speed | fires: the aggregator's `_OUTCOME_NAMES` restates `BaseOutcome`'s outcomes |
| 6 conformance | fires: Test B's max-statistic (Westfall–Young) family-wise p is absent from `docs/test_provenance_audit.md` §12.1 | does not fire: the rules are the protocol's own, and the one numerical method, the lag excesses' covariance, is in §12.1 (Welch 1947; James 1954) |
| mutation harness | one campaign over chunks 1 and 2, after their lenses 1–6, as the owner set the last round's roster (`44022c0`) | |
| 7 vacuity, 8 linear | after the campaign | after the campaign |

15 lens passes and one campaign. Atlas is shared with Study 2's jobs and Vanda's scheduler has
been down since 2026-11-09, so the campaign runs on whichever answers when it is due.

## Ledgers that have adjudicated this surface

`docs/phase3_diagnostics.md` (Tests A–D's design decisions, including Test C's interval),
`docs/phase6_diagnostics.md` (the §7.6 and §7.8-C2 measurements, the 2026-10-10 null rate and its
2026-11-06 and 2026-11-09 re-reads), `docs/preregistration_design_notes.md` (§7.6's and the lag
reading's arguments, Test C's interval measurement), `docs/optimization_ledger.md` (Test A's
engine), `docs/amendments.md`, `docs/commitment_registry.yaml`, the 2026-08 test-provenance
audit's campaign (`supervised` 45 of 69 detected, before `outcome.py`, `level_locus.py` and
`lag_structure.py` existed), and the verdict-surface audit. No round has a write-up for this
package as a surface.

## Opening fix (`99b9b92`)

The audit's three probe faults, all in `combination.py`, fixed before any lens so every lens reads
the fixed code:

| # | finding | class | disposition |
|---|---|---|---|
| X1 | `zone_of` read a NaN p as a clean null, p = −0.5 as a clean rejection and p = 1.7 as a clean null, and took a string `"False"` for a flag | `E3 · verdict · latent` [M] | refuses a p outside [0, 1] or not a number, and a flag not a bool; a NumPy bool is a bool |
| X2 | `combined_verdict` compared by identity: strings for three clean rejections read Inconclusive, `window_robust="no"` read robust | `E3 · verdict · latent` [M] | refuses a zone not a `Zone` and a flag not a bool |
| X3 | `final_verdict` let a strong rejection given as a string stand without §7.3's downgrade | `E3 · verdict · latent` [M] | refuses a verdict not a `Verdict` |

12 of 13 revert checks fail the new tests. The 13th was redundant: `math.isfinite` beside the
chained range check, which is False for NaN and both infinities. It is removed.

## Chunk 1, lens 1: commitments (2026-11-10, at `7561dc1`)

The protocol → code pass over Tests A, B and D. It did not re-derive the 2026-10-07
reconciliations of §6.1, §6.2 and §6.4; it followed every amendment since into the surface and
asked whether each commitment is composed into a production path. Seven findings: one E1 for the
owner, every other one re-run before it was adopted. The two mechanism probes reproduced exactly:
a re-slice of the §8 exclusion arm shows 135 out-of-bound values at every start shift and
68 / 102 / 168 / 202 at the four durations, and Test D's unperturbed p at `RNG_SEED` is 0.4239
against a direct Test A call's 0.4364 on the same features.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | **Test B's §7.2 zone p had no producer.** §7.2 zones Test B on "max-statistic (Westfall–Young) permutation p across levels"; `TestBResult` carried per-level adjusted p-values and the permutation maxima, and nothing in `src/` reduced them to one p. The one reduction was a dated measurement's own (`study1_protocol_null_rate.py`'s `p_maxstat`), which recorded 1,350 Outcome-2 replicates under it against 1,379 under Bonferroni. Since amendment 2026-11-06 Test B's zone is read on every run | `E2 · verdict · latent` | `TestBResult.max_statistic_p_value`, the smallest adjusted p, pinned against a direct count of the permutation maxima at three fixtures whose largest observed level is 4, 3 and 1 and where the largest adjusted, smallest unadjusted and Bonferroni p all differ from it. Registered `s1-test-b-zone-p` (implemented, unwired: the Phase-3 run is post-lock) |
| K2 | **Test D compared against its own second draw of Test A.** §6.4 reads "the Test A result", the run §7.2 zones; at an explicit seed the unperturbed run took a spawned child seed, so its p was a second draw whose band can differ from the headline's near a cut-off, where the 2026-10-07 measurement puts the §9.2 threshold at T = 900 | `E2 · verdict · latent` [M] | the unperturbed run takes the caller's seed itself; the perturbations keep their streams. Pinned against a direct Test A call at `None`, `RNG_SEED` and 7. No recorded number moves: no script calls `run_test_d`, and the one recorded Test D run (`phase3_diagnostics.md` 2026-05-09) predates the sub-path feature |
| K3 | **No rule for a perturbed window §4.5, §4.2 or §4.3 would not admit.** §4.5 excludes an event with zero matches from the headline contrast, §4.2 one with more than 30% null trials; §6.4 says nothing of a perturbation that does either, or that crosses a split boundary. The code stops: a factory returning no baselines for one perturbed window of one event raises `ValueError`, so Test D, and with it §7.2's combined verdict, has no value | `E1 · verdict · latent` [A] | **owner: the registered rules admit each perturbed window** (amendment 2026-11-10, second entry; option 1 of 4). Built: below |
| K4 | **Test D's perturbations dropped §8's out-of-bound exclusion arm.** `build_window` reads the primary, so `Window.with_start_offset` and `with_duration_scale` returned an exclusion run's perturbations with the out-of-bound trials back in: on the arm, twelve perturbations read trials the unperturbed run had removed. `excluded_eggs` was carried and pinned; this flag was not | `E2 · number · latent` [M] | both re-slices keep the parent's arm (`Window._keep_arm`), pinned at the window and through `run_test_d` by a spy on the factory, for the arm and the primary |
| K5 | **§11's seed rule for the Phase-3 tests.** `s1-rng-seed-scope` read `implemented`, wired into the aggregator, which reads no Phase-3 result; Test A, B and D results record no seed, so nothing downstream can show a headline drew from `RNG_SEED` | `E5 · record · actual` | registered `s1-phase3-tests-draw-from-rng-seed` (implemented, unwired; the seed echo is owed with the Phase-3 runner), and `s1-rng-seed-scope`'s note names the unwired half |
| K6 | **§5.1's whole-window echo**, "computed and reported", had no entry, and its producers' docstrings say nothing confirmatory calls them | `E4 · record · latent` | registered `s1-whole-window-echo-report` (implemented, unwired); its statistic and its place under §12.1 are left open in the note |
| K7 | **Cascades that stopped short:** `test_d.py` listed four §4.5 criteria, not five; a Test D test's docstring and the 2026-05-09 diagnostics table described start-anchored durations; `s1-test-b-fwer-fallback` said §10 was unreconciled; `test_a.py` called Test D "next chunk" | `E5 · record · actual` | corrected; the diagnostics table carries a dated note giving the centred windows (arithmetic checked), its verdict standing. Amendment 2026-10-07 (third entry) calls that entry `unaffected` on the strength of its re-run tests; left as written |

**K3, decided and built (2026-11-10).** The owner chose the first of four options: each
perturbed window is admitted by the rules a registered window meets, and an event one would not
admit leaves that perturbation only. The options not taken were dropping the event from all
thirteen runs (Test D's unperturbed run would then differ from the headline's, undoing K2),
counting the perturbation as inconsistent (a data gap near one event would read as a fragile
signal), and keeping the stop (it would need a §10 contingency for a Test D with no value).

- **Order:** §4.3, then §4.2, then §4.5. §4.3 comes first because §4.3 holds the replication set
  out completely, so it is checked on the perturbed span before the window is read.
  `Window.start_offset_span` and `duration_scale_span` give that span, and the re-slices now
  derive theirs from the same methods.
- **§4.2's bar:** `paths.window.exceeds_null_bar`, counted in integers. In float64, 1 − coverage
  reads 0.30000000000000004 for a window exactly 30% null, over the bar it sits on.
- **What the result reports:** `TestDResult.excluded_events` gives each excluded event and the
  rule that excluded it; `baseline_counts` gives the matched-baseline counts.
- **A perturbation that admits no event** stops the run, as a headline contrast with no admitted
  event would.
- **Tests:** 5, through `run_test_d`. One of them stops the event archive on 2014-12-31, so
  reading the 2015 window it must not read would raise.
- **Revert checks:** 10. Nine fail the tests. The tenth, dropping the explicit stop, survived
  because `_run_one_test_a` already refuses an empty event set, so that guard was removed as
  redundant.

**Revert checks for K1, K2 and K4: 16, all failing the new tests.** K1: five wrong reductions (largest adjusted p,
smallest unadjusted, level 1's, level L's, Bonferroni's). K2: the spawned child restored, a seed
off by one, and no seed. K4: the carry dropped, the carry applied to the primary, and the carry
dropped at each re-slice's call site, each against both test files.

**Cut, with reasons, so the next lenses need not re-derive them:** Test D accepts any locked
depth (recorded: §6.4's L = 5 binds the caller); `run_test_a_on_features` does not check T
against the locked set (Test D needs off-grid durations); the RBF arm, the Bonferroni switch and
the c = 0.5 share column (recorded absences); τ_s = 15 cannot be named to Test B (recorded,
`s1-tau15-rung-reading`); `c_phi = 0` into Test B gives NaN shares (E3, for the invariants lens);
`seed=None` gives Test D's thirteen runs common random numbers (not a defect); `test_test_a.py`
exercises only the m = 1 entry (the confirmatory entry is tested in chunk 3's
`test_features_entries.py`; for the vacuity lens).

## Chunk 1, lens 2: claims (2026-11-10, at `0415d08`)

Every claim the surface makes about itself, checked by running it or by enumeration. The surface
included the code this round had added in `paths/window.py` and `config.py`, because a repair's
text is reviewed like new text.

That paid: **three of the eight findings are this round's own.**
- C1 came from the §6.4 wording applied this morning.
- C2 came from the K3 build.
- C5 came from K2's seed change, whose cascade stopped short of a test.

Each finding was re-run before adoption. For C1, C2 and C5, the reviewer's in-memory mutants
(applied by a pytest plugin; no file was edited) each left all 47 of Test D's tests green on
re-run, beside an unmutated control.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | **§6.4's admission paragraph names three rules; the code applies a fourth.** A perturbed window reaching past the last day of the replication set (or before the first of the tuning set) reads no day of any §4.3 set. The text as written ("reads no day of a §4.3 set that its unperturbed window does not read") admits it. The code excludes it under `split_boundary`, which is right in substance: the cleaned archive runs to 2026, past Study 1's span. No test reached the case | `E1 · verdict · latent` [M], this round's own | **owner: reword to what was built** (amendment 2026-11-10, third entry): "no day of a §4.3 set that its unperturbed window does not read, and no day outside all three sets unless its unperturbed window does too". The first reword drafted ("only days of the sets its unperturbed window reads") would have excluded every perturbation of a registered window itself outside the sets, the synthetic fixtures included, and was corrected before it was committed. No code changes. A test pins the case: the archive stops on 2015-12-31, and a read of the 2016 window would raise |
| C2 | **The centring tests read a helper `run_test_d` no longer called.** Since K3, the windows Test D reads come from `_perturb_one`. With them start-anchored, all 47 tests passed, and the registry's "a span diverging from the window read … killed" was false | `E4 · verdict · latent` [M], this round's own | the centring test now goes through `run_test_d`: a factory spy records every window read, against §6.4's list and its centring sentence. The dead `_apply_perturbation` is removed |
| C3 | **"Confirmatory callers must use `run_test_a`, which enforces §5.3's window sizes."** `run_test_a` has no caller. The confirmatory feature entries check no T, so `TestAResult`/`TestBResult.T_seconds`'s "One of `LOCKED_WINDOW_SIZES_SECONDS`" is false: Test D records 30, 45, 75 and 90 s. A test comment said it confirmed "the unchecked path is wired", which its default construction never reaches | `E5 · none · actual` | corrected in five places. Holding the headline to the set is named as the Phase-3 run's (`s1-test-a-reporting-grid`) |
| C4 | **"Asserted across three c and three seeds."** The three-seed sweep compared Test B's levels with its own total, which is their sum by definition. A level weighted 1.1× too heavily passed all nine cases | `E4 · none · actual` [M] | the sweep compares the levels with Test A's statistic. That mutant now fails 12 of 12, up from 3, and `phase3_diagnostics.md` 2026-05-08's sentence is now true |
| C5 | **Test D's seed test: "two different seeds give byte-identical output."** False since K2. The test's assertion was met by the unperturbed stream alone, so the twelve perturbations could drop the supplied seed with every test green | `E4 · none · latent` [M], this round's own | the assertion compares the perturbations' p-values on their own, and the docstring is rewritten. The drop now fails |
| C6 | **"The statistic guard would catch [a non-finite c] only after the permutations."** It fires on the observed statistic, before any permutation | `E5 · none · actual` [M] | corrected |
| C7 | **Test D's test docstrings claimed more than their assertions:** the null test asserts only "not below 0.005", and at ±60 s and ±300 s the signal is wholly inside the window, not partly | `E4 · none · actual` | corrected |
| C8 | **`persistence_share` "2/3 for a window-long shift".** Its population value is (τ_s − 1)/τ_s: 2/3 at τ_s = 3, 14/15 on the τ_s = 15 rung (measured 0.679 and 0.939). §7.6 reads only τ_s = 3 | `E5 · none · actual` [M] | corrected |

Also fixed from the cut list:
- The K2 figures (0.4239 against 0.4364) now name the probe they came from, not the test's
  fixture.
- `_PERTURBATIONS`' order comment is corrected.
- `run_test_d`'s Raises says a perturbation admitting fewer than two events stops the run, since
  the unbiased MMD² needs two.

**Revert checks: 7, all killed.**
- The four mutants above: no archive-edge branch, a start-anchored read, dropped perturbation
  seeds, and the inverted seed switch.
- The centre anchor dropped on the read path and on the span path.
- C4's mis-weighted level.

**Carried:**
- To the invariants lens: on the §8 exclusion arm, `exceeds_null_bar` counts the removed
  out-of-bound trials as null, so a perturbation of the arm can be excluded where the primary's is
  not. Whether a removed out-of-bound trial is a §4.2 "null trial" is undecided: §4.2 says network
  outages, while GCP's handling replaces them with nulls.
- `tests/audit/test_permutation_floor_wiring.py`'s "Test D reaches the engine through
  `_run_test_a_unchecked_window_size`" holds on the whole-window branch only; it is outside the
  surface.
- Test B keeps its own copy of `LOCKED_WINDOW_SIZES_SECONDS`, for the reuse lens.

## Chunk 1, lens 3: invariants (2026-11-10, at `9583672`)

Degenerate inputs at every public entry: 101 of them, at the production seam where it could be
reached (`PseudoArchiveEmitter` → `build_window` → `stack_window_features`). The reviewer's table
of cases that behaved is kept in its report. Five findings, two E1 for the owner. Every probe was
re-run before adoption, and the measurements' seeds were fixed in their scripts before any
replicate.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | **Test D never checked that a window's baselines match it.** Every test factory gave the four duration perturbations the registered window's baselines. §6.1 compares each window size's events with matched baselines of that size, and §6.4's are "freshly matched". The §5.1 feature's spread scales with τ_s/T, so mixing durations breaks the permutation null. Measured at 20 events against 200 baselines on null features (300 draws): ×0.5 against 900-s baselines rejected at p < 0.05 in 14.3 % of draws (4.7 % matched); ×1.5 in 2.3 % (6.0 %) | `E3 · verdict · latent` [M]; record: `phase3_diagnostics.md` 2026-05-09 | Test D refuses a baseline of another duration or §8 arm. The test factories re-slice each baseline with its window (offset, duration, arm), and all 50 tests pass under them, the slow signal, null and fragility tests included. The 2026-05-09 entry carries a dated note: its duration rows ran against 900-s baselines; its verdict rests on start shifts and stands |
| I2 | **On §8's exclusion arm, §4.2's bar counts removed out-of-bound trials as null.** One cell is wrong under either reading: an egg whose every trial is removed stays in `egg_ids`, so its cells count (120/300, excluded), where §4.2 says a silent egg does not. The partial cell is undecided: 50 of 60 s removed for two eggs reads 100/300, excluded if removed trials are §4.2 nulls, admitted if only outages are | `E1 · number · latent` (partial cell); `E3 · number · latent` (whole-window cell) [M] | **owner: the bar reads the primary analysis's cells in both arms** (amendment 2026-11-10, fourth entry). The arm removes trials, not events. `test_d._primary_cells` re-reads a perturbed arm window as the primary at the same span for the bar. Pinned through `run_test_d` at 50 and 60 of 60 s out of bound, and with an outage on the arm. Reachable only through out-of-bound trials; the one real day in the repo has none in 316,950 |
| I3 | **A registered window straddling a §4.3 boundary admits perturbations wholly in the other set.** §6.4's rule compares sets with the unperturbed window, which already reads both | `E1 · record · unreachable` [M] | **owner: recorded as unreachable, no rule.** Measured on the pinned registry snapshot (sha matches): of 498 accepted events, none has a T-window at any T, or a perturbation of one, that reads a set other than its own (`phase3_diagnostics.md` 2026-11-10, §3). A new snapshot would need the count re-run, which `s1-test-d-window-robustness`'s note says |
| I4 | **c ≤ 0 gave Tests A and B a guaranteed clean null.** At c = 0 every statistic is 0 and every p is 1.0 at a 0.5σ shift; `persistence_share` read 0.0 over NaN parts. A negative c gave its absolute value's run. The calibration runners refuse both | `E3 · verdict · unreachable` [M] | one guard, `test_a._require_valid_c`, at both Test A entries and, replacing `_require_finite_c`, both Test B entries |
| I5 | **`_p_value_band(nan)` returned the clean-null band**, where `zone_of` refuses NaN (X1) | `E3 · none · unreachable` | refused outside [0, 1] |

**Revert checks: 14 for I1, I4 and I5, all killed. I2's build: 3, all killed** (the bar read on the
arm's own cells; the arm branch never taken; the primary read at the registered span, not the
perturbed one).
- I1's guard: its duration half, its arm half, and the arm half read on the events alone.
- I4's guard: the c ≤ 0 clause on each test file, < in place of ≤, and each Test A call site.
- I5: each side of the range.

**Cut, with reasons:**
- Duplicate baselines at 2× multiplicity are within two standard errors (measured). The
  2026-05-09 entry's claim that §4.5 guarantees disjoint sets is false and now carries a note.
- Duplicate and mixed-arm event windows: hand-built only.
- An all-null registered window: `s1-high-null-event-exclusion`, a recorded absence.
- `exceeds_null_bar`'s zero-cell branch and the span methods are named by no test, though they are
  reached through `run_test_d`; for the vacuity lens.
- §4.2's delivering-egg denominator steps when a silent egg delivers one trial: as amended
  2026-10-08.
- c = 1e-40 underflow: unreachable.
- A τ named unlike the features' τ: documented.

**For the seams lens:** on the §8 arm, `Window.coverage` and the active-egg count both include
eggs with no valid trial left. The unbuilt §4.5 factory reads both.

## Chunk 1, lens 4: seams (2026-11-11, at `c45118f`, re-checked at `84d33c6`)

The contracts at chunk 1's edges, traced both ways. Upstream are `paths.window`, `paths.features`,
`mmd`, `combination`'s cut-offs and `config`. Downstream are chunk 2's consumers, seven controls
runners, five scripts and 16 registry entries. The other session's commits since `c45118f`
(`442577e`, `da96fe8`, `84d33c6`) change none of chunk 1's files or the producers it reads.

Five findings. Three are E1s, for the owner. Every probe was re-run before adoption.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | **§4.5's "coverage costs precision, not scale" fails for a whole-second outage.** A second no egg reports is imputed to z = 0, so every sub-path holding one has a shrunken second moment. Null baselines at coverage 0.92 (inside ±0.10) with the 8 % as one block of whole seconds made Test A reject 40 of 40 null replicates at p < 0.05 (37 below 0.005). The same 8 % scattered over eggs gave 2 of 40, and the outage in both arms 2 of 40. §7.6 reads the artefact as CORRELATION: level 2 at 0.67, sign-blind, fresh (one replicate). On the one real day in the repository there are no such seconds; its nulls are per-egg | `E1 · number · latent` [M] | **owner: the feature leaves the empty second out, for the whole project** (amendment 2026-11-11, fourth entry). §5.1's feature is the mean over the sub-paths with a reporting egg in every second, through `paths.features.window_feature`, the one route from a window to its feature. A window with none has no feature: Test D leaves its event out of that perturbation, the Phase 4 scan skips and counts it, and a baseline or a registered window with none is refused. Measured on the built feature, 400 replicates (`docs/phase3_diagnostics.md` 2026-11-11): the block outage in one arm reads 0.062 against the old feature's 1.000, the rate with nothing missing, and the linear headline holds its level in every arm. **Left with the owner: precision.** §4.5's coverage bounds cells, not the share of complete sub-paths. With the empty seconds scattered singly through one arm, the RBF report at τ_s = 15 rejects a null in 0.855 to 0.980 of replicates, and in 0.085 to 0.095 at τ_s = 3. *(Corrected 2026-11-11, twice. This row said Study 2 had "recorded real-data results" the remedy would move, and that no recorded synthetic measurement held an empty second. Study 2 has never read generator data: its provider's real run is data-gated, and the "archive outage" its proposal names is GCP's server being down. One recorded measurement holds empty seconds by design, the level-2 figures of amendment 2026-08-25 that §4.5 quotes; the census found no other. And Study 2's proposal already excludes a bin short of a complete 900-second grid, so no scorable bin's object changes.)* |
| S2 | **Test D's "the headline Test A at the headline's seed" held only if the factory replayed the headline's baselines in the headline's order.** The same baselines in another order gave the same statistic and p = 0.0420 against 0.0539, across the 0.05 cut. A factory drawing at random, as §4.5's "drawn at random" invites, gave a different set. K2's oracle built the headline in Test D's own order, so it could not see this | `E2 · verdict · latent` [M] | `run_test_d` takes the headline Test A result (`headline=`, required) and refuses an unperturbed run that differs from it in statistic, p, B, depth, T, c, kernel or sample sizes. The tests compute the headline as the Phase-3 run would, and the refusal tests keep a direct call |
| S3 | **Test D holds the replication set out for the event windows it reads, but not for the baselines the factory returns.** §4.5's ±45-day season has no stated §4.3 bound. A main-set event's same-weekday baseline 35 days later in 2015 was accepted. On the pinned registry snapshot (564 events, the Include column ignored), 6 main-set events reach the replication set within ±45 days under a same-year reading, and every event does under §7.8-D2's cross-year one | `E1 · verdict · latent` [M] | **owner: the pool is the event's own §4.3 set, and the season the day of the year** (amendment 2026-11-11, second entry; §4.5, §7.8-D2, and the proposal's matching paragraph). Test D refuses a baseline reading a set its event's registered window does not; pinned with a December main-set event's baseline 35 days on, beside a same-day control |
| S4 | **On §8's exclusion arm, §4.5's coverage criterion reads the arm's cells.** The out-of-bound flag then changes which events are matched: two eggs out of bound for 20 of 60 s left the arm with no baseline within ±0.10 for one event, excluded under a perturbation and refused when registered, where the primary matched both. Amendment 2026-11-10 (fourth entry) said the flag "never changes which events are analysed"; it routed only §4.2's bar to the primary | `E1 · number · latent` [M] | **owner: §4.5's matching inputs read the primary's cells in both arms** (amendment 2026-11-11, third entry). The factory is asked about the primary analysis's window, and Test D removes the out-of-bound trials from the window and its baselines (`_primary_of`, `_matched_baselines`). Pinned through `run_test_d` with the reviewer's coverage-matching factory, and by a spy on the factory |
| S5 | **Test D refused a baseline of another duration or §8 arm, but not one read under another §4.2 egg exclusion.** A baseline built with Study 2's `frozenset()` opt-out carried egg 100 into the contrast | `E3 · number · latent` [M] | refused, beside I1's two checks |

**Revert checks: 5, all killed.** **S1 built (2026-11-11): 12 more, all killed,** each through a
consumer's own entry point: the bridge dropping the window's flags (in the window, scan and
provider tests), an incomplete sub-path kept, the mean over all m, any for all, the scan
re-raising, Test D's check removed, moved after matching, or read on the arm's cells, the wrong
exception type, and a second needing every egg. The build also found two callers that replace the
feature function at run time, a spy in the uniformity runner's tests and the frozen arms of
`scripts/study1_subpath_origin_defect.py`; both now take the new argument, and the frozen arms
refuse a window with an unreported second. **S3 and S4 built (2026-11-11): 4 more, all killed.** These
are the factory asked about the arm's window, the arm not applied to the baselines, no set check,
and I2's bar read on the arm's own cells after the refactor. These are the headline check not called, the check reduced to
the statistic alone, and the egg-rule check, with I1's arm check re-checked through the new
wrapper.

**The carried questions:**
- **§8's arm and §4.5's inputs.** The active-egg count is already the primary's on the arm, but
  coverage is not; that is S4. Nothing in `src/` reads the arm's coverage today.
- **The permutation-floor gate's roster** is still right: Test D reaches the engine through both
  entries, and both are guarded. Only its comments name the narrower route. That is `E5 · none`,
  outside the surface, and cut.
- **The two `LOCKED_WINDOW_SIZES_SECONDS` copies** are read by disjoint consumers. Test B's copy is
  read only by §6.8.4's whole-window arm. Divergence would move only a verdict the lock-in gate
  refuses. Stake: none.

**Cut:** Phase 5 on §8's arm raises in D² (`network/`); `TestDResult` is unhashable and compares
by identity (nothing compares them); the floor gate's stale line reference. Also §7.6's c = 0.5
beside Test B's zone at the locked c, and `outcome`'s routing of an S1 artefact to Outcome 4,
both for chunk 2.

## Chunk 1, lens 5: reuse (2026-11-12, at `f93ccc5`)

The lens read all six files, 4,780 lines. The chunk has grown from 3,662 at opening with lenses
1–4's fixes, and nothing was skipped. It also read the other copy of everything the surface
duplicates. It examined 21 candidates and reported 2. No copy has diverged and no seed derivation
collides today. Both probes were re-run before adoption: the production-geometry figures
reproduce to the digit.

| # | finding | class | disposition |
|---|---|---|---|
| R1 | **The §9 fast path recomputes Test B, and only a hand-run check compared the two.** `event_set_calibration.fast_linear_level_permutation_test` computes Test B's per-level statistic from sufficient sums. §9.2's shares, §7.6's lock check and the Test-B arm of the 2026-10-10 null rate read it as Test B. Its CI tests compare it with Test A's engine on the summed statistic, at depth 4 and c ≥ 1, on whole-window signatures; no test imports both it and Test B. Test B taking a fresh `rng.permutation` each draw, a natural tidy-up, passed all ten CI files that read Test B. Only `scripts/study1_protocol_null_rate.py check`, run by hand, failed. The two agree today. At 450 against 4,500, N = 30, T = 900, L = 5, both are within 1.4e-11 of an 80-bit reference at c = 1 and 0.5, with identical p-values. That also settles the controls round's open item on this form at 1,364 dimensions | `E4 · none · latent` [M] | `TestTheFastPathIsProductionTestB` in the fast path's test file pins levels, unadjusted and family-wise p, the max-statistic p, the shares and the §7.6 region bit against `run_test_b_on_features`. It uses sub-path features at c = 0.5 with an effect, an explicit seed and `seed=None`, and asserts its own no-near-tie precondition. `docs/optimization_ledger.md` row 18 records the fast path, which had no row |
| R2 | **Test B kept a byte-identical copy of the shared seed rule, and its stated reason was refuted next door.** `test_b._resolve_rng` copied `mmd.permutation._resolve_rng` "because Test B owns its own permutation loop"; the §9 fast path runs its own loop too and imports the rule. A domain tag added to the shared rule's `seed=None` branch moved Test A and the fast path and left Test B behind, every test green. Test B's policy tests pinned the copy to a third restatement | `E3 · record · latent` [M] | Test B imports the rule. The policy tests moved to `tests/mmd/test_permutation.py`, where the rule lives, and Test B's tests assert it has no rule of its own. The registry entry `s1-phase3-tests-draw-from-rng-seed` lists one symbol, and `mmd/permutation.py`'s module note says the rule is the one thing the three loops share |

**Revert checks: 4, all killed, beside an unmutated control that passes.**
- Test B taking a fresh permutation each draw fails the new pin.
- Test B's share read at c = 1 fails the pin.
- Test B wrapping the rule in a function of its own fails the identity test.
- A domain tag on the shared rule fails the moved policy tests. It no longer fails the pin's
  `seed=None` case, as the fix intends: Test B and the fast path now move together.

**Declined, with the reason** (from the lens's 19):
- **The two `LOCKED_WINDOW_SIZES_SECONDS` copies.** Nothing pins them to each other or to §5.3.
  Lens 4 already recorded the stake as none, because their readers are the echo's path entries
  only.
- **Test D's complete-sub-path admission and `window_feature`'s refusal.** Both read
  `complete_subpaths`, and the existing tests catch `.any()` → `.all()` and a read of the arm's
  cells.
- **The §5.1 feature route inside the surface is clean.** Nothing builds a feature from a
  `Window` except through `stack_window_features`.
- **Test B's `_stack_level_features` against `phi_weight_levels`.** Byte-identical in 80 of 80
  cases, and pinned.
- **Test D's perturbation seeds.** Their first four share the low 32 bits of Phase 5's children
  1–4, because both use one un-namespaced `SeedSequence(seed).spawn` tree. There is no cost
  today. A warning for anyone who later deduplicates them through Phase 5's `_child_seeds`:
  doing so would hand Test D's first start shifts the partitions of Phase 5's tests at equal pool
  sizes. Namespace them instead, as `spectral_band` does.
- **The rest:** `_HEADLINE_FIELDS`, the depth checks, `PValueBand`'s labels, the c-weight undoing,
  `_level_offsets` imported privately across packages, `_primary_of` and `_sets_read`. Each is
  pinned or carries no stake.

**Cut, for other passes:**
- **Vacuity:** §5.3's window-size set is pinned by nothing.
- **Chunk 3's vacuity:** `tests/supervised/conftest.py`'s `make_paths_from_generator` claims to be
  "byte-identical to what `Window.network_path()` would produce", and no test compares the two.
- **Claims:** the identity sentence at `scripts/study1_protocol_null_rate.py:21–24`, which holds
  at HEAD but is unpinned.
- **`scripts/`:** `scripts/study1_level_share_directional.py:83–105` builds the §5.1 feature
  itself, bypassing `window_feature`. Its synthetic windows report every second, so the §7.6 cuts
  are unaffected, as the S1 amendment's census found.

## Chunk 1, lens 6: conformance (2026-11-12, at `372bb6f`)

The three src files were read in full, `test_test_a.py` and `test_test_b.py` in full, and `test_test_d.py` by structure. The lens relied on these §12.1 rows and did not re-derive them: the unbiased MMD², the median heuristic, the φ weight, level additivity, the engine's Phipson–Smyth rule, Welch/James, and the §5.1 feature.
- **Its worklists:** three uncited published methods, all in `test_b.py`, and no cited method missing from §12.1. Five constructions are novel and each is pinned against an independent oracle, so they are not findings.
- **Missing sources:** Westfall and Young (1993) and Phipson and Smyth (2010) are not on disk, so the lens worked from the standard definitions.
- **Verification:** every probe was re-run and both measurements' records were re-read before adoption, and every figure reproduces.

Five findings: two E1s, which go to the owner; one E3; two E4s.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | **Test B's zone p is single-step maxT on the raw c-weighted level statistics, so c decides which level it follows.** §6.2 says "max-statistic permutation across levels" and does not say over what scale. At the §9 geometry, at c = 0.5 the null maximum's top 5% is shared (level 3 0.50, level 1 0.24). At c = 1 it is level 5's (0.96), and on generator (ii) raw maxT reads Test B clean in 5 of 15 clean-Test-A replicates where minP and Bonferroni read 15. At c = 0.5, minP beats raw maxT by 0.150 on (ii) and loses by 0.067 on (i). One sample's zone p reads 0.0075, 0.0005, 0.0020 and 0.0055 at c = 0.25, 0.5, 1 and 2, with bit-identical unadjusted p's (`docs/phase3_diagnostics.md` 2026-11-12) | `E1 · verdict · latent` [M] | **owner: standardised maxT** (2026-11-13; amendment 2026-11-13), on the measurement's pre-fixed rule: worst case 0.81 against raw maxT's 0.35, minP 0.77, Bonferroni 0.71 (`docs/phase3_diagnostics.md` 2026-11-13). Built in `test_b.py`; pinned against the definition and by c-invariance. Before that: **measure, then choose** (2026-11-12). Raw maxT, standardised maxT, minP and Bonferroni are compared at the §9 geometry across generators and the §9.1 c grid, with the design and the reading rule fixed first, as for Test C's interval. Standardised maxT, which keeps §6.2's wording and is c-invariant, measured +0.133 (SE 0.044) on (ii) and −0.017 (SE 0.038) on (i) against raw maxT at c = 0.5. `test_b.py` now cites Westfall and Young and states the dependence on c |
| F2 | **Test B's own loop counts a tie against the observed, and nothing pinned it.** The engine's tie-rule pin (§12.2) does not reach Test B, which runs its own loop. Strict `>` at both comparisons passed all six files that read Test B. Identical samples would then read p = 1/(B + 1), marginal | `E4 · none · latent` [M] | `TestAPermutationTyingTheObservedCountsAgainstIt` drives identical features through `run_test_b_on_features` and requires every p to be 1. Phipson and Smyth (2010) is cited |
| F3 | **The per-level adjusted p's are single-step. §6.2 does not choose between single-step and step-down.** On a sample with effects at levels 1 and 3, level 1 reads 0.529 single-step and 0.0975 step-down. The zone p is 0.0005 under both. Nothing in `src/` reads the per-level adjusted p for a verdict | `E1 · number · latent` [M] | **owner: single-step, recorded** (amendment 2026-11-12, second entry; §6.2 cites Westfall and Young). Step-down not taken: no verdict moves either way, and it would not resolve F1 |
| F4 | **A per-level p tests exchangeability, not equal means.** Generator (ii) leaves level 1's mean at zero and widens it in events. At 45 against 450, level 1's unadjusted rate at α = 0.05 is 0.065 at 18 ρ_w and 0.110 at 92 ρ_w; at 1:1 it is 0.020 and 0.040. The raw-maxT adjusted p is protected because levels 2 and 4 rise too. Bonferroni sits at 0.050. At GCP scale the effect is negligible | `E3 · number · latent` [A] | disclosed in `test_b.py`'s docstrings with the measurement, and carried to the fallback's registry note. §6.8.4's "level-1 null on (ii)" reading inherits it at strong ρ: that is cut to `controls/` |
| F5 | **Test A's RBF σ is the median on the pooled φ-weighted features, as §6.1 says, and nothing pinned it.** σ taken on the raw features gives an MMD² 86 times smaller and passed every file that runs the RBF arm | `E4 · none · latent` [M] | `TestTheRbfBandwidthIsReadOnTheWeightedFeatures` pins it against SciPy's pooled-weighted median through the module's own `rbf_mmd_squared` |

**Revert checks: 3, all killed.** Strict `>` in Test B's unadjusted count and in its adjusted count each fail the tie test. A σ off the weighted median fails the bandwidth test.

**Cut, for other passes:**
- **Chunk 2 (`combination`):** given a clean Test A at c = 0.5, Test B's zone p was below 0.005 in 31 of 31 (ii) and 30 of 32 (i) replicates. B's corroboration is nearly automatic there, as §7.2 concedes.
- **Claims:** the registry's "the widest null sets the max", now corrected in the note. Also `phase6_diagnostics.md` 2026-10-10's sentence that §10's trigger "does not fire under the complete null": the trigger is defined under a level-n injection.
- **Vacuity:** `TestFwerCalibration` runs at c = 0.05, where level 1 owns the maximum. It checks what is effectively a one-level test.
- **`controls/`:** F4's reach into §6.8.4.

## Chunk 2, lens 1: commitments (2026-11-13, at `d408b00`, finished at `b34b61a`)

The decision layer: `combination.py`, `level_locus.py`, `lag_structure.py` and `outcome.py`, with their tests, 4,069 lines read in full. The lens worked from the protocol to the code over §7.1–§7.8 and the §7 rows of Appendix A. It checked routing claims by enumerating `assemble_base_outcome`'s input space. Every finding was reproduced before adoption by re-running the lens's scripts at HEAD. The lens stopped once at the usage limit and was resumed.

Six findings: two E1s, both decided by the owner; one E2; three E5; one E4.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | **Outcome 5's criterion reads Phase 4 alone, so it can hold beside Outcomes 3, 4, 6, 7, 8 and 12, and Outcome 13's beside Outcome 8. The preamble sends such overlaps to §7.5; the assembly ordered them by a rule no clause stated.** 2,255 and 600 consistent enumerated cells. No Q was carried on a rejection, and the test oracle stated the code's order as the protocol's | `E1 · verdict · latent` [M] | **owner** (amendment 2026-11-13, second entry): Outcome 5 is read last, short of a rejection, a fragile signal and Outcome 8, with Q reported beside every other outcome (`BaseOutcomeResult.phase4_q_above_band`). Outcomes 8 and 13 together go to §7.5 with both readings stated (`SECTION_7_5_OUTCOMES_8_AND_13`; 1,200 of Outcome 8's 2,400 cells). Registry `s1-outcome-5-13-overlap-precedence` |
| K2 | **§7.3's "a replication rejection reopens the result under §7.5" never reached the assembly.** `final_verdict` returned REOPENED, but `OutcomeInputs` had no replication input, so a reopened full null read Outcome 2. One reading for the owner: is a replication fragile signal a rejection? | `E2 · verdict · latent` [M]; sub-question `E1` [A] | `OutcomeInputs.replication`; a REOPENED null or inconclusive main goes to §7.5 with its own pattern as the base pattern, and REOPENED beside a rejection is refused. **Owner:** a fragile replication does not reopen it, now stated in §7.3 and pinned. Registry `s1-replication-reopen-routing`; slot `replication-disposition` added, ceiling 24 → 25 with its argument |
| K3 | **`s1-level-locus-rule` was `implemented`, but `locus_for`, the call it relied on, has no caller, and the assembly takes the locus from its caller** | `E5 · record · actual` [M] | Status `implemented_unwired`. The two docstrings and the section-scope comment that said otherwise are corrected. The build that would put §7.6's guards on the outcome path (the assembly reading the c = 0.5 `TestBResult` through `locus_for`) is owed with the Phase-3 runner |
| K4 | **Appendix A's two p ≥ 0.20 zone rows still read "ES CI contains/excludes 0".** Both §7.1 amendments stopped short of the table, and transcribed, the rows would make Test C's clean null unreachable | `E5 · record · actual` [M] | **owner:** reworded to §7.1's text (amendment 2026-11-13, second entry). No rule moves |
| K5 | **`s1-lag-structure-reading` still said "a two-sided z of 1.96"**, the reading amendment 2026-10-01 (sixth entry) removed | `E5 · record · actual` [M] | Statement corrected: γ̂₁ one-sided, the contrast two-sided, the z and lag-0 reports, and the label's verdict-surface status |
| K6 | **Four reporting obligations on the assembled outcome had no entry and no field.** Outcome 8's ρ* proximity and scope; a fragile main's disconfirming companion; a gate-less rejection's readings; Outcome 11's null rate | `E4 · record · latent` [M] | Registry `s1-outcome-report-obligations` (absent), owed with the Phase-3 report |

**Revert checks: 4, all killed:**
- Outcomes 8 and 13 read as 8.
- The reopening ignored.
- Q not carried.
- A fragile replication reopening.

The recorded null run re-read through the new assembly moves no count (`docs/phase6_diagnostics.md` 2026-10-10).

**Carried items, dispositions:**
- **(a)**, §7.6 at c = 0.5 against Test B's zone at the locked c: already registered.
- **(b)**, the S1 artefact: moot.
- **(c)**, B's corroboration near-automatic given a clean Test A: the lens asked what B is for. That was put to the owner beside the Test B measurement, and amendment 2026-11-13 records it.
- **(d)**, the null-rate script's inline Phase-5 map: the surface's half is not at fault.

**Cut, for other lenses:**
- **Invariants:** the assembly accepts a rejection or fragile verdict with zones §7.2 cannot produce. It refuses only a rejection beside a clean-null Test A, and its docstring claims more.
- **Claims:** `classify_level_locus` checks no T, and `classify_lag_structure` accepts any τ_s ≥ 3. Neither is reachable.
