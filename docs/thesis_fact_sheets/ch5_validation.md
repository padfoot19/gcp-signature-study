# Fact sheet: Chapter 5, Validation Before Unblinding, and Appendix F, The Validation in Full

Chapter 5 is a summary, and Appendix F has the full account. Rows marked F.n are of the appendix.

Sources read at `5f15d925` (23 December 2026), and those of the last table at `a9ae39b4`. The verdict files are those of the Zenodo record. `configs/registered.yaml` and `configs/calibration_lock_record.yaml` were read as prepared for the calibration commit K, and K holds the same `registered.yaml`. The short names are explained in `README.md`.

## Statements and their sources

| Section | Statement | Source |
|---|---|---|
| 5.1, F.1 | Verdict files, import hashes, the gate; block, demote, report | PR, Lock-in clause; PR §10 |
| F.1 | What a demoted outcome and a demoted phase become | PR §10, opening paragraph |
| F.1 | The rule for the number of replicates, 100·max(p₀, 1−p₀)/min(p₀, 1−p₀); 1,900, 9,900, 900 and 400; 800 a curve point | PR §6.8; `src/gcpsig/controls/runners/aggregator.py` |
| F.1 | Sixteen verdict files; fifteen written before R″, the battery's at R″'s code | `configs/calibration_lock_record.yaml` |
| 5.1 | Table 5.1 | the verdict files; the P6, P4 and ALT entries named below |
| 5.2, F.2 | The z-score of an event, (N−1)·r̄·√(T₀/2) | PR §6.8.7 (Bancel and Nelson 2008, equations 4.1, 4.2 and 4.10) |
| 5.2, F.2 | ξ₀ = 4.26 × 10⁻⁵; Z₀ = 0.334; ρ_w(30, 900 s) = 5.43 × 10⁻⁴; the grid of eleven points | PR §6.8.7 (Bancel 2015, pp. 1, 8, 11); `docs/references/bancel_anchor_provenance.md` |
| F.2 | The retired figure of 0.067, and what was wrong with it | PR §6.8.7 (AM 2026-07-10) |
| 5.2, F.2 | The synthetic replication of the main set: 467 events, ten baselines, thirty eggs; ρ* by interpolation in log ρ | PR §6.8.7; P6 2026-12-16 |
| F.3 | The two-pass selection of c; exclusion at 112 of 1,900; the tie rule; Table F.1 | PR §9.1; P6 2026-12-16; `event_set.json`, `selection` |
| F.3 | The earlier rule "at or below 0.05", and the provisional run that passed it by one rejection in 2,000 | PR §9.1, history note; P6 2026-08-24 |
| 5.3 | Figure 5.1; ρ* = 4.111 × 10⁻⁴ = 0.757 ρ_w; power 0.994 at ρ_w and 0.065 at ξ₀ | P6 2026-12-16; `event_set.json`, `final_curve` |
| 5.5, F.3 | Threshold 2.516 × 10⁻⁴ and its spread; rejection rate at ρ* 0.895 of 200 and 0.855 of 800 | `event_set.json`, `threshold`; P6 2026-12-20 (second entry) |
| 5.5, F.3 | Test C's floor 0.5363; the network test's floor 2.353 × 10⁻³ | `event_set.json`, `testc_floor` and `phase5_floor`; P6 2026-12-16 |
| F.3 | The whole-window run of 10 July: 0.04 at ρ_w; the provisional 4.11 × 10⁻⁴ and 2.59 × 10⁻⁴ | PR §5.1; P6 2026-07-10, 2026-08-24 |
| 5.3, F.3 | The period reading: 414 of 467 events; two planted effects; Table F.2 | PR §9.2; P3 2026-12-18 |
| 5.3 | Table 5.2, Test A's combined p | P6 2026-12-20 (second entry) |
| F.3 | Table F.3, and the figures 90, 112 and 82 to 100% | PR §6.1 (a design measurement) |
| F.3 | Bursts of 60 s and 3 s; the fluctuating correlation | P6 2026-11-10 |
| F.4 | The uniformity rule; the limits for each stream | PR §6.8 items 1 and 2; P6 2026-12-18 (third and fourth entries) |
| F.4 | The clone's construction and its means | PR §6.8 item 1; P6 2026-12-18 (fourth entry) |
| F.4 | The shuffled events' construction; ten placements that cannot be drawn | PR §6.8 item 2; P6 2026-12-18 (first entry) |
| 5.4, F.4 | Table F.4; the network arm's p = 0.0201 against 0.025 | P6 2026-12-18 (third entry); `shuffled_event.json`, `pseudorandom.json` |
| 5.4, F.4 | A sound pipeline fails such an arm about one time in ten | PR §6.8; AM 2026-12-18 (second entry) |
| F.5 | The five generators | PR §6.8 item 3 |
| F.5 | Table F.5 | P6 2026-12-18 (fifth entry) |
| 5.3, F.5 | Table F.6; no clean window for outcome 8 | P6 2026-12-16; `outcome8_set.json` |
| 5.3, F.5 | Table F.7; outcome 1 or 4 in 0.935 of sets | P6 2026-12-23 |
| F.5 | 1.6% of null sets reach a positive outcome linked to events | P6 2026-10-10 |
| F.6 | Table F.8, and how the sizes of the planted effects were fixed | PR §6.8 item 4; P6 2026-12-18 (sixth entry) |
| F.6 | Median level shares at ρ* | `event_set.json`, `threshold` |
| F.6 | How often the locus rule reads each kind of planted effect rightly, over shifts from 0.023 to 1 standard deviation an egg | PR §7.6 |
| F.6 | Test B's switch: six cells of 200, no set on which the two methods differ | PR §10; P6 2026-12-20 (first entry) |
| 5.3, F.7 | The scan's arms, 9,900 replicates, fail at 133; Table F.9 | PR §6.8 item 5; P4 2026-12-21 |
| F.7 | The cross-checks of the nearest-neighbour score; Table F.10 | P4 2026-12-21 |
| 5.3, F.7 | The scan's power: 0.780 with the claimed total, 0.15 with ξ₀ at every second | PR §6.6 (P6 2026-12-11); P6 2026-12-14, reading R3 |
| F.7 | Records computed from 15 December, before registration; the files they import equal R's | P4 2026-12-15, 2026-12-21 |
| 5.3, F.8 | The gate's two effects and its two-stage count; Table F.11 | PR §6.8.6; P6 2026-12-19 |
| 5.4, F.9 | The mask-family validation: 151 of 400 against 0.80 | ALT 2026-12-19; AM 2026-12-19 |
| F.9 | The battery's geometry, background and sizing rule | PR §9.4 |
| 5.4, F.9 | Table F.12; the two tests demoted for power | ALT 2026-12-21, 2026-12-23; AM 2026-12-23 (second and third entries) |
| F.9 | The ladder that was ended early, and the 13,000 core-hours it would have taken | AM 2026-12-21 (first entry); ALT 2026-12-21 |
| F.9 | The error in that entry, its correction, and the redraw | AM 2026-12-21 (second entry), 2026-12-22; ALT 2026-12-23 |
| 5.4, F.9 | Table F.13; the joint false-positive rate 0.0515 against 0.10 | ALT 2026-12-23; `battery.json` |
| 5.5 | Table 5.3 | `configs/registered.yaml` |
| 5.5 | Table 5.4 | AM 2026-12-18 (second entry); PR §7.7, §10; `records/lock_in_demotions.json` |
| 5.5, F.10 | The era check | PR §7.8-D2 (AM 2026-12-23, first entry) |

## After the calibration commit

| Section | Statement | Source |
|---|---|---|
| 5, opening | K was made on 23 December 2026 | PR header |
| 5.5 | K′ and K″ carry the same registered values | `configs/registered.yaml` at K, K′ and K″ differs only in `registration_commit` |
| 5.5 | The era check ran on 27 December, and the stricter match was adopted | `records/era_check.json`; `configs/era_freeze.json` |
| 5.5 | The archive as cleaned holds 168,011 out-of-bound trials | `archive_cleaning/primary_clean_record.json` |

## Derived in the thesis, and not stated in a source

1. **194 of 200 for the level-share check at lock-in (F.6).** The gate's log says only that the check passed. The count comes from the gate's own function, `level_share_region_rate`, run on `threshold.level_mmds_per_replicate` of `event_set.json`. 80% is required.
2. **"Nearly one in five" (F.4).** 1 − (1 − 0.093)² = 0.18, with the two network arms taken as independent.
3. **The z-score of ξ₀ at thirty eggs, 0.19 (F.3).** (N − 1)·ξ₀·√(T/2) with N = 30 and T = 48,050 s, the mean registered period (`docs/preregistration_design_notes.md`, 2026-10-30).
4. **"About three quarters of it falls inside the fifteen minutes" (5.3).** A reading of ρ* = 0.757 ρ_w.
5. **The power at ρ* is above 0.80 (F.3).** The sources give 0.895 and 0.855 without comment. The threshold is therefore the median statistic of an effect that is detected in more than four sets of five.
6. **A correlation just below Test A's reach also looks like outcome 8 (F.5).** Read off Figure 5.1.
7. **Table 5.4** is put together from its three sources.
8. **The synthetic data hold practically no out-of-bound trials (5.5).** The binomial tail gives 1.5 × 10⁻¹⁰ a trial.
9. **The lists of limits in Section 5.5 and F.10** are the thesis's. Each item is stated in the protocol or in a dated entry.

## Not measured, as the thesis says

- The power of the era check.
- The rate at which the outcome rules give a positive reading under a complete null since the period reading was added. The 1.6% is older.
- Why the sign-flipping half reads the family and category cells of the battery near zero.
