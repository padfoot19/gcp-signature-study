# Fact sheet: Chapter 3, Data and Pre-Registration Design

Sources read at `cefb46dd` (18 December 2026), and at `a9ae39b4` for everything after the calibration commit K. The short names are explained in `README.md`.

## 3.1 to 3.3: the archive, the rules and the splits

| Statement | Source |
|---|---|
| Trial = sum of 200 bits, null mean 100, variance 50; 4 eggs in 1998, about 65 in 2015, about 70 at the peak; PEAR, Mindsong and Orion | proposal, "Data Description and Access", table of dataset characteristics. Not measured from the archive |
| The exclusive-or step is intended to remove bias in the mean | GCP's page on its devices, https://global-mind.org/reg.html, read 29 December 2026: "To eliminate biases of the mean [...] an exclusive or (XOR) mask is applied" |
| 1 August 1998 to 31 December 2015 = 6,362 days; tuning 518, main 5,844 | PR §4.1, §4.3; arithmetic |
| Bulk daily files, GPL; a day is fetched, absent or failed | PR §4.1 |
| Survey of 7 November 2026 by headers only: 6,331 days held, 31 not | P1 2026-11-07; proposal, "Access status" |
| 1 January 2014 served at 46 bytes; 32 listed days; 4 in the tuning set, 28 in the main set, 18 in 2015 | PR §4.1; `docs/archive_days_not_held.csv` |
| A day not on the list stops the acquisition, and is added only by amendment | PR §4.1 (AM 2026-12-08, first entry; 2026-12-10, ninth entry) |
| Two days added for a declared trial size of 32; no event on either; no value read to decide it | AM 2026-12-26; P1 2026-12-26 (first entry) |
| Registry snapshot fixed by SHA-256; 510 events parse | PR §4.1, §4.3 |
| Five leap seconds in the span; the record is dropped; any other form stops the acquisition | PR §4.1 |
| Two counts of out-of-bound trials are reported | PR §4.1, "Whether the stream was cleaned upstream" |
| Error list: "must be used for formal analyses"; 76 rows; snapshot of 5 November 2026; three reading rules | PR §4.2 |
| Out-of-bound: 145 or more, or 55 or less; about 6.4 standard deviations; flagged and kept; GCP nulls them | PR §4.1, §4.2; 45/√50 = 6.36 |
| Out-of-support values nulled and counted | PR §4.2 |
| Seven unsynchronised eggs, with GCP's two quoted phrases; left out of the new analyses, kept by the reproduction | PR §4.2 |
| Null trials; the 30% rule on cells, for each window length; a separate stratum | PR §4.2 |
| The unspecified-event rule excludes no accepted event on the pinned snapshot | PR §4.2 (AM 2026-11-13, fourth entry) |
| GCP's acceptance column enters the scan and the reproduction only | PR §4.2, §4.3 |
| Two pairs of identical windows, read once | PR §4.2 (AM 2026-12-08, sixteenth entry) |
| 42 and 468 events; 34 and 465 accepted; 41 and 467 windows | PR §4.2, §4.3 |
| Nothing is fitted to the tuning set; c and the thresholds come from synthetic data since July 2026 | PR §4.3 (AM 2026-11-21, first entry) |
| No replication set: 17 events, 9.8% against 5.4%, about 260 events for 80% power; folded in on 15 November 2026, before any main-set file was read | PR §4.3 |
| No power analysis sets the number of events | PR §4.4 |

## 3.4: the archive as held

| Statement | Source |
|---|---|
| Table 3.1, tuning set, and the two paragraphs after the table | P1 2026-12-16 |
| Main set fetched 23 to 25 December, 5,816 files, 25.9 GB, one connection | P1 2026-12-25 (25,942,128,628 bytes) |
| Table 3.1, main set | `archive_cleaning/primary_clean_record.json`, whose totals cover both sets, less the tuning set's column |
| 1,418 out-of-support values, six eggs, seven days, 1,204 of them on 22 January 2007 | the same record, `years[].out_of_support` |
| Out-of-bound trials by year | the same record |
| A binomial rate of 1.5 × 10⁻¹⁰ | the exact binomial tail |
| About one trial in fifty thousand | 509,606 over the 2.58 × 10¹⁰ values of the record |

## 3.5 and 3.6: the integrity gate and the auxiliary data

| Statement | Source |
|---|---|
| Check 1: 500 values, 7.310 within 0.002, run 15 December 2026, passed; 498 + 2; 7.3119; χ² composite 7.3460; margin 0.0001 | PR §11 item 1; P1 2026-12-15 |
| Check 2: three reasons to leave an event out; 53 left out; 445 remain; 423 must be compared; runs after K | PR §11 item 2 |
| Check 2's date and result, and the two amendments that followed | P1 2026-12-26 (second entry); AM 2026-12-27 (both entries) |
| The reproduction follows GCP's procedure, GCP's out-of-bound rule included, and is not pre-registered as the project's own analysis | PR §1.3, §4.2, §11 item 2 |
| Freeze dates 9 December, 15 June and 12 December 2026; GPW version 4.11 for 2015 at 2.5 arc-minutes | PR §11, "Auxiliary-data integrity" and "Status at registration" |
| The second rater: a language model, its inputs, the sealing of its codes | `docs/auxiliary/event_category_model_rater.md`; AM 2026-12-05 (third entry) and 2026-12-07 (first entry) |
| κ = 0.358, then 0.516, below 0.6; the event-category test is exploratory | PR §11, "Status at registration"; ALT 2026-12-07 and 2026-12-10 |

## 3.7: what was fixed, and when

| Statement | Source |
|---|---|
| 314 entries at registration, the first dated 1 June 2026; ten from 18 to 23 December, three on 26 and 27 December, one on 29 December | the `## 20` headings of AM at `0ff8ad6b`, `a9ae39b4` and `2963a6cf`. The last three of the ten were committed after K (`c88065ad`), at `fdf30ffb` and `ccac3c0e`, on the same day |
| Four of the fourteen change the registered code | each entry's list of files |
| R, K, the two files K adds, the machine check, filing before the main set is read, the tie by imports | PR, Lock-in clause |
| Registration on 16 December 2026 at 08:56 UTC; first download at 09:27 UTC, tuning set only | `docs/freeze_provenance.md` §1, §4; P1 2026-12-16 |
| K's hash, date and update; the verdict files on Zenodo | PR header; AM 2026-12-23 (fourth entry) |
| After K: the clone through the scan, then check 2, then the analyses | PR, Lock-in clause (AM 2026-11-13, fourth entry; 2026-11-29, eighth entry) |
| Table 3.2 to 15 December | `docs/freeze_provenance.md` §2; P1 2026-11-10 (both entries), 2026-11-13, 2026-12-15 |
| Table 3.2 from 16 December | PR header; P1 and AM by date; the times of the updates from OSF's public API |
| First change: 200 placements, ten that cannot be drawn, found 17 December, redrawn up to a limit | AM 2026-12-18 (first entry); PR §6.8 item 2 and Lock-in clause |
| The control's failure on one arm, and its consequence | AM 2026-12-18 (second entry) |
| Second change: the battery's ladder | AM 2026-12-21 (both entries) |
| Third change: two days left out, and the work divided among processors | AM 2026-12-26 |
| Fourth change: going on with the failure disclosed | AM 2026-12-27 (second entry) |
| Blinding: structural, one exception, "an accident guard, not an adversarial sandbox" | PR §3.2 |
| Confirmatory and exploratory; the ledger | PR §12, §12.1 |

## 3.8: limits of the blinding claim

| Statement | Source |
|---|---|
| Out of reach to 22 May 2026, then unread; two searches not finished | `docs/freeze_provenance.md` §1, §2 |
| One real day in the repository, 21 August 1998, four eggs | `docs/freeze_provenance.md` §3 |
| GCP's results page read on 10 November 2026, a copy held from 13 November; not consulted for the decision on 2015 | P1 2026-11-10 (first entry) and 2026-11-13; PR §4.3 |
| GCP's descriptive pages describe some faults in numbers and mention no event | `docs/freeze_provenance.md` §3 |
| What OSF witnesses and what it does not | `docs/freeze_provenance.md` §4 |
| A script passed every main-set file through the registered parser before the amendment of 26 December | AM 2026-12-26, its status paragraph |
| Check 2's composite was known when the decision to go on was made | AM 2026-12-27 (second entry), its status paragraph |

## Not stated in a source

- "The one a critical reader should weigh most", of the fourth change (Section 3.7).
- "No reader can verify that the decision would have been the same had it come out otherwise" (Section 3.8).

## Not checked

- The size of the network and its families of hardware are the proposal's figures, taken from the literature. They were not measured from the archive.
