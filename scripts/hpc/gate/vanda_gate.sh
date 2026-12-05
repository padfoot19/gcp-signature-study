#!/usr/bin/env bash
# Run the test suite at one commit on a Vanda free-queue node: the gate before a push.
#
#   scripts/hpc/gate/vanda_gate.sh [--wait] [--ncpus N] [--mem M] [--keep-tree] COMMIT [-- PYTEST ARGS ...]...
#   scripts/hpc/gate/vanda_gate.sh [--wait] [--ncpus N] [--mem M] [--keep-tree] --worktree [-- PYTEST ARGS ...]...
#
# --worktree tests the working tree of the directory it is run from, as it is: tracked changes and
# new files, ignored files and .claude/ left out, snapshotted as a commit on no branch (a temporary
# index; the branch, the real index and the files are untouched). This is how a build agent runs its
# tests on Vanda while it codes. The job removes its checkout when it ends (--keep-tree keeps it);
# the logs stay, and --wait copies them back.
#
# Each "--" group after COMMIT is one pytest invocation in the same job; with none, the job runs
# `-m "not network"` under the commit's own configuration. --wait waits for the job, copies the
# results back and prints them, and exits with pytest's worst exit code; without it, the script
# prints the job id and the run's directory on Vanda.
#
# The owner's decisions of 2026-12-05: code may reach Vanda by git bundle, and a test cycle of 12 to
# 15 minutes there is acceptable. The free queue (auto_free) charges nothing.
#
# How: the commits since origin/main go in a bundle (Vanda's clone ~/gcpsig-gates came from GitHub,
# so it has origin/main), are fetched into that clone, and the commit is checked out in a fresh
# worktree under ~/gate/runs with the clone's data/ linked in. The clone's .venv runs the tests, so a
# commit whose uv.lock differs from the clone's is refused (exit 4). Runs older than 14 days are
# removed. Environment: VANDA_HOST (default e1353371@vanda.nus.edu.sg), VANDA_GATE_CLONE (default
# gcpsig-gates, under the remote home), GATE_RESULTS (local results root, default
# ~/.cache/gcpsig-gate).
#
# The body is one function, called on the last line: bash reads a script as it runs it, so an edit
# to this file during a --wait would otherwise change the run in progress (2026-12-06: it did, and
# the wait died with exit 127).
main() {
set -euo pipefail

HOST=${VANDA_HOST:-e1353371@vanda.nus.edu.sg}
CLONE=${VANDA_GATE_CLONE:-gcpsig-gates}
RESULTS=${GATE_RESULTS:-$HOME/.cache/gcpsig-gate}
# 28 cores: on 2026-12-06 the free pool's largest online node had 30 spare and the next two 28, and
# a 36-core request waited ("Insufficient amount of resource: node_pool").
NCPUS=28
MEM=48gb
WAIT=0
WORKTREE=0
KEEP_TREE=0
COMMIT=
here=$(cd "$(dirname "$0")" && pwd)

while [ $# -gt 0 ]; do
  case $1 in
    --wait) WAIT=1; shift ;;
    --ncpus) NCPUS=$2; shift 2 ;;
    --mem) MEM=$2; shift 2 ;;
    --worktree) WORKTREE=1; shift ;;
    --keep-tree) KEEP_TREE=1; shift ;;
    -h | --help) sed -n '2,27p' "$0"; exit 0 ;;
    --) break ;;
    -*) echo "vanda_gate: unknown option $1" >&2; exit 2 ;;
    *)
      if [ -n "$COMMIT" ]; then echo "vanda_gate: one commit only" >&2; exit 2; fi
      COMMIT=$1
      shift
      ;;
  esac
done
if [ "$WORKTREE" -eq 1 ] && [ -n "$COMMIT" ]; then
  echo "vanda_gate: --worktree or a commit, not both" >&2; exit 2
fi
if [ "$WORKTREE" -eq 0 ] && [ -z "$COMMIT" ]; then echo "vanda_gate: no commit given" >&2; exit 2; fi

if [ "$WORKTREE" -eq 1 ]; then
  # The working tree as a commit on no branch, through a copy of the index so nothing real moves.
  idx=$(mktemp)
  cp "$(git rev-parse --path-format=absolute --git-path index)" "$idx"
  GIT_INDEX_FILE=$idx git add -A -- . ':(exclude).claude'
  tree=$(GIT_INDEX_FILE=$idx git write-tree)
  rm -f "$idx"
  COMMIT=$(git commit-tree "$tree" -p HEAD -m "vanda_gate: the working tree on $(git rev-parse --short HEAD)")
fi
sha=$(git rev-parse --verify "${COMMIT}^{commit}")
short=${sha:0:12}
ref=refs/gate/$short
tmp=$(mktemp -d)
cleanup() {
  git update-ref -d "$ref" 2> /dev/null || true
  rm -rf "$tmp"
}
trap cleanup EXIT

# One pytest invocation an args file, one argument a line.
n=0
if [ $# -eq 0 ]; then
  n=1
  printf '%s\n' -m "not network" > "$tmp/args.1"
fi
while [ $# -gt 0 ]; do
  if [ "$1" != "--" ]; then echo "vanda_gate: expected -- before pytest arguments" >&2; exit 2; fi
  shift
  n=$((n + 1))
  : > "$tmp/args.$n"
  while [ $# -gt 0 ] && [ "$1" != "--" ]; do
    printf '%s\n' "$1" >> "$tmp/args.$n"
    shift
  done
done

# The bundle: the commits since origin/main, or the whole history if the commit is on it.
git update-ref "$ref" "$sha"
basis=$(git merge-base origin/main "$sha")
if [ "$basis" = "$sha" ]; then
  git bundle create "$tmp/gate.bundle" "$ref" 2> /dev/null
else
  git bundle create "$tmp/gate.bundle" "$ref" "^$basis" 2> /dev/null
fi
cp "$here/vanda_gate.pbs" "$tmp/"

stage="gate/incoming/$short"
ssh -o BatchMode=yes "$HOST" "mkdir -p '$stage' gate/runs"
scp -q -o BatchMode=yes "$tmp"/gate.bundle "$tmp"/vanda_gate.pbs "$tmp"/args.* "$HOST:$stage/"

# On Vanda: fetch, check out, refuse a different lock, submit.
submitted=$(
  ssh -o BatchMode=yes "$HOST" bash -s -- "$CLONE" "$short" "$sha" "$ref" "$NCPUS" "$MEM" "$KEEP_TREE" << 'REMOTE'
set -euo pipefail
clone=$HOME/$1 short=$2 sha=$3 ref=$4 ncpus=$5 mem=$6 keep=$7
stage=$HOME/gate/incoming/$short
cd "$clone"
find "$HOME/gate/runs" -mindepth 1 -maxdepth 1 -type d -mtime +14 -print0 |
  while IFS= read -r -d '' old; do
    git worktree remove --force "$old/tree" 2> /dev/null || true
    rm -rf "$old"
  done
git worktree prune
git bundle verify -q "$stage/gate.bundle" > /dev/null
git fetch -q "$stage/gate.bundle" "$ref:$ref"
run=$HOME/gate/runs/$short-$(date +%Y%m%dT%H%M%S)
mkdir -p "$run"
git worktree add -q --detach "$run/tree" "$sha"
if [ -e "$run/tree/data" ]; then
  echo "vanda_gate: the commit tracks data/; link its subdirectories by hand" >&2
  exit 5
fi
ln -s "$clone/data" "$run/tree/data"
if ! cmp -s "$run/tree/uv.lock" "$clone/uv.lock"; then
  echo "vanda_gate: REFUSED, uv.lock at $short differs from $clone's: sync a venv for it first" >&2
  exit 4
fi
mv "$stage"/args.* "$run/"
mv "$stage/vanda_gate.pbs" "$run/"
rm -rf "$stage"
job=$(qsub -l "select=1:ncpus=$ncpus:mem=$mem" -v "RUN=$run,REPO=$clone,KEEP_TREE=$keep" -o "$run/job.log" \
  "$run/vanda_gate.pbs")
echo "$job $run"
REMOTE
)
job=${submitted%% *}
run=${submitted#* }
echo "vanda_gate: $short submitted as $job, run directory $HOST:$run"
[ "$WAIT" -eq 1 ] || exit 0

# Wait, then bring the results back.
while :; do
  state=$(ssh -o BatchMode=yes "$HOST" "qstat -x -f '$job' 2> /dev/null | awk '/job_state/ {print \$3}'")
  [ "$state" = F ] && break
  sleep 30
done
out="$RESULTS/$(basename "$run")"
mkdir -p "$out"
scp -q -o BatchMode=yes "$HOST:$run/*.txt" "$HOST:$run/*.log" "$HOST:$run/*.xml" "$out/" 2> /dev/null || true
echo "vanda_gate: results in $out (full tracebacks in its pytest.N.log)"
cat "$out/node.txt" "$out/exit.txt" 2> /dev/null || true
for log in "$out"/pytest.*.log; do
  [ -e "$log" ] || continue
  grep -E "^(FAILED|ERROR) " "$log" | head -40 || true
  tail -n 1 "$log"
done
rc=$(sed -n 's/^rc=\([0-9]*\).*/\1/p' "$out/exit.txt" 2> /dev/null | tail -n 1)
exit "${rc:-3}"
}

main "$@"
