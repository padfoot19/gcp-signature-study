#!/bin/bash
# ===========================================================================
# §6.6's partial-windows stage 2, the helper pack's task (2026-11-23, the owner's decision): which
# indices a fourth pack may run beside the three packs of study1_phase4_partial_windows_stage2_atlas.pbs.
#
# WHY. On Atlas a task took a median 10.8, 15.0 and 9.7 h in packs 0, 1 and 2, so pack 1 would need
# about 210 of its 240 h walltime (docs/preregistration_design_notes.md, 2026-11-13, stage 2). Once
# a parallel slot frees, a helper pack runs pack 1's tasks from the top of its list down, and
# reruns the tasks packs 0 and 2 have tried and failed.
#
# WHAT. Run by pack_parallel.sh as its TASK_SCRIPT, once an index, with PBS_ARRAY_INDEX set. It
# decides whether this index is the helper's to run, and if so runs the unchanged stage-2 job file
# (STAGE2_TASK), whose guards, driver and record are exactly the packs'. It writes nothing of its
# own. A skipped index exits 0 with one line saying why.
#   - An index any pack's exits.txt records with a non-zero exit runs: that pack tried it and
#     failed, and will not return to it.
#   - Any other index of pack 0 or pack 2 (line 1 or 3 of PACKS) is skipped. A task the pack is
#     still running, or has not reached, has no line, so the helper never runs it beside the pack.
#   - Any other index of pack 1 (line 2, ascending) is left to pack 1 if pack 1 has started it (the
#     packer creates pack_1/task_<i>.out as a task starts). Otherwise it runs only if at least MARGIN of
#     pack 1's indices below it are still unstarted. Pack 1 starts about 24 tasks every 15 h, so
#     with MARGIN=36 (one and a half rounds) it reaches such an index only after the helper's run of
#     it has ended. The two never compute one task at once. If they did, the driver's exclusive
#     write would refuse the second record, wasting a task but not corrupting one.
# The helper's list is pack 0's and pack 2's indices, then pack 1's in descending order. Its own
# log directory must not be PACK_LOGS: the packer empties exits.txt in the directory it is given.
#
# SUBMIT beside the three packs, from $OUT, so it starts only once the L2 finalize has started:
#   (cd $OUT && { sed -n 1p packs.txt; sed -n 3p packs.txt; sed -n 2p packs.txt | tr ' ' '\n' \
#     | grep . | sort -rn; } | tr '\n' ' ' > packs_helper.txt; echo >> packs_helper.txt)
#   V=PACKER=$PK/pack_parallel.sh,TASK_SCRIPT=$OUT/study1_phase4_partial_windows_stage2_helper.sh
#   V=$V,STAGE2_TASK=$OUT/study1_phase4_partial_windows_stage2_atlas.pbs,PACKS=$OUT/packs.txt
#   V=$V,PACK_LOGS=$OUT/packs,PACK_FILE=$OUT/packs_helper.txt,LOGDIR=$OUT/packs_helper
#   V=$V,REPO=$HOME/gcpsig-pw,OUTDIR=$OUT,CAL_VENV=$HOME/gcpsig-mm,EXTRA_PYTHONPATH=$HOME/p4ctl-extra
#   qsub -q parallel -l select=1:ncpus=24:mem=56gb -l walltime=240:00:00 -N s1pwst2h \
#     -W depend=after:<the L2 finalize> -v "$V" "$PK/pack_parallel.pbs"
# ===========================================================================
set -uo pipefail
# Usage errors exit 2, as the packer's do; `${VAR:?}` exits 1, the code for a failed task.
for var in PBS_ARRAY_INDEX STAGE2_TASK PACKS PACK_LOGS; do
  [ -n "${!var:-}" ] || { echo "helper: $var not set" >&2; exit 2; }
done
MARGIN="${HELPER_MARGIN:-36}"
i=$PBS_ARRAY_INDEX
case "$i" in '' | *[!0-9]*) echo "helper: index '$i' is not a number" >&2; exit 2 ;; esac
[ -r "$PACKS" ] || { echo "helper: cannot read $PACKS" >&2; exit 2; }
for k in 0 1 2; do
  # shellcheck disable=SC2046  # the line is a space-separated list of indices
  set -- $(sed -n "$((k + 1))p" "$PACKS")
  for j in "$@"; do
    [ "$j" = "$i" ] || continue
    if awk -v i="$i" '$1 == i && $2 != 0 { f = 1 } END { exit !f }' \
      "$PACK_LOGS/pack_$k/exits.txt" 2>/dev/null; then
      echo "helper: task $i failed in pack $k; rerunning it"
      exec bash "$STAGE2_TASK"
    fi
    if [ "$k" != 1 ]; then
      echo "helper: task $i is pack $k's and has not failed there; skipped"
      exit 0
    fi
    if [ -e "$PACK_LOGS/pack_1/task_$i.out" ]; then
      echo "helper: task $i was started by pack 1; left to it"
      exit 0
    fi
    ahead=0
    for m in "$@"; do
      [ "$m" -lt "$i" ] || break
      [ -e "$PACK_LOGS/pack_1/task_$m.out" ] || ahead=$((ahead + 1))
    done
    if [ "$ahead" -lt "$MARGIN" ]; then
      echo "helper: task $i has $ahead of pack 1's tasks unstarted below it (< $MARGIN); left to pack 1"
      exit 0
    fi
    exec bash "$STAGE2_TASK"
  done
done
echo "helper: index $i is in no pack of $PACKS" >&2
exit 2
