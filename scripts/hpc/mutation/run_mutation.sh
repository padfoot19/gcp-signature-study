#!/usr/bin/env bash
# ===========================================================================
# Submit one phase of the mutation campaign as a PBS job array.
#
#   ./scripts/hpc/mutation/run_mutation.sh <phase> [nshards]
#
#   phase   timeouts | uncapped | reached | fullsuite   (see README.md)
#   nshards number of array subjobs (default per phase: timeouts 24, uncapped 12,
#           fullsuite 96)
#
# Reads $OUTDIR (default /hpctmp/$USER/mutation), which must already hold the
# phase files written by prepare_phases.py and a copy of cov/covmap.json.
# ===========================================================================
set -euo pipefail

PHASE="${1:-}"
NSHARDS="${2:-12}"

case "$PHASE" in
  timeouts|uncapped|reached|fullsuite) ;;
  *)
    echo "usage: $0 <timeouts|uncapped|reached|fullsuite> [nshards]" >&2
    exit 2
    ;;
esac

REPO="${REPO:-$HOME/gcp-signature-reanalysis}"
# The checkout whose harness runs, if not REPO's own — mutation_slice.pbs, and README's
# "The owed re-run".
HARNESS="${HARNESS:-$REPO}"
OUTDIR="${OUTDIR:-/hpctmp/$USER/mutation}"
# Not `${VENV:-…}`: ~/.bashrc exports VENV for the GDELT work, and falling back to it
# reintroduced the no-pytest interpreter MUT_VENV exists to avoid (mutation_slice.pbs).
MUT_VENV="${MUT_VENV:-$REPO/.venv}"
# Passed on the command line so a deployed tag needs no edit to its PBS header.
PROJECT="${PROJECT:-gcp_gdelt_probe}"

# Memory is the scheduling bottleneck here, so it is sized from measurement
# rather than rounded up "to be safe" — an oversized request just queues longer.
# Worst measured peak RSS for a single pytest process is 840 MB (the whole
# tests/study2/gdelt/l2 directory); the covering-test subsets these phases run
# are smaller. `fullsuite` runs the entire suite in one process, so it gets
# headroom and a longer wall clock.
#
# Every phase is ncpus=1 because run_slice.py is sequential within a shard, which
# also puts all of them on `serial` — max 1 cpu / 15 gb / 720 h, and the queue
# that actually schedules on this cluster.
case "$PHASE" in
  timeouts)  MEM="${MEM:-4gb}";  WALL="${WALL:-24:00:00}"; DEF_SHARDS=24 ;;
  uncapped)  MEM="${MEM:-4gb}";  WALL="${WALL:-24:00:00}"; DEF_SHARDS=12 ;;
  reached)   MEM="${MEM:-4gb}";  WALL="${WALL:-48:00:00}"; DEF_SHARDS=24 ;;
  # fullsuite sizing is walltime-bound, not memory-bound. Every input is a
  # KNOWN survivor, so `-x` early-exit helps less than usual and the per-mutant
  # cap (14400s) is the number that matters: 96 shards x 21 mutants x 4h = 84h
  # worst case, inside a 120h walltime. The earlier 48/72h default was 164h of
  # work in a 72h window — shards would have been killed mid-flight.
  fullsuite) MEM="${MEM:-8gb}";  WALL="${WALL:-120:00:00}"; DEF_SHARDS=96 ;;
esac
[[ -n "${2:-}" ]] || NSHARDS="$DEF_SHARDS"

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
echo "request : serial, ncpus=1, mem=$MEM, walltime=$WALL"
echo "outdir  : $OUTDIR"

mkdir -p "$OUTDIR/logs" "$OUTDIR/results" "$OUTDIR/shards"

JOBID=$(qsub \
  -P "$PROJECT" \
  -q serial \
  -l "select=1:ncpus=1:mem=$MEM" \
  -l "walltime=$WALL" \
  -J "0-$((NSHARDS - 1))" \
  -N "mut_${PHASE}" \
  -o "$OUTDIR/logs/" \
  -v "REPO=$REPO,HARNESS=$HARNESS,OUTDIR=$OUTDIR,PHASE=$PHASE,NSHARDS=$NSHARDS,MUT_VENV=$MUT_VENV" \
  "$HARNESS/scripts/hpc/mutation/mutation_slice.pbs")

echo "submitted: $JOBID"
echo
echo "  qstat -t ${JOBID%%.*}          # per-subjob status"
echo "  tail -f $OUTDIR/logs/*         # progress"
echo "  cat $OUTDIR/results/${PHASE}_*.jsonl | wc -l   # mutants decided so far"
echo
echo "When every phase has finished, copy timeouts_* and uncapped_* into"
echo "~/gcpsig-review/hpc_results/ and fullsuite_* into ~/gcpsig-review/fullsuite/"
echo "(README.md, 'Merging back'), then: python scripts/mutation/final_report.py ~/gcpsig-review"
