# Study-1 analysis environment on NUS Atlas (`~/gcpsig-mm`) — for the §9 calibration

The §9 calibration needs the full analysis stack, not just the data layer, and
`scikit-learn` hits the same wall as `pyarrow`: no wheel for glibc 2.17, and its
source build wants Cython, meson-python and C++17 that gcc 4.8.5 cannot supply.
There is no partial-run escape either — `event_set_calibration.py:135` imports
Test C at module load, so *every* stage needs `sklearn`, not only `testc-floor`.

Two traps here, both hit on 2026-08-22:

- **The `anaconda3` module is conda 4.3.34 on Python 3.6.1 (2017).** It will not
  resolve a modern environment. `miniconda/4.12` is the newest module and is what
  the acquisition block above uses; for the analysis stack, **micromamba** is
  simpler — a static binary, so the glibc floor does not apply to the installer
  itself.
- **Pin the BLAS.** conda-forge will otherwise serve MKL where the PyPI wheels use
  OpenBLAS, and a different backend can move floating-point results in the last
  bits — enough to shift a permutation p-value across a threshold.

```bash
# micromamba: one static binary, no glibc constraint
curl -sSL https://micro.mamba.pm/api/micromamba/linux-64/latest -o /tmp/mm.tar.bz2
tar -xjf /tmp/mm.tar.bz2 -C /tmp bin/micromamba
mkdir -p ~/.local/bin && cp /tmp/bin/micromamba ~/.local/bin/ && chmod +x ~/.local/bin/micromamba

# Versions pinned to uv.lock. As with the acquisition env: do NOT drop the pins.
export MAMBA_ROOT_PREFIX=$HOME/micromamba
~/.local/bin/micromamba create -y -p ~/gcpsig-mm -c conda-forge \
    python=3.11 numpy=2.4.6 scipy=1.17.1 pandas=3.0.3 pyarrow=24.0.0 \
    scikit-learn=1.8.0 "libblas=*=*openblas" pytest setuptools pip

# iisignature is not on conda-forge; the conda-forge toolchain builds it fine.
~/gcpsig-mm/bin/pip install "iisignature==0.24"
~/gcpsig-mm/bin/pip install --no-deps -e ~/gcp-signature-reanalysis
```

**Then verify it computes the same numbers — do not skip this.** Matching version
strings is not the same claim as matching results, and §9 outputs feed locked
values. `numeric_probe.py` walks the calibration's real numeric path (§5.1
sub-path signature → linear and RBF MMD² → permutation null at `RNG_SEED`) and
compares arrays by SHA-256 of their bytes, so agreement is bitwise:

```bash
# run in BOTH environments and diff the output line for line
~/gcpsig-mm/bin/python scripts/hpc/calibration/numeric_probe.py
```

The 2026-08-22 result was identical on all six quantities against the development
machine — recorded, with what it does and does not establish, in
`docs/phase6_diagnostics.md`. The BLAS *label* differs between the two
(`scipy-openblas` vs `blas`); the numbers do not.

**The §9 lock-in run is `scripts/hpc/lockin/study1_event_set_calibration.pbs`**, on Vanda, one step a
job, submitted after R by the commands in its header.

To submit any other §9 job to Atlas (`PBS` names it; the wrapper refuses the lock-in job, and
`study1_calibration.pbs`, the record of job 989811, whose counts are under today's floors and
which writes no verdicts — review, chunk 4, S2):

```bash
PBS=<job> CAL_VENV=$HOME/gcpsig-mm DRY_RUN=1 ./scripts/hpc/calibration/run_calibration.sh  # checks only
PBS=<job> CAL_VENV=$HOME/gcpsig-mm ./scripts/hpc/calibration/run_calibration.sh            # submit
```

`CAL_VENV`, not `VENV`: the login profile exports `VENV=$HOME/gcpsig-env` for the
acquisition work, and `qsub -v` is applied *before* the job shell sources
`~/.bashrc`, so a variable named `VENV` is silently overwritten inside the job.
That collision already cost one campaign — see the note in
`scripts/hpc/mutation/mutation_slice.pbs`.
