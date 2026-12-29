# Fact sheet: Chapter 2, Mathematical Background

This sheet covers what the chapter says about the project. The mathematics is stated with its references in the chapter, and `references.md` compares each cited statement with its source.

Sources read on 18 December 2026. The code files named below, and the sections of PR other than Appendix A, are the same at the registration commit `0ff8ad6b` and at `a9ae39b4`. The short names are explained in `README.md`.

## Statements about the project, and their sources

| Statement | Source |
|---|---|
| The path has 4 channels; the truncated signature has 340, 1364 and 5460 coordinates at depth 4, 5 and 6 | PR §5.1 step 4, §6.1; checked by `check_ch2_identities.py` |
| Level 5 holds 1024 of the 1364 coordinates | arithmetic, 4⁵ = 1024 |
| iisignature computes every signature of recorded data | PR §5.1, "How the feature is computed in the synthetic calibrations"; §6.1 step 1 |
| The lead-lag path of Morrill and others, lead block first, 2m + 1 points | PR §5.1 step 4; `src/gcpsig/paths/transforms.py`, `lead_lag` |
| Both transforms are applied to a scalar cumulative sum, giving a path in four dimensions | PR §5.1 steps 2 to 4 |
| The sum of squared increments sits in the antisymmetric lead-lag pair of level 2 | PR §5.1 (AM 2026-11-28, fourth entry); checked numerically |
| Level n is weighted by cⁿ, with no factorial | PR §6.1 step 2; `src/gcpsig/paths/signature.py`, `phi_scaled_signature` |
| c is chosen from a fixed grid by a calibration on synthetic data | PR §9.1 |
| A linear and a Gaussian kernel on the same feature vectors | PR §6.1 step 3 |
| The bandwidth is the median of the pairwise distances in the pooled sample | `src/gcpsig/mmd/kernels.py`, `median_heuristic_sigma` |
| The unbiased estimator of the squared MMD | `src/gcpsig/mmd/statistic.py`, module docstring |
| p = (1 + #{permuted ≥ observed})/(B + 1), with B = 10,000 | PR §6.1 steps 4 and 5; Appendix A |
| The level decomposition, and the single-step max-statistic over standardised level statistics | PR §6.2 (AM 2026-11-12, second entry, and 2026-11-13) |
| Whole windows are permuted; averaging over sub-paths does not affect the null | PR §5.1 |
| Several tests of one hypothesis combined by their smallest p | PR §2.2, §6.1, §6.6 |
| The unsupervised test is calibrated by shifting the event calendar | PR §2.2, §6.6 |
| Brownian closed forms are used as references for the signature code | `CLAUDE.md`, "Cross-validation strategy" |

## Checked numerically

`posthoc_2026-12-29/thesis_checks/check_ch2_identities.py` reads no data. All its checks pass:

- the dimensions 340, 1364 and 5460;
- the level-2 formula for piecewise-linear paths;
- the time-reversal formula;
- two instances of the shuffle identity;
- the proposition on the lead-lag path and quadratic variation, for every pair of coordinates, with the project's own `lead_lag`;
- on the 4-channel path, S^(2,4) − S^(4,2) = Σz² and S^(2,2) = (Σz)²/2;
- a Gaussian walk of duration T: level 2 is T/2 on the diagonal, and the level-4 coordinate (i, i, k, k) is T²/8 − T²/(12m).

The last formula is derived in the thesis and has no other source. A simulation of 400,000 walks agrees with it at m = 1, 2 and 4.

## A wrong citation in this repository

`src/gcpsig/paths/transforms.py` cites the lead-lag paper with the wrong authors and section. `references.md` gives the right ones. The file is frozen by the registration, so the comment stays as it is. No code depends on it.
