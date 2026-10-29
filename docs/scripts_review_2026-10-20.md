# Review of `scripts/`, the drivers added since 2026-08-25, 2026-10-20 → 2026-10-29

**Surface.** The 68 scripts added since the 2026-08-25 round, the rest of `hpc/` and `diagnostics/`,
and `prepare_review_branch.py`: about 23,500 lines that had never had a round. They are sorted by
what would be wrong today if they were wrong (`docs/scripts_triage_2026-10-21.md`), and every one is
under the scripts gate (`tests/audit/test_scripts_gate.py`). The plan is by tier, in
`docs/review_process.md`'s OPEN block.

**Chunk 1** opened at `9314535`: Study 1's §6.8.5 control and the adopted §6.6 design, 11
`study1_phase4_*.py` files, 3,446 lines. Closed at `a178d19`.

**Chunk 2** opened at `a178d19` (OPEN block `0f1512e`): the Phase-4 library, 5 files, 2,978 lines.
Its findings are in §3.

**Roster, in order** (`docs/review_process.md` §2): commitments, claims, invariants, seams, reuse,
conformance, vacuity and linear. The mutation harness does not fire: no test executes these
scripts. The lenses run one at a time, and each lens's fixes land before the next begins.

**Stake profile.** Study 1 is confirmatory. Two of these scripts set registered values, the §6.8.5
bands, and the production runs produced the §6.8.5 composition that PASSED on 2026-10-16, the gate in
front of the real archive. A defect here can be `number · actual` or `verdict · actual`. The design
measurements steered amendment 2026-10-10, so a defect there is a defect in the record of a decision.

## 1. Findings by lens

| lens | commit | findings | E1 | fixed | declined |
|---|---|---|---|---|---|
| 1 commitments | `14e3bac` | 5 (K1–K5) | 1 | 5 | 0 |
| 2 claims | `5273bd8` | 7 (C1–C7) | 0 | 7 | 0 |
| 3 invariants | `c1ecf45` | 6 (I1–I6) | 0 | 6 | 0 |
| orchestrator | `c1ecf45` | 1 (O1) | 0 | 1 | 0 |
| 4 seams | `f7a130a` | 4 (S1–S4) | 0 | 4 | 0 |
| 5 reuse | `c6c0983` | 5 (R1–R5), of 23 candidates | 0 | 5 | 0 |
| 6 conformance | `1a69c91` | 4 (F1–F4); 14 methods conformant | 0 | 4 | 0 |
| 7 vacuity | `4e2657f` | 8 (V1–V8), of 20 flagged (12 retracted) | 0 | 8 | 0 |
| 8 linear | `a178d19` | 8 (L1–L8), about 10,300 lines read | 0 | 8 | 0 |
| **chunk 1** | | **48** | **1** | **48** | **0** |

## 2. Findings

The Class column carries both axes (`docs/review_process.md` §5a). K is commitments, C claims, I
invariants, S seams, R reuse, F conformance, V vacuity, L linear, O the orchestrator.

| # | Defect | Authority | Class |
|---|---|---|---|
| K1 | The §6.8.5 control's (a-i) and (a-ii) arms drew the streams the §6.6 design measurements had drawn, through the control's own `_rng`, so the 2026-10-16 (a) re-read the adopted test's selection data: p-value correlations 0.976–0.991 per arm, 471 of the gate's 604 rejections among M4's 558. §11 named the seed, not the streams under it | §11; §6.8 item 5 | E1 · record · actual |
| K2 | The scan parts' commits were typed on the command line and recorded as read from a log; a typed `deadbeef` composed | amendment 2026-10-02, fourth entry | E2 · record · actual |
| K3 | §6.6's power sentence read "on the production construction" without naming its calendar and grid: 409 headline events of the 2026-09-19 calendar on 5,474 days, not the registered 411 on 5,479. Two diagnostics sentences said M3 and M4 read M2's calendar | §6.6 | E5 · record · actual |
| K4 | Seven design scripts no longer run at HEAD (six named by lens 1; `weekday_profiles` added by lens 2's C1) against the code they measured, and a registry note cited a superseded figure as current | registry `s1-phase4-aggregate-enrichment` | E5 · record · latent |
| K5 | This round's own OPEN block: precondition 1 counted raw mentions as registry entries, and `control_sizing`'s row credited it with the kNN band | `docs/review_process.md` | E5 · record · actual |
| C1 | Lens 1's own sentence "the design scripts still reproduce their records" was false for two of three: `weekday_profiles` at HEAD refuses its records' calendar and fails its own weekend control (exit 4); only the drawn fields reproduce | amendment 2026-10-21; registry `s1-control-fresh-streams` | E5 · record · actual |
| C2 | Lens 1's search "found one other" script importing a control's private seed helpers; an AST walk finds four that seed | `phase4_diagnostics` 2026-10-21 | E5 · record · actual |
| C3 | `compose` labelled any caller-supplied scan commit `"source": "record"`, so K2's typed `deadbeef` still composed through `compose` itself | amendment 2026-10-02, fourth entry | E4 · record · latent |
| C4 | `combined_design` called its replicate §6.8.5 (a)'s, "on their own streams"; since `14e3bac` it is not | its docstring | E5 · record · latent |
| C5 | `combined_design`'s "Runs at" named M2's commit only; M2b's three arms ran at `91d953f` (script as at `501552a`) | its docstring | E5 · record · actual |
| C6 | `fidelity_sizing`, which set the registered bands, called its 1998-08-04, 5,478-day grid "the production grid" | its docstring | E5 · record · actual |
| C7 | `weekday_visibility` said the pinned script it imports "stays byte-identical"; lens 1 edited it | its comment | E5 · record · actual |
| I1 | The recall archive's plants were placed at emit time and read at compose time on whatever calendar each was given, with nothing tying the two: the emit step skipped an existing replicate silently. Planted on the pre-repair calendar and read on the registered one, recall reads 1.201 aligned against 0.661 independent, and (b) fails | §6.8.5 (b) | E3 · number · latent |
| I2 | The scan commit counted records, not chunks: a block resubmitted after a finished run (it scanned nothing) refused the part, and chunks no record claimed were vouched for by the rest | amendment 2026-10-02, fourth entry | E3 · verdict · latent |
| I3 | The verdict's `type_i_streams` echo was the constant table, so the 2026-10-16 arms re-composed through the public composer passed the gate's stream audit | amendment 2026-10-21 | E3 · verdict · latent |
| I4 | M4's `summarise` read every arm against 9,900's line whatever its count, and kept the last file per arm: an arm cut to 4,000 at 3× nominal read calibrated | M4's reading rule | E3 · record · latent |
| I5 | `fidelity_sizing evaluate` pooled overlapping resubmissions, and `gapped_grid evaluate` pooled two deltas under one label | the registered bands; the superseded gap calibration | E3 · record · latent |
| I6 | `scan_part_commit` raised `AttributeError`, not its documented `ValueError`, on a record that is not a JSON object | its Raises | E3 · none · latent |
| O1 | K2's write-up and registry note counted 25 scan records on Atlas; the listing shows 24 | the listing | E5 · record · actual |
| S1 | Composition at HEAD needs an emission record beside each scan replicate, which the 2026-10-16 producers never wrote there; the backfill that writes it copied from whatever archive root it was given | `compose` against the scan driver | E3 · verdict · latent |
| S2 | Since I3, the gate refused a §6.8.5 verdict with an arm not run as a stream deviation, where the documented reading is "not recorded" (demotion); and it audited the echo's copy of the streams, never the arms' own | the runner's "a part not run leaves its verdict None" | E3 · verdict · latent |
| S3 | The scan driver promises resume after a kill, and I2's per-chunk rule refused every resumed replicate: a killed block writes no block record, so its finished chunks were claimed by nothing. Chunks and fits were written in place | the driver's resume contract | E3 · verdict · latent |
| S4 | `build_conformance` read M4's records without the calendar they carry, so at HEAD it reported "0 of N identical" as if the build had drifted | its siblings' calendar check | E3 · record · latent |
| R1 | The §6.8.5 task and chunk records resolved their commit with a copy of the verdict writer's resolver that LA2's built-copy rule never reached; the drivers had only the PBS guard, which does not see untracked files | the verdict writer's provenance rule | E3 · record · latent |
| R2 | `fidelity_sizing`, which sized the 38.94 and 18.42 bands, computed Q with its own copies of the statistic, the lag and the replicate count, so an amended statistic would be re-sized on the old one | the bands' re-sizing | E3 · number · latent |
| R3 | The recall plant record stated its generator and strength as typed constants, so I1's check compared a constant with itself | I1's check | E3 · verdict · latent |
| R4 | "Same archive" was checked on resolved paths by the driver and on strings by the composition: one archive through a symlinked root was refused after its scan | S1's tie | E3 · verdict · latent |
| R5 | S3's whole-or-nothing write did not reach the §6.8.5 task records or `response.json` | S3 | E3 · none · latent |
| F1 | My 2026-10-21 entry said every fresh arm is in or below the week-lattice bracket; the era arm's 98 is above it (one-sided p 0.012 at the size the records indicate, 0.092 as the largest of eight), and era tops the kNN check too | the records | E5 · record · actual |
| F2 | `week_lattice` and the 2026-10-16 entry called independent rules "the most ties"; negatively dependent rules tie more. A model-free bound holds the bracket under any dependence | the min-p lattice | E5 · none · latent |
| F3 | `maxt`'s "standardised by construction" holds on the score model, not on the real scan, where SD(T_full) ≈ 0.953 | Westfall & Young's balance condition | E5 · none · latent |
| F4 | The runner's composite size of (a), "about 0.017", is the replaced whole-day test's; under week shifts it is 0.010–0.011 | the runner's comment | E5 · none · latent |
| V1 | The plant-strength test's cases sat half a unit from the plant, so `rel_tol` was unpinned from 1e-12 to 0.4 | R3's ulp comparison | E4 · verdict · latent |
| V2 | The chunk-record commit test's oracle was the code under test; R1's built-copy rule was unpinned for chunk records | R1 | E4 · record · latent |
| V3 | `maxt`'s "Runs at" did not say `m2` stops at HEAD | K4's rule | E5 · record · latent |
| V4 | The no-commit test's two guards raised one type, so either could be deleted; deleting the claim check gave a `TypeError` | I2 | E4 · none · latent |
| V5 | The typed-without-a-directory assertion was refused by another guard first | C3 | E4 · none · latent |
| V6 | The missing-arm test asserted no demotion, only the absence of a stream failure | S2 | E4 · none · latent |
| V7 | The scripts gate checked a guard line exists, not that module-level work stays under it | the gate's docstring | E4 · none · latent |
| V8 | The no-overwrite tests wrote the same bytes twice, so an overwrite was indistinguishable from a refusal | S3 | E4 · none · latent |
| L1 | A recall emission record without the calendar digest is checked on its planted-second totals, which cannot see a window moved at its length. #96's 2026-10-08 repair is such a move, and the registered calendar with it undone passes. The docstring, the registry note, I1 below and `phase4_diagnostics` 2026-10-21 (second entry) said the plant was checked against the registered calendar | I1's check | E3 · verdict · latent |
| L2 | `s1-phase4-scan-part-commits`'s statement and two docstrings still named the block records as the scan commits' source, each chunk claimed by exactly one; since S3 a chunk's own record comes first | the registry; S3 | E5 · record · actual |
| L3 | `write_exclusive` checked, then renamed over whatever was there: two writers past the check both succeeded, the second replacing the first's record, in 100 of 100 forked races | its docstring; S3, R5 | E3 · record · latent |
| L4 | `combined_design summarise` read a repeated or overlapping file twice, against the line for twice the n; its siblings were fixed for exactly this (I4, I5) | M2's reading | E3 · record · latent |
| L5 | R2's new sentence in `fidelity_sizing` said its holdout differs from production's by one position at replicate 0 and is equal in distribution. They are independent draws, 284,110 positions apart, and the kept counts differ when the holdout lands on an absent position | its docstring | E5 · none · actual |
| L6 | The scripts gate's docstring and the OPEN block said it covers every script outside the mutation harness; the two benchmark drivers are outside its globs, and one runs its benchmark at import | the gate's docstring | E5 · none · actual |
| L7 | Three sentences gave the registered calendar 410 headline events, a mean of 177 windows and 124δ; since 2026-10-10 it has 411, 144 and 120δ | the registered calendar | E5 · none · actual |
| L8 | The control's PBS header gave the 2026-10-10 re-run's recipe "at the pin below", and lens 1 moved that pin to `14e3bac`, at which the arms draw the fresh streams | the 2026-10-10 run's pin | E5 · record · actual |

**K1, decided by the owner on 2026-10-21: re-run on fresh streams, and a rule.**
- **Measured** (`scripts/study1_phase4_stream_reuse.py`, `docs/phase4_diagnostics.md` 2026-10-21).
  Three replicates each of two arms, drawn from the design streams, reproduce the gate's 2026-10-16
  records on the re-registered calendar, and M4's on the calendar before the repairs, bit for bit.
- **Built:**
  - `DESIGN_MEASUREMENT_STREAMS` records the streams the design read (1, 10–16), and the design
    scripts draw from it explicitly, so the fields they draw are the recorded ones; each script
    reproduces its records at the commit its "Runs at" names (corrected by lens 2, C1).
  - The arms draw 101 and 110–116 (`TYPE_I_STREAMS`), fixed before any replicate.
  - Each Type-I record states its stream, and `compose` refuses another.
  - The verdict echoes `type_i_streams`, and the lock-in gate audits it with the seed. The
    2026-10-16 verdict is refused.
- **Amended:** §11's rule (amendment 2026-10-21), registry `s1-control-fresh-streams`.
- **Re-run, 2026-10-21** (`phase4_diagnostics` 2026-10-21, second entry). The eight arms on the
  fresh streams, composed with the recorded (a-iii), (a-iv), (b) and (c).
  - Every arm passes: 52–98 rejections of 9,900, against 133. The verdict passes, and the gate
    reads it without a §6.8.5 finding.
  - The fields are independent of 2026-10-16's: p-value correlations −0.016 to +0.022 per arm.

**K2.** `phase4_scan_run.scan_commits` reads each scan part's commit from its fit and scan-block
records, which all carry `provenance.git_head`. A typed commit is a cross-check that must agree.
- The 2026-10-16 verdict's typed commits agree with all 24 records on Atlas (four fits and twenty
  blocks; this said 25: O1), read 2026-10-21, so that record was right by care, not by check.
- Registry `s1-phase4-scan-part-commits`.
- The driver's call site is not under test, since its calendar pin refuses a fixture. The re-run's
  composition exercises it on the real records.

**K3.** §6.6's sentence names its calendar and grid (amendment 2026-10-21), and the two diagnostics
sentences are corrected. The figures are not re-measured on the registered calendar. Lens 1's
prediction that a re-measurement would move each cell by less than 0.03 is unmeasured.

**K4.** Each of the seven scripts states the commit it runs at in a "Runs at" section, and what fails
at HEAD:

| script | runs at |
|---|---|
| `combined_design` | `0bcd8a7` |
| `combined_power` | `a94fd2f` |
| `maxt` | `991d39d` |
| `gapped_grid` | `a22c843` |
| `aggregate_conformance` | `a22c843` |
| `build_conformance` | `9efc527` |
| `weekday_profiles` | `fd2f983` (lens 2, C1) |

`s1-phase4-aggregate-enrichment`'s note marks the gapped-grid and conformance figures superseded.
The scripts gate's mypy baseline already counts the removed fields these scripts read.

**K5.** Corrected in `00d6b6e`.

**C1–C7 (lens 2, claims).** Each was re-verified before fixing. No false claim found would change a
reported number or verdict; every count, correlation and band the lens re-derived reproduced.
- **C1.** The sentences now say the design scripts draw the recorded *fields*, and that each script
  reproduces its records at the commit its "Runs at" names. `weekday_profiles` gained one
  (`fd2f983`), so K4 covers seven scripts. Lens 1's edit to it stands: without it, re-running the
  script at HEAD would draw the gate's fresh streams, which §11 now forbids.
- **C2.** The full enumeration is in `phase4_diagnostics` 2026-10-21. The lens's open case, slot 7,
  was settled by the orchestrator. The 2026-07-11 per-level follow-up drew slot 7, and the
  Outcome-8 verdict control draws it too; the 2026-07-10 calibration drew slots 1–6 on today's
  pass-1 grid. The seed keys coincide, but both July runs seeded per chunk, a scheme `2eb5529`
  retired on 2026-08-21, so no verdict computed at today's code shares their draws.
- **C3.** `compose` now reads the scan commits itself from `scan_dir`; typed commits are a
  cross-check. Tested through `compose` with K2's `deadbeef`. Reverting `compose` to trust its
  caller fails 2 tests.
- **C4–C7.** Docstrings and comments corrected, each with a note.
- **From the cut list:** `control_run`'s "every subcommand reads the calendar" (`plan` does not);
  `control_sizing`'s "the production run recomputes identically", true until the streams moved;
  `s1-phase4-aggregate-enrichment`'s "M2's and M4's arms", now "M4's reading of M2's fields".
- **Disclosure (§11).** To check C4 the lens drew replicate 0 of stream 101 locally, after the
  Atlas re-run had drawn all 9,900: p = 0.020434227330779056, the Atlas record's own replicate 0
  bit for bit. It chose nothing.
- **Handed on:**
  - **Seams/invariants:** `scan_part_commit` raises `AttributeError`, not `ValueError`, on a record
    whose JSON is not an object. A block resubmitted at another commit adds a second record, and
    the part is then refused as mixing commits. The emit record's commit is never read.
  - **Lock-in:** the provisional 2026-07-18 Outcome-8 verdict ran under the retired per-chunk
    seeding at slot 7, as the follow-up did.

**I1–I6 (lens 3, invariants).** 74 degenerate inputs run; none drew streams 101 or 110–116. Each
finding re-verified before fixing; the real records were read first, so no fix refuses them.
- **The 2026-10-16 scans pass the stricter rules** (Atlas, 2026-10-21). Every replicate's 60 chunks
  are claimed once, by five block records. Every emission record names its fit's commit (6744972
  for replicates 0–2, 95acd4d for 3). The v2 recall archive's planted seconds, 17957400 and
  17991900, are the registered calendar's, recomputed locally in 1.8 s. The first run's archive
  (`p4scan/rep03`, 21915900 and 22067400) is the pre-repair calendar's, and would be refused.
  *(Lens 8, L1: those are totals per placement. They refuse the pre-repair calendar only because
  three repairs changed lengths; #96's re-dating keeps them. The v2 archive's calendar rests on its
  emit commit's pin, not on this check.)*
- **I1.** The emission record now carries the calendar's digest (`recall_plant_record`). `emit`
  refuses an existing recall archive planted on another calendar instead of skipping it. `fit`
  copies the emission record beside the fit, backfilling a scan fitted earlier.
  `check_scan_emissions` (called by `compose`) refuses a recall plant that is not the composing
  calendar's, and an (a-iv) replicate with any plant. A record from before the digest is read on
  its planted seconds, its generator and its strength.
- **I2.** `scan_part_commit` reads the emission record too, and the blocks per chunk. A block that
  scanned nothing is not counted. Unclaimed, twice-claimed or unplanned chunks are refused, as is
  a block record that does not say what it scanned.
- **I3.** `TypeIArm` carries its `stream`, both builders pass it, and the echo is built from the
  arms. Stream-less arms, as the 2026-10-16 ones re-composed would be, are refused through the
  real gate.
- **I4, I5.** M4's `summarise` reads each arm at its own n and refuses a second file for an arm.
  The recorded M4 summary reproduces unchanged. `fidelity_sizing` refuses duplicate replicates,
  and `gapped_grid` refuses mixed deltas.
- **I6.** `read_record` raises `ValueError` on a non-object.
- **Mutants:** ten applied, each run after an unmutated control. Two survived the first tests: a
  key-less block record (the coverage rule caught it first) and `compose`'s call of the emission
  check (no test reached it through `compose`). Both tests were strengthened, and all ten are now
  killed.
- **Handed on:**
  - **Phase-4 library chunk:** `box_pierce` drops NaN days from each lag sum but keeps them in the
    denominator, so Q scales with day coverage (drift Q −29% at 10% missing days). Outcome 5's band
    and (a-iv)'s were sized on gap-free fields.
  - **Claims:** `_clustered_mean`'s "no two runs within two positions" fails for one independent
    pair. In `recall_magnitude`, 23.6% of "unplanted" positions share a planted 300-s block.
  - **Seams:** `scan_run emit` raises a bare traceback on a bad calendar. `save_chunk`/`save_fit`
    write in place, not temp-and-rename.
  - **Commitments:** `control_sizing size` at HEAD times replicates 0–2 of stream 101 and 0–1 of
    116, and discards their p-values. It is a timing run that chooses nothing, so §11's rule does
    not reach it. `scan_part_commit` has no log path for a null head, so it fails closed; every
    current record carries one.
  - **Vacuity:** covered by the tests added here (I1's and I2's cells).

**S1–S4 (lens 4, seams).** Each was re-verified before fixing. S1's live half was already settled:
the emission records had been backfilled on Atlas from each replicate's own archive root, and the
scan parts checked at `c1ecf45`, before the lens reported.
- **S1.** The fit record names its archive. The backfill refuses a root other than the fitted
  archive's: the fit record's, or for a fit recorded earlier its cache's, which sits in its root.
  `scan` refuses to scan from another archive than the fit's. That closes the path by which recall
  chunks scanned from an unplanted archive would read "equal". A missing emission record's error
  names the backfill.
- **S2.** The gate builds the expected echo from the arms the verdict records, and audits each
  arm's own `stream` against `TYPE_I_STREAMS`. Seven arms read as "not recorded" and demote. Arms
  on the design streams under a registered echo are refused.
- **S3.** Each chunk writes its own record (commit and archive) as it finishes. `scan_part_commit`
  reads it before the block claims, which remain the record for scans made before 2026-10-21. A
  chunk is done when its scores and its record are both written. Scores with no record are removed
  and scanned again. Chunks, fits and the driver's records are written whole or not at all
  (`write_exclusive`). A fit is done when its record is written, and one without is fitted again.
- **S4.** `build_conformance` refuses a record on another calendar, and a response fitted under
  another plan, before drawing anything.
- **Handed on:**
  - **Commitments:** whether a partial (a) should be refused rather than demoted. S2's fix keeps
    the documented demotion.
  - **Owner:** every scan record the gate composes from lives on purgeable `/hpctmp`; the
    emission records only beside the 15-GB archives until backfilled.
  - **Linear:** the remaining 16 `study1_phase4_*.pbs` drivers were read only for env vars and pins
    (chunk 7's).

**R1–R5 (lens 5, reuse).** 23 candidates examined; 5 survived the cost bar and were fixed, each
re-verified first. No recorded number moves: in a checkout the two resolvers agree, and the 2026-10-21
re-run's records were written from one.
- **R1.** `_verdict.code_commit` is now the one resolver: the verdict writer's default,
  `run_provenance` and the chunk records. A built copy reads unknown, which the gate refuses.
  `phase4_control_run.start_state` is the verdict drivers' start check, run by every record-writing
  subcommand of both drivers. It refuses a mismatched checkout, an unknown commit, or a dirty
  `src/` or driver, untracked files included.
- **R2.** `fidelity_sizing` imports production's `box_pierce`, `daily_means`, the lag and the
  replicate count. Its replicates are bit-identical before and after (Q 4.569948020667057 and
  7.128508638028217 at reps 0 and 1; the power replicate 88.50960719800281). Its own gap draw is
  kept, since swapping it would change the drawn fields, and its sentence now says it is not
  `production_keep_mask`'s.
- **R3.** `recall_plant_record` reads the generator and its strength from the overlays. The
  strength and its ratio to ρ_w are compared to the last ulps; the v2 record's 10.0 meets
  10.000000000000002.
- **R4.** `scan_part_commit` compares resolved paths. Both spellings are tested.
- **R5.** `write_record` and the driver's `response.json` use `write_exclusive`.
- **Mutants:** nine applied after a passing control. Two survived the first tests:
  - The start check's repository-mismatch branch is equivalent: a driver from another checkout
    lies outside the code's repository, where `source_state` reads it as unknown, and refuses. It
    is kept for its message.
  - One of the two archive-resolve lines: its test spelled only the fit through the link. Both
    orientations are now tested, and both lines are killed.
- **Declined (18):** listed in the lens's report. Among them: `maxt`'s `median_second_window` and
  the three `_rng` copies, which must stay frozen to reproduce their records; `control_sizing`'s
  calendar loader, which saves nothing. Its stream-collision check found 0 collisions in 28
  pairwise intersections of the §6.8.5 key families.
- **Handed on:**
  - **Chunk 7:** the bash provenance guard in the 16 PBS drivers lacks the untracked-file rule; the
    Python start check is now the first line.
  - **Tier 3:** `_start_state` is also copied in `generator_battery`, `xor_verdict` and
    `event_set_calibration`.
  - **Commitments:** `_part_commit`'s log fallback on an unknown head would re-attest the
    repository HEAD for a built copy; it needs the same rule.
  - **Chunk 2:** `targeted_power` and `power_gcp_scale` seed keys that collide under SeedSequence's
    zero-padding (`cell ≥ 1000`, `(t0, t1) = (0, 0)`).

**F1–F4 (lens 6, conformance).** 13 uncited method uses in 8 files and one cited source not yet in
the conformance audit (Westfall & Young, at three sites). 14 methods were found conformant. Both
lens-1 hand-offs are among them:
- **The resampled-triples band.** It is the plug-in estimate of the 3-fold convolution's 99th
  percentile under independence. On a χ²₇ surrogate it gives 38.913 against 38.932, with an SD of
  0.70.
- **`week_lattice`'s model.** Brute force through production's `_minp_p_value` reproduces it.

None of the four findings moves a band, cut or verdict, and each was re-derived before the fix:
- **F1 is the orchestrator's own sentence.** It is corrected in the 2026-10-21 second entry, and the
  era reading is recorded there as a reported observation:
  - **The arm:** 98 rejections, above the bracket's 89; one-sided p 0.012 at the size the records
    indicate (about 0.0078).
  - **The kNN check:** era is top here too, 18 of 1,000 (p 0.0011).
  - **Both pass,** under the registered lines and under lines computed at the lattice size alike.
  - **Why it shows:** era drift is the structure the whole-week shift cannot absorb.
- **F2.** The bound was re-checked: at ρ = −0.9 exactly 6 positions reach C ≤ 7 in all 4,000
  realisations. The script docstring and the 2026-10-16 entry are corrected.
- **F3.** The docstring is qualified. Min-p, the adopted test, is unaffected.
- **F4.** The comment is recomputed as 0.0111 at 7/783 and 0.0101 at 0.00769. The dated 2026-10-02
  sentences stand as history.
- **Not examined** (for a later chunk or the owner):
  - the Shao 2023 scorer's conformance, which has no §12.1 row;
  - Box–Pierce with missing days;
  - (a-iv)'s two low Q values (2.09, 2.36), jointly in the lower tail (p ≈ 0.011 under χ²₇), which
    a one-sided check cannot fail on.

**V1–V8 (lens 7, vacuity).** About 150 assertions examined, 20 flagged, 12 retracted after the
perturbation failed the test as it should. The 8 survivors are fixed, each with the lens's
perturbation re-applied after the fix, and each now fails its test:
- **V1.** A plant 2⁻²⁰ stronger, in `rho` and in its ratio, must be refused; `rel_tol` 0.4 now
  fails.
- **V2.** Chunk records from a built copy in a real repository's `.venv/` must name no commit;
  restoring the bare resolver now fails.
- **V3.** `maxt`'s "Runs at" names `m2`, and its comparison stands in M4's 20 records, each
  9,900 of 9,900 identical.
- **V4.** Own chunk records all naming a non-commit pin `_record_head`, and one null-headed block
  claim beside committed records pins the claim check by type.
- **V5.** A typed commit with no scan part at all is refused only by its own guard.
- **V6.** The missing-arm test asserts demotion, i.e. no §6.8.5 refusal. If the owner answers
  lens 4's open question (refuse or demote a partial (a)) the other way, this assertion flips with
  it.
- **V7.** `scripts_gate.works_at_import`: a script may run only imports, definitions,
  assignments, its docstring, the guard, and the two set-up calls the scripts use
  (`os.environ.setdefault`, `sys.path.insert`). The real tree passes. A guarded script that writes
  a file at module level is caught. Assignments that call something still pass, disclosed.
- **V8.** A second save of other scores or another fit must be refused and leave the first bytes.
- **The lens-1 hand-off:** `maxt m2` was the one in-script control unrunnable at HEAD without saying
  so (V3). `maxt check`, `fidelity_sizing run`, `control_sizing calendar` and both `summarise`
  commands run at HEAD and reproduce their records.
- **Harness note:** in a plain `git archive` copy `code_commit()` reads unknown, so the resume and
  symlink tests fail there. The lens committed its copy first, and a future campaign must too.

**L1–L8 (lens 8, linear).** About 10,300 lines read in order: the 14 scripts, this round's `src/`
(`phase4_scan_run`, `phase4_control_run`, `_verdict`, `scripts_gate` in full), its tests and its
governance text. No finding changes a reported number or verdict. Every figure the lens re-derived
from `results/` reproduced, among them the 2026-10-21 entry's 592 rejections, the lines of 108 and
19, the era p 0.0124 and the verdict's md5. Four of the eight sit one step past a fix this round
made: L1 past I1, L2 and L3 past S3, L4 past I4 and I5. Six are in this round's own code or text.
Each was re-verified by re-running the lens's demonstration before the fix:
- **L1.** Corrected in the docstring and the three record sentences. The 2026-10-16 recall archive
  is on the registered calendar by its emit commit's pin: `95acd4d`'s `MAIN_SET_CALENDAR_SHA256` is
  `8eda165f…`, the calendar composed, and it includes #96's repair. No code can do better for a
  record that has no digest. A test now states the limit: event 3 moved a day at its length keeps
  the totals, passes without the digest, and is refused with it, as every record since lens 3 is.
- **L2.** The statement now names the emission, fit and per-chunk records, with block claims the
  fallback for scans made before 2026-10-21; so do the two docstrings.
- **L3.** `write_exclusive` publishes with `os.link`, which refuses an existing path at the instant
  it links. The temporary's name is unique (`mkstemp`), not the process id, which two nodes' jobs
  can share. The lens's race now lands one writer in 100 of 100. Test: a writer that loses the race
  is refused and the winner's bytes stand. Mutants, after an unmutated control passed: link to
  rename fails three tests; the old check-then-rename fails the new test alone. A filesystem
  without hard links raises `OSError`, which is loud.
- **L4.** `summarise` refuses files that overlap or leave a gap. The 20-file summary is
  byte-identical to `summary_m2_all20.txt`; the null arm split 5,000 + 4,900 reads as the one
  9,900; a repeated file and a gap exit 1.
- **L5.** Re-measured: the masks differ in 284,110, 284,189 and 283,546 positions at replicates
  0–2, where independent holdouts differ in about 283,980. The sentence says so. Nothing moves: the
  bands were re-measured on the main set on 2026-10-02.
- **L6.** The gate's docstring, its glob comment and the OPEN block name the exclusion. Coverage was
  not widened: `bench_phase4.py` would need a guard first, and it is a tier-C record as run.
- **L7.** The three sentences restated. `RUN_MAGNITUDES` is unchanged. The central-window figure,
  re-derived on both calendars, is 1.64·g, where the comment said 1.7.
- **L8.** The 2026-10-10 block names `2c84993`.

The lens's cut list, examined and not reported, leaves two notes. `scan_and_save_chunks` rescans a
chunk whose record survives its deleted scores, then refuses the record: a manual deletion, disclosed
here. `build_conformance` accepts a response with no `plan` key where its siblings require one, intent
unverified. Lens 5's hand-off of `_part_commit`'s log fallback went to commitments after it had run,
so it is carried to chunk 2.

**Chunk 1 CLOSED.** 48 findings, 1 E1, all fixed, none declined.
- **By class:** E1 1, E2 1, E3 18, E4 8, E5 20. **By stake:** `verdict · latent` 9,
  `number · latent` 2, `record · actual` 13, `record · latent` 11, `none · actual` 3,
  `none · latent` 10. No finding is `number · actual` or `verdict · actual`.
- **The E1** (K1) is the one with a measured consequence: the 2026-10-16 (a) re-read the design's
  selection data. The owner chose a re-run on fresh streams, and it passed (2026-10-21).
- **With the owner, no cut moved:**
  - the era arm above the lattice bracket (F1);
  - (a-iv)'s two low Q values;
  - lens 4's question: should a partial (a) be refused or demoted?
- **Carried to chunk 2** (the Phase-4 library, full roster):
  - `box_pierce`'s NaN-day scaling;
  - the seed-key collisions in `targeted_power` and `power_gcp_scale`;
  - the Shao scorer's conformance;
  - `_part_commit`'s log fallback.
- **Carried to later chunks:** the PBS bash guards (chunk 7); the `_start_state` copies (tier 3).

**Held (lens 1's cut list):**
- the registered calendar `8eda165f…`;
- the bands, 133 of 9,900 and 22 of 1,000;
- `fidelity_sizing`'s re-typed `box_pierce` and `daily_means`, which equal production's bit for bit;
- `maxt`'s `median_second_window`, which equals production's;
- the week-lattice numbers;
- the max-T margin of 0.02, which is in `991d39d`, before its measurement.

**Handed to later lenses:**
- **Claims:** compose's docstring "the real-scan parts carry none", now rewritten under K2; and the
  2026-10-16 entry's "the adoption fixed what it was adopted for", now annotated under K1.
- **Seams:** `build_conformance`'s loader.
- **Reuse:** `control_sizing.load_calendar`, also in `controls/phase4_control_run.py`.
- **Conformance:** `fidelity_sizing`'s resampled-triples band and `week_lattice`'s hypergeometric
  model, both uncited.
- **Vacuity:** `combined_design check`, which cannot run at HEAD (K4).
- **Linear:** K4's scripts as a whole.

## 3. Chunk 2: the Phase-4 library

`targeted_power`, `seasonal_fixes`, `knn_aggregate`, `fullrule_rescue` and `aggregate_conformance`.
Finding numbers restart; elsewhere they are cited as "chunk 2's K1".

| lens | commit | findings | E1 | fixed | declined |
|---|---|---|---|---|---|
| 1 commitments | `7240e20` | 9 (K1–K9) | 1 | 9 | 0 |
| 2 claims | `35a6ba0` | 10 (C1–C10) | 1 | 10 | 0 |
| 3 invariants | `3b08d6e` | 4 (I1–I4), 43 degenerate inputs run | 1 | 2 | 2 |
| 4 seams | `29716f8` | 7 (S1–S7), 8 upstream modules and 9 drivers traced | 0 | 5 | 2 |
| 5 reuse | `6efdc9f` | 3 (R1–R3), of 28 candidates | 0 | 2 | 1 |
| 6 conformance | `27cc75b` | 6 (F1–F6); 12 methods checked against named alternatives | 1 | 5 | 1 |
| 7 vacuity | `acd575e` | 10 (V1–V10), of 73 checks examined | 0 | 10 | 0 |
| 8 linear | `8187bb0` | 8 (L1–L8), about 4,900 lines read; the carried unit question answered | 1 | 8 | 0 |

| # | Defect | Authority | Class |
|---|---|---|---|
| K1 | §7.4 Outcome 13 applied "the §6.9 battery … as for any other rejection leaf"; §7.7 applies it to Outcomes 1, 4, 6, 8 and 12, and so does the code. The clause sat on the diagnostic's escalation branch until 2026-10-10 retired the diagnostic and made it unconditional, without naming §7.7 | §7.4 Outcome 13 against §7.7, both normative | E1 · verdict · latent |
| K2 | §6.6's constant rationale credited the replaced test's 1,200-archive era calibration to "the headline test", and said weekly, diurnal and March structure "were not run on this route", which §6.8.5 (a) since ran for the adopted test | §6.6; amendment 2026-10-10's own cascade | E5 · record · actual |
| K3 | The open E1 of 2026-10-02 (K7) was recorded as waiting for Outcome 13's diagnostic, which 2026-10-10 retired; its wrap question was answered by 2026-10-10 Decision 3 (783 padded weeks) | registry `s1-outcome-13-label-free-enrichment` | E5 · record · actual |
| K4 | This chunk's OPEN block called `aggregate_conformance` the production aggregate's closing check; it checks the replaced test and raises from `9efc527` on | its own "Runs at" | E5 · record · actual |
| K5 | `s1-phase4-aggregate-enrichment` called the §6.8 item 5 control and the pipeline calibration "still owed, under their own entries"; §6.8.5 (a) discharged both, and the second never had an entry | amendment 2026-09-25, fifth entry | E5 · record · actual |
| K6 | `targeted_power calendar` rebuilds its pinned calendar only before `0f37ff4` (444 events, `2ca9bcba…`, at HEAD), and the script did not say so; a sentence said §5.3 does not fix the central window | its pins | E5 · record · latent |
| K7 | A Phase-1 day-of-year diagnostic, owed in six records, had no home in the protocol or the registry | the records | E5 · record · latent |
| K8 | `_part_commit` reads `"unknown"` from the log as it does null; since chunk 1's R1 `"unknown"` also marks a built copy, whose log would name HEAD. Unreachable: the start check refuses a built copy first | amendment 2026-10-02, fourth entry | E3 · none · latent |
| K9 | §11's rule of 2026-10-21, read literally, covers (a-iii)'s feature map, fitted on the adoption measurement's seed; the fit is exact | §11 | E5 · none · latent |
| C1 | 2026-09-19 (second entry) and `seasonal_fixes` said the day-shift null "holds Type-I against … weekly … structure"; the stored results show `weekly_0.3` at 0.078 at α = 0.05 (P = 1e-4) and K–S 2.1e-21 under it, uniform under the week null: the failure 2026-10-10 closed, sitting undisclosed in the record that was the day null's basis | the stored results | E5 · record · actual |
| C2 | §6.8 item 5 (a-ii) set the structured models' sizes only as "the adoption measurement's (2026-09-20 to 2026-09-25)", which reads era and New Year alone at 1×, December alone only at 0.3×, weekly and diurnal only in the composite, and March not at all | §6.8 item 5 (a-ii) | E1 · record · actual |
| C3 | "a binomial 95% interval of roughly ±0.007 on 0.010" at 400 replicates is ±0.0098 on the basis of its own ±0.021, so 7 of 400 read "not repaired" at P = 0.11 | the binomial | E5 · record · actual |
| C4 | 2026-09-23's "mean drop, spread cells" column is the six spread cells' sum divided by four, neither mean | its `evaluation.json` | E5 · number · actual |
| C5 | `central`'s power "where it always was: 0.740 … 0.075" is its excluded-set power; all events is 0.800 and 0.105 | its `evaluation.json` | E5 · record · actual |
| C6 | A full-archive 44-dimensional kNN pass "from ~180 to ~35 core-hours" is ~35 core-minutes, and 2026-09-26 carried the slip into the §6.8.5 sizing table | the job's own sizing; its task records | E5 · record · actual |
| C7 | "The year-shift null is no better than the day null anywhere": it is better in 85 cells, 0.32 → 0.13 under the 1× New-Year bump | its `evaluation.json` | E5 · record · actual |
| C8 | Two PBS drivers say the scorer equivalence is "checked again inside every task", and `knn_aggregate` says it runs "on real windows"; it runs once per subjob in `check`, on Gaussian null windows | the code | E4 · record · actual |
| C9 | `fullrule_rescue evaluate --previous` "asserts" the reproduction; it reports, and exits 0 on DIFFERS | the code | E4 · none · latent |
| I1 | Outcome 5's and (a-iv)'s Box–Pierce Q left a day with no scored window out of each lag's sum but kept D, so scattered empty days pushed Q toward independence (size 0.0058 against 0.0130 at 10% missing at random; Q = 0 for a strong drift with nine scattered days), and the protocol did not say how such a day is treated | §7.4 Outcome 5, silent | E1 · verdict · latent |
| I2 | The orchestrator's note above said every calendar consumer checks its digest; `aggregate_conformance`, `gapped_grid` and `fullrule_diagnose` do not, and `targeted_power calendar` builds 442 events silently without `configs/` | the readers | E5 · record · actual |
| I3 | `targeted_power.build_geometry([])` gives T = NaN and p = 1/5,474, the floor, where its sibling `fullrule_rescue.geometries` refuses an empty arm | the sibling's guard | E3 · none · latent |
| I4 | The probe and feature checks start `worst` at 0.0 and take Python's `max`, so a NaN gap reads 0.0 and passes the NaN-aware guards around them | the guards' intent | E3 · none · latent |
| S1 | §6.6's power sentence, and the proposal's, gave M3/M4's figures "on the production construction" against effects "confined to each event's central window"; the harness plants a concentrated effect at the first registered window's centre (not §5.3's window for 9 of 12 multi-window events) and draws its kNN corpus before the effect, both disclosed only in dated records | §6.6; `proposal_v2.tex` §5.1 | E5 · record · actual |
| S2 | Nothing executable checks the library's engine against production's aggregate at HEAD, and production's field builder was refactored (`2c84993`) after the last check | the registry's conformance claim | E4 · none · latent |
| S3 | Lens 2's hand-off blamed the docstring edits for four drivers' refusal; nine drivers pin a chunk file, and all have refused since September because their guards diff `src/` | the drivers' guards | E5 · record · actual |
| S4 | Overlapping bursts compound in the adoption archives (once per burst) but not in the `src` port that claims to port them | the port's docstrings | E5 · none · actual |
| S5 | `knn_aggregate` said its holdout is "scored along with every other window, as in production"; production never scored its holdout, at the script's pin as at HEAD | `gcpsig.anomaly.scan` | E5 · record · actual |
| S6 | `aggregate_conformance` exits 1 both on its HEAD crash and on DIFFERS; nothing reads the code | — | E3 · none · latent |
| S7 | This chunk's OPEN-block seam row named six of eight upstream modules and six of the importers | the inventory | E5 · none · actual |
| R1 | §6.8 item 5's registered (a-ii) unit (`A_W`, `MU_Z`, `RHO_T`, `BURST_*`) is re-typed in `phase4_fields` from §6.8.7's anchor, with no pin to the scripts the binding text defines it by; `A_W` doubled and each burst constant changed passed every test | §6.8 item 5 (amendment 2026-10-21, third entry) | E4 · verdict · latent |
| R2 | `phase4_knn_archives._MAP_SEED`, which amendment 2026-10-21 reuses as "the adoption measurement's seed", is a literal no test ties to it; re-seeding it from `RNG_SEED` passed CI | amendment 2026-10-21, first entry | E4 · record · latent |
| R3 | The handed-on seed collision: `power_gcp_scale`'s power task `[SEED, 99, 0, 0]` and its AUC bootstrap `[SEED, 99]` share a stream; the `targeted_power` half cannot occur | SeedSequence padding | E3 · none · actual |
| F1 | Amendment 2026-10-21 (fourth entry), §7.4 and Appendix A said each lag's *sum* is scaled by (D − l)/pairs; `box_pierce` scales its *squared* correlation. Read literally, the words over-reject: 0.0217 at 10% of days missing, 0.0730 at 30%, against 0.0130 and 0.0107. My own transcription | §7.4 Outcome 5 against the code | E1 · verdict · latent |
| F2 | The Phase-4 score's aggregation over its 50 neighbours was unstated: `KNNAnomalyScorer` averages Shao's squared distances, where Angiulli & Pizzuti (cited) sum metric ones | §6.6 step 2 | E5 · none · latent |
| F3 | `box_pierce`'s docstring said the null mean fell to 6.2 at 10% missing; its cited record says 6.380 | the record | E5 · record · actual |
| F4 | `targeted_power` called its normal scores van der Waerden's; the formula is Hazen's | §6.6 | E5 · none · latent |
| F5 | `TROPICAL_YEAR_DAYS = 365.2425` is called the tropical year; it is the Gregorian mean year (tropical 365.24219), immaterial | the constant | E5 · none · latent |
| F6 | `targeted_power._dprime`'s SE omits the d²/2n term, understating it by half in the 10× cells; the one claim that reads it is conservative in that direction | Hedges & Olkin | E3 · none · latent |
| V1 | The Phase-4 run's empty-day test asserted the count and that Q is a number; interpolating the empty day passed | the test's docstring ("Q leaves out") | E4 · verdict · latent |
| V2 | (a-iv)'s empty-day test asserted "left out" of `daily_means`, never of the Q the band reads; zero-filling the day passed | the same | E4 · verdict · latent |
| V3 | Every kNN equivalence check ran one batch and one window chunk: later batches reusing the first's norms (78.5% wrong) and every chunk scoring the first chunk's windows passed, in the `src` port and the scripts | production's 1.4M windows | E4 · verdict · latent |
| V4 | The burst band admitted a factor 0.43–2.67: a halved burst mean passed, and it is the only check on how `_draw_bursts` uses the pinned constants | §6.8.5 (a-ii)'s composite | E4 · verdict · latent |
| V5 | Probe and feature gaps start at 0.0, so a check over nothing reads as a pass: `targeted_power` tasks 2–4 record 0.0 with no probe run | the 2026-09-19 record's "~10⁻¹³" | E4 · record · actual |
| V6 | `reproduction_check` compares the current generator with itself on one seed, so it cannot see a changed seed or law, yet is cited as the archives' provenance | 2026-09-20's record | E4 · record · actual |
| V7 | `dsy_check` plants its bump in every year, so it cannot see whether the baseline leaves the own year out; without leave-one-year-out it reads 1.0 and 0.757 again | 2026-09-23's record | E4 · none · latent |
| V8 | Two guards each shared their exception type with another path: the no-pair test sat on the count guard's boundary, and the covariate-shape test used a shape numpy's own broadcast error refuses | §2.6 of the testing instructions | E4 · none · latent |
| V9 | The provenance pin evaluated the script's expressions with a `WINDOW_SECONDS` it injects; a script-level rebinding passed | lens 5's pin | E4 · none · latent |
| V10 | `fullrule_rescue._compare`'s EXACT compares rejection rates, blind to a p-value change that crosses no α | 2026-09-23's record | E4 · none · latent |
| C10 | Five transcription slips: a feature-check worst of 8.44e-15 (1.25e-14), 1010189's power-task walls (1009608's), "1009364's" June and March models (1009481's), `fullrule_rescue`'s 400 replicates at 1.0× (200) and 0.1× as 1009481's (new), and 2026-10-07 (third entry)'s axis layout for the Type-I tasks | the records | E5 · record · actual |
| L1 | C2's fix stated the six single structures' size and left the composite's bursts — one per 30 days, a 6-h mean, 10× the unit, applied once or compounded where two overlap — in no binding text; the replaced sentence had been their only pointer, and "1× for each" was false for them | §6.8 item 5 and Appendix A against `phase4_fields`' constants | E1 · record · actual |
| L2 | The design measurements' composite (`mix_1`) had neither March-peaked seasonality nor the New-Year feature, so the registered composite was never read either: the replaced sentence was false for five of the seven, and "inside the composite" named a different composite | the 2026-10-21 (third entry) record | E5 · record · actual |
| L3 | Amendment 2026-10-10's measurement field omitted 2026-09-19 (second entry), the harmonic de-seasonalisation's basis, read under the whole-day null it replaced; the gate cannot see an entry the amendment never cites | 2026-10-10's own cascade | E5 · record · actual |
| L4 | The "30-day outages" rows remove 9.42% and 25.75% of days in expectation, the outages being free to overlap; and the seed-99 side check's 10%-scattered figures came from code not in the repository | the 2026-10-21 (third entry) record | E5 · record · actual |
| L5 | "Exhaustive shift group" for the `local` and `year` nulls, which are not closed under addition (1 + 182, 337 + 337) | two scripts' docstrings and two records | E5 · record · actual |
| L6 | K9's annotation said the map's fit differs by at most 5.8e-14 from "any other" seed; three were measured | the 2026-10-21 K9 annotation | E5 · none · actual |
| L7 | Chunk 2's OPEN block still called `s1-outcome-13`'s week-wrap E1 open and owed, after K3 closed it | the block's own row | E5 · none · actual |
| L8 | A test comment cited V7 for the zero-fill finding, which is V2 | the test's comment | E5 · none · actual |

**K1, K3, K7 and K9, decided by the owner on 2026-10-21** (amendment 2026-10-21, second entry), each
the recommended option:
- **K1:** Outcome 13 carries no battery. The clause is struck from §7.4 and `proposal_v2.tex` §7.4;
  §7.7 and `BATTERY_OVERLAY_OUTCOMES` are unchanged. Re-verified first: the 2026-08-16 text put the
  clause on the "If it **does** survive" branch, and 2026-10-10 left it standing alone.
- **K3:** K7 of 2026-10-02 is closed as decided by 2026-10-10 Decision 3. The registry entry becomes
  `implemented_unwired`, since what its note called absent no longer exists.
- **K7:** the real archive's day-of-year structure is reported beside §6.6, deciding nothing.
  Registered `s1-phase4-day-of-year-diagnostic`, absent; its construction is fixed before lock-in.
- **K9:** the feature map joins the fitted response in the first entry's list of reused
  parameters. Re-measured: production's coefficients are the `_MAP_SEED` fit bit for bit, and three
  other seeds move them by 7.5e-15 to 5.8e-14 relative.

**The rest:**
- **K2.** §6.6's sentence now names the replaced test and states the adopted test's era readings.
  Re-verified: P(X ≥ 18 | 1,000, 7/783) = 0.0048, about the size of the one cell the 2026-09-25
  entry called significant (`era_1`'s 7 of 200, 0.004 at 0.01), which it then resolved nominal.
- **K4.** The OPEN block's row and stake sentence are corrected; `aggregate_conformance` is weighted
  as a dated record by the later lenses.
- **K5.** The note says §6.8.5 (a) discharged both. The lens proposed a new entry for the pipeline
  calibration; declined as a duplicate of `s1-phase4-enrichment-control`, which registers it.
- **K6.** A "Runs at" section, and the §5.3 sentence annotated. Re-verified: at HEAD `calendar` gives
  444 events, `2ca9bcba…`; at `46f1be2` with the repository's `configs/`, 443 and `00f32529…`; Part C's
  stationary replicate 0 re-run at HEAD equals the record bit for bit.
- **K8.** The docstring states the built-copy case and why no record of one exists. Narrowing the
  fallback to null, as the amendment's text reads, would flip
  `test_the_unavailable_sentinel_is_read_from_the_log`, which pins the one reachable case (git
  failing after the start check passed), so it is not done.
- **Orchestrator note.** Re-running K6 at `46f1be2`, my first copy lacked `configs/`, and `calendar`
  silently built 442 events (`73e8060b…`): `load_event_registry` reads a missing overrides file as
  no overrides, by design (K5 of 2026-09-09). Every consumer of a calendar checks its digest
  (`targeted_power run`, the §6.8.5 control), so this is caught downstream; it is handed to lens 3.
  *(Corrected by lens 3, I2: three readers skip the pin — `aggregate_conformance`, `gapped_grid` and
  `fullrule_diagnose` — and `fullrule_rescue check` only prints counts. The five `run`s, `combined_power`,
  `maxt` and the control refuse the 442-event file. Every recorded figure was read on the pinned
  calendar, checked reader by reader.)*

**Lens 1's cut list, examined and not reported:** amendment 2026-09-26 (second entry)'s Include filter
(re-derived: 446 = 433 + 10 + 3 on the 5,474-day grid); production's New-Year rule and harmonic
equal the scripts'; the (a-ii) structure constants match `phase4_fields`; the 7-day exclusion width
is the owner's recorded choice; §12.1 has no ledger entry to hold.

**Handed on:**
- **Claims:** `phase4_fields`' "the size the adoption measurement read (2026-09-20 to 2026-09-25)";
  `knn_aggregate`'s "as in production" and its "Result" section inside a pre-committed docstring;
  2026-10-07 (third entry)'s axis layout `p[rep, cell, …]`, which fits only the power tasks.
- **Invariants:** a calendar built without `configs/` (the orchestrator note); `box_pierce`'s NaN-day
  scaling (chunk 1).
- **Seams:** `targeted_power calendar` → `run`; `aggregate_conformance`'s exit 1 on both a crash and
  `DIFFERS`.
- **Reuse:** the seed-key collisions, confirmed in mechanism (SeedSequence pads short entropy with
  zeros, so `[S, 2, rep, 0] ≡ [S, 2, rep]`).
- **Conformance:** the harmonic's period (365.2425 days, not in §6.6 or Appendix A); the Shao scorer;
  Box–Pierce with missing days.
- **Linear:** K2's correction against the cascade it names.

**C1–C10 (lens 2, claims).** No stored number is wrong; every finding is the document's side. Each
was re-derived from `results/` before the fix: the weekly cells from `task_12.npz` and `task_13.npz`
(and `dsh` at 0.078 from the seasonal evaluation), the rescue figures from its `evaluation.json`,
the walls and feature gaps from the task records, the scorer-check and `--previous` behaviour from
the code. One more slip turned up in the checking: `fullrule_rescue` gave the 1.0× New-Year bump 400
replicates, where it has 200 (folded into C10).
- **C2, decided by the owner on 2026-10-21** (amendment 2026-10-21, third entry; the recommended
  option): §6.8 item 5 states each single structure at 1× the GCP-scale excess and the composite
  with bursts, records where each was read, and Appendix A gains the row. No value, stream or verdict
  moves; `STRUCTURED_MODELS` and its order are unchanged.
- **C1** is the finding with the most weight behind it: the weekly failure that forced amendment
  2026-10-10 was in the stored results of the record that was the whole-day null's basis, 18 days
  earlier, at α = 0.05 and in the p-value distribution. The record and the script's docstring now say
  so. It holds at α = 0.01 (0.014, P ≈ 0.13), which is where the record looked.
- **C3–C7 and C10** are corrected in place in `docs/phase4_diagnostics.md`, each dated. C4's column
  now holds the four non-push spread cells' mean. C6's slip also reached the §6.8.5 sizing table's
  per-replicate total (~58 core-h, ~24 corrected), and so §6.8 item 5's "about 24–58 core-hours each"
  for the replaced (a). The measured ~560 core-h of the third entry that day, which §6.8 item 5 states
  beside it, had already replaced both, so the owner's split stands and the binding sentence is left
  as written.
- **C8 and C9** are text fixes. Adding the scorer check to `run`, or a non-zero exit on DIFFERS, would
  change the executable code of dated scripts whose drivers pin their bytes; both ran and their
  records reproduce.

**Lens 2's cut list:** the constants, counts, calendar, tables and figures of `targeted_power`,
`seasonal_fixes`, `knn_aggregate`, `fullrule_rescue` and 2026-09-25 that it re-derived and found true
(listed in its report); `aggregate_conformance` re-run at `a22c843` (CONFORMS, and DIFFERS on a
semiannual mutant), raising at HEAD.

**Handed on by lens 2:**
- **Vacuity:** `targeted_power`'s `probe_max_abs_gap` is initialised to 0.0, so tasks 2–4 record 0.0
  with no probe run; `--previous` exits 0 on DIFFERS; the scorer check never sees a production-size
  corpus.
- **Conformance and invariants:** the weekly model's day-null signature (inflated at 0.3×,
  conservative at 1×) wants a written mechanism; the generator's seasonal cosine uses 365.25 days on
  the day of year where `dsh` uses 365.2425 on the day index; the `local` null (±1–182 days) is called
  an exhaustive shift group and is not a group.
- **Linear:** amendment 2026-10-10's cascade omits 2026-09-19 (second entry), `dsh`'s basis, measured
  under the null it replaced.
- **Seams:** lens 1's docstring edit to `targeted_power` breaks the byte guards of the drivers that
  pin it (`combined_power`, `maxt_power`, `maxt_m2`, `era_resolution`); under the "Runs at" convention
  they are dated records, and no driver says so. *(Corrected by lens 4, S3: nine drivers pin a chunk file
  — `targeted`, `lowlevel_knn`, `seasonal_fixes`, `knn_aggregate`, `fullrule_rescue`, `era_resolution`,
  `combined_power`, `maxt_power`, `maxt_m2` — and each has refused at HEAD since September, because its
  guard diffs `src/` too and `src/` has changed 51–93 files since each pin; the docstring edits only add
  to that. The chunk's executable code is AST-identical to every pin, so the C8/C9 and I3/I4 declines,
  which rest on the code that ran, stand. None of the nine drives an owed run.)*

**I1–I4 (lens 3, invariants).** 43 degenerate inputs run; none drew streams 101 or 110–116. No
recorded figure moves.
- **I1, decided by the owner on 2026-10-21** (amendment 2026-10-21, fourth entry; the recommended
  options): the pair-normalised estimator, the count of empty days reported beside Q, and §7.4's
  outages sentence made exact. Before deciding, the fix was measured
  (`scripts/study1_phase4_bp_missing_days.py`, `phase4_diagnostics` 2026-10-21 third entry): it is
  bit-identical on all 5,020 gap-free series; at 10% scattered gaps the null's rate above 18.42 is
  0.0114 against the old 0.0058; nine scattered days read unread instead of 0. A first run at 300
  series showed the new estimator's 99th percentile at 20.9, which I did not record until 5,000 series
  resolved it (18.89, against 19.26 gap-free in the same run). On Atlas the four stored scan fields
  have 0 empty days and their Q is as recorded, so the 2026-10-21 verdict is unaffected bit for bit.
  Mutants, after an unmutated control: the scaling, the no-pair guard and each of the two reports,
  each killed.
- **I2.** The note above is corrected. The code is left: the readers that skip the pin are dated
  records, and every figure they produced was checked against the pinned calendar.
- **I3 and I4, declined, with the construction written down.** Both are reachable only by hand: every
  `run` pins a non-empty 443-event calendar, and the generators emit no NaN second. A guard in either
  would change the executable code of measurement scripts whose records reproduce and whose drivers
  pin their bytes, for no recorded or future path. Handed to vacuity as guards that cannot fail on NaN.

**Lens 3's answers to the hand-offs it took:**
- **The weekly signature (lens 2's C1).** One mechanism, already in the 2026-10-07 record: shifting the
  calendar a day moves Friday events to Saturday and makes it more weekend-heavy than itself. By shift
  mod 7 the 1× class means are +1.07, +3.07, +1.08, −0.69, −1.94, −1.85 and −0.74, so 2 of 7 rotations sit
  at or above the calendar, and the test is conservative at 1× and inflated at 0.3×. A Gaussian
  mixture model reproduces 1× (0.000/0.009 against 0.000/0.005) and falls 2.5 SE short at 0.3× and
  α = 0.05 (0.059 against 0.078), unexplained.
- **365.25 against 365.2425.** After the harmonic fit, 0.0075 of the annual swing remains (0.015
  semiannual), a slow leap-year wobble below the 0.03× tolerance; the stored `dsh` cells are nominal.
- **`local` and `year` are not groups** (`week` is). Measured on 8,000 stationary fields over the real
  calendar, both are nominal (0.0086 / 0.0501 and 0.0084 / 0.0504 at 0.01 / 0.05); no formula or
  decision depends on their exactness. The "exhaustive shift group" wording goes to linear.

**Handed on by lens 3:**
- **Seams:** the scripts' `normal_scores` tie order against production's `run_rank` (disclosed,
  unreachable); `whitener` lacks `fit_variance_norm`'s finiteness and rank guards (unreachable).
- **Reuse:** `whitener` against `fit_variance_norm`; the leap-year New-Year rule written in both
  `holiday_days` and `extra_multiplier` (they agree).
- **Conformance:** I1's estimator against the missing-data autocorrelation literature (Parzen 1963 is
  cited in `box_pierce`).
- **Vacuity:** I4's guards cannot fail on NaN; `targeted_power`'s `probe_max_abs_gap` of 0.0 on tasks
  with no probe (lens 2).
- **Linear:** "exhaustive shift group" for `local`; the 2026-10-02 (third entry) caveat names only
  partly scored days.

**S1–S7 (lens 4, seams).** Eight upstream modules traced at each pin and at HEAD, and every
downstream importer and driver. No E1, and no reported number or verdict moves. Each finding was
re-run before the fix.
- **S1.** Corrected in §6.6 and the proposal (amendment 2026-10-21, fifth entry; the PDF rebuilt).
  Re-verified: on the pinned calendar 9 of the 12 multi-window events have the plant outside §5.3's
  window, and `combined_power` scores the effect windows against a corpus drawn from the null blocks.
  The figures are not re-measured; the record already prices the first (0.002–0.003 of mean power).
- **S2.** Not built, with the reason written down. Production is pinned at HEAD to a brute-force
  transcription of §6.6 (`TestAgainstTheBruteForceTranscription`), so a refactor that broke the
  aggregate would fail CI; what no test can say is whether the frozen scripts' engine still equals
  production, which matters only to a re-run of them at HEAD. That was re-checked and recorded in the
  registry: the full rule agrees to 2.71e-15 (nulls 2.89e-15, p equal), and the central rule on the 431
  single-window events to 5e-14 (I re-ran both; the lens's "identical" for the central rule is
  agreement to 1e-13).
- **S3.** The hand-off above is corrected. The nine drivers' lack of a "dated record" line goes to
  chunk 7 with the PBS guards.
- **S4.** Both port docstrings now state the departure; 3.3e-5 of seconds are compounded in the
  adoption archives (309 of 400 burst draws carry an overlap), and no recorded figure reads it.
- **S5.** A dated correction like C8's.
- **S6.** No change: no reader.
- **S7.** The OPEN-block row now matches the inventory.
- **Also fixed from the lens's notes:** `targeted_power`'s "Runs at" says Part A differs from Atlas's
  stored task 0 by up to 2.0e-13 (host BLAS, not isolated); the day-of-year entry notes that its
  units need a translation the library does not supply.

**Handed on by lens 4:**
- **Reuse:** `combined_power` re-derives `knn_aggregate._corpus`'s private holdout draw; private
  symbols read across files (`_probes`, `_feature_check`, `_corpus`, `_N_CORPUS`, `rs._GEOS`,
  `rs._type1_rep`); the five ported pairs, duplicated and bit-equal.
- **Conformance:** the z-route omits `score_query`'s zero and out-of-subspace branches (equal on the
  span by isometry; unreachable).
- **Vacuity:** S2's missing live check; `fullrule_rescue`'s `--previous` matches replicate sets by
  count only; `seasonal_fixes`' `--previous` Part-B branch has no `exists()` guard.
- **Linear:** S1's cascade; S3's correction.

**R1–R3 (lens 5, reuse).** 28 candidates, 3 survived the cost bar; 1,037,420 seed keys enumerated
across the five scripts, `power_gcp_scale`, the six importers and four `src` modules, collapsed as
SeedSequence pads them.
- **R1 and R2: one new test, `tests/controls/test_phase4_port_provenance.py`.** Re-verified first:
  `A_W` doubled passes all 242 tests that reach the port (`test_phase4_fields`,
  `test_phase4_knn_archives`, `test_phase4_enrichment_control`). The test reads
  `study1_phase4_targeted_power.py` and `study1_phase4_knn_aggregate.py` with `ast`, never importing
  them, evaluates the module-level constant expressions with production's `WINDOW_SECONDS`, and
  requires `phase4_fields`' unit and `phase4_knn_archives._MAP_SEED` to equal them. Eight mutants
  after an unmutated control: `A_W` ×2, `A_W` on W − 1, `MU_Z` and `RHO_T` each swapped, the burst
  rate, mean and excess, and `_MAP_SEED` from `RNG_SEED`; all eight fail it. The lens's prototype also
  compared `phase4_knn_archives`' copies with `phase4_fields`'; they are imports of the same objects,
  so that assertion was vacuous and was dropped. An amendment of §6.8.7's Z₀ now fails CI until §6.8
  item 5 says whether its unit follows.
- **R3: no change.** Re-verified: the two keys give the same stream. Both draws are in a superseded
  tier-C script, no reported quantity is a function of both, and re-keying would change its recorded
  numbers. The other half (`cell ≥ 1000` in `targeted_power`) is unreachable, with 17 cells; lens 1's
  `[S, 2, rep, 0] ≡ [S, 2, rep]` mechanism is real, but no three-word key of that form exists. The only
  other equal pair is `_MAP_SEED` with the readout seed, which K9 made deliberate. This closes chunk
  1's hand-off.

**Handed on by lens 5:**
- **Vacuity:** `test_burst_windows_carry_up_to_the_full_excess`'s band admits the burst-rate and
  burst-mean mutants; the tests that compute expected values from the module's own `A_W` and
  `BURST_EXCESS` cannot see the unit (now covered by the pin).
- **Linear:** if §6.8 item 5's unit should follow a future Z₀ amendment, the protocol should say so;
  `phase4_knn_archives`' "disjoint from the control's" streams sentence is true and unpinned.
- **Seams:** `combined_power`'s corpus can include a circular wrap window production never fits (1 of
  157,651 in replicate 0, about 0.2 expected per replicate); negligible, not among S1's departures.

**F1–F6 (lens 6, conformance).** 18 uncited method uses in the five scripts (12 published, 6 the
project's own) and 5 cited sources not yet in §12.1; 12 methods checked against named alternatives,
each prediction committed before its run. No code disagrees with the method it implements.
- **F1, decided by the owner on 2026-10-22** (amendment 2026-10-22; the recommended option, words to
  the code). My wording of the 2026-10-21 Box–Pierce decision put the scaling on the lag's sum, which
  squares the factor; the code, the tests and every figure the owner decided on use the squared
  correlation, Dunsmuir & Robinson's (1981) standardisation. Re-measured as a committed run
  (`study1_phase4_bp_missing_days.py words`, `phase4_diagnostics` 2026-10-22 second entry) before the
  question went to the owner. Corrected: §7.4, Appendix A, the 2026-10-21 record (annotated), the
  docstring (Dunsmuir & Robinson cited; both citations checked by web search), the test's oracle
  sentence, the registry and §12.1. The transcription test kills the words' form: 2.9% apart on its
  fixture, and a mutant to that form fails it.
- **F2, decided by the owner on 2026-10-22:** squared distances kept, registered in §6.6 step 2, and
  disclosed in `score.py`. The owner question the `study2/gdelt/anomaly/` round handed on now has its
  measurement (`study1_phase4_knn_distance_form.py`, `phase4_diagnostics` 2026-10-22), which
  reproduced the lens's scratch run exactly: Spearman 1.00000, top 1% shared at 0.995, AUC equal to
  four decimals. §12.1 gains the Study-1 scorer's row.
- **F3–F5:** corrected in place. F5's comment keeps the constant's name, which the lock record echoes;
  the period moves a noise-field fit by about 1e-7 (re-measured: 1.5e-7).
- **F6, declined:** a dated script, and the only claim that reads the SE ("within 2.44 SE across 96
  comparisons", 2026-09-19 second entry) errs conservative.

**Lens 6's conformant methods:** `box_pierce` as built (χ²₇ under every gap pattern measured); Shao's
Algorithm 1 at k = 1 and the span route; H1–H4 and L1/L2 (unit variance, uncorrelated; the physicists'
Hermite form separates); single-step min-p (size 0.0080 against the lattice bound 0.00894); Phipson–Smyth
over the day and week groups; the Bonferroni batteries; harmonic OLS; `deseason_local` and
`deseason_doy` against their own descriptions; `season_estimate`.

**Handed on by lens 6:**
- **Vacuity:** the transcription test's oracle now names the corrected form (done here); nothing else.
- **Linear:** F1's cascade, now at eight sites; F3 and F4.

**V1–V10 (lens 7, vacuity).** 73 checks examined (33 in the scripts, 40 test assertions); 24 flagged
and perturbed, plus a §2.6 sweep deleting 15 guards with no prior suspicion. No E1: the code is right on
every path checked, and the checks are weaker than they claimed.
- **Six strengthened in `src`'s tests (V1–V4, V8, V9).** Each was re-verified, then each lens
  perturbation re-run against the strengthened test after an unmutated pass. All nine mutants fail it:
  - interpolating the empty day;
  - zero-filling it in (a-iv);
  - later batches reusing the first's norms;
  - every chunk scoring the first;
  - a halved burst mean, and a 1.5× rate (the old band passed the first in the same run);
  - a count guard one day tighter;
  - the covariate guard deleted;
  - a script-level `WINDOW_SECONDS = 600`.

  The tests:
  - V1 spies on the field the run reads and requires Q to be Box–Pierce on its daily means, the
    empty day absent.
  - V2 requires the same of (a-iv)'s Q.
  - V3 runs the two port tests at batches of 7 and chunks of 500.
  - V4 tests `_draw_bursts` directly over 40,000 days, against 1/120 ± 4 SD.
  - V8 adds the no-pair test's consecutive twin and gives the covariate test a broadcastable shape.
  - V9 requires the script to import `WINDOW_SECONDS` from production and rebind neither it nor
    `math`.
- **Five annotated in the records (V3's script half, V5, V6, V7, V10).** The scripts are dated, and
  their drivers pin their bytes, so their checks stay as run and the records say what each one could
  see:
  - `targeted_power` tasks 2–4's gap of 0.0 means no probe ran there;
  - the reproduction gap cannot see a changed seed, so the archives' provenance is the driver's byte
    guard;
  - EXACT compares rates, and the per-replicate p and t of the 200 power replicates are bit-equal
    (I re-read them: true);
  - the `dsy` check cannot see leave-one-year-out (I re-ran it without the terms: 1.0 and 0.757, passing);
  - `knn_aggregate`'s scorer check is one batch.
- **Lens 3's I4 hand-off answered:** the NaN-blind guards could not have hidden a NaN in any recorded
  figure. All 10.3M stored floats across the four runs are NaN-free, and the one model outside that
  read is NaN-free by construction.

**Lens 7's retractions:** `dsy_check`'s leap-year axis, `reproduction_check` against a hook writing
into the seconds, the pin's missing-names assertion (three perturbations), `box_pierce`'s three guards
deleted (two raise a different type), the zero-fill form of V1 (killed elsewhere), `empty_days`
counting partly empty days (killed by the hollow test), `seasonal_fixes`' Part-B branch (loud), and the
partial-block and holdout-below-k guards (redundant with numpy's own refusal).

**Handed on by lens 7:** to linear, the record annotations above as written; nothing else.

**L1–L8 (lens 8, linear).** About 4,900 lines read at `acd575e`: the five scripts in full, the two
measurement scripts and the provenance test this round added, and every changed hunk of
`a178d19..acd575e` with the code around it. One E1 (L1). Every figure the chunk quotes was re-derived,
and all reproduce except one side check (L4). Each finding was re-verified before the fix.
- **L1 and the carried unit question, decided by the owner on 2026-10-22** (amendment 2026-10-22,
  second entry), each the recommended option:
  - the bursts are registered as built: one per 30 days, a 6-h exponential mean, 10× the unit,
    applied once where two overlap;
  - the unit is fixed at 0.334 and does not follow §6.8.7's Z₀. `phase4_fields` carries the literal
    as `STRUCTURE_Z0` and no longer imports the anchor; every value it derives is unchanged.

  The provenance test pins the literal to `targeted_power`'s and checks that the module reads no
  anchor. Two mutants each fail exactly one test after an unmutated pass: the anchor read again,
  and the literal at 0.335.
- **L2:** corrected in the 2026-10-21 (third entry) record, §6.8 item 5's annotation and
  `phase4_fields`' comment.
- **L3:** 2026-10-10's field gains the line, `unmeasured`; the §6.8.5 re-run's December- and
  March-peaked arms read the de-seasonalisation under the new test. Re-verified first: §6.6 cites the
  entry "under whole-day shifts".
- **L4:** the realised shares are exact expectations over the 5,449 possible starts (the lens's
  replay of the run read 0.0942 and 0.2576). The seed-99 line was re-run with the committed script:
  0.0100 gap-free reproduces, and 10% scattered reads 0.0102 (0.0042 before) where the record said
  0.0100 (0.0040). Both are annotated, and the script's docstring states the shares.
- **L5:** four sites corrected; lens 3's nominal measurement of both sets stands.
- **L6–L8:** corrected in place.

**Re-derived by lens 8, all matching:**
- `bp_missing_days` in both modes, and `knn_distance_form`;
- the scorer check, and the calendar's counts;
- C1, C3–C7 and C10's figures; V5, V6 and V10's; K2's counts; (a-iv)'s three Q;
- the reading copies' md5s.

**Lens 8's hand-offs, checked:**
- 2026-10-10's cascade: L3.
- The group wording: L5.
- 2026-10-02 (third entry)'s caveat on partly scored days: still true. That run read gap-free fields,
  and 2026-10-21 (third entry) carries the empty-day caveat itself.
- The unit's dependence on Z₀: decided above.
- `phase4_knn_archives`' streams, called disjoint from the control's: true and unpinned (an E4,
  carried).

**Lens 8's cut list, examined and not reported:**
- §7.4's "about 0.011" and §12.1's Box–Pierce row each set figures from two runs side by side;
  both are real.
- `TROPICAL_YEAR_DAYS`' "0.0088", whose construction the lens could not identify.
- The registry's S2 re-check, from an uncommitted adaptation.
- A rounded wall time, a mislabelled `_STILL` model and a "p < 0.01" print header (the code tests ≤).

**Chunk 2 CLOSED.** 57 findings, 5 E1, all decided by the owner and each the recommended option; 51
fixed, 6 declined (two each in lenses 3 and 4, one each in lenses 5 and 6).
- **By class:** E1 5, E3 6, E4 15, E5 31. **By stake:** `record · actual` 24, `verdict · latent` 8,
  `number · actual` 1 (C4, a recorded mean), `record · latent` 3, `none · actual` 6,
  `none · latent` 15. No finding is `verdict · actual`.
- **The five E1:**
  - K1: Outcome 13 carries no battery;
  - C2: the (a-ii) sizes, 1× each;
  - I1: the Box–Pierce Q pair-normalised, the empty-day count reported;
  - F1: the Box–Pierce words follow the code;
  - L1: the composite's bursts as built, and the unit fixed at 0.334.

  None moved a value, a stream or a verdict. The owner also decided K3, K7, K9 and F2.
- **No cut moved.** Two measurements were added and recorded (`bp_missing_days`, both modes;
  `knn_distance_form`). The §6.8.5 verdict of 2026-10-21 stands.
- **Carried to later chunks:**
  - the PBS bash guards and the nine drivers' "dated record" notes (chunk 7);
  - the `_start_state` copies (tier 3);
  - K7's day-of-year construction, owed before lock-in;
  - the kNN streams' disjointness pin.

## 4. Chunk 3: the rest of tier A and its drivers

`generator_battery`, `xor_edge`, `xor_verdict`, the three verifications and the L1 census (full
roster), with the 14 tier-A drivers (seams, invariants and linear). Finding numbers restart; elsewhere
they are cited as "chunk 3's K1".

| lens | commit | findings | E1 | fixed | declined |
|---|---|---|---|---|---|
| 1 commitments | `46eab09` | 5 (K1–K5) | 0 | 5 | 0 |
| 2 claims | `930e075` | 8 (C1–C8); every recorded figure re-derived | 0 | 8 | 0 |
| 3 invariants | `eb56908` | 8 (I1–I8), 61 degenerate inputs run | 0 | 5 | 3 |
| 4 seams | `e8b5966` | 5 (S1–S5), every seam of the 7 scripts and 14 drivers traced | 0 | 5 | 0 |
| 5 reuse | `ad5c52a` | 2 (R1–R2), of 20 candidates | 0 | 2 | 0 |
| 6 conformance | `d68dfb5` | 5 (F1–F5); 30 methods, rules or recorded claims checked | 0 | 5 | 0 |
| 7 vacuity | `7fd4d59` | 8 (V1–V8); 71 checks examined, 37 mutants on 23 of them | 0 | 8 | 0 |
| 8 linear | this commit | 8 (L1–L8); 3,100 lines read in full, and every hunk of the chunk's diff | 0 | 8 | 0 |

| # | Defect | Authority | Class |
|---|---|---|---|
| K1 | The lock-in gate accepts any non-empty string as a verdict's commit (`"deadbeef"` passes). The tie to the lock commit, handed to the owner at lock-in on 2026-09-28, was recorded only in a review write-up. §6.8.4's production verdict was computed at `5c56720`, its driver refuses at HEAD, and its one copy is on purgeable `/hpctmp`, where its record said a local copy also existed | the Lock-in clause; `_audit_git_commits` | E5 · record · actual |
| K2 | §6.7's "null in the linear primary M_b by construction" is owed a settlement after the registered (iv) run (amendment 2026-09-28). The debt lived in an `implemented` entry's note, §6.7 carried no pointer to the measurement against it, and the run has no driver | §6.7; amendment 2026-09-28 | E5 · record · actual |
| K3 | This chunk's OPEN block and the triage counted the never-run (iii)/(iv) verdicts as in force, the three verifications as unrun (they ran and passed), and `src/` names as the script's (11 and 6 for 2 and 1) | the OPEN block; the triage | E5 · record · actual |
| K4 | `s1-lock-in-gate`'s note said none of the verdict writers it reads has a production caller; four have | the registry | E5 · record · actual |
| K5 | `xor_edge`'s docstring and its test presented the single-draw selection as the registered rule; since amendment 2026-10-01 the rule reads a 2,400-simulation pooled estimate, whose probe is quoted in its record and is not in `scripts/` | §6.8 item 4 | E5 · record · latent |
| C1 | The census cited only the 2026-10-19 record, which says its re-fetch run is owed; it ran (job 1471410, the same blob) and nothing pointed there | `study2_acquisition_diagnostics` 2026-10-20 | E5 · record · actual |
| C2 | `s1-xor-ablation-magnitudes` quoted §6.8 item 4's superseded n = 400 rule; two siblings quoted text amended since (§2.2's "whole days", §4.1's "downloaded from the same source") and two misquoted it. Study-1 registry quotes have no gate | §6.8 item 4, §2.2, §4.1, §5.2, §9.4 | E5 · record · actual |
| C3 | K5's residue: four sentences still said `xor_edge` selected the registered magnitudes, or exists so they can be registered | §6.8 item 4 | E5 · record · actual |
| C4 | "`evaluate` requires exactly the planned count, so a short run cannot pass", in all three verifications: only gated cells are counted, and a run short on reported cells passes | the runners' `evaluate` | E4 · none · latent |
| C5 | `xor_edge` called the octave points' reproduction of 1012849 "a check"; the script makes none, and the comparison was made by hand in the record | the script | E4 · none · latent |
| C6 | "Eight octaves" for `K_MAX` (twelve), and (i)'s curve reaches α only at the span's last point, not "well inside" it | amendment 2026-09-28, third entry; 1012849's table | E4 · none · latent |
| C7 | The census record blamed its 60.7 GB peak on the final `np.unique` and asked a rerun for more; the rerun of the same code peaked at 23.4 GB for the whole job | job 1471410 | E5 · none · actual |
| C8 | The census docstring promised a count of ids repeating "inside one slice file or across files"; the code counts within-file repeat rows and no across-files split | the code | E4 · none · latent |
| I1 | A census rerun into an existing `OUT_DIR` reported that directory's earlier tree: resume keys on a day's name, which every pull and feed shares, and nothing named the root | the census's resume | E3 · number · latent |
| I2 | The census took its days from `events/` alone: a day only `mentions/` or `gkg/` held was skipped, and an empty or absent stream read as clean | the census's own claim of a full span | E3 · number · latent |
| I3 | `run_xor_ablation` at c = 0 wrote a FAIL (every rate 0.00), which the gate, auditing no c for §6.8.4, would read as demoting Outcomes 1, 4, 6 and 12; the guard checked finiteness only | φ_n = cⁿ, invariant only for c > 0 | E3 · verdict · latent |
| I4 | An untracked module under `src/` passed every pinned driver's bash guard; the verifications also make no start check, and their records and verdicts name no commit | the drivers' provenance | E3 · record · latent |
| I5 | The verifications' resume survives whole-line kills only (a torn line stops it), a crashed `evaluate` leaves an old PASS in place, and completeness counts replicates, not the planned indices | the scripts' "Resumable" | E3 · record · latent |
| I6 | An ignored, deliberately built bytecode shadow (a sourceless `.pyc` package, an unchecked-hash `.pyc`) passes both the bash guard and `source_state` | `source_state` | E3 · verdict · latent |
| I7 | `run_calibration.sh` ran its deploy guard under the system `python3` with no `PYTHONPATH`: a false FATAL without numpy, and a false pass on another checkout's venv | the guard's own claim | E3 · none · latent |
| I8 | After a census day raised, the pool drained every remaining day with the stall watchdog off | the watchdog | E3 · none · latent |
| S1 | `run_l2.pbs`: `REPO` decided no code (an editable install imports from where it was installed), `VENV` is a name the Atlas profile overwrites, and nothing recorded which code assembled the L2; `reduce_chunk.pbs` had the same shape until 2026-09-24 | the HPC drivers round's S5 | E3 · number · latent |
| S2 | §6.8 item 4's "bit-exact for c a power of two" fails at extreme powers of two: at c = 2⁻³⁰⁰ levels ≥ 2 underflow and the verdict fails, which the gate (no c audit) would read as demoting four outcomes; lens 3's c ≤ 0 guard left this open | §6.8 item 4 | E5 · record · latent (binding text) |
| S3 | Lens 3's untracked-file clause reaches no run until its driver is re-pinned: HEAD's copies refuse at their pins, and the queued location packs run `89e3eec`'s copies, without it | lens 3's I4 record | E5 · record · actual |
| S4 | Five live drivers checked the import root with `assert`, which `python -O` strips, and with no separator, so `src2/` passed; `control_sizing`'s script has no start check of its own | the gate's "imported from the clone" | E3 · none · latent |
| S5 | Live drivers did not create `OUTDIR`, so a submission without the recipe's `mkdir` died at the first `tee` with no FATAL line and no log: three named by the lens, and the two location drivers the new test found | the drivers' refusal contract | E3 · none · latent |
| R1 | The start check exists three times, and the §6.8.5 scripts' copy dropped the end check: they checked at start and stamped the commit current at write time, so a commit landing mid-task was stamped on records the old code computed, which composition accepts when every record names it | §6.8 item 5 ("the commit of the code that computed it") | E3 · record · latent |
| R2 | The battery spelled its verdict path twice; renaming the written one silently disabled LB6's refusal before any run, and its test's writer ignored the path | LB6 | E3 · none · latent |
| F1 | §6.8 item 4's "a draw that low has probability 0.059": 358 or fewer is 0.041 at the pooled 0.9204; 0.059 is the chance of a draw below 0.90 (359 or fewer), and the record gave it at 0.920, where it is 0.0625 | the exact binomial | E5 · record · actual (binding text) |
| F2 | The §6.8.4 verdict's "both rates within one standard error": (ii) is 0.010 from the pooled 0.960, about 1.2 SE at the record's own 0.009 | the binomial SE | E5 · record · actual |
| F3 | The replicate rule asks 900 of a rate read against 0.90, and the magnitude selection read a single n = 400 draw against it; the floors list omitted the selection, and the 2026-10-01 re-basing was disclosed only as made after the edge run | §6.8's replicate counts | E5 · record · actual (binding text) |
| F4 | (iii)'s separation reads its 0.10 bar on the largest of 11 estimates, which the 900 floor does not resolve: half the flat curves at a true 0.086 fail; §6.8(v)'s visibility bar has the same shape over 7 | §6.8's replicate counts | E5 · record · latent (binding text) |
| F5 | The lag record said the approximation understates misreads in both weakest cells; the data supports it in one (P = 0.41 and 0.021) | the binomial and Poisson tails | E5 · none · actual |
| V1 | R1's end check was tested at two of its six writes; the other four, the §6.8.5 verdict among them, were reached by no test, and deleting any of them passed | R1's own claim | E4 · none · latent |
| V2 | The quote gate dropped every comparison: `normalise("power ≥ 0.80") == normalise("power ≤ 0.80")`, so a registry quotation with both of §6.8 item 3's gates reversed passed | the binding text | E4 · none · latent |
| V3 | `run_calibration.sh`'s two refusals both exited 1, so the other-tree test passed with its refusal deleted, by falling through to the superseded-construction misdiagnosis I7 had fixed | I7 | E4 · none · latent |
| V4 | No census test read the events counts the census exists for, and the fixture wrote the ids as the dates, so the two null counts were one count | the census's hand-count oracle | E4 · none · latent |
| V5 | Both verdict drivers' end check was tested for a new commit only; a tree turned dirty at the same commit, an uncommitted edit a spawned worker imports, wrote | the drivers' docstrings | E4 · none · latent |
| V6 | The census's refusal of a missing stream directory had no test; skipping the absent stream wrote a clean `census.json` | I2 | E4 · none · latent |
| V7 | The arm-slot test read only `src`'s slots, so moving one onto a script's slot passed; the reservation comment named three of the scripts' four | the seeding scheme | E4 · none · latent |
| V8 | `TestTheEdgeGrid`'s monotone fixture let a first-crossing or last-point selector pass, and nothing pinned `edge_seed()` | `xor_edge`'s docstring; the 2026-10-01 record | E4 · none · latent |
| L1 | I1's fix keyed the census's resume on the root's path, where a re-fetch lands, so a tree replaced there resumed with the old tree's counts at exit 0; and its root check read the hidden temporary a killed write leaves, so an empty one stopped every later start | I1; I8's refusal, which reads these counts | E3 · number · latent |
| L2 | S1's commit line used `git -C`, which Atlas's git 1.8.3 lacks, so on the cluster the L2 log always read `code=unknown`; lens 7's assertion took its oracle from the workstation's git | S1; `phase4_diagnostics` 2026-09-26, fifth entry | E3 · record · latent |
| L3 | R1 missed one writer: the scan's chunk records resolved their own commit after the task started, so a commit in between labelled chunks the old code computed, and a resubmission's block record named code that computed none. `xor_edge` has no start or end check | R1 | E3 · record · latent |
| L4 | V2 kept direction, but the quote gate still erased a bound's sign, a subscript index and an exponent: §7.8-C2's rule quoted with `d < 1.96·SE(d)`, or γ̂₂ for γ̂₁, or 10⁻⁶ for 10⁻⁴, passed | the binding text | E4 · none · latent |
| L5 | S2 bounded the bit-exactness claim in the binding text and one script; the runner's docstring, `xor_edge` and `xor_verdict.pbs` still said it of every power of two, and the verdict file is not bit-exact across c (its echoed c differs) | amendment 2026-10-22, third entry | E4 · none · latent |
| L6 | V3 told another tree (3) from the superseded construction (1), but a crash in the guard is Python's 1, so a renamed function read as the superseded construction: job 994638's class of false FATAL | the guard's comment | E3 · none · latent |
| L7 | `run_calibration.sh` refused the 2026-08-22 record by file name only (a symlink or an unedited copy passed), and appended to an untracked, unignored log in the tree that its own dirty check then reported | S2 (chunk 4) | E3 · none · latent |
| L8 | The ρ ≥ 0.65 transfer driver's WHAT block was the floor-90 driver's, copied: it named the floor-90 plan, which `transfer` refuses, and v4's 8 fixed scenarios, which the scope cuts to 4 | the script's plan check; `fixed_transfer_scenarios()` | E4 · none · latent |

**K1–K5 (lens 1, commitments).** All 1,046 lines read, every finding re-verified before the fix. No
E1 and no number or verdict moves. One owner question, deferred to lock-in, is now registered.
- **K1:** `s1-lock-in-verdict-commit-tie` is registered `absent` beside `s1-calibration-lock-record`,
  and the Lock-in clause's mapping comment names it. The verdict file was checked on Atlas: 3,032
  bytes, md5 `328d004e…`, the only copy; the 2026-10-01 (second entry) record is corrected. The
  tie's form is the owner's at lock-in. The lens's options:
  - (a) each verdict's commit equals the lock commit, clean;
  - (b) its import closure equals the lock commit's, so doc-only commits pass;
  - (c) every verdict is re-run at the lock commit by procedure, disclosed, with no gate;
  - (d) the present behaviour, disclosed.

  Under (a) or (b), §6.8.4's verdict needs its driver re-pinned and a re-run.
- **K2:** `s1-section-6-7-nonlinear-reading-settlement` is registered `absent`, and §6.7 carries an
  in-place pointer to the 2026-09-28 measurement and §6.8 item 3. It adds no rule; the owner's
  decision of 2026-09-28 stands.
- **K3:** the OPEN block and the triage are corrected. The verifications move to tier B and their
  three drivers to C; chunk 3 keeps all six on its roster.
- **K4:** the note is corrected; the status stays `implemented_unwired`, since the gate has no caller.
- **K5:** both docstrings say what the single-draw selector is and where the registered rule's
  estimate came from.

**Lens 1 found clean:** §6.8.4 at the gate (every registered default audited bit for bit, the 400
floor, the demotion set {1, 4, 6, 12}); the battery's defaults against the registered values, and
its c checked against §9.1's selection; §11's fresh streams for §6.8.4 and the battery; the
verifications' bytes unchanged since their pre-commit SHAs; and the census, which carries no
commitment, so its absence from the registry is correct.

**Handed on by lens 1:**
- **Claims:** `xor_edge`'s "eight octaves" for `K_MAX` (twelve); its "must equal 1012849's: a check",
  which the script does not make; the census docstring's run (2026-10-19, not job 1471410).
- **Invariants:** the census takes its days from `events/` only, so a `mentions/` or `gkg/` day with
  no events partition is skipped silently.
- **Seams:** every pinned driver refuses at HEAD (10 of 14); `generator_battery` has no driver.
- **Reuse:** the `_start_state` copies.
- **Vacuity:** `TestTheEdgeGrid` pins the single-draw selector (its docstring now says so).

**C1–C8 (lens 2, claims).** All seven scripts read in full; each finding re-verified before the
fix. No E1 and no number or verdict moves: every figure in the three verification records, the
§6.8.4 verdict record and the two census tables re-derives exactly from what is on disk.
- **C1, C7:** the 2026-10-19 record's "owed" bullet points to the discharging run, and its memory
  sentence is corrected from that run's recorded peak alone (the lens's bytes-per-id measurement
  was a scratch run, so it is not cited). The census docstring names the run.
- **C2:** five registry quotes corrected, each with the text it once quoted where the text was
  amended. I re-ran the lens's scan over all 59 Study-1 quotes of `pre_registration.md`: the four
  it still flags are its own normalisation (α against "alpha", ρ against "rho", markup), all present
  in the text. A gate for these quotes is carried to the chunk's close (`test_binding_quotes.py`
  covers only `proposal_study2.tex`).
- **C3, C5, C6:** `xor_edge`'s docstring, the triage row and the OPEN block corrected. The octave
  floats' equality stays pinned by `test_its_octave_points_are_the_factor_2_runs_grid_exactly`.
- **C4:** the doc side, as the lens recommends. Making `evaluate` count reported cells would add a
  completeness rule the pre-commitment did not make; the recorded runs had 200 in every cell.
- **C8:** the docstring says what is counted. Both pulls read 0, so no figure moves.

**Re-derived by lens 2, all matching:** `edge_seed()` 2415238380; the 49-point grid and its octave
floats; the registered defaults bit for bit at k = 31 and k = 11; the §6.8.4 verdict file's
rates, commit, seed and echoes; the pooled probe's md5 from its record; power-of-two c leaving all
96 p-value tuples unchanged at a tiny geometry; every gated and reported count of the three
verifications; the census's 4,044 days (identical sets in the three streams on the first pull) and
its counts on a synthetic tree, run with `gcpsig` unimportable; the 3.11 pool hang at workers × cap.

**Handed on by lens 2:**
- **Invariants:** a torn last line in a verification's `<label>.jsonl` stops its resume
  (`JSONDecodeError`); the re-fetch's per-stream day sets were never compared.
- **Seams:** `study1_xor_edge.pbs` line 13 repeats C5's unmade check.
- **Vacuity:** the census has no test (the lens's synthetic tree is a ready oracle); the
  verifications' `evaluate` exit codes are untested through the scripts.
- **Linear:** `xor_verdict`'s "bit-exact across c": the rates are, its `config_echo.c_phi` is not.

**I1–I8 (lens 3, invariants).** The seven scripts and the 14 drivers, 61 degenerate inputs or guard
cells, each through a real script or driver. No E1 and no recorded number or verdict moves: for the
English re-fetch the mentions totals equal the campaign's, so no mentions day was skipped (whether a
gkg day was cannot be read from any record, which counted claims, not rows).
- **I1, I2, I8, fixed in the census**, which runs again on the Translingual L1:
  - each day file and `census.json` name the L1 root, and a rerun into another root's `OUT_DIR` is
    refused;
  - the days are the union of the three streams, each stream's partitions, files and empty
    partitions are counted, gkg rows beside claims, and a missing stream directory is refused;
  - a day that raises stops the run with status 1.

  Its first test file, `tests/study2/gdelt/clustering/test_l1_invariant_census_script.py`, runs
  the script on hand-counted trees. Writing it found a defect in the fix: `os._exit` left each
  spawned worker alive holding the output pipes, as the stall exit always had, so both exits now
  kill the workers first. Five mutants each fail it: events-only days, no root check, a drained
  pool, no empty-partition count, and no kill (by its timeout).
- **I3, fixed in the runner:** `run_xor_ablation` refuses c ≤ 0 beside its non-finite refusal; a
  mutant restoring the finite-only guard fails the new test's three cases.
- **I4, fixed in the seven drivers that run again:** the guard refuses an untracked file under `src/`
  or the driven script. Checked by hand in a scratch clone (refused with one, past the guard
  without), pinned by `test_a_driver_that_runs_again_refuses_an_untracked_file`, which fails when
  the clause is removed. The drivers of recorded runs are left as they ran.
- **I4, I5, declined in code for the three verifications:** they ran and passed, and the follow-ups
  need cells their plans lack, so a code change buys nothing for a recorded run. Each script now
  says what a re-run must fix first, and the three records' "byte-identical" carries the limit.
  The runner files differ from their pins by refactors only, but code they import has moved (§7.8-C2's
  one-sided reading), so an `evaluate` at HEAD is not a re-reading of the recorded run.
- **I6, declined:** both vectors take a deliberate build, and refusing every ignored file would
  refuse every run. `source_state`'s docstring states the scope.
- **I7, fixed:** the interpreter check runs first, the guard runs on `$CAL_VENV`'s interpreter with
  this clone's `src`, and a `gcpsig` from another tree is refused. Two behavioural tests drive the
  script; each fails on its mutant (the old script; no root check).

**Handed on by lens 3:**
- **Seams:** five drivers check the import root with `assert …startswith(…)`, which `-O` strips and
  which has no separator, where the other five use `sys.exit` with `os.sep`; `xor_verdict.pbs` does
  not create `OUTDIR`.
- **Reuse:** the three verifications share `_read_records` and `cmd_evaluate`.
- **Vacuity:** the verifications' `run` and `evaluate` have no script-level test (lens 3's fixtures
  are in its scratch directory).
- **Linear:** `xor_edge.py` resolves `run_provenance` after the run and makes no dirty check.

**S1–S5 (lens 4, seams).** Every seam of the seven scripts and 14 drivers traced in both directions,
at HEAD and at each recorded run's pin. No E1 and no recorded number or verdict moves: the in-force
§6.8.4 verdict reads clean through the HEAD gate.
- **S2, decided by the owner on 2026-10-22** (amendment 2026-10-22, third entry), the recommended
  option: §6.8 item 4's float64 sentence is bounded to the powers of two at which no level under- or
  overflows, every one on the §9.1 grid, with the arithmetic that shows the edge (c = 2⁻³⁰⁰ puts
  level 2's c⁴ below float64's smallest positive number); the lens's scratch run is not cited. The
  verdict's driver refuses a `--c-phi` off `LOCKED_PHI_C_GRID` before anything runs, and a mutant
  without the refusal fails the new test's three cases.
- **S1, fixed as `reduce_chunk.pbs` was:** `run_l2.pbs` takes its interpreter as `L2_PYTHON`, puts
  `$REPO/src` first, refuses any other `gcpsig`, and prints the commit; the README's recipes pass
  `L2_PYTHON`, and its "always passes `--chunk-days`" is corrected. A test drives the driver with a
  `gcpsig` from another root (refused before its banner) and as deployed (this clone's code); the
  old driver and a mutant without the refusal each fail it.
- **S3:** the record is corrected where it lives, the live-driver set's docstring in
  `test_calibration_guards.py`, which now says the rules reach a run only once its driver is
  re-pinned.
- **S4, S5:** the five drivers use the `sys.exit` form with `os.sep`, and every live driver creates
  `OUTDIR` before its first log line. Two tests over the live set pin both; the S5 test found that the
  two location drivers lacked it too, where the lens had them creating it. A mutant of each fails.
  `study1_xor_edge.pbs`, a record, is left as it ran.

**Held by lens 4:** the census's new keys break no reader; the `c ≤ 0` refusal breaks no caller; the
untracked clause holds in a bundle clone, with `__pycache__`, with a `.venv` inside the clone and with
an `egg-info`; the verifications' records carry every key HEAD's summarisers read; BLAS threads leave
the Gram matrices md5-identical at 1 to 8.

**Lens 4's cut list, one item recorded:** the gate's temporal audit reads a verdict file's mtime, so
the preserved §6.8.4 copies (made with `-p`) are refused once `registered.yaml` exists, and a plain
copy would pass. That is now on the lock-in question's registry entry (`s1-lock-in-verdict-commit-tie`).

**Handed on by lens 4:**
- **Reuse:** `generator_battery` and `xor_verdict` compare their start and end commits, while chunk 1's
  Phase-4 scripts discard `start_state`'s return and stamp a write-time commit.
- **Vacuity:** no test pins `edge_seed()` = 2415238380.
- **Linear:** the ρ ≥ 0.65 driver's header names the floor-90 plan, which `transfer` refuses;
  `scan_run.pbs` has no index-range check; `run_calibration.sh` refuses the record job by basename
  and appends to an untracked, unignored `submissions.log`.

**R1–R2 (lens 5, reuse).** 20 candidates examined, 2 kept. No E1 and no recorded number, record or
verdict moves: the eight Type-I records of the 2026-10-21 re-run name `b4efe77`, whose `src/` and
driver equal the pin `14e3bac`.
- **R1, fixed in `src` and the two §6.8.5 scripts:** `phase4_control_run` gains `unmoved(commit,
  driver)`, the end check beside `start_state`, and `run_provenance` takes the start commit as
  `git_head`. `study1_phase4_control_run.py` (task, fit-response, compose) and
  `study1_phase4_scan_run.py` (emission, fit, block) check that nothing moved before each write and
  stamp the start commit. Five tests: `unmoved` on a real repository with a commit made between the
  two checks, and the task and emission entry points with the write-time resolver made to name
  another commit. Four mutants each fail one: either end check removed, the write-time stamp
  restored, `unmoved` never refusing. The scan's chunk records already took their commit before the
  scan began, so a commit mid-scan now refuses the block record and leaves the chunks naming the
  code that ran.
- **R1's consolidation, declined:** moving `start_state` into `_verdict.py` and the battery and
  `xor_verdict` onto it would end the third copy, but those two already agree (same predicate, same
  end check) and the move costs 17 monkeypatch rewrites and two re-pinned production drivers for no
  change in behaviour. The verifications' owed start check (their "Before any re-run" block) should
  import `start_state` and `unmoved` rather than add copies.
- **R2, fixed:** one `verdict_path` for the refusal and the writer, and a test that writes the
  file the first run's writer was handed and requires the second run to refuse before running; the
  rename mutant fails it.

**Declined by lens 5, among 18:** the verifications' shared helpers (records; each copy's "Before
any re-run" block names its gaps); the import-root check's four spellings (one predicate, every live
one with the separator, pinned); the verification drivers' re-typed plan constants (a deliberate
cross-check); `xor_edge.grid()` against the runner's defaults (bit-equal at k = 31 and 11); the
census's whitespace trim against the projection's `str.strip()` (equal on all 1,112,064 code points);
`study2_kill_p95_population_effect.py`'s copy of the census pool loop (diverged, but a tier-B record
pinned to `d67242f`).

**Handed on by lens 5:**
- **Vacuity:** `test_the_arm_slots_are_pairwise_distinct` reads only `src`'s `_ARM_*`, not the
  scripts' 8, 11, 20 and 21.
- **Linear:** `event_set_calibration.py`'s "8, 11 and 20 are taken by scripts" leaves out
  `study1_protocol_null_rate.py`'s 21; `xor_edge` can pass its start commit to `run_provenance`.

**F1–F5 (lens 6, conformance).** 30 methods, rules or recorded statistical claims, each against a
named alternative. No code departs from the method or rule it implements, and nothing moves: no
number, verdict, stream or cut. Every other figure re-derives: the pooled SEs, the "about 0.20", the
P(passes) table, the lag predictions and P(≥ 2 | λ = 0.22), the dead-harness edges, both generator
units.
- **F1, F3 and F4, decided by the owner on 2026-10-23** (amendment 2026-10-23), each the recommended
  option:
  - F1: §6.8 item 4 names the event and the rate; the 2026-10-01 entry and record are annotated;
  - F3: the floors list and Appendix A gain the magnitude selection's 900, met by the registered
    2,400, and §6.8 item 4 notes the n = 400 basis was under it;
  - F4: both rules stay, and §6.8's replicate counts disclose each bar's effective level (0.086 over
    11 points, 0.088 over 7), computed in closed form from the binomial.
- **F2, F5:** the two record sentences are corrected in place.
- **Romano (1990) and Chung & Romano (2013)** are now cited in `xor_ablation`'s References for the
  level-1 test's validity at equal sizes, with the 2026-09-27 record's unequal-size figures; both
  citations were checked by web search. The mechanism is unpinned, so it has no §12.1 row yet.

**Noted by lens 6, a check owed, and made:** the six per-seed (ii) rates at k = 12 (0.845–0.923)
looked overdispersed from their endpoints. Read from `1014030`'s six JSONs on Atlas (357, 358, 356,
338, 369 and 347 of 400), the dispersion χ² is 13.8 on 5 df, p = 0.017, while the other three cells
are binomial (p 0.61–0.73). On the between-seed SE (0.0108) the bracket's 0.885 sits 1.35 below 0.90,
not 2.2. The selection reads the point estimate, so k = 11 stands; recorded on the 2026-10-01 entry,
cause not established.

**Handed on by lens 6:**
- **Vacuity:** `TestTheEdgeGrid` uses a monotone curve, so a first-crossing `smallest_reaching` passes
  it; nothing pins the level-1 test's unequal-size behaviour.

**V1–V8 (lens 7, vacuity).** 71 checks examined: 19 in-script checks of the seven scripts and 52
tests across the ten files on the surface. 23 were perturbed with 37 mutants, after four positive
controls and an unmutated control per file; 21 mutants survived into the 8 findings, 9 flagged checks
were killed and retracted, and 6 survivors were cut. No E1, and nothing moves: every finding is a
test or a check that could not fail. Each was re-run before the fix, and every named mutant now
fails a test.
- **V1:** the response fit, the §6.8.5 verdict (`cmd_compose`), the scorer fit and the scan block
  record are driven as the task and the emission were: the write names the start commit while the
  write-time resolver names another, and a move refuses it. Six mutants fail: each of the four end
  checks deleted, the verdict stamped with the write-time commit, the fit record's `git_head`
  dropped.
- **V2:** `binding_quotes.normalise` keeps a comparison as a word, one per direction (`≥`, `>=` and
  `\geq` all read `ge`; `≲`, `≳`, `<`, `>`, `≠`, `≪` and `≫` likewise). The real registry and
  docstrings still pass, and the lens's two-edit reversal of `s1-synthetic-injection-power-gate`
  fails with both fragments named. Testing it found an older gap, which loses rather than passes: a
  LaTeX Greek command before a subscript (`\rho_w`) lost its letter, since `_` is a word character
  to `\b`; command names now end at the first non-letter.
- **V3:** the other-tree refusal exits 3 and its test asserts 3; a mirror test runs a guard that
  finds the superseded construction and asserts 1. Deleting the refusal, the heredoc's status 2
  becoming 1 and the refusal exiting 1 each fail.
- **V4, V6:** `_events` takes its dates apart from its ids. A hand-counted day in which every events
  count differs from every other (6 rows, 1 null id, 2 undated, 1 within-file repeat, 3 distinct, 2
  repeated, 2 rows beyond first; one zero and one negative KILL) is compared whole, and a tree with no
  `gkg/` must exit 1 with no `census.json`. Mutants A1–A5 each fail.
- **V5:** both mid-run tests run over a new commit, a dirty tree and an unreadable tree at the start
  commit, and `xor_verdict`'s dirt test reads both calls. C1, D1 and C2 fail.
- **V7:** a test reads every integer `arm=` the scripts pass (8, 11, 20, 21) with `ast` and requires
  `src`'s slots to be apart from them; the comment names 21. Slot 11 runs on another master seed, so
  its collision would be harmless; the test reserves all four, as the comment always did. Moving O8's
  slot onto 8, or the (iii) positive control's onto 21, fails.
- **V8:** a curve that dips and recovers, in both orders, selects 0.1, and `edge_seed()` is pinned to
  the recorded 2415238380 and kept apart from `RNG_SEED`. B1–B4 fail.

**Two of lens 7's cuts, closed anyway, each one assertion on this chunk's own fix:** `run_l2.pbs`'s
`code=` line is checked against git's HEAD (S1's third leg; deleting the line passed), and the
battery driver's test reads the run's arguments, as `xor_verdict`'s does (hard-coding `c_phi=1.0`
passed; the lock-in gate's c audit would have caught it downstream).

**Cut by lens 7, recorded:**
- `run_l2.pbs`'s `PYTHONPATH` export is unpinned, since the test environment resolves `gcpsig` to
  `REPO/src` already; production refuses loudly without it.
- The three verifications' `evaluate` exit status is untested: with `return 0`, a FAIL fixture exits
  0 while printing "VERDICT: FAIL" and writing `passed=false`. Its one consumer is a hand-run, so it
  joins each script's "Before any re-run" list.
- `test_the_unit_does_not_follow_the_anchor` checks the bare import name only, so an aliased import
  passes.
- The `_RUNS_AGAIN` rules are static by declaration: `mkdir -p "$OUTDIR/log"` under a `logs/` LOG, or
  the untracked clause inverted, passes them, and both fail loudly at job start.

**Lens 6's unequal-size hand-off, not taken up by lens 7 and left as recorded:** no registered run
of the level-1 test is at unequal sizes, so its behaviour there is the 2026-09-27 record's figures,
now cited in `xor_ablation`'s References, and no test pins it.

**Handed on by lens 7:**
- **Outside this surface:** `gcpsig.audit.amendments.normalise`, the amendment gate's, erases
  direction the same way (`≥` and `≤` both vanish). Its docstring declares letters and digits
  deliberate, and its own tests have not been run against the mapping; it goes to the next round
  over `audit/`.
- **Linear:** `event_set_calibration.py`'s slot comment is corrected here (lens 5's item).

**L1–L8 (lens 8, linear).** 3,100 lines read in full (the seven scripts and 14 drivers) and every
hunk of the chunk's diff, 35 files. No E1, no binding text, and nothing moves. Five of the eight
were this chunk's own fixes, each solving the case in front of it and not the next one out (L1 of
I1, L2 of S1, L3 of R1, L4 of V2, L6 of V3); the lesson of 2026-09-07 held again. Each was re-run
before its fix, and every mutant below fails a test.
- **L1:** each day file lists its partition (every stream's slice files, by name, size and
  mtime), and a rerun censuses again any day whose listing changed; the root check reads
  `[!.]*.json`. Tests: a tree replaced at the same root gives the new tree's hand count, equal to
  a fresh `OUT_DIR`'s, and an empty `.{day}.json` does not block the resume. Three mutants fail:
  the changed days ignored, the listing never compared, the temporaries globbed.
- **L2:** `git rev-parse HEAD`, run in `REPO`. The driver test now runs under a git that refuses
  `-C`, as 1.8.3 does, with the oracle from the real git; restoring `-C` fails it.
- **L3:** `scan_and_save_chunks` takes `git_head`, and `cmd_scan` passes its start commit. Tested
  in the library (records name the commit handed in while the resolver names another) and at the
  driver (V1's block test reads what it hands down); either half reverted fails. `xor_edge`'s run
  is a record, so its gap joins a "Before any re-run" note, as the verifications' did (lens 3, I4).
- **L4:** a sign before a number (`−`, `⁻`, `₋`, or a hyphen before a digit outside a word or date)
  and each superscript or subscript digit are kept as words. The real registry and docstrings
  still pass. Three cases on the real text, each quotation required to be read, catch the sign,
  the index and the exponent; my first fixture was under the 18-character minimum and was not read
  at all, which the read assertion now guards.
- **L5:** the three sentences are bounded to the §9.1 grid, and the verdict driver's two now say
  that the rates and pass are bit-exact across c and the echoed c is not.
- **L6:** the guard's statuses are ones Python never uses for itself: 3 for another tree's code,
  5 for the superseded construction (exit 1, as before), and anything else, a crash among them,
  exits 4 as "the guard did not run". The mirror test runs the real interpreter's crash. Four
  mutants fail: a crash read as superseded, the superseded arm dropped, the root status at 2, the
  root arm dropped.
- **L7:** the record is refused by content as well, against git's blob of it (`hash-object`
  follows a symlink), and the log is written under `OUTDIR`. A symlink and a copy are each refused;
  dropping the content check fails both.
- **L8:** the header names this branch's plan and the 4 fixed scenarios.

**Lens 4's index-range hand-off, answered:** `scan_run.pbs` had no index check, and none was needed
at its pin (`18425fd`'s script refuses an index of 15 or more). HEAD's script has 20 blocks, 15-19
the recall replicate's, so a re-pin would have let this driver run them. The driver now refuses an
index outside 0-14, as `recall_run.pbs` refuses one outside 15-19. Exercised in isolation (0 and 14
run; 15, 19 and -1 exit 2); untestable through the driver at HEAD, which refuses at its pin first.

**Cut by lens 8, recorded:** negated or compound relations (`\nleq`, `≰`, `\geqq`) unmapped, with no
occurrence in either text; a decimal point erased (`1.5` reads as `15`), shared with
`amendments.normalise` and handed with it; `xor_verdict` accepting 1.5 and 3.0, owner-decided
(amendment 2026-10-22, third entry); the level-locus driver's EVALUATE line lacking `PYTHONPATH`,
disclosed in its "Before any re-run" block; four reasoned items (hidden directories read as days,
a forked pool's sibling emissions on a raise, the kNN fields written before `_unmoved`, paths with
spaces in `qsub -v`); the verifications' untracked clause, declined by lens 3.

**Handed on to tier B (chunks 4a and 4b):**
- **Invariants:** any script that resumes by file name under a canonical root, or globs `*.json`
  beside its own hidden temporaries, has L1's two shapes; grep `glob("*.json")` beside
  `os.replace`.
- **Linear:** grep tier B's drivers and scripts for `git -C` (L2); on this surface only
  `run_l2.pbs` had it.

**Chunk 3 CLOSED.** 49 findings, 0 E1; 46 fixed, 3 declined (all lens 3: the verifications' I4 and
I5 in code, which their "Before any re-run" notes record, and I6, a deliberately built bytecode
shadow). Four binding-text changes, each decided by the owner with the recommended option:
S2 (amendment 2026-10-22, third entry) and F1, F3, F4 (amendment 2026-10-23).
- **By class:** E3 18, E4 15, E5 16. **By stake:** `record · actual` 11, `record · latent` 8,
  `number · latent` 4, `verdict · latent` 2, `none · actual` 2, `none · latent` 22. No finding is
  `verdict · actual` or `number · actual`.
- **Nothing moved:** no value, stream, verdict or cut. One check was measured and recorded (the
  §6.8.4 probe's overdispersed (ii) cell at k = 12, `23997a4`; k = 11 stands), and the §6.8.4
  verdict was copied off purgeable `/hpctmp` (`8438b45`).
- **Built during the chunk:** Study 1's quotation gate (`e8d937a`), which lenses 7 and 8 then made
  read direction, sign, index and exponent; the census's first tests; the §6.8.5 records' start
  commit at every write.
- **Carried:**
  - the lock-in commit tie (K1) and §6.7's settlement (K2), both registered `absent`, to lock-in;
  - re-pin items: `xor_edge`'s start check, the verifications' five gaps, `scan_run.pbs`'s index
    check exercised through the driver;
  - `amendments.normalise`'s erased direction, sign and decimal point, to the next `audit/` round;
  - K7's day-of-year construction, before lock-in.

## 5. Chunk 4a: Study 1's tier-B scripts and Study 2's chance-claim measurement

`level_locus_parity`, `era_resolution`, the two weekday scripts, `protocol_null_rate`,
`splice_visibility` and `test_d_band_reading`, with `sweep_chance_claims` and
`sweep_envelope_small_b`: 9 files, 3,649 lines, each the measured basis of a decision in force or
of an open owner question. Tier B's roster: claims, invariants and linear. Finding numbers restart;
elsewhere they are cited as "chunk 4a's C1". OPEN block: `docs/review_process.md`, "Chunk 4a
OPENED".

| lens | commit | findings | E1 | fixed | declined |
|---|---|---|---|---|---|
| 2 claims | `2985d58` | 8 (C1–C8); every recorded figure re-derived or its source named | 0 | 8 | 0 |
| 3 invariants | `7838cdd` | 7 (I1–I7); 41 degenerate inputs run, every record set checked for exposure | 0 | 6 | 1 |
| 8 linear | this commit | 8 (L1–L8); about 4,850 lines read, and every hunk of the chunk's diff | 0 | 8 | 0 |
| **chunk 4a** | | **23** | **0** | **22** | **1** |

| # | Defect | Authority | Class |
|---|---|---|---|
| C1 | `study2_sweep_diagnostics` 2026-10-10 read survival across rungs as strong evidence against chance, measured at c = 1 only; the rungs' half-level rejections correlate 0.37 at c = 0.25 and 0.13 at 0.5, against 0.07 at c ≥ 1, and 5 of c = 0.25's 11 τ_s = 3 claims are τ_s = 15 claims too | the records | E5 · record · actual |
| C2 | Amendment 2026-10-10 (second entry) re-registered Phase 4's calendar and did not list `phase6_diagnostics` 2026-10-10, whose Phase-4 rates read the pre-repair records; the measurement gate reads only the entries an amendment cites | the measurement cascade | E5 · record · actual (binding text) |
| C3 | `protocol_null_rate` said Test C moves the verdict only when A is marginal, and called its unrun-C default "never read"; C moves it in three of A's four zones, and 1,091 of the 1,450 Outcome-2 replicates are that default (about 52 would read 11) | `combined_verdict` | E5 · number · actual |
| C4 | `phase4_diagnostics` 2026-10-21 and `s1-control-fresh-streams` said `protocol_null_rate` "reproduces the §9 calibration's replicates", in a stream audit; it reproduces their construction on its own slot, 21, and draws none of them | the seed entropy | E5 · record · actual |
| C5 | The netvar-matched sign-mixed push's "10.5× the ρ\* point and 6.0× coherence at ρ_w" is the independent-sign value; the balanced set the harness draws is 9.0× and 5.2× at n = 450 (harness mean 0.3 SE from it, 4.5 SE from the record), the bias amendment 2026-10-01 (third entry, C2) applied to the level-1 share and not to these | the unbiased estimator | E5 · number · actual |
| C6 | `level_locus_parity` "reproduces every number" of 2026-09-17 with "three subcommands": it has five, and since `638d315`'s δ²/200 fix three of them no longer reproduce their records (≤ 0.0013, no region moves); its `d_eq` is the old model's | the records | E5 · record · latent |
| C7 | `era_resolution`'s audit p-values "must equal" 1010189's; `evaluate` writes a verdict when the audit differs or is absent (chunk 2's C9 shape) | the code | E4 · record · latent |
| C8 | `phase6_diagnostics` 2026-09-28 said the recorded §9 curves read power 0.96 at ρ_w; 0.96 is route (c)'s c = 0.5 figure of 2026-07-10, and the curves read 1.00 (c = 0.5) and 0.98 (c = 1) | the curves | E5 · record · actual |

**C2, decided by the owner on 2026-10-23: added as unmeasured.** Amendment 2026-10-10 (second entry)
now lists `phase6_diagnostics` 2026-10-10 as **unmeasured**, with the re-read: the same fields give
62 of 9,900 on the re-registered calendar, and the arm on its fresh streams 82, so the strict
headline would read 0.015–0.017 (recorded 0.016) and the lenient 0.044–0.046 (0.045), inside the
recorded interval; the registered route and Q are not re-read. The phase6 entry carries the matching
note. The entry was committed the morning the amendment was made and cites none of it, so
`test_measurement_cascade.py` could not see the omission. No rule closes that: the gate would need
each record's inputs, which an entry states only in prose. Reading copy refreshed.

**The rest are record and docstring corrections**, each a dated note beside the sentence it corrects,
which stays as written (so C1's "or across rungs" sentence is still there, now bounded beneath):
- **C1** bears on the open multiplicity question, which stays the owner's: any count of curves
  should treat the two rungs at c < 1 as near one curve, as it treats a function and its own arm.
- **C3:** the docstring and the comment now say what the default decides; the routing table carries
  the 1,091 and the 52. No positive count, and neither headline, moves.
- **C4** also corrects the script's slot comment (the calibration uses 1–7, 9, 10 and 12; 8 and 11
  are the sub-path scripts').
- **C5** is in the record and in the script's `profiles` docstring, which now says its sign-mixed
  shift has independent signs. The 20 of 20 detection the persistence conjunct rests on stands.
- **C6:** a "Runs at" block names the three commits the records were written at, what differs at
  HEAD and why `d_eq` mixes the models on a re-run; the usage lists `lag`.
- **C7** is a text fix, as chunk 2's C9 was: the recorded audit was EXACT, and changing the
  evaluator would change a dated script whose record reproduces.

**Lens 2's re-derivations** (its report's table, kept in the round's scratch): the tree's 0.016, 0.045,
0.018, 0.047, 0.026 and 0.054, its zone counts and Wilson interval, Test C's AUCs; Study 2's S1–S4
rates, primary-only and production readings, per-half sizes, the re-pairing test, the shared-chance
correlations and the small-B envelope; every parity, persistence and lag value; the ERA-NOMINAL counts
and audit; the weekday 606 and 407 of 9,900 and their Wilson intervals; Test D's band figures; the
splice tails and routing. All match but C1's, C3's, C5's and C8's. Not re-run: `harness` (43
minutes) and `weekday_visibility` (it would draw production-grid replicates from the design streams).

**Cut by lens 2, recorded:** `s1-test-b-fwer-fallback`'s "the level with the widest null sets the max
distribution", which the null argmax shares (0.21, 0.17, 0.17, 0.19, 0.26) do not bear out, off this
surface and carried to lock-in reminder (2); three 2026-10-10 wordings (the "twice the largest"
comparison, the floor "just inside" the 0.005 tail, a domination trigger defined only under
injection); "rungs 0.08" against 0.074, now corrected with C1; "autocovariance excesses" for raw
cross-moments; the netvar-matched push's "exactly (N−1)ρ_w", off by the d²/200 loss (2e-4 relative);
`era_resolution`'s "unchanged since `ec6f8b4`" (only docstrings changed); figures recorded only on
Atlas (the visibility Q table, the splice rates, the wall times).

**Handed on.** Invariants: `chance_claims summarise` reads whatever `rep_*.json` exist, checking B and
the family count but not that replicates 0–383 are present and unique; `protocol_null_rate summarise`
checks one subjob's identity, not each; `era_resolution evaluate` reads `task_XX.npz` by name with no
commit or plan check. Linear: `weekday_visibility` and `era_resolution` have no "Runs at" block;
`envelope_small_b`'s "(brute force)" p is closed-form on raw sums, the form `chance_claims` avoids,
and its "unchanged since `ff74920`" is false through `24b14ae`'s constant.

| # | Defect | Authority | Class |
|---|---|---|---|
| I1 | `chance_claims` resumed onto records of any L2 and any pool, finished or not (a killed `pool` job leaves a zero-filled `pool.npy` of the right shape), and its records named neither; `summarise` read 288 or 385 records as the 384-replicate measurement at exit 0. The L2 is owed a rebuild, so a re-measurement into the old directory would have reported the old records | the measurement's plan | E3 · number · latent |
| I2 | `protocol_null_rate summarise` read any record set: 1,440 of 1,920, eight `--small` replicates at B = 300, the two mixed, an M4 of another plan, on one identity check for four subjobs; `run --subjob 4 --n-subjobs 4` ran nothing at exit 0, so `qsub -J 1-4` would leave subjob 0 unrun | the measurement's plan | E3 · number · latent |
| I3 | `level_locus_parity` wrote its dated record under the working directory with no existence check; the record is the only copy (`results/` is ignored) and three of its five files no longer reproduce at HEAD (C6), so a re-run from the repository root replaced §7.6's basis with other numbers | the record | E3 · record · latent |
| I4 | `era_resolution evaluate` read each `task_XX.npz` by name and never its `task_XX.json`, so a verdict could come from stale, `--smoke` or failed task files | C7's audit | E3 · record · latent |
| I5 | `weekday_profiles summarise` concatenated parts of any provenance and recomputed the 133 bar for whatever count arrived | the reading fixed 2026-10-07 | E3 · record · latent |
| I6 | Both scripts' exchangeable envelope p returned 0.0, a rejection, on a sweep whose null has no spread at any threshold, where production's `verdict_from_curves` raises; unreachable in the recorded runs, which call production first on the same curves | the engine's degenerate-sweep rule | E3 · none · unreachable |
| I7 | NumPy's `SeedSequence` drops trailing zero words, so `default_rng([1, 0])` (`envelope_small_b`'s replicate 0) is `default_rng(1)` (`test_d_band_reading`'s draws): the two share their first draws. They share no quantity, and every other stream on the surface is distinct | the seeding scheme | E3 · none · latent |

**No recorded run was exposed.** The lens checked every record set: the null rate's 1,920 replicates
are r = 0–1919 once each, each subjob's first checked and True, every subjob started fresh, B =
10,000 on every record; the chance claims' 384 are r = 0–383 once each at (500, 19) and their pool
covers every row; the era run's 25 metas are uniform; the weekday records are one 9,900-value part
per profile; the parity files keep their 2026-09-17/18 mtimes. Both recorded `summary.json` files
are byte-identical under the new checks, and `era_resolution evaluate` reproduces its record.

**I1, I2, I3 and I6 are fixed in code.** These are record scripts, which the round has otherwise
annotated rather than changed, but the two complete-null measurements are the likeliest to run again:
each has an open owner question, and Study 2's L2 is owed a rebuild. Every check refuses inputs only;
none changes a computed value.
- **I1:** `run` refuses a subjob outside its partition (exit 2) and a pool whose build did not finish
  (no `meta.json`, rows short, a row off the span); each record now carries its inputs (`l2_md5`,
  `pool_meta_md5`, `git_head`), and a resume onto records of other inputs, or onto the unstamped
  2026-10-09 set, is refused. `summarise` refuses a set that is not replicates 0–383 once each (with
  `--allow-smoke`, not unique) or whose records' inputs differ.
- **I2:** `summarise` refuses (exit 4, before reading a field) a set that is not 0–1919 once each, a
  record at another permutation count, identity checks that are not each subjob's first, all True,
  and M2 and M4 records that differ in `first`, `count`, `plan` or `events_sha256`. `run` refuses a
  subjob outside its partition (exit 2) and a resume onto a record of another geometry or partition,
  and stamps each record's subjob count; unstamped records are read as one subjob per identity check,
  which the recorded set satisfies (r = 0–3). This also covers the driver's unchecked
  `PBS_ARRAY_INDEX` once it is re-pinned.
- **I3:** a subcommand whose record exists is refused before anything is computed (exit 4), and the
  write is exclusive.
- **I6:** both functions raise `ValueError`, as production does.
- **Tests:** `tests/controls/runners/test_protocol_null_rate_script.py` (15),
  `tests/study2/gdelt/sweep/test_chance_claims_script.py` (20, one of which checks both envelope p
  functions against their definition computed by brute force) and
  `tests/supervised/test_level_locus_parity_script.py` (1), each against an unmutated control. Two
  run a real replicate through the command line (slow-marked, about 8 s and 5 s). Twenty-three
  call-site mutants each fail them: every refusal deleted, each stamp unwritten, the L2 digest blanked,
  the uniqueness under `--allow-smoke`, both degenerate checks, the early refusal alone and with the
  exclusive write. Two survived my first tests: the stamps a run writes (no test ran a replicate),
  each now read by the slow tests.

**I4 and I5 get "Before any re-run" notes**, as C7 and chunk 2's C9 did: both records reproduce, and
at HEAD `weekday_profiles` refuses its records' calendar, so any run of it is a new measurement. Each
note names the checks a re-run should add. **I7 is declined:** changing either seed would change a
dated figure, and the pair shares no quantity. The arm-slot test (chunk 3's V7) compares slot integers
and cannot see this aliasing; a test that the first `generate_state` of every registered stream are
pairwise distinct would. Carried to the next round that reads the seeding scheme.

**Cut by lens 3, recorded:** `era_resolution`'s `≤` against production's `<` and the weekday 0.01
boundary (no p on the lattice equals either cut); a NaN AUC in the null rate (lowers the count); a
torn `.json` from an interrupted copy (loud at `summarise`; `os.replace` prevents it on a kill);
`done.jsonl`'s torn last line (loud); `weekday_visibility`'s negative amplitude (exploratory, no
record, printed); the persistence `ZeroDivisionError` at p = q = 0 (loud; no defined effect has it).
The `.tmp`-then-`os.replace` writes of both null-rate scripts are clean: chunk 3's hidden-temporary
shape (L1) is absent.

**Handed on to linear:** both null-rate drivers pass `PBS_ARRAY_INDEX` unchecked (the scripts now
refuse an index outside the partition); the chance-claims run driver hashes no L2 (the records now
do); `weekday_profiles run` writes its output before the weekend control is checked;
`splice_visibility` refuses an existing output only after both curves are computed;
`protocol_null_rate`'s provenance goes to stdout only, and its records name no commit;
`_mixed_power_one` halves `n_event` with `//`.

| # | Defect | Authority | Class |
|---|---|---|---|
| L1 | `protocol_null_rate` resumed onto records of any code: I2 stamped only the subjob count, the records name no commit or spec, and the identity check ran only on a subjob's first replicate, so a resume across a code change mixed two constructions at exit 0, and a resume onto the complete 2026-10-09 set re-reported it under new code | I2, one step out | E3 · number · latent |
| L2 | Both null-rate read-outs wrote `summary.json` in place beside their records, and the Study-1 summary named neither Phase-4 record: the re-read C2's own correction names (on the re-registered calendar) would have rewritten the dated 0.016 as 0.015 in the same file; `era_resolution evaluate` likewise, and without `--previous` it drops the audit | I3's sibling | E3 · record · latent |
| L3 | C6's "Runs at" bound, "the push cells differ by at most 0.0013", holds for the odd shares only: level shares move by up to 0.0023 and expected MMD² by up to 2.4 % at HEAD; and it named `_effects` for `_moment_effects` | C6, lens 2's own | E5 · record · actual |
| L4 | `envelope_small_b`'s "(brute force)" p is a closed form on raw sums, equal to the definition at its geometry and not at large offsets (48 of 50 differ at 1e8); "unchanged since `ff74920`" was false through `24b14ae`'s constant (one `reject` does not call); and I6's oracle test ran only where the two forms cannot differ | the definition | E5 · none · actual |
| L5 | I1's stamp named the pool by `meta.json`, which every `pool` call rewrites, so a resume onto byte-identical inputs was refused; and the run path compared the L2 with the designed `L2_MD5` nowhere, nor did the summary name its inputs | I1, one step out | E3 · none · latent |
| L6 | `splice_visibility` refused an existing output only after both curves, about 175 core-hours | the record | E3 · none · latent |
| L7 | `level_locus_parity`'s mixed-power cells split the events with `//`, so an odd `--n-event` pulled n − 1 windows where the record states n, against which C5's −‖a_odd‖²/(n − 1) reads | C5 | E3 · none · latent |
| L8 | `splice_visibility` gave the calibration's arms as 1–7 (true at `2180c38` only; C4's correction missed it), and `weekday_profiles` named one calendar by two unlabelled digests (the file's sha256 and the events digest) | the slots; the record | E5 · none · actual |

**Fixed in code: L1, L2 (the two null-rate read-outs), L5, L6 and L7.** As I1 and I2 were, and for
the same reason: the two complete-null measurements are the likeliest to run again.
- **L1:** each record now carries `inputs` (the commit and a digest of the replicate spec without
  its index, so geometry, B, arm, c and seed), and a resume onto records of other inputs, of
  another partition or unstamped is refused. Each invocation checks its own first replicate against
  production; `summarise` refuses a set whose records name different inputs, and for stamped
  records asks a check in every subjob, while unstamped ones keep I2's rule. `provenance()` gains
  the `OSError` guard `chance_claims` has.
- **L2:** both summaries refuse to replace an existing one (exit 4) and are written exclusively.
  The Study-1 summary names each Phase-4 record (path, md5, events digest, plan) and the records'
  inputs; the Study-2 summary names the records' inputs and whether their L2 is the designed one
  (`l2_is_designed`). The two recorded read-outs, re-read into copies, equal their records apart
  from those new keys.
- **L5:** the pool is named by `basis.npz` and `pool.npy`, not `meta.json`, which keeps only its
  completeness check. Keying the code on a content digest rather than the commit is declined: the
  drivers pin one commit, and a refusal after a docs-only commit is loud where a mixed set is not;
  each `run_inputs` docstring now says so.
- **L6:** refused before the first curve, the write still exclusive. **L7:** an odd `--n-event` is
  refused (exit 2).
- **Tests:** the three lens-3 files grow to 21, 23 and 2, with `test_splice_visibility_script.py`
  (1) added: an unstamped, other-spec, other-commit and other-partition resume each refused; a
  resumed invocation checked again (in the slow test, which now runs two invocations); stamped
  coverage; a second read refused with the summary's bytes unchanged; a no-op `pool` call that
  leaves the resume running and a changed `pool.npy` that refuses it; the centred envelope p
  against its definition at an offset of 1e8. Fourteen call-site mutants each fail them: every
  new refusal deleted, each stamp unwritten or keyed back on `meta.json`, the identity check back
  on the subjob's first replicate, stamped coverage waived, the summary's inputs and
  `l2_is_designed` dropped, the splice and odd-count refusals deleted.

**Text: L3, L4, L8, and L2's `era_resolution` note.** C6's bound now states each kind of field and
the right function name; the envelope's docstring says what its p is, where it is the definition,
and what changed since `ff74920`, and the test names its regime; the splice docstring lists the slots
then and now; the weekday docstring labels both digests. `era_resolution`'s "Before any re-run"
note adds that `evaluate` replaces its evaluation and, without `--previous`, drops the audit.

**Hand-offs answered by lens 8:** `weekday_visibility` reproduces its table at HEAD (3 replicates,
every cell inside the record's range), so its missing "Runs at" block misleads no one;
`era_resolution`'s `check` passes at HEAD and its scripts are executable-identical to `d54bc76`, but
89 `src/` files differ, so a replicate's reproduction is unverified (about 1.9 core-hours each, not
run); the null rate's slot comment matches every source; both scripts refuse an index outside the
partition, which the drivers reach only once re-pinned; `weekday_profiles run`'s write before its
control is disclosed by I5's note and the driver's `rm -f`. Lens 2's corrections re-derive (C1, C2,
C3, C5, C8, and C6's d_eq and π); C3's two sentences are both true; the C5 and C8 siblings elsewhere
(`conceptual_model_notes.md`'s 10.5×, the 0.88–0.96 of route (c)) are right in context. No `git -C`
in the nine scripts or their six drivers.

**Cut by lens 8, recorded:** `cmd_check`'s no-op `replace(…, replicate=0)`; a record failing its
identity check is written before the check (loud at `summarise`); a re-run's `tee` could truncate
the parity `.log` files beside the protected `.json` (how they were made is undocumented); the
parity docstring's subcommand list (fixed with C6); `chance_claims`' design-time "on 3,000 bins"
and "uncommitted when written"; and re-derived and clean, `era_resolution`'s 0.781, 0.008, 1.000
and 0.610, the weekday ∓1.549, ±0.258 and √0.4, the envelope's [0.036, 0.058].

**Handed on to chunk 4b:** grep its 19 scripts for the three shapes this chunk found: read-outs that
write their summary in place or name no input (L2); stamps keyed on per-invocation files or on HEAD
alone (L5); "brute force" or leave-one-out labels on closed forms (L4). To the re-pin list (lock-in
reminder 6): the null-rate and splice drivers, whose scripts' new refusals they reach only once
re-pinned. To the next vacuity and seeding rounds: I7's aliasing.

**Chunk 4a CLOSED.** 23 findings, 0 E1; 22 fixed, 1 declined (I7). One binding-text change, decided
by the owner with the recommended option: C2 (amendment 2026-10-10, second entry, lists the null-rate
entry as unmeasured).
- **By class:** E3 12, E4 1, E5 10. **By stake:** `record · actual` 5, `number · actual` 2,
  `record · latent` 6, `number · latent` 3, `none · actual` 2, `none · latent` 4, `none ·
  unreachable` 1. No finding is `verdict · actual`.
- **Nothing moved:** no value, verdict, stream or cut, and no decision basis. Two recorded figures
  are corrected in their records (C5's ratios, 9.0× and 5.2× for the balanced push; C3's Outcome
  2/11 split, conditional on an unrun Test C), and one is qualified (C1's rung survival, at c ≥ 1
  only), which bears on the open multiplicity question. No recorded run was exposed to a guard gap.
- **Built during the chunk:** the first tests of four tier-B scripts (the two complete-null
  measurements, `level_locus_parity`, `splice_visibility`), and input stamps on both null-rate
  measurements' records. Four of lens 8's eight were this chunk's own fixes one step out.

## 6. Chunk 4b: Study 2's other tier-B scripts

The clustering round's eight measurement and check scripts (K1, K3, K8, I1 and F1), the
complement's eight (`translation_a_*`), and the sweep's three (`ranking_noise_diagnostic`,
`sweep_block_power`, `sweep_serial_dependence`): 19 files, 3,796 lines, each the measured basis of
an amendment to `proposal_study2.tex`. The last chunk of the round. Tier B's roster: claims,
invariants and linear. Finding numbers restart; elsewhere they are cited as "chunk 4b's C1". OPEN
block: `docs/review_process.md`, "Chunk 4b OPENED".

| lens | commit | findings | E1 | fixed | declined |
|---|---|---|---|---|---|
| 2 claims | `628b8ce` | 8 (C1–C8); about 200 recorded figures re-derived, every one matching | 0 | 8 | 0 |
| 3 invariants | `3927309`, the driver in the next commit, X2 in `505e2d9` | 8 (I1–I8), plus X1–X2 found while fixing | 0 | 10 | 0 |
| 8 linear | `e6f7d81`, the driver in the next commit | 8 (L1–L8), about 5,700 lines read; 5 are earlier lenses' fixes one step out | 0 | 8 | 0 |
| **chunk 4b** | | **26** | **0** | **26** | **0** |

| # | Defect | Authority | Class |
|---|---|---|---|
| C1 | Three records' figures, quoted as the bases of amendments 2026-10-17, 2026-10-18 and 2026-10-09 (second entry), came from analyses never committed: the anniversary filter's volume proxy, |Δz| columns and whole defect section (52.7 %, "about 28 %"), the breadth top-k table (76.5 %) and QuadClass check, and the serial-dependence conjunction (0.100). The scripts named as their producers do not compute them | the measurement-record discipline | E5 · record · actual |
| C2 | Amendment 2026-10-20's "type 1 would have moved 75.23 % of bins by a median 0.037": the median is over all bins, a quarter of which do not move, so the moved bins' median is not measured (it lies in (0.037, 1]); "54.14 % of them" is likewise a share of all bins (54.57 % of the moved) | the code's statistic | E5 · record · actual (binding text) |
| C3 | `kill_year_toll_exclusion_check` was named as the check of the owed `l2.parquet` rebuild; it is valid only in its build window [`3580e2b`, `d906dfe`) (0 of 20 sampled files match at HEAD), its reference series was not kept, and it exits 0 whatever its verdict | the build | E5 · record · latent |
| C4 | The 2026-10-08 entries' K5 command no longer runs their model at HEAD: since `6673179` its fourth argument is a week count and it builds the 2026-10-10 model, and nothing in those entries said so | the records | E5 · record · actual |
| C5 | `salience_scales`' lag pairs "lie in the same diurnal cell"; a 1-day lag crosses weekday and weekend on 2 days in 7, a 30-day lag on 4 (same-cell autocorrelations are slightly higher) | the code | E5 · record · actual |
| C6 | `sweep_block_power` said a θ = 0 run reproduces the serial-dependence harness's `none` arm; its signatures are drawn per cell, not per arm | the seeds | E5 · none · actual |
| C7 | `residual_tail` said it recomputes baselines over "the same 90-day window `trailing_robust_z` uses"; its window is one bin longer ([b − W, b) against (b − W, b)), invisible at the record's two figures | production's window | E5 · none · actual |
| C8 | The dCor record and registry gave "300 random cases with n from 1 to 200 … the parametrised test": the test is 40 of them, n 15–256; the other 260 were ad hoc | the test | E5 · none · actual |

**C1, decided by the owner on 2026-10-27: build the producers and re-derive.** Each record carries a
dated note listing its figures without a committed producer, and which re-derive on bounded data.
- **Built:** `gkg_anniversary_filter_effect` gains a `read-out` step computing every figure of the
  2026-10-17 entry from the scan's series, `l2.parquet` and a defined sample of 60 evenly spaced
  slices (the record's sample was never defined, so its 784 of 19,601 is replaced by a new count);
  the scan still runs with `src/` at `5ae70cd`, and HEAD's script imports nothing that commit lacks.
  `breadth_declustering_effect` gains the top-k table (`round(k % × n)` bins, ties by pooled order,
  the record's sizes 81 to 4,049 at 8,098) and the per-window QuadClass check.
  `sweep_serial_dependence`'s `report` gains the primary-and-block conjunction.
- **Tested:** the read-out's baseline against production's `trailing_robust_z`, including bins
  exactly a window apart, and its year range at both ends; the top-k sizes and tie rule. Four
  call-site mutants each fail them. A smoke run reads the read-out end to end on a 90-file copy of
  three L1 partitions (its recomputed z equals the stored one), and the breadth producer on the
  record's first window (73 of 192 bins changed, as recorded; no cluster mixes QuadClasses, though
  root `--` carries more than one).
- **Re-derived:** the serial-dependence conjunction, by re-running the 60 replicates locally (the
  harness reads only `l2.parquet`, 75 s a replicate): every cell of the 2026-10-09 table reproduces,
  and the conjunction reads 0.100 and 0.000–0.083 exactly as amendment 2026-10-09 (second entry)
  quotes. The families and breadth figures need the full L1 and run on Atlas
  (`scripts/hpc/calibration/study2_tier_b_rederive.pbs`, pushed and submitted at the owner's
  instruction as jobs `1029381` and `1029382`). Both finished on 2026-10-28, exit 0, and each record
  carries the re-derived values in a dated note:
  - **Families** (4 h 08 min): the scan's control is exact again (0.0 on all three columns), and
    every amendment basis holds: 2026-10-17's "at most 0.003" (0.0029) and 52.7 %, and 2026-10-18
    (second entry)'s 52.1 % and 100,722. Five record-only figures are corrected:
    - three read one step high: 0.047, 7.7 % and 3.2 % are the re-derived 0.0465, 7.65 % and
      3.15 % rounded twice;
    - the baseline of bin 55292 is 8,602 bins, not 8,603 (production's window; the z recomputes
      exactly);
    - the undefined sample is replaced by the defined one: 687 of 16,116 claims, 553 with no object
      type.
  - **Breadth** (4 h 59 min): every figure reproduces, including the top-k table and 0
    mixed-QuadClass clusters over all 44 windows, except the four-field count. That count is 1,589,
    not 1,591, so 44.0 % rather than 44.1 %. **That figure is quoted in amendment 2026-10-18.** The
    owner decided on 2026-10-29 to correct it with a dated note, and the reading copy was
    refreshed. The record's premise that "no root maps to more than one" QuadClass fails for root
    `--` in 4 windows. The operative claim (no cluster mixes) holds.

**C2, decided by the owner on 2026-10-27: reworded to what was measured.** The amendment now reads
"moved 75.23 % of bins, with a median |Δ| of 0.037 over all bins" and "54.14 % of all bins", with a
dated correction note; the record's sentence and table row say the same. The F1 decision (type 7,
disclosed) does not rest on either figure. Reading copy refreshed.

**The rest are record and docstring corrections**, each a dated note:
- **C3:** the check's docstring gets a "Run at" block naming its build window, why it cannot pass at
  HEAD and that the rebuild's check is `kill_p95_numbers_check`; the record's reproduce block says
  the same, and the OPEN block now names only that script. Its exit status on a mismatch is lens 3's.
- **C4:** both 2026-10-08 passages name the commits the K5 rows ran at (`5badfa3`, `928450c`) and
  point to the 2026-10-10 model.
- **C5–C7** correct the three docstrings; **C8** the record and the registry.

**Lens 2's re-derivations** (its table, kept in the round's scratch): the 2026-09-15 split table that
is amendment 2026-09-21's basis (all 12 cells), the salience-scales table that is amendment
2026-10-09 (third entry)'s (six families), the `sec:future` power table (24 entries), the
2026-10-10 and 2026-10-15 replicates, the 2026-10-08 accuracy, timing and residual-variance figures,
five breadth windows and 12 of 18 audit rows, the QuadClass check on three days, the anniversary
filter's unfiltered side, and the families entries' arithmetic. None moves. **Cut as full-span or
Atlas only:** the filtered side of 2026-10-17 (now owed to the Atlas run), 2026-10-18's three
readings and residual tail (its `series.npz` was lost; an Atlas re-run at `5ae70cd`), every
2026-10-20 figure, the 44-window pooled breadth figures (now owed to the Atlas run), the
complement's 64- and 88-replicate calibrations and exact run, the d = 1364 cells, and the sweep's
2026-09-15 scale ladder.

**Cut by lens 2, recorded:** "2020-11-13 has 17" (2017-08-13 also has 153; an example, not a claim of
uniqueness); "lower by up to 7/40" (true; the exact reading is higher in a few cells by up to 2/40);
the registry's "1.8–3.7 h" (1.35 s gives 3.75 h; rounding); the Atlas hang facts (Atlas-only).

**Handed on.** Invariants: `kill_year_toll_exclusion_check` exits 0 on a mismatch; the anniversary and
exclusion-effect controls are recorded, not enforced; `shift_null`'s epoch boundary at n // 3 falls
mid-week; `serial_dependence`'s episodes never start in week 51; `winner_audit` picks duplicate bins
when fewer changed than `N_BINS`; `ranking_noise --part split` and `stream-control` append to
`--out`. Linear: `_sampled_mad` shares C7's bound; `summarise_scale`'s docstring says τ = 0.25 and it
prints three τ; `shift_null`'s "2 SD across the span" is 2 units on a series of SD √2; the new
producers and driver.

### Lens 3, invariants

Reviewed at `d5f85f0`; a first launch was lost to a session restart and relaunched there. Every
finding was re-run before it was fixed. **No recorded run was exposed** to any guard below:
- both Atlas output sets pass the new checks;
- the population effect's `all_match` is True;
- the closing check scored 37,967 of 37,967 bins;
- every recorded combine has a clean denominator (k / 60, k / 88, at most 40);
- the audited windows had 73, 135 and 31 changed bins;
- every breadth window had 17 bins or more.

| # | Defect | Authority | Class |
|---|---|---|---|
| I1 | `kill_p95_numbers_check`, the owed rebuild's closing check, passed with exit 0 on a root with no gkg files (0 bins compared, 0 unequal), and could not see a bin the build stops emitting (it compared emitted bins only); it also overwrote its output | the check's purpose | E4 · record · latent |
| I2 | The anniversary scan's "must reproduce" control is written and never enforced, and it passes vacuously on no data; the driver ran the read-out after it regardless (a 90-file L1: control off by 964, read-out written, exit 0). Breadth mode checked nothing about the events and mentions it reads, so a `/hpctmp` purge would read as a GDELT outage. The exclusion and population effects' controls are likewise unenforced | the driver's own WHAT block | E4 · record · latent |
| I3 | `kill_p95_population_effect` resumes by day-file name: a `LIMIT` smoke run's partial last day is skipped by the full run, and an L1 replaced at the same path re-reports the old days (summary byte-identical) | chunk 3's L1 shape | E3 · number · latent |
| I4 | Five read-outs take any record set: a replicate given twice counts twice (`serial_dependence`, `block_power`, `residual_variance`, the split summary), `block_power` pools thetas under the first record's, `shift_null`'s merge lets the later file overwrite a reading, and `ranking_noise`'s split and stream-control runs append to an existing `--out` | chunk 4a's I1 shape | E3 · number · latent |
| I5 | Breadth's "winning cluster" is not unique: ties go to the smallest representative, a rule the record's winner figures carry and do not state. On the first window 4 of 73 changed bins tie; one (19 against 21) straddles the ≥ 20 share; none touches the root, blank-Actor2 or four-field figures | the record | E3 · record · actual |
| I6 | `breadth_winner_audit` listed one bin six times when one bin had changed and six were asked for | the audit's tally | E3 · record · latent |
| I7 | Breadth read a window with fewer than three bins (no mentions) as a within-window Spearman of 1.0, absorbed by the pooled median and minimum | the statistic | E3 · none · latent |
| I8 | `serial_dependence`'s one-week episodes never start in week 51 (`choice(WEEKS - 1)`, the two-day rule): 181 against 179 episode-weeks over replicates 0–59 | the generator | E3 · none · actual |
| X1 | Found while fixing I2: the driver `study2_tier_b_rederive.pbs` (`879593e`) failed three of the calibration gate's tests (pin, diff guard, import root, all written as a helper function the gate cannot read), and CI was red on its push | `test_calibration_guards.py` | E4 · none · actual |
| X2 | Found while reading CI for X1: `test_every_script_imports` has failed on CI on every push since the gate's first (2026-10-21, four runs), because `study2_translation_a_power.py` reads `/mnt/d/…/l2.parquet` at import; locally the file exists. `works_at_import` allows any module-level assignment | the scripts gate | E4 · none · actual |

**Fixed in code**, because these scripts run again:
- **I1:** the check now refuses before writing anything: on an existing output, or on a sample in
  which production scores no bin, which covers an empty root. Both refusals exit 2, "nothing
  checked". It also counts `bins_unscored`, the reference bins that fall in a sampled file but were
  not emitted, and stamps the root and the reference's md5.
- **I2:** the read-out recomputes the control and refuses unless all three columns match exactly,
  with finite bins and the same finite pattern. The control computation is factored out, and on
  job 1029381's series it equals the scan's summary exactly. The read-out then reproduces every
  figure of `read_out.json` except the sample, which is read from a different L1 here. The driver
  checks breadth's per-window totals against the record's: 44 windows, 8,098 bins, 3,608 changed,
  44,060,747 events, 32,198,837 clusters and 39,631,857 mentions.
- **I4:** each read-out refuses a duplicate replicate. `block_power` also refuses mixed thetas,
  `shift_null` an overlapping reading, and `ranking_noise`'s two runs an existing `--out`.
- **I6** and **I7:** the audit refuses fewer changed bins than asked for (the evenly spaced picks are
  distinct whenever enough bins changed: checked for every n ≤ L < 400). Breadth gives NaN below
  three bins and pools with `nanmedian` and `nanmin`; window 1 re-run locally gives a row identical
  to Atlas's.
- **X1:** the driver now uses the house pattern, is re-pinned to `3927309` and is in the gate's
  `_RUNS_AGAIN`. Its cells were exercised in a scratch clone:
  - a 90-file L1 stops at the read-out (exit 1, no `read_out.json`);
  - each of these exits 3: an untracked file, a modified script, a wrong L2, the scan clone at
    `3580e2b` or with an untracked file, an existing output, a clone before the pin, and a bad mode;
  - the totals check passes Atlas's summary and refuses one window 1,000 mentions short;
  - a window with no events crashes the breadth script, loudly (exit 1).
- **X2:** the table is read under the main guard. At R = 2 on a copy of the L2, the old and new
  files give byte-identical JSON (`505e2d9`).

**Notes, for record scripts whose runs reproduce:** I2's siblings and I3 get "Before any re-run"
blocks. I5 gets the tie rule and its one-window bound, in the docstring and the record. I8's
docstring says weeks 0–50, because changing the draw would redraw every recorded episodes cell.

**Tests:** five new script tests, each through the CLI.
- **I1:** a synthetic gkg L1, with production on the intact files as the reference.
- **I2:** series and l2 built to agree, or to differ in one bin or one finite pattern.
- **I4:** hand-built records.
- **I6 and I7:** a hand-built events and mentions L1 in which three key-identical events form one
  cluster that overtakes the raw winner in one bin.

21 call-site mutants each fail them. One I1 mutant survived because an empty-root refusal was
redundant with the no-bin refusal, so it was removed. No mutant of the read-out refusal survives,
though its no-finite case also crashes without it.

**How X1 and X2 got through, and what changes.** I committed and pushed the driver without running
`test_calibration_guards.py`. I also did not read CI after any of the round's pushes since
2026-10-21, so X2 stayed red for eight days. From now on, a push ends with `gh run list` read, and
a commit adding a `.pbs` runs the calibration gate.

### Lens 8, linear

Reviewed at `a1a11ef`, about 5,700 lines: the 19 scripts, the driver, the chunk's six new test files
and the records' new notes. Five of its eight findings are earlier lenses' fixes one step out, the
same share as chunk 3's (5 of 8) and chunk 4a's (4 of 8). No recorded run was exposed, and no figure
or amendment basis moves.

| # | Defect | Authority | Class |
|---|---|---|---|
| L1 | I2's refusal compared only the series' own bins. The trailing detrend reads only earlier bins, so a scan of any prefix of the L1 (a `LIMIT` run, a copy missing its tail) matched `l2.parquet` exactly: the driver finished with exit 0 on two days of the span and wrote `read_out.json` | the read-out's own docstring and the driver's WHAT block | E4 · record · latent |
| L2 | `summarise_scale`, the scale ladder's read-out and I4's sibling, counted a replicate given twice and printed no replicate count; its docstring named one τ of three | I4's rule | E3 · record · latent |
| L3 | The breadth top-k table's "not by the sweep's rule" was wrong: the pooled bins ascend, so position order is the sweep's ascending bin index, and the sweep's own selection gives the same five shares | `salience_order` | E5 · none · actual |
| L4 | The re-derivation named neither its environment nor its inputs, and neither record said where its outputs were kept, which is how the 1,589 against 1,591 question became unanswerable | the measurement-record discipline | E5 · record · actual |
| L5 | The driver's MEMORY line still gave the laptop's "under 8 GB" beside a COST line updated from Atlas; the families job used the full 48 GB asked | the job summaries | E5 · none · actual |
| L6 | `report`'s conjunction column was labelled "the decision's conjunction"; it is the whole-window conjunction amendment 2026-10-09 (second entry) quotes, and the decided claim is the four half-window detections | the amendment's own rule | E5 · none · actual (binding text) |
| L7 | `shift_null`'s `trend` is "2 SD across the span"; it rises 2 units on a series of SD √2, about 1.4 SD | the generator | E5 · none · actual |
| L8 | The 2026-10-17 record's "the other frequent value is 2,000,000" left out 20,000, at 2.8 % of bins more frequent than a year it lists | the read-out | E5 · none · actual |

**Fixed:**
- **L1:** `_control` counts the bins finite in `l2.parquet` that have no finite z in the series,
  and the read-out refuses on any. Job 1029381's series has none in all three columns and reads
  out unchanged. Lens 8's 20,000-file and two-day prefixes are refused, the second through the
  re-pinned driver.
- **L2:** `summarise_scale` refuses a replicate given twice and prints each cell's count. The
  recorded both-detect counts are odd, so none was an exact doubling.
- **L4:** `read_out.json` and the breadth summary name their inputs: the series and `l2.parquet`
  with md5s, the L1 root, and the commit. The driver logs python, numpy, scipy and pyarrow. Both
  records give the Atlas location and md5s of the 2026-10-28 outputs, and the environment read
  from the run's venv.
- **L3, L5, L7 and L8:** text, in the docstrings and records.
- **L6, decided by the owner on 2026-10-29: a dated clarifying note.** Amendment 2026-10-09 (second
  entry) now says that its 0.100 is the whole-window conjunction. The adopted claim cannot exceed
  the primary's both-halves rate (0.017 in the inflated cell, 0–0.017 elsewhere); its own rate was
  not measured. The code comment says the same. Reading copy refreshed.

Tests: a series that is a strict prefix of the L2's bins is refused, the read-out names its inputs,
and the scale summary refuses duplicates and prints its counts. Five call-site mutants each fail
them.

**Cut by lens 8, recorded:**
- `_sampled_mad` shares C7's one-bin-longer window, invisible at the record's 0.006 / 0.009 / 1.00.
- `shift_null`'s mid-week epoch boundary: production's week shifts handle the partial week.
- The I5 note's "each an actor-order mirror": bin 8123's four clusters are two mirrored pairs of
  one UK–Syria story. True in substance; wording only.
- The fourteen outputs written without an existence check: they are scratch, the records hold the
  figures, and the two live writers are guarded.

## 7. The round closes, 2026-10-29

**203 findings, 6 E1, each decided by the owner with the recommended option.** By chunk:

| chunk | surface | findings | E1 |
|---|---|---|---|
| 1 | Study 1's §6.8.5 control and adopted §6.6 design, 11 files | 48 | 1 |
| 2 | the Phase-4 library, 5 files | 57 | 5 |
| 3 | the rest of tier A, and 14 drivers | 49 | 0 |
| 4a | Study 1's tier-B scripts and Study 2's chance claims, 9 files | 23 | 0 |
| 4b | Study 2's other tier-B scripts, 19 files | 26 | 0 |

Lens review covered tiers A, A-lib, A-drv and B of `docs/scripts_triage_2026-10-21.md`, 62 files
and 16,187 lines. Tier R (10 files) is under the scripts gate only, and tier C (100 files, 8,697
lines) got notes only, by the owner's plan. No value in force, verdict, stream or cut moved.
- **Re-measured:** the §6.8.5 Type-I re-run passed (`7e68357`).
- **Re-derived:** chunk 4b's re-derivation reproduced the bases of amendments 2026-10-09 (second
  entry), 2026-10-17 and 2026-10-18 (both entries). The exception is one 0.1 pp figure, corrected
  by the owner.

**What the round got wrong**, beyond what each chunk recorded:
- **CI went unread for eight days.** The scripts gate's import check failed on CI on every push
  from 2026-10-21 (X2): a script read `/mnt/d` at import, which passes only on the laptop. Nobody
  read the four red runs.
- **A driver was committed without its gate** (X1), and the gate would have refused it.
- **A verification command once included a move of the canonical `l2.parquet` on the read-only data
  drive.** The harness refused the whole command, nothing ran, and the file was verified intact by
  md5. Agent and orchestrator commands that touch `/mnt/d` are reads only.
- **Fixes one step out kept recurring:** a lens 8 found that 4 or 5 of every 8 findings were an
  earlier lens's fix that solved the case in front of it, in each of the last three chunks. The
  linear lens's question, "does this fix hold for its siblings", is where that is caught. It
  belongs in the fixing step, not after it.
- **Figures were quoted as amendment bases with no committed producer** (chunk 4b's C1). Building
  the producers and re-deriving at full span cost two Atlas jobs. Every basis held, but until the
  re-run nothing had shown that it would.

**Changed for later rounds:**
- A push ends with its CI run read.
- A commit touching a `.pbs` runs `test_calibration_guards.py`.
- A figure that steers a decision is computed by committed code before it is quoted.
