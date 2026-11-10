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
