#!/usr/bin/env bash
# Run the test suite at one commit on a Vanda free-queue node: the gate before a push.
#
#   scripts/hpc/gate/vanda_gate.sh [--wait] [--free] [--ncpus N] [--mem M] [--keep-tree] COMMIT [-- PYTEST ARGS ...]...
#   scripts/hpc/gate/vanda_gate.sh [--wait] [--free] [--ncpus N] [--mem M] [--keep-tree] --worktree [-- PYTEST ARGS ...]...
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
# The queue (the owner's decision of 2026-12-09): the job goes to the charged queue, `-q auto`,
# which routes it to batch_cpu, under the project VANDA_GATE_PROJECT (default CFP05-SF-180).
# On 2026-12-09 the free pool held 28-core gates queued over two hours ("Insufficient amount of
# resource: node_pool"). --free sends it to auto_free instead. The default project moved from
# personal-e1353371 to CFP05-SF-180 the same evening, at the owner's instruction: the personal
# budget refused a move into batch_cpu ("Required budget is not available").
#
# How: the commits since origin/main go in a bundle (Vanda's clone ~/gcpsig-gates came from GitHub,
# so it has origin/main), are fetched into that clone, and the commit is checked out in a fresh
# worktree under ~/gate/runs with the clone's data/ linked in. A clone whose origin/main is behind
# the local one lacks the bundle's basis: it fetches origin, and if the basis is still missing the
# launch is refused (exit 6; a bundle that does not verify with it present, 7). The clone's .venv
# runs the tests, so a commit whose uv.lock differs from the clone's is refused (exit 4). Each
# launch uploads to a staging directory of its own under ~/gate/incoming, removed on every exit
# path, so two launches at one commit cannot take each other's arguments. Runs older than 14 days
# are removed. Environment: VANDA_HOST (default e1353371@vanda.nus.edu.sg), VANDA_GATE_CLONE
# (default gcpsig-gates, under the remote home), GATE_RESULTS (local results root, default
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
QUEUE=charged
PROJECT=${VANDA_GATE_PROJECT:-CFP05-SF-180}
WORKTREE=0
KEEP_TREE=0
COMMIT=
here=$(cd "$(dirname "$0")" && pwd)

while [ $# -gt 0 ]; do
  case $1 in
    --wait) WAIT=1; shift ;;
    --free) QUEUE=free; shift ;;
    --ncpus) NCPUS=$2; shift 2 ;;
    --mem) MEM=$2; shift 2 ;;
    --worktree) WORKTREE=1; shift ;;
    --keep-tree) KEEP_TREE=1; shift ;;
    -h | --help) sed -n '2,31p' "$0"; exit 0 ;;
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
# The launch's own ref (Vanda's clone keeps refs/gate/<sha12>): a launch at the same commit must not
# lock it, or delete it on exit, while this one bundles it.
ref=refs/gate/$short-$$
tmp=$(mktemp -d)
stage=
cleanup() {
  git update-ref -d "$ref" 2> /dev/null || true
  rm -rf "$tmp"
  # A staging directory the submission did not reach; once it has, Vanda's side removes it.
  if [ -n "$stage" ]; then
    ssh -o BatchMode=yes -o ConnectTimeout=30 "$HOST" "rm -rf '$stage'" 2> /dev/null || true
  fi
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

# The launch's own staging directory, made atomically on Vanda. Until 2026-12-06 it was
# gate/incoming/<sha12>, shared by every launch at the commit: a second launch's args.1 replaced
# the first's (job 1708354 ran the second's pytest arguments), and the second then failed on
# `mv args.*`.
stamp=$(date +%Y%m%dT%H%M%S)
made=$(ssh -o BatchMode=yes "$HOST" \
  "mkdir -p gate/incoming gate/runs && mktemp -d \"\$HOME/gate/incoming/$short-$stamp-XXXXXX\"")
case $made in
  /*/gate/incoming/"$short-$stamp"-??????) stage=$made ;;
  *) echo "vanda_gate: $HOST made no staging directory (it answered '$made')" >&2; exit 1 ;;
esac
scp -q -o BatchMode=yes "$tmp"/gate.bundle "$tmp"/vanda_gate.pbs "$tmp"/args.* "$HOST:$stage/"

# On Vanda: fetch, check out, refuse a different lock, submit.
submitted=$(
  ssh -o BatchMode=yes "$HOST" bash -s -- \
    "$CLONE" "$short" "$sha" "$ref" "$NCPUS" "$MEM" "$KEEP_TREE" "$stage" "$QUEUE" "$PROJECT" << 'REMOTE'
set -euo pipefail
clone=$HOME/$1 short=$2 sha=$3 ref=$4 ncpus=$5 mem=$6 keep=$7 stage=$8 queue=$9 project=${10}
case $stage in
  "$HOME"/gate/incoming/"$short"-*) trap 'rm -rf "$stage"' EXIT ;;
  *) echo "vanda_gate: $stage is not a staging directory" >&2; exit 1 ;;
esac
cd "$clone"
find "$HOME/gate/runs" -mindepth 1 -maxdepth 1 -type d -mtime +14 -print0 |
  while IFS= read -r -d '' old; do
    git worktree remove --force "$old/tree" 2> /dev/null || true
    rm -rf "$old" || true # a launch alongside may be removing it too
  done
# A staging directory a day old belongs to a launch killed before its exit trap could run.
find "$HOME/gate/incoming" -mindepth 1 -maxdepth 1 -type d -mmin +1440 \
  -exec rm -rf {} + 2> /dev/null || true
git worktree prune
# A command walking every ref fails while another launch's `git worktree add` in this clone has
# its placeholder HEAD written (2026-12-06, a worktree caught mid-add, git 2.43.5: `bundle verify
# -q` exits 1 saying nothing, a fetch from the bundle exits 1), and a fetch fails while a launch at
# the same commit holds the ref it writes. Such a command is tried again before its failure counts.
again() {
  local i
  for i in 1 2 3 4; do "$@" 2> /dev/null && return 0; sleep 2; done
  "$@"
}
# The bundle's basis, its header's "-<oid>" lines (gitformat-bundle(5)), is on the local
# origin/main, which may be ahead of the clone's. Until 2026-12-06 that failed `bundle verify -q`,
# which on git 2.43.5 says nothing, and the launch exited 1 with no message. Now the clone fetches
# origin, and a basis still missing is refused by name.
lacking() {
  sed -n '/^$/q; s/^-\([0-9a-f]\{40,\}\).*/\1/p' "$stage/gate.bundle" |
    while read -r oid; do git cat-file -e "$oid^{commit}" 2> /dev/null || echo "$oid"; done
}
missing=$(lacking)
if [ -n "$missing" ]; then
  echo "vanda_gate: $clone lacks the bundle's basis $missing; fetching origin there" >&2
  again git fetch -q origin || true
  missing=$(lacking)
  if [ -n "$missing" ]; then
    echo "vanda_gate: REFUSED, $clone still lacks the bundle's basis $missing, a commit on the" \
      "local origin/main: push it to GitHub, or fetch it into $clone by hand" >&2
    exit 6
  fi
fi
if ! again git bundle verify -q "$stage/gate.bundle" > /dev/null; then
  echo "vanda_gate: the bundle does not verify in $clone, its basis present" >&2
  exit 7
fi
# When only the ref's update fails (a lock a crashed git left), the objects are stored: go on.
again git fetch -q "$stage/gate.bundle" "$ref:refs/gate/$short" || git cat-file -e "$sha^{commit}"
# Made atomically: a launch at the same commit within the same second takes the next second.
run=
for _ in 1 2 3 4 5; do
  next=$HOME/gate/runs/$short-$(date +%Y%m%dT%H%M%S)
  if mkdir "$next" 2> /dev/null; then run=$next; break; fi
  sleep 1
done
if [ -z "$run" ]; then echo "vanda_gate: no run directory could be made ($next)" >&2; exit 1; fi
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
case $queue in
  free) where=(-q auto_free) ;;
  charged) where=(-q auto -P "$project") ;;
  *) echo "vanda_gate: unknown queue $queue" >&2; exit 2 ;;
esac
job=$(qsub "${where[@]}" -l "select=1:ncpus=$ncpus:mem=$mem" -v "RUN=$run,REPO=$clone,KEEP_TREE=$keep" -o "$run/job.log" \
  "$run/vanda_gate.pbs")
echo "$job $run"
REMOTE
)
stage= # the submission's exit trap removed it on Vanda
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
