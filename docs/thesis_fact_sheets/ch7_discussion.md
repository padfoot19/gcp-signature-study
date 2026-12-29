# Fact sheet: Chapter 7, Discussion and Limits, and the Summary

Section 7.1 was written on 27 December 2026, before any result of the supervised tests, the scan or the network test on the main set existed, and has not been changed since. Sections 7.2 to 7.7 and the Summary were written with the results known.

Sources read at `a9ae39b4`. The short names are explained in `README.md`. Figures that repeat an earlier chapter have their source in that chapter's sheet.

## Section 7.1

| Statement | Source |
|---|---|
| A small p-value does not say which assumption is wrong | Greenland and others (2016), read in the open copy PMC4877414 |
| A slight defect in inclusion matters more as the sample grows | Meng (2018), read in the abstract only |
| δ + β, and that only the sum enters | the thesis's own equation for the linear kernel |
| With a bias the p-value falls to its smallest value, and without one it does not | the argument in the text; `check_ch7_bias.py` (below) |
| 1.1, 2.2 and 4.5; b = 0.33 | 0.05, 0.1 and 0.2 × √500; 7.31/√500 = 0.327 |
| Test A cannot fall below 2/10,001 | PR §5.3, §6.1 |
| The scan cannot fall below 1/835 | PR §6.6 |
| A rejection cannot separate an effect from selection at registration | PR §7.8-D3 |
| GCP's rule: events identified "prior to the event or prior to any examination of the data" | https://global-mind.org/methodology.html, read 27 December 2026 |
| GCP's registry gives no date of entry | https://global-mind.org/pred_formal.html, read 27 December 2026 |
| 0.97 to 0.99 of the rejections caused by an artefact in the first or last minute read as fragile | PR §6.4 (AM 2026-11-18) |
| 600 of 600 studies on all three tests, for events picked from noise and for a real effect | `check_ch7_selection.py` (below) |
| Pure noise passes all three in at most one study in 200 | a clean rejection needs p < 0.005 (PR §7.1), and the chance of all three cannot exceed the chance of one |
| Two in three or higher | 0.01/(0.01 + 0.99 × 0.005) = 0.669, with power taken as 1 |
| The era check: ten periods, stricter matching, power not measured | PR §7.8-D2; `configs/era_freeze.json` |
| 465 accepted events, 36 of them touching 29 December to 4 January and left out of the scan | PR §6.6 (AM 2026-11-15) |
| The supervised tests keep those events, and match the season to 45 days | PR §4.5, criterion 4. In the code the exclusion is only in the scan (`src/gcpsig/anomaly/enrichment.py`) and its control |
| A profile of the archive by calendar date is reported | PR §6.6; `src/gcpsig/supervised/main_set_outcome.py` |
| Two of the battery's five primary tests survived | the sheet of Chapter 5 |
| 6.932 against 7.126 over 445 events; three tests, two not met; no fault found; cause not known | PR §11; P1 2026-12-26 (second entry), 2026-12-27 (second entry) |
| Every value of the cleaned main set is in the files as fetched | P1 2026-12-27 (fourth entry) |
| The results are of the archive as served; what lost data could do | PR §11, "What the failure is not used for"; AM 2026-12-27 (second entry) |
| A goal-oriented effect predicts the same pattern, and must be named beside a positive claim | PR §7.8-D4 |
| 0.974 and 0.23 | Table 5.2: 779 and 186 of 800 |

### Two calculations on made-up data

Both programs and their outputs are in `posthoc_2026-12-29/thesis_checks/`. Neither reads the archive.

`check_ch7_bias.py`: five dimensions, ten baselines an event, 999 permutations, 100 sets (30 at 3,200 events).

| Events | Bias (SD) | Median p | Share p ≤ 0.05 | Mean statistic | SD of permuted values |
|---|---|---|---|---|---|
| 50 | 0.0 | 0.4775 | 0.05 | 0.00496 | 0.06956 |
| 200 | 0.0 | 0.4950 | 0.03 | −0.00138 | 0.01759 |
| 800 | 0.0 | 0.5120 | 0.03 | −0.00047 | 0.00433 |
| 3200 | 0.0 | 0.5455 | 0.00 | −0.00031 | 0.00108 |
| 50 | 0.1 | 0.4765 | 0.07 | 0.00915 | 0.06994 |
| 200 | 0.1 | 0.3465 | 0.19 | 0.01102 | 0.01741 |
| 800 | 0.1 | 0.0485 | 0.51 | 0.01004 | 0.00437 |
| 3200 | 0.1 | 0.0010 | 1.00 | 0.00889 | 0.00109 |

Without a bias the median p stays near 0.5. With one, the statistic settles at the square of the bias, 0.01, and p reaches the smallest value it can take, 0.001.

`check_ch7_selection.py`: 600 made-up studies of each kind. The statistic is a simple excess and **not** the signature feature. So this shows what kind of thing the tests cannot see. It is not a measurement of the registered tests.

| Made-up study | Main test, 0.05 | And passes Test D's four | Scan, 0.01 | All three | Mean excess per event |
|---|---|---|---|---|---|
| Noise | 0.043 | 0.007 | 0.010 | 0.005 | 0.000 |
| Noise, events picked after a glimpse | 1.000 | 1.000 | 1.000 | 1.000 | 0.336 |
| Real effect in the windows | 1.000 | 1.000 | 1.000 | 1.000 | 0.337 |

## Sections 7.2 to 7.7 and the Summary

| Statement | Source |
|---|---|
| Fifteen minutes is about a fiftieth of the mean registered period | 48,050 s / 900 s = 53; `docs/preregistration_design_notes.md`, 2026-10-30 |
| The central reading finds the claimed effect, at the centre, in 0.993 of sets | Table 5.2: 794 of 800 |
| Test A finds ξ₀ at every registered second in about a quarter of sets | Table 5.2: 186 of 800; P6 2026-12-14: 0.2675 of 400 |
| The scan finds it in 0.15 of 400 | P6 2026-12-14, reading R3 |
| GCP's own statistic would reject at 0.05 with probability 0.96 | P6 2026-12-14 (calculated power 0.957, given there "for comparison only"); `docs/drafts/outcome1_joint_reach_design.md`, Part 10.1 |
| ξ₀ over the registered periods is a little under half of the claimed total | P6 2026-12-14: 0.475 |
| About 1,000 usable events | 414 × (0.75/0.475)² = 1,032, from Table F.2 and the line above, if the number of events goes as the inverse square of the effect |
| Six and fourteen standard deviations | 45/√50 = 6.4; 100/√50 = 14.1 |
| Essentially every out-of-bound trial is a hardware fault | PR §4.1 |
| A yearly and a half-yearly cycle were removed from the scores | PR §6.6 |
| Fourteen entries since registration, four of them after the main set was fetched | the sheet of Appendices A to D |
| 148 of 444 events reproduced to the third decimal | the sheet of Chapter 6 |
| 4,000 generators planned for GCP 2.0 | the HeartMath Institute's page on the network, read 28 December 2026. None of the network's data were read |
| The Summary says that the check failed | PR §11, which requires it of an abstract |
| Every reading without out-of-bound trials | the sheet of Chapter 6 |

## The thesis's own judgement, and not the protocol's

1. **"If all three agree" (7.1).** The four remaining explanations are the thesis's list. It was written before any result existed.
2. **The New Year events in the supervised tests (7.1).** The protocol gives the reason for leaving these events out of the scan. It does not say that the supervised tests keep them and are open to the same confusion.
3. **The scan answers the critique of selection only in part (7.1).** PR §7.8-D3 says that the scan "carries the selection question", and the proposal says that it addresses the critique "at root". The thesis claims less, because high scores are counted on GCP's own windows.
4. **A pass of the era check would be weak reassurance (7.1).** Its power was not measured.
5. **The choice between the two readings of the scan is open (7.2).** The registered reading is structure of the archive, and it is reported as such. The remark was made after the results.
6. **One clone with p = 0.543 as evidence about the roster of eggs (7.2).** The text says how weak it is.
7. **The two observations on the network test (7.2).** The test is exploratory, and nothing is claimed from it.
8. **Test A is a blunt instrument for GCP's claim in its exact form (7.3).**
9. **Keeping the impossible values in the main analysis was the wrong way round (7.4, 7.6).**
10. **The seven requirements for a new test (7.6).** Events admitted by a fixed rule come from PR §7.8-D4. The others are the thesis's.
