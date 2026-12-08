# Mutation campaign on NUS Atlas

Closes the three compute-bound caveats left by the laptop campaign
(`docs/test_provenance_audit.md` §9). Mutation testing is embarrassingly parallel
and needs no internet, so it fits the compute nodes exactly — unlike the GDELT
acquisition next door, nothing here has to run on the login node.

## What is actually left to do

The laptop already ran **all 8,570 mutants** and settled 6,643 of them. The
cluster is not repeating that work. It is deciding the part wall clock prevented:

| Phase | Mutants | Why it is unsettled | What the run buys |
|---|---:|---|---|
| `timeouts` | 576 | covering tests exceeded the 180 s cap | Decides them. They are currently **excluded from the 71.0% kill rate**, which is the largest open caveat in the report. |
| `uncapped` | 173 | survived while their covering set exceeded `MAX_COVERING_TESTS = 8` | Runs the **full** covering set, upgrading a capped `survived` to an unqualified one. |
| `fullsuite` | 1,928 | survived their *covering* tests only | Runs every survivor against the **entire suite**. Turns "survived its covering tests" into "survived every test in the project" — and lets a survivor be called an equivalent mutant on evidence rather than judgement. |

Killed mutants are never re-run. `-x` stops at the first failure, so a kill under
the cap is exactly as sound as an uncapped one; only `survived` is weakened by
selection.

> **The sections from here to "Merging back" describe how the 2026-08 campaign ran.**
> Its `timeouts` and `uncapped` phases wrote 717 kills that ran no test, and the audited
> 75.3% does not reproduce (`docs/test_provenance_audit.md` §1). Re-running any part of it
> follows **"The owed re-run"** below: the setup here checks out the tag and runs the
> harness from it, which would run the 2026-08-12 harness and undo every fix since.

## One-time setup (login node — it has internet)

```bash
ssh e1353371@atlas8                       # or @atlas9
cd $HOME/gcp-signature-reanalysis
git fetch --tags && git checkout audit-baseline-2026-08-12   # the audited tree, NOT a later branch
uv sync --locked --extra dev              # dev extra: the campaign runs pytest
uv run python scripts/mutation/run_slice.py --repo . \
    --mutants /dev/null --out /dev/null --selfcheck
```

**Do not skip the self-check.** `gcpsig` is installed editable and
`_editable_impl_gcpsig.pth` hard-codes an absolute source path. If that path wins
the import race, every mutant reports `survived` against unmutated code and the
campaign prints a flawless suite while measuring nothing. This happened on the
first laptop run. `assert_import_provenance` now aborts loudly, and the
self-check confirms the harness can tell a real break from a no-op before you
spend any node hours.

**A campaign that mutates driver scripts** (`scripts/*.py`, since 2026-12-08) passes
its own mutants list to `--selfcheck` instead of `/dev/null`. When the list names a
script, the self-check also runs a driver mutant the way the campaign will: it drops
the Phase-1 driver's end check (`run_slice.SCRIPT_SELFCHECK`), which must read
`killed`, after its unmutated selection reads `survived`. Generate the list with
`generate.py <driver.py> ... . out.jsonl --since <base>` for a round's added lines.
Before submitting, run the campaign's selection union in a copy without `.git`, as
the earlier campaigns did: two Phase-1 tests read the checkout's git state and failed
there until 2026-12-08.

Then set `#PBS -P <YOUR_PROJECT_CODE>` in `mutation_slice.pbs`.

## Running

```bash
# On the login node, from the repo root.
export OUTDIR=/hpctmp/$USER/mutation
mkdir -p $OUTDIR
cp -r ~/gcpsig-review/cov $OUTDIR/            # the exact coverage map
uv run python scripts/hpc/mutation/prepare_phases.py ~/gcpsig-review $OUTDIR [new-covmap.json]

./scripts/hpc/mutation/run_mutation.sh timeouts   24
./scripts/hpc/mutation/run_mutation.sh uncapped   12
./scripts/hpc/mutation/run_mutation.sh fullsuite  96   # the expensive one
```

Each call submits one PBS job array; subjob *i* takes shard *i* of that phase.
Phases are independent and can run concurrently if the queue allows.

Results land in `$OUTDIR/results/<phase>_<shard>.jsonl`, the same record schema
`run_slice.py` writes everywhere else. `final_report.py` reads them only from its
own `PASSES` layout — see "Merging back".

## Sizing

Measured on the laptop: median 2.8 s per mutant, p90 ≈ 190 s, with BLAS pinned to
one thread per worker. The pinning matters — without it five workers produced
roughly fifty runnable threads and load average above 50 on a 12-core box, and
throughput was *worse* than with one worker. `mutation_slice.pbs` exports the
pinning; do not remove it.

`fullsuite` is the one to plan around. Worst case is one full suite run (~2.5 h)
per mutant, though `-x` means a killed mutant usually exits in seconds — and on
this phase every input is a known survivor, so expect the pessimistic end.
Measured: **1,123 core-hours** for the 1,928, median 37.8 min per mutant, on 96
shards with a 120 h walltime.

Each phase file is sorted highest-consequence-first (Study 1 core, then the
salience families and sweep), but shards are dealt round-robin (`i % NSHARDS`),
so the order survives only *within* a shard: a shard cut short by walltime has
spent its time on its highest-consequence mutants, while dropping whole subjobs
drops an interleaved cross-section of every tier. So if the queue is tight, a
shorter walltime keeps each shard's highest-consequence mutants and a truncated
array does not.

## Merging back

`final_report.py`'s `PASSES` table is this campaign's file layout, so the files
go where it reads them — not at the root:

| cluster output | goes to |
|---|---|
| `results/timeouts_*.jsonl`, `results/uncapped_*.jsonl` | `~/gcpsig-review/hpc_results/` |
| `results/fullsuite_*.jsonl` | `~/gcpsig-review/fullsuite/` |
| the seven recovered by `979843[]` | `~/gcpsig-review/fullsuite/lost7/` |

It resolves disagreements by pass order and never downgrades a kill, and it
refuses — naming what is missing — when any file of the layout is absent or any
mutant in `mutants.jsonl` has no record. Before 2026-09-23 it did
not: copying the results to the root, as this section once said, printed 71.0%
with 576 undecided and no warning.

```bash
python scripts/mutation/final_report.py ~/gcpsig-review
```

Then update `docs/test_provenance_audit.md` §1 and §9 — the kill rate will move
once 576 timeouts become decided, and the "survivors are not automatically test
gaps" caveat weakens substantially once every survivor has faced the whole suite.

## The owed re-run (written 2026-09-24; not yet run — the owner decides when)

What it decides: the 570 re-opened timeouts (`unrun`), the 436 survivors with no clean
whole-suite record (393 quarantined + 43 that hit span drift), and the mutants the
zero-coverage pass called unreached but a statement-exact, process-following map reaches
(1,017 + 38 by the old shards; the new map decides). `docs/mutation_harness_review_2026-09-23.md`
has the counts and the predictions committed before any run.

Two checkouts, because the tree under test is the audited tag and the harness is today's:

```bash
REPO=$HOME/gcpsig-audit-tag            # git worktree/clone at audit-baseline-2026-08-12
HARNESS=$HOME/gcp-signature-reanalysis # main, with every harness fix
cd $REPO && uv sync --locked --extra dev   # the TAG's environment runs the tag's tests
MUT_VENV=$REPO/.venv
OUTDIR=/hpctmp/$USER/mutation_rerun
```

1. **Re-measure coverage at the tag with the current `covmap.py`.** The recorded shards
   carry no source digests and the merge refuses them; they also predate statement keys
   and process tracing. Shard it (`--shard i --of N`, one task each), then merge:
   ```bash
   $MUT_VENV/bin/python $HARNESS/scripts/mutation/covmap.py --repo $REPO --out $OUTDIR/cov --shard $i --of $N
   $MUT_VENV/bin/python $HARNESS/scripts/mutation/covmap.py --repo $REPO --out $OUTDIR/cov --merge
   ```
   A shard that cannot measure a test file exits 1; rerun it, it resumes.
2. **Build the phases** from the audited records and the new map:
   ```bash
   python $HARNESS/scripts/hpc/mutation/prepare_phases.py ~/gcpsig-review $OUTDIR $OUTDIR/cov/covmap.json
   ```
3. **Run each phase** with both variables set, so the tag is tested by the current harness:
   `REPO=$REPO HARNESS=$HARNESS MUT_VENV=$MUT_VENV OUTDIR=$OUTDIR run_mutation.sh <phase>`
   for `timeouts`, `reached`, `fullsuite` (and `uncapped`, if it emits any). Pack the
   array onto the `parallel` queue with `scripts/hpc/pack_parallel.pbs` — the `serial`
   queue started about 0.4 one-core tasks an hour on 2026-09-23. Each shard first runs one
   selection unmutated and refuses to start if it fails.
4. **Merge** by adding one pass after `fullsuite` in `final_report.PASSES`, naming each
   phase's result files with their exact shard counts, policy `refine` (a kill is still
   never revisited; `unrun`/`no_tests` may be replaced by a verdict). Add it only once the
   files exist: `final_report` refuses a layout with any file absent.

---

## Campaign state (2026-08-14)

Recorded here because it is operational detail that would otherwise live only in
a chat transcript.

**Completed phases**, merged into the headline:

| Phase | Job | Result |
|---|---|---|
| `timeouts` | 979296[] | 576/576 — 570 killed, 6 error. Closed the largest §9 caveat. |
| `uncapped` | 979297[] | 173/173 — 147 survivors reclassified killed. |

Kill rate moved 71.0% → **75.3%** (5,432 / 7,213) after merging those two.

> **2026-09-23: those 717 kills ran no test.** Every one has empty output and took
> 0.07–0.38 s. Both arrays ran under the interpreter with no pytest that `2fa2eda`
> found in `fullsuite` later that day — the clobbered `VENV` below. `final_report.py`
> now scores them `unrun`, and the merge reads **71.5%** (4,750 / 6,643) with 570
> `unrun` and 34 `error` undecided (`docs/test_provenance_audit.md` §1).
Their result files were pulled to `~/gcpsig-review/` on the laptop.

**`fullsuite`** — job `979382[]`, 96 shards, results in
`/hpctmp/e1353371/mutation/results/fullsuite_*.jsonl`.

- `fullsuite_keep.jsonl` holds 393 legitimate verdicts preserved from an earlier
  attempt (979356[]) that hit the /var/tmp exhaustion; the re-run covers only the
  remaining 1,535. Both must be merged. *(Superseded 2026-08-17: those 393 were
  not legitimate and are quarantined — see the correction below.)*
- `phase_fullsuite.jsonl` was **swapped** to the 1,535-mutant re-run set. The
  original 1,928 list is `phase_fullsuite_ORIGINAL.jsonl`.
- 42 mutants error with `span mismatch` — the disclosed uncommitted-working-tree
  drift (`gcam.py`, `fields.py`, `human_impact.py`). Decision: leave them; laptop
  verdicts stand. See `docs/test_provenance_audit.md` §9.
- **Shard 5 crashed** at mutant 10 of 16 rather than finishing. A stale
  `gcam.py:591` (the deployed file is 543 lines) reached past the end of the
  offset table and raised `IndexError`, which the loop did not catch. Six of the
  seven lost mutants were in six unrelated files and were fine; only queue
  position killed them. Harness fixed in `82e9ce9` — every drift condition now
  raises `ValueError` and scores `error`, and anything else unanticipated scores
  `harness_error` without stopping the shard. The seven were re-run as job
  `979843[]` from `/hpctmp/e1353371/mutation_lost7`, same `$REPO` and therefore
  the same source as the rest of the phase; merge its
  `results/fullsuite_*.jsonl` in as `fullsuite/lost7/fullsuite_*.jsonl`.

  The general lesson, worth keeping: a shard is a queue of independent
  experiments, so a per-item failure must never be able to cancel the items
  behind it. This one was visible because it left a traceback. The variant that
  would not have been — a mutated file left in place, contaminating every
  mutant after it — is closed by the same commit.

**Headline finding of the phase — CORRECTED 2026-08-17.** Essentially *none* of
the covering-test survivors are killed by the whole suite. The clean re-run scored
35 kills in 1,486 mutants (2.4%), and all 35 were already dead from earlier passes,
so `fullsuite` changed zero verdicts. *(2026-09-23: "already dead" only by the
`uncapped` pass's evidence-free kills; these 35 are `fullsuite`'s own.)* The 18.3% originally reported here came from
verdicts preserved out of job 979356, whose nodes had exhausted `/var/tmp`: pytest
could not create `tmp_path`, exited 1 with a traceback, and the harness scored that
`killed`. Those verdicts are quarantined (`fullsuite_keep.jsonl.QUARANTINED`) and
`run_slice.py` now refuses to score an environment fault as a kill. Selection was
not manufacturing survivors at all.

## Campaign complete (2026-08-15)

Nothing left on the queue — but **1,535 of the 1,928** `fullsuite` mutants have a
clean whole-suite verdict (979382[] + 979843[]), not all 1,928. The other 393 are
the quarantined set: the re-run was built to skip them while they were still
thought legitimate, and nothing re-ran them after the quarantine. **359 of them
are among the 1,781 final survivors**, which therefore have covering-test verdicts
only (measured 2026-09-23, claims lens C1). Results were pulled to
`~/gcpsig-review/fullsuite/` (and `fullsuite/lost7/`), and `final_report.py` reads
all five passes via its `PASSES` table.

| After pass | Kill rate | Decided |
|---|---|---|
| coverage-exact | 71.0% | 4,715 / 6,643 |
| `timeouts` | 73.3% | 5,285 / 7,213 |
| `uncapped` | 75.3% | 5,432 / 7,213 |
| `fullsuite` | **75.3%** | **5,432 / 7,213** — no change; see the correction above |

`docs/test_provenance_audit.md` §1, §6, §8 and §9 were updated to match
(`12bfa12`). Cost: 1,123 core-hours for `fullsuite`, median 37.8 min per mutant.

One merge rule is load-bearing and easy to get wrong — I did, first time. A
cluster `error` (49 of them, from the disclosed working-tree drift) must **not**
overwrite a decided laptop verdict, or those mutants leave the denominator and
the rate flatters itself. But pass 2 *must* be allowed to overwrite `survived`
with `no_tests`, because it re-selected tests from scratch and the mirror
heuristic's survivors were artifacts. One global rule cannot do both; see
`_supersedes`.

**Still requiring a decision from the maintainer**, not an engineering fix: the
four spec contradictions in §3 — §6.6 holdout scope, the `>=`/`>` cleaning
bounds, `human_impact`'s retracted claim, and `xor_ablation`'s false source
comment. Each needs a ruling on whether the code or the protocol is authoritative
before any patch is written.
