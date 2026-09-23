#!/bin/bash
# ===========================================================================
# Run one-core PBS task scripts side by side inside one multi-core PBS job.
#
# WHY. Measured on NUS Atlas, 2026-09-23: the serial queue (1 core per job, 40 jobs per user)
# started about 0.4 of our one-core tasks an hour (17 in 42 h for the F2 array, 0 in 40 h
# for the rho>=0.65 array), while the parallel queue (>= 12 cores per job; 8 jobs and 96
# cores per user) started one 12-core job about every hour (30 subjobs in 30 h) — roughly
# 12 cores an hour. A pack runs the SAME per-task script, unchanged, once per index, with
# PBS_ARRAY_INDEX set as PBS would set it for that subjob. It is not the only difference: every
# task inherits the PACK job's environment — NCPUS (the pack's cores, not 1), any thread
# variables PBS sets from it, PBS_JOBID and TMPDIR — shared by all its tasks. Each task keeps its
# own guard, seed and resumable record file, so its results are the ones its serial subjob would
# have produced PROVIDED it pins its own threads and keys its scratch by index; every task script
# packed so far does both (claims lens, 2026-09-24 — this said "only the scheduling differs").
#
# USAGE (inside a PBS job):  pack_parallel.sh TASK_SCRIPT LOGDIR INDEX [INDEX ...]
#   Runs at most $NCPUS tasks at once (PBS sets NCPUS to the job's core count). Each task's
#   stdout and stderr go to LOGDIR/task_<index>.out, and one line "<index> <exit code>" per
#   task is appended to LOGDIR/exits.txt (this run's only). Exits 1 if any task failed, 2 on a
#   usage error.
#
# The caller must ensure no other job runs the same indices: two writers on one resumable
# record file would interleave their appends. Delete the queued serial subjobs first.
# ===========================================================================
set -uo pipefail
# Usage errors exit 2, as the header says; `${1:?}` exited 1, the code for a failed task.
[ $# -ge 2 ] || { echo "usage: pack_parallel.sh TASK_SCRIPT LOGDIR INDEX..." >&2; exit 2; }
task=$1
logdir=$2
shift 2
[ $# -gt 0 ] || { echo "pack: no task indices given" >&2; exit 2; }
[ -r "$task" ] || { echo "pack: task script not readable: $task" >&2; exit 2; }
mkdir -p "$logdir"
# This run's exits only: appending to a previous run's file counted its failures as this
# run's (seams lens S3's round-1 carry-over, 2026-09-23).
: > "$logdir/exits.txt"
n=${NCPUS:-1}
echo "pack: $# task(s) of $task, $n at a time, on $(hostname), started $(date -Is)"
printf '%s\n' "$@" | xargs -P "$n" -I{} bash -c '
  PBS_ARRAY_INDEX="$2" bash "$0" > "$1/task_$2.out" 2>&1
  rc=$?
  echo "$2 $rc" >> "$1/exits.txt"
  # 0 or 1 to xargs; the real code is in exits.txt. A task exiting 255 made xargs stop
  # launching the rest, and those indices left no line at all.
  exit $(( rc != 0 ))' "$task" "$logdir" {}
rc=$?
failed=$(awk '$2 != 0' "$logdir/exits.txt" 2>/dev/null | wc -l)
echo "pack: finished $(date -Is); xargs exit $rc; failed tasks: $failed"
[ "$rc" -eq 0 ] || exit 1
