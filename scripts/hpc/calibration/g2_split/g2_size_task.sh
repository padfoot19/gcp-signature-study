#!/bin/bash
# [G-2] split, step 2 (2026-12-12): one period sizing task, PBS_ARRAY_INDEX, run by the packer.
# The command is the check job's own sizing command, verbatim, with its time and log files.
source "$SPLIT/g2_guard.sh"
i="${PBS_ARRAY_INDEX:?}"
[[ "$i" =~ ^[0-9]+$ ]] || { echo "FATAL: index $i"; exit 2; }
echo "size $i on $(hostname) $(date -Is)"
/usr/bin/time -v -o "$OUTDIR/logs/period_size_$i.time" "$PY" "$PB" task --plan "$PDIR/plan.json" \
  --part size --index "$i" --out "$PDIR/sizing" > "$OUTDIR/logs/period_size_$i.log" 2>&1
