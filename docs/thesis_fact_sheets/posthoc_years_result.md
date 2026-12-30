# Post hoc: the main analysis without 2008 to 2011. Result

Run 2026-12-30 on Vanda (jobs 1870556, 57, 76 to 81, 90), read 14:50 the same day. The plan was fixed before
(`posthoc_years_plan.md`, SHA-256 `0191546bbb6044744c582532911a6b3b0e6b7ab9c45ad5cdcc73cdf585e9d13f`) and followed; nothing was changed after a result was seen. Not registered, not evidence, changes no verdict.

| | registered, 16 years | 16 years, out-of-bound trials left out | 12 years (this run) | 12 years, out-of-bound trials left out |
|---|---|---|---|---|
| Events, whole-period reading | 411 | 411 | 286 | 286 |
| Test A, p | 0.773 | 0.0092 | 0.082 | 0.081 |
| its period pair | 0.387 | 0.0046 | 0.041 | 0.041 (half of Test A's p, which the period reading carries) |
| its central window | 0.681 | 0.681 | 0.734 | not recorded apart |
| Test A, statistic / floor | 5.40e-5 / 1.03e-5 (flip half) | 6.50e-6 / 6.11e-6 (keep half) | 5.40e-6 / 6.11e-6 (keep half) | 5.47e-6 |
| Test B, p | 0.201 | 0.0093 | 0.062 | 0.061 |
| Test C, p | 0.067 | 0.120 | 0.375 | not run (plan) |
| Test D | not robust | not robust | not robust | - |
| Scan, p (full / central) | 0.0048 (0.0024 / 0.817) | 0.0024 (0.0012 / 0.848) | 0.0024 (0.0012 / 0.848) | not run (plan) |
| Scan, statistic of the full rule, events | 3.95, 427 | 3.97, 427 | 3.17, 292 | - |
| Network test, p / statistic (floor 0.001666) | 0.0004 / 0.001732 | 0.0004 / 0.001735 | 0.0088 / 0.001623 | 0.0088 / 0.001624 |
| Outcome by the registered program | 8 and 13 | none named | 13 alone | - |

Zones, 12 years: Test A indeterminate, Test B indeterminate, Test C clean null; verdict inconclusive; network test marginal and
under its floor; gate not applicable. Test D's four deciding moves: 0.052, 0.038, 0.171, 0.0010 (two of four under 0.05; all four needed).
0.0012 is the smallest p the scan can give (1 of 835, when the true calendar ranks first under both of its rules), 0.0024 the smallest
when it ranks first under only one, as here (corrected 2026-12-30: this line called 0.0024 the smallest the two rules together can give).
The scan's three other registered event sets on the 12 years, p (full / central), from `phase4_posthoc.json`: all accepted events
0.0072 (0.0036 / 0.875); without those of 20 to 22 September 0.0048 (0.0024 / 0.874); GCP's acceptance column ignored
0.0024 (0.0012 / 0.854).

Read as the plan says: Test A is indeterminate, which is what an evenly spread effect on fewer events would give (about 0.1 was
expected) and what chance would give too.

What it adds: the main test's 0.77 rested on 2008 to 2011's data as recorded. The scan's result does not depend on those years.
The 603 out-of-bound trials left in the 12 years change nothing (0.082 against 0.081). The network test is weaker without the years.
The 12-year events are also in the 0.0092, so the two are not two pieces of evidence.

To be said with it: check 2 failed (6.932 against 7.126 over 445 events, limit 0.05), no fault found, cause not known; the years were
chosen with the results known; the floors were set for the full set. The scan's result, if real, would fit an effect of the
experimenter or of the choice of events as well as one of the events themselves (section 7.8-D4).

Checks: made-up data through all three phases; the scan's composition gives the registered values on the registered scores; the 312
central windows kept are the run's byte for byte; of the 286 events in the whole-period reading 281 are, and the other five
(255, 256, 404, 406, 411) stand at the gap's two edges; the reader gives the registered outcome on the registered records.

## Files
The three records of this run, the program that ran the registered code on the twelve years, and the script that writes Table E.6 from
the records are kept by the author and are not in a public record yet. SHA-256 of the records:
- `phase3_record.json`: `a002a010055c740ac3932295b2ab8c4492b4dd8994ca09b1d3655402c2830b71`
- `phase4_posthoc.json`: `88508c1d2c82fc34cef07387596a7d901449c49a33e39622b73b5e029b8b4d0d`
- `phase5_record.json`: `c93ab39a7ab9d1521cd7b0c02e93de86f84044453b837551725906f5d63c28ff`
