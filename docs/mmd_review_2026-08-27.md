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

**~~Equivalent mutants, not findings.~~ RETRACTED — see §6.** `statistic.py:71,72` mutate
`K_xx.shape[0]` / `K_yy.shape[0]` to `shape[1]`/`shape[-1]`. This document first called them
provably output-identical on the ground that `_off_diagonal_sum` has already raised unless the
matrix is square. It has **not**: it runs *after* both shapes are read. All four are real, all
four are now killed by the two non-square-block tests.

## 3b. Disposition — all six findings closed, 21 mutation survivors to 0

| | before | after |
|---|---|---|
| mutants generated | 123 | 118 (5 removed with dead code) |
| survivors, broad test set | **21** | **0** |

Seventeen were killed by new tests; four were **removed, not killed** — they lived on a branch
that no longer exists (below). The distinction matters: deleting code that mutants survive on
improves the number without improving the tests, and only the 17 are evidence of new coverage.

**F1** — `test_known_value` re-pinned at σ = 2, plus a parametrised closed-form sweep and a
monotonicity check. **F2** — the guard wired into `run_phase5` *and* `run_timing_archive_test`,
with every calibration and test caller marked; both mutation-checked two ways.

**F3** — the two `_validate_sample` guards exercised through `median_heuristic_sigma`, chosen
because it is the only entry point where the guard is the sole defence.

**F4 turned out to be dead code, not a missing test.** `if n_z < 2: return 1.0` in
`median_heuristic_sigma` is **unreachable** — `_validate_sample` requires a row of each of `X`
and `Y`, so `n_z ≥ 2` always — and also **redundant**: at `n_z = 1` the `σ ≤ 0 or non-finite`
test below already returns `1.0`, so removal is behaviour-preserving even if the validator were
relaxed. Four mutants lived there permanently, because no test can reach code no caller can
reach. Removed with the invariant documented, `Dependents checked:` across all 27 references
first. The test aimed at it, `test_fallback_when_pool_is_singleton`, built a **two**-point
pool — a name claiming a condition its body did not construct (§2.1). Renamed, and the fallback
is now pinned `== 1.0` exactly: that mutant still exists, on the *reachable* fallback at line
213, and is killed.

**F5** — `frozen=True` pinned, and `eq=False` pinned together with its reason (the dataclass
holds a numpy array, so a generated `__eq__` raises on ambiguity).

**F6 was half of what this document first claimed.** Only the **`m < 2`** side was untested;
the `n` side is covered by a fixture that happens to put the small sample first. Verified: with
the new test removed, `n < 2 or m < 1` passes all 25 remaining tests.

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
* **Cancellation in `pairwise_squared_distances`.** It uses `‖a‖² + ‖b‖² − 2⟨a,b⟩`, which
  `docs/optimization_ledger.md` names as having cost this project **twice**. Measured at the
  production feature map (d = 1364, L = 5, ‖S‖ ≈ 9–13): distinct null windows sit at relative
  separations of **0.14–0.60**, where the relative error in `d²` is ~1e-13. The formula is
  clear in the regime it actually runs in. The measurement was capable of finding the opposite
  — at 1e-8 relative separation the error is **4.5**, i.e. the answer is meaningless there — so
  this is a negative result that could have come out positive (§2.7). The clip to `≥ 0` makes
  self-distances exactly zero.
* **`_resolve_rng`'s default keys on `(n, m)`, not on the data**, so two different datasets of
  the same shape share a permutation stream. Documented, with an explicit warning that callers
  wanting independent streams must pass explicit seeds — and **every** production caller does:
  `phase5` (4 sites), `timing_archive` (5), `test_a` (2), each from a `_child_seeds` fan-out
  that is itself deterministic under `seed=None`. Checked rather than assumed.
* **Headline and robustness share a child seed** (`seeds[col]`, `seeds[3]` in `phase5`). This is
  a paired comparison on identical permutations, not a collision, and it matches the docstring's
  "independent child streams **per sub-test**".

## 4b. What is NOT covered by this round

Stated because a round that lists only what it did leaves the reader to guess at the rest.

1. **The generic `/code-review max` pass never ran.** It is user-invoked and cannot be launched
   from here. `docs/review_process.md` §2 is explicit that it owns a class no lens covers —
   boundary and invariant defects, a guard reading a quantity computed at a different pipeline
   stage — which was **3 of 15 findings (20%)** on the `paths/` round. This round's lens work
   does not substitute for it. Two boundary-shaped questions were checked by hand (`_resolve_rng`
   and the shared child seed, both above); that is not the same as a sweep.
2. **`tests/mmd/test_prereg_permutations.py` was excluded from the review branch** — it imports
   the whole Study-2 sweep engine. It is the B-floor *enforcement* test, and §2 shows it doing
   real work. Its **location** is the open question: a test in `tests/mmd/` whose actual surface
   is `study2/gdelt/sweep/`. Carry it into that round.
3. **`scripts/mutation/run_slice.py` accepts a `--workdir` under `--repo`**, so `copytree`
   recurses into itself and the campaign dies partway with a `RecursionError`. Cost one full
   campaign here. A two-line guard; not fixed in this round.
4. Two range assertions on the p-value (`test_permutation.py:66,227`) are **redundant, not
   vacuous** — `(1 + #ge)/(B + 1)` with `0 ≤ #ge ≤ B` lands in exactly the asserted interval, and
   a stronger test recomputes the formula. Recorded so they are not re-flagged.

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
* **One adjudication in §3 was wrong.** This document called the `statistic.py:71,72`
  `shape[0]` mutants *equivalent* — "the matrix is already proven square, so `shape[0]` and
  `shape[1]` cannot differ" — and recorded them so a future campaign would not re-adjudicate
  them. **False.** Squareness is proven by `_off_diagonal_sum`, which runs *after* both shapes
  are read, so a non-square block reaches those lines and gives a wrong answer rather than
  raising. The `K_xx` test written for a different finding killed its pair immediately, which
  is what exposed the error; the `K_yy` half is now closed too. An "equivalent mutant" verdict
  is a claim that no test *can* kill it, and this one was made from a glance at the code rather
  than from an attempt.
* **A measurement in this round was contaminated, and nearly became a false test docstring.**
  The first attempt to isolate which half of `n < 2 or m < 2` was untested reported **both**.
  That was a stale `.pyc`: Python invalidates bytecode on **mtime and size**, and the mutants
  were the same byte length as the original, so the interpreter ran the unmutated module and
  reported `survived`. Clearing `__pycache__` between runs showed only the `m` half was open.
  Had it stood, the test written for the `n` half would have asserted something already true —
  the exact defect class this round was auditing. Recorded as
  `docs/testing_instructions.md` §6; `scripts/mutation/run_slice.py` is immune by construction
  (fresh workdir per mutant), so the campaign numbers are unaffected.
* **Process cost, not a finding:** two mutation runs were lost before this one — the first to a
  scratchpad wipe, the second to a workdir placed *inside* the repo, so `copytree` recursed into
  itself. The harness should refuse a workdir under `--repo`; noted, not fixed here.
