# Fact sheet: Appendices A to D

Appendix E is in the sheet of Chapter 6, and Appendix F in the sheet of Chapter 5.

Sources read at `04081ecf` (18 December 2026), and at `a9ae39b4` for everything later. The short names are explained in `README.md`.

## Appendix A, Amendments Before and After Registration

| Statement | Source |
|---|---|
| The fields of an entry, and which of them tests check | PR §13; PR, Lock-in clause; `tests/audit/test_amendment_cascade.py`, `tests/audit/test_measurement_cascade.py` |
| 314 entries at registration, ten more from 18 to 23 December, three more on 26 and 27 December, one on 29 December; the first dated 1 June 2026 | the `## 20` headings of AM at `0ff8ad6b`, `a9ae39b4` and `2963a6cf` |
| Three of the ten were entered within two hours after K, before any main-set file was requested | `git log`: K (`c88065ad`) at 11:23 UTC on 23 December, `fdf30ffb` at 11:43 and `ccac3c0e` at 13:17; the status paragraph of each entry |
| Table A.1, entries by month | the same headings, by date |
| All 314 were made before any daily file was downloaded, apart from the day of 1998 | `docs/freeze_provenance.md`; the sheet of Chapter 3 |
| Table A.2, each row | the heading of the AM entry of that date |
| Section A.4, each entry | AM 2026-12-18 (both entries), 2026-12-19, 2026-12-21 (both), 2026-12-22, 2026-12-23 (all four), 2026-12-26, 2026-12-27 (both), 2026-12-29 |
| What a failed control demotes | PR §10 |

**Classified by the thesis.** No field of the log says which study an entry concerns. Thirty-seven entries are counted as concerning only the second study, by their heading and their "Sections affected" field. By date they are 06-23; 08-07 (all four); 08-09; 08-22; 09-04; 09-11; 09-12; 09-13; 09-21 (all three); 09-23; 10-08 (tenth, eleventh); 10-09 (all three); 10-11 (both); 10-14 (all three); 10-17; 10-18 (both); 10-20; 11-11 (first); and 11-29 (first to fifth, eleventh, twelfth). An entry of this study that also changes the second study's proposal is counted under this study.

**Selected by the thesis.** The rows of Table A.2 are a selection, by the criterion the appendix states.

**The thesis's own judgement.** The two reasons given for the large number of entries; and that the failed control shows neither that the network test is badly calibrated nor that it is sound.

## Appendix B, The Exploratory Ledger

| Statement | Source |
|---|---|
| The rules of the ledger, and what is not an entry | PR §12.1 |
| The eleven entries and their four groups | PR §12, §12.1; `src/gcpsig/supervised/ledger.py`, `LEDGER_ITEMS` |
| Which entry carries a p-value | PR §12.1 (AM 2026-11-28, sixth entry) |
| Entries 5 and 7 were not run, and why | `src/gcpsig/supervised/supplementaries_run.py`, `NOT_RUN`; the ledger of `records/study1_main_set_outcome.json` |
| Entries 10 and 11 were not implemented | `src/gcpsig/supervised/ledger.py` (no producer); `docs/commitment_registry.yaml` |
| The coding of an event's origin is exploratory and not locked | PR §6.9.8, §11 |
| Entries added by demotion | AM 2026-12-18 (second entry), 2026-12-19, 2026-12-23 (second and third entries); `records/lock_in_demotions.json`; PR §10, §11 |
| Table B.2, and the count of fifteen | `records/study1_main_set_outcome.json`, `ledger`; `records/supplementaries_record.json` |

## Appendix C, Statement on the Use of AI Tools

| Statement | Source |
|---|---|
| The code, its tests and its scripts were written with Claude through Claude Code, and the protocol, the amendments and the thesis were drafted with it | this repository's commit history; the log of AI use kept with the thesis |
| The decisions are recorded entry by entry | AM, the field that says who decided |
| The second rater of the event categories was a language model | `docs/auxiliary/event_category_model_rater.md` |

## Appendix D, Reproducibility

| Statement | Source |
|---|---|
| DOI and date of registration; the updates | PR header |
| The repository and its licence | PR §11; `LICENSE` |
| Table D.1: hashes and times | `git log`, in UTC; PR header |
| The verdict files and their manifest | PR, Lock-in clause; `configs/calibration_lock_record.yaml`; the Zenodo record |
| The figshare record and its versions | the record itself; the resources that the registration lists on OSF |
| Table D.2: the registry snapshot | `src/gcpsig/acquisition/phase1_run.py`, `REGISTRY_SNAPSHOT_SHA256`; `configs/event_window_overrides.json` |
| Table D.2: the results-table snapshot | `configs/published_results_correspondence.json` |
| Table D.2: the error list | PR §4.2, Appendix A; `configs/rotten_eggs_source.txt` |
| Table D.2: the auxiliary files | `configs/auxiliary_manifest.yaml`; PR §11 |
| Python 3.11 or 3.12; Table D.3 | `pyproject.toml`; `uv.lock` |
| The numerical probe | `scripts/hpc/README.md`; `scripts/hpc/calibration/numeric_probe.py` |
| The controls and the main analysis ran on processors of two clusters | P4 2026-12-15; P6 and ALT, the entries of 16 to 23 December; `docs/main_set_results.md` |
| 41 jobs, about 3,700 core-hours reserved | the cluster's own job records, which are not public |
| The seed and its two exceptions | `src/gcpsig/config.py`; PR §11 |
| The order of the steps | PR, Lock-in clause; the sheet of Chapter 3 |
| No single command regenerates the study, although PR §11 commits to one | the repository has none |
| About 107,000 lines, 288 test files, about 8,400 test functions | counted at `a9ae39b4`: 107,103 lines under `src/gcpsig/`, 288 files `test_*.py`, 8,391 functions `test_*`. At registration they were 103,151, 274 and 8,217 |
| The registry of commitments; the test of the blinding | `docs/commitment_registry.yaml`; PR §3.2 |

## Not found

- **A run of the numerical probe in the environments that the lock-in and the main analysis used.** The only recorded run is of 22 August 2026, in an earlier environment. The appendix recommends the probe to a reader, and does not say that it was run there.
