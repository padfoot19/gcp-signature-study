# Study-2 GDELT acquisition on NUS Atlas (HPC split)

Run the terminal full-span GDELT acquisition on the Atlas cluster instead of the
laptop, so the bandwidth-heavy fetch is off your home connection. The output L1
(~152 GiB) is copied home once at the end.

## Why it's split into two phases

Atlas **compute nodes have no outbound internet**; the **login node does**. The
coupled streaming pass (`gcpsig.study2.gdelt.streaming.run`) fetches *and* reduces
in one process, so it can only run where both internet and cores exist — the login
node. To use the 24 compute cores for the CPU-bound reduce we decouple:

| Phase | Module | Where | Why |
|-------|--------|-------|-----|
| **Stage** (fetch only) | `streaming.stage` | login node | only node with internet |
| **Reduce** (no network) | `streaming.reduce_staged` | `parallel` compute node | 24 cores, deletes raw as it goes |

The reduce runs `parse_slice` + `build_l1_table` on the *same raw bytes* the coupled
pass would have, so its L1 is **byte-identical** (proven by
`tests/study2/gdelt/streaming/test_split_matches_coupled.py`). This is therefore a
build-record deviation, not a protocol change — see
`docs/study2_acquisition_diagnostics.md`.

## Disk math (why it fits in the 500 GiB `/hpctmp`)

Raw full-span ≈ 1.26 TB > 500 GiB, so it can never all land at once. The driver
goes chunk-by-chunk and the reduce **deletes each raw file once its slice is
recorded terminal**, so peak `/hpctmp` ≈ *(one raw chunk)* + *(accumulating L1, →
~152 GiB)*. At the default `CHUNK_DAYS=90` a chunk's raw is ~80–270 GiB (observed
~0.8 GiB/day in 2015, up to ~3 GiB/day in heavy years), so peak stays under ~420 GiB
even late in the run. `run_acquisition.sh` also aborts if `/hpctmp` use exceeds
`DISK_LIMIT_GIB` (default 450) before staging a chunk. **Don't raise `CHUNK_DAYS`
much** without checking per-day volume — a year-long chunk can overflow the quota.

## One-time setup (on the login node — it has internet)

```bash
ssh e1353371@atlas8                       # or @atlas9 (alternate login node)

git clone git@github.com:padfoot19/gcp-signature-reanalysis.git $HOME/gcp-signature-reanalysis
cd $HOME/gcp-signature-reanalysis            # already on main — has everything

# uv manages its own Python 3.11 + all deps (needs internet → login node only)
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env                  # adds uv to PATH
uv sync                                       # creates .venv on shared $HOME

# sanity (offline-safe): the two CLIs import and parse args
uv run python -m gcpsig.study2.gdelt.streaming.stage --help
uv run python -m gcpsig.study2.gdelt.streaming.reduce_staged --help
```

Then edit `scripts/hpc/reduce_chunk.pbs`: set `#PBS -P <YOUR_PROJECT_CODE>` (the
probe used `gcp_gdelt_probe`); tune `mem` / `walltime` only if a chunk needs it.

### If `uv sync` fails building `pyarrow`/`libcst` from source (old glibc)

On older cluster nodes (e.g. CentOS/RHEL 7, glibc 2.17) modern `pyarrow` has no
compatible manylinux **wheel**, so pip/uv fall back to compiling from source —
which needs Rust/C toolchains the login node lacks. Use **conda** instead (its
`pyarrow`/`pandas` are prebuilt binaries independent of the system glibc). Only the
acquisition deps are needed — the Study-1 analysis libs (`iisignature`, `sklearn`,
…) never run here:

```bash
module load miniconda/4.12      # or anaconda3
conda create -y -p ~/gcpsig-env -c conda-forge python=3.11 pyarrow pandas
~/gcpsig-env/bin/pip install requests click
~/gcpsig-env/bin/pip install -e ~/gcp-signature-reanalysis --no-deps
~/gcpsig-env/bin/python -m gcpsig.study2.gdelt.streaming.stage --help   # sanity
```

Then point the driver at it (the scripts run `$VENV/bin/python` directly, so a conda
prefix works as `VENV`):

```bash
export VENV=~/gcpsig-env
bash scripts/hpc/run_acquisition.sh           # (with SPAN_*/CHUNK_DAYS for a smoke)
```

## Run the campaign (inside `screen`, so it survives disconnects)

```bash
screen -S gdelt
bash scripts/hpc/run_acquisition.sh
# Ctrl-A then D to detach;  `screen -r gdelt` to reattach
```

The driver loops chunks: **stage** here, then `qsub -W block=true` the **reduce**
(blocks until that compute job finishes), then the next chunk. It is fully
**resumable** — both phases skip already-terminal slices, so if it dies just re-run
the same command; completed chunks fly past in seconds.

Watch progress:

```bash
# staging / reduce heartbeats
tail -f /hpctmp/$USER/study2_staging/_logs/stage_*.log
tail -f /hpctmp/$USER/study2_l1/_logs/reduce_*.log
# read-only tallies, no work
uv run python -m gcpsig.study2.gdelt.streaming.stage --report \
  --staging-root /hpctmp/$USER/study2_staging
uv run python -m gcpsig.study2.gdelt.streaming.reduce_staged --report \
  --output-root /hpctmp/$USER/study2_l1 --staging-root /hpctmp/$USER/study2_staging
```

## Bring the result home (run from your laptop)

```bash
rsync -avP e1353371@atlas8:/hpctmp/e1353371/study2_l1/ ./study2_l1/
```

`rsync -P` is resumable, so a dropped transfer just picks up where it left off.
**Mind the 60-day `/hpctmp` purge** — copy the L1 home within that window.

## Tunables (env vars for `run_acquisition.sh`)

| Var | Default | Meaning |
|-----|---------|---------|
| `CHUNK_DAYS` | 90 | span chunk size; smaller = less peak disk, more reduce jobs. Raising it risks overflowing the quota in heavy years |
| `STAGE_WORKERS` | 12 | login-node fetch concurrency (throughput plateaus ~16) |
| `REDUCE_WORKERS` | 24 | compute reduce processes (match `ncpus` in the PBS file). Lower it (e.g. 8) if 24-core slots are scarce in the queue |
| `DISK_LIMIT_GIB` | 450 | abort before staging if `/hpctmp` use exceeds this |
| `SPAN_START` / `SPAN_END` | full span | restrict for a test run |
| `STAGING_ROOT` / `OUTPUT_ROOT` | under `/hpctmp/$USER` | scratch locations |

A small smoke run first is wise, e.g.:

```bash
SPAN_START=2015-02-19 SPAN_END=2015-02-20 CHUNK_DAYS=1 bash scripts/hpc/run_acquisition.sh
```
