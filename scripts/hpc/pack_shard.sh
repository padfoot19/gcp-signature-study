#!/bin/bash
# ===========================================================================
# pack_shard.sh: one chunk of pack_multinode.pbs, run on its own node through `pbsdsh -n`.
#
# USAGE (launched by pack_multinode.pbs, not by hand):
#   pack_shard.sh ENV_FILE NCPUS PACKER TASK_SCRIPT LOGDIR INDEX [INDEX ...]
#   Sources ENV_FILE (the variables the job passed), loads LOAD_MODULES, sets NCPUS to the
#   chunk's cores, runs PACKER (pack_parallel.sh) over the indices into LOGDIR, and writes its
#   exit code to LOGDIR/rc, which the launcher reads.
# ===========================================================================
set -uo pipefail
[ $# -ge 6 ] || { echo "usage: pack_shard.sh ENV_FILE NCPUS PACKER TASK_SCRIPT LOGDIR INDEX..." >&2; exit 2; }
env_file=$1
ncpus=$2
packer=$3
task=$4
logdir=$5
shift 5
mkdir -p "$logdir"
rc=2
# The exit code reaches LOGDIR/rc however the shard ends, an abort included.
trap 'echo "$rc" > "$logdir/rc"' EXIT
# The node's login profile, as a login shell reads it: a pbsdsh task starts with almost no
# environment, and on Vanda /etc/profile.d/modules.sh alone gives a MODULEPATH without the
# EasyBuild tree (git/2.45.1-GCCcore-13.3.0 did not load; with /etc/profile it did, 2026-12-09).
# PACK_PROFILE is for the tests; a pbsdsh task never has it.
profile=${PACK_PROFILE:-/etc/profile}
if [ -r "$env_file" ]; then
  # Vanda's module init reads a variable it never sets (/etc/sysconfig/modules/init.sh, line 1:
  # ENABLE_LMOD, 2026-12-09), which under nounset ended every shard before it wrote an exit code.
  # The profile, the env file and `module` run with nounset off.
  set +u
  # shellcheck disable=SC1090
  [ -f "$profile" ] && source "$profile" > /dev/null
  # shellcheck disable=SC1090
  source "$env_file"
  for m in ${LOAD_MODULES:-}; do
    # A module the job asked for and did not get stops the shard before any task runs.
    module load "$m" > /dev/null 2>&1 || { echo "shard: module $m did not load" >&2; rc=4; exit 4; }
  done
  set -u
  export NCPUS="$ncpus"
  echo "shard: $# task(s) on $(hostname), $ncpus at a time"
  bash "$packer" "$task" "$logdir" "$@"
  rc=$?
else
  echo "shard: env file not readable: $env_file" >&2
fi
exit "$rc"
