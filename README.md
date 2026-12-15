# GCP Signature Reanalysis: Study 1

A pre-registered reanalysis of the Global Consciousness Project (GCP) data archive, 1998 to 2015. It
uses truncated path signatures, a signature-MMD two-sample test and an unsupervised anomaly scan.

## Status

- The protocol is written and is still a draft: it has not been submitted to OSF. The header of
  `docs/pre_registration.md` says when that changes.
- The analysis code is built and tested on synthetic data.
- There are no results yet. Apart from one 1998 day kept as a test fixture, no GCP daily file has been
  downloaded.

## Where to look

| File or folder | What it holds |
|---|---|
| `docs/pre_registration.md` | The analysis protocol, which is binding |
| `docs/amendments.md` | Every change to the protocol, with its date and reason |
| `docs/proposal_v2.pdf` | The research proposal |
| `docs/freeze_provenance.md` | What was fixed before the outcome data could be seen, and the limits of that record |
| `docs/commitment_registry.yaml` | Each commitment of the protocol and the code that carries it out |
| `docs/commit_map.tsv` | The hash each commit had before 2026-12-15 (see History) |
| `src/gcpsig/` | The analysis code |
| `scripts/hpc/` | The cluster jobs, and the record of past runs |
| `tests/` | The test suite |

## Running the tests

Python 3.11 or later, and [uv](https://docs.astral.sh/uv/):

```bash
uv sync --locked --extra dev
uv run pytest -m "not network"
```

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
