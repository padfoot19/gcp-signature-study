#!/bin/bash
# ===========================================================================
# ONE STAGE of the end-of-review mutation campaign, on a range of its shards, as one Vanda job on
# the charged queue (owner, 2026-12-12: the campaign moves from Atlas to Vanda's batch_cpu, after
# Atlas's merge failed its self-check twice). This is campaign_split_atlas.sh (2026-12-11) with
# one change: Vanda's nodes have no git on PATH, so the job file's own `module load` runs before
# the guards, as the one-job file runs it. Everything else is that file's, unchanged.
#
# Nothing here re-implements the campaign. The task functions (covmap_task, mut_task), the merge
# stage (merge_stage), check_clone and the variables are read VERBATIM from the committed job file
# in the clone (scripts/hpc/mutation/campaign_vanda.pbs at COMMIT): this file evaluates that file's
# lines up to its dispatch marker, which only define variables and functions. The shard tasks are
# that job file run by scripts/hpc/pack_parallel.sh, exactly as the one-job campaign runs them.
#
# Split rather than the one-job file because the queue is charged: the merge stage is serial, and
# one job would hold every core idle through it.
#
# The stages run as separate jobs chained by afterok:
#   STAGE=covmap SHARDS=a-b   covmap shards a..b, packed NCPUS at a time
#   STAGE=merge               every covmap shard passed -> covmap.done; merge_stage (merge, split,
#                             self-check, unmutated selection baseline) -> merge.done
#   STAGE=mut SHARDS=a-b      mutant shards a..b, packed NCPUS at a time; needs merge.done
#   STAGE=check               the guards only (a dry run, for a login node)
# Shards in different jobs are disjoint, so no two jobs share a --workdir. The layout.txt this
# writes is byte-identical to the one-job file's, so either can resume the other's OUTDIR given
# the same N_COVMAP and N_MUT. Resubmitting a stage's job resumes it as the one-job file does.
# ===========================================================================
#PBS -j oe
set -uo pipefail
: "${STAGE:?STAGE not set: covmap, merge, mut or check}"
: "${REPO:?REPO not set (pass via qsub -v)}"
# Atlas's ~/.bashrc, which a PBS job sources before its script runs, exports VENV=$HOME/gcpsig-env
# (Study 2's environment: no pytest, no coverage) over a `qsub -v VENV=...`. On 2026-12-11 the
# first jobs ran covmap.py under it; every coverage run failed "No module named coverage" and
# covmap.py recorded each test file as covering nothing. So the environment comes as MUT_VENV.
: "${MUT_VENV:?MUT_VENV not set: the Python environment of the campaign, not VENV}"
export VENV="$MUT_VENV"
JOBFILE="$REPO/scripts/hpc/mutation/campaign_vanda.pbs"
[ -r "$JOBFILE" ] || { echo "FATAL: $JOBFILE missing"; exit 2; }
grep -q '^# --- a packed task' "$JOBFILE" || { echo "FATAL: no dispatch marker in $JOBFILE"; exit 2; }
defs=$(sed -n '1,/^# --- a packed task/p' "$JOBFILE")
# 2026-12-13: the self-check's unmutated run is its probe's selection (line 1 of
# src/gcpsig/mmd/statistic.py, uncapped: 238 paths), which took 4 h 52 m serially on Vanda
# (listing job 1744974). The committed 7,200 s cannot hold it once the git-dependent tests are
# deselected and it no longer stops at the first failure. The self-check's limit alone is raised;
# every mutant keeps the committed 7,200 s (the largest mutant selection is 160 paths, a shard's
# control at most 2). Disclosed in the campaign's adjudication.
SELFCHECK_TIMEOUT="${SELFCHECK_TIMEOUT:-28800}"
[ "$(grep -c -- '--selfcheck --timeout 7200' <<< "$defs")" -eq 1 ] \
  || { echo "FATAL: the self-check's limit is not where this file expects it"; exit 2; }
defs=${defs/--selfcheck --timeout 7200/--selfcheck --timeout $SELFCHECK_TIMEOUT}
for f in timed check_clone covmap_task mut_task merge_stage; do
  grep -q "^$f() {" <<< "$defs" || { echo "FATAL: $f is not defined before the marker"; exit 2; }
done
eval "$defs"   # sets SELF, PACKER, PY, VENV, OUTDIR, N_COVMAP, N_MUT and the functions

# --- the job file's own job-level guards, its `module load` first ---
[ "$STAGE" = check ] || module load git/2.45.1-GCCcore-13.3.0
command -v git > /dev/null || { echo "FATAL: no git on PATH"; exit 3; }
echo "stage $STAGE${SHARDS:+ shards $SHARDS} on $(hostname), $(date -Is); $(git --version)"
[[ "$COMMIT" =~ ^[0-9a-f]{40}$ ]] || { echo "FATAL: COMMIT must be a full sha, not $COMMIT"; exit 2; }
[[ "$N_COVMAP" =~ ^[1-9][0-9]*$ && "$N_MUT" =~ ^[1-9][0-9]*$ ]] \
  || { echo "FATAL: N_COVMAP and N_MUT must be positive integers"; exit 2; }
[ -r "$SELF" ] && [ -r "$PACKER" ] || { echo "FATAL: $SELF or $PACKER missing"; exit 2; }
[ -s "$MUTANTS" ] || { echo "FATAL: no mutants list at $MUTANTS"; exit 2; }
check_clone || exit 3
# The interpreter the tasks will run, and the two packages the harness drives.
runs=$("$PY" -c 'import sys, coverage, pytest; print(sys.executable, coverage.__version__, pytest.__version__)') \
  || { echo "FATAL: $PY cannot import coverage and pytest"; exit 3; }
[ "${runs%% *}" = "$PY" ] || { echo "FATAL: $PY runs as ${runs%% *}"; exit 3; }
echo "python $runs (executable, coverage, pytest)"
if ! git -C "$REPO" diff --quiet HEAD -- src scripts tests pyproject.toml \
   || [ -n "$(git -C "$REPO" status --porcelain --untracked-files=all -- src scripts tests)" ]; then
  echo "FATAL: the clone differs from $COMMIT under src/, scripts/ or tests/"; exit 3
fi

shard_range() {  # SHARDS=a-b within 0..$1-1, printed one index a line
  local n=$1 a b
  [[ "${SHARDS:-}" =~ ^([0-9]+)-([0-9]+)$ ]] || { echo "FATAL: SHARDS must be a-b" >&2; return 2; }
  a=${BASH_REMATCH[1]} b=${BASH_REMATCH[2]}
  [ "$a" -le "$b" ] && [ "$b" -lt "$n" ] || { echo "FATAL: SHARDS $SHARDS not within 0-$((n - 1))" >&2; return 2; }
  seq "$a" "$b"
}
case "$STAGE" in
  covmap) idx=$(shard_range "$N_COVMAP") || exit 2 ;;
  mut) idx=$(shard_range "$N_MUT") || exit 2 ;;
  merge | check) ;;
  *) echo "FATAL: unknown STAGE=$STAGE"; exit 2 ;;
esac
[ "$STAGE" = check ] && { echo "check: guards passed"; exit 0; }

# The layout, as the job file writes it; created atomically, since four jobs may start at once.
mkdir -p "$OUTDIR"
layout=$(printf 'commit=%s\nmutants_sha256=%s\nn_covmap=%s\nn_mut=%s\n' "$COMMIT" \
  "$(sha256sum "$MUTANTS" | cut -d' ' -f1)" "$N_COVMAP" "$N_MUT")
if [ ! -e "$OUTDIR/layout.txt" ]; then
  echo "$layout" > "$OUTDIR/layout.txt.$$"
  ln "$OUTDIR/layout.txt.$$" "$OUTDIR/layout.txt" 2> /dev/null
  rm -f "$OUTDIR/layout.txt.$$"
fi
[ "$(cat "$OUTDIR/layout.txt")" = "$layout" ] \
  || { echo "FATAL: $OUTDIR holds another campaign's layout:"; cat "$OUTDIR/layout.txt"; exit 3; }
LOGS="$OUTDIR/logs/${PBS_JOBID:-nojob}"
mkdir -p "$LOGS" "$OUTDIR/cov_passed"
# The test files that covered source in the last Atlas campaign's map (ctlrest, 200 of 209; the
# other 9 are script and audit tests): one of them empty here is a failed measurement.
REF_NONZERO="${REF_NONZERO:-}"  # required by the covmap stage (qsub -v); PBS runs a spooled copy, so no path relative to $0
ZERO_MAX_SHARE="${ZERO_MAX_SHARE:-0.15}"  # the reference map's empty share was 9/209 = 0.043

# zero_check strip|final INDEX...: on covmap shards' records. strip drops each empty entry (covmap
# measures a dropped file again on resume) and prints how many it dropped; final fails if an entry
# still empty is in the reference list, or if the empty share of the shards' files is too high.
zero_check() {
  local mode=$1
  shift
  "$PY" - "$OUTDIR/cov" "$mode" "$REF_NONZERO" "$ZERO_MAX_SHARE" "$@" <<'PY'
import json
import os
import sys

cov, mode, ref_path, max_share = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
ref = set(json.load(open(ref_path, encoding="utf-8")))
total, empty = 0, []
for i in sys.argv[5:]:
    path = os.path.join(cov, f"shard{i}.lines.json")
    with open(path, encoding="utf-8") as fh:
        done = json.load(fh)
    total += len(done)
    gone = sorted(t for t, per_src in done.items() if not per_src)
    empty += gone
    if mode == "strip" and gone:
        kept = {t: v for t, v in done.items() if v}
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(kept, fh)
        os.replace(path + ".tmp", path)
if mode == "strip":
    print(len(empty))
    sys.exit(0)
known = [t for t in empty if t in ref]
share = len(empty) / total if total else 1.0
print(f"empty entries: {len(empty)} of {total} test files ({share:.3f}); in the reference: {len(known)}",
      file=sys.stderr)
for t in empty:
    print(f"  empty: {t}{'  <- covered source in the reference' if t in ref else ''}", file=sys.stderr)
sys.exit(1 if known or share > max_share or not total else 0)
PY
}
echo "  clone $REPO at $COMMIT; output $OUTDIR; logs $LOGS; ${NCPUS:-1} cores"

case "$STAGE" in
  covmap)
    if [ -e "$OUTDIR/covmap.done" ]; then echo "coverage map already measured"; exit 0; fi
    [ -s "$REF_NONZERO" ] || { echo "FATAL: no reference list at $REF_NONZERO"; exit 2; }
    # shellcheck disable=SC2086
    _CAMPAIGN_TASK=covmap bash "$PACKER" "$SELF" "$LOGS/covmap" $idx \
      || { echo "covmap shards $SHARDS: a shard failed; resubmit this job to resume"; exit 1; }
    # covmap.py records a test file whose run exits 1 with nothing printed as covering nothing,
    # the compute-node failure run_slice.py already calls `unrun` (job 1056843, 2026-12-11: all
    # 216 files of two jobs empty). So every empty entry is measured once more, and the job fails
    # if a file still empty covered source in the reference map, or if too many are empty.
    # shellcheck disable=SC2086
    stripped=$(zero_check strip $idx) || exit 1
    echo "empty entries measured again: $stripped"
    if [ "$stripped" -gt 0 ]; then
      # shellcheck disable=SC2086
      _CAMPAIGN_TASK=covmap bash "$PACKER" "$SELF" "$LOGS/covmap_again" $idx \
        || { echo "covmap shards $SHARDS: a shard failed; resubmit this job to resume"; exit 1; }
    fi
    # shellcheck disable=SC2086
    zero_check final $idx || { echo "covmap shards $SHARDS: empty entries refused; see above"; exit 1; }
    for i in $idx; do date -Is > "$OUTDIR/cov_passed/$i"; done
    echo "covmap shards $SHARDS passed"
    ;;
  merge)
    if [ -e "$OUTDIR/merge.done" ]; then echo "merge already passed"; exit 0; fi
    missing=0
    for i in $(seq 0 $((N_COVMAP - 1))); do [ -e "$OUTDIR/cov_passed/$i" ] || missing=$((missing + 1)); done
    [ "$missing" -eq 0 ] || { echo "FATAL: $missing of $N_COVMAP covmap shards have not passed"; exit 1; }
    [ -e "$OUTDIR/covmap.done" ] || date -Is > "$OUTDIR/covmap.done"
    merge_stage > "$LOGS/merge.out" 2>&1 \
      || { echo "merge, self-check or selection baseline failed; stopping"; tail -30 "$LOGS/merge.out"; exit 1; }
    date -Is > "$OUTDIR/merge.done"
    tail -8 "$LOGS/merge.out"
    echo "merge passed"
    ;;
  mut)
    [ -e "$OUTDIR/merge.done" ] || { echo "FATAL: the merge has not passed"; exit 1; }
    # shellcheck disable=SC2086
    _CAMPAIGN_TASK=mut bash "$PACKER" "$SELF" "$LOGS/mut" $idx
    rc=$?
    recorded=0 total=0
    for i in $idx; do
      recorded=$((recorded + $(cat "$OUTDIR/results/shard_$i.jsonl" 2> /dev/null | wc -l)))
      total=$((total + $(wc -l < "$OUTDIR/shards/shard_$i.jsonl")))
    done
    echo "mutant shards $SHARDS: exit=$rc; $recorded of $total mutants recorded, $(date -Is)"
    [ "$rc" -eq 0 ] || echo "a mutant shard failed or stopped; resubmit this job to resume"
    exit "$rc"
    ;;
esac
