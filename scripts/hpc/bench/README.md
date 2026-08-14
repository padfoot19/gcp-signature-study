# Full-scale sweep cost measurement

The numbers a compute allocation is granted on should be measured at the scale the work
actually runs at, on hardware of the class it will run on. Until this job runs, they are
neither: every per-configuration cost in the request is extrapolated from `n ≤ 80,000` on a
WSL2 laptop, taken while per-bin cost was **still climbing with n**.

## Run the smoke first

```bash
qsub -P <code> -v REPO=$HOME/gcp-signature-reanalysis,QUICK=1 sweep_scale.pbs
```

~2 minutes. It proves the environment imports, the phases run, and the JSON lands. Only
then submit the real one:

```bash
qsub -P <code> -v REPO=$HOME/gcp-signature-reanalysis sweep_scale.pbs
```

**Not on atlas8/atlas9.** Those are shared login nodes; this allocates up to ~40 GB and
saturates a core for tens of minutes.

## What it measures, and why each phase exists

| phase | why it cannot be measured on a development machine |
|---|---|
| **aggregate, `current` kernel** | Needs `3 × n × d × 8 B ≈ 12.8 GB` live — the permuted copy, the full `(n, d)` cumsum, and the object array. A 7 GB laptop cannot hold it, so its full-scale cost has only ever been extrapolated. |
| **aggregate, `lean` kernel** | Fits anywhere, but is only meaningful *beside* the current kernel at the same n. |
| **correlation-structure arm** | The per-bin object is an `(n_egg, n_egg)` matrix, not a 1364-vector: ~13 GB for the stack at `n_egg = 65`, ~40 GB through the current kernel. Never measured at full scale at all — and its configuration count is the least pinned line in the budget. |
| **φ shared-draw equivalence** | `docs/optimization_ledger.md` row 13 records ≤ULP agreement on the statistic and ~1e-12 on standardised `Z`, at **fixture scale only**, on a prefix sum 130× shorter than production. The row flags this as its own open caveat. |

Each phase runs in a **fresh child process**, so `ru_maxrss` is that phase's own peak and
not the high-water mark of everything before it. A phase that OOMs is recorded as
`"failed": true` with its exit code rather than taking the job down — an unaffordable phase
is a finding.

## Reading the output

`core_hr_B10k` is the headline: seconds per whole-curve draw × 10,000 draws, in core-hours.
That is one configuration's cost for the **entire 80-point grid**, because one draw yields
the whole k-curve by prefix sum. Multiply by the configuration count, then by ~2 for the
time-split's two halves.

`ns_per_bin` is the diagnostic. If it is still rising between the largest two `n`, the cost
has not reached its asymptote and any extrapolation beyond the measured point is a floor,
not an estimate — which is exactly the failure this job exists to correct.

## Then

Fold the numbers into a dated section of `docs/study2_sweep_diagnostics.md` (per the
measurement-record rule: a measured run that steers a decision is recorded there, not only
in a commit message), and into the allocation request. If the `lean` kernel confirms its
advantage at scale, it belongs in `engine.py` with an `optimization_ledger.md` row — it is
not a micro-optimisation but the removal of an asymptotically unnecessary `O(n·d)` write.
