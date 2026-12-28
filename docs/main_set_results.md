# Study 1: the main set's results

Dated entries, newest last. The protocol is `pre_registration.md`; the numbers are those of the composed outcome report, `study1_main_set_outcome.json`, and of the records it reads. Nothing here changes a rule, a verdict or a recorded number.

## 2026-12-28 — the registered analysis of the main set reads as a mixed pattern (§7.5): no effect in the main test, enrichment in the label-free scan, and an exploratory rejection in Phase 5

**Beside every result below.**

- §11's check 2 failed its band on 2026-12-26: the pipeline's composite is 6.932 and that of GCP's published values 7.126, over the same 445 events, with a limit of 0.05.
- Of the difference of -0.194, each period makes: 1998-1999 -0.150, 2000-2005 +0.146, 2006-2009 -0.027, 2010-2015 -0.162.
- The three tests that were to explain the failure were written after it. Met: 1. Not met: 2, 3.
- No fault of the pipeline's was found, and the cause of the failure is not known.
- The decision to go on was made on 2026-12-27, after both failures and before any result of Phases 3 to 5.
- The results are of the archive as GCP served it in December 2026, cleaned by its error list. They are not said to be of the data behind GCP's published values.

**What ran.** Registration R⁗ `9a8f2fc1`, calibration K″ `ed6192cd`, all of Phases 3 to 5, the battery, the arms and the supplementary analyses at F″ `a9ae39b4`, on Vanda, 2026-12-27 to 2026-12-28. The main set is 2000 to 2015. Every job ended with exit 0. One, the supplementary analyses, was held by the scheduler before it started and was submitted again unchanged. The outcome was composed once, by `scripts/study1_outcome.py`, on 2026-12-28. The results were first read that morning, so any later amendment is made knowing them and has to say so.

### The registered results

| Test | p | Reading |
|---|---|---|
| Test A, event windows against matched baselines (§6.1) | 0.773 | clean null |
| Test B, by signature level (§6.2) | 0.201 | clean null |
| Test C, classifier (§6.3), AUC 0.537 | 0.067 | indeterminate |
| **Phase 3 combined (§7.2)** | – | **suggestive null** |
| Phase 4, enrichment of the label-free scan (§6.6) | 0.0048, bar 0.01 | enriched |
| Phase 5, cross-egg correlation (§6.7), exploratory | 0.0004 | clean-rejection zone |
| §6.9.2, population density | – | not supported |
| §6.9.4, timing and data handling | 0.52 | not supported |

- **Test A** is decided by twice the smaller of two p-values: the central window's, 0.681, and the registered period's, 0.387.
- **Phase 4** is carried by the full registered periods (p = 0.0024), not by the central window (0.82). Its three sensitivity sets are enriched too (0.0024, 0.0048, 0.0048). The same scan of the project's pseudorandom clone is not (0.54).
- **Phase 5** is carried by the period reading. Its effect, 1.73×10⁻³, is just above that reading's floor, 1.67×10⁻³. The central reading gives p = 0.96.
- **Test D** does not read as robust and the §6.8.6 gate reads as triggered. Both act only on a rejection, and there is none.
- **The era check (§7.8-D2)** failed in the first of its ten epochs, so the baselines were matched within epochs, as registered. A clean archive adopts this match with probability 0.62. The null controls were not re-run under it, and the check's power is unmeasured.

### The outcome

**§7.5, mixed patterns; no named outcome.** Two named outcomes are satisfied and neither takes precedence, so both readings are stated, each with its own standing. The failed control §10 records is `§6.8.2.phase5`.

- **Outcome 8, structured correlation invisible to the aggregate: demoted, exploratory.** Phase 5's own false-alarm control failed at lock-in, before any main-set file was requested (amendment 2026-12-18, second entry). An Outcome-8 call is also confined to a narrow, impure band (§7.4) and is reported with that scope.
- **Outcome 13, label-free enrichment without supervised rejection: not demoted.** Its reading was fixed in advance by the period reading alone, which is a clean null (p = 0.387). It is reading (a): archive structure that Phase 3's matching removes and Phase 4's null does not, which is roster composition or seasonal period. It is reported as an anomaly: Phase 4 and Phase 3 disagree, and those two covariates are unmatched in Phase 4.

§7.7 attributes nothing, since the result is not one of the rejection outcomes. No outcome of this protocol tells the target hypothesis from a goal-oriented effect (§7.8-D4).

### The side analyses

- **§8's arms: 61 results, none of which decides anything.**
  - Without the out-of-bound trials, Test A gives p = 0.0092 and Test B 0.0093. The registered reading is that an arm rejecting where the headline does not is not a rejection, and is not evidence for the hypothesis.
  - With the further exclusions of GCP's error list, they give 0.76 and 0.20, as the headline does.
  - The 60-s window's reading gives p = 0.039. By §6.1 it is not a rejection and founds no claim at another time scale. It is reported with limitation A2.
  - Phases 4 and 5 read as the headline does in both arms.
- **The mask-family test (§6.9.9) gives p = 0.051.** Its validation failed at lock-in, so it is exploratory and gives no verdict.
- **The ledger (§12.1) holds 15 entries.** D² gives an uncorrected p of 0.14. Two analyses did not run, since each needs an event coding that was never made: the per-category level-1 test and the origin-type strata. Two are owed and not built, §6.9.7 and §6.9.8. The sub-window scan's difference is -0.024 standard deviations.
- **Day of year (§6.6):** the New Year days' departure is within the 0.3 tolerance and unresolved against 0.1.

### Post hoc exploratory analyses

**Everything in this section was asked and worked out after the results were read. None of it is registered, none of it is evidence for or against the hypothesis, and it changes no verdict.** It is kept because it shows what the registered choices cost and what a new test should fix in advance.

#### The out-of-bound trials

**What they are.** An out-of-bound trial is a sum of 55 or less, or 145 or more, where 100 is expected. A working device gives one about once in 6.5 billion trials, so about 4 are expected in the archive's 25.8 billion. The cleaned archive keeps 168,024, of which 168,011 are in the main set, and 99.6% fall in 2008 to 2011. Nearly all must be faults. GCP removes such trials. §4.2 keeps them, and §8 repeats the tests without them.

**Why they are kept.** The first draft of the protocol, 2026-05-04, kept them "per GCP convention". That was a mistake about GCP's rule. The amendment of 2026-08-21 found it and left them in, as a stated departure, so that removing them is a reported check and not an unseen step of the cleaning. Both dates are before any main-set file was read. The amendment does not weigh what keeping them could cost Test A.

**They are not why check 2 failed.** §11's reproduction already removes them, as GCP does, so 6.932 is the composite without them. In the diagnosis of 2026-12-27, keeping them changed only three of the 445 events (#300, #340 and #379), and gave #300 a χ² too large to have a Z.

**What they appear to do to Test A's period reading.**
- With them in, 2.5% of the permuted values of the period reading's sign-flipping half lie above 6.40×10⁻⁴. That is about 62 times the half's floor, 1.03×10⁻⁵, which is the statistic's size at the injection it detects with 80% power on synthetic sets. The observed value, 5.40×10⁻⁵, is about 5 times the floor and still gives p = 0.19 on that half.
- Those synthetic sets hold no such trials.
- The test's false-alarm rate is unaffected, since it is a permutation test. Its power is what suffers. So the period reading's null says little about an effect spread over the registered periods.
- The central reading shows no such sign. The upper end of its 95% interval, 1.81×10⁻⁴, is below its own floor, 2.52×10⁻⁴. So its null does speak against an effect of that size in the central 15 minutes.
- Outcome 13's reading (a) rests on the period reading, so it is weaker for the same reason.

**What the outcome would have been without them.** §8's arm gives every p-value needed, and the zones below are §7.1's. The routing was read by giving those zones to the study's own outcome function.

| | as registered | without the out-of-bound trials |
|---|---|---|
| Test A | 0.773, clean null | 0.0092, marginal |
| Test B | 0.201, clean null | 0.0093, marginal |
| Test C | 0.067, indeterminate | 0.120, indeterminate |
| Phase 3 combined | suggestive null | inconclusive |
| Phase 4 | 0.0048, enriched | 0.0024, enriched |
| Phase 5, exploratory | 0.0004 | 0.0004 |
| Outcome | §7.5, mixed: Outcomes 8 and 13 both satisfied | §7.5, mixed: no named outcome satisfied |

- **It would not have been a rejection.** A clean rejection needs p below 0.005, and 0.0092 is in the marginal zone. It would be significant at the usual 0.05.
- **The outcome would still have been a mixed pattern.** Outcomes 8 and 13 both need a Test A that is not marginal, so neither would apply, and with Outcome 13 would go its reading that archive structure explains Phase 4's enrichment.
- **Why the registered result stands.** The rule was fixed first, and changing it now would be choosing the analysis by its answer.

#### If the central reading were dropped as well

This takes two changes chosen with the results known, both of which make p smaller.
- Without the out-of-bound trials the period reading alone gives p = 0.0046, below 0.005. A clean rejection also needs the effect to reach the floor of the half that carries it. The arm's record does not name the half, so the tiles were read again from the archive on 2026-12-28.
- **The sign-keeping half carries it,** with p = 0.0023, against 0.051 for the sign-flipping half. The same program gives the record's own values on the primary analysis and on the arm.
- **Test A would then be a clean rejection, narrowly.** Its effect, 6.50×10⁻⁶ (95% interval 3.56×10⁻⁶ to 7.81×10⁻⁶), is 6% above that half's floor, 6.11×10⁻⁶.
- **Phase 3 would not be a strong rejection.** Test B is marginal, and Test C, at about 0.06, is indeterminate. §7.2 then asks whether Test D is robust. **It is not, so the reading is a fragile signal.** Test D needs all four of its smallest changes to the windows below 0.05. A start one minute earlier gives 0.0076, one minute later 0.0040, and windows longer by a quarter 0.0002, but windows shorter by a quarter give 0.063.
- **It is not evidence.** The central window is §5.3's first rule, and the period rule was added to it on 2026-11-25. By the central reading alone, the registered Test A gives p = 0.681.

#### If Phase 5 had not been demoted either

This takes a third change, setting aside a control that failed. The question was whether the three together would give Outcome 1, strong confirmation. **They would not.** §7.4 asks six things of it.

| Outcome 1 needs | on these three changes |
|---|---|
| Test A rejects | met, narrowly, on the half named above |
| Phase 4 enriched | met, p = 0.0024 |
| Phase 5 rejects | met, p = 0.0004, its effect 4% above its floor |
| §7.6's pattern type is correlation | **not met: the type is "neither"** |
| Test D robust | **not met: p = 0.063 with windows shorter by a quarter** |
| the genuineness gate (§6.8.6) survived | met: at least 73% of the effect is left after any one removal that counts |

- **How the type was read.** §7.6's registered code and cuts, on the saved rows it reads for the period rule. On the primary analysis it gives the record's own shares, to within 10⁻¹².
- **It misses on one cut of three.** Level 2 carries 0.37 of the difference, where at least 0.25 is needed. The persistence share is 0.11, where less than 0.5 is needed. Level 5 carries 0.19, where at most 0.15 is allowed. The cut is fixed and stays where it is.
- **It is not directional.** The sign-breaking share is 0.06, where 0.5 or more would be directional. The mean squared one-second step is 0.25% larger in the registered periods than in their shadows (standard error 0.09%), so the swings are larger, not smaller.
- **"Neither" is weak evidence against a correlation.** In the simulation of 2026-12-14 (`docs/phase6_diagnostics.md`), a correlation of the GCP's published size was planted over every registered second. Of its 400 replicates 22 reached a positive Phase 3 verdict, and 14 of those 22 then failed on the type.
- **What Test D and the gate add.** By the study's own outcome function, a Test D that is not robust gives Outcome 3, fragile signal.
- **The gate, read on its own, survives.** It triggers when removing a tenth of the evidence or less leaves under a third of the effect. The year 2010 and egg 2243, which trigger it in the registered analysis, now make almost no difference (102% and 102% left). The largest losses are for egg 1022 and the year 2001 (73% left in both). The effect is only just above its floor, so removing any one of 34 of the 133 eggs, or of 6 of the 16 years, takes it below.
- **How the two were run.** Vanda, 2026-12-28, at F″. As a check, two of Test D's registered changes and 29 of the gate's registered removals were computed again, and every one equals the record.
- **The control set aside.** §6.8.2's Phase 5 arm failed on its central reading, K–S p = 0.0201 against 0.025. Its period reading, the one that carries Phase 5 here, passed (0.861).

#### What it is good for

It gives a hypothesis for a new test: the period reading, out-of-bound trials removed, registered in advance and run on data nobody has analysed. Data that the project's successor, GCP 2.0, has yet to collect could serve. Its devices differ, so its floors would have to be set again, on synthetic sets that hold faults like the real ones.

#### What is not known

Which events and faulty stretches carry the change from 0.77 to 0.009 has not been looked at. Whether archive structure, faults or something linked to events is behind the enrichment is not settled by anything run here.

### Records

All under `/scratch/e1353371/s1_main_run_k3/` on Vanda, with copies outside the repository; results are not committed. SHA-256 of the report: `c8ce8fae906ec61fde567e0911046208c97749340055bd43968c966bc3411e7a`. The post hoc scripts `which_half.py`, `missing_term.py`, `pattern_type.py`, `posthoc_checks.py` and `posthoc_lib.py` and their results are kept beside those copies, and are not part of the registered code. The last two wrote `posthoc_checks.json` (`49c0fd864119`). First twelve digits of the records the report reads:

- `battery`: `81a0830f392c`
- `day_of_year`: `0a556cfebc2f`
- `phase1`: `549227277cf0`
- `phase3`: `d965a3cbb314`
- `phase4`: `36dc5e832261`
- `phase4_arm:error_list`: `849bfba70dc4`
- `phase4_arm:out_of_bound_excluded`: `8b12fbe8ee1f`
- `phase4_clone`: `e2e146d3880d`
- `phase5`: `d11b48d99c40`
- `supplementaries`: `6094264ebd1b`
