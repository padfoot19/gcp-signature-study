# Study-2 GDELT acquisition on NUS Atlas (HPC split)

Run the terminal full-span GDELT acquisition on the Atlas cluster instead of the
laptop, so the bandwidth-heavy fetch is off your home connection. The output L1
(~221 GiB measured; see `streaming/run.py`'s `MEASURED_TOTAL_GIB`) is copied home once at the end.

## Why it's split into two phases

Atlas **compute nodes have no outbound internet**; the **login node does**. The
coupled streaming pass (`gcpsig.study2.gdelt.streaming.run`) fetches *and* reduces
in one process, so it can only run where both internet and cores exist — the login
node. To use the compute node's 12 cores for the CPU-bound reduce we decouple:

| Phase | Module | Where | Why |
|-------|--------|-------|-----|
| **Stage** (fetch only) | `streaming.stage` | login node | only node with internet |
| **Reduce** (no network) | `streaming.reduce_staged` | `parallel` compute node | 12 cores (`ncpus=12`, the `parallel` queue's floor and one full par12 node), deletes raw as it goes |

The reduce runs `parse_slice` + `build_l1_table` on the *same raw bytes* the coupled
pass would have, so its L1 is **byte-identical** (proven by
`tests/study2/gdelt/streaming/test_split_matches_coupled.py`). This is therefore a
build-record deviation, not a protocol change — see
`docs/study2_acquisition_diagnostics.md`.

## Disk math (why it fits in the 500 GiB `/hpctmp`)

Raw full-span ≈ **2.6 TiB compressed** (the bulk-pull dry run; `gcp3_exploratory_design_notes.md`
§17 and `study2_acquisition_diagnostics.md`) > 500 GiB, so it can never all land at once. The driver
goes chunk-by-chunk and the reduce **deletes each raw file once its slice is
recorded terminal**, so peak `/hpctmp` ≈ *(one raw chunk)* + *(accumulating L1, →
~221 GiB measured)*. At the default `CHUNK_DAYS=90` a chunk's raw measured **36–102 GiB**
(median 54; ≈0.45–1.06 GiB/day by year, the heaviest in 2016, and no single day above
1.51 GiB), so peak stays under ~330 GiB even late in the run. `run_acquisition.sh` also aborts if `/hpctmp` use exceeds
`DISK_LIMIT_GIB` (default 450) before staging a chunk, or if what is in use plus the raw the
chunk will stage, as the feed's master list declares it, would reach it (re-fetch review I2,
2026-10-14). **Don't raise `CHUNK_DAYS` much** without checking per-day volume — a year-long chunk
can overflow the quota, and the guard then stops the campaign at that chunk.

*(Corrected 2026-09-10, findings C4 and C8. This said the reduce uses "24 cores" — no script
has ever requested 24: `reduce_chunk.pbs` is `select=1:ncpus=12:mem=36gb` and
`run_acquisition.sh` defaults `REDUCE_NCPUS=12`. And it said "Raw full-span ≈ 1.26 TB", where
the cited dry run puts it at ~2.6 TiB compressed / ~3.2 TiB parquet — 2.1x — while this
paragraph's own observed rates, 0.8 GiB/day in 2015 to ~3 GiB/day in heavy years over the
frozen 4,061-day span, imply 3.2–11.9 TiB, 2.5–9.4x. The conclusion is unaffected: it is over
500 GiB either way, so the driver chunks. But the headroom arithmetic here is what an operator
sizes a future `CHUNK_DAYS` from, and one of its inputs was low by at least 2x. The per-chunk
80–270 GiB observation is consistent with the dry run and is the figure to trust.)*

*(Corrected again 2026-09-24, claims lens C5: the "80–270 GiB" per chunk, "~3 GiB/day" and
"consistent with the dry run" above were not measurements, and they were wrong. The committed
manifest's fetched bytes — `n_bytes`, the downloaded zip's length — total 2,702 GiB over 46
chunks from the span start: full 90-day chunks 35.7–101.6 GiB, median 54.4; by year 0.45–1.06
GiB/day; the heaviest day 1.51 GiB (2016-05-04), none of 4,061 at 2 GiB. A floor of 80 GiB per
chunk would have needed ≥ 3.6 TiB, where the dry run's 2.64 TiB matches the manifest to 0.02%.
The error was conservative for disk, but it is what the re-fetch's `CHUNK_DAYS` is sized from.)*

## One-time setup (on the login node — it has internet)

```bash
ssh e1353371@atlas8                       # or @atlas9 (alternate login node)

git clone git@github.com:padfoot19/gcp-signature-reanalysis.git $HOME/gcp-signature-reanalysis
cd $HOME/gcp-signature-reanalysis            # already on main — has everything

# uv manages its own Python 3.11 + all deps (needs internet → login node only)
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env                  # adds uv to PATH
uv sync --locked                              # creates .venv on shared $HOME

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
`pyarrow`/`pandas` are prebuilt binaries independent of the system glibc). For the
*acquisition* work only the data-layer deps are needed:

> **This is no longer the only environment on the cluster.** Study 1's §9
> calibration now runs here too (`scripts/hpc/calibration/`), and it *does* need
> `iisignature` and `sklearn`. It uses a second, separate prefix — see
> "Study-1 analysis environment" below. Do not add those packages to
> `~/gcpsig-env`: it is the acquisition environment, its exact contents are
> recorded in `docs/environments/cluster-atlas-gcpsig-env.md`, and widening it
> would invalidate that record for the runs that already used it.

```bash
module load miniconda/4.12      # or anaconda3
# Versions are pinned to match uv.lock and the recorded cluster environment
# (docs/environments/cluster-atlas-gcpsig-env.md). Do NOT drop the pins: this path
# bypasses uv.lock entirely, so an unpinned `conda create` resolves whatever
# conda-forge serves that day. That is how the cluster came to run numpy 2.4.6 /
# pandas 3.0.3 while the lock still said 2.4.4 / 3.0.2 — a divergence no gate in
# this repository could have detected, in the environment that computes every
# reported result. If a pin cannot be satisfied here, re-record the environment
# file rather than silently taking what conda offers.
conda create -y -p ~/gcpsig-env -c conda-forge \
    python=3.11 numpy=2.4.6 pandas=3.0.3 pyarrow=24.0.0
~/gcpsig-env/bin/pip install requests click
~/gcpsig-env/bin/pip install -e ~/gcp-signature-reanalysis --no-deps
~/gcpsig-env/bin/python -m gcpsig.study2.gdelt.streaming.stage --help   # sanity

# Confirm the pins actually took (conda will happily solve around a conflict):
~/gcpsig-env/bin/python -c \
  "import numpy,pandas,pyarrow;print(numpy.__version__,pandas.__version__,pyarrow.__version__)"
# expect: 2.4.6 3.0.3 24.0.0
```

Then point the driver at it (the scripts run `$VENV/bin/python` directly, so a conda
prefix works as `VENV`):

```bash
export VENV=~/gcpsig-env
bash scripts/hpc/run_acquisition.sh           # (with SPAN_*/CHUNK_DAYS for a smoke)
```

### Study-1 analysis environment (`~/gcpsig-mm`) — for the §9 calibration

The §9 calibration needs the full analysis stack, not just the data layer, and
`scikit-learn` hits the same wall as `pyarrow`: no wheel for glibc 2.17, and its
source build wants Cython, meson-python and C++17 that gcc 4.8.5 cannot supply.
There is no partial-run escape either — `event_set_calibration.py:135` imports
Test C at module load, so *every* stage needs `sklearn`, not only `testc-floor`.

Two traps here, both hit on 2026-08-22:

- **The `anaconda3` module is conda 4.3.34 on Python 3.6.1 (2017).** It will not
  resolve a modern environment. `miniconda/4.12` is the newest module and is what
  the acquisition block above uses; for the analysis stack, **micromamba** is
  simpler — a static binary, so the glibc floor does not apply to the installer
  itself.
- **Pin the BLAS.** conda-forge will otherwise serve MKL where the PyPI wheels use
  OpenBLAS, and a different backend can move floating-point results in the last
  bits — enough to shift a permutation p-value across a threshold.

```bash
# micromamba: one static binary, no glibc constraint
curl -sSL https://micro.mamba.pm/api/micromamba/linux-64/latest -o /tmp/mm.tar.bz2
tar -xjf /tmp/mm.tar.bz2 -C /tmp bin/micromamba
mkdir -p ~/.local/bin && cp /tmp/bin/micromamba ~/.local/bin/ && chmod +x ~/.local/bin/micromamba

# Versions pinned to uv.lock. As with the acquisition env: do NOT drop the pins.
export MAMBA_ROOT_PREFIX=$HOME/micromamba
~/.local/bin/micromamba create -y -p ~/gcpsig-mm -c conda-forge \
    python=3.11 numpy=2.4.6 scipy=1.17.1 pandas=3.0.3 pyarrow=24.0.0 \
    scikit-learn=1.8.0 "libblas=*=*openblas" pytest setuptools pip

# iisignature is not on conda-forge; the conda-forge toolchain builds it fine.
~/gcpsig-mm/bin/pip install "iisignature==0.24"
~/gcpsig-mm/bin/pip install --no-deps -e ~/gcp-signature-reanalysis
```

**Then verify it computes the same numbers — do not skip this.** Matching version
strings is not the same claim as matching results, and §9 outputs feed locked
values. `numeric_probe.py` walks the calibration's real numeric path (§5.1
sub-path signature → linear and RBF MMD² → permutation null at `RNG_SEED`) and
compares arrays by SHA-256 of their bytes, so agreement is bitwise:

```bash
# run in BOTH environments and diff the output line for line
~/gcpsig-mm/bin/python scripts/hpc/calibration/numeric_probe.py
```

The 2026-08-22 result was identical on all six quantities against the development
machine — recorded, with what it does and does not establish, in
`docs/phase6_diagnostics.md`. The BLAS *label* differs between the two
(`scipy-openblas` vs `blas`); the numbers do not.

Submit with (`PBS` names the job; **the §9 lock-in job is owed**, and the wrapper refuses
`study1_calibration.pbs`, the record of job 989811, whose counts are under today's floors and
which writes no verdicts — review, chunk 4, S2):

```bash
PBS=<lock-in job> CAL_VENV=$HOME/gcpsig-mm DRY_RUN=1 ./scripts/hpc/calibration/run_calibration.sh  # checks only
PBS=<lock-in job> CAL_VENV=$HOME/gcpsig-mm ./scripts/hpc/calibration/run_calibration.sh            # submit
```

`CAL_VENV`, not `VENV`: the login profile exports `VENV=$HOME/gcpsig-env` for the
acquisition work, and `qsub -v` is applied *before* the job shell sources
`~/.bashrc`, so a variable named `VENV` is silently overwritten inside the job.
That collision already cost one campaign — see the note in
`scripts/hpc/mutation/mutation_slice.pbs`.

## Run the campaign (inside `screen`, so it survives disconnects)

> **For the re-fetch the owner decided on 2026-09-23, this section is not the whole route.**
> `run_acquisition.sh` writes the L1 only: its reduce submissions pass no `EMIT_*`, and
> `reduce_chunk.pbs` defaults to `EMIT_L1=1 EMIT_THEMES=0 EMIT_BUNDLES=0`. The decision rebuilds
> the theme and bundle folds too, from the same fetch (`s2-acq-08`). The single pass that does
> that is `run_themefold.sh` with `SPLIT_DATE` set to the span start: Part A is then an empty
> span and Part B runs the whole span with `EMIT_L1=1 EMIT_THEMES=1 EMIT_BUNDLES=1` — measured
> with every cluster and network command stubbed, 2026-09-24. On a fresh `OUTPUT_ROOT` without
> it, `run_themefold.sh` aborts ("no gkg L1 frontier"). Which route the re-fetch takes, and its
> span's lower bound, are the owner's to settle (`docs/study2_acquisition_diagnostics.md`
> 2026-09-23 §2–§3); the drivers can express only midnight bounds (`s2-l2-02`'s note).

```bash
screen -S gdelt
bash scripts/hpc/run_acquisition.sh
# Ctrl-A then D to detach;  `screen -r gdelt` to reattach
```

The driver loops chunks: **stage** here, then submit the **reduce** to the compute
queue and **poll** it to completion, then the next chunk. The reduce is submitted
*non-blocking* and watched with a lightweight `qstat` poll (every `POLL_SECS`) — **not**
`qsub -W block=true`, which parks the driver idle on the login node for the whole
reduce, where the ~hourly session purge reaps it (it killed the driver mid-block on a
70-min reduce; see `docs/study2_acquisition_diagnostics.md`). Polling keeps the driver
active on a short cycle so the purge can't reach it. It is fully **resumable** — both
phases skip already-terminal slices, so if it dies just re-run the same command.
Completed chunks stage in seconds, but `run_acquisition.sh` has no resume-jump: each one's
reduce is submitted again and waits its turn in the queue before it finds nothing to do
(corrected 2026-09-24 — this said completed chunks "fly past in seconds").

Watch progress. For a one-shot snapshot of everything at once — the `screen`
session, the queued/running reduce job, both `--report` tallies, scratch use, and
the latest heartbeats — run the status helper (read-only; starts nothing):

```bash
bash scripts/hpc/status.sh           # add VENV=~/gcpsig-env for the conda env
# live:  watch -n 60 bash scripts/hpc/status.sh
```

Or watch the individual signals:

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

## Vanda: the campaign as one compute-node job (`campaign.pbs`)

Vanda has no user `crontab`, so the Atlas watchdog cannot run there. It does not need to: Vanda's
compute nodes reach GDELT and can submit and query jobs (probe jobs 1450284 and 1455685,
2026-10-11/12), so `scripts/hpc/campaign.pbs` runs `run_themefold.sh` itself as one 2-core job of
up to 240 h. The driver stages each chunk in that job and submits the chunk's reduce as a 36-core
job, exactly as on Atlas. Its header holds the full `qsub` line for each feed, and the job refuses
to start without any variable of it: the driver's own defaults are Atlas's, and the `/hpctmp` quota
path would turn the disk guard off on Vanda (re-fetch review C4).

- **The route** is the re-fetch's single pass (registry `s2-acq-08`): a fresh `OUTPUT_ROOT` and
  `SPLIT_DATE` at the span start, so Part B emits L1, themes and bundles from one fetch.
- **One campaign per feed.** `FEED`, `OUTPUT_ROOT`, `STAGING_ROOT` and `STAGING_ROOT_C` are set
  per feed. Each driver checks every root's recorded feed before it fetches, submits or writes
  anything, and the stage and the reduce refuse again when they run (`streaming.feed_root`). The
  drivers' check is the one a resumed campaign needs: a chunk already DONE reaches neither entry
  point (re-fetch review C1).
- **Storage.** Compute nodes see `/scratch` (500 GB quota) and home, not `/Project_Storage`. All
  three roots go on `/scratch` with `DISK_QUOTA_PATH=/scratch`. Run `status_themefold.sh` with the same
  `DISK_QUOTA_PATH` and roots: it reads the quota line from it, and knows from it that the driver is the
  campaign job, which nothing relaunches. A finished campaign's `OUTPUT_ROOT` is
  copied to project storage from the login node.
- **Exit status.** Vanda's PBS writes no `Exit Status:` trailer to a job's output, so the driver
  reads `Exit_status` from `qstat -xf` when the trailer is absent.
- **Resuming.** A campaign that stops (walltime, an abort) resumes by submitting the same line.
  A reduce the stopped job submitted keeps running as its own PBS job; the driver records it in
  the staging root (`reduce_inflight`) until it leaves the queue, and the resumed campaign waits
  for it before it heals, stages or submits anything. Two reduces of one chunk had both exited 2,
  with ERROR rows over L1 on disk and a fifth of the chunk re-fetched (re-fetch review I1).
- **Moving a finished campaign to project storage**, from the login node, which sees both: copy the whole
  root — `rsync -a "$OUTPUT_ROOT/" /Project_Storage/CFP-05/CFP05-SF-180/gdelt/<feed>/` — then check that
  `rsync -a --dry-run --checksum --itemize-changes` over the same pair lists nothing, and that the copy's
  `_feed` names the feed. A whole-root copy carries the feed marker and `_master_list/`; a root copied
  without `_feed` reads as English (`streaming.feed_root`). The Atlas pull scripts list their
  directories, and since 2026-10-14 they copy both explicitly (re-fetch review, commitments lens K3).
- **Storage margin, feeds in sequence.** The English output is about 258 GiB with its folds. The
  Translingual feed alone is estimated at 358–414 GiB of output, plus one chunk of staged raw: about
  134 GiB for a 90-day chunk at 2016's rate. That puts the default `CHUNK_DAYS=90` at or over the
  450 GiB guard, so run the Translingual campaign with `CHUNK_DAYS=30` (about 45 GiB of raw a chunk) and
  read the real L1 density off the pilot month before committing to the span (commitments lens K6).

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
| `STAGE_BURST_SECS` | 2400 | time-box for one stage process. The login node runs an ~hourly session purge (`run_Purge_OldSe…` in `dmesg`) that SIGKILLs long processes — it reaped a 58-min stage. The driver cycles each stage process at this interval and resumes, so no process lives long enough to be purged. Lower it if the purge window is tighter than ~hourly |
| `REDUCE_QUEUE` | `parallel` | queue for the reduce. Must be a multi-core queue — `serial` is `ncpus=1` only. **Vanda: `auto`**, the routing queue into the charged `batch_cpu`, which refuses a job submitted to it directly (`from_route_only`; measured 2026-10-15) |
| `REDUCE_NCPUS` | 12 | cores per reduce job. **Must be ≥ 12** — the `parallel` queue floor; an 8-core request is rejected (*"violates queue … limits"*). Nodes are 12-core (`par12`), so 12 = one full node = the most schedulable slot. The driver passes this via `qsub -l`, overriding the PBS file |
| `REDUCE_MEM` | `36gb` | mem per reduce job (`parallel` max 540gb) |
| `REDUCE_WALLTIME` | `24:00:00` | per-chunk reduce walltime (`parallel` max 720h). **Vanda: `03:00:00`**, on `campaign.pbs`'s line: Vanda's accounting reserves cores × requested walltime at a job's start and credits the unused part back hours after it ends, so a 24 h request held 864 CPU-h per reduce, and the Translingual campaign's hourly reduces stacked 6,048 of the personal 10,000 (measured 2026-10-21) |
| `REDUCE_WORKERS` | = `REDUCE_NCPUS` | reduce processes; defaults to the core count |
| `POLL_SECS` | 60 | how often the driver polls `qstat` while a reduce runs (non-blocking submit, not `-W block=true`). Keeps the driver active so the login-node purge can't reap it mid-wait; keep well under the purge's idle window |
| `DISK_LIMIT_GIB` | 450 | abort before staging if the use `hpc s` reports for `DISK_QUOTA_PATH` exceeds this, or would with the next chunk's declared raw added (`chunk_declared_gib`, from `MASTER_PATH`; the level alone on the first chunk, before the list is fetched — re-fetch review I2). Only the slices the staging root does not already hold count, since a resumed chunk's staged raw is in the space in use already (seams lens S5). A **real**-GiB threshold, read via `hpc s` — not a `du` figure, which over-reports ~2× on this file-size profile (finding I3) |
| `DISK_QUOTA_PATH` | `/hpctmp` | the quota line `disk_guard` reads in `hpc s`: the data line whose first field starts with this path. Atlas `/hpctmp`; **Vanda `/scratch`**. Usage with a K/M/G/T suffix is converted to GiB. A line it cannot find or parse makes the guard skip itself, and say so |
| `MASTER_PATH` | `$OUTPUT_ROOT/_master_list/<GDELT's name for the FEED's list>` | where the stage caches the feed's master list: beside the output it decides, not in the purgeable staging root, where the first pull's copies were lost (registry `s2-acq-07`; 2026-09-23 §3). One list per campaign; a later run reuses it |
| `STAGE_ERROR_RETRIES` | 5 | the bound on two counters, both duration-independent: stage bursts per chunk that end with slices left in `ERROR` (stage exit 2; finding I2), and consecutive bursts that fail any other way (rc 1 and the rest, except the time-box 124 and the purge's 137/143; I4, 2026-09-24). Until I4 the second counter saw only bursts under 30 s, and this row called the bound "unlike the fast-fail guard" |
| `PBS_PROJECT` | *(unset)* | PBS project/account code, passed as `qsub -P`. **Set this** rather than editing `#PBS -P` in `reduce_chunk.pbs`: `qsub -P` overrides the file, so a `git reset --hard` from a bundle update cannot strip it. The driver aborts before any submission if this is unset *and* the PBS file still holds the placeholder (finding R2 — this row and the guard were in `run_themefold.sh` only) |
| `FEED` | *(unset)* | the GDELT language feed the campaign fetches, `english` or `translingual` (amendment 2026-10-11). **Required**: both drivers abort before any stage or submission without it, and pass `--feed` to every stage burst. One campaign per feed, each with its own `STAGING_ROOT` and `OUTPUT_ROOT`. Each root records its feed (`_feed`), and both drivers refuse a root of the other feed before anything runs (`python -m gcpsig.study2.gdelt.streaming.feed_root`; re-fetch review C1), as the stage and the reduce do again. The watchdog forwards it, and both staging roots (seams lens S3, 2026-10-14) |
| `REDUCE_JOB_NAME` | `gdelt_reduce` | PBS job name, passed as `qsub -N`, and the name the driver reads the exit status back from (`<name>.o<jobnum>`). The drivers used to mirror `reduce_chunk.pbs`'s `#PBS -N` without setting it, so renaming it there alone made both poll for a `.o` file that never appears (finding R6) |
| `SPAN_START` / `SPAN_END` | derived from `acquisition/span.py` | restrict for a test run. Derived, not re-typed: `binning/grid.py` builds the frozen 389,856-bin grid from the same constants, and a bin with no manifest row is *excluded* rather than scored zero (finding R7) |
| `STAGING_ROOT` / `OUTPUT_ROOT` | under `/hpctmp/$USER` | scratch locations |
| `REPO` | `$HOME/gcp-signature-reanalysis` | the clone the driver runs from and forwards to the PBS job |
| `VENV` / `PYTHON` | `$REPO/.venv` / `$VENV/bin/python` | interpreter. Either works: the driver hands the reduce job its resolved `PYTHON` as `REDUCE_PYTHON` — a name `~/.bashrc` does not set, since `qsub -v` applies before the job's profile and the profile exports `VENV` — and the job imports `gcpsig` from `$REPO/src`, refusing to reduce with any other copy. (Until 2026-09-24 the reduce took `VENV` alone, which the profile could replace, and ran whatever code the environment's editable install pointed at, whatever `REPO` said; seams lens S5. Round 2 had corrected this row to "set `VENV`" on the first half of that) |
| `PBS_SCRIPT` | `$REPO/scripts/hpc/reduce_chunk.pbs` | the PBS file submitted for each chunk's reduce. Both drivers default to the **same** file, which is why `PBS_PROJECT` above exists |

### Additional tunables for `run_themefold.sh`

| Var | Default | Meaning |
|-----|---------|---------|
| `STAGING_ROOT_C` | `/hpctmp/$USER/study2_bundlefill_staging` | Part-C staging root, deliberately separate from Parts A/B: the bundle backfill re-fetches GKG the earlier phases already consumed and deleted, so it needs a fresh staging manifest rather than one full of terminal rows. Both staging roots are bound to their `OUTPUT_ROOT` on first use (`bound_output_root.txt`); the driver refuses a root bound to another output root, or an unbound one holding a stage manifest, which predates the binding and so belongs to the finished campaign — an earlier campaign's MISSING verdicts and cached master list would otherwise be written as the new campaign's (invariants lens I1, 2026-09-24). The first version of that rule asked whether `OUTPUT_ROOT` had a manifest yet, and on the two-driver route the other driver had written one, so the old roots were adopted (seams lens S1) |
| `SPLIT_DATE` | *(unset)* | explicit `YYYY-MM-DD` Part-A/Part-B `SPLIT`, used only when `_themefold/split.txt` does not exist yet; it is then frozen there. Normally the driver computes it from the gkg L1 frontier. A frozen `SPLIT` is never moved: a `SPLIT_DATE` that disagrees with it aborts the driver (until 2026-09-24 it was ignored with one informational line). Set it to reproduce a past run, to recover a lost `split.txt`, or — at the span start, on a fresh `OUTPUT_ROOT` — for the re-fetch's single pass (`s2-acq-08`) |

*(The four rows above and these two were added on 2026-09-11.
`tests/audit/test_operator_script_duplication.py` gates that every `${VAR:-default}` **either**
driver declares has a row here, so the table cannot fall behind the scripts again. Finding R2
was one missing row with a live consequence; V3 then found that the gate itself read only one
of the two drivers, and these two rows are what it caught the moment it read both.)*

A small smoke run first is wise, e.g.:

```bash
SPAN_START=2015-02-19 SPAN_END=2015-02-20 CHUNK_DAYS=1 bash scripts/hpc/run_acquisition.sh
```

## Translation-B theme fold (`run_themefold.sh`)

A second driver folds full-GKG **theme** capture into the same fetch — the input for
Translation B's content-novelty spoke (L1 keeps only a 7-bit theme mask). Run it
*instead of* finishing the plain pull (forward progress with the plain reduce deletes
back-half GKG raw and forfeits the saving). It restarts at the current gkg L1 frontier
and runs three parts: **A** re-fetches GKG only for `[SPAN_START, SPLIT)` and emits themes
(L1 already exists, untouched); **B** does the normal all-stream reduce for
`[SPLIT, SPAN_END)` and emits L1 **+** themes from the same bytes — so the back-half GKG
is downloaded once; **C** backfills the per-article bundles over the full span from a fresh GKG
fetch, skipping chunks whose bundle rows are already terminal, and verifies the themes against
them (the 2026-07-07 bundle amendment).

```bash
screen -S themefold
bash scripts/hpc/run_themefold.sh        # add VENV=~/gcpsig-env for the conda env
```

`SPLIT` (the gkg L1 frontier) is auto-detected and frozen to
`<OUTPUT_ROOT>/_themefold/split.txt`; pass `SPLIT_DATE=YYYY-MM-DD` to set it explicitly.
`OUTPUT_ROOT` defaults to the existing `study2_l1` (read + extended); staging uses a
**fresh** `study2_themefold_staging` (the old staging manifest marks the front half
already-staged but its raw is deleted). "Fresh" is enforced, not assumed: each staging root is
bound to its `OUTPUT_ROOT` on first use and refused for any other. The theme artifact lands under
`<OUTPUT_ROOT>/themes/` with its own `_theme_manifest/`. Full design:
`docs/study2_translation_b_acquisition_diagnostics.md`.

**Project code:** set `PBS_PROJECT=<your code>` (env) so `qsub -P` carries it — then you
never edit the PBS file's `#PBS -P`, so a `git reset --hard` from a bundle update can't
strip it. The driver aborts up front if neither is set. Monitor with the theme-fold-aware
**`status_themefold.sh`** (right screen name / staging root, the per-phase SPLIT progress,
the theme-artifact tally the L1 `--report` can't see, and the watchdog state):

```bash
VENV=~/gcpsig-env bash scripts/hpc/status_themefold.sh
```

It walks no tree by default: the theme/bundle file counts and the per-root `du` run only with
`STATUS_DU=1` — a one-off, never under `watch`, since stat-walks over ~1.16M files per refresh
are what hung the campaign in D-state for ~5 h on 2026-07-18 (linear lens L6, 2026-09-24).

**Unattended (survives the ~2-day login-node session kill):** the campaign is fully
resumable, so a cron watchdog relaunches it after each kill. Cron runs the watchdog **from
the clone**, with `PBS_PROJECT` and the campaign's `FEED` as crontab environment lines (cron
survives the purge + reboots; a plain background process would not). A campaign on roots of its
own names them there too — `OUTPUT_ROOT`, `STAGING_ROOT`, `STAGING_ROOT_C`, and `CHUNK_DAYS` where
it is not the default — since the watchdog forwards only what its environment sets, and a
relaunch on the default staging roots would miss the reduce recorded in the campaign's own
(seams lens S3, 2026-10-14):

```bash
crontab - <<'CRON'
PBS_PROJECT=<your code>
FEED=<english or translingual>
*/15 * * * * bash -lc '$HOME/gcp-signature-reanalysis/scripts/hpc/themefold_watchdog.sh' >> $HOME/themefold_cron.log 2>&1
CRON
```

Do not run a copy. This section used to say "copy it to `~/themefold_watchdog.sh` and set
`PBS_PROJECT` in it", and a deploy updates the clone, never the copy: the watchdog last
changed before the fold's deploy at `428f8b1`, and a copy of that version still has literal
`SPAN_START=2015-02-19`, `CHUNK_DAYS=30` and `REDUCE_WORKERS=8`, forwards all three into
the driver over its own defaults, and has neither the failure stop nor the anchored `pgrep`
(seams lens S3, 2026-09-24; measured against the current driver: five deterministic aborts,
five relaunches). If `crontab -l` names `~/themefold_watchdog.sh`, replace the entry and
delete the copy.

The watchdog skips if a driver is already running (pgrep) or the campaign is complete
(all three phases `DONE`), and flock-guards against a second *watchdog* launch — a manual
`run_themefold.sh` while it runs is not stopped, so check `status_themefold.sh` first. Logs: `~/themefold_watchdog.log`
(decisions), `~/themefold_driver.log` (driver output). Retire with `crontab -r` when done.
