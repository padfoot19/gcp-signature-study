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
