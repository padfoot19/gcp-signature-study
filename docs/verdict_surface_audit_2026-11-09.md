# The verdict surface, slot by slot — audit of 2026-11-09

`docs/finding_taxonomy.md` gives `verdict` a terminating stopping rule. Each of the 33 slots in
`docs/commitment_registry.yaml`'s `coverage.verdict_surface` is done when it has:

1. **an independent oracle pin;**
2. **a demonstrated mutation kill;**
3. **a degenerate-input battery.**

`VERDICT_PIN_CEILING` counts the slots not done, and has stood at 33 of 33 since it was written on
2026-09-09: no slot has ever been marked pinned. The owner asked, 2026-11-09, whether review is
converging. This audit is the answer's evidence. It is read-only: no slot is marked and no code
changed.

## Method

For each slot: the producer that decides it, the registry status of the commitments it rests on,
the tests that read it, the mutation campaigns that covered it, and direct calls of the producer
with non-finite, out-of-range and wrong-type inputs. One more column was needed beyond the three
criteria: **whether the producer and its inputs are built at all.** A slot can be well tested and
still not decide anything on the archive.

- **O** (oracle): ✓ tests read the verdict against the protocol's own values or table, named as
  the oracle; ~ some do; ✗ none.
- **M** (mutation): ✓ a campaign covered the module and was adjudicated at HEAD; ~ an older or
  partial campaign; ✗ none since the producer was written.
- **D** (degenerate inputs): ✓ refused or handled by design, and tested; ✗ a probe found one
  accepted and mis-read.
- **B** (built): ✓ producer and inputs exist; ~ the function exists, an input or sub-commitment
  does not; ✗ the producer is absent.

## The table

| slot | producer | O | M | D | B | what stands between it and pinned |
|---|---|---|---|---|---|---|
| zone-test-a | `combination.zone_of` | ✓ | ~ | ✗ | ~ | degenerate guards; a campaign; the effect inputs (`s1-zone-effect-inputs`, absent), the MMD² event bootstrap |
| zone-test-b | `combination.zone_of` | ✓ | ~ | ✗ | ~ | as zone-test-a |
| zone-test-c | `combination.zone_of`, `test_c.auc_interval_above_chance` | ✓ | ~ | ✗ | ~ | as zone-test-a; the label-permutation p (`s1-test-c-label-permutation`, absent); the interval's replacement (`s1-test-c-calibrated-interval`, absent) |
| zone-phase5-joint-rbf | `combination.zone_of` | ✓ | ~ | ✗ | ~ | as zone-test-a; the map from its zone to Phase 5's ternary input has no rule (`docs/phase6_diagnostics.md` 2026-10-10) |
| combined-verdict | `combination.combined_verdict` | ✓ | ~ | ✗ | ✓ | degenerate guards; a campaign |
| test-d-robustness | `test_d.run_test_d` | ✓ | ~ | ✓ | ~ | a campaign; unwired |
| named-outcome | `outcome.assemble_base_outcome` | ✓ | ~ | ✓ | ~ | a whole-module campaign; the §6.9 overlay (Outcomes 9 and 10, rule 3's route to 7) is unbuilt |
| outcome8-direction | none | — | — | — | ✗ | `s1-direction-of-shift-disclosure` absent |
| level-locus | `level_locus.classify_level_locus` | ~ | ✗ | ✓ | ✓ | a campaign: `cr5` left it "to a `supervised/` campaign", which never ran |
| lag-reading | `lag_structure.classify_lag_structure` | ~ | ✗ | ✓ | ~ | a campaign; its oracle; `s1-lag-reading-removed-population` absent |
| attribution-rule | none | — | — | — | ✗ | the §7.7 overlay and most §6.9 runners are unbuilt |
| phase4-enrichment | `enrichment.aggregate_enrichment`, `phase4_anomaly_scan` | ~ | ~ | ✓ | ✓ | `enrichment.py` was rewritten on 2026-10-10 after its only campaign (August, 34 of 65); the runner's tests name one oracle |
| genuineness-gate | `genuineness.genuineness_gate` | ✓ | ✓ | ✓ | ~ | confirm the verdict lines' kills; unwired; its validation runs after §9 |
| phase1-integrity | `validate.reproduce_stouffer_z` | ~ | ~ | ✓ | ~ | **§11 fixes no tolerance** for "reproduced" (`s1-phase1-reproduction-tolerance`, absent): the rule itself is open |
| control-pseudorandom-phase5 | `uniformity` | ✓ | ✓ | ✓ | ✗ | the pre-registered pseudorandom substrate was never acquired (`s1-pseudorandom-archive-substrate`) |
| control-shuffled-phase5 | `uniformity` | ✓ | ✓ | ✓ | ✗ | the shuffled-event control draws i.i.d. null windows and ignores its dates (`s1-shuffled-event-control`, absent) |
| control-injection-phase5 | `event_set_calibration` | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills |
| control-generator-iii | `event_set_calibration` | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills |
| control-outcome8-set | `event_set_calibration` | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills |
| control-xor-ablation | `xor_ablation` | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills |
| control-phase4-enrichment | `phase4_enrichment_control` | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills, including the lines added after `cr6` |
| control-pseudorandom | `uniformity` | ✓ | ✓ | ✓ | ✗ | as control-pseudorandom-phase5 |
| control-shuffled-event | `uniformity` | ✓ | ✓ | ✓ | ✗ | as control-shuffled-phase5 |
| control-synthetic-injection | `event_set_calibration` | ✓ | ✓ | ✓ | ~ | `s1-synthetic-injection-monotone-each-generator` absent |
| gate-phi-selection | `event_set_calibration.run_c_selection` | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills |
| gate-effect-size | `event_set_calibration` (threshold) | ✓ | ✓ | ✓ | ✓ | confirm the verdict lines' kills |
| era-check | `era_uniformity.run_era_check` | ✓ | ✓ | ✓ | ~ | confirm the verdict lines' kills; nothing in Study 1 builds epochs (archive-gated) |
| battery-device-family | none | — | — | — | ✗ | `s1-battery-device-family` deferred |
| battery-population | none | — | — | — | ✗ | `s1-battery-population-density` deferred |
| battery-event-category | none | — | — | — | ✗ | `s1-battery-event-category` deferred |
| battery-timing-archive | `alternatives.timing_archive` | ~ | ✗ | ~ | ~ | unwired; no campaign |
| battery-mask-family | none | — | — | — | ✗ | `s1-battery-mask-family-pairwise` absent |
| lock-in-permitted | `aggregator` | ✓ | ✓ | ✓ | ~ | `s1-lock-in-verdict-commit-tie` and `s1-lock-in-exploratory-join` absent; aggregator lines added between `cr6` and `ctlrest` |

## What the probes found (each a finding, not yet fixed)

All in `supervised/combination.py`, which no campaign has covered since August:

- **`zone_of` validates nothing.** A NaN p reads as a clean null, p = −0.5 as a clean rejection,
  p = 1.7 or ∞ as a clean null, and a string `"False"` for the CI flag as the tension cell.
- **`combined_verdict` compares by identity.** Plain strings for three clean rejections give
  `inconclusive`. `window_robust="no"` gives a strong rejection, and `None` a fragile signal.
- **`final_verdict` lets a strong rejection given as a string stand.** As the enum it is downgraded
  without replication support (§7.3); as `"strong_rejection"` it is returned unchanged, `STANDS`.

These are the class the outcome layer was guarded against in the last round (`controls/` round,
chunk 3, lens 3, I1): `E3 · verdict · latent`, latent because nothing calls them on archive data
yet.

## The count

| group | slots | what it takes |
|---|---|---|
| **A. Verify and pin** | 9: genuineness-gate, control-injection-phase5, control-generator-iii, control-outcome8-set, control-xor-ablation, control-phase4-enrichment, gate-phi-selection, gate-effect-size, era-check | confirm the campaign killed every mutant on the lines that decide the verdict, record it, mark the slot pinned |
| **B. Built, one criterion short** | 12: the four zones, combined-verdict, test-d-robustness, named-outcome, level-locus, lag-reading, phase4-enrichment, control-synthetic-injection, lock-in-permitted | most of it is one `supervised/` round: guards for the three faults above, a campaign over the decision layer, and the sub-commitments named in the table |
| **C. Blocked** | 12: outcome8-direction, attribution-rule, the five battery slots, the two shuffled-event and two pseudorandom controls, phase1-integrity | building the §6.9 battery and the §7.7 overlay, rebuilding the shuffled-event control, the pseudorandom substrate, and the owner's decision on §11's tolerance |

Group C is building, not review. Group A is bookkeeping with a check, and group B is one round.
That is the finite remaining distance for Study 1's verdict surface.

## Pins, 2026-11-10

The owner asked for group A to be pinned. Each slot needs its three criteria shown, so the
campaign records were re-read rather than trusted. `cr2`–`cr6` recorded their survivors'
adjudication only as counts by class, not mutant by mutant.

**Method.**
1. Each slot's deciding functions were named: the producer and the aggregator's reading of it
   (below). The functions first named for `era-check` were wrong: `run_era_uniformity_check` and
   `era_imbalance_audit` are the exploratory scenario harness, and the registered verdict is
   `run_era_check`.
2. Every mutant the campaigns generated in those functions and did not kill (139, from `cr2`,
   `cr3`, `cr4b`, `cr5`, `cr6` and `ctlrest`, read from their Atlas result and shard files) was
   located in today's code by the text around its recorded span. It was replayed at `387140b` in a
   detached checkout against its covering tests and its module's own test file, with `-x`, one
   BLAS thread and a 4 GB cap. An unmutated control of all 15 test sets passed under the same
   conditions first. *(The first control ran nothing, every row "unlocated", because the locator
   misread the mutant id's third field as a column. It was caught and re-run.)*
3. Every survivor was read and classed. Message text is not behaviour (CLAUDE.md), so a mutant
   that changes only a failure's wording is classed `message`, not a gap.
4. Lines added to those functions after their latest campaign were found by diff. The 9 that
   decide something were mutated by hand, each against an unmutated control: all killed.

**The 139, at HEAD** (`docs/verdict_surface_pins_2026-11-10.tsv`, one row each, with its reason):

| class | count | what it covers |
|---|---|---|
| killed | 60 | |
| detected | 6 | a test module fails to load (1), a test fails (3, two by the mutant's own MemoryError), the suite hangs (2, as `cr5` recorded) |
| equivalent | 43 | e.g. `points[0]` for `points[-1]` on a one-point curve; defaults every caller passes; `bracket_grid` holds ρ_w and ξ₀ bit-for-bit, so lookup tolerances never matter; Phase-4 p-values are multiples of 1/783, never 0.01 |
| message | 15 | the failure's wording, the failure itself recorded either way |
| declined | 9 | another random stream for the same rule (the raw draw's c enters only the seed; the era check's digest size); and `run_phase4_enrichment_control`, which nothing in `src/` or `scripts/` calls |
| redundant | 4 | a guard `run_bracket_curve` applies first |
| unreachable | 2 | a record the producer never writes; an internal assert on the producer's own points |

**My first reading was wrong in one place.** Mid-run I reported survivors on
`_check_blocking_gates` as a possible gap in how lock-in tells a missing calibration from a failed
one. The decision is the `elif` on the line before; the mutated line only chooses the reason text.

**Per slot.**

| slot | deciding functions | oracle | degenerate inputs | mutants in scope |
|---|---|---|---|---|
| genuineness-gate | `genuineness.genuineness_gate`, `_verdict_at` | `test_genuineness.py`: the trigger and survival cases at and below the floor, `test_the_verdicts_are_the_outcome_map_s` | a floor that is not positive, an unreadable measurement, a short or repeated roster refused | 13 killed by `ctlrest`; its one error replays as a load failure |
| control-xor-ablation | `xor_ablation._xor_verdict`, `run_xor_ablation`, the writer; the aggregator's reading | `TestXorVerdictLogic` (§6.8 item 4's rule, rates by hand), `TestPreRegDefaults`, `TestTheVerdictDriver` | `TestRequiredKwargs`, `TestValidationAcceptsTheSmallestLegalInput`; the c guard added since `cr4b`, mutated three ways, killed | 112 killed by campaigns; of 11 replayed, 2 killed, the rest classed |
| control-phase4-enrichment | `compose_phase4_enrichment_control`, `positive_control`, `knn_crosscheck`, the writer; the aggregator's reading | `TestRegisteredConstants`, `TestTypeIBlocks`, `TestScanRecall`, `TestRecallPlacements` | `TestTypeIArmReader`, `TestKnnCrossCheck`, `TestScanFidelity` | 163 killed; of 37 replayed, 12 killed, the rest classed; the stream echo mutated, killed |
| control-injection-phase5 | `run_bracket_curve`, `_aggregate_point`, `interpolate_crossing`, `power_at`; `_event_set_phase5_failure`, `_rho_star_failures` | `TestAggregatePointByHand`, `TestWhatTheRecordsHold`, `TestTheVerdictWriters` | `TestEntryBoundaries`, `TestInterpolateCrossingEdges`, `TestBracketCurveVerdictFields` | 252 killed; of 42 replayed, 21 killed, the rest classed |
| control-generator-iii | `derive_generator_battery`, `run_generator_battery`, the writer; `_generator_iii_failures` | `TestDeriveGeneratorBattery` (cell by cell), `TestTheRunnerWiring` | `TestTheRunnerWiring`'s refusals, `TestTheSetLevelEntriesRefuseBeforeAnyReplica` | 145 killed; of 20 replayed, 7 killed, the rest classed |
| control-outcome8-set | `derive_outcome8_window`, `run_outcome8_verdict_discrimination`, the writer; `_outcome8_set_failure`, `_outcome8_window` | `TestOutcome8VerdictArm`, `TestTheSetLevelOutcome8TwinCarriesThePerWindow…` | `TestTheSetLevelEntriesRefuseBeforeAnyReplica` | 143 killed; of 25 replayed, 6 killed, the rest classed |
| gate-phi-selection | `run_c_selection`; `_event_set_selection_failure`, `_check_blocking_gates` | `TestSelectionAndThreshold` | `TestSelectionAndThreshold`'s refusals | 116 killed; of 28 replayed, 11 killed, the rest classed |
| gate-effect-size | `run_threshold_batch`; `_floor_failures`, `_check_blocking_gates` | `TestSelectionAndThreshold`, `TestWhatTheRecordsHold` | as above; the §7.6 lock reading added since `cr6`, mutated twice, killed | 149 killed; of 32 replayed, 14 killed, the rest classed |
| era-check | `run_era_check`, `merge_small_epochs`, `permutation_group_size` | `TestEraCheckRule`, `TestEraCheckVerdict`, `TestThePermutationGroupFloor`, `TestMergeSmallEpochs` | `TestEraCheckInputsRefusedBeforeScoring`, `TestEraCheckProducerContract`, `TestEraCheckFloors` | 90 killed by `cr5`; of 11 replayed, 1 killed, 5 detected, the rest classed |

Slots share the aggregator's common readers (`_check_blocking_gates`, `aggregate_verdicts`,
`_collect_pass_through_failures`), so a shared mutant counts in each slot it reads.

**Pinned is not wired.** The genuineness gate and the era check stay `implemented_unwired`, and the
era check's epochs are archive-gated. A pin says the rule is shown correct and guarded. It does
not say the rule runs on the archive.

**The ceiling is 24.**

## Pins, 2026-12-15

The end mutation campaign covered the deciding functions of all 33 slots
(`scripts/hpc/mutation/campaigns/README.md`, `endcamp`). The owner asked for the 24 unpinned slots to
be pinned, and for the input checks that nine of them lacked. **All 24 are pinned here, so all 33 are.**

**Built since the audit.** Each commitment the table above names as absent or deferred is now
`implemented` in the registry: the battery, the §7.7 overlay, the signed shift, §11's tolerance, the
pseudorandom clone, the shuffled-event control and Test C's p and interval.

**Method.**
1. *Mutation.* Every mutant in a slot's deciding functions was killed, or adjudicated with a reason in
   `scripts/hpc/mutation/campaigns/endcamp/adjudication.tsv`. No gap that could move a verdict is
   open but one, declined (phase4-enrichment, below).
2. *Oracle.* The tests that read each verdict were read for the source of their expected values.
3. *Degenerate inputs.* Each decider was called with values that are not finite, out of range,
   reversed, empty or of the wrong type. Mutation cannot find this fault: a guard that was never
   written has no mutant.

**What the probes found.** Nine slots' deciders read a result from a value that is none. No production
route is known to make any of these values, so no recorded result changes. Six were fixed first, on
2026-12-15 (`bd19fbe4`, `599f2e81`), each check shown to matter by removing it and seeing a test fail:
zone-test-c, outcome8-direction, attribution-rule, battery-device-family, battery-event-category and
battery-population.

**The last three.** The other three were found after the owner's approval, which named the six. They were
recorded here as not pinned, put to the owner, and fixed the same day on a second approval
(`7f9d1382`), shown to matter in the same way:

| slot | what its decider read | what it refuses now |
|---|---|---|
| level-locus | `classify_level_locus` read a NaN total or level share as `neither`, and an infinite total as a positive one | a total or share that is not finite |
| lag-reading | `classify_lag_readout` took a negative variance as zero, so the reading was as certain as it can be | a negative variance, on the covariance's diagonal or of the contrast; a contrast variance that rounds below zero still reads as zero |
| control-synthetic-injection | `derive_generator_battery("iii", …)` took Test A powers of 1.7 and −0.2 | a power outside [0, 1], wherever it is given; the lock-in gate reads the refusal as a curve it cannot read and demotes Outcomes 1, 4 and 6 |

**Per slot.** The last column counts the mutants in the deciding functions: killed / detected (the
mutant breaks an import or never ends) / not a gap, each with its reason.

| slot | deciding functions | oracle | degenerate inputs | mutants |
|---|---|---|---|---|
| zone-test-a | `combination.zone_of`, `phase3.run.zone_test_a_two_rules`, `effect_interval`, `mmd.bootstrap.interval_above_zero` | `test_combination.py` (§7.1's zone table, typed), `TestZones`, `TestTwoWindowRules`, `test_bootstrap.py` | `TestWhatIsNotAnInputIsRefused`; a withheld, reversed or NaN interval refused | 27 / 0 / 2 |
| zone-test-b | `zone_of`, `zone_test_b_two_rules`, `carrying_family_wise_p`, `TestBResult.max_statistic_p_value` | as zone-test-a; `test_test_b_family_wise.py` (hand counts on small permutation tables) | as zone-test-a; a table that cannot be a permutation table refused | 12 / 0 / 0 |
| zone-test-c | `zone_of`, `read_test_c_two_rules`, `label_permutation_p`, `permutation_shift_interval`, `label_permutation_aucs`, `compose_label_permutation` | `TestThePermutationShiftInterval` (the amendment's definition, and the measurement driver's own construction), `TestTheLabelPermutationP`, `TestTestCTwoRules` | **new 2026-12-15:** an AUC outside [0, 1] refused, directly and through the block composer; non-finite, empty, gapped and repeated blocks refused | 75 / 0 / 21 |
| zone-phase5-joint-rbf | `zone_of`, `main_set_outcome._zone_of_arm`, `outcome.phase5_resolution` | `TestPhase5Reading` (§7.4's preamble and §7.1's table, typed from the text) | its refusals: not a zone, not finite, not a probability, wrong type; `TestPhase5PsOnThePermutationLattice` | 20 / 1 / 1 |
| combined-verdict | `combination.combined_verdict`, `zone_for_combination` | `test_combination.py` (§7.2's table over every cell) | `TestWhatIsNotAnInputIsRefused`: a string zone or a flag that is not a bool | 8 / 0 / 0 |
| test-d-robustness | `test_d.window_robust`, `run_test_d`, `phase3.run.run_headline_test_d` | `TestTheCriterionReadsTheFourSmallest` (§6.4's criterion), `TestWhereTheEffectSitsInTheWindow` | a missing perturbation, a p outside [0, 1], a headline the unperturbed run does not reproduce refused | 25 / 0 / 5 |
| named-outcome | `outcome.assemble_base_outcome`, `assemble_reported_outcome`, `main_set_outcome.compose_outcome_report` | `test_outcome.py` (§7.4 quoted in each test), `TestTheOutcome`, `TestExhaustiveEnumeration` | `TestInputsOfTheWrongType`, `TestRefusals`, `TestThePhase3Guards`, `TestThePhase5Guards` | 38 / 0 / 0 |
| outcome8-direction | `phase3.reports.shift_direction`, `signed_shift`, `window_netvar`, `signed_shift_seed` | `test_reports.py::TestTheSignedShift` (S and both p by hand on one stream; §7.4's rule at S = 0), `TestTheSignedShift` in `test_main_set_outcome.py` | **new 2026-12-15:** an S not finite or a p outside [0, 1] refused, directly and through `signed_shift`; the record's audit lists such a p as a failure | 60 / 0 / 6 |
| attribution-rule | `attribution.attribute`, `residual_reading`, `fraction_estimable`, `attributable_fraction`, `per_test_alpha`; `outcome.gate_standing`, `attributed_standing` | `test_attribution.py` (§7.7's signature table typed as data, every pattern), `test_attributable_fraction.py`, `TestTheBatteryAttribution` | **new 2026-12-15:** a NaN, infinite or reversed interval and a mean not finite refused, directly and through the record's reader; an outcome or verdict off the sets refused | 71 / 1 / 2 |
| level-locus | `level_locus.classify_level_locus`, `LocusQuantities`, `_level_share_region`; `outcome.locus_for` | `test_level_locus.py` (the decision table of the 2026-09-17 and 2026-09-18 design notes, typed; every bound one step either side) | `TestRefusals`: another depth, c or τ_s, no split; **new 2026-12-15:** a quantity not finite, through the rule and each region predicate | 27 / 0 / 0 |
| lag-reading | `lag_structure.classify_lag_readout`, `lag_readout_contrast`, `_require_lag_readout`; `main_set_outcome.lag_reading` | `test_lag_structure.py` (contrasts and errors by hand; mechanisms of known lag structure through Test B), `TestTheLagReading` | `TestRefusals`: no readout, too few lags, not finite, the wrong shape; **new 2026-12-15:** a negative variance | 55 / 0 / 8 |
| phase4-enrichment | `enrichment.aggregate_enrichment`; `phase4_anomaly_scan.check_phase4_inputs`, `compose_phase4_anomaly_scan`; `phase4_run.compose_run` | `TestAgainstTheBruteForceTranscription` (§6.6 read loop by loop), `TestHeadlineDecides`, `TestOutcomeFiveCriterion` | `TestGuards`, `TestStoredRanks`, `TestARealRunReadsTheRegisteredInputs`; an unscored window is NaN by design | 85 / 0 / 6, and 1 declined: a continuous T exactly at its null bar |
| phase1-integrity | `reproduction.check_published_record`, `check_pipeline_against_published`, `Phase1Reproduction.reproduced`; `validate.composite_z`, `evaluate_event`; `phase1_run.reproduce` | `test_reproduction.py` (§11 quoted), `TestTheSnapshotIsPinned`, `TestRecipeConstantsAreLiterallyTheRecipePages` | a value not finite refused; a composite not finite is not reproduced; `TestCheck2sThreeReasons`, `TestCompositionDoesNotSaturate` | 112 / 0 / 12, and 3 declined: message text |
| control-pseudorandom-phase5 | `null_control_verdict.compose_null_control`, `pseudorandom_substrate.pseudorandom_replicate` | `TestTheArm` (the exact binomial), `TestAReplicate` (the period rule's own combination) | under 200 replicates, streams of unequal length and a p outside [0, 1] refused; each gating stream probed | 15 / 1 / 3 |
| control-shuffled-phase5 | `compose_null_control`, `shuffled_event.read_placement` | `TestTheComposition` (planted streams), `test_shuffled_event.py` (the owner's rules of 2026-11-28, written out per event) | as above; `test_a_placement_the_rules_cannot_make_is_refused` | 19 / 1 / 7 |
| control-pseudorandom | as its Phase-5 arm, with `null_control_verdict_failures` and `aggregator._check_blocking_gates` | as its Phase-5 arm; `TestTheTypeIRateConjunct` (the exact binomial, re-derived at the gate), `TestBlockingGates` | `TestTheFloorAndTheRange`, `TestRefusalSyntheticStandIn`, a tampered verdict | 56 / 1 / 7 |
| control-shuffled-event | as its Phase-5 arm, with `null_control_verdict_failures` and `_check_blocking_gates` | as its Phase-5 arm; `TestTheTypeIRateConjunct`, `TestBlockingGates` | `TestTheFloorAndTheRange`, a tampered verdict | 60 / 1 / 11 |
| control-synthetic-injection | `event_set_calibration.derive_generator_battery`, `run_generator_battery`, `generator_i_grid`; `aggregator._generator_iii_failures`, `_event_set_test_a_failure` and the warning readers | `TestDeriveGeneratorBattery` (the decided rule, cell by cell), `TestTheGrids`, `TestTheGeneratorBatteries` and `TestGeneratorIMonotone` at the gate | an unknown generator, empty or unequal lists; **new 2026-12-15:** a power outside [0, 1], directly and at the gate | 92 / 0 / 4, and 1 declined: message text |
| battery-device-family | `stratified.compose_stratified`, `decide`, `_paired_bootstrap`; `device_family.family_contrasts`; `battery_eval.evaluate_central`, `evaluate_period`; `period_battery.run_period_stratified_test` | `test_stratified.py` (§6.9.1's clauses by hand; the bootstrap laid out row by row and by full enumeration), `test_device_family.py` | **new 2026-12-15:** an observed statistic not finite, or absent from a stratum that is read, refused, directly and through `run_stratified_test`; `TestAStratumWhoseBootstrapCannotBeRead` | 111 / 0 / 19 |
| battery-event-category | as battery-device-family, with `event_category.kappa_from_counts`, `cohens_kappa`, `reconcile`, `category_contrasts` | `test_event_category.py` (Cohen's table by hand, scikit-learn's κ, the 42-event tables at exactly 3/5) | **new 2026-12-15:** counts no table gives refused; codings that cannot be compared refused | 105 / 0 / 20 |
| battery-population | `population_density.run_population_density_test`, `ols_slope`, `site_effects_from_squares`, `window_mean_squares`; `period_battery.site_effects` | `test_population_density.py` (scipy's slope, the HC3 sandwich in matrix form, Δ by hand, §6.9.2's three clauses) | **new 2026-12-15:** an effect not finite and a level outside (0, 1) refused through the verdict's entry; a constant regressor and leverage one read `underpowered` | 128 / 0 / 7 |
| battery-timing-archive | `timing_archive.run_timing_archive_test`, `data_handling_feature`; `period_battery.run_period_timing_test` | `test_timing_archive.py`, `TestRosterDenominator` (§6.9.4 item 1), `TestTheTimingReading` | `TestDegenerateWindowShapes`, `TestZeroExposureArm`, `TestChurnAtItsShortestWindows`; a NaN metric refused | 120 / 0 / 8 |
| battery-mask-family | `mask_family.run_mask_family_test`, `magnitude_statistic`, `block_excess`, `pair_class`; `battery_run.mask_family_entry` | `test_mask_family.py` (excess and class means by hand), `TestTheStatisticUnderRelabelling`, `TestTheExactReading` (every relabelling) | `TestTheGuards`; an infinite excess refused; a pair not read is NaN by design | 59 / 2 / 11 |
| lock-in-permitted | `aggregator.aggregate_verdicts`, `_check_blocking_gates`; `_verdict.import_manifest`, `import_tie_failures`; `lock_in_demotions_bytes` | `test_aggregator.py` (§10's map, row by row), `TestTheImportTie` (blobs read from git), `test_lock_in_demotions.py` | `TestStructuralErrors`, `TestRunIntegrity`, `TestValuesEqualTypeMismatch`, `TestTheCampaignsReadersOnMalformedRecords` | 85 / 0 / 21 |

Slots share functions (`zone_of`, `compose_stratified`, `_check_blocking_gates`), so a shared mutant
counts in each slot it decides.

**Pinned is not wired, and is not run.** A pin says the rule is shown correct and guarded. It does not
say the rule has read the archive: nothing has before lock-in.

**The ceiling is 0.** A slot added later starts unpinned and raises it by an argued entry, as before.
