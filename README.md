# GCP Signature Reanalysis: Study 1

A pre-registered reanalysis of the Global Consciousness Project (GCP) data archive, 1998 to 2015. It
asks whether GCP's network of random number generators behaves differently during GCP's registered
events than at other times. It uses truncated path signatures, a kernel two-sample test (MMD) and a
scan of the archive that never sees the events.

## Status

The registered analysis has been run. The protocol was registered on OSF on 2026-12-16. The main set,
2000 to 2015, was analysed on 2026-12-27 and 2026-12-28, and the results were first read on 2026-12-28.

## Result

**The outcome is a mixed pattern. It neither confirms nor refutes GCP's claim.**

**Read this beside every result.** The check that this code reproduces GCP's published result
**failed** on 2026-12-26.

- Over the same 445 events its composite Z is 6.932 and that of GCP's published values is 7.126, with a
  limit of 0.05. Of the difference of -0.194, the years 1998-1999 make -0.150, 2000-2005 +0.146,
  2006-2009 -0.027 and 2010-2015 -0.162.
- Three tests to explain the failure were written after it. The first was met and the other two were
  not. No fault was found in this code, and the cause is not known.
- The decision to go on with the failure disclosed was made after those two tests had failed as well,
  and before any result below existed.
- The results are of the archive as GCP served it in December 2026.

| Test | p, as registered | p, without out-of-bound trials | Registered reading |
|---|---|---|---|
| Test A, the primary test: event windows against matched windows | 0.773 | 0.0092 | clean null |
| Test B, by signature level | 0.201 | 0.0093 | clean null |
| Test C, a classifier | 0.067 | 0.120 | indeterminate |
| Tests A to C combined | | | suggestive null |
| The scan that never sees the events (limit 0.01) | 0.0048 | 0.0024 | enriched: unusual periods fall on events more often than chance gives |
| Correlations between generators, exploratory | 0.0004 | 0.0004 | rejects |

- **Out-of-bound trials** are trial sums of 55 or less, or 145 or more, where 100 is expected. A working
  device practically never gives one, so nearly all of them are faults. The protocol fixed in advance
  that the main analysis keeps them and that a side analysis leaves them out. **The side analysis decides
  nothing.** By the protocol, its values for Tests A and B are not rejections and not evidence for the
  hypothesis. The registered readings are those of the first column of p-values.
- **The scan.** The protocol reads its result, beside a null in Test A, as structure of the archive that
  Test A's matching removes. It is also consistent with GCP's hypothesis and, equally, with an effect
  of the experimenters' own choices. This design cannot tell those two apart.
- **The correlation test** is exploratory because it failed one of its two control runs before the main
  set was read (p = 0.0201, against a limit of 0.025).

`docs/main_set_results.md` has the full results. It keeps the analyses made after the results were known
apart from the registered ones.

## Public records

| Record | What it holds |
|---|---|
| [OSF, 10.17605/OSF.IO/Z8UCJ](https://doi.org/10.17605/OSF.IO/Z8UCJ) | The registration and its eight updates |
| [Zenodo, 10.5281/zenodo.25566880](https://doi.org/10.5281/zenodo.25566880) | The verdict files of the controls and calibrations |
| [figshare, 10.6084/m9.figshare.35495002](https://doi.org/10.6084/m9.figshare.35495002) | What changed between the registration commits, the records of the main analysis (version 3), and p-values computed after the results were known, which are not registered (version 4) |

The main analysis ran at commit `a9ae39b4f14fe8b8199fe95513db65f563dfd623`. The header of
`docs/pre_registration.md` lists every registration and calibration commit.

## Where to look

| File or folder | What it holds |
|---|---|
| `docs/pre_registration.md` | The analysis protocol, which is binding |
| `docs/amendments.md` | Every change to the protocol, with its date and reason |
| `docs/main_set_results.md` | The results |
| `docs/proposal_v2.pdf` | The research proposal |
| `docs/thesis_fact_sheets/` | Where each number and statement of the author's MSc thesis on this study comes from |
| `docs/freeze_provenance.md` | What was fixed before the outcome data could be seen, and the limits of that record |
| `docs/commitment_registry.yaml` | Each commitment of the protocol and the code that carries it out |
| `docs/commit_map.tsv` | The hash each commit had before 2026-12-15 (see History) |
| `configs/registered.yaml` | The registered parameters, which the code reads when it runs |
| `src/gcpsig/` | The analysis code |
| `scripts/` | The programs that run each step; `scripts/hpc/` has their cluster jobs |
| `tests/` | The test suite |

## Installing and testing

Python 3.11 or 3.12 on Linux, and [uv](https://docs.astral.sh/uv/):

```bash
uv sync --locked --extra dev
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uv run pytest -m "not network"
```

Set one thread, as the second line does and as the main run did: with several, sums differ in about the
15th digit, and four tests that compare every digit can fail. The full suite is large, and it leaves about
30 GB of temporary files unless `-o tmp_path_retention_policy=failed` is added. To try one part, name a folder, for example `uv run pytest tests/paths`.

## Checking the result

- **Without the archive.** The final report can be composed again from the records in version 3 of the
  figshare record. Its `README.md` gives the command.
- **From the archive.** Fetch GCP's daily files from [global-mind.org](https://global-mind.org), then run
  the steps in order: reproduction check, era check, Tests A to D, scan, correlation test, battery of
  other explanations, supplementary analyses, final report. The cluster jobs in `scripts/hpc/` show how
  each was run. This took about 3,700 reserved core-hours.
- **What is missing.** The protocol (§11) promised a single command that regenerates everything. It was
  not written.

The GCP archive is not included. One of its daily files is kept as a test fixture;
`docs/freeze_provenance.md` §3 says why.

## History

Study 1 was developed in a private repository together with a second, exploratory study. On 2026-12-15
the second study's files were removed from every commit and Study 1 became this repository. The
commits kept their dates and messages, but their hashes changed. Commit hashes in documents written
before that day are the old ones, and `docs/commit_map.tsv` gives the commit each one names here.
Some shared documents still mention the second study.

## Licence

MIT, in `LICENSE`. It covers this project's own work. The papers in `docs/papers/` and the GCP data
file in `tests/fixtures/` belong to their authors.
