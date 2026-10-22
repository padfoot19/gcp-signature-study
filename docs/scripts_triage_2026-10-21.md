# `scripts/` triage by liveness, 2026-10-21

The `scripts/` round (`docs/review_process.md`, "OPEN: `scripts/`") reviews every file by what
would be wrong today if the file were wrong. A script whose decision was later replaced, or that
reported a fact nothing rests on, costs a reader nothing if it is wrong, and gets a note rather than
a review. This table is that sorting, for every file of the round's surface: 172 files, 27,628
lines. It is the owner's step 1 of 2026-10-20; step 2 is the scripts gate,
`tests/audit/test_scripts_gate.py`.

## The tiers

- **A**: sets a value in force, writes a verdict a gate reads, is a closing check of a build in
  force, or will run again (a production, lock-in or pending run).
- **A-lib**: imported by a tier-A script, so live through it. The Phase-4 scripts form an import
  chain, with `study1_phase4_targeted_power.py` at its root: `seasonal_fixes`, `knn_aggregate` and
  `fullrule_rescue` build on it, and the adopted design's measurements import them.
- **A-drv**: a driver of a tier-A run.
- **B**: the evidence behind a decision still in force, or an open owner question. A defect would
  reopen the decision; nothing computed today changes.
- **R**: a thin runner whose logic lives in `src/`, which its own tests and mypy cover.
- **C**: historical, dormant, or a record: a superseded line, a one-off probe, a campaign's
  scripts as run, or tooling out of the pipeline.

How each was decided, in order:
1. The registry and the pre-registration.
2. Amendments citing the script.
3. The dispositions later amendments gave the diagnostics entries it produced.
4. Imports between scripts.
5. The script's own docstring.

Every "basis" disposition kept a script at B or above. Only a decision's later replacement moved it
to C.

*(Corrected 2026-10-22, the `scripts/` round's chunk 3, lens 1, K3: the three §7.6 / §7.8-C2
verifications had run and passed, so they are tier B, the adoption basis, and their drivers are
records (C). Chunk 3 had opened with them and keeps them on its full roster. The (iii)/(iv) battery
has not run.)*

| tier | files | lines | review |
|---|---|---|---|
| A | 13 | 2,427 | full roster |
| A-lib | 7 | 4,594 | full roster |
| A-drv | 11 | 1,308 | seams, invariants, linear |
| B | 31 | 7,858 | claims, invariants, linear |
| R | 10 | 2,744 | the scripts gate only |
| C | 100 | 8,697 | note only |

## Every file

| file | lines | tier | why |
|---|---|---|---|
| `study1_generator_battery.py` | 122 | A | will write generators (iii)/(iv)'s set-level verdicts (s1-generator-iii-iv-set-level-battery); not yet run |
| `study1_lag_structure_verification.py` | 147 | B | the pre-committed §7.8-C2 verification; ran (Atlas 1009207[], PASS, `phase6_diagnostics` 2026-09-19) |
| `study1_level_locus_persistence_verification.py` | 147 | B | the pre-committed §7.6 persistence verification; ran (Atlas 1008810[], PASS, 2026-09-18 second entry) |
| `study1_level_locus_verification.py` | 147 | B | the pre-committed §7.6 directional-rule verification; ran (Atlas 1008732[], PASS, 2026-09-18) |
| `study1_phase4_aggregate_conformance.py` | 123 | A | closing check of the production aggregate; named by s1-phase4-aggregate-enrichment |
| `study1_phase4_build_conformance.py` | 97 | A | closing check that the production §6.6 test reproduces the adopted measurement |
| `study1_phase4_control_run.py` | 224 | A | runs and composes the §6.8.5 control; its verdict passed on 2026-10-16 and is re-run at lock-in |
| `study1_phase4_control_sizing.py` | 261 | A | builds the registered §6.8.5 calendar (digest 8eda165f…) and the control's layout |
| `study1_phase4_fidelity_sizing.py` | 220 | A | set §6.8.5(a)'s registered scan-fidelity bands, 18.42 and 38.94 |
| `study1_phase4_gapped_grid.py` | 238 | A | production aggregate under unscored windows; named by s1-phase4-aggregate-enrichment |
| `study1_phase4_recall_magnitude.py` | 267 | A | measured the recall plant the §6.8.5 control registers |
| `study1_phase4_scan_run.py` | 270 | A | runs §6.8.5's real-scan replicates for the verdict |
| `study1_phase4_week_lattice.py` | 122 | A | reads the week lattice's effect on §6.8.5's registered tail and its K–S |
| `study1_xor_edge.py` | 191 | A | located the bracket in which the pooled probe selected §6.8.4's registered magnitudes (s1-xor-ablation-magnitudes; chunk 3, C3) |
| `study1_xor_verdict.py` | 97 | A | writes §6.8.4's production verdict (s1-xor-ablation-control) |
| `study2_l1_invariant_census.py` | 195 | A | re-run on the re-fetch; its count shows I8's unconditional refusal of an undated event will not fire on the rebuild |
| `study1_phase4_combined_design.py` | 875 | A-lib | M2, the §6.6 design adopted by amendment 2026-10-10; imported by combined_power, maxt and build_conformance |
| `study1_phase4_combined_power.py` | 339 | A-lib | M3, the adopted design's power; imported by maxt |
| `study1_phase4_fullrule_rescue.py` | 610 | A-lib | imported by combined_power, era_resolution and fullrule_diagnose |
| `study1_phase4_knn_aggregate.py` | 533 | A-lib | imported by fullrule_rescue and combined_power; basis of the adopted aggregate route (2026-09-20) |
| `study1_phase4_maxt.py` | 533 | A-lib | M4, max-T against min-p before adoption; imported by build_conformance |
| `study1_phase4_seasonal_fixes.py` | 511 | A-lib | imported by knn_aggregate, fullrule_rescue and the chunk-1 measurements |
| `study1_phase4_targeted_power.py` | 1193 | A-lib | root of the Phase-4 script library every later measurement imports; holds the week-wrap choice of an open E1 (s1-outcome-13) |
| `hpc/calibration/location_calibration_structure.pbs` | 96 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/location_calibration_v4_rho65_transfer.pbs` | 112 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/run_calibration.sh` | 140 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/study1_calibration.pbs` | 259 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/study1_lag_structure_verification.pbs` | 169 | C | launched a verification already recorded |
| `hpc/calibration/study1_level_locus_persistence_verification.pbs` | 170 | C | launched a verification already recorded |
| `hpc/calibration/study1_level_locus_verification.pbs` | 163 | C | launched a verification already recorded |
| `hpc/calibration/study1_phase4_control_run.pbs` | 99 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/study1_phase4_control_sizing.pbs` | 67 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/study1_phase4_recall_run.pbs` | 102 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/study1_phase4_scan_run.pbs` | 89 | A-drv | drives a production, lock-in or pending run |
| `hpc/calibration/study1_xor_verdict.pbs` | 61 | A-drv | drives a production, lock-in or pending run |
| `hpc/l2/README.md` | 150 | A-drv | drives a production, lock-in or pending run |
| `hpc/l2/run_l2.pbs` | 133 | A-drv | drives a production, lock-in or pending run |
| `study1_level_locus_parity.py` | 1013 | B | basis of §7.6's rebuild (amendment 2026-10-01, third entry) |
| `study1_phase4_era_resolution.py` | 299 | B | basis of the aggregate's era-drift calibration (2026-09-25) |
| `study1_phase4_weekday_profiles.py` | 313 | B | basis of the §6.6 weekday remedy (2026-10-07, second entry) |
| `study1_phase4_weekday_visibility.py` | 127 | B | basis of the §6.6 weekday remedy (2026-10-07, second entry) |
| `study1_protocol_null_rate.py` | 628 | B | the confirmatory tree's null rate; an owner question is open on it |
| `study1_splice_visibility.py` | 119 | B | basis of generator (ii)'s use against the §9 tests (2026-09-28) |
| `study1_test_d_band_reading.py` | 91 | B | basis of Test D's band reading (phase3 2026-10-07) |
| `study2_breadth_declustering_effect.py` | 314 | B | basis of K3 (amendment 2026-10-18) |
| `study2_breadth_winner_audit.py` | 173 | B | basis of K3 (amendment 2026-10-18) |
| `study2_gkg_anniversary_filter_effect.py` | 216 | B | basis of K1 (amendment 2026-10-17) |
| `study2_kill_p95_numbers_check.py` | 100 | B | I1's closing check of the build |
| `study2_kill_p95_population_effect.py` | 456 | B | basis of I1 and F1 (amendment 2026-10-20) |
| `study2_kill_year_toll_exclusion_check.py` | 86 | B | K8's closing check of the build |
| `study2_kill_year_toll_exclusion_effect.py` | 267 | B | basis of K8 (amendment 2026-10-18, second entry) |
| `study2_kill_year_toll_residual_tail.py` | 100 | B | basis of K8's residual tail |
| `study2_ranking_noise_diagnostic.py` | 309 | B | basis of the detection-only location amendment (2026-09-21) |
| `study2_sweep_block_power.py` | 160 | B | basis of the sweep's block power (2026-10-09) |
| `study2_sweep_chance_claims.py` | 921 | B | Study 2's chance-claim rate; an owner question is open on it |
| `study2_sweep_envelope_small_b.py` | 118 | B | part of the chance-claim measurement (2026-10-10) |
| `study2_sweep_serial_dependence.py` | 284 | B | basis of the sweep's serial-dependence reading (2026-10-09) |
| `study2_translation_a_dcor_accuracy.py` | 73 | B | basis of the dCor sibling's accuracy (2026-10-08) |
| `study2_translation_a_epoch_confound.py` | 96 | B | basis of the epoch stratification (2026-10-08) |
| `study2_translation_a_exact_power.py` | 105 | B | basis of the complement's power table |
| `study2_translation_a_residual_variance.py` | 258 | B | basis of the event-scale decision (2026-10-08, second entry) |
| `study2_translation_a_salience_scales.py` | 72 | B | basis of the event-scale decision |
| `study2_translation_a_serial_fixture.py` | 119 | B | re-run fixture of the complement (2026-10-15) |
| `study2_translation_a_shift_null.py` | 377 | B | basis of the complement's week-shift null (2026-10-09) |
| `study2_translation_a_shift_power.py` | 223 | B | basis of the complement's power table |
| `study2_location_calibration.py` | 219 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_contrast.py` | 318 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_phi.py` | 327 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_structure.py` | 328 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_v2.py` | 339 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_v3.py` | 240 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_v4.py` | 358 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_v4_floor90.py` | 214 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_location_calibration_v4_rho65.py` | 258 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `study2_stream_calibration.py` | 143 | R | thin runner; the logic is in `src/gcpsig/study2/gdelt/sweep/`, under tests and mypy |
| `diagnostics/float_reproducibility_probe.py` | 140 | C | a one-off 2026-08-04 diagnosis, recorded |
| `hpc/bench/README.md` | 55 | C | benchmark drivers, triaged and skipped 2026-09-23 |
| `hpc/bench/bench_phase4.py` | 118 | C | benchmark drivers, triaged and skipped 2026-09-23 |
| `hpc/bench/bench_sweep_scale.py` | 487 | C | benchmark drivers, triaged and skipped 2026-09-23 |
| `hpc/bench/phase4_scale.pbs` | 20 | C | benchmark drivers, triaged and skipped 2026-09-23 |
| `hpc/bench/phase4_scale_serial.pbs` | 18 | C | benchmark drivers, triaged and skipped 2026-09-23 |
| `hpc/bench/sweep_scale.pbs` | 115 | C | benchmark drivers, triaged and skipped 2026-09-23 |
| `hpc/calibration/location_calibration.pbs` | 107 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_aggregate.pbs` | 104 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_contrast.pbs` | 98 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_contrast_transfer.pbs` | 89 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_phi.pbs` | 94 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_phi_transfer.pbs` | 89 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_v2.pbs` | 97 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_v3.pbs` | 100 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_v4.pbs` | 87 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_v4_floor90_transfer.pbs` | 107 | C | launched a one-off measurement already recorded |
| `hpc/calibration/location_calibration_v4_transfer.pbs` | 80 | C | launched a one-off measurement already recorded |
| `hpc/calibration/numeric_probe.py` | 92 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_level_share_tail.pbs` | 190 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_combined_design.pbs` | 117 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_combined_power.pbs` | 67 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_era_resolution.pbs` | 152 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_fullrule_rescue.pbs` | 164 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_knn_aggregate.pbs` | 123 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_lowlevel_knn.pbs` | 118 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_maxt_m2.pbs` | 85 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_maxt_power.pbs` | 69 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_power.pbs` | 109 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_recall_crowd.pbs` | 70 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_recall_integer.pbs` | 63 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_recall_magnitude.pbs` | 63 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_seasonal_fixes.pbs` | 134 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_targeted.pbs` | 129 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_phase4_weekday_profiles.pbs` | 79 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_protocol_null_rate.pbs` | 63 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_splice_visibility.pbs` | 58 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study1_xor_edge.pbs` | 62 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study2_sweep_chance_claims.pbs` | 64 | C | launched a one-off measurement already recorded |
| `hpc/calibration/study2_sweep_chance_claims_pool.pbs` | 61 | C | launched a one-off measurement already recorded |
| `hpc/mutation/campaigns/README.md` | 374 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq1/covmap_acq1.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq1/merge_acq1.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq1/mut_acq1.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq1/rerun_venv_acq1.pbs` | 45 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq2/covmap_acq2.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq2/merge_acq2.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq2/mut_acq2.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/acq2/rerun_timeouts_acq2.pbs` | 32 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr1/covmap_cr1.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr1/merge_cr1.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr1/mut_cr1.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr1/replay_head_cr1.pbs` | 36 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr1/rerun_cr1.pbs` | 41 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr2/covmap_cr2.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr2/merge_cr2.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr2/mut_cr2.pbs` | 25 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr3/covmap_cr3.pbs` | 23 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr3/covmap_cr3_rerun.pbs` | 27 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr3/merge_cr3.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr3/mut_cr3.pbs` | 25 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr4/covmap_cr4.pbs` | 25 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr4/merge_cr4.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr4/mut_cr4.pbs` | 27 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr4b/covmap_cr4b.pbs` | 25 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr4b/merge_cr4b.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr4b/mut_cr4b.pbs` | 29 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr5/covmap_cr5.pbs` | 25 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr5/merge_cr5.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr5/mut_cr5.pbs` | 26 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr6/covmap_cr6.pbs` | 25 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr6/merge_cr6.pbs` | 48 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/cr6/mut_cr6.pbs` | 26 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/l2c2/mut_l2c2.pbs` | 32 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/refetch/README.md` | 56 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/refetch/adjudication.tsv` | 32 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/refetch/covmap_run.sh` | 12 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/refetch/mut_driver.sh` | 13 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/refetch/mut_driver2.sh` | 13 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2anomaly/README.md` | 43 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2anomaly/adjudication.tsv` | 84 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2anomaly/covmap_run.sh` | 8 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2anomaly/covmap_run2.sh` | 8 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2anomaly/mut_driver.sh` | 12 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2anomaly/mut_driver2.sh` | 12 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2clustering/README.md` | 59 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2clustering/adjudication.tsv` | 39 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2clustering/covmap_run.sh` | 12 | C | a mutation campaign's scripts as run: records, not templates |
| `hpc/mutation/campaigns/s2clustering/mut_driver.sh` | 13 | C | a mutation campaign's scripts as run: records, not templates |
| `prepare_review_branch.py` | 588 | C | dormant since review branches were retired (2026-09-07) |
| `study1_feature_span.py` | 117 | C | a confirmatory fact (44 dimensions, all kept); nothing rests on it |
| `study1_phase4_fullrule_diagnose.py` | 179 | C | an intermediate diagnosis superseded by fullrule_rescue |
| `study1_phase4_lowlevel_knn.py` | 329 | C | a rejected alternative of a superseded line |
| `study1_phase4_power_gcp_scale.py` | 511 | C | power of a test since replaced; superseded |
| `study1_phase4_weekly_alignment.py` | 162 | C | explained weekly_1's non-uniformity on a calendar since re-registered |
| `study2_arcs_validation_conformance.py` | 137 | C | records the clustering round's lens-6 corrections on synthetic data |
| `study2_translation_a_power.py` | 158 | C | power under the complement's old null, superseded 2026-10-09 |
