# Fact sheet: Chapter 4, Methods

The chapter states the rules of the protocol. The values measured under them are in the sheet of Chapter 5.

Sources read at `cefb46dd` (18 December 2026). Statements about the lock-in were read at `5f15d925` (23 December). The short names are explained in `README.md`.

## Statements and their sources

| Section | Statement | Source |
|---|---|---|
| 4.1 | Two primary hypotheses and four secondary ones | PR §2.1 to §2.3 |
| 4.1 | Phases 3, 4, 5 and 6 | PR §1.3 |
| 4.2 | z = (x − 100)/√50; the network series divides by √N(t), with N(t) the eggs that report | PR §4.2, §4.5, §5.1 |
| 4.2 | Sub-windows of 3 s, and of 15 s as a check; cumulative sum restarted; time from 0 to 1; lead-lag, four channels | PR §5.1, "Per-window feature vector" (AM 2026-07-11, 2026-08-19) |
| 4.2 | Only complete sub-windows enter; a window with none has no feature | PR §5.1 (AM 2026-11-11, fourth entry) |
| 4.2 | Dimension 1364 at L = 5 | PR §5.1 step 4 |
| 4.2 | The whole-window signature had no more power than its level; sub-paths had 0.98 to 1.00 | PR §5.1, "Why (measured, not assumed)" |
| 4.2 | Why three seconds; the network variance in the antisymmetric level-2 term | PR §5.1, same paragraph |
| 4.2 | "Driven by inter-RNG correlations on a 1-second time scale" | Bancel and Nelson (2008), p. 17 of the version the protocol quotes (PR §5.1) |
| 4.2 | Each coordinate averages a polynomial of degree at most L in three consecutive values | PR §5.1, "How the feature is computed"; §6.6 |
| 4.2 | The whole-window signature as a descriptive supplement; per-egg series kept for the network test | PR §5.1 |
| 4.3 | Registry windows unmodified; the table of overrides; four entries dated from GCP's own event pages | PR §5.2 |
| 4.3 | T of 60, 300, 900 and 3600 s, headline 900; the centring rules | PR §5.3 |
| 4.3 | Ten baselines; six criteria and their tolerances; candidates on every minute; no shared second; registry order; fewer than ten, and none | PR §4.5 |
| 4.3 | Coverage matched and not thresholded; the tolerance is a judgement; the counts are reported | PR §4.5 |
| 4.3 | Era and egg identity are not matched | PR §4.5, "Exchangeability scope"; §7.8-D2 |
| 4.3 | The second reading: tiles, shadows, positions, weights, block permutations, sign halves, twice the smaller p, "carries" | PR §5.3, "A second window rule" (AM 2026-11-25, first and second entries), items 1 to 6 |
| 4.3 | One event leaves the second reading, because it recurs weekly | PR §5.3 item 2 |
| 4.4 | Test A's five steps; the headline; the 24 combinations and how their table is read | PR §6.1 |
| 4.4 | Test B: single-step max-statistic on standardised level statistics; level 5 held 95% of the raw null maximum at c ≥ 1; the shares; the lagged products | PR §6.2 (AM 2026-09-19 second entry, 2026-11-12 second entry, 2026-11-13 first entry) |
| 4.4 | Test C: unweighted features, L² logistic regression, nested 5 × 5 cross-validation, label-permutation p, interval, AUC by level, period reading | PR §6.3 |
| 4.4 | Single windows are hard to separate at the effect for which Test A has 80% power | PR §6.3 |
| 4.4 | Test D: twelve changes; robust if p < 0.05 under the four smallest | PR §6.4 |
| 4.4 | The fifth test, removed on 1 June 2026; z = 1.66, p = 0.097 | PR §6.5, §7.2 |
| 4.5 | Windows of 900 s every 300 s; only complete windows scored; k = 50; a corpus of a tenth; mean squared variance-norm distance; no level weights | PR §6.6 |
| 4.5 | 44 dimensions: every monomial of degree at most 3, 14 of 15 of degree 4, 11 of 21 of degree 5 | PR §6.6, "What the scan can see" (19 + 14 + 11 = 44) |
| 4.5 | Normal scores; harmonic adjustment; z for each event under two window rules; the statistic T | PR §6.6, the enrichment test |
| 4.5 | The headline set: accepted events less those touching 29 December to 4 January; 429 of 465 | PR §6.6, "Event set" (AM 2026-11-15) |
| 4.5 | Three variants that decide nothing | PR §6.6, "Sensitivity arms" |
| 4.5 | 834 whole-week shifts of 835 weeks; the min-p formula; smallest value 1/835; reject at p < 0.01 | PR §6.6, "Null" and "Decision criterion" |
| 4.5 | The count of the top 500 windows that it replaced, and why that count had no power | PR §6.6, closing note (a shift of 0.33 standard deviations; the top 0.03% of 1.58 million windows) |
| 4.5 | The Box-Pierce statistic over lags of 1 to 7 days | PR §6.6, "Reported alongside"; §7.4 Outcome 5 |
| 4.6 | The correlation matrix of per-second series; three summaries; λ_max = 1 + (N − 1)ρ; standardised against 1,000 draws on the window's own cells | PR §6.7 items 1 and 2 (AM 2026-11-27, first entry) |
| 4.6 | The joint test with the Gaussian kernel as headline, and why; preference for the exact set of eggs; period reading | PR §6.7 |
| 4.6 | The signature-kernel matrix, retired in June 2026 | PR §6.7 (AM 2026-06-24, second in the log) |
| 4.6 | The correlation of squared increments, and the eigenvector diagnostic | PR §6.7, "Exploratory"; §12 |
| 4.6 | The test is reported as exploratory after a control failed | AM 2026-12-18 (second entry); PR §10 |
| 4.7 | "Consistent with" and "not supported"; three conditions for entering the battery; the examples left out | PR §6.9, "Purpose", "Inclusion filter" |
| 4.7 | The exclusive-or mask, what it cancels, the four routes | PR §6.9, "XOR processing and confound channels" |
| 4.7 | The five primary tests and their decision rules | PR §6.9.1 to §6.9.4, §6.9.9 |
| 4.7 | The mask route is improbable on physical grounds, and its sign test cannot be run | PR §6.9.9 (AM 2026-12-03, first entry) |
| 4.7 | Four exploratory tests | PR §6.9.5 to §6.9.8 |
| 4.7 | The last two of them were not implemented | `src/gcpsig/supervised/ledger.py` (no producer); `docs/commitment_registry.yaml` |
| 4.7 | Level 0.05 for each test, no correction; the joint false-positive rate is calibrated; demotion below 80% power | PR §6.9, "Interpretation framework"; §7.7; §10 |
| 4.7 | Three of the five were demoted at lock-in | ALT 2026-12-19 and 2026-12-23; AM 2026-12-19 and 2026-12-23 (second and third entries) |
| 4.8 | The four zones and the cell in tension; the intervals | PR §7.1 |
| 4.8 | The table of combined verdicts, 128 cells; why a clean Test A alone is a suggestive confirmation | PR §7.2 |
| 4.8 | The genuineness gate: single eggs, single years, the integrity subset; at most a tenth of the evidence, less than a third of the effect left | PR §6.8.6; §7.4 Outcome 7; §7.7 |
| 4.8 | Level shares 0.25 and 0.15; the persistence share and its population values; the odd share; read at c = 0.5 and sub-paths of 3 s; the 80% check at lock-in | PR §7.6 |
| 4.8 | The label flat, decaying or unresolved | PR §7.8-C2 |
| 4.8 | The thirteen outcomes; exactly one; precedence; mixed patterns | PR §7.4, §7.5 |
| 4.8 | Figure 4.1, the outcome tree | after Figure 1 of the proposal, redrawn to PR §7.4 and §7.5. The proposal's Figure 2 draws the same tree (AM 2026-12-29). `posthoc_2026-12-29/thesis_checks/check_outcome_tree.py` compares it with `src/gcpsig/supervised/outcome.py` on 11,448 combinations of verdicts: no difference |
| 4.8 | The limits on outcomes 2 and 8, and the deficit direction | PR §7.4 items 1, 2 and 8 |
| 4.8 | Outcomes 1, 4, 6 and 8 left the confirmatory set | AM 2026-12-18 (second entry) |
| 4.8 | The five rules of attribution; outcome 8 reads the mask-family test alone; the residual at the least-exposed egg | PR §7.7 |
| 4.9 | The fourteen assumptions of Table 4.2, and the five supplementary analyses | PR §7.8 (A1 to A7, B1, C1, C2, D1 to D4) |
| 4.9 | Two of the five could not be run | `src/gcpsig/supervised/supplementaries_run.py`, `NOT_RUN` |
| 4.9 | The sensitivity arms and how they are read | PR §8 |

## The thesis's reading of the protocol

- **Outcome 9 cannot be asserted in this study.** The protocol does not say so in one sentence. It follows from PR §10, by which the event-category test is exploratory if κ stays below 0.6, and from §7.7 rule 2, which needs that test and the population test.
- **"Rejection" in Table 4.1** means a verdict of strong rejection or suggestive confirmation. PR §7.2 sends those two verdicts to the outcomes that need a rejection. PR §7.4 itself says "network-path rejection".
- **Table 4.1 gives each outcome in one line.** The full conditions are in PR §7.4, and several have parts that the table leaves out.
- **The names of the rows of Table 4.2** are the thesis's. The protocol labels them A1 to A7, B1, C1, C2 and D1 to D4.
- **"A Mahalanobis-type distance"** is the thesis's description of the variance norm of Shao and others (2023).
