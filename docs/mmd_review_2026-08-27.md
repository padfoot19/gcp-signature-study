# `src/gcpsig/mmd/` review round — 2026-08-27

Surface: `src/gcpsig/mmd/` (738 src lines) + `tests/mmd/` (838). Review branch
`review/study1-mmd` (commit `3887706`), built from `aac943c`; `main` at `7be2a57`.
No split needed — 1,705 lines against an 8,000-line budget.

Instruments: the mutation harness (123 mutants, run twice — see §2), plus the claims and
commitments lenses run inline against `main`.

## 0. Summary

This is the surface CLAUDE.md's locked test specification actually rests on: the unbiased
MMD² estimator, the linear and RBF kernels with σ from the median heuristic, and the
B = 10,000 permutation calibration. A defect here does not break a feature — it changes
every p-value the project reports.

**The code is correct.** Everything checkable was checked and held, including two claims
verified by *measurement* rather than by the inspection `test_provenance_audit.md` §12.1
used. **The tests are where the round found its findings**, and the sharpest one is that
the whole suite cannot distinguish the RBF kernel from a version that ignores σ entirely.

Two substantive findings (§1), four narrower ones (§3), four claims confirmed (§4).

## 1. Tier 0 — substantive

### F1. Nothing in the suite tests that the RBF kernel depends on σ  `[M][V]`

`kernels.py:147` computes `np.exp(-sq / (2.0 * sigma * sigma))`. Two mutants collapse that
bandwidth to the constant `2.0`:

    2.0 * sigma * sigma  ->  2.0 * sigma / sigma
    2.0 * sigma * sigma  ->  (2.0 / sigma) * sigma

Both survived the mutation campaign **and** the broad re-check against all 16 test files
that import `gcpsig.mmd`. Verified directly:

    82 passed in 82.47s   # tests/mmd + supervised/test_test_a + study2/sweep/test_statistic,
                          # with the bandwidth replaced by the constant 2.0

`rbf_gram(X, Y, σ)` then returns the identical matrix for σ = 0.1, 1.0 and 10.0.

**Why this one matters more than its size.** σ is not a free parameter here — it is
pre-registered. `pre_registration.md` §6.1 fixes "σ from median heuristic" and makes the RBF
result the robustness check beside the linear headline; §6.7 makes the **RBF joint the
headline** for Phase 5. `median_heuristic_sigma` is carefully written and separately tested,
and then its output flows into a kernel no test holds to account for using it. A bandwidth
error — a dropped factor of 2, a σ vs σ² confusion, exactly the class §12.1 caught in the
median heuristic itself — would move every RBF p-value in both studies and no test would
notice.

**Fix:** assert the kernel's response to σ, not merely its shape. Two properties pin it
without pinning a magic number: `rbf_gram(X, Y, σ)[i,j] == exp(-‖xi-yj‖²/(2σ²))` against a
hand-computed value, and monotonicity — a larger σ gives a larger off-diagonal entry.

### F2. Phase 5 produces a pre-registered permutation verdict with no B-floor enforcement  `[M][V]`

`network/phase5.py` calls `permutation_test` at lines 240, 315, 323 and 324, and guards only
`if B < 1` (line 286). It never imports `require_prereg_permutations`.

`pre_registration.md` §6.7 is explicit: *"Apply the same MMD framework (B = 10,000
permutations)"*, and it makes Phase 5 report per-summary and joint p-values. `run_phase5`'s
own docstring says "Production uses `10_000` (§6.7 / Appendix A); tests may use `1_000`" — a
documented convention with nothing enforcing it, which is verbatim the situation
`require_prereg_permutations` was written for: *"Pinning a constant and enforcing it are
different acts."*

**This is the same shape the registry already corrected once.** `commitment_registry.yaml`
`s1-permutation-count` records that the 2026-07-29 enforcement covered Study 2 only, and that
on 2026-08-05 an external review found "Study 1's own pre-registered permutation tests —
`run_test_a`, `run_test_b`, `run_test_d` — still guarded only `B < 1`, so the confirmatory
study was the one place the floor was NOT enforced." That correction enumerated Study 1's
permutation tests and **missed §6.7**. `wired_into` still lists five files, none of them
Phase 5.

**Dependents checked:** `grep -rn "run_phase5" src/ tests/ scripts/`

* `src/gcpsig/controls/runners/power_sweep.py:1546, 1608` — calibration
* `src/gcpsig/controls/runners/uniformity.py:555` — calibration
* `tests/network/test_phase5.py` — 9 call sites at B = 100/200
* `tests/controls/runners/test_event_set_calibration.py:298, 928` — reference comparisons

All are legitimate sub-floor callers and would take `exploratory_reason=...`, exactly as
`test_a/b/d`'s callers did. No test currently asserts a sub-floor Phase-5 run is rejected;
the only B guard exercised is `B=0`.

**Prediction (pre-committed):** adding the guard to `run_phase5` makes
`tests/network/test_phase5.py` fail at its 9 sub-floor sites and passes once each is marked.

## 2. The re-check earned its cost — 7 of 28 "survivors" were artifacts

The campaign ran 123 mutants under **mirror selection**, which the harness's own docstring
calls an upper bound on weakness: the mirror for `permutation.py` is `test_permutation.py`,
so `test_prereg_permutations.py` — the file that tests the B floor — never ran.

| pass | killed | survived |
|---|---|---|
| mirror selection | 95 | 28 |
| re-check, all 16 mmd-consuming test files | +7 | **21** |

All three `require_prereg_permutations` mutants — including `is not None` -> `is None`, which
*inverts the escape hatch* and disables the floor entirely — were killed on re-check. **The
B-floor guard is well tested.** Reporting the mirror result would have produced three false
findings about the project's most carefully built guard.

## 3. Tier 1 — narrower findings

| # | finding | evidence |
|---|---|---|
| F3 | `_validate_sample`'s `n < 1` and `d < 1` guards are untested at every call site (5 surviving mutants, `kernels.py:47,49`). With the `n < 1` guard dead, `linear_gram`/`rbf_gram` silently return `(0, m)` arrays and **`median_heuristic_sigma` returns a plausible σ (2.03) computed from one sample alone** — a silent wrong number, not a crash. `linear_mmd_squared` still raises, but from a *second* guard of the same exception type, so a `pytest.raises(ValueError)` there passes with the first guard removed. `testing_instructions.md` §2.5 and §2.6 together. | `[M][V]` |
| F4 | `median_heuristic_sigma`'s documented fallback is unpinned in value and in boundary: `1.0` -> `1.1` survives, so nothing checks the docstring's "Falls back to `1.0`"; `n_z < 2` -> `<= 2` and `2` -> `1`/`3` all survive, so the two-point boundary is untested on both sides. | `[M]` |
| F5 | `PermutationResult`'s dataclass contract is unpinned — `frozen=True` -> `False` and `eq=False` -> `True` both survive. The `eq=False` is deliberate and load-bearing (the dataclass holds a numpy array, so a generated `__eq__` raises "truth value of an array is ambiguous"), and nothing records that in a test. | `[M]` |
| F6 | `unbiased_mmd_squared_from_grams` rejecting `n = 1` is untested: `n < 2` -> `n < 1` survives. Tests do exercise `n = 2` (the `<= 2` and `2 -> 3` mutants were killed), so only the `n = 1` side is open. With the mutant, the estimator returns `nan` from `0/0` instead of raising. | `[M]` |

**Equivalent mutants, not findings.** `statistic.py:71,72` mutate `K_xx.shape[0]` to
`shape[1]`/`shape[-1]`. `_off_diagonal_sum` has already raised unless the matrix is square, so
these are provably output-identical and no test can kill them. Recorded so a future campaign
does not re-adjudicate them.

## 4. Claims verified — these are not findings

Recorded because a review that reports only defects gives no evidence it looked at the rest.

* **σ-invariance under permutation.** `median_heuristic_sigma`'s Notes claim computing σ once
  on `(X, Y)` equals recomputing per permutation. Measured over 200 permutations: **bit-identical
  every time**, max deviation `0.000e+00`. The harness's licence to fix σ once holds exactly.
* **Unbiasedness of the linear MMD².** §12.1 verified the formula against Gretton Lemma 6 by
  inspection. Measured instead, 6,000 replicates per cell, including unequal `n`, `m`:
  `(6,6,0.0) z=-0.34`, `(6,11,0.0) z=+0.08`, `(5,9,0.5) z=-0.88`, `(7,7,1.0) z=+0.05` — every
  cell within 1σ of `‖μx − μy‖²`.
* **The permutation engine.** Pools `Z`, shuffles, splits at `n`; `>=` for the tie rule;
  `(1 + #ge)/(B + 1)`. Matches Phipson & Smyth and §6.1. Fancy indexing copies, so the permuted
  views cannot alias the pooled array.
* **`require_prereg_permutations`.** Well tested — see §2.

## 5. Preconditions, computed before spending anything

`review-conformance` **did not fire**: every paper this surface cites (Gretton et al. 2012,
Chevyrev & Oberhauser 2022, Alden et al. 2025, Phipson & Smyth 2010) is already in
`test_provenance_audit.md` §12.1, and three of that table's rows are about this code
specifically. The retargeted "uncited method use" query returned nothing that is a published
method. `review-commitments` fired (pre-reg §6.1/§6.2 name the surface; third surface; an
amendment since) and produced F2.

## 6. What this round got wrong

Baseline to beat: 2 of 15 (13%) wrong findings on the `scripts/` generic pass.

* **Three findings were nearly filed against the B-floor guard** — the three
  `require_prereg_permutations` mutants that mirror selection reported as survivors. They were
  caught by following the harness's own re-check rule rather than by judgement. Had the round
  reported the mirror output directly, its three highest-profile findings would all have been
  false, and all against the one guard this project built most carefully. **The rule earned its
  place; the instinct to trust a green-looking table did not.**
* **One test file was excluded from the branch and it is the one that mattered most for §2**:
  `test_prereg_permutations.py` was dropped because it drags the Study-2 sweep engine into the
  closure. That is the right call for the *diff*, but it means the branch alone cannot show the
  B floor is tested. Recorded in the branch commit message so no reviewer reports it as a gap.
* **Process cost, not a finding:** two mutation runs were lost before this one — the first to a
  scratchpad wipe, the second to a workdir placed *inside* the repo, so `copytree` recursed into
  itself. The harness should refuse a workdir under `--repo`; noted, not fixed here.
