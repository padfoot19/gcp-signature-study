#!/usr/bin/env bash
# ===========================================================================
# Submit a §9 event-set calibration job to Atlas.
#
# Not the lock-in job: scripts/hpc/lockin/study1_event_set_calibration.pbs runs on Vanda one step a
# job, is submitted by the commands in its own header, and is refused here (below).
#
# Run this from the LOGIN node, in the cluster clone. It performs the deploy
# checks here — where they cost seconds and the message is read immediately —
# rather than leaving them to fail inside a job that queued for an hour first.
# The PBS script repeats them, because the thing being guarded against (a
# checkout predating the origin-restart fix, silently measuring the superseded
# construction for ~20 h) is expensive enough to check twice.
#
#   PBS=<job> ./scripts/hpc/calibration/run_calibration.sh              # submit
#   PBS=<job> DRY_RUN=1 ./scripts/hpc/calibration/run_calibration.sh    # checks only
#
# PBS is required, and the 2026-08-22 record is refused (below).
# Env overrides: OUTDIR CAL_VENV WORKERS WALLTIME NCPUS MEM PROJECT
# ===========================================================================
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "$REPO"

OUTDIR="${OUTDIR:-$REPO/results/event_set_calibration}"
CAL_VENV="${CAL_VENV:-$REPO/.venv}"
WORKERS="${WORKERS:-12}"
NCPUS="${NCPUS:-12}"
MEM="${MEM:-48gb}"
WALLTIME="${WALLTIME:-72:00:00}"
PROJECT="${PROJECT:-gcp_gdelt_probe}"
EXPECT_SHA="${EXPECT_SHA:-ddbc581}"

fail () { echo "ERROR: $*" >&2; exit 1; }

# The job is named by the caller, and the 2026-08-22 record is refused (review, chunk 4, S2).
# study1_calibration.pbs is the record of job 989811, not a template: it pins the curve and
# selection counts at 100 and 200 against the resolution rule's 800 and 1,900, never runs
# `write-verdicts` or the (iii)/(iv) battery, and runs the §9.2(e) generator-(i) arm retired on
# 2026-09-28. Every record it produces is refused at lock-in. The §9 lock-in job that replaces it
# is scripts/hpc/lockin/study1_event_set_calibration.pbs (2026-12-15). This script passes no STEP and
# asks for Atlas's parallel queue, so that job would fail only once it had queued.
LOCKIN_JOB=scripts/hpc/lockin/study1_event_set_calibration.pbs
PBS="${PBS:-}"
[ -n "$PBS" ] || fail "no job named (PBS=...). The §9 lock-in job is $LOCKIN_JOB; its header has
       the commands that submit it."
case "$(basename "$PBS")" in
  study1_event_set_calibration.pbs)
    fail "the §9 lock-in job runs on Vanda, one STEP a job: submit it by the commands in its header
       ($LOCKIN_JOB)." ;;
  study1_calibration.pbs)
    fail "study1_calibration.pbs is the 2026-08-22 record (job 989811), and the lock-in gate refuses
       every record it produces (review, chunk 4, S2). Name the lock-in job instead." ;;
esac
[ -f "$PBS" ] || fail "no job file at $PBS"
# By content as well as by name: a symlink to the record, or an unedited copy under another name,
# passed the name check (the scripts/ round, chunk 3, lens 8, L7). An edited copy, which is how the
# lock-in job starts, is not the record and passes.
RECORD_BLOB="$(git rev-parse HEAD:scripts/hpc/calibration/study1_calibration.pbs 2>/dev/null || true)"
[ -z "$RECORD_BLOB" ] || [ "$(git hash-object "$PBS")" != "$RECORD_BLOB" ] || fail \
  "$PBS is study1_calibration.pbs, the 2026-08-22 record (job 989811), under another name; the
       lock-in gate refuses every record it produces. Name the lock-in job instead."

echo "=== pre-submit checks ==========================================="

# 1. The deploy guard. This is the one that matters: origin/main carried the
#    origin-restart fix only hours before this script existed, so a cluster
#    clone that has not been pulled is a live possibility.
git rev-parse --git-dir >/dev/null 2>&1 || fail "not a git repository: $REPO"
git merge-base --is-ancestor "$EXPECT_SHA" HEAD 2>/dev/null || fail \
  "HEAD ($(git rev-parse --short HEAD)) predates $EXPECT_SHA, the origin-restart fix.
       This clone would measure the SUPERSEDED sub-path construction.
       Fix: git fetch origin && git checkout main && git pull --ff-only"
#    The interpreter first, since the behavioural check below runs on it. Until 2026-10-22 that
#    check ran under `${PYTHON:-python3}` with no PYTHONPATH: on a host whose system python3 has
#    no numpy it failed as if the construction were superseded, and with another checkout's
#    editable venv it passed a superseded clone (the scripts/ round, chunk 3, lens 3, I7).
[ -x "$CAL_VENV/bin/python" ] || fail "no interpreter at $CAL_VENV/bin/python (run: uv sync)"
PYTHONPATH="$REPO/src" "$CAL_VENV/bin/python" -c 'import gcpsig, iisignature, numpy, sklearn' \
  2>/dev/null || fail "$CAL_VENV cannot import the package and its deps (run: uv sync)"
#    Behavioural, not a grep for a source line: that form went stale in silence
#    when 7330123 lifted the construction into paths/transforms.py, and cost
#    job 994638 a false FATAL on 2026-08-31. This asserts the property the
#    amendment restored, which survives any refactor that keeps the semantics,
#    on this clone's code. Its statuses are ones Python never uses for itself:
#    3 if gcpsig imports from anywhere else, which this script exits 3 on, and 5
#    for the superseded construction, which it exits 1 on. Any other status is a
#    guard that did not run (a crash is Python's 1), and exits 4: until lens 8
#    (L6) a crash read as the superseded construction, the job-994638 class of
#    false FATAL, and until lens 7 (V3) so did another tree's code.
set +e
PYTHONPATH="$REPO/src" "$CAL_VENV/bin/python" - "$REPO/src" <<'PYEOF'
import os
import sys

import gcpsig

if not os.path.realpath(gcpsig.__file__).startswith(os.path.realpath(sys.argv[1]) + os.sep):
    print(f"  gcpsig imports from {gcpsig.__file__}, not {sys.argv[1]}")
    sys.exit(3)

import numpy as np

from gcpsig.paths.features import subpath_expected_signature

net = np.random.default_rng(0).standard_normal(900)
TAU = 3
base = subpath_expected_signature(net, tau=TAU, depth=4)
perturbed = net.copy()
perturbed[0::TAU] += 5.0
moved = subpath_expected_signature(perturbed, tau=TAU, depth=4)
delta = float(np.abs(base - moved).max())
print(f"  origin-restart: max|delta| = {delta:.4g} (need > 1.0)")
sys.exit(0 if delta > 1.0 else 5)
PYEOF
GUARD=$?
set -e
case "$GUARD" in
  0) ;;
  3) echo "ERROR: the deploy guard did not read this clone's code; see the line above" >&2
     exit 3 ;;
  5) fail "the sub-path feature is invariant to each sub-window's first second —
       this clone computes the SUPERSEDED (pre-2026-08-19) construction" ;;
  *) echo "ERROR: the deploy guard did not run (status $GUARD); see the traceback above" >&2
     exit 4 ;;
esac
echo "  HEAD          : $(git rev-parse --short HEAD)  $(git log -1 --format=%s)"

# 2. A dirty tree means the artifacts cannot be attributed to a commit, which
#    for a pre-registered calibration is a provenance failure rather than an
#    inconvenience. Warn loudly; do not block (a stray editor file is common).
DIRTY="$(git status --porcelain | wc -l)"
if [ "$DIRTY" -ne 0 ]; then
  echo "  WARNING: $DIRTY modified/untracked path(s) — artifacts will not be"
  echo "           attributable to $(git rev-parse --short HEAD) alone:"
  git status --short | sed 's/^/             /'
fi

# 3. The interpreter, checked in step 1, since the behavioural guard runs on it.
echo "  python        : $($CAL_VENV/bin/python -V) at $CAL_VENV"

# 4. Existing checkpoints. The stages resume past these, which is the intended
#    behaviour on a resubmit and a silent no-op if it is not what you meant.
mkdir -p "$OUTDIR"
EXISTING="$(find "$OUTDIR" -maxdepth 1 -name '*.json' | wc -l)"
if [ "$EXISTING" -ne 0 ]; then
  echo "  NOTE: $EXISTING checkpoint(s) already in $OUTDIR — those stages will be"
  echo "        SKIPPED, not recomputed. Delete a file to force it to re-run:"
  find "$OUTDIR" -maxdepth 1 -name '*.json' -printf '          %f\n'
fi

echo "  queue         : parallel  ncpus=$NCPUS mem=$MEM walltime=$WALLTIME"
echo "  workers       : $WORKERS"
echo "  out-dir       : $OUTDIR"
echo "  job           : $PBS (its COST block is the estimate)"
echo "=================================================================="

if [ "${DRY_RUN:-0}" != "0" ]; then
  echo "DRY_RUN set — not submitting."
  exit 0
fi

JOBID=$(qsub \
  -P "$PROJECT" \
  -l "select=1:ncpus=$NCPUS:mem=$MEM" \
  -l "walltime=$WALLTIME" \
  -v "REPO=$REPO,OUTDIR=$OUTDIR,CAL_VENV=$CAL_VENV,WORKERS=$WORKERS,EXPECT_SHA=$EXPECT_SHA" \
  "$PBS")

echo "submitted: $JOBID"
# Beside the run's output, not in the tree: there it was untracked and unignored, and the dirty
# check above reported it on every submission after the first (lens 8, L7).
echo "$(date -Is)  $JOBID  HEAD=$(git rev-parse HEAD)  outdir=$OUTDIR" >> "$OUTDIR/submissions.log"
echo
echo "  watch:    qstat -f $JOBID | head -30"
echo "  progress: tail -f $OUTDIR/run.log"
echo "  collect:  rsync -av <cluster>:$OUTDIR/ ./results/event_set_calibration/"
echo
echo "Deliverables are the raw per-stage JSON plus run.log — ship those, not a"
echo "summary: the per-grid-point CIs, the both/A-only/P5-only/neither routing"
echo "counts and the threshold IQR are all needed for the diff against the"
echo "superseded run, and a prose digest drops them."
