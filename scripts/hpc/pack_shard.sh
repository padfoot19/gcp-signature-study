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
# PACK_MODULES_INIT is for the tests; a pbsdsh task never has it, and reads the system's.
modules_init=${PACK_MODULES_INIT:-/etc/profile.d/modules.sh}
if [ -r "$env_file" ]; then
  # Vanda's module init reads a variable it never sets (/etc/sysconfig/modules/init.sh, line 1:
  # ENABLE_LMOD, 2026-12-09), which under nounset ended every shard before it wrote an exit code.
  # The init, the env file and `module` run with nounset off.
  set +u
  # shellcheck disable=SC1090
  [ -f "$modules_init" ] && source "$modules_init"
  # shellcheck disable=SC1090
  source "$env_file"
  for m in ${LOAD_MODULES:-}; do module load "$m" > /dev/null 2>&1 || echo "shard: module $m did not load" >&2; done
  set -u
  export NCPUS="$ncpus"
  echo "shard: $# task(s) on $(hostname), $ncpus at a time"
  bash "$packer" "$task" "$logdir" "$@"
  rc=$?
else
  echo "shard: env file not readable: $env_file" >&2
fi
exit "$rc"
