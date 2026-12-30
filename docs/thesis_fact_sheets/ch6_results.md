# Fact sheet: Chapter 6, Results, and Appendix E

Sources read at `a9ae39b4` (28 December 2026). The results in words are in `docs/main_set_results.md`. The records are the run's own files, in the figshare record. The short names are explained in `README.md`.

**How the numbers were checked.** `posthoc_2026-12-29/thesis_checks/check_ch6_numbers.py` compares 213 numbers typed in the chapter with the records: none differs. The tables of Appendix E and the points of Figures 6.1 and 6.3 are written from the records by `ch6_generate.py`, `ch6_pairs.py` and `ch6_posthoc.py`, in the same folder.

## The registered analysis

| Section | Statement | Source |
|---|---|---|
| 6.1 | 6.932 against 7.126, difference 0.194, limit 0.05; 445 events compared, 55 left out | `records/phase1_reproduction.json`; P1 2026-12-26 (second entry); PR §11 |
| 6.1 | Table 6.1, each period's part of the difference | P1 2026-12-26 (second entry); PR §11 as amended on 27 December |
| 6.1 | 83 events equal in the third decimal (1, 0, 2 and 80 by period) | computed from `records/phase1_reproduction.json` |
| 6.1 | Eight causes and three tests, filed before anything was read for them | AM 2026-12-27 (first entry); OSF, sixth update |
| 6.1 | Who wrote the second program, and the limit of its independence | AM 2026-12-27 (first entry), "Who writes the second program" |
| 6.1 | Test 1 met on 445 of 445; tests 2 and 3 not met, with their counts | P1 2026-12-27 (second entry); AM 2026-12-27 (second entry); `check2/diagnosis_record.json` |
| 6.1 | Two causes accepted, for 12 events and for 4; 148 of 444 reproduced | P1 2026-12-27 (second entry) |
| 6.1 | The three conditions, and the counts of values compared | AM 2026-12-27 (second entry); P1 2026-12-27 (fourth entry); `records/phase1_failure_disclosed_release.json`; `check2/comparison_*.json` |
| 6.1 | What the results are of, and what the failure may not be used for | AM 2026-12-27 (second entry); PR §11 |
| 6.2 | One commit; the outcome composed once, on 28 December | `records/study1_main_set_outcome.json`, `git_commit` and `timestamp` |
| 6.2 | The clone: p = 0.543, statistic 7.53 against 18.42; two scans agree | `records/phase4_pseudorandom_clone.json`, compared value by value with the same file of the scan of 26 December |
| 6.2 | The era check: ten epochs, 200 placements, one epoch fails (0.044) | `records/era_check.json`; `configs/era_freeze.json` |
| 6.2 | Adopted with probability 0.62 without an era effect; power not known; null controls not run again | PR §7.8-D2 |
| 6.2, E.3 | Table 6.2, and the events left out | `records/phase3_record.json`, `exclusions` and `period_rule`; `records/phase4_anomaly_scan.json`; `records/phase5_record.json` |
| 6.3 | Test A, its intervals and its floors | `records/phase3_record.json`; `configs/registered.yaml` (the floors) |
| 6.3 | Table 6.4 | `records/phase3_record.json`, `period_rule`, `test_b` and `test_c` |
| 6.3 | Tests C and D, the gate, the combined verdict | `records/phase3_record.json`; `records/study1_main_set_outcome.json`, `genuineness_gate` and `phase3` |
| 6.3 | The combined verdict would be the same with Test B indeterminate | the table of PR §7.2 |
| 6.3 | Table 6.5, and how a window length that rejects alone is read | `records/phase3_record.json`, `test_a_grid`; PR §6.1, §7.8 (A2) |
| 6.3 | Sub-paths of 15 s (0.907); the whole-window signature (0.303) | `records/phase3_record.json`, `tau_rung` and `echo` |
| 6.4 | The counts of windows, Table 6.6, the Box-Pierce statistic, thirty empty days | `records/phase4_anomaly_scan.json` |
| 6.4 | New Year: −0.071, interval −0.152 to 0.010; tolerances 0.3 and 0.1 | `records/phase1_day_of_year.json`; PR §6.6 |
| 6.5 | Table 6.7, the interval, the demotion | `records/phase5_record.json`; PR §10 |
| 6.5 | The control the network test failed: p = 0.0201 against 0.025, about one time in ten; its period reading passed (0.861) | P6 2026-12-18 (third entry); `shuffled_event.json` |
| 6.6 | Table 6.8 and the paragraphs below it | `records/battery_record.json` |
| 6.7 | Mixed pattern; outcomes 8 and 13 with their readings | `records/study1_main_set_outcome.json`, `outcome`, `outcome_8_reading` and `outcome_13_reading`; PR §7.4, §7.5 |
| 6.7 | The rules of attribution do not apply | `records/study1_main_set_outcome.json`, `battery_attribution`; PR §7.7 |
| 6.8 | 61 arms, five that differ, Table 6.10 | `records/study1_main_set_outcome.json`, `arms` |
| 6.8 | An arm that rejects where the headline does not is not a rejection | PR §8 |
| 6.8 | The ledger: 15 entries, seven computed, one p-value (0.140); Figure 6.3 | `records/study1_main_set_outcome.json`, `ledger`; `records/supplementaries_record.json` |

## The p-values without out-of-bound trials

None of these decides anything, and none is evidence for the hypothesis.

| Section | Statement | Source |
|---|---|---|
| 6, 7, B, E | p′ of a whole test: A 0.0092, B 0.0093, C 0.120, the scan 0.0024, the network test 0.0004, and the network test's parts | the registered arm of PR §8: `records/phase3_record.json` and `records/phase5_record.json`, `arms`; `records/phase4_arm_out_of_bound_excluded.json` |
| 6.3, E.2 | p′ of the two halves, of both together, and of the five levels, on the registered periods | `posthoc/posthoc_checks.json`, `reading` |
| 6.3, 6.8, E.1, E.2 | p′ on the central window: depths, kernels, levels, groups by number of eggs, whole-window signature, Test C | `posthoc_2026-12-29/pairs.json`, `later`. Its control: the same programs on the registered rows give the record's p in all 15 |
| 6.3, E.1, E.2 | p′ on the central window: 60, 300 and 3600 s, sub-paths of 15 s, Test D's twelve changes | `posthoc_2026-12-29/p31.json`. Its controls: both sets of 900 s features are the run's own, bit for bit, and the same programs on the registered data give the record's p in all 31 |
| 6.4, E.2 | p′ of the scan's three other sets of events | `posthoc_2026-12-29/pairs.json`, `scan`. On the scores of the registered scan the same program gives all four recorded p-values exactly |
| 6.3 | The central reading's interval, −1.19 to 1.81 × 10⁻⁴ | `posthoc_2026-12-29/central_interval_*.json`. On the registered rows it is the record's interval to 13 digits |
| 6.3 | Test C's period p′, 0.060 | half the arm's combined 0.120, because the period reading is the smaller of the two |
| 6.7 | Table 6.9: each reading without these trials | `posthoc_2026-12-29/readings.txt`: the registered table and outcome program on the arm's zones. Its control: the registered zones give the record's verdict and outcomes |
| 6.7, 6.9 | Figure 6.2 and Figure 6.4 | the registered records and arms; `archive_cleaning/primary_clean_record.json` (the years); `posthoc/which_half.json` (the spreads) |

## Section 6.9 and Appendices E.4 and E.5, made after the results were known

| Statement | Source |
|---|---|
| The spread of the permuted statistic, with and without out-of-bound trials | `posthoc/which_half.json`, `q975_less_mean`. It reads the run's saved schedule means and lacks one term, the tiles' squared norms |
| The two halves and their interval; Test D's twelve changes | `posthoc/posthoc_checks.json`, `reading` and `test_d`. Its controls: the primary analysis, the registered arm and two of Test D's registered changes come out equal to the record |
| The level pattern: 0.37, 0.11, 0.19 and 0.06 | `posthoc/pattern_type.json`, by the registered rule. The primary analysis comes out equal to the record |
| In simulations, 22 of 400 sets reached a positive verdict, and 14 of those failed on the same rule | P6 2026-12-14, readings R2 and R5 |
| A result that fails Test D is a fragile signal | PR §7.2 |
| Figure 6.5, four cases traced through the outcome tree | the registered program (`src/gcpsig/supervised/outcome.py`) on each case. Case 1: `records/phase3_record.json` and `records/lock_in_demotions.json`. Case 2: the zones of Table 6.9. Case 3: as case 2, with no demotion by the network test's control. Case 4: `posthoc/posthoc_checks.json`, `reading`, `test_d` and `gate` |
| E.5 with Table E.6, and the last sentence of Figure 6.4's caption: the analysis without the years 2008 to 2011 | `posthoc_years_result.md`, whose plan, written before any of its values was computed, is `posthoc_years_plan.md`. The columns for 2000 to 2015: `records/phase3_record.json`, `records/phase4_anomaly_scan.json`, `records/phase4_arm_oob.json`, `records/phase5_record.json`, `posthoc/posthoc_checks.json` and, for the central reading, `pairs.json` of `posthoc_2026-12-29/` |
| The gate is passed; the largest losses are 27%, for egg 1022 and for the year 2001 | `posthoc/posthoc_checks.json`, `gate`: 4.76 and 4.77 × 10⁻⁶ of 6.50 × 10⁻⁶. Its control: 29 registered removals recomputed, no difference |

## The thesis's own judgement, and not the protocol's

1. A null from the period reading is a weak one (6.3). It rests on the interval being 63 times as wide as the floor.
2. The central reading speaks against an effect of the floor's size (6.3). Its interval ends at 1.81 × 10⁻⁴, and the floor is 2.52 × 10⁻⁴.
3. The evidence against the network test's null is strong, while the size of the effect only just meets the requirement (6.5).
4. The failure of the network test's control was narrow (6.5). The protocol weighs neither the margin nor the chance of a false failure, and the demotion stands.
5. The out-of-bound trials come in clusters, and the ratio of their rates says little (6.6). It rests on the gap between the record's two intervals, which PR §6.9.4 says measures clustering.
6. One window length in four below 0.05 is unremarkable (6.3). On synthetic sets without an effect it happened in 90 of 400 (Appendix F.3).
7. Keeping the out-of-bound trials in the headline, with floors set on data without them, was a fault of the design and was not foreseen (6.9).
8. The likely mechanism by which a few windows widen the null (6.9). The thesis says that it was not checked window by window.

## Not checked

- No number of the chapter has been recomputed from the archive outside the registered programs, except the first condition of Section 6.1 and the controls named above.
- Test C's AUC, computed again on another machine, differs from the record's in the sixth decimal. No printed p-value moves.
