# Sourced by the [G-2] split's plan job and sizing task (2026-12-12). It applies the committed
# check job's own pin, clean-tree and import-root guards and environment, read VERBATIM from
# that job file, so the split runs exactly what the single job would have run, from the same tree.
set -euo pipefail
: "${REPO:?}" "${VENV:?}" "${OUTDIR:?}"
JOBFILE="$REPO/scripts/hpc/calibration/study1_polynomial_feature_check_vanda.pbs"
defs=$(sed -n '/^PRECOMMIT_SHA=/,/study1_tree_power.py)$/p' "$JOBFILE")
grep -q '^PRECOMMIT_SHA="[0-9a-f]*"$' <<< "$defs" || { echo "FATAL: no pin in $JOBFILE"; exit 3; }
eval "$defs"
command -v git > /dev/null || module load git/2.45.1-GCCcore-13.3.0
command -v git > /dev/null || { echo "FATAL: no git on this node"; exit 3; }
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$REPO/src"
PY="$VENV/bin/python"
cd "$REPO"
git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD || { echo "FATAL: HEAD does not contain $PRECOMMIT_SHA"; exit 3; }
if ! git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER" "${DEPS[@]}" || ! git diff --quiet HEAD -- src "$DRIVER" "${DEPS[@]}" \
   || [ -n "$(git status --porcelain --untracked-files=all -- src "$DRIVER" "${DEPS[@]}")" ]; then
  echo "FATAL: src/, $DRIVER or a script it imports differs from $PRECOMMIT_SHA"; exit 3
fi
"$PY" -c "import os, sys, gcpsig; sys.exit(0 if os.path.realpath(gcpsig.__file__).startswith(os.path.realpath('$REPO/src') + os.sep) else 1)" \
  || { echo "FATAL: gcpsig does not resolve to this clone"; exit 3; }
PDIR="$OUTDIR/period_battery"
mkdir -p "$OUTDIR/logs"
