# What review is left, and what is building — the map of 2026-11-10

The owner asked, before the `supervised/` round's first lens, for a map of the review work left in
the whole project. This is it, measured at `2ef4906`. It reads with
`docs/verdict_surface_audit_2026-11-09.md`, which set Study 1's finish line, and
`docs/finding_taxonomy.md`, which says why that line terminates.

**In one paragraph.** Study 1's remaining review is finite and countable: the verdict surface's 24
unpinned slots, plus one round over code added since its surfaces closed. Most of what stands
between Study 1 and lock-in is *building*, not review. The largest unread code is Study 2's,
which is exploratory.

## Study 1, before lock-in

**The finish line: 24 verdict slots to pin** (`VERDICT_PIN_CEILING`, 33 until 2026-11-10).

| work | slots | size | kind |
|---|---|---|---|
| `supervised/` round, chunks 1 and 2 (open) | 9: the four zones, combined-verdict, test-d-robustness, named-outcome, level-locus, lag-reading | 7,053 lines; 15 lens passes and one campaign | review |
| `supervised/` chunk 3, Test C | zone C's input | 1,986 lines | review, after Test C's interval (`s1-test-c-calibrated-interval`) and label-permutation p (`s1-test-c-label-permutation`) are built |
| the three group-B slots outside `supervised/` | phase4-enrichment, control-synthetic-injection, lock-in-permitted | `anomaly/enrichment.py` rewritten 2026-10-10 after its only campaign; `s1-synthetic-injection-monotone-each-generator`, `s1-lock-in-verdict-commit-tie` and `s1-lock-in-exploratory-join` absent | a small build and a campaign |
| the §6.9 battery and the §7.7 overlay | battery-device-family, -population, -event-category, -timing-archive, -mask-family; attribution-rule; outcome8-direction | most runners unbuilt | **building**, then review |
| the shuffled-event and pseudorandom controls | control-shuffled-event, control-shuffled-phase5, control-pseudorandom, control-pseudorandom-phase5 | the shuffled control draws i.i.d. windows and ignores its dates; the pseudorandom substrate was never acquired | **building** |
| §11's reproduction | phase1-integrity | §11 fixes no tolerance for "reproduced" (`s1-phase1-reproduction-tolerance`) | **the owner's decision** |

**Code added since its round closed, never read by a lens** (measured by `git log --since` against
each round's close, and checked against the write-ups that name each file):

| surface | unread | why it matters |
|---|---|---|
| `audit/` | `binding_quotes.py` (247), `cited_figures.py` (220) and `scripts_gate.py` (186), built by later rounds; `commitments.py` +313 | the gates that police everything else; none has had a round |
| `acquisition/` | `rotten_list.py` (273, new 2026-11-06); `clean.py` and `registry.py` changes (~300) | the §4.2 exclusion, upstream of every result |
| `paths/` | +525 since 2026-08-25 (`features.py` +335, the §5.1 construction; `window.py` +187) | every test's features |
| `mmd/` | +229 since 2026-08-27 (`permutation.py` +142) | Test A's engine |
| `scripts/` | 9 since the 2026-10-21 triage, about 1,800 lines (`study1_phase4_bp_missing_days`, `_stream_reuse`, `_knn_distance_form`, `study1_burst_power`, `study1_genuineness_sliver`, `_validation`, `study1_unsynchronised_lag`, `study2_cross_feed_event_ids`, `study1_test_c_interval`) | drivers of recorded measurements |
| branch `archive-download-route` | about 370 lines, not merged | how the GCP archive is fetched |

About 3,700 lines in all: one delta round of two chunks, scoped to the lines that decide something.
`alternatives/` (+494 since 2026-09-02) and `network/` (+55) are left to the battery build and to
the `supervised/` round's seams lens respectively; `controls/runners/` (+890 since 2026-10-06) was
read by the `controls/` round except `genuineness_validation.py`'s source, read there through its
tests.

## Study 2, exploratory

| work | size | state |
|---|---|---|
| `sweep/` | 9,716 src, 9,839 tests | **never reviewed as code.** The coverage map shows it reviewed from the 2026-08-07 binding-text review; the anomaly round handed three items "to the sweep round", which never ran. Its four location-calibration versions are all still imported. |
| `families/` | 3,824 src, 4,515 tests | **never reviewed as code**; read only as a dependency (the clustering round's seams lens) |
| branch `study2-egg-quality` | about 2,800 lines | review on merge, after the owner pins the rule |
| projection, binning, streaming, l2, acquisition, clustering, anomaly | ≤ 170 lines of drift each | closed |

About 28,000 lines, roughly eight chunks: more than all of Study 1's remaining review.

## Records to fix along the way

- **`docs/review_coverage.tex` is wrong** about `sweep/` and `families/`. Its own header says status
  comes from what was read, never from a name.
- **Hand-offs from the `controls/` round:** the mutation coverage map cannot see lines run only in
  fork-pool workers; `test_knn_blocks_compose_into_the_model_s_cross_check` and
  `test_files_that_are_not_task_records_are_ignored` sit in the wrong class; each chunk's cut list.
- **`scripts/` tier C** (100 files, notes only) and **tier R** (10 files, the scripts gate only) stay
  unreviewed by plan.

## The order, as recommended to the owner

1. The `supervised/` round, now.
2. A Study 1 delta round: the `audit/` gates, the `acquisition/` exclusion, `paths/`, `mmd/`, the new
   scripts.
3. Building Study 1's blocked slots, each reviewed as it lands: the long pole to lock-in.
4. Study 2's `sweep/` and `families/`, when Study 2 nears its own analysis.

After step 2, Study 1's review is only what new building adds.
