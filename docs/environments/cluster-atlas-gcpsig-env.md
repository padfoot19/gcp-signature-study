# Cluster execution environment — NUS Atlas, `~/gcpsig-env`

**Recorded 2026-08-03. This is the environment that produced the full-span Study 2 L2**
(`/hpctmp/e1353371/study2_l1/l2.parquet`, md5 `aecf5fcda7beba6451054f71147b2235`; job 976332,
see `docs/study2_l2_diagnostics.md` 2026-08-02), and the one job 976672 will use for the
Translation B `NoveltyInputs` collapse.

Python 3.11.15.

```
certifi==2026.6.17
charset-normalizer==3.4.7
click==8.4.1
gcpsig==0.1.0
idna==3.18
numpy==2.4.6
packaging==26.2
pandas==3.0.3
pip==26.1.2
pyarrow==24.0.0
python-dateutil==2.9.0.post0
PyYAML==6.0.3
requests==2.34.2
scipy==1.17.1
setuptools==82.0.1
six==1.17.0
urllib3==2.7.0
wheel==0.47.0
```

## Why this is recorded rather than rebuilt

Overwriting this venv would destroy the provenance of a result that cost ~66 h of cluster
compute and cannot casually be recomputed. `CLAUDE.md`'s reproducibility claim is
re-derivability *in the same environment*; that requires knowing what the environment **was**,
which is a stronger requirement than making it tidy.

## It is functionally complete, and that took checking

`pyproject.toml` declares 15 runtime dependencies; this venv has 7 of them. That looks like a
deficiency and is not one: **no module under `src/gcpsig/study2/` imports any of the eight
absent packages.** Checked by grep over the import surface on 2026-08-03.

- `rasterio`, `matplotlib`, `seaborn`, `tqdm`, `rich` are imported **nowhere in `src/`** at
  all. That is an accuracy problem in `pyproject.toml`, not a gap here.
- `iisignature`, `beautifulsoup4`, `scikit-learn` are imported, but only by Study 1 and
  acquisition paths that the cluster does not run.

`PyYAML` was installed here on 2026-08-03 (it is declared, and `gcpsig.audit.__init__` imports
`commitments`, which needs it). That is the only package added after the L2 was produced, and
it is import-only — it does not participate in any numeric path.

## The drift that actually matters

Every byte-identity claim in `docs/optimization_ledger.md` was verified in the **development**
environment; the results were computed **here**. As of 2026-08-03 those differ:

| package | development | cluster | |
|---|---|---|---|
| python | 3.11.15 | 3.11.15 | ✓ |
| numpy | 2.4.4 | **2.4.6** | ✗ |
| scipy | 1.17.1 | 1.17.1 | ✓ |
| pyarrow | 24.0.0 | 24.0.0 | ✓ |
| pandas | 3.0.2 | **3.0.3** | ✗ |

Both are patch-level, and patch releases are not supposed to change sort stability,
`searchsorted` semantics, or floating-point behaviour — the properties the ledger's
equivalence arguments rest on. But "not supposed to" is not a verification, and it is exactly
the kind of assumption this project has been bitten by twice.

**Action taken 2026-08-03, and the drift is now measured rather than assumed.** The
development environment was aligned to numpy 2.4.6 / pandas 3.0.3, and the question "does the
patch bump move our numbers?" was answered by running the `gkg_breadth` arms — all three, at
two baseline windows — under **both** versions and comparing SHA-256 of the salience buffers:

| | numpy 2.4.4 | numpy 2.4.6 |
|---|---|---|
| w1 `max_share` | `98e301cd…` | `98e301cd…` |
| w1 `top_decile_surge_sum` | `77814d30…` | `77814d30…` |
| w1 `total_surge_sum` | `d111adb6…` | `d111adb6…` |
| w2 `max_share` | `e360aff4…` | `e360aff4…` |
| w2 `top_decile_surge_sum` | `8b5cd07a…` | `8b5cd07a…` |
| w2 `total_surge_sum` | `15e3e789…` | `15e3e789…` |

**6/6 identical.** The sort, `searchsorted`, order-statistic and summation paths the ledger's
equivalence arguments rest on are unchanged across the bump, on the fixture that exercises the
perennial-baseline path. This does not prove version-independence in general — it answers the
specific drift that existed, on the code that matters. Verification suites: 210 passed under
the aligned versions.

Development and cluster now agree on python, numpy, scipy, pyarrow and pandas.

## Keeping this current

Re-record when the cluster environment changes, and **before** any run whose output is
reported. Recording after the fact is what this file exists to stop.
