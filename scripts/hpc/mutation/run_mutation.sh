#!/usr/bin/env bash
# ===========================================================================
# Submit one phase of the mutation campaign as a PBS job array.
#
#   ./scripts/hpc/mutation/run_mutation.sh <phase> [nshards]
#
#   phase   timeouts | uncapped | fullsuite   (see README.md)
#   nshards number of array subjobs (default 12)
#
# Reads $OUTDIR (default /hpctmp/$USER/mutation), which must already hold the
# phase files written by prepare_phases.py and a copy of cov/covmap.json.
# ===========================================================================
set -euo pipefail

PHASE="${1:-}"
NSHARDS="${2:-12}"

case "$PHASE" in
  timeouts|uncapped|fullsuite) ;;
  *)
    echo "usage: $0 <timeouts|uncapped|fullsuite> [nshards]" >&2
    exit 2
    ;;
esac

REPO="${REPO:-$HOME/gcp-signature-reanalysis}"
OUTDIR="${OUTDIR:-/hpctmp/$USER/mutation}"
VENV="${VENV:-$REPO/.venv}"
# Passed on the command line so a deployed tag needs no edit to its PBS header.
PROJECT="${PROJECT:-gcp_gdelt_probe}"

MUTANTS="$OUTDIR/phase_${PHASE}.jsonl"
if [[ ! -f "$MUTANTS" ]]; then
  echo "missing $MUTANTS" >&2
  echo "run: python scripts/hpc/mutation/prepare_phases.py ~/gcpsig-review $OUTDIR" >&2
  exit 3
fi

# fullsuite is the only phase that does not consult the coverage map, so it is
# also the only one that can run without it.
if [[ "$PHASE" != "fullsuite" && ! -f "$OUTDIR/cov/covmap.json" ]]; then
  echo "missing $OUTDIR/cov/covmap.json — copy it from ~/gcpsig-review/cov" >&2
  exit 3
fi

N=$(wc -l < "$MUTANTS")
echo "phase   : $PHASE"
echo "mutants : $N"
echo "shards  : $NSHARDS  (~$(( (N + NSHARDS - 1) / NSHARDS )) per subjob)"
echo "outdir  : $OUTDIR"

mkdir -p "$OUTDIR/logs" "$OUTDIR/results" "$OUTDIR/shards"

JOBID=$(qsub \
  -P "$PROJECT" \
  -J "0-$((NSHARDS - 1))" \
  -N "mut_${PHASE}" \
  -o "$OUTDIR/logs/" \
  -v "REPO=$REPO,OUTDIR=$OUTDIR,PHASE=$PHASE,NSHARDS=$NSHARDS,VENV=$VENV" \
  "$REPO/scripts/hpc/mutation/mutation_slice.pbs")

echo "submitted: $JOBID"
echo
echo "  qstat -t ${JOBID%%.*}          # per-subjob status"
echo "  tail -f $OUTDIR/logs/*         # progress"
echo "  cat $OUTDIR/results/${PHASE}_*.jsonl | wc -l   # mutants decided so far"
echo
echo "When every phase has finished, copy \$OUTDIR/results/*.jsonl into"
echo "~/gcpsig-review/ and re-run: python scripts/mutation/final_report.py ~/gcpsig-review"
