# Fact sheets of the thesis

These sheets say where the numbers of the thesis come from, and its statements about this project. The thesis is the author's MSc thesis on the reanalysis whose code and protocol are in this repository. There is one sheet for each chapter, one for Appendices A to D, and one for the references. Appendix E (the full tables of the results) is in the sheet of Chapter 6, and Appendix F (the validation in full) in the sheet of Chapter 5.

| Sheet | Covers |
|---|---|
| `ch1_introduction.md` | Chapter 1 |
| `ch2_background.md` | Chapter 2 |
| `ch3_data_design.md` | Chapter 3 |
| `ch4_methods.md` | Chapter 4 |
| `ch5_validation.md` | Chapter 5 and Appendix F |
| `ch6_results.md` | Chapter 6 and Appendix E |
| `posthoc_years_plan.md`, `posthoc_years_result.md` | the plan and the result of the analysis without the years 2008 to 2011 (Appendix E.5) |
| `ch7_discussion.md` | Chapter 7 and the Summary |
| `appendices.md` | Appendices A to D |
| `references.md` | the bibliography, and Chapter 2's statements checked against their sources |

Each sheet has a table of statements with their sources. After it comes what the thesis derived itself or judged, which no source states, and what was not checked.

## How a source is named

| Short name | Document |
|---|---|
| PR | `docs/pre_registration.md` |
| AM | `docs/amendments.md`, by the date of the entry |
| proposal | `docs/proposal_v2.tex` |
| P1, P3, P4, P6 | `docs/phase1_diagnostics.md`, `docs/phase3_diagnostics.md`, `docs/phase4_diagnostics.md`, `docs/phase6_diagnostics.md`, by the date of the entry |
| ALT | `docs/alternatives_diagnostics.md`, by the date of the entry |

Other paths are relative to this repository. Each sheet names the commit at which its sources were read. Between the registration commit R (`0ff8ad6b`) and the commit that analysed the main set (`a9ae39b4`) the pre-registration changed in its header, its Lock-in clause, §4.1, §6.8, §6.8.6, §7.4, §7.8, §8, §9.4, §11 and Appendix A. Each change is an entry of AM. All its other sections are the same at every commit named here.

## Files that are not in this repository

| Named here as | Where it is |
|---|---|
| `records/...`, `check2/...`, `archive_cleaning/...`, `posthoc/...` | `main_run_records.zip`, in the figshare record https://doi.org/10.6084/m9.figshare.35495002 |
| `posthoc_2026-12-29/...` | `posthoc_2026-12-29.zip`, in the same record, from its fourth version on |
| `event_set.json` and the other verdict files | the Zenodo record https://doi.org/10.5281/zenodo.25566880 |

Whatever is under `posthoc/` or `posthoc_2026-12-29/`, or in the two `posthoc_years` files, was computed after the results of the main set had been read. It is not registered, and it is not evidence for or against the hypothesis.

## Two words used throughout

- **Out-of-bound trial:** a trial whose sum is 55 or less, or 145 or more, where 100 is expected. The registered analysis keeps them.
- **p′:** the p-value of the same test with the out-of-bound trials left out.

## Read this with every result

The check that this study's pipeline reproduces the project's published figures failed on 26 December 2026. Over the same 445 events its composite Z is 6.932 and that of the published values is 7.126, with a limit of 0.05. The cause is not known. `docs/main_set_results.md` gives the results with all that the pre-registration (§11) requires to be said beside them.
